package dev.jiaqi.hkradio

import android.app.NotificationManager
import android.app.PendingIntent
import android.content.Context
import android.content.Intent
import android.os.Bundle
import android.os.SystemClock
import androidx.annotation.OptIn
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.common.util.UnstableApi
import androidx.media3.exoplayer.DefaultRenderersFactory
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.audio.AudioSink
import androidx.media3.exoplayer.audio.DefaultAudioSink
import androidx.media3.session.CommandButton
import androidx.media3.session.DefaultMediaNotificationProvider
import androidx.media3.session.MediaSession
import androidx.media3.session.MediaSessionService
import androidx.media3.session.SessionCommand
import androidx.media3.session.SessionResult
import com.google.common.util.concurrent.Futures
import com.google.common.util.concurrent.ListenableFuture
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

@OptIn(UnstableApi::class)
class PlaybackService : MediaSessionService() {

    private var mediaSession: MediaSession? = null
    private var player: ExoPlayer? = null
    private val serviceScope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var captionMetadataJob: Job? = null

    companion object {
        const val ACTION_TOGGLE_CAPTIONS = "dev.jiaqi.hkradio.TOGGLE_CAPTIONS"
        const val EXTRA_BASE_ARTIST = "base_artist"
        const val EXTRA_BASE_TITLE = "base_title"
        private const val NOTIFICATION_ID = 1001
        private const val CHANNEL_ID = "hkradio_playback"
    }

    override fun onCreate() {
        super.onCreate()
        val audioAttributes = AudioAttributes.Builder()
            .setContentType(C.AUDIO_CONTENT_TYPE_MUSIC)
            .setUsage(C.USAGE_MEDIA)
            .build()

        val renderersFactory = object : DefaultRenderersFactory(this) {
            override fun buildAudioSink(
                context: Context,
                enableFloatOutput: Boolean,
                enableAudioTrackPlaybackParams: Boolean
            ): AudioSink {
                return DefaultAudioSink.Builder(context)
                    .setEnableFloatOutput(enableFloatOutput)
                    .setEnableAudioTrackPlaybackParams(enableAudioTrackPlaybackParams)
                    .setAudioProcessors(arrayOf(CaptionAudioProcessor()))
                    .build()
            }
        }

        val exoPlayer = ExoPlayer.Builder(this, renderersFactory)
            .setAudioAttributes(audioAttributes, true)
            .setHandleAudioBecomingNoisy(true)
            .setWakeMode(C.WAKE_MODE_NETWORK)
            .build()
        player = exoPlayer

        // System media notification / lock-screen / capsule integration.
        val notificationProvider = DefaultMediaNotificationProvider.Builder(this)
            .setChannelId(CHANNEL_ID)
            .setChannelName(R.string.notification_channel_name)
            .setNotificationId(NOTIFICATION_ID)
            .build()
        notificationProvider.setSmallIcon(R.drawable.ic_stat_radio)
        setMediaNotificationProvider(notificationProvider)
        // Clean up the extra live-update notification posted by earlier versions.
        getSystemService(NotificationManager::class.java)?.cancel(1002)

        exoPlayer.addListener(object : Player.Listener {
            override fun onIsPlayingChanged(isPlaying: Boolean) {
                RadioWidgetProvider.requestUpdate(this@PlaybackService)
            }

            override fun onPlaybackStateChanged(playbackState: Int) {
                RadioWidgetProvider.requestUpdate(this@PlaybackService)
            }

            override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
                RadioWidgetProvider.requestUpdate(this@PlaybackService)
            }

            override fun onMediaMetadataChanged(mediaMetadata: MediaMetadata) {
                RadioWidgetProvider.requestUpdate(this@PlaybackService)
            }
        })

