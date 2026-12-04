package com.techmallu.jerry

import android.content.Context
import org.json.JSONArray
import org.vosk.Model
import org.vosk.Recognizer
import org.vosk.SpeakerModel
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.util.zip.ZipInputStream

/**
 * Voice lock: with it on, Jerry ignores every sentence that is not in the owner's voice.
 * How: Vosk's small speaker model turns the sound of each sentence into a 128-number "voice print"; it is compared with the print
 * learned from three of your sentences (cosine distance). The sound never leaves the phone. Needs the speaker model (about 13 MB,
 * downloaded once) and the wake-word speech model. If a sentence has no recorded sound to check, it is let through.
 */
object VoiceLock {
    private const val NAME = "vosk-model-spk-0.4"
    private const val URL_ZIP = "https://alphacephei.com/vosk/models/$NAME.zip"
    const val SAMPLES = 3
    private const val MIN_BYTES = 16000 * 2 * 1          // at least one second of 16 kHz 16-bit sound

    private const val K_ON = "voice_lock"
    private const val K_VEC = "voice_vec"
    private const val K_SAMPLES = "voice_samples"
    private const val K_THR = "voice_thr"

    @Volatile var learning = false
    private var model: Model? = null
    private var spk: SpeakerModel? = null
    @Volatile private var lastUse = 0L

    sealed class Verdict { object Accept : Verdict(); object Reject : Verdict(); object Short : Verdict(); class Sample(val n: Int) : Verdict() }

    fun dir(ctx: Context) = File(ctx.filesDir, NAME)
    fun modelReady(ctx: Context) = dir(ctx).isDirectory && (dir(ctx).list()?.isNotEmpty() == true) && WakeWord.ready(ctx)
    fun on(ctx: Context) = Prefs.flag(ctx, K_ON, false)
    fun enrolled(ctx: Context) = Prefs.str(ctx, K_VEC, "").isNotEmpty()
    fun threshold(ctx: Context) = Prefs.str(ctx, K_THR, "0.55").toDoubleOrNull() ?: 0.55

    /** Should the sentence that just ended be checked? */
    fun needsCheck(ctx: Context) = modelReady(ctx) && (learning || (on(ctx) && enrolled(ctx)))

    fun setOn(ctx: Context, v: Boolean) { Prefs.setFlag(ctx, K_ON, v); if (!v) learning = false }

    fun startLearning(ctx: Context) {
        Prefs.setStr(ctx, K_SAMPLES, "[]")
        learning = true
    }

    fun forget(ctx: Context) {
        Prefs.setStr(ctx, K_VEC, ""); Prefs.setStr(ctx, K_SAMPLES, "[]"); Prefs.setFlag(ctx, K_ON, false); learning = false
    }

    /** Turn the lock on: learns the voice first if needed (downloading the model if needed). [say] speaks progress. */
    fun enable(ctx: Context, relearn: Boolean, say: (String) -> Unit) {
        val needLearn = relearn || !enrolled(ctx)
        if (!relearn) Prefs.setFlag(ctx, K_ON, true)
        val go = {
            if (needLearn) { startLearning(ctx); if (relearn) Prefs.setFlag(ctx, K_ON, true) }
        }
        if (modelReady(ctx)) { go(); return }
        if (!WakeWord.ready(ctx)) { say("I first need the wake-word speech model. Switch the wake word on in settings once, then try again."); return }
        say("Downloading the voice model, about 13 megabytes.")
        download(ctx) { ok -> if (ok) { go(); say(if (needLearn) "The voice model is ready. Say three sentences now." else "The voice model is ready.") }
                              else say("I couldn't download the voice model. Check the internet and try again.") }
    }

