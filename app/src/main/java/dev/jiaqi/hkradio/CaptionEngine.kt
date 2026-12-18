package dev.jiaqi.hkradio

import android.content.Context
import android.os.SystemClock
import androidx.annotation.OptIn
import androidx.media3.common.C
import androidx.media3.common.audio.AudioProcessor
import androidx.media3.common.audio.BaseAudioProcessor
import androidx.media3.common.util.UnstableApi
import com.k2fsa.sherpa.onnx.FeatureConfig
import com.k2fsa.sherpa.onnx.OfflineModelConfig
import com.k2fsa.sherpa.onnx.OfflineRecognizer
import com.k2fsa.sherpa.onnx.OfflineRecognizerConfig
import com.k2fsa.sherpa.onnx.OfflineSenseVoiceModelConfig
import com.k2fsa.sherpa.onnx.SileroVadModelConfig
import com.k2fsa.sherpa.onnx.Vad
import com.k2fsa.sherpa.onnx.VadModelConfig
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.io.IOException
import java.io.RandomAccessFile
import java.net.HttpURLConnection
import java.net.URL
import java.nio.ByteOrder
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.Executors
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicLong

data class CaptionCue(val id: Long, val text: String)

data class CaptionState(
    val enabled: Boolean = false,
    val active: Boolean = false,
    val initializing: Boolean = false,
    val modelReady: Boolean = false,
    val downloading: Boolean = false,
    val downloadProgress: Float = 0f,
    val downloadedBytes: Long = 0L,
    val totalBytes: Long = 0L,
    val downloadError: String? = null,
    val lines: List<CaptionCue> = emptyList(),
    val partial: String = "",
    val error: String? = null
)

object CaptionManager {
    const val MODEL_BYTES = 237_115_547L
    const val TOKENS_BYTES = 315_894L
    const val VAD_BYTES = 643_854L
    const val TOTAL_BYTES = MODEL_BYTES + TOKENS_BYTES + VAD_BYTES

    private const val HF_BASE = "https://huggingface.co/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09/resolve/main"
    private const val HF_MIRROR = "https://hf-mirror.com/csukuangfj/sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2025-09-09/resolve/main"
    private const val VAD_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"
    private const val VAD_MIRROR = "https://ghfast.top/https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx"

    private val _state = MutableStateFlow(CaptionState())
    val state: StateFlow<CaptionState> = _state.asStateFlow()

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    @Volatile
    private var appContext: Context? = null
    @Volatile
    private var session: CaptionSession? = null
    private var downloadJob: Job? = null
    private var cueId = 0L
    @Volatile
    private var lastProgressAt = 0L

    fun init(context: Context) {
        appContext = context.applicationContext
        val ready = modelsPresent()
        _state.update { it.copy(modelReady = ready) }
    }

    private fun ctx(): Context? = appContext

    private fun modelsRoot(ctx: Context): File {
        return File(ctx.filesDir, "models").apply { mkdirs() }
    }

    fun modelsPresent(): Boolean {
        val c = ctx() ?: return false
        return modelsPresent(c)
    }

    private fun modelsPresent(c: Context): Boolean {
        val root = modelsRoot(c)
        val sd = File(root, "sensevoice")
        val model = File(sd, "model.int8.onnx")
        val tokens = File(sd, "tokens.txt")
        val vad = File(root, "silero_vad.onnx")
        return model.length() == MODEL_BYTES && tokens.length() == TOKENS_BYTES && vad.length() == VAD_BYTES
    }

