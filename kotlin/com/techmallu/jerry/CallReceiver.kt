package com.techmallu.jerry

import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.os.Handler
import android.os.Looper
import android.telephony.TelephonyManager

/** Says who is calling, once, when the phone starts ringing. */
class CallReceiver : BroadcastReceiver() {

    companion object {
        private var number: String? = null
        private var announced = false
        private val main = Handler(Looper.getMainLooper())
    }

    override fun onReceive(ctx: Context, intent: Intent) {
        if (intent.action != TelephonyManager.ACTION_PHONE_STATE_CHANGED) return
        if (!Prefs.flag(ctx, Prefs.ANN_CALLS, true)) return
        when (intent.getStringExtra(TelephonyManager.EXTRA_STATE)) {
            TelephonyManager.EXTRA_STATE_RINGING -> {
                @Suppress("DEPRECATION")
                val n = intent.getStringExtra(TelephonyManager.EXTRA_INCOMING_NUMBER)
                if (!n.isNullOrBlank()) number = n
                if (announced) return
                announced = true
                // Android sends two RINGING broadcasts (the 2nd carries the number): wait briefly.
                val pr = goAsync()
                val app = ctx.applicationContext
                main.postDelayed({
                    val lang = Announcer.pickLang(app)
                    val name = Contacts.nameForNumber(app, number)
                    val spokenNumber = number?.filter { it.isDigit() }?.toCharArray()?.joinToString(" ")
                    val text = when {
                        name != null -> if (lang == "ml") "$name വിളിക്കുന്നു." else "Incoming call from $name."
                        !spokenNumber.isNullOrBlank() ->
                            if (lang == "ml") "ഒരു കോൾ വരുന്നു. നമ്പർ $spokenNumber." else "Incoming call from $spokenNumber."
                        else -> if (lang == "ml") "ഒരു കോൾ വരുന്നു." else "Incoming call."
                    }
                    Announcer.say(app, text, lang, urgent = true)
                    main.postDelayed({ try { pr.finish() } catch (_: Exception) {} }, 4000)
                }, 700)
            }
            TelephonyManager.EXTRA_STATE_OFFHOOK, TelephonyManager.EXTRA_STATE_IDLE -> {
                announced = false
                number = null
            }
        }
    }
}