        val sessionActivity = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        )

        val ccCommand = SessionCommand(ACTION_TOGGLE_CAPTIONS, Bundle.EMPTY)
        val ccButton = CommandButton.Builder(CommandButton.ICON_UNDEFINED)
            .setDisplayName("Captions")
            .setIconResId(R.drawable.ic_cc_notif)
            .setSessionCommand(ccCommand)
            .setEnabled(true)
            .build()
        val customLayout = listOf(ccButton)

        val callback = object : MediaSession.Callback {
            override fun onConnect(
                session: MediaSession,
                controller: MediaSession.ControllerInfo
            ): MediaSession.ConnectionResult {
                val availableCommands = MediaSession.ConnectionResult.DEFAULT_SESSION_AND_LIBRARY_COMMANDS
                    .buildUpon()
                    .add(ccCommand)
                    .build()
                return MediaSession.ConnectionResult.AcceptedResultBuilder(session)
                    .setAvailableSessionCommands(availableCommands)
                    .setCustomLayout(customLayout)
                    .build()
            }

            override fun onCustomCommand(
                session: MediaSession,
                controller: MediaSession.ControllerInfo,
                customCommand: SessionCommand,
                args: Bundle
            ): ListenableFuture<SessionResult> {
                if (customCommand.customAction == ACTION_TOGGLE_CAPTIONS) {
                    val st = CaptionManager.state.value
                    val on = st.enabled || st.active || st.initializing || st.downloading
                    if (on) {
                        CaptionManager.disable()
                    } else if (CaptionManager.modelsPresent()) {
                        CaptionManager.enable()
                    }
                    return Futures.immediateFuture(SessionResult(SessionResult.RESULT_SUCCESS))
                }
                return super.onCustomCommand(session, controller, customCommand, args)
            }
        }

        mediaSession = MediaSession.Builder(this, exoPlayer)
            .setSessionActivity(sessionActivity)
            .setCallback(callback)
            .setCustomLayout(customLayout)
            .build()

        startCaptionMetadataSync()
    }

    /**
     * Mirrors the newest live caption into the current MediaItem's artist/subtitle field,
     * so system media controls, lock screen and capsule surfaces show live captions.
     * ExoPlayer replaces the item seamlessly because the stream URI is unchanged.
     */
    private fun startCaptionMetadataSync() {
        captionMetadataJob?.cancel()
        captionMetadataJob = serviceScope.launch {
            var lastApplied: String? = null
            var lastItemId: String? = null
            while (isActive) {
                val st = CaptionManager.state.value
                val p = player
                val item = p?.currentMediaItem
                val itemId = item?.mediaId
                val on = st.enabled || st.active || st.initializing || st.downloading
                val caption = if (on) {
                    val partial = st.partial.trim()
                    if (partial.isNotEmpty()) partial else st.lines.lastOrNull()?.text?.trim().orEmpty()
                } else {
                    ""
                }.takeIf { it.isNotBlank() }
                if (itemId != lastItemId) {
                    lastItemId = itemId
                    lastApplied = null
                }
                if (caption != lastApplied) {
                    applyCaptionToMetadata(caption)
                    lastApplied = caption
                }
                delay(280)
            }
        }
    }

    private fun applyCaptionToMetadata(caption: String?) {
        val p = player ?: return
        val idx = p.currentMediaItemIndex
        if (idx < 0) return
        val item = p.currentMediaItem ?: return
        val meta = item.mediaMetadata
        val baseArtist = meta.extras?.getString(EXTRA_BASE_ARTIST) ?: meta.artist?.toString().orEmpty()
        val targetArtist = caption ?: baseArtist
        if (meta.artist?.toString().orEmpty() == targetArtist && meta.subtitle?.toString().orEmpty() == caption.orEmpty()) return
        val newMeta = meta.buildUpon()
            .setArtist(targetArtist)
            .setSubtitle(caption)
            .build()
        val newItem = item.buildUpon().setMediaMetadata(newMeta).build()
        p.replaceMediaItem(idx, newItem)
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo): MediaSession? = mediaSession

    override fun onTaskRemoved(rootIntent: Intent?) {
        val p = mediaSession?.player
        if (p == null || !p.playWhenReady || p.mediaItemCount == 0 || p.playbackState == Player.STATE_ENDED) {
            stopSelf()
        }
    }

    override fun onDestroy() {
        captionMetadataJob?.cancel()
        serviceScope.cancel()
        CaptionManager.disable()
        mediaSession?.run {
            player.release()
            release()
        }
        mediaSession = null
        player = null
        super.onDestroy()
    }
}
