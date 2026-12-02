package com.techmallu.jerry

import android.content.Context
import android.os.Handler
import android.os.Looper
import org.json.JSONArray
import org.json.JSONObject

/**
 * Looks at one product inside a shopping app (Flipkart, Amazon, Myntra ...), using screen access:
 *   open the app > close pop-ups > search > open the matching result > ask colour / storage (spoken, you answer)
 *   > show the photos full screen > open the specifications and read the main ones aloud.
 * The understanding (which result, which options, what to read) lives in shopapp.py. Nothing is bought or added to a cart.
 * It is best-effort: each shop's screens differ and change, so a step that can't find its button stops and says which one.
 */
object ShopApp {
    private val ui = Handler(Looper.getMainLooper())
    @Volatile private var gen = 0
    private var site = ""; private var pkg = ""; private var name = ""; private var query = ""

    private val POPUP = setOf("close", "skip", "not now", "maybe later", "no thanks", "no, thanks", "dismiss", "later", "got it",
        "i'll do it later", "skip for now", "not now.", "cancel", "x", "✕")
    private val PERMISSION_NO = setOf("don't allow", "deny", "not now", "no thanks")
    private val SPEC_LABELS = listOf("All Specifications", "See all specifications", "Specifications", "Technical Details",
        "Product Details", "Item details", "Product Description")

    fun cancel() { gen++ }

    fun run(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val svc = JerryAccessibilityService.instance
        if (svc == null) { done(false); return }
        val g = ++gen
        when (a.optString("op")) {
            "start" -> start(ctx, svc, a, g, done)
            "pick" -> pick(ctx, svc, a, g, done)
            else -> done(false)
        }
    }

    private fun fail(msg: String, done: (Boolean) -> Unit) { Actions.setNote(msg); done(false) }
    private fun later(g: Int, ms: Long, f: () -> Unit) { ui.postDelayed({ if (g == gen) f() }, ms) }

    private fun texts(json: String): JSONArray {
        val out = JSONArray()
        try {
            val arr = JSONArray(json)
            for (i in 0 until arr.length()) {
                val o = arr.getJSONObject(i)
                val t = o.optString("t").trim(); val d = o.optString("d").trim()
                if (t.isNotEmpty()) out.put(t) else if (d.isNotEmpty() && d.length < 80) out.put(d)
            }
        } catch (_: Throwable) {}
        return out
    }

    /** Closes up to [rounds] pop-ups (Close, Skip, Not now ...) and a "Don't allow" permission box. Then [cb]. */
    private fun dismiss(svc: JerryAccessibilityService, g: Int, rounds: Int, cb: () -> Unit) {
        if (g != gen) return
        if (rounds <= 0) { cb(); return }
        val snap = try { svc.snapshot() } catch (_: Throwable) { null }
        var hit = false
        if (snap != null) {
            val perm = snap.pkg.contains("permissioncontroller")
            if (perm || snap.pkg == pkg) {
                try {
                    val arr = JSONArray(snap.json)
                    for (i in 0 until arr.length()) {
                        val o = arr.getJSONObject(i)
                        val label = o.optString("t").ifEmpty { o.optString("d") }.trim().lowercase()
                        val b = o.optJSONArray("b") ?: continue
                        if (label.isEmpty() || label !in (if (perm) PERMISSION_NO else POPUP)) continue
                        if (svc.tapRect(intArrayOf(b.getInt(0), b.getInt(1), b.getInt(2), b.getInt(3)))) { hit = true; break }
                    }
                } catch (_: Throwable) {}
            }
        }
        if (hit) later(g, 900) { dismiss(svc, g, rounds - 1, cb) } else cb()
    }

    private fun start(ctx: Context, svc: JerryAccessibilityService, a: JSONObject, g: Int, done: (Boolean) -> Unit) {
        site = a.optString("site"); name = a.optString("name"); query = a.optString("query")
        val pk = a.getJSONArray("pkgs")
        pkg = ""
        for (i in 0 until pk.length()) if (Apps.installed(ctx, pk.getString(i))) { pkg = pk.getString(i); break }
        if (pkg.isEmpty()) { fail("The $name app isn't installed on this phone.", done); return }
        if (!Actions.openApp(ctx, pkg)) { fail("I couldn't open $name.", done); return }
        val sl = a.getJSONArray("search"); val labels = ArrayList<String>()
        for (i in 0 until sl.length()) labels.add(sl.getString(i))
        later(g, 3_500) {
            dismiss(svc, g, 4) {
                svc.waitAndClick(labels, setOf(pkg), false, 8_000, 0) { ok ->
                    if (g != gen) return@waitAndClick
                    if (!ok) { fail("I couldn't find the search box in $name.", done); return@waitAndClick }
                    svc.awaitEditable(8_000) { has ->
                        if (g != gen) return@awaitEditable
                        if (!has) { fail("The search box in $name didn't open.", done); return@awaitEditable }
                        svc.typeText(query, true)
                        later(g, 700) {
                            svc.imeEnter()
                            later(g, 4_500) { dismiss(svc, g, 2) { openResult(ctx, svc, g, 0, done) } }
                        }
                    }
                }
            }
        }
    }