    fun downloadModels() {
        val c = ctx() ?: return
        if (_state.value.downloading) return
        if (modelsPresent(c)) {
            _state.update { it.copy(modelReady = true, downloadError = null) }
            enable()
            return
        }
        downloadJob?.cancel()
        _state.update {
            it.copy(
                downloading = true,
                downloadError = null,
                downloadProgress = 0f,
                downloadedBytes = 0L,
                totalBytes = TOTAL_BYTES,
                enabled = true,
                error = null
            )
        }
        downloadJob = scope.launch {
            try {
                val root = modelsRoot(c)
                val sd = File(root, "sensevoice").apply { mkdirs() }
                var baseDone = 0L

                downloadOne(
                    listOf("$HF_BASE/model.int8.onnx", "$HF_MIRROR/model.int8.onnx"),
                    File(sd, "model.int8.onnx"),
                    MODEL_BYTES
                ) { done -> reportProgress(baseDone + done) }
                baseDone += MODEL_BYTES
                reportProgress(baseDone)

                downloadOne(
                    listOf("$HF_BASE/tokens.txt", "$HF_MIRROR/tokens.txt"),
                    File(sd, "tokens.txt"),
                    TOKENS_BYTES
                ) { done -> reportProgress(baseDone + done) }
                baseDone += TOKENS_BYTES
                reportProgress(baseDone)

                downloadOne(
                    listOf(VAD_URL, VAD_MIRROR),
                    File(root, "silero_vad.onnx"),
                    VAD_BYTES
                ) { done -> reportProgress(baseDone + done) }

                _state.update {
                    it.copy(
                        downloading = false,
                        downloadProgress = 1f,
                        downloadedBytes = TOTAL_BYTES,
                        modelReady = true,
                        downloadError = null
                    )
                }
                enable()
            } catch (ce: CancellationException) {
                _state.update { it.copy(downloading = false) }
                throw ce
            } catch (t: Throwable) {
                _state.update {
                    it.copy(
                        downloading = false,
                        downloadError = t.message?.takeIf { m -> m.isNotBlank() } ?: "Network error",
                        enabled = false
                    )
                }
            }
        }
    }

    private fun reportProgress(done: Long) {
        val now = SystemClock.elapsedRealtime()
        val clamped = done.coerceIn(0L, TOTAL_BYTES)
        if (clamped < TOTAL_BYTES && now - lastProgressAt < 180L) return
        lastProgressAt = now
        _state.update {
            it.copy(
                downloadedBytes = clamped,
                downloadProgress = (clamped.toFloat() / TOTAL_BYTES.toFloat()).coerceIn(0f, 1f)
            )
        }
    }

    private suspend fun downloadOne(sources: List<String>, dest: File, expected: Long, onBytes: (Long) -> Unit) = withContext(Dispatchers.IO) {
        if (dest.exists() && dest.length() == expected) {
            onBytes(expected)
            return@withContext
        }
        if (dest.exists()) dest.delete()
        val part = File(dest.parentFile, dest.name + ".part")
        var lastErr: Throwable? = null
        for (src in sources) {
            if (part.exists() && part.length() == expected) {
                if (dest.exists()) dest.delete()
                if (part.renameTo(dest)) {
                    onBytes(expected)
                    return@withContext
                }
            }
            var conn: HttpURLConnection? = null
            try {
                var existing = if (part.exists()) part.length() else 0L
                if (existing >= expected) {
                    part.delete()
                    existing = 0L
                }
                conn = (URL(src).openConnection() as HttpURLConnection).apply {
                    connectTimeout = 20000
                    readTimeout = 30000
                    instanceFollowRedirects = true
                    setRequestProperty("User-Agent", "HKRadio/1.0 (self-use)")
                    if (existing > 0) setRequestProperty("Range", "bytes=$existing-")
                }
                val code = conn.responseCode
                if (code != 200 && code != 206) throw IOException("HTTP $code")
                val append = code == 206 && existing > 0
                val offset = if (append) existing else 0L
                RandomAccessFile(part, "rw").use { raf ->
                    if (append) raf.seek(existing) else raf.setLength(0)
                    conn.inputStream.use { input ->
                        val buf = ByteArray(64 * 1024)
                        var done = offset
                        while (true) {
                            val n = input.read(buf)
                            if (n < 0) break
                            raf.write(buf, 0, n)
                            done += n
                            onBytes(done.coerceAtMost(expected))
                        }
                        if (done != expected) throw IOException("File size mismatch")
                    }
                }
                if (dest.exists()) dest.delete()
                if (!part.renameTo(dest)) throw IOException("Could not save model file")
                onBytes(expected)
                return@withContext
            } catch (e: Exception) {
                lastErr = e
            } finally {
                conn?.disconnect()
            }
        }
        throw lastErr ?: IOException("Download failed")
    }

