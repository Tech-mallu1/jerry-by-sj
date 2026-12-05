package com.techmallu.jerry

import android.app.NotificationChannel
import android.app.NotificationManager
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.os.Build
import android.util.Base64
import androidx.core.app.NotificationCompat
import org.json.JSONArray
import org.json.JSONObject
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * KPSC Thulasi, start to finish, in Jerry's own browser window: open the site, log in (your saved ID and password; the access code is
 * read from the captcha picture, and if that fails you say it), open Notifications, press Check Eligibility on every post, and tell you
 * which ones you can apply for. It never submits an application: "apply psc 175" only opens that post's Apply page.
 *
 * The page is driven through its DOM (no screen taps), and what is on the page is turned into the same box-and-text list that psc.py
 * already understands (page kind, login boxes, posts, result).
 */
object PscRunner {
    private const val URL = "https://thulasi.psc.kerala.gov.in/thulasi/"
    @Volatile private var gen = 0
    @Volatile private var running = false
    @Volatile private var pendingCode: String? = null
    @Volatile private var chrome = false                         // driving the real Chrome (default) instead of Jerry's own window
    private lateinit var appCtx: Context

    // ------------------------------------------------------------ the page, as JavaScript
    private const val OWN = """function own(e){var s='';for(var c=e.firstChild;c;c=c.nextSibling){if(c.nodeType===3)s+=c.nodeValue;}return s.replace(/\s+/g,' ').trim();}"""

    private const val DUMP = """(function(){""" + OWN + """
var out=[],sx=window.pageXOffset,sy=window.pageYOffset;
function vis(e,r){if(r.width<1||r.height<1)return false;var cs=getComputedStyle(e);return cs.visibility!=='hidden'&&cs.display!=='none'&&cs.opacity!=='0';}
var all=document.body?document.body.getElementsByTagName('*'):[];
for(var i=0;i<all.length&&out.length<1500;i++){
 var e=all[i],tag=e.tagName;if(tag==='SCRIPT'||tag==='STYLE'||tag==='NOSCRIPT'||tag==='OPTION')continue;
 var r=e.getBoundingClientRect();if(!vis(e,r))continue;
 var t=own(e),d=e.getAttribute('title')||e.getAttribute('alt')||'',cl='android.view.View',ed=false,c=false;
 if(tag==='INPUT'){var ty=(e.type||'text').toLowerCase();if(ty==='hidden')continue;
  if(ty==='text'||ty==='password'||ty==='email'||ty==='tel'||ty==='number'||ty==='search'){cl='android.widget.EditText';ed=true;t='';}
  else{cl='android.widget.Button';t=e.value||d;c=true;if(ty==='image')t=e.alt||d||'';}}
 else if(tag==='TEXTAREA'){cl='android.widget.EditText';ed=true;}
 else if(tag==='IMG'){cl='android.widget.ImageView';t='';d=e.alt||e.title||'';c=!!(e.onclick||e.closest('a'));}
 else if(tag==='A'||tag==='BUTTON'){cl='android.widget.Button';c=true;if(!t)t=(e.textContent||'').replace(/\s+/g,' ').trim().slice(0,80);}
 else if(e.getAttribute('onclick'))c=true;
 if(t===''&&d===''&&cl!=='android.widget.EditText'&&cl!=='android.widget.ImageView')continue;
 if(/^last date\s*:?$/i.test(t)){var n=e.nextElementSibling;var tc=n?(n.textContent||'').replace(/\s+/g,' ').trim():'';if(tc)t='Last Date : '+tc;}
 var rid=(e.id||'')+'|'+(e.name||'')+'|'+((e.getAttribute('src')||'').split('/').pop())+'|'+((e.getAttribute('onclick')||'').slice(0,40));
 out.push({t:t,d:d,r:rid,cl:cl,c:c,e:ed,b:[Math.round(r.left+sx),Math.round(r.top+sy),Math.round(r.right+sx),Math.round(r.bottom+sy)]});
}
return JSON.stringify(out);})()"""

    /** Scroll the page point (x, y) (page coordinates) into view and return the element there. */
    private const val AT = """function at(x,y){window.scrollTo(0,Math.max(0,y-window.innerHeight/2));return document.elementFromPoint(x-window.pageXOffset,y-window.pageYOffset);}"""

    private fun tapJs(x: Int, y: Int) = "(function(){" + AT + "var e=at($x,$y);if(!e)return 'none';if(e.focus)e.focus();e.click();return e.tagName;})()"

