package com.techmallu.jerry

import android.Manifest
import android.content.Context
import android.content.pm.PackageManager
import android.media.AudioFormat
import android.media.AudioRecord
import android.media.MediaRecorder
import android.media.audiofx.AcousticEchoCanceler
import androidx.core.content.ContextCompat
import kotlin.math.abs
import kotlin.math.max

/**
 * Lets you interrupt Jerry while it is talking. While Jerry speaks, the mic level is watched (with echo
 * cancellation where the phone offers it). When something clearly louder than Jerry's own voice shows up,
 * speech stops and Jerry listens. Works best with earphones; on the speaker Jerry may hear itself.
 */
object BargeIn {
    @Volatile private var running = false
    private var thread: Thread? = null
    @Volatile private var pre: ByteArray? = null

    /** The last second or so of sound before the trigger (16 kHz, 16-bit, little endian), so the first words you said aren't lost. */
    fun takePreRoll(): ByteArray? { val p = pre; pre = null; return p }

    fun start(ctx: Context, onTrigger: () -> Unit) {
        if (running) return
        pre = null
        if (ContextCompat.checkSelfPermission(ctx, Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) return
        running = true
        thread = Thread {
            var ar: AudioRecord? = null
            var aec: AcousticEchoCanceler? = null
            try {
                val rate = 16000
                val min = AudioRecord.getMinBufferSize(rate, AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT)
                if (min <= 0) return@Thread
                ar = AudioRecord(MediaRecorder.AudioSource.VOICE_COMMUNICATION, rate,
                    AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT, min * 2)
                if (ar.state != AudioRecord.STATE_INITIALIZED) return@Thread
                if (AcousticEchoCanceler.isAvailable()) {
                    try { aec = AcousticEchoCanceler.create(ar.audioSessionId); aec?.enabled = true } catch (_: Exception) {}
                }
                ar.startRecording()
                val buf = ShortArray(rate / 25)                 // 40 ms
                val ringFrames = 30                             // 1.2 s of pre-roll
                val ring = Array(ringFrames) { ShortArray(buf.size) }
                var ringPos = 0
                var baseline = 0.0
                var frames = 0
                var loud = 0
                while (running) {
                    val n = ar.read(buf, 0, buf.size)
                    if (n <= 0) continue
                    var sum = 0.0
                    for (i in 0 until n) sum += abs(buf[i].toInt())
                    val level = sum / n
                    System.arraycopy(buf, 0, ring[ringPos], 0, n); ringPos = (ringPos + 1) % ringFrames
                    frames++
                    if (frames <= 15) { baseline = max(baseline, level); continue }      // first 0.6 s: Jerry's own voice
                    val trig = max(baseline * 2.5, 1800.0)
                    if (level > trig) loud++ else { loud = max(0, loud - 1); baseline = max(baseline * 0.995, level) }   // follows Jerry's own volume
                    if (loud >= 6) {                                                        // ~240 ms of clearly louder sound
                        val bytes = java.nio.ByteBuffer.allocate(ringFrames * buf.size * 2).order(java.nio.ByteOrder.LITTLE_ENDIAN)
                        for (k in 0 until ringFrames) for (v in ring[(ringPos + k) % ringFrames]) bytes.putShort(v)
                        pre = bytes.array()
                        running = false; onTrigger(); break
                    }
                }
            } catch (_: Throwable) {
            } finally {
                try { aec?.release() } catch (_: Exception) {}
                try { ar?.stop() } catch (_: Exception) {}
                try { ar?.release() } catch (_: Exception) {}
                running = false
            }
        }.also { it.isDaemon = true; it.start() }
    }

    fun stop() {
        running = false
        try { thread?.join(300) } catch (_: Exception) {}
        thread = null
    }
}
