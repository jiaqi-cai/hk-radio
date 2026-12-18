package dev.jiaqi.hkradio

import android.app.Application
import android.content.ComponentName
import android.net.Uri
import android.os.Bundle
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.PlaybackException
import androidx.media3.common.Player
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import com.google.common.util.concurrent.MoreExecutors
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.launch
import java.util.UUID

enum class FeedTab(val label: String) {
    HK("Hong Kong"),
    SEED("Featured"),
    FAVORITES("Favorites")
}

class MainViewModel(app: Application) : AndroidViewModel(app) {

    private val repo = RadioRepository(app)

    private val _hkStations = MutableStateFlow(repo.initialHk())
    val hkStations: StateFlow<List<Station>> = _hkStations.asStateFlow()
    val seedStations: List<Station> = repo.seedStations

    private val _favorites = MutableStateFlow(repo.loadFavorites())
    val favorites: StateFlow<List<Station>> = _favorites.asStateFlow()

    private val _query = MutableStateFlow("")
    val query: StateFlow<String> = _query.asStateFlow()

    private val _tab = MutableStateFlow(FeedTab.HK)
    val tab: StateFlow<FeedTab> = _tab.asStateFlow()

    private val _searchResults = MutableStateFlow<List<Station>>(emptyList())
    val searchResults: StateFlow<List<Station>> = _searchResults.asStateFlow()

    private val _searching = MutableStateFlow(false)
    val searching: StateFlow<Boolean> = _searching.asStateFlow()

    private val _refreshingHk = MutableStateFlow(false)
    val refreshingHk: StateFlow<Boolean> = _refreshingHk.asStateFlow()

    private val _message = MutableStateFlow<String?>(null)
    val message: StateFlow<String?> = _message.asStateFlow()

    private val _currentStation = MutableStateFlow<Station?>(null)
    val currentStation: StateFlow<Station?> = _currentStation.asStateFlow()

    private val _isPlaying = MutableStateFlow(false)
    val isPlaying: StateFlow<Boolean> = _isPlaying.asStateFlow()

    private val _isBuffering = MutableStateFlow(false)
    val isBuffering: StateFlow<Boolean> = _isBuffering.asStateFlow()

    private val _playbackError = MutableStateFlow<String?>(null)
    val playbackError: StateFlow<String?> = _playbackError.asStateFlow()

    private val _sleepRemainingSec = MutableStateFlow<Long?>(null)
    val sleepRemainingSec: StateFlow<Long?> = _sleepRemainingSec.asStateFlow()

    val captionState: StateFlow<CaptionState> = CaptionManager.state

    private var controller: MediaController? = null
    private var pendingStation: Station? = null
    private var searchJob: Job? = null
    private var searchSeq = 0
    private var sleepJob: Job? = null

    private val known = HashMap<String, Station>()

    init {
        remember(seedStations)
        remember(_hkStations.value)
        remember(_favorites.value)

        val token = SessionToken(app, ComponentName(app, PlaybackService::class.java))
        val future = MediaController.Builder(app, token).buildAsync()
        future.addListener({
            try {
                val c = future.get()
                controller = c
                c.addListener(playerListener)
                _isPlaying.value = c.isPlaying
                _isBuffering.value = c.playbackState == Player.STATE_BUFFERING
                c.currentMediaItem?.mediaId?.let { id ->
                    if (_currentStation.value == null) _currentStation.value = findStation(id)
                }
                pendingStation?.let { s ->
                    pendingStation = null
                    playStation(s)
                }
            } catch (_: Throwable) {
            }
        }, MoreExecutors.directExecutor())

        refreshHk(false)
    }

    private fun remember(list: List<Station>) {
        list.forEach { known[it.id] = it }
    }

    private fun findStation(id: String?): Station? {
        if (id == null) return null
        return known[id]
    }

