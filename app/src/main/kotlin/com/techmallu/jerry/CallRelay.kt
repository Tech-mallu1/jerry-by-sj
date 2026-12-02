package com.techmallu.jerry

import android.app.AlarmManager
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.app.Application
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.ServiceInfo
import android.media.AudioManager
import android.media.MediaPlayer
import android.media.MediaRecorder
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.IBinder
import android.telecom.TelecomManager
import android.telephony.TelephonyManager
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * Scheduled voice-relay call: at the chosen time Jerry rings the contact, waits for them to pick up,
 * says who it is and that the call is recorded, reads your message through the speakerphone, records
 * the answer, hangs up, and plays the answer to you when you next unlock the phone.
 *
 * Honest limits: Android may silence the mic during a call for ordinary apps, and the speaker-to-mic
 * path depends on the phone. Run a test call to a friend first. Reliable background start needs Device Owner.
 */
object CallRelay {
    private const val JOBS = "relay_jobs"
    private const val REPLIES = "relay_replies"
    const val ACTION = "com.techmallu.jerry.RELAY_FIRE"

    fun schedule(ctx: Context, name: String, phone: String, hour: Int, minute: Int, message: String,
                 via: String = "phone", video: Boolean = false): Boolean = try {
        val id = (System.currentTimeMillis() % 100000).toInt() + 20000
        val c = java.util.Calendar.getInstance().apply {
            set(java.util.Calendar.HOUR_OF_DAY, hour); set(java.util.Calendar.MINUTE, minute)
            set(java.util.Calendar.SECOND, 0); set(java.util.Calendar.MILLISECOND, 0)
            if (timeInMillis <= System.currentTimeMillis() + 1000) add(java.util.Calendar.DAY_OF_YEAR, 1)
        }
        val jobs = JSONArray(Prefs.str(ctx, JOBS, "[]"))
        jobs.put(JSONObject().put("id", id).put("name", name).put("phone", phone).put("msg", message).put("via", via).put("video", video).put("at", c.timeInMillis))
        Prefs.setStr(ctx, JOBS, jobs.toString())
        setAlarm(ctx, id, c.timeInMillis)
        true
    } catch (_: Throwable) { false }