    fun enable() {
        val c = ctx() ?: return
        if (!modelsPresent(c)) {
            _state.update { it.copy(enabled = true, modelReady = false) }
            return
        }
        if (session != null) {
            _state.update { it.copy(enabled = true) }
            return
        }
        _state.update {
            it.copy(
                enabled = true,
                initializing = true,
                active = false,
                error = null,
                downloadError = null,
                lines = emptyList(),
                partial = ""
            )
        }
        val s = CaptionSession(c)
        session = s
        s.start()
    }

    fun disable() {
        val s = session
        session = null
        s?.stop()
        _state.update {
            it.copy(
                enabled = false,
                active = false,
                initializing = false,
                lines = emptyList(),
                partial = "",
                error = null
            )
        }
    }

    fun resetSession() {
        session?.requestClear()
    }

    fun isCapturing(): Boolean = session != null && _state.value.active

    fun feed(samples: FloatArray) {
        session?.feed(samples)
    }

    internal fun onSessionReady(s: CaptionSession) {
        if (session !== s) return
        _state.update {
            it.copy(enabled = true, active = true, initializing = false, error = null)
        }
    }

    internal fun onSessionError(s: CaptionSession, t: Throwable) {
        if (session !== s) return
        session = null
        _state.update {
            it.copy(
                active = false,
                initializing = false,
                enabled = false,
                error = "Caption engine failed to start: ${t.message ?: t.javaClass.simpleName}"
            )
        }
    }

    internal fun onSessionCleared(s: CaptionSession) {
        if (session !== s) return
        _state.update { it.copy(lines = emptyList(), partial = "") }
    }

    internal fun onSessionPartial(s: CaptionSession, text: String) {
        if (session !== s) return
        _state.update { it.copy(partial = text) }
    }

    internal fun onSessionFinal(s: CaptionSession, text: String) {
        if (session !== s) return
        val cues = splitCues(text).map { CaptionCue(++cueId, it) }
        _state.update {
            val lines = (it.lines + cues).takeLast(40)
            it.copy(lines = lines, partial = "")
        }
    }

    private val breakChars = setOf(
        '，', ',', '。', '.', '？', '?', '！', '!', '；', ';', '：', ':', '、',
        '嘅', '咗', '喺', '啦', '呀', '呢', '啲', '喇', '咩', '㗎', '嘛', '囉', '喎', '嘞', '吖'
    )

    private fun isAsciiWordChar(c: Char): Boolean =
        (c in 'a'..'z') || (c in 'A'..'Z') || (c in '0'..'9') || c == '\''

    /** Break long ASR output into subtitle-sized cues so the caption area stays compact. */
    private fun splitCues(raw: String): List<String> {
        val text = raw.trim()
        if (text.isEmpty()) return emptyList()
        val pieces = ArrayList<String>()
        val tokens = text.split(Regex("\\s+")).filter { it.isNotBlank() }
        for (tok in tokens) {
            var rest = tok
            while (rest.length > 24) {
                var cut = -1
                for (i in minOf(23, rest.length - 2) downTo 11) {
                    if (rest[i] in breakChars) {
                        cut = i + 1
                        break
                    }
                }
                if (cut <= 0) {
                    cut = 20
                    var tries = 0
                    while (tries < 8 && cut > 8 && isAsciiWordChar(rest[cut - 1]) && isAsciiWordChar(rest[cut])) {
                        cut--
                        tries++
                    }
                    if (isAsciiWordChar(rest[cut - 1]) && isAsciiWordChar(rest[cut])) cut = 20
                }
                pieces.add(rest.substring(0, cut).trim())
                rest = rest.substring(cut).trim()
            }
            if (rest.isNotEmpty()) pieces.add(rest)
        }
        val cues = ArrayList<String>()
        for (p in pieces) {
            if (p.isEmpty()) continue
            if (cues.isNotEmpty() && p.length <= 2 && cues.last().length + p.length <= 24) {
                cues[cues.size - 1] = cues.last() + p
            } else {
                cues.add(p)
            }
        }
        return cues
    }

    internal fun onSessionFinalEmpty(s: CaptionSession) {
        if (session !== s) return
        _state.update { it.copy(partial = "") }
    }
}

internal class CaptionSession(private val ctx: Context) {

    private enum class TaskKind { PARTIAL, FINAL, CHUNK_FINAL }

