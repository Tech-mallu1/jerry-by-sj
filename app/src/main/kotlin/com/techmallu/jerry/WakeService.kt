package com.techmallu.jerry

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.media.AudioManager
import android.media.MediaPlayer
import android.media.RingtoneManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import android.os.VibrationEffect
import android.os.Vibrator
import androidx.core.app.NotificationCompat
import androidx.core.app.ServiceCompat
import java.util.Calendar

/**
 * Rings, then wakes you up properly: greeting, time, weather, messages and notifications.
 * Stops when you press Dismiss, or snoozes itself a few times if you do nothing.
 */
class WakeService : Service() {

    companion object {
        const val ACTION_START = "com.techmallu.jerry.WAKE_START"
        const val ACTION_DISMISS = "com.techmallu.jerry.WAKE_DISMISS"
        const val ACTION_SNOOZE = "com.techmallu.jerry.WAKE_SNOOZE"
        private const val CHANNEL = "jerry_alarm"
        private const val NOTIF_ID = 42
        private const val RING_FIRST_MS = 18_000L
        private const val MAX_AUTO_SNOOZE = 3
        @Volatile var running = false
    }

    private val main = Handler(Looper.getMainLooper())
    private var player: MediaPlayer? = null
    private var wakeLock: PowerManager.WakeLock? = null
    private var kind = "alarm"
    private var stopped = false

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_DISMISS -> { Prefs.setLong(this, "auto_snooze", 0); finishAll(); return START_NOT_STICKY }
            ACTION_SNOOZE -> { JerryAlarms.snooze(this, 10); finishAll(); return START_NOT_STICKY }
        }
        if (running) return START_NOT_STICKY
        running = true
        stopped = false
        kind = intent?.getStringExtra("kind") ?: "alarm"
        try {
            val type = if (Build.VERSION.SDK_INT >= 29) ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK else 0
            ServiceCompat.startForeground(this, NOTIF_ID, buildNotification(), type)
        } catch (_: Exception) {
            running = false; stopSelf(); return START_NOT_STICKY
        }
        val pm = getSystemService(Context.POWER_SERVICE) as PowerManager
        wakeLock = pm.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "jerry:wake").apply { acquire(10 * 60_000L) }
        try {
            startActivity(Intent(this, WakeActivity::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        } catch (_: Exception) {}
        ring()
        // after the first ring: stop the sound and talk
        main.postDelayed({ if (!stopped) { stopRing(); brief() } }, if (kind == "timer") 12_000L else RING_FIRST_MS)
        return START_NOT_STICKY
    }

    private fun buildNotification(): Notification {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= 26) {
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL, "Jerry alarm", NotificationManager.IMPORTANCE_HIGH).apply { setSound(null, null) }
            )
        }
        val flags = PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT
        val full = PendingIntent.getActivity(this, 5, Intent(this, WakeActivity::class.java), flags)
        val dismiss = PendingIntent.getService(this, 6, Intent(this, WakeService::class.java).setAction(ACTION_DISMISS), flags)
        val snooze = PendingIntent.getService(this, 7, Intent(this, WakeService::class.java).setAction(ACTION_SNOOZE), flags)
        return NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_jerry)
            .setContentTitle(if (kind == "timer") "Jerry timer" else "Jerry alarm")
            .setContentText("Tap to open")
            .setCategory(NotificationCompat.CATEGORY_ALARM)
            .setPriority(NotificationCompat.PRIORITY_MAX)
            .setFullScreenIntent(full, true)
            .setContentIntent(full)
            .addAction(0, "Dismiss", dismiss)
            .addAction(0, "Snooze 10 min", snooze)
            .setOngoing(true)
            .build()
    }

    // ------------------------------------------------------------ ringing
    @Suppress("DEPRECATION")
    private fun ring() {
        try {
            val uri = RingtoneManager.getDefaultUri(RingtoneManager.TYPE_ALARM)
                ?: RingtoneManager.getDefaultUri(RingtoneManager.TYPE_RINGTONE)
            val mp = MediaPlayer()
            mp.setDataSource(this, uri)
            mp.setAudioAttributes(
                AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_ALARM)
                    .setContentType(AudioAttributes.CONTENT_TYPE_SONIFICATION).build()
            )
            mp.isLooping = true
            mp.prepare()
            mp.start()
            player = mp
        } catch (_: Exception) {}
        try {
            val v = getSystemService(Context.VIBRATOR_SERVICE) as Vibrator
            val pattern = longArrayOf(0, 700, 500)
            if (Build.VERSION.SDK_INT >= 26) v.vibrate(VibrationEffect.createWaveform(pattern, 0))
            else v.vibrate(pattern, 0)
        } catch (_: Exception) {}
    }

    private fun stopRing() {
        try { player?.stop() } catch (_: Exception) {}
        try { player?.release() } catch (_: Exception) {}
        player = null
        try { (getSystemService(Context.VIBRATOR_SERVICE) as Vibrator).cancel() } catch (_: Exception) {}
    }

    // ------------------------------------------------------------ greeting
    private fun brief() {
        if (stopped) return
        if (kind == "timer") {
            val lang = Announcer.pickLang(this)
            val say = if (lang == "ml") "നിങ്ങളുടെ ടൈമർ കഴിഞ്ഞു." else "Your timer is done."
            Speaker.speak(this, say, lang) { main.postDelayed({ if (!stopped) finishAll() }, 3000) }
            return
        }
        Thread {
            val parts = try { Briefing.build(this) } catch (_: Exception) { null }
            main.post {
                if (stopped) return@post
                val lang = Announcer.pickLang(this)
                val list = parts?.takeIf { it.isNotEmpty() }
                    ?: listOf(if (lang == "ml") "സുപ്രഭാതം." else "Good morning.")
                speakAll(list, lang, 0)
            }
        }.start()
    }

    private fun speakAll(parts: List<String>, lang: String, i: Int) {
        if (stopped) return
        if (i >= parts.size) { afterBriefing(lang); return }
        val (text, l) = splitLang(parts[i], lang)
        Speaker.speak(this, text, l) { speakAll(parts, lang, i + 1) }
    }

    /** Parts may be tagged "ml:" / "en:" when a message is in the other language. */
    private fun splitLang(p: String, def: String): Pair<String, String> = when {
        p.startsWith("ml:") -> p.substring(3) to "ml"
        p.startsWith("en:") -> p.substring(3) to "en"
        else -> p to def
    }

    private fun afterBriefing(lang: String) {
        // still not dismissed? ring again in 5 minutes, up to a few times
        val n = Prefs.long(this, "auto_snooze", 0).toInt()
        if (n < MAX_AUTO_SNOOZE) {
            Prefs.setLong(this, "auto_snooze", (n + 1).toLong())
            val say = if (lang == "ml") "ഞാൻ അഞ്ച് മിനിറ്റിൽ വീണ്ടും വിളിക്കാം. ഡിസ്മിസ് അമർത്തിയാൽ നിർത്താം."
            else "I'll wake you again in five minutes. Press dismiss to stop."
            Speaker.speak(this, say, lang) {
                JerryAlarms.snooze(this, 5)
                main.postDelayed({ finishAll() }, 1500)
            }
        } else {
            Prefs.setLong(this, "auto_snooze", 0)
            finishAll()
        }
    }

    private fun finishAll() {
        if (stopped && !running) return
        stopped = true
        main.removeCallbacksAndMessages(null)
        stopRing()
        Speaker.stop()
        try { wakeLock?.release() } catch (_: Exception) {}
        wakeLock = null
        sendBroadcast(Intent(WakeActivity.ACTION_CLOSE).setPackage(packageName))
        running = false
        stopForeground(true)
        stopSelf()
    }

    override fun onDestroy() {
        stopped = true
        running = false
        stopRing()
        try { wakeLock?.release() } catch (_: Exception) {}
        super.onDestroy()
    }
}

