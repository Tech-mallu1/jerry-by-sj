package com.techmallu.jerry

import android.app.Notification
import android.service.notification.NotificationListenerService
import android.service.notification.StatusBarNotification

/** Reads new messages / notifications aloud (only the kinds you switched on). */
class JerryNotificationListener : NotificationListenerService() {

    private val recent = LinkedHashMap<String, Long>()

    companion object {
        @Volatile var instance: JerryNotificationListener? = null
        val MESSAGING = setOf(
            "com.whatsapp", "com.whatsapp.w4b", "org.thunderdog.challegram", "org.telegram.messenger",
            "org.telegram.messenger.web", "com.google.android.apps.messaging", "com.android.mms",
            "com.samsung.android.messaging", "com.facebook.orca", "com.instagram.android",
            "com.google.android.gm", "com.google.android.apps.dynamite", "org.thoughtcrime.securesms",
            "com.truecaller"
        )
    }

    private val messagingApps get() = MESSAGING

    override fun onListenerConnected() { instance = this }
    override fun onListenerDisconnected() { if (instance === this) instance = null }
    override fun onDestroy() { if (instance === this) instance = null; super.onDestroy() }

    override fun onNotificationPosted(sbn: StatusBarNotification?) {
        val s = sbn ?: return
        if (s.packageName == packageName) return
        val n = s.notification ?: return
        if (n.flags and Notification.FLAG_GROUP_SUMMARY != 0) return
        if (n.flags and Notification.FLAG_ONGOING_EVENT != 0) return
        val cat = n.category
        if (cat == Notification.CATEGORY_CALL || cat == Notification.CATEGORY_PROGRESS ||
            cat == Notification.CATEGORY_TRANSPORT || cat == Notification.CATEGORY_SERVICE ||
            cat == Notification.CATEGORY_SYSTEM || cat == Notification.CATEGORY_ALARM ||
            cat == Notification.CATEGORY_STATUS
        ) return

        val extras = n.extras
        val title = extras.getCharSequence(Notification.EXTRA_TITLE)?.toString()?.trim().orEmpty()
        val text = (extras.getCharSequence(Notification.EXTRA_BIG_TEXT)
            ?: extras.getCharSequence(Notification.EXTRA_TEXT))?.toString()?.trim().orEmpty()
        if (title.isEmpty() && text.isEmpty()) return

        // WhatsApp and friends re-post the same notification many times: say it once.
        val key = s.packageName + "|" + title + "|" + text
        val now = System.currentTimeMillis()
        synchronized(recent) {
            val last = recent[key]
            if (last != null && now - last < 20_000) return
            recent[key] = now
            if (recent.size > 60) recent.remove(recent.keys.first())
        }

        val isMessage = cat == Notification.CATEGORY_MESSAGE || s.packageName in messagingApps
        val ml = Regex("[\\u0D00-\\u0D7F]").containsMatchIn(title + text)
        val lang = if (ml && Speaker.mlAvailable) "ml" else Announcer.pickLang(this)

        if (isMessage) {
            if (!Prefs.flag(this, Prefs.ANN_MSGS, true)) return
            val preview = Prefs.flag(this, Prefs.ANN_PREVIEW, true) && text.isNotEmpty()
            val head = if (lang == "ml") "$title ൽ നിന്ന് സന്ദേശം." else "Message from $title."
            Announcer.say(this, if (preview) "$head ${text.take(160)}" else head, lang)
        } else {
            if (!Prefs.flag(this, Prefs.ANN_NOTIFS, false)) return
            val app = Apps.label(this, s.packageName)
            Announcer.say(this, listOf(app, title, text.take(100)).filter { it.isNotEmpty() }.joinToString(". "), lang)
        }
    }
}