    private data class DecodeTask(
        val samples: FloatArray,
        val epoch: Long,
        val kind: TaskKind,
        val seq: Long,
        val hasOverlap: Boolean
    )

    private val queue = LinkedBlockingQueue<FloatArray>(256)
    private val decodeExecutor = Executors.newSingleThreadExecutor { r ->
        Thread(r, "caption-decode").apply { isDaemon = true }
    }
    private val finals = ConcurrentLinkedQueue<DecodeTask>()
    private val decodeScheduled = AtomicBoolean(false)
    private val partialSeq = AtomicLong(0)

    @Volatile
    private var running = true
    @Volatile
    private var clearRequested = false
    @Volatile
    private var lastFeedTime = 0L
    @Volatile
    private var sessionEpoch = 0L
    @Volatile
    private var pendingPartial: DecodeTask? = null
    @Volatile
    private var lastRawChunk = ""

    private var recognizer: OfflineRecognizer? = null
    private var vad: Vad? = null

    private val worker = Thread({ runLoop() }, "caption-vad").apply { isDaemon = true }

    fun start() {
        worker.start()
    }

    fun stop() {
        running = false
        partialSeq.incrementAndGet()
        pendingPartial = null
        finals.clear()
        queue.clear()
        worker.interrupt()
    }

    fun requestClear() {
        sessionEpoch++
        partialSeq.incrementAndGet()
        pendingPartial = null
        lastRawChunk = ""
        finals.clear()
        queue.clear()
        clearRequested = true
    }

    fun feed(samples: FloatArray) {
        if (!running) return
        lastFeedTime = SystemClock.elapsedRealtime()
        if (!queue.offer(samples)) {
            queue.poll()
            queue.offer(samples)
        }
    }