    private fun typeJs(x: Int, y: Int, text: String) = "(function(){" + AT + "var e=at($x,$y);if(!e)return 'none';" +
        "if(e.tagName!=='INPUT'&&e.tagName!=='TEXTAREA'){var i=e.querySelector&&e.querySelector('input,textarea');if(i)e=i;else return 'notinput';}" +
        "e.focus();var set=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),'value').set;set.call(e,${JSONObject.quote(text)});" +
        "e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));return 'ok';})()"

    private fun labelJs(labels: List<String>, exact: Boolean) = "(function(){" + OWN +
        "var L=${JSONArray(labels.map { it.lowercase() })};var all=document.body.getElementsByTagName('*');" +
        "for(var k=0;k<L.length;k++){for(var i=0;i<all.length;i++){var e=all[i];var r=e.getBoundingClientRect();if(r.width<1||r.height<1)continue;" +
        "var tx=((e.tagName==='INPUT'?e.value:'')||own(e)||e.getAttribute('alt')||e.getAttribute('title')||'').replace(/\\s+/g,' ').trim().toLowerCase();" +
        "if(tx&&(" + (if (exact) "tx===L[k]" else "tx.indexOf(L[k])>=0") + ")){var t=e.closest('a,button,input,[onclick]')||e;t.scrollIntoView({block:'center'});t.click();return 'ok';}}}return '';})()"

    /** The captcha picture at (x, y) as a PNG data URL, drawn on a canvas (empty if the browser blocks it). */
    private fun capJs(x: Int, y: Int) = "(function(){" + AT + "var e=at($x,$y);if(!e||e.tagName!=='IMG')return '';try{var c=document.createElement('canvas');" +
        "c.width=e.naturalWidth||e.width;c.height=e.naturalHeight||e.height;c.getContext('2d').drawImage(e,0,0);return c.toDataURL('image/png');}catch(x){return '';}})()"

    // ------------------------------------------------------------ control
    fun cancel() { gen++; running = false }

    fun supplyCode(code: String) { pendingCode = code }

    fun start(ctx: Context, mode: String, arg: String) {
        if (running) { say(ctx, "I'm already checking Thulasi."); return }
        val my = ++gen
        running = true
        Thread {
            try {
                work(ctx.applicationContext, mode, arg, my)
            } catch (e: Throwable) {
                say(ctx, "The Thulasi check stopped: ${e.message ?: "something went wrong"}.")
            } finally {
                Brain.pscNeedCode(false)
                if (gen == my) running = false
            }
        }.also { it.isDaemon = true; it.start() }
    }

    private fun say(ctx: Context, msg: String) { JerryBus.heard(msg); Speaker.speak(ctx, msg, "en") }
    private fun note(msg: String) { JerryBus.heard(msg) }
    private fun nap(ms: Long) { try { Thread.sleep(ms) } catch (_: InterruptedException) {} }
    private fun live(my: Int) = gen == my
    private fun box(a: JSONArray) = IntArray(4) { a.getInt(it) }
    private fun cx(b: IntArray) = (b[0] + b[2]) / 2
    private fun cy(b: IntArray) = (b[1] + b[3]) / 2

    private fun scan(): JSONObject? {
        val nodes = if (chrome) PscChrome.nodes() else PscBrowserActivity.js(DUMP)
        if (nodes.isEmpty()) return null
        return try { JSONObject(Brain.pscScan(nodes)) } catch (_: Exception) { null }
    }

    private fun waitKind(my: Int, kinds: Set<String>, timeoutMs: Long): JSONObject? {
        val end = System.currentTimeMillis() + timeoutMs
        while (live(my) && System.currentTimeMillis() < end) {
            val s = scan()
            if (s != null && s.optString("kind") in kinds) return s
            nap(700)
        }
        return null
    }

    private fun tap(b: IntArray) { if (chrome) PscChrome.tap(b) else PscBrowserActivity.js(tapJs(cx(b), cy(b))) }
    private fun clickLabel(labels: List<String>, exact: Boolean) = if (chrome) PscChrome.clickLabel(labels, exact) else PscBrowserActivity.js(labelJs(labels, exact)) == "ok"
    private fun scrollDown() { if (chrome) PscChrome.scrollDown() else { PscBrowserActivity.js("window.scrollBy(0,Math.round(window.innerHeight*0.7));'ok'"); nap(700) } }
    private fun back() { if (chrome) PscChrome.back() else { if (!clickLabel(listOf("Back"), true)) PscBrowserActivity.js("history.back();'ok'"); nap(900) } }

