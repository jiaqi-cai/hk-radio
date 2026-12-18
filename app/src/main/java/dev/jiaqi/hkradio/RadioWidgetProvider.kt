package dev.jiaqi.hkradio

import android.app.PendingIntent
import android.appwidget.AppWidgetManager
import android.appwidget.AppWidgetProvider
import android.content.ComponentName
import android.content.Context
import android.content.Intent
import android.widget.RemoteViews
import androidx.media3.common.Player
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import com.google.common.util.concurrent.MoreExecutors

/** Home screen widget: current station, play state and a play/pause button. */
class RadioWidgetProvider : AppWidgetProvider() {

    companion object {
        private const val ACTION_TOGGLE = "dev.jiaqi.hkradio.action.WIDGET_TOGGLE"
        private const val ACTION_REFRESH = "dev.jiaqi.hkradio.action.WIDGET_REFRESH"

        fun requestUpdate(context: Context) {
            val mgr = AppWidgetManager.getInstance(context)
            val ids = mgr.getAppWidgetIds(ComponentName(context, RadioWidgetProvider::class.java))
            if (ids.isEmpty()) return
            val intent = Intent(context, RadioWidgetProvider::class.java)
                .setAction(ACTION_REFRESH)
                .setPackage(context.packageName)
            context.sendBroadcast(intent)
        }
    }

    override fun onUpdate(context: Context, appWidgetManager: AppWidgetManager, appWidgetIds: IntArray) {
        val pending = goAsync()
        bindController(context) { c ->
            appWidgetIds.forEach { updateWidget(context, appWidgetManager, it, c) }
            pending.finish()
        }
    }

    override fun onReceive(context: Context, intent: Intent) {
        when (intent.action) {
            ACTION_TOGGLE -> {
                val pending = goAsync()
                bindController(context) { c ->
                    if (c != null && c.currentMediaItem != null) {
                        if (c.isPlaying) c.pause() else c.play()
                        val mgr = AppWidgetManager.getInstance(context)
                        val ids = mgr.getAppWidgetIds(ComponentName(context, RadioWidgetProvider::class.java))
                        ids.forEach { updateWidget(context, mgr, it, c) }
                    } else {
                        context.startActivity(
                            Intent(context, MainActivity::class.java)
                                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                        )
                    }
                    pending.finish()
                }
            }
            ACTION_REFRESH -> {
                val pending = goAsync()
                bindController(context) { c ->
                    val mgr = AppWidgetManager.getInstance(context)
                    val ids = mgr.getAppWidgetIds(ComponentName(context, RadioWidgetProvider::class.java))
                    ids.forEach { updateWidget(context, mgr, it, c) }
                    pending.finish()
                }
            }
            else -> super.onReceive(context, intent)
        }
    }

    private fun bindController(context: Context, onReady: (MediaController?) -> Unit) {
        // BroadcastReceiver contexts cannot bind services; use the application context.
        val app = context.applicationContext
        val token = SessionToken(app, ComponentName(app, PlaybackService::class.java))
        val future = MediaController.Builder(app, token).buildAsync()
        future.addListener({
            val c = try {
                future.get()
            } catch (_: Throwable) {
                null
            }
            try {
                onReady(c)
            } finally {
                try {
                    c?.release()
                } catch (_: Throwable) {
                }
            }
        }, MoreExecutors.directExecutor())
    }

    private fun updateWidget(context: Context, mgr: AppWidgetManager, id: Int, c: MediaController?) {
        val views = RemoteViews(context.packageName, R.layout.widget_radio)
        val item = c?.currentMediaItem
        val meta = item?.mediaMetadata
        val title = meta?.title?.toString()?.takeIf { it.isNotBlank() } ?: "HK Radio"
        val buffering = c?.playbackState == Player.STATE_BUFFERING
        val playing = c?.isPlaying == true
        val hasItem = item != null
        val subtitle = when {
            !hasItem -> "Tap to open HK Radio"
            buffering -> "Buffering…"
            playing -> "Playing · Tap to open"
            else -> "Paused · Tap to play"
        }
        views.setTextViewText(R.id.widget_title, title)
        views.setTextViewText(R.id.widget_subtitle, subtitle)
        views.setImageViewResource(
            R.id.widget_toggle,
            if (playing || buffering) R.drawable.ic_widget_pause else R.drawable.ic_widget_play
        )
        val flags = PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        val open = PendingIntent.getActivity(
            context,
            0,
            Intent(context, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            flags
        )
        val toggle = PendingIntent.getBroadcast(
            context,
            1,
            Intent(context, RadioWidgetProvider::class.java)
                .setAction(ACTION_TOGGLE)
                .setPackage(context.packageName),
            flags
        )
        views.setOnClickPendingIntent(R.id.widget_root, open)
        views.setOnClickPendingIntent(R.id.widget_title, open)
        views.setOnClickPendingIntent(R.id.widget_subtitle, open)
        views.setOnClickPendingIntent(R.id.widget_toggle, toggle)
        mgr.updateAppWidget(id, views)
    }
}
