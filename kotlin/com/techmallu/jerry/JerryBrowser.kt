package com.techmallu.jerry

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Color
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.Gravity
import android.view.ViewGroup
import android.view.inputmethod.EditorInfo
import android.webkit.CookieManager
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.TextView
import org.json.JSONArray
import org.json.JSONObject
import org.json.JSONTokener

/** Result channel from the browser back to the action that started it. */
object BrowserBridge {
    @Volatile var callback: ((String) -> Unit)? = null
    fun finish(text: String) { val c = callback; callback = null; Handler(Looper.getMainLooper()).post { c?.invoke(text) } }
}

/**
 * Jerry's own browser. Jerry drives it: for a phone it searches GSMArena, opens the spec page, reads it and marks the rows you asked
 * about in yellow; for prices it opens each shop in turn, reads the prices, then returns to the cheapest shop and marks the price.
 * You can also use it by hand with the address bar. Logins and cookies are kept between uses.
 */
class JerryBrowser : Activity() {
    private lateinit var web: WebView
    private lateinit var status: TextView
    private lateinit var bar: EditText
    private val main = Handler(Looper.getMainLooper())
    private var gen = 0          // bumped whenever a new job starts or the user navigates, so old timers do nothing

    companion object {
        fun start(ctx: Context, job: JSONObject, cb: (String) -> Unit) {
            BrowserBridge.callback = cb
            ctx.startActivity(Intent(ctx, JerryBrowser::class.java).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                .putExtra("job", job.toString()))
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(b: Bundle?) {
        super.onCreate(b)
        val d = resources.displayMetrics.density
        fun dp(v: Int) = (v * d).toInt()
        val root = LinearLayout(this).apply { orientation = LinearLayout.VERTICAL; setBackgroundColor(Color.BLACK) }
        val top = LinearLayout(this).apply { setPadding(dp(6), dp(28), dp(6), dp(4)); gravity = Gravity.CENTER_VERTICAL }
        bar = EditText(this).apply {
            setSingleLine(); hint = "Search or type a web address"; setTextColor(Color.WHITE); setHintTextColor(0xFF888888.toInt()); textSize = 14f
            imeOptions = EditorInfo.IME_ACTION_GO
            setOnEditorActionListener { _, _, _ -> go(text.toString()); true }
        }
        top.addView(bar, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        top.addView(Button(this).apply { text = "Go"; setOnClickListener { go(bar.text.toString()) } })
        top.addView(Button(this).apply { text = "Back"; setOnClickListener { if (web.canGoBack()) web.goBack() } })
        top.addView(Button(this).apply { text = "X"; setOnClickListener { finish() } })
        root.addView(top)
        web = WebView(this)
        root.addView(web, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        status = TextView(this).apply { setTextColor(Color.WHITE); setBackgroundColor(0xFF222222.toInt()); setPadding(dp(10), dp(6), dp(10), dp(10)); textSize = 13f; maxLines = 9; visibility = android.view.View.GONE }
        root.addView(status)
        setContentView(root)
        web.settings.apply { javaScriptEnabled = true; domStorageEnabled = true; databaseEnabled = true; loadWithOverviewMode = true; useWideViewPort = true
            mediaPlaybackRequiresUserGesture = false; setSupportMultipleWindows(false) }
        CookieManager.getInstance().apply { setAcceptCookie(true); setAcceptThirdPartyCookies(web, true) }
        web.webChromeClient = WebChromeClient()
        web.webViewClient = object : WebViewClient() {
            override fun onPageFinished(v: WebView, url: String) { bar.setText(url); pageDone?.invoke(url) }
            override fun shouldOverrideUrlLoading(v: WebView, r: android.webkit.WebResourceRequest): Boolean {
                val s = r.url.scheme ?: return false
                return s != "http" && s != "https"          // keep web pages inside; never launch other apps from a page
            }
        }
        handle(intent)
    }

    override fun onNewIntent(i: Intent) { super.onNewIntent(i); handle(i) }

    private var pageDone: ((String) -> Unit)? = null

    private fun say(t: String) { status.text = t; status.visibility = android.view.View.VISIBLE }

    private fun go(q: String) {
        gen++; pageDone = null
        val s = q.trim(); if (s.isEmpty()) return
        web.loadUrl(if (Regex("^https?://", RegexOption.IGNORE_CASE).containsMatchIn(s)) s
                    else if (s.contains(".") && !s.contains(" ")) "https://$s" else "https://www.google.com/search?q=" + java.net.URLEncoder.encode(s, "UTF-8"))
    }

    private fun handle(i: Intent) {
        val job = try { JSONObject(i.getStringExtra("job") ?: return) } catch (_: Throwable) { return }
        gen++; val my = gen
        when (job.optString("type")) {
            "phone" -> phone(job.getString("query"), job.optString("feature"), my)
            "price" -> price(job.getString("query"), job.getJSONArray("sites"), job.getJSONObject("urls"), my)
            "url" -> { pageDone = null; web.loadUrl(job.getString("url")); BrowserBridge.finish("Opened.") }
        }
    }

    private fun js(code: String, cb: (String) -> Unit) = web.evaluateJavascript(code) { raw ->
        cb(try { val v = JSONTokener(raw ?: "null").nextValue(); if (v == JSONObject.NULL) "" else v.toString() } catch (_: Throwable) { "" })
    }

    // ------------------------------------------------------------ phone specs
    private fun phone(query: String, feature: String, my: Int) {
        say("Searching Google for $query...")
        var stage = 0
        var fellBack = false
        // 1) Google results page: click the first gsmarena.com result.  2) spec page: read it and mark the rows.
        fun fallbackSearch() {
            if (fellBack) return; fellBack = true; stage = 5
            say("No GSMArena link on Google. Using GSMArena's own search...")
            web.loadUrl("https://m.gsmarena.com/results.php3?sQuickSearch=yes&sName=" + java.net.URLEncoder.encode(query, "UTF-8"))
        }
        var polling = false
        var tryAlt: (Int) -> Unit = {}                   // other spec sites, set up below
        fun readSpecs() {
            stage = 3
            main.postDelayed({
                if (my != gen) return@postDelayed
                js("(function(){return document.documentElement.outerHTML})()") { html ->
                    val text = try { Brain.phoneAnswer(html, feature, query) } catch (_: Throwable) { "I couldn't read the spec page." }
                    if (text.startsWith("I couldn't read")) { tryAlt(0); return@js }        // GSMArena gave a page without specs
                    val rules = try { Brain.phoneHighlight(feature) } catch (_: Throwable) { "[]" }
                    js(HIGHLIGHT_SPECS.replace("RULES", rules)) { n ->
                        stage = 8                                                    // done: the 45 s fallback timer must not fire now
                        say(text + if (n == "1") "\nHighlighted in yellow." else "")
                        BrowserBridge.finish(text)
                    }
                }
            }, 800)
        }
        // Looks at the GSMArena page: waits out the "verifying you are human" check, opens the product title on a
        // results list, and reads the spec table once the product page is showing.
        fun gsmCheck(tries: Int) {
            if (my != gen || stage >= 3) return
            js(GSM_STATE.replace("QUERY", JSONObject.quote(query.lowercase()))) { st ->
                if (my != gen || stage >= 3) return@js
                when {
                    st == "challenge" -> {
                        if (tries == 2) say("GSMArena is verifying the browser. Waiting for it to finish... tap the checkbox if one shows.")
                        if (tries > 16) { polling = false; tryAlt(0) }                  // ~25 s: use another site instead of waiting longer
                        else main.postDelayed({ gsmCheck(tries + 1) }, 1500)
                    }
                    st == "phone" -> { polling = false; readSpecs() }
                    st.startsWith("list:") -> { polling = false; stage = 2; say("Opening the product page..."); web.loadUrl(st.removePrefix("list:")) }
                    tries < 3 -> main.postDelayed({ gsmCheck(tries + 1) }, 1200)
                    !fellBack -> { polling = false; fallbackSearch() }
                    else -> { polling = false; tryAlt(0) }
                }
            }
        }
        // GSMArena blocked, blank or without the phone: try Smartprix, then 91mobiles, then Beebom Gadgets, each found through Google
        tryAlt = { i ->
            if (my == gen) {
                if (i >= ALTS.size) {
                    stage = 9; polling = false
                    val m = "I couldn't get the specs for $query from GSMArena or the other sites. Try again in a moment."
                    say(m); BrowserBridge.finish(m)
                } else {
                    val alt = ALTS[i]
                    stage = 7; polling = false
                    say((if (i == 0) "GSMArena didn't work." else "That didn't work either.") + " Trying ${alt.name}...")
                    var step = 0
                    val giveUp = { if (my == gen && step < 3) { step = 3; tryAlt(i + 1) } }
                    main.postDelayed({ giveUp() }, 30_000)
                    pageDone = { url ->
                        if (my == gen) when {
                            step == 0 && url.contains("google.") && url.contains("/search") -> {
                                step = 1
                                main.postDelayed({
                                    if (my != gen || step != 1) return@postDelayed
                                    js(CLICK_SITE.replace("RX", JSONObject.quote(alt.rx))) { r ->
                                        val link = r.trim().trim('"')
                                        if (link.isBlank() || link == "null") giveUp()
                                        else { step = 2; say("Opening ${alt.name}..."); web.loadUrl(alt.open(link)) }
                                    }
                                }, 1800)
                            }
                            step == 2 && url.contains(alt.domain) -> {
                                step = 4
                                main.postDelayed({
                                    if (my != gen) return@postDelayed
                                    js("(function(){window.scrollBy(0,500);return document.title+'\\n'+document.body.innerText})()") { page ->
                                        val text = try { Brain.phoneAnswerText(page, feature, query) } catch (_: Throwable) { "I couldn't read that page." }
                                        if (text.startsWith("I couldn't")) { step = 3; tryAlt(i + 1) }
                                        else {
                                            val msg = "GSMArena didn't load, so this is from ${alt.name}. $text"
                                            say(msg); BrowserBridge.finish(msg)
                                        }
                                    }
                                }, 3_500)
                            }
                        }
                    }
                    web.loadUrl("https://www.google.com/search?q=" + java.net.URLEncoder.encode("$query specifications site:${alt.domain}", "UTF-8") + "&hl=en&gl=in")
                }
            }
        }
        pageDone = { url ->
            if (my == gen) when {
                stage == 0 && url.contains("google.") && url.contains("/search") -> {
                    stage = 1
                    main.postDelayed({
                        if (my != gen) return@postDelayed
                        js(CLICK_GSMARENA) { r ->
                            val link = r.trim().trim('"')
                            if (link.isBlank() || link == "null") fallbackSearch()
                            else { say("Opening GSMArena result..."); stage = 2; web.loadUrl(link) }
                        }
                    }, 1800)
                }
                stage in 1..5 && url.contains("gsmarena.com") && !polling -> {
                    polling = true
                    main.postDelayed({ polling = false; gsmCheck(0) }, 1500)
                }
            }
        }
        // if Google shows a consent or captcha page and never reaches results, use GSMArena search after 12 s
        main.postDelayed({ if (my == gen && stage == 0) fallbackSearch() }, 12_000)
        main.postDelayed({ if (my == gen && stage in 0..5) tryAlt(0) }, 45_000)          // nothing readable after 45 s: other sites
        web.loadUrl("https://www.google.com/search?q=" + java.net.URLEncoder.encode("features of $query", "UTF-8") + "&hl=en&gl=in")
    }

    private class Alt(val name: String, val domain: String, val rx: String, val suffix: String) {
        fun open(link: String) = link.substringBefore('?').substringBefore('#') + suffix
    }
    private val ALTS = listOf(
        Alt("Smartprix", "smartprix.com", """^https?://(www\.)?smartprix\.com/mobiles/[a-z0-9-]+-ppd[a-z0-9]+/?(\?.*)?$""", ""),
        Alt("91mobiles", "91mobiles.com", """^https?://(www\.)?91mobiles\.com/[a-z0-9-]+-price-in-india/?(\?.*)?$""", "?ty=specs"),
        Alt("Beebom Gadgets", "gadgets.beebom.com", """^https?://gadgets\.beebom\.com/mobile/[a-z0-9-]+/?(\?.*)?$""", "?view=specs"))

    // the first link on the Google results page that matches a site's phone page address (RX is replaced by the pattern)
    private val CLICK_SITE = """(function(rx){var re=new RegExp(rx),as=document.querySelectorAll('a[href]');for(var i=0;i<as.length;i++){var h=as[i].href||'';if(re.test(h))return h;}return '';})(RX)"""

    // the link that starts with https://m.gsmarena.com comes first; any other GSMArena phone page is the fallback
    private val CLICK_GSMARENA = """(function(){var as=document.querySelectorAll('a[href]'),any='';for(var i=0;i<as.length;i++){var h=as[i].href||'';
var m=h.match(/https?:\/\/(www\.|m\.)?gsmarena\.com\/[a-z0-9_]+-\d+\.php/);if(!m)continue;
if(/^https?:\/\/m\.gsmarena\.com/.test(m[0]))return m[0];if(!any)any=m[0];}return any;})()"""

    // "challenge" (human check) | "phone" (spec page) | "list:<url>" (product title that matches the query) | "other"
    private val GSM_STATE = """(function(){var q=QUERY;var b=(document.body&&document.body.innerText||'').slice(0,800).toLowerCase(),t=(document.title||'').toLowerCase();
if(t.indexOf('just a moment')>=0||b.indexOf('verify you are human')>=0||b.indexOf('verifying you are human')>=0||b.indexOf('checking your browser')>=0||b.indexOf('security verification')>=0||b.indexOf('checking if the site connection')>=0)return 'challenge';
if(document.querySelector('td.nfo')||document.querySelector('#specs-list'))return 'phone';
var toks=q.split(/\s+/).filter(function(x){return x}),best=null,bl=1e9,as=document.querySelectorAll('.makers a, #review-body a, .section-body a');
for(var i=0;i<as.length;i++){var h=as[i].getAttribute('href')||'';if(!/^[a-z0-9_]+-\d+\.php$/.test(h)||/news|review|hands|vs/.test(h))continue;
var txt=(as[i].innerText||'').toLowerCase().replace(/\+/g,' plus ');var ok=true;for(var k=0;k<toks.length;k++){if(txt.indexOf(toks[k].replace(/\+/g,'plus'))<0){ok=false;break}}
if(ok&&txt.length<bl){best=as[i];bl=txt.length}}
if(!best&&location.href.indexOf('results.php3')>=0){best=document.querySelector('.makers li a')}
return best?'list:'+best.href:'other';})()"""

    private val HIGHLIGHT_SPECS = """(function(){var rules=RULES,sec='',first=null;
document.querySelectorAll('tr').forEach(function(tr){var th=tr.querySelector('th');if(th&&th.innerText.trim())sec=th.innerText.trim();
var t=tr.querySelector('td.ttl'),n=tr.querySelector('td.nfo');if(!n)return;var lab=t?t.innerText.trim():'';
rules.forEach(function(r){if(new RegExp('^(?:'+r[0]+')$','i').test(sec)&&(r[1]=='.*'||new RegExp(r[1],'i').test(lab))){
tr.querySelectorAll('td').forEach(function(x){x.style.background='#ffeb3b';x.style.color='#000'});if(!first)first=tr;}});});
if(first)first.scrollIntoView({block:'center'});return first?'1':'0';})()"""

    // ------------------------------------------------------------ prices
    private fun price(query: String, sites: JSONArray, urls: JSONObject, my: Int) {
        val results = JSONObject()
        val list = (0 until sites.length()).map { sites.getString(it) }
        fun panel(): String = try {
            val arr = JSONArray(Brain.shopLines(results.toString(), JSONArray(list.filter { results.has(it) }).toString()))
            (0 until arr.length()).joinToString("\n") { arr.getString(it) }
        } catch (_: Throwable) { "" }
        fun finishAll() {
            if (my != gen) return
            val text = try { Brain.shopSummary(results.toString(), query) } catch (_: Throwable) { "I couldn't compare the prices." }
            val best = try { JSONObject(Brain.shopBest(results.toString())) } catch (_: Throwable) { JSONObject() }
            if (best.has("site")) {
                say(panel() + "\nGoing back to the cheapest: ${best.getString("site")}...")
                var done = false
                pageDone = { _ ->
                    if (!done && my == gen) { done = true
                        main.postDelayed({
                            js(HIGHLIGHT_PRICE.replace("PRICE", best.getDouble("price").toString())) { say(panel() + "\n" + text + "\nCheapest price marked.") }
                        }, 4500)
                    }
                }
                web.loadUrl(urls.getString(best.getString("site")))
            } else say(panel() + "\n" + text)
            BrowserBridge.finish(text)
        }
        fun next(i: Int) {
            if (my != gen) return
            if (i >= list.size) { finishAll(); return }
            val site = list[i]
            say((panel().takeIf { it.isNotBlank() }?.plus("\n") ?: "") + "Checking $site (${i + 1} of ${list.size})...")
            var read = false
            fun read() {
                if (read || my != gen) return; read = true
                js("window.scrollBy(0, 900); 1") { }
                main.postDelayed({
                    js("(function(){return document.body.innerText})()") { text ->
                        try { results.put(site, JSONArray(Brain.shopScreen(JSONArray(text.split("\n")).toString(), query, site))) } catch (_: Throwable) {}
                        next(i + 1)
                    }
                }, 1800)
            }
            pageDone = { _ -> main.postDelayed({ read() }, 4500) }
            main.postDelayed({ read() }, 25_000)          // some shops never finish loading
            web.loadUrl(urls.getString(site))
        }
        next(0)
    }

    private val HIGHLIGHT_PRICE = """(function(p){var els=document.querySelectorAll('span,div,p,b,strong,a');var hit=null;
for(var i=0;i<els.length;i++){var e=els[i];if(e.children.length>2)continue;var t=(e.innerText||'').trim();
var m=t.match(/^(?:₹|Rs\.?)\s?([\d,]+(?:\.\d\d)?)/);if(m&&parseFloat(m[1].replace(/,/g,''))==p){hit=e;break;}}
if(hit){hit.style.background='#ffeb3b';hit.style.color='#000';hit.style.outline='3px solid #ff5722';hit.scrollIntoView({block:'center'});return '1'}return '0'})(PRICE)"""

    override fun onBackPressed() { if (web.canGoBack()) web.goBack() else super.onBackPressed() }
    override fun onDestroy() { gen++; BrowserBridge.finish("The browser was closed."); web.destroy(); super.onDestroy() }
}