    private fun typeField(my: Int, which: String, text: String): Boolean {
        val L = waitKind(my, setOf("login"), 6_000)?.optJSONObject("login") ?: return false
        if (!L.optBoolean("ok")) return false
        val b = box(L.getJSONArray(which))
        return PscBrowserActivity.js(typeJs(cx(b), cy(b), text)) == "ok"
    }

    private fun readCaptcha(L: JSONObject): String? {
        val img = box(L.getJSONArray("img"))
        var bmp: Bitmap? = null
        val url = PscBrowserActivity.js(capJs(cx(img), cy(img)))
        if (url.startsWith("data:")) {
            val raw = Base64.decode(url.substringAfter(','), Base64.DEFAULT)
            bmp = BitmapFactory.decodeByteArray(raw, 0, raw.size)
        }
        if (bmp == null) return null
        val latch = CountDownLatch(1)
        var guess: List<String> = emptyList()
        Ocr.readCode(bmp, intArrayOf(0, 0, bmp.width, bmp.height)) { guess = it; latch.countDown() }
        latch.await(10, TimeUnit.SECONDS)
        return guess.firstOrNull()
    }

    // ------------------------------------------------------------ the job
    private fun work(ctx: Context, mode: String, arg: String, my: Int) {
        val cred = CredStore.get(ctx) ?: run { say(ctx, "Save your Thulasi user ID and password in Jerry's settings first."); return }
        appCtx = ctx
        chrome = PscChrome.installed(ctx) && JerryAccessibilityService.instance != null && Prefs.flag(ctx, Prefs.PSC_CHROME, true)
        if (chrome) {
            if (!PscChrome.open(ctx, URL)) { say(ctx, "I couldn't open Chrome."); return }
            nap(4_500)
            if (!loginChrome(ctx, cred, my)) { PscChrome.clearClipboard(ctx); return }
            PscChrome.clearClipboard(ctx)
        } else {
            PscBrowserActivity.open(ctx, URL)
            val ready = System.currentTimeMillis() + 20_000
            while (live(my) && System.currentTimeMillis() < ready && PscBrowserActivity.js("document.readyState") != "complete") nap(600)
            if (PscBrowserActivity.inst == null) { say(ctx, "I couldn't open my browser window."); return }
            if (PscBrowserActivity.lastError.isNotEmpty()) { say(ctx, "The Thulasi page did not open: ${PscBrowserActivity.lastError}."); return }
            if (!login(ctx, cred, my)) return
        }
        if (mode == "login") { say(ctx, "Logged in to Thulasi."); return }

        note("Thulasi: opening Notifications")
        if (!gotoSummary(my)) { say(ctx, "I logged in, but I couldn't open the notifications page."); return }
        val results = JSONArray()
        val start = System.currentTimeMillis()
        val cats = waitKind(my, setOf("summary"), 8_000)?.optJSONArray("cats") ?: JSONArray()
        val labels = (0 until cats.length()).map { cats.getJSONObject(it).getString("label") }
        if (labels.isEmpty()) { say(ctx, "I couldn't see any notification categories."); return }
        for ((i, label) in labels.withIndex()) {
            if (!live(my) || System.currentTimeMillis() - start > 9 * 60_000L) break
            note("Thulasi: ${i + 1}/${labels.size} $label, ${results.length()} checked")
            if (!openCategory(my, label)) continue
            if (processList(ctx, my, label, mode, arg, results)) return
            if (!returnToSummary(my)) break
        }
        if (!live(my)) return
        val text = Brain.pscFinish(results.toString())
        say(ctx, text)
        notify(ctx, text)
    }