    private fun setAlarm(ctx: Context, id: Int, at: Long) {
        val am = ctx.getSystemService(Context.ALARM_SERVICE) as AlarmManager
        val show = PendingIntent.getActivity(ctx, 78, Intent(ctx, MainActivity::class.java), PendingIntent.FLAG_IMMUTABLE)
        val fire = PendingIntent.getBroadcast(ctx, id, Intent(ctx, ScheduledCallReceiver::class.java).setAction(ACTION).putExtra("id", id),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        am.setAlarmClock(AlarmManager.AlarmClockInfo(at, show), fire)
    }

    /** After a reboot the alarms are gone; put the future ones back. */
    fun rescheduleAll(ctx: Context) {
        try {
            val jobs = JSONArray(Prefs.str(ctx, JOBS, "[]"))
            for (i in 0 until jobs.length()) {
                val o = jobs.getJSONObject(i)
                if (o.getLong("at") > System.currentTimeMillis()) setAlarm(ctx, o.getInt("id"), o.getLong("at"))
            }
        } catch (_: Throwable) {}
    }

    fun take(ctx: Context, id: Int): JSONObject? {
        val jobs = JSONArray(Prefs.str(ctx, JOBS, "[]"))
        var found: JSONObject? = null
        val keep = JSONArray()
        for (i in 0 until jobs.length()) {
            val o = jobs.getJSONObject(i)
            if (o.getInt("id") == id) found = o else keep.put(o)
        }
        Prefs.setStr(ctx, JOBS, keep.toString())
        return found
    }

    fun pendingText(ctx: Context): String {
        val jobs = JSONArray(Prefs.str(ctx, JOBS, "[]"))
        if (jobs.length() == 0) return "No relay calls are scheduled."
        val sb = StringBuilder()
        for (i in 0 until jobs.length()) {
            val o = jobs.getJSONObject(i)
            val c = java.util.Calendar.getInstance().apply { timeInMillis = o.getLong("at") }
            sb.append(o.getString("name")).append(" at ").append(JerryAlarms.fmt(c.get(java.util.Calendar.HOUR_OF_DAY), c.get(java.util.Calendar.MINUTE))).append("\n")
        }
        return sb.toString().trim()
    }

    fun addReply(ctx: Context, name: String, file: String) {
        val arr = JSONArray(Prefs.str(ctx, REPLIES, "[]"))
        arr.put(JSONObject().put("name", name).put("file", file).put("played", false).put("t", System.currentTimeMillis()))
        Prefs.setStr(ctx, REPLIES, arr.toString())
    }

    private fun unplayed(ctx: Context): List<Pair<Int, JSONObject>> {
        val arr = JSONArray(Prefs.str(ctx, REPLIES, "[]"))
        val out = ArrayList<Pair<Int, JSONObject>>()
        for (i in 0 until arr.length()) { val o = arr.getJSONObject(i); if (!o.optBoolean("played") && File(o.getString("file")).exists()) out.add(Pair(i, o)) }
        return out
    }

    fun unplayedCount(ctx: Context) = unplayed(ctx).size

    /** Says who replied, then plays each recording. [done] gets false if there was nothing to play. */
    fun playReplies(ctx: Context, done: ((Boolean) -> Unit)? = null) {
        val list = unplayed(ctx)
        if (list.isEmpty()) { done?.invoke(false); return }
        Thread {
            for ((idx, o) in list) {
                val latch = CountDownLatch(1)
                Speaker.speak(ctx, "Reply from " + o.getString("name") + ".", "en") { latch.countDown() }
                latch.await(15, TimeUnit.SECONDS)
                val end = CountDownLatch(1)
                try {
                    val mp = MediaPlayer()
                    mp.setDataSource(o.getString("file"))
                    mp.setOnCompletionListener { it.release(); end.countDown() }
                    mp.setOnErrorListener { p, _, _ -> p.release(); end.countDown(); true }
                    mp.prepare(); mp.start()
                    end.await(90, TimeUnit.SECONDS)
                } catch (_: Throwable) {}
                val arr = JSONArray(Prefs.str(ctx, REPLIES, "[]"))
                arr.getJSONObject(idx).put("played", true)
                Prefs.setStr(ctx, REPLIES, arr.toString())
            }
            done?.invoke(true)
        }.start()
    }

    private var unlockReg = false

    /** USER_PRESENT cannot be declared in the manifest on modern Android, so it is registered at runtime. */
    fun registerUnlock(app: Application) {
        if (unlockReg) return
        unlockReg = true
        ContextCompat.registerReceiver(app, object : BroadcastReceiver() {
            override fun onReceive(c: Context, i: Intent) {
                val n = unplayedCount(c)
                if (n > 0 && Prefs.flag(c, "relay_unlock_play", true)) {
                    Speaker.speak(c, "You have $n voice ${if (n == 1) "reply" else "replies"}. Playing now.", "en") { playReplies(c) }
                }
            }
        }, IntentFilter(Intent.ACTION_USER_PRESENT), ContextCompat.RECEIVER_NOT_EXPORTED)
    }
}

class ScheduledCallReceiver : BroadcastReceiver() {
    override fun onReceive(ctx: Context, intent: Intent) {
        val id = intent.getIntExtra("id", -1)
        val job = CallRelay.take(ctx, id) ?: return
        try {
            ContextCompat.startForegroundService(ctx, Intent(ctx, CallRelayService::class.java)
                .putExtra("name", job.getString("name")).putExtra("phone", job.getString("phone")).putExtra("msg", job.getString("msg"))
                .putExtra("via", job.optString("via", "phone")).putExtra("video", job.optBoolean("video")))
        } catch (_: Throwable) {
            // Android refused a background start. Fall back to a notification-free apology on the next unlock.
            CallRelay.addReply(ctx, job.getString("name") + " (call could not start)", "")
        }
    }
}

class CallRelayService : Service() {
    override fun onBind(i: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val name = intent?.getStringExtra("name") ?: ""
        val phone = intent?.getStringExtra("phone") ?: ""
        val msg = intent?.getStringExtra("msg") ?: ""
        val via = intent?.getStringExtra("via") ?: "phone"
        val video = intent?.getBooleanExtra("video", false) ?: false
        val inform = intent?.getStringExtra("mode") == "inform"
        val lang = intent?.getStringExtra("lang") ?: "en"
        startAsForeground()
        if (via == "whatsapp" || via == "telegram") {
            Thread { appCall(name, phone, via, video) }.start()
            return START_NOT_STICKY
        }
        Thread { try { relay(name, phone, msg, inform, lang) } finally { stopForeground(true); stopSelf() } }.start()
        return START_NOT_STICKY
    }