    private fun runLoop() {
        try {
            OpenCC.ensureLoaded(ctx.assets)

            val root = File(ctx.filesDir, "models")
            val sd = File(root, "sensevoice")

            val vadConfig = VadModelConfig(
                sileroVadModelConfig = SileroVadModelConfig(
                    model = File(root, "silero_vad.onnx").absolutePath,
                    threshold = 0.42f,
                    minSilenceDuration = 0.5f,
                    minSpeechDuration = 0.18f,
                    windowSize = 512,
                    maxSpeechDuration = 9.0f
                ),
                sampleRate = 16000,
                numThreads = 1,
                provider = "cpu",
                debug = false
            )
            val vadEngine = Vad(null, vadConfig)

            val recConfig = OfflineRecognizerConfig(
                featConfig = FeatureConfig(sampleRate = 16000, featureDim = 80),
                modelConfig = OfflineModelConfig(
                    senseVoice = OfflineSenseVoiceModelConfig(
                        model = File(sd, "model.int8.onnx").absolutePath,
                        language = "auto",
                        useInverseTextNormalization = false
                    ),
                    tokens = File(sd, "tokens.txt").absolutePath,
                    numThreads = 4,
                    debug = false,
                    provider = "cpu"
                ),
                decodingMethod = "greedy_search"
            )
            val rec = OfflineRecognizer(null, recConfig)
            recognizer = rec
            vad = vadEngine

            if (!running) return
            CaptionManager.onSessionReady(this)

            val maxLive = 16000 * 10
            val overlapSamples = 8000                 // 0.5s overlap kept between chunks
            val chunkNewLimit = 16000 * 22 / 10       // commit every 2.2s of new speech
            var live = FloatArray(16000 * 2)
            var liveSize = 0
            var lastPartialAt = 0L
            // Keep recent audio so the live partial buffer can start before VAD fires,
            // matching the pre-roll that sherpa's VAD adds to finalized segments.
            val recent = ArrayDeque<FloatArray>()
            val preRollChunks = 8
            val maxRecentChunks = 16
            var wasSpeech = false
            var speechSamples = 0
            var chunkHasOverlap = false

            fun appendLive(src: FloatArray) {
                val count = src.size
                val needed = liveSize + count
                if (needed > maxLive) {
                    val drop = needed - maxLive
                    if (drop < liveSize) {
                        System.arraycopy(live, drop, live, 0, liveSize - drop)
                        liveSize -= drop
                    } else {
                        liveSize = 0
                    }
                }
                if (liveSize + count > live.size) {
                    live = live.copyOf(maxOf(liveSize + count, live.size * 2))
                }
                System.arraycopy(src, 0, live, liveSize, count)
                liveSize += count
            }

            while (running) {
                if (clearRequested) {
                    clearRequested = false
                    liveSize = 0
                    speechSamples = 0
                    chunkHasOverlap = false
                    wasSpeech = false
                    recent.clear()
                    vadEngine.reset()
                    CaptionManager.onSessionCleared(this)
                }
                val chunk = try {
                    queue.poll(80, TimeUnit.MILLISECONDS)
                } catch (_: InterruptedException) {
                    if (!running) break
                    null
                }
                if (chunk == null) {
                    if (liveSize > 0 && SystemClock.elapsedRealtime() - lastFeedTime > 1200L) {
                        val hasNew = speechSamples > 0
                        val samples = live.copyOf(liveSize)
                        val overlap = chunkHasOverlap
                        liveSize = 0
                        speechSamples = 0
                        chunkHasOverlap = false
                        wasSpeech = false
                        recent.clear()
                        vadEngine.reset()
                        if (hasNew && samples.size >= 1600) {
                            submitFinal(samples, chunkFinal = false, hasOverlap = overlap)
                        }
                    }
                    continue
                }

                vadEngine.acceptWaveform(chunk)
                val speech = vadEngine.isSpeechDetected()
                if (speech && !wasSpeech) {
                    // Speech just became active: seed live buffer with pre-roll audio
                    // captured before VAD triggered, so sentence onsets aren't dropped.
                    liveSize = 0
                    speechSamples = 0
                    chunkHasOverlap = false
                    val startIdx = maxOf(0, recent.size - preRollChunks)
                    for (i in startIdx until recent.size) appendLive(recent[i])
                }
                if (speech) {
                    appendLive(chunk)
                    speechSamples += chunk.size
                    val now = SystemClock.elapsedRealtime()
                    if (speechSamples >= 16000 * 18 / 100 && now - lastPartialAt >= 200L) {
                        lastPartialAt = now
                        submitPartial(live.copyOf(liveSize), chunkHasOverlap)
                    }
                    if (speechSamples >= chunkNewLimit) {
                        // Long continuous speech: cap the audio length per decode so
                        // live captions stay low-latency instead of slowing down as the
                        // sentence grows. Prefer cutting at a quiet micro-pause near a
                        // word boundary; force a cut at the hard cap.
                        var canCut = speechSamples >= 16000 * 33 / 10
                        if (!canCut) {
                            var sum = 0.0
                            for (v in chunk) sum += v * v
                            val rms = kotlin.math.sqrt(sum / chunk.size)
                            if (rms < 0.02) canCut = true
                        }
                        if (canCut) {
                            val snapshot = live.copyOf(liveSize)
                            val overlap = chunkHasOverlap
                            submitFinal(snapshot, chunkFinal = true, hasOverlap = overlap)
                            val keep = minOf(overlapSamples, liveSize)
                            val tail = live.copyOfRange(liveSize - keep, liveSize)
                            liveSize = 0
                            appendLive(tail)
                            speechSamples = 0
                            chunkHasOverlap = true
                            lastPartialAt = now
                        }
                    }
                }

                recent.addLast(chunk)
                while (recent.size > maxRecentChunks) recent.removeFirst()

                while (!vadEngine.empty()) {
                    val seg = vadEngine.front()
                    vadEngine.pop()
                    val snap = if (liveSize > 0) live.copyOf(liveSize) else FloatArray(0)
                    val hadNew = speechSamples > 0
                    val overlap = chunkHasOverlap
                    liveSize = 0
                    speechSamples = 0
                    chunkHasOverlap = false
                    if (hadNew && snap.size >= 1600) {
                        submitFinal(snap, chunkFinal = false, hasOverlap = overlap)
                    }
                }
                wasSpeech = vadEngine.isSpeechDetected()
            }
        } catch (t: Throwable) {
            if (running) CaptionManager.onSessionError(this, t)
        } finally {
            running = false
            queue.clear()
            finals.clear()
            pendingPartial = null
            lastRawChunk = ""
            try {
                decodeExecutor.shutdown()
                decodeExecutor.awaitTermination(1500, TimeUnit.MILLISECONDS)
            } catch (_: Throwable) {
            }
            decodeExecutor.shutdownNow()
            try {
                recognizer?.release()
            } catch (_: Throwable) {
            }
            try {
                vad?.release()
            } catch (_: Throwable) {
            }
            recognizer = null
            vad = null
        }
    }