    private fun login(ctx: Context, cred: Pair<String, String>, my: Int): Boolean {
        var submits = 0
        var codeFails = 0
        while (live(my) && submits < 5) {
            val s = waitKind(my, setOf("login", "home", "summary", "list", "result"), 25_000)
                ?: run { say(ctx, "The Thulasi page didn't load" + (PscBrowserActivity.lastError.takeIf { it.isNotEmpty() }?.let { ": $it" } ?: "") + "."); return false }
            if (s.optString("kind") != "login") return true
            val L = s.optJSONObject("login")
            if (L == null || !L.optBoolean("ok")) { nap(1_200); submits++; continue }
            val err = L.optString("err").lowercase()
            if (err.isNotEmpty()) {
                if (Regex("lock|block").containsMatchIn(err)) { say(ctx, "Thulasi says the account is locked. I stopped."); return false }
                if (Regex("user|password|credential").containsMatchIn(err) && !Regex("access|code|captcha").containsMatchIn(err)) {
                    say(ctx, "Thulasi did not accept the user ID or password. Check them in Jerry's settings. I stopped so the account isn't locked."); return false
                }
            }
            var code: String? = null
            if (codeFails < 3) {
                code = readCaptcha(L)
                if (code == null) {                                   // unreadable: ask the site for another one
                    codeFails++
                    tap(intArrayOf(L.getJSONArray("refresh").getInt(0), L.getJSONArray("refresh").getInt(1), L.getJSONArray("refresh").getInt(0), L.getJSONArray("refresh").getInt(1)))
                    nap(1_300)
                    continue
                }
            } else {
                val sp = L.getJSONArray("speaker")
                code = askForCode(ctx, intArrayOf(sp.getInt(0), sp.getInt(1), sp.getInt(0), sp.getInt(1)), my) ?: return false
                if (code.isEmpty()) return true
            }
            note("Thulasi: logging in")
            if (!typeField(my, "user", cred.first) || !typeField(my, "pass", cred.second) || !typeField(my, "code", code)) {
                nap(1_000); submits++; continue
            }
            nap(300)
            submits++
            if (!clickLabel(listOf("Log In", "Login"), true)) { nap(500); clickLabel(listOf("Log In", "Login"), false) }
            nap(3_000)
            val after = waitKind(my, setOf("login", "home", "summary", "list", "result"), 12_000)
            if (after != null && after.optString("kind") != "login") return true
            codeFails++                                                // still on the login page: most likely a misread letter
        }
        if (live(my)) say(ctx, "I couldn't log in to Thulasi. Check the user ID and password in Jerry's settings, then say check PSC notifications again.")
        return false
    }

    /** Thulasi texts an OTP after the password: ask for it out loud, type it, press Verify OTP. */
    private fun otpChrome(ctx: Context, my: Int): Boolean {
        pendingCode = null
        Brain.pscNeedCode(true)
        say(ctx, "Thulasi sent an OTP to your phone. Say the digits, like four, one, nine, zero, two, six.")
        val end = System.currentTimeMillis() + 150_000
        var otp: String? = null
        while (live(my) && System.currentTimeMillis() < end && otp == null) { otp = pendingCode; pendingCode = null; if (otp == null) nap(700) }
        Brain.pscNeedCode(false)
        if (otp == null) { say(ctx, "I didn't get the OTP, so I stopped."); return false }
        val digits = otp.filter { it.isDigit() }.ifEmpty { otp }
        var a = PscChrome.otpAnchor()
        if (a != null && a.second[3] - a.second[1] < 22) {                            // tiny page: zoom to the OTP box
            PscChrome.zoomAt((a.second[0] + a.second[2]) / 2, a.second[3] + 60); a = PscChrome.otpAnchor() ?: a
        }
        val lh = maxOf(10, a!!.second[3] - a.second[1])
        val cx = (a.second[0] + a.second[2]) / 2
        PscChrome.typeInto(ctx, intArrayOf(cx - 3 * lh, a.second[3] + lh, cx + 3 * lh, a.second[3] + 4 * lh), digits)
        nap(500)
        PscChrome.enter()
        nap(1_500)
        if (PscChrome.otpAnchor() != null) PscChrome.clickLabel(listOf("Verify OTP", "Verify"), false)
        nap(4_000)
        val k = scan()
        if (k != null && k.optString("kind") != "login" && k.optString("kind") != "unknown") return true
        if (PscChrome.otpAnchor() == null) return true
        say(ctx, "Thulasi did not accept that OTP. Say check PSC notifications to try again.")
        return false
    }

    private fun box4(a: JSONArray) = IntArray(4) { a.getInt(it) }