    private fun startAsForeground() {
        val nm = getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
        if (Build.VERSION.SDK_INT >= 26) nm.createNotificationChannel(NotificationChannel("relay", "Relay call", NotificationManager.IMPORTANCE_LOW))
        val n: Notification = Notification.Builder(this, "relay").setContentTitle("Jerry is making a scheduled call")
            .setSmallIcon(android.R.drawable.sym_action_call).build()
        if (Build.VERSION.SDK_INT >= 29) startForeground(4242, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE)
        else startForeground(4242, n)
    }

    /** WhatsApp / Telegram X call: wake the screen, then drive the app through screen access. */
    @Suppress("DEPRECATION")
    private fun appCall(name: String, phone: String, via: String, video: Boolean) {
        val ctx = applicationContext
        try {
            val pm = getSystemService(Context.POWER_SERVICE) as android.os.PowerManager
            pm.newWakeLock(android.os.PowerManager.SCREEN_BRIGHT_WAKE_LOCK or android.os.PowerManager.ACQUIRE_CAUSES_WAKEUP, "jerry:appcall").acquire(60_000)
            if (Priv.hasRoot()) Priv.su("wm dismiss-keyguard")         // only helps when there is no secure lock
            Thread.sleep(1500)
        } catch (_: Throwable) {}
        val a = JSONObject().put("kind", if (via == "telegram") "tg_call" else "wa_call")
            .put("name", name).put("phone", phone).put("video", video)
        android.os.Handler(android.os.Looper.getMainLooper()).post {
            Actions.run(ctx, a) { ok ->
                if (!ok) Speaker.speak(ctx, "I couldn't start the scheduled " + (if (via == "telegram") "Telegram" else "WhatsApp") + " call to $name. The phone may have been locked.", "en")
                stopForeground(true); stopSelf()
            }
        }
    }

