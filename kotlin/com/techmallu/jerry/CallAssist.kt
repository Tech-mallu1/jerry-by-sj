package com.techmallu.jerry

import android.content.Context
import android.os.Handler
import android.os.Looper

/**
 * After Jerry places a call: turn the speaker on and/or start the dialer's own recording by pressing its buttons.
 * (Android does not let an ordinary app record the other person, so recording uses the Record button of the phone's dialer, if it has one.)
 */
object CallAssist {
    private val ui = Handler(Looper.getMainLooper())

    fun after(ctx: Context, speaker: Boolean, record: Boolean) {
        val svc = JerryAccessibilityService.instance
        if (svc == null) { ClaudeApp.say(ctx, "Turn on Jerry's accessibility service to use speaker or recording on calls."); return }
        ui.postDelayed({
            fun recordNow() {
                if (!record) return
                svc.waitAndClick(listOf("Record", "Record call", "Start recording", "Call recording", "Recorder"), null, false, 12_000, 500) { ok ->
                    if (!ok) ClaudeApp.say(ctx, "I couldn't find the Record button in your dialer. This phone's dialer may not record calls.")
                }
            }
            if (speaker) {
                svc.waitAndClick(listOf("Speaker", "Speakerphone", "Loudspeaker"), null, false, 20_000, 500) { ok ->
                    if (!ok) ClaudeApp.say(ctx, "I couldn't find the Speaker button.")
                    ui.postDelayed({ recordNow() }, 1200)
                }
            } else recordNow()
        }, 3500)
    }
}