    private fun submitPartial(samples: FloatArray, hasOverlap: Boolean) {
        if (!running) return
        val seq = partialSeq.incrementAndGet()
        pendingPartial = DecodeTask(samples, sessionEpoch, TaskKind.PARTIAL, seq, hasOverlap)
        scheduleDecode()
    }

    private fun submitFinal(samples: FloatArray, chunkFinal: Boolean, hasOverlap: Boolean) {
        if (!running) return
        partialSeq.incrementAndGet()
        pendingPartial = null
        finals.add(
            DecodeTask(
                samples = samples,
                epoch = sessionEpoch,
                kind = if (chunkFinal) TaskKind.CHUNK_FINAL else TaskKind.FINAL,
                seq = 0,
                hasOverlap = hasOverlap
            )
        )
        scheduleDecode()
    }

    private fun scheduleDecode() {
        if (!running) return
        if (!decodeScheduled.compareAndSet(false, true)) return
        try {
            decodeExecutor.execute {
                try {
                    while (running) {
                        val fin = finals.poll()
                        if (fin != null) {
                            if (fin.epoch != sessionEpoch) {
                                lastRawChunk = ""
                                continue
                            }
                            val raw = decodeRaw(fin.samples)
                            val text = if (fin.hasOverlap && lastRawChunk.isNotEmpty() && raw.isNotEmpty()) {
                                stripOverlap(lastRawChunk, raw)
                            } else {
                                raw
                            }
                            lastRawChunk = if (fin.kind == TaskKind.CHUNK_FINAL) {
                                raw.ifBlank { lastRawChunk }
                            } else {
                                ""
                            }
                            if (fin.epoch == sessionEpoch) {
                                if (text.isNotBlank()) CaptionManager.onSessionFinal(this, text)
                                else if (fin.kind != TaskKind.CHUNK_FINAL) CaptionManager.onSessionFinalEmpty(this)
                            }
                            continue
                        }
                        val part = pendingPartial
                        if (part != null) {
                            pendingPartial = null
                            if (part.epoch != sessionEpoch) {
                                lastRawChunk = ""
                                continue
                            }
                            val raw = decodeRaw(part.samples)
                            val text = if (part.hasOverlap && lastRawChunk.isNotEmpty() && raw.isNotEmpty()) {
                                stripOverlap(lastRawChunk, raw)
                            } else {
                                raw
                            }
                            if (part.epoch == sessionEpoch && part.seq == partialSeq.get()) {
                                CaptionManager.onSessionPartial(this, text)
                            }
                            continue
                        }
                        break
                    }
                } catch (_: Throwable) {
                } finally {
                    decodeScheduled.set(false)
                    if (running && (finals.isNotEmpty() || pendingPartial != null)) scheduleDecode()
                }
            }
        } catch (_: Throwable) {
            decodeScheduled.set(false)
        }
    }

    private fun decodeRaw(samples: FloatArray): String {
        val rec = recognizer ?: return ""
        return try {
            // Pad with a short silence at both ends so the model does not clip
            // the first phoneme / final syllable at hard segment boundaries.
            val padStart = 5600   // 0.35s
            val padEnd = 3200     // 0.20s
            val maxSamples = 16000 * 20
            val srcLen = minOf(samples.size, maxSamples)
            val padded = FloatArray(padStart + srcLen + padEnd)
            System.arraycopy(samples, 0, padded, padStart, srcLen)
            val stream = rec.createStream()
            stream.acceptWaveform(padded, 16000)
            rec.decode(stream)
            val raw = rec.getResult(stream).text
            stream.release()
            if (raw.isBlank()) "" else OpenCC.toHK(raw, ctx.assets).trim()
        } catch (_: Throwable) {
            ""
        }
    }