    private fun download(ctx: Context, done: (Boolean) -> Unit) {
        Thread {
            var ok = false
            var c: HttpURLConnection? = null
            val tmp = File(ctx.cacheDir, "$NAME.zip")
            try {
                c = (URL(URL_ZIP).openConnection() as HttpURLConnection).apply { connectTimeout = 15_000; readTimeout = 30_000 }
                c.inputStream.use { ins -> tmp.outputStream().use { out -> ins.copyTo(out) } }
                val root = ctx.filesDir.canonicalFile
                ZipInputStream(tmp.inputStream().buffered()).use { zin ->
                    while (true) {
                        val e = zin.nextEntry ?: break
                        val f = File(root, e.name).canonicalFile
                        if (!f.path.startsWith(root.path + File.separator)) continue
                        if (e.isDirectory) f.mkdirs() else { f.parentFile?.mkdirs(); f.outputStream().use { zin.copyTo(it) } }
                    }
                }
                ok = dir(ctx).isDirectory
            } catch (_: Throwable) { ok = false }
            finally { try { c?.disconnect() } catch (_: Throwable) {}; tmp.delete() }
            done(ok)
        }.also { it.isDaemon = true }.start()
    }

    private fun load(ctx: Context) {
        if (model == null) model = Model(WakeWord.modelDir(ctx).absolutePath)
        if (spk == null) spk = SpeakerModel(dir(ctx).absolutePath)
        lastUse = System.currentTimeMillis()
    }

    /** Frees the speech and speaker models (about 100 MB of memory) when they have not been used for a while. */
    fun releaseIfIdle() {
        if (model != null && System.currentTimeMillis() - lastUse > 90_000) {
            try { spk?.close() } catch (_: Throwable) {}
            try { model?.close() } catch (_: Throwable) {}
            spk = null; model = null
        }
    }

    /** The voice print (128 numbers) of a piece of 16 kHz 16-bit mono sound, or null. */
    private fun vector(ctx: Context, pcm: ByteArray): DoubleArray? = synchronized(this) {
        try {
            load(ctx)
            val m = model ?: return null
            val sm = spk ?: return null
            val r = Recognizer(m, 16000f, sm)
            var i = 0
            while (i < pcm.size) { val n = minOf(8000, pcm.size - i); r.acceptWaveForm(pcm.copyOfRange(i, i + n), n); i += n }
            val j = org.json.JSONObject(r.finalResult)
            r.close()
            val a = j.optJSONArray("spk") ?: return null
            DoubleArray(a.length()) { a.getDouble(it) }
        } catch (_: Throwable) { null }
    }

    fun cosineDistance(a: DoubleArray, b: DoubleArray): Double {
        if (a.size != b.size || a.isEmpty()) return 1.0
        var d = 0.0; var na = 0.0; var nb = 0.0
        for (i in a.indices) { d += a[i] * b[i]; na += a[i] * a[i]; nb += b[i] * b[i] }
        return if (na == 0.0 || nb == 0.0) 1.0 else 1.0 - d / (Math.sqrt(na) * Math.sqrt(nb))
    }

    private fun toJson(v: DoubleArray) = JSONArray().also { a -> v.forEach { a.put(it) } }.toString()
    private fun fromJson(s: String): DoubleArray? = try { val a = JSONArray(s); DoubleArray(a.length()) { a.getDouble(it) } } catch (_: Throwable) { null }

    /** Judge one finished sentence. Runs on a background thread. */
    fun judge(ctx: Context, pcm: ByteArray?): Verdict {
        if (pcm == null || pcm.size < MIN_BYTES) return if (learning) Verdict.Short else Verdict.Accept
        val v = vector(ctx, pcm) ?: return if (learning) Verdict.Short else Verdict.Accept
        if (learning) {
            val list = try { JSONArray(Prefs.str(ctx, K_SAMPLES, "[]")) } catch (_: Throwable) { JSONArray() }
            list.put(JSONArray().also { a -> v.forEach { a.put(it) } })
            if (list.length() >= SAMPLES) {
                val n = v.size
                val mean = DoubleArray(n)
                for (k in 0 until list.length()) { val row = list.getJSONArray(k); for (i in 0 until n) mean[i] += row.getDouble(i) / list.length() }
                Prefs.setStr(ctx, K_VEC, toJson(mean)); Prefs.setStr(ctx, K_SAMPLES, "[]")
                Prefs.setFlag(ctx, K_ON, true)
                learning = false
                return Verdict.Sample(SAMPLES)
            }
            Prefs.setStr(ctx, K_SAMPLES, list.toString())
            return Verdict.Sample(list.length())
        }
        val me = fromJson(Prefs.str(ctx, K_VEC, "")) ?: return Verdict.Accept
        return if (cosineDistance(me, v) <= threshold(ctx)) Verdict.Accept else Verdict.Reject
    }
}