/** Builds what Jerry says when it wakes you up. */
object Briefing {
    fun build(ctx: Context): List<String> {
        val lang = Announcer.pickLang(ctx)
        val name = Prefs.str(ctx, "user_name", "Sai").ifBlank { "Sai" }
        val c = Calendar.getInstance()
        val h = c.get(Calendar.HOUR_OF_DAY)
        val out = ArrayList<String>()
        val greet = if (lang == "ml") {
            when { h < 12 -> "സുപ്രഭാതം"; h < 17 -> "ശുഭ ഉച്ച"; else -> "ശുഭ സായാഹ്നം" }
        } else {
            when { h < 12 -> "Good morning"; h < 17 -> "Good afternoon"; else -> "Good evening" }
        }
        val time = JerryAlarms.fmt(h, c.get(Calendar.MINUTE))
        out.add(if (lang == "ml") "$greet $name. സമയം $time ആണ്." else "$greet $name. It's $time.")

        try {
            WeatherFetcher.reportText(ctx, lang)?.let { if (it.isNotBlank()) out.add(it) }
        } catch (_: Exception) {}

        out.addAll(notificationLines(ctx, lang))
        out.add(if (lang == "ml") "നല്ലൊരു ദിവസം ആശംസിക്കുന്നു." else "Have a great day!")
        return out
    }