    @Suppress("DEPRECATION")
    private fun relay(name: String, phone: String, msg: String, inform: Boolean = false, lang: String = "en") {
        val ctx = applicationContext
        val tm = getSystemService(Context.TELECOM_SERVICE) as TelecomManager
        val phoneMgr = getSystemService(Context.TELEPHONY_SERVICE) as TelephonyManager
        val audio = getSystemService(Context.AUDIO_SERVICE) as AudioManager
        try {
            tm.placeCall(Uri.fromParts("tel", phone, null), Bundle())
        } catch (t: Throwable) { CallRelay.addReply(ctx, "$name (call failed)", ""); return }
        if (msg.isBlank()) return                       // a plain scheduled call: nothing to say or record

        // Wait for pickup. With root we can read the call state; without it we wait a fixed ring time.
        var live = false
        val ring = Prefs.long(ctx, "relay_ring_secs", 22L)
        var seenOffhook = false
        val start = System.currentTimeMillis()
        while (System.currentTimeMillis() - start < 60000) {
            Thread.sleep(1000)
            val st = try { phoneMgr.callState } catch (_: Throwable) { TelephonyManager.CALL_STATE_IDLE }
            if (st == TelephonyManager.CALL_STATE_OFFHOOK) seenOffhook = true
            if (seenOffhook && st == TelephonyManager.CALL_STATE_IDLE) return          // they declined or it dropped
            if (seenOffhook) {
                if (Priv.hasRoot()) {
                    val d = Priv.su("dumpsys telecom")?.second ?: ""
                    if (Regex("(?i)state[= ]+ACTIVE").containsMatchIn(d)) { live = true; break }
                } else if (System.currentTimeMillis() - start > ring * 1000) { live = true; break }
            }
        }
        if (!live) { endCall(tm); return }

        // Make the call loud and the mic open: the other person hears Jerry through the speakerphone mic,
        // and the recording hears them through the speaker.
        val saved = intArrayOf(audio.getStreamVolume(AudioManager.STREAM_VOICE_CALL), audio.getStreamVolume(AudioManager.STREAM_MUSIC))
        try {
            audio.isSpeakerphoneOn = true
            audio.isMicrophoneMute = false
            audio.setStreamVolume(AudioManager.STREAM_VOICE_CALL, audio.getStreamMaxVolume(AudioManager.STREAM_VOICE_CALL), 0)
            audio.setStreamVolume(AudioManager.STREAM_MUSIC, audio.getStreamMaxVolume(AudioManager.STREAM_MUSIC), 0)
        } catch (_: Throwable) {}
        Speaker.inCall = true
        fun restore() {
            Speaker.inCall = false
            try {
                audio.isSpeakerphoneOn = false
                audio.setStreamVolume(AudioManager.STREAM_VOICE_CALL, saved[0], 0)
                audio.setStreamVolume(AudioManager.STREAM_MUSIC, saved[1], 0)
            } catch (_: Throwable) {}
        }
        Thread.sleep(1200)
        if (inform) {                                     // a short spoken update, no recording, then hang up
            val done = CountDownLatch(1)
            Speaker.speak(ctx, msg, lang) { done.countDown() }
            done.await(60, TimeUnit.SECONDS)
            Thread.sleep(1500)
            endCall(tm)
            restore()
            return
        }
        val say = "Hello. This is Jerry, Sai's voice assistant. This call is being recorded. Here is the message. $msg. " +
            "Please say your reply after the beep."
        val spoken = CountDownLatch(1)
        Speaker.speak(ctx, say, "en") { spoken.countDown() }
        spoken.await(60, TimeUnit.SECONDS)

        val dir = File(ctx.filesDir, "relay").apply { mkdirs() }
        val f = File(dir, "reply-" + System.currentTimeMillis() + ".m4a")
        var recorded = false
        try {
            val r = MediaRecorder()
            r.setAudioSource(MediaRecorder.AudioSource.VOICE_RECOGNITION)   // no echo cancelling: keeps the speakerphone sound
            r.setOutputFormat(MediaRecorder.OutputFormat.MPEG_4)
            r.setAudioEncoder(MediaRecorder.AudioEncoder.AAC)
            r.setAudioSamplingRate(44100); r.setAudioEncodingBitRate(128000)
            r.setOutputFile(f.absolutePath)
            r.prepare(); r.start()
            Thread.sleep(25000)
            r.stop(); r.release()
            recorded = f.length() > 2000
        } catch (_: Throwable) {}
        Speaker.speak(ctx, "Thank you. Goodbye.", "en")
        Thread.sleep(3000)
        endCall(tm)
        restore()
        CallRelay.addReply(ctx, name, if (recorded) f.absolutePath else "")
    }

    @Suppress("DEPRECATION")
    private fun endCall(tm: TelecomManager) {
        try { if (!tm.endCall()) Priv.su("input keyevent 6") } catch (_: Throwable) { Priv.su("input keyevent 6") }
    }
}