    /**
     * Remove the words at the start of [next] that were already transcribed at the
     * end of [prev] because consecutive chunks share overlapping audio.
     */
    private fun stripOverlap(prev: String, next: String): String {
        val a = prev.filter { !it.isWhitespace() }
        val b = next.filter { !it.isWhitespace() }
        if (a.isEmpty() || b.isEmpty()) return next.trim()
        val tail = a.takeLast(16)
        val maxCheck = minOf(8, b.length)
        var best = 0
        for (l in maxCheck downTo 2) {
            if (tail.contains(b.substring(0, l))) {
                best = l
                break
            }
        }
        if (best == 0) return next.trim()
        var removed = 0
        var i = 0
        val n = next.length
        while (i < n && removed < best) {
            if (!next[i].isWhitespace()) removed++
            i++
        }
        return next.substring(i).trim()
    }
}

@OptIn(UnstableApi::class)
class CaptionAudioProcessor : BaseAudioProcessor() {

    private var sampleRate = 16000
    private var channels = 1
    private var encoding = C.ENCODING_PCM_16BIT
    private var resampler: LinearMonoResampler? = null
    private val outChunk = FloatArray(512)
    private var outCount = 0

    override fun onConfigure(inputAudioFormat: AudioProcessor.AudioFormat): AudioProcessor.AudioFormat {
        if (inputAudioFormat.encoding != C.ENCODING_PCM_16BIT && inputAudioFormat.encoding != C.ENCODING_PCM_FLOAT) {
            throw AudioProcessor.UnhandledAudioFormatException(inputAudioFormat)
        }
        sampleRate = inputAudioFormat.sampleRate
        channels = inputAudioFormat.channelCount
        encoding = inputAudioFormat.encoding
        return inputAudioFormat
    }

    override fun onFlush() {
        resampler = LinearMonoResampler(sampleRate)
        outCount = 0
    }

    override fun onReset() {
        resampler = null
        outCount = 0
    }

    override fun queueInput(inputBuffer: java.nio.ByteBuffer) {
        val remaining = inputBuffer.remaining()
        if (remaining <= 0) return
        val bytes = ByteArray(remaining)
        inputBuffer.get(bytes)
        if (CaptionManager.isCapturing()) {
            try {
                tap(bytes)
            } catch (_: Throwable) {
            }
        }
        val out = replaceOutputBuffer(remaining)
        out.put(bytes)
        out.flip()
    }

    private fun tap(bytes: ByteArray) {
        val rs = resampler ?: return
        val frameBytes = if (encoding == C.ENCODING_PCM_FLOAT) 4 * channels else 2 * channels
        val frames = bytes.size / frameBytes
        if (frames <= 0) return
        val bb = java.nio.ByteBuffer.wrap(bytes).order(ByteOrder.LITTLE_ENDIAN)
        val mono = FloatArray(frames)
        if (encoding == C.ENCODING_PCM_FLOAT) {
            val fb = bb.asFloatBuffer()
            val inv = 1f / channels
            for (i in 0 until frames) {
                var s = 0f
                val base = i * channels
                for (c in 0 until channels) s += fb.get(base + c)
                mono[i] = s * inv
            }
        } else {
            val sb = bb.asShortBuffer()
            val inv = (1f / 32768f) / channels
            for (i in 0 until frames) {
                var s = 0f
                val base = i * channels
                for (c in 0 until channels) s += sb.get(base + c).toFloat()
                mono[i] = s * inv
            }
        }
        rs.process(mono, frames) { sample ->
            outChunk[outCount++] = sample
            if (outCount == outChunk.size) {
                CaptionManager.feed(outChunk.copyOf())
                outCount = 0
            }
        }
    }
}

private class LinearMonoResampler(private val inRate: Int) {
    private val step = inRate / 16000.0
    private var prev = 0f
    private var hasPrev = false
    private var t = 0.0

    fun process(input: FloatArray, n: Int, emit: (Float) -> Unit) {
        if (step == 1.0) {
            for (i in 0 until n) emit(input[i])
            return
        }
        for (i in 0 until n) {
            val x = input[i]
            if (!hasPrev) {
                prev = x
                hasPrev = true
                t = 0.0
            }
            while (t <= 1.0) {
                emit(prev + (x - prev) * t.toFloat())
                t += step
            }
            t -= 1.0
            prev = x
        }
    }
}