    private val playerListener = object : Player.Listener {
        override fun onIsPlayingChanged(isPlaying: Boolean) {
            _isPlaying.value = isPlaying
        }

        override fun onPlaybackStateChanged(playbackState: Int) {
            _isBuffering.value = playbackState == Player.STATE_BUFFERING
            if (playbackState == Player.STATE_READY) {
                _playbackError.value = null
            }
        }

        override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
            val id = mediaItem?.mediaId
            if (id.isNullOrBlank()) {
                if (controller?.playbackState == Player.STATE_IDLE) _currentStation.value = null
            } else {
                findStation(id)?.let { _currentStation.value = it }
            }
        }

        override fun onPlayerError(error: PlaybackException) {
            _playbackError.value = friendlyError(error)
            _isBuffering.value = false
        }
    }

    private fun friendlyError(error: PlaybackException): String {
        return when (error.errorCode) {
            PlaybackException.ERROR_CODE_IO_NETWORK_CONNECTION_FAILED,
            PlaybackException.ERROR_CODE_IO_NETWORK_CONNECTION_TIMEOUT -> "Can't connect to this station. Check your network or try another."
            PlaybackException.ERROR_CODE_IO_BAD_HTTP_STATUS -> "Station server refused the request (it may be offline)."
            PlaybackException.ERROR_CODE_IO_UNSPECIFIED -> "Failed to read the audio stream"
            PlaybackException.ERROR_CODE_PARSING_CONTAINER_UNSUPPORTED,
            PlaybackException.ERROR_CODE_PARSING_CONTAINER_MALFORMED,
            PlaybackException.ERROR_CODE_DECODER_INIT_FAILED -> "Unsupported stream format"
            else -> "Playback failed: ${error.errorCodeName.ifBlank { error.message ?: "Unknown error" }}"
        }
    }

    private fun mergeHk(remote: List<Station>, local: List<Station>): List<Station> {
        val out = ArrayList<Station>()
        val seen = HashSet<String>()
        fun key(url: String) = url.trim().trimEnd('/').lowercase()
        for (s in remote) {
            if (seen.add(key(s.streamUrl))) out.add(s)
        }
        for (s in local) {
            if (seen.add(key(s.streamUrl))) out.add(s)
        }
        return out
    }

    fun refreshHk(userInitiated: Boolean) {
        if (_refreshingHk.value) return
        viewModelScope.launch {
            _refreshingHk.value = true
            try {
                val remote = repo.fetchHongKong()
                val merged = mergeHk(remote, repo.seedHkStations)
                _hkStations.value = merged
                remember(merged)
                repo.saveCachedHk(merged)
                if (userInitiated) _message.value = "Updated ${remote.size} Hong Kong stations"
            } catch (t: Throwable) {
                if (userInitiated) _message.value = "Update failed. Keeping cached and built-in stations."
            } finally {
                _refreshingHk.value = false
            }
        }
    }

    fun selectTab(t: FeedTab) {
        _tab.value = t
    }

    fun onQueryChange(q: String) {
        _query.value = q
        val trimmed = q.trim()
        searchSeq++
        searchJob?.cancel()
        if (trimmed.length < 2) {
            _searchResults.value = emptyList()
            _searching.value = false
            return
        }
        val seq = searchSeq
        _searching.value = true
        searchJob = viewModelScope.launch {
            try {
                delay(400)
                val res = repo.search(trimmed)
                if (seq != searchSeq) return@launch
                _searchResults.value = res
                remember(res)
                if (res.isEmpty()) _message.value = "No matching stations found"
            } catch (ce: CancellationException) {
                throw ce
            } catch (t: Throwable) {
                if (seq != searchSeq) return@launch
                _searchResults.value = emptyList()
                _message.value = "Search failed. Check your network and try again."
            } finally {
                if (seq == searchSeq) _searching.value = false
            }
        }
    }

    fun toggleFavorite(s: Station) {
        known[s.id] = s
        val cur = _favorites.value
        val exists = cur.any { it.id == s.id }
        val next = if (exists) cur.filterNot { it.id == s.id } else cur + s
        _favorites.value = next
        repo.saveFavorites(next)
        _message.value = if (exists) "Removed from favorites" else "Added to favorites: ${s.name}"
    }

    fun addCustomStation(name: String, url: String): Boolean {
        val trimmedUrl = url.trim()
        if (!trimmedUrl.lowercase().startsWith("http://") && !trimmedUrl.lowercase().startsWith("https://")) {
            _message.value = "Stream URL must start with http:// or https://"
            return false
        }
        val fallbackName = runCatching { Uri.parse(trimmedUrl).host }.getOrNull().orEmpty().ifBlank { "Custom station" }
        val station = Station(
            id = "custom:${UUID.randomUUID()}",
            name = name.trim().ifBlank { fallbackName },
            streamUrl = trimmedUrl,
            source = "custom"
        )
        known[station.id] = station
        val next = _favorites.value + station
        _favorites.value = next
        repo.saveFavorites(next)
        _tab.value = FeedTab.FAVORITES
        _message.value = "Added to favorites"
        return true
    }

    private fun Station.toMediaItem(): MediaItem {
        val subtitle = listOf(country, codec).filter { it.isNotBlank() }.joinToString(" · ").ifBlank { "Live radio" }
        val extras = Bundle().apply {
            putString(PlaybackService.EXTRA_BASE_ARTIST, subtitle)
            putString(PlaybackService.EXTRA_BASE_TITLE, name)
        }
        val meta = MediaMetadata.Builder()
            .setTitle(name)
            .setArtist(subtitle)
            .setArtworkUri(faviconUrl.takeIf { it.isNotBlank() }?.let { Uri.parse(it) })
            .setExtras(extras)
            .build()
        return MediaItem.Builder()
            .setMediaId(id)
            .setUri(streamUrl)
            .setMediaMetadata(meta)
            .build()
    }

    fun playStation(s: Station) {
        known[s.id] = s
        val c = controller
        if (c == null) {
            pendingStation = s
            _currentStation.value = s
            _playbackError.value = null
            return
        }
        _playbackError.value = null
        if (_currentStation.value?.id == s.id) {
            if (c.isPlaying) {
                c.pause()
            } else {
                if (c.playbackState == Player.STATE_IDLE || c.playbackState == Player.STATE_ENDED || c.playerError != null) {
                    c.setMediaItem(s.toMediaItem())
                    c.prepare()
                }
                c.play()
            }
        } else {
            CaptionManager.resetSession()
            _currentStation.value = s
            c.setMediaItem(s.toMediaItem())
            c.prepare()
            c.play()
        }
    }

    fun enableCaptions() {
        CaptionManager.enable()
    }

    fun disableCaptions() {
        CaptionManager.disable()
    }

    fun downloadCaptionModels() {
        CaptionManager.downloadModels()
    }

    fun togglePlayPause() {
        val cur = _currentStation.value ?: return
        playStation(cur)
    }

    fun stopPlayback() {
        setSleepTimer(null)
        CaptionManager.resetSession()
        val c = controller
        c?.stop()
        c?.clearMediaItems()
        _currentStation.value = null
        _isPlaying.value = false
        _isBuffering.value = false
        _playbackError.value = null
        pendingStation = null
    }

    fun setSleepTimer(minutes: Int?) {
        sleepJob?.cancel()
        sleepJob = null
        if (minutes == null) {
            _sleepRemainingSec.value = null
            return
        }
        val endAt = System.currentTimeMillis() + minutes * 60_000L
        _sleepRemainingSec.value = minutes * 60L
        sleepJob = viewModelScope.launch {
            while (true) {
                val remaining = (endAt - System.currentTimeMillis()) / 1000
                if (remaining <= 0) {
                    controller?.pause()
                    _sleepRemainingSec.value = null
                    _message.value = "Sleep timer finished. Playback paused."
                    break
                }
                _sleepRemainingSec.value = remaining
                delay(1000)
            }
        }
    }

    fun clearMessage() {
        _message.value = null
    }

    override fun onCleared() {
        searchJob?.cancel()
        sleepJob?.cancel()
        controller?.release()
        controller = null
        super.onCleared()
    }
}