    private fun notificationLines(ctx: Context, lang: String): List<String> {
        val svc = JerryNotificationListener.instance
        if (svc == null) {
            return listOf(
                if (lang == "ml") "നോട്ടിഫിക്കേഷൻ വായിക്കാൻ ആക്സസ് ഓൺ ചെയ്യൂ."
                else "Turn on notification access and I can read your messages too."
            )
        }
        val msgs = ArrayList<String>()
        var others = 0
        try {
            for (s in svc.activeNotifications ?: emptyArray()) {
                if (s.packageName == ctx.packageName) continue
                val n = s.notification ?: continue
                if (n.flags and Notification.FLAG_GROUP_SUMMARY != 0) continue
                if (n.flags and Notification.FLAG_ONGOING_EVENT != 0) continue
                val ex = n.extras
                val title = ex.getCharSequence(Notification.EXTRA_TITLE)?.toString()?.trim().orEmpty()
                val text = (ex.getCharSequence(Notification.EXTRA_BIG_TEXT) ?: ex.getCharSequence(Notification.EXTRA_TEXT))
                    ?.toString()?.trim().orEmpty()
                if (title.isEmpty() && text.isEmpty()) continue
                val isMsg = n.category == Notification.CATEGORY_MESSAGE || s.packageName in JerryNotificationListener.MESSAGING
                if (isMsg) {
                    val body = text.take(110)
                    val isMl = Regex("[\\u0D00-\\u0D7F]").containsMatchIn(title + text) && Speaker.mlAvailable
                    msgs.add(
                        when {
                            isMl -> "ml:$title ൽ നിന്ന്: $body"
                            lang == "ml" -> "en:From $title: $body"
                            else -> "From $title: $body"
                        }
                    )
                } else others++
            }
        } catch (_: Exception) {}
        val out = ArrayList<String>()
        if (msgs.isEmpty() && others == 0) {
            out.add(if (lang == "ml") "പുതിയ സന്ദേശങ്ങളോ നോട്ടിഫിക്കേഷനുകളോ ഇല്ല." else "You have no new messages or notifications.")
            return out
        }
        if (msgs.isNotEmpty()) {
            out.add(
                if (lang == "ml") "നിങ്ങൾക്ക് ${msgs.size} സന്ദേശങ്ങൾ ഉണ്ട്."
                else "You have ${msgs.size} message${if (msgs.size == 1) "" else "s"}."
            )
            out.addAll(msgs.take(5))
        }
        if (others > 0) {
            out.add(
                if (lang == "ml") "കൂടാതെ $others മറ്റ് നോട്ടിഫിക്കേഷനുകൾ."
                else "And $others other notification${if (others == 1) "" else "s"}."
            )
        }
        return out
    }
}