    /** The same login as above, but in Chrome: zoom the page, read the captcha first, then tap and paste each box. */
    private fun loginChrome(ctx: Context, cred: Pair<String, String>, my: Int): Boolean {
        var attempts = 0
        var codeFails = 0
        while (live(my) && attempts < 5) {
            attempts++
            val end = System.currentTimeMillis() + 30_000
            var s: JSONObject? = null
            while (live(my) && System.currentTimeMillis() < end) {
                if (!PscChrome.inChrome()) { PscChrome.open(ctx, URL); nap(3_000) }
                val k = scan()
                if (k != null && k.optString("kind") != "login" && k.optString("kind") != "unknown") return true       // already logged in
                if (k != null && k.optString("kind") == "login") {
                    val L = k.optJSONObject("login")
                    if (L != null && L.optBoolean("ok")) { s = k; break }
                    PscChrome.zoomLogin()                                          // too small to read: zoom in once, look again
                } else PscChrome.zoomLogin()                                       // tiny page: the labels aren't readable yet
                nap(1_200)
            }
            if (s == null) { say(ctx, "I couldn't find the Thulasi login form in Chrome."); return false }
            var L = scan()?.optJSONObject("login")?.takeIf { it.optBoolean("ok") } ?: s.getJSONObject("login")
            val err = L.optString("err").lowercase()
            if (err.isNotEmpty()) {
                if (Regex("lock|block").containsMatchIn(err)) { say(ctx, "Thulasi says the account is locked. I stopped."); return false }
                if (Regex("user|password|credential").containsMatchIn(err) && !Regex("access|code|captcha").containsMatchIn(err)) {
                    say(ctx, "Thulasi did not accept the user ID or password. Check them in Jerry's settings. I stopped so the account isn't locked."); return false
                }
            }
            val code: String
            if (codeFails < 3) {
                val g = PscChrome.readCaptcha(box4(L.getJSONArray("img")))
                if (g == null || g.length < 4) {
                    codeFails++
                    PscChrome.tap(intArrayOf(L.getJSONArray("refresh").getInt(0), L.getJSONArray("refresh").getInt(1), L.getJSONArray("refresh").getInt(0), L.getJSONArray("refresh").getInt(1)))
                    nap(1_400); attempts--; continue
                }
                code = g
            } else {
                val sp = L.getJSONArray("speaker")
                code = askForCode(ctx, intArrayOf(sp.getInt(0), sp.getInt(1), sp.getInt(0), sp.getInt(1)), my) ?: return false
                if (code.isEmpty()) return true
            }
            note("Thulasi: logging in (Chrome)")
            PscChrome.typeInto(ctx, box4(L.getJSONArray("user")), cred.first)
            L = scan()?.optJSONObject("login")?.takeIf { it.optBoolean("ok") } ?: L
            if (!PscChrome.typeInto(ctx, box4(L.getJSONArray("pass")), cred.second)) { codeFails++; continue }
            L = scan()?.optJSONObject("login")?.takeIf { it.optBoolean("ok") } ?: L
            PscChrome.typeInto(ctx, box4(L.getJSONArray("code")), code)
            PscChrome.enter()
            nap(3_500)
            var after = scan()
            if (after != null && after.optString("kind") == "login") {            // Enter didn't submit: press the Log In button
                if (PscChrome.clickLabel(listOf("Log In", "Login"), true)) nap(3_500)
                after = scan()
            }
            if (PscChrome.otpAnchor() != null) return otpChrome(ctx, my)             // correct login: Thulasi now asks for an OTP
            if (after != null && after.optString("kind") != "login" && after.optString("kind") != "unknown") return true
            codeFails++                                                              // still the login page: most likely a misread letter
        }
        if (live(my)) say(ctx, "I couldn't log in to Thulasi in Chrome. Check the user ID and password in Jerry's settings, then say check PSC notifications again.")
        return false
    }

    /** OCR failed three times: play the audio code and wait for you to say it. "" = you logged in yourself, null = nothing came. */
    private fun askForCode(ctx: Context, sp: IntArray, my: Int): String? {
        pendingCode = null
        tap(sp)
        Brain.pscNeedCode(true)
        say(ctx, "I couldn't read the code. I played it. Say the letters, like capital Y, three, capital M, three, nine, five.")
        val end = System.currentTimeMillis() + 150_000
        while (live(my) && System.currentTimeMillis() < end) {
            pendingCode?.let { pendingCode = null; return it }
            val s = scan()
            if (s != null && s.optString("kind") != "login" && s.optString("kind") != "unknown") return ""
            nap(800)
        }
        say(ctx, "I didn't get the code, so I stopped.")
        return null
    }

