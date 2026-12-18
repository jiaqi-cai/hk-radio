package dev.jiaqi.hkradio

import android.app.PendingIntent
import android.content.ComponentName
import android.content.Intent
import android.graphics.drawable.Icon
import android.os.Build
import android.service.quicksettings.Tile
import android.service.quicksettings.TileService
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import com.google.common.util.concurrent.ListenableFuture
import com.google.common.util.concurrent.MoreExecutors

/** Quick Settings tile: shows playback state, tap toggles play/pause or opens the app. */
class RadioTileService : TileService() {

    private var controller: MediaController? = null
    private var future: ListenableFuture<MediaController>? = null

    private val listener = object : Player.Listener {
        override fun onIsPlayingChanged(isPlaying: Boolean) = refresh()
        override fun onPlaybackStateChanged(playbackState: Int) = refresh()
        override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) = refresh()
        override fun onMediaMetadataChanged(mediaMetadata: MediaMetadata) = refresh()
    }

    override fun onStartListening() {
        super.onStartListening()
        refresh()
        connect()
    }

    private fun connect() {
        if (controller != null || future != null) return
        val token = SessionToken(this, ComponentName(this, PlaybackService::class.java))
        val f = MediaController.Builder(this, token).buildAsync()
        future = f
        f.addListener({
            future = null
            runCatching {
                val c = f.get()
                controller = c
                c.addListener(listener)
                refresh()
            }
        }, MoreExecutors.directExecutor())
    }

    private fun disconnect() {
        controller?.removeListener(listener)
        controller?.release()
        controller = null
    }

    override fun onStopListening() {
        disconnect()
        super.onStopListening()
    }

    override fun onDestroy() {
        disconnect()
        super.onDestroy()
    }

    override fun onClick() {
        val c = controller
        if (c == null || c.currentMediaItem == null) {
            openApp()
            return
        }
        if (c.isPlaying) c.pause() else c.play()
        refresh()
    }

    private fun openApp() {
        val intent = Intent(this, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        if (isLocked) {
            unlockAndRun { launch(intent) }
        } else {
            launch(intent)
        }
    }

    private fun launch(intent: Intent) {
        if (Build.VERSION.SDK_INT >= 34) {
            val pi = PendingIntent.getActivity(
                this,
                0,
                intent,
                PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
            )
            startActivityAndCollapse(pi)
        } else {
            @Suppress("DEPRECATION")
            startActivityAndCollapse(intent)
        }
    }

    private fun refresh() {
        val tile = qsTile ?: return
        val c = controller
        val hasItem = c?.currentMediaItem != null
        val buffering = c?.playbackState == Player.STATE_BUFFERING
        val playing = c?.isPlaying == true || buffering
        tile.state = if (playing) Tile.STATE_ACTIVE else Tile.STATE_INACTIVE
        tile.label = "HK Radio"
        tile.icon = Icon.createWithResource(this, R.drawable.ic_stat_radio)
        tile.subtitle = when {
            !hasItem -> "Tap to open"
            buffering -> "Buffering…"
            c?.isPlaying == true -> "Playing"
            else -> "Paused"
        }
        tile.updateTile()
    }
}
