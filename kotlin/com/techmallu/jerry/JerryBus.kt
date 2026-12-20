package com.techmallu.jerry

import android.os.Handler
import android.os.Looper
import java.util.concurrent.CopyOnWriteArrayList

enum class JState { IDLE, LISTENING, THINKING, SPEAKING }

/** Shared state between the voice service and the UI (orb, overlay, main screen). */
object JerryBus {
    @Volatile var state: JState = JState.IDLE
    @Volatile var level: Float = 0f
    @Volatile var heard: String = ""
    @Volatile var reply: String = ""
    val history = ArrayList<String>()

    private val subs = CopyOnWriteArrayList<() -> Unit>()
    private val main = Handler(Looper.getMainLooper())

    fun subscribe(f: () -> Unit) { subs.addIfAbsent(f) }
    fun unsubscribe(f: () -> Unit) { subs.remove(f) }
    private fun notifyAll() = main.post { for (s in subs) s() }

    fun changeState(s: JState) {
        state = s
        if (s != JState.LISTENING) level = 0f
        notifyAll()
    }

    fun heard(text: String) {
        heard = text
        notifyAll()
    }

    fun commit(text: String) {
        heard = text
        synchronized(history) { history.add("You: $text"); trim() }
        notifyAll()
    }

    fun reply(text: String) {
        reply = text
        synchronized(history) { history.add("Jerry: $text"); trim() }
        notifyAll()
    }

    fun clearSession() {
        heard = ""; reply = ""
        notifyAll()
    }

    private fun trim() { while (history.size > 6) history.removeAt(0) }
}