    private fun gotoSummary(my: Int): Boolean {
        if (scan()?.optString("kind") == "summary") return true
        for (labels in listOf(listOf("Notifications Apply for a Post", "Notifications"), listOf("Notifications"))) {
            clickLabel(labels, false)
            if (waitKind(my, setOf("summary"), 12_000) != null) return true
        }
        return false
    }

    private fun openCategory(my: Int, label: String): Boolean {
        val s = waitKind(my, setOf("summary"), 8_000) ?: return false
        val cats = s.optJSONArray("cats") ?: return false
        for (i in 0 until cats.length()) {
            val c = cats.getJSONObject(i)
            if (c.getString("label") == label) {
                tap(box(c.getJSONArray("b")))
                return waitKind(my, setOf("list", "result"), 12_000) != null
            }
        }
        return false
    }

    private fun returnToSummary(my: Int): Boolean {
        if (scan()?.optString("kind") == "summary") return true
        back()
        if (waitKind(my, setOf("summary"), 8_000) != null) return true
        return gotoSummary(my)
    }

    /** Check every post in the open category. Returns true when the job is finished early (apply mode reached its post). */
    private fun processList(ctx: Context, my: Int, cat: String, mode: String, arg: String, out: JSONArray): Boolean {
        val done = HashSet<String>()
        var guard = 0
        var lastSeen = ""
        while (live(my) && guard++ < 120) {
            val s = scan() ?: break
            when (s.optString("kind")) {
                "list" -> {
                    val posts = s.optJSONArray("posts") ?: JSONArray()
                    var p: JSONObject? = null
                    val seen = StringBuilder()
                    for (i in 0 until posts.length()) {
                        val q = posts.getJSONObject(i)
                        seen.append(q.getString("no")).append(',')
                        if (p == null && q.getString("no") !in done) p = q
                    }
                    if (p == null) {
                        if (seen.toString() == lastSeen) break            // scrolling changed nothing: this is the bottom
                        lastSeen = seen.toString()
                        scrollDown()
                        continue
                    }
                    lastSeen = ""
                    val no = p.getString("no")
                    done.add(no)
                    tap(box(p.getJSONArray("b")))
                    val r = waitKind(my, setOf("result"), 9_000)
                    if (r == null) {
                        out.put(JSONObject().put("no", no).put("title", p.optString("title")).put("dept", p.optString("dept")).put("last", p.optString("last")).put("status", "unknown").put("cat", cat))
                        continue
                    }
                    val res = r.getJSONObject("result")
                    if (res.optString("title").isEmpty()) res.put("title", p.optString("title"))
                    if (res.optString("dept").isEmpty()) res.put("dept", p.optString("dept"))
                    if (res.optString("last").isEmpty()) res.put("last", p.optString("last"))
                    out.put(JSONObject(res.toString()).put("cat", cat).also { it.remove("apply_b"); it.remove("why_b") })
                    note("Thulasi: ${out.length()} checked")
                    if (mode == "apply" && no.substringBefore('/') == arg) {
                        val ab = res.optJSONArray("apply_b")
                        if (res.optString("status") != "eligible" || ab == null) {
                            say(ctx, "You are not eligible for $no, so there is nothing to apply for."); return true
                        }
                        tap(box(ab)); nap(2_500)
                        say(ctx, "I opened the application for $no, ${res.optString("title").lowercase()}. Read it and submit it yourself; I won't submit it for you.")
                        return true
                    }
                    back()
                    waitKind(my, setOf("list", "summary"), 8_000)
                }
                "result" -> { back(); waitKind(my, setOf("list", "summary"), 8_000) }
                "summary" -> return false
                else -> nap(800)
            }
        }
        return false
    }

    private fun notify(ctx: Context, text: String) {
        try {
            val nm = ctx.getSystemService(Context.NOTIFICATION_SERVICE) as NotificationManager
            if (Build.VERSION.SDK_INT >= 26) nm.createNotificationChannel(NotificationChannel("jerry_psc", "PSC notifications", NotificationManager.IMPORTANCE_DEFAULT))
            nm.notify(6001, NotificationCompat.Builder(ctx, "jerry_psc").setSmallIcon(R.drawable.ic_stat_jerry)
                .setContentTitle("Thulasi: eligibility check").setContentText(text).setStyle(NotificationCompat.BigTextStyle().bigText(text)).setAutoCancel(true).build())
        } catch (_: Throwable) {}
    }
}