    private fun openResult(ctx: Context, svc: JerryAccessibilityService, g: Int, tries: Int, done: (Boolean) -> Unit) {
        if (g != gen) return
        val snap = try { svc.snapshot() } catch (_: Throwable) { null }
        val b = if (snap != null) Brain.shopAppResult(snap.json, query) else ""
        if (b.isEmpty()) {
            if (tries >= 3) { fail("I couldn't find $query in $name.", done); return }
            if (tries >= 1) svc.swipe("down")
            later(g, 1_500) { openResult(ctx, svc, g, tries + 1, done) }
            return
        }
        val r = JSONArray(b)
        svc.tapRect(intArrayOf(r.getInt(0), r.getInt(1), r.getInt(2), r.getInt(3)))
        later(g, 4_500) { dismiss(svc, g, 2) { variants(ctx, svc, g, 0, done) } }
    }

    /** On the product page: if there is a choice of colour or storage, ask for it (the answer comes back as op "pick"). */
    private fun variants(ctx: Context, svc: JerryAccessibilityService, g: Int, tries: Int, done: (Boolean) -> Unit) {
        if (g != gen) return
        val snap = try { svc.snapshot() } catch (_: Throwable) { null }
        val q = if (snap != null) Brain.shopAppAsk(texts(snap.json).toString(), site, query, pkg) else ""
        if (q.isNotEmpty()) { Actions.setNote(q); done(true); return }
        if (tries < 1) { svc.swipe("down"); later(g, 1_200) { variants(ctx, svc, g, tries + 1, done) }; return }
        later(g, 300) { photos(ctx, svc, g, done) }
    }

    private fun pick(ctx: Context, svc: JerryAccessibilityService, a: JSONObject, g: Int, done: (Boolean) -> Unit) {
        val arr = a.optJSONArray("labels") ?: JSONArray()
        pkg = a.optString("pkg", pkg); site = a.optString("site", site); query = a.optString("query", query)
        fun step(i: Int) {
            if (g != gen) return
            if (i >= arr.length()) { later(g, 1_200) { photos(ctx, svc, g, done) }; return }
            svc.waitAndClick(listOf(arr.getString(i)), setOf(pkg), false, 3_500, 0) { _ -> later(g, 900) { step(i + 1) } }
        }
        step(0)
    }

    /** Full-screen photos: back to the top, open the main picture, swipe through a few, come back. */
    private fun photos(ctx: Context, svc: JerryAccessibilityService, g: Int, done: (Boolean) -> Unit) {
        if (g != gen) return
        svc.swipe("up"); later(g, 500) { svc.swipe("up") }
        later(g, 1_300) {
            val snap = try { svc.snapshot() } catch (_: Throwable) { null }
            val b = if (snap != null) Brain.shopAppImage(snap.json) else ""
            if (b.isEmpty()) { specs(ctx, svc, g, 0, done); return@later }
            Speaker.speak(ctx, "Here are the photos.", "en")
            val r = JSONArray(b)
            svc.tapRect(intArrayOf(r.getInt(0), r.getInt(1), r.getInt(2), r.getInt(3)))
            fun flip(n: Int) {
                if (g != gen) return
                if (n >= 3) { svc.back(); later(g, 1_300) { specs(ctx, svc, g, 0, done) }; return }
                svc.swipe("left"); later(g, 1_500) { flip(n + 1) }
            }
            later(g, 2_200) { flip(0) }
        }
    }

    /** Find and open the specifications, scroll through them, then read the main ones out. */
    private fun specs(ctx: Context, svc: JerryAccessibilityService, g: Int, round: Int, done: (Boolean) -> Unit) {
        if (g != gen) return
        svc.waitAndClick(SPEC_LABELS, setOf(pkg), false, 1_200, 0) { ok ->
            if (g != gen) return@waitAndClick
            if (ok) later(g, 2_200) { collect(ctx, svc, g, done) }
            else if (round < 6) { svc.swipe("down"); later(g, 700) { specs(ctx, svc, g, round + 1, done) } }
            else collect(ctx, svc, g, done)
        }
    }

    private fun collect(ctx: Context, svc: JerryAccessibilityService, g: Int, done: (Boolean) -> Unit) {
        val acc = LinkedHashSet<String>()
        fun grab(n: Int) {
            if (g != gen) return
            val snap = try { svc.snapshot() } catch (_: Throwable) { null }
            if (snap != null) { val t = texts(snap.json); for (i in 0 until t.length()) acc.add(t.getString(i)) }
            if (n >= 4) {
                val say = Brain.shopAppSpecs(JSONArray(acc.toList()).toString(), query.split(" ").joinToString(" ") { w -> w.replaceFirstChar { c -> c.uppercase() } })
                Actions.setNote(say); done(true)
                return
            }
            svc.swipe("down"); later(g, 900) { grab(n + 1) }
        }
        grab(0)
    }
}
