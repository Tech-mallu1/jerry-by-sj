package com.techmallu.jerry

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.PixelFormat
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.os.SystemClock
import android.provider.Settings
import android.view.View
import android.view.WindowManager
import android.webkit.CookieManager
import android.webkit.RenderProcessGoneDetail
import android.webkit.WebChromeClient
import android.webkit.WebView
import android.webkit.WebViewClient
import org.json.JSONObject
import org.json.JSONTokener
import java.net.URLEncoder
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * Asks Google's AI Mode inside Jerry's own hidden browser: nothing opens on screen, no app is switched, nothing flickers.
 * The page is loaded in an invisible full-size WebView (it shares cookies with Jerry's browser, so a Google sign-in done there is used),
 * and its text is read through JavaScript every second until the answer has stopped growing. aimode.py turns the page text into lines.
 * If Google shows a robot check or the page never answers, [ask] returns null and GoogleAi uses the on-screen way instead.
 * Blocking: call from a worker thread.
 */
object AiWeb {
    private val ui = Handler(Looper.getMainLooper())
    private var web: WebView? = null
    private var wm: WindowManager? = null
    private val idleKill = Runnable { destroy() }
    @Volatile var lastProblem = ""

    // a current Chrome-on-phone identity, so Google serves the normal page and not the plain "app" one
    private const val UA = "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"

    @SuppressLint("SetJavaScriptEnabled")
    private fun ensure(ctx: Context) {
        if (web != null) return
        val app = ctx.applicationContext
        val w = WebView(app)
        w.settings.apply {
            javaScriptEnabled = true; domStorageEnabled = true; databaseEnabled = true
            userAgentString = UA; useWideViewPort = true; loadWithOverviewMode = true; mediaPlaybackRequiresUserGesture = true
        }
        CookieManager.getInstance().apply { setAcceptCookie(true); setAcceptThirdPartyCookies(w, true) }
        w.webChromeClient = WebChromeClient()
        w.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(v: WebView, r: android.webkit.WebResourceRequest): Boolean {
                val s = r.url.scheme ?: return false
                return s != "http" && s != "https"
            }
            override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean { destroy(); return true }
        }
        val dm = app.resources.displayMetrics
        val m = app.getSystemService(Context.WINDOW_SERVICE) as WindowManager
        if (Settings.canDrawOverlays(app)) {
            // a real-size but see-through window that lets every touch through: the page lays out and runs normally, and nobody sees it
            val type = if (Build.VERSION.SDK_INT >= 26) WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY else @Suppress("DEPRECATION") WindowManager.LayoutParams.TYPE_PHONE
            val lp = WindowManager.LayoutParams(dm.widthPixels, dm.heightPixels, type,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE or WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE or
                    WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL or WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS, PixelFormat.TRANSLUCENT).apply { alpha = 0.01f }
            try { m.addView(w, lp); wm = m } catch (_: Throwable) {}
        }
        if (wm == null) { w.measure(View.MeasureSpec.makeMeasureSpec(dm.widthPixels, View.MeasureSpec.EXACTLY), View.MeasureSpec.makeMeasureSpec(dm.heightPixels, View.MeasureSpec.EXACTLY)); w.layout(0, 0, dm.widthPixels, dm.heightPixels) }
        web = w
    }

    private fun destroy() {
        ui.removeCallbacks(idleKill)
        val w = web ?: return
        web = null
        try { wm?.removeView(w) } catch (_: Throwable) {}
        wm = null
        try { w.stopLoading(); w.destroy() } catch (_: Throwable) {}
    }

    /** Runs JavaScript on the page and returns its string result ("" on any problem). */
    private fun eval(code: String): String {
        val latch = CountDownLatch(1)
        var out = ""
        ui.post {
            val w = web
            if (w == null) latch.countDown()
            else try {
                w.evaluateJavascript(code) { raw ->
                    out = try { val v = JSONTokener(raw ?: "null").nextValue(); if (v == JSONObject.NULL) "" else v.toString() } catch (_: Throwable) { "" }
                    latch.countDown()
                }
            } catch (_: Throwable) { latch.countDown() }
        }
        latch.await(6, TimeUnit.SECONDS)
        return out
    }

    private const val READ = "(function(){var r=document.querySelector('[role=\"main\"]')||document.body;" +
        "return JSON.stringify({t:(r&&r.innerText)||'',u:location.href});})()"
    private const val ACCEPT = "(function(){var b=Array.from(document.querySelectorAll('button,[role=button]')).find(function(x){return /accept all/i.test(x.innerText||'')});" +
        "if(b){b.click();return 'ok'}return ''})()"

    /** The answer's lines as JSON, or null (see [lastProblem]). */
    fun ask(ctx: Context, prompt: String): String? {
        lastProblem = ""
        try {
            ui.post { ensure(ctx); ui.removeCallbacks(idleKill) }
            SystemClock.sleep(150)
            val url = "https://www.google.com/search?udm=50&q=" + URLEncoder.encode(prompt, "UTF-8")
            ui.post { web?.loadUrl(url) }
            val start = SystemClock.uptimeMillis()
            var last = -1; var stable = 0; var best: String? = null; var consentTried = false
            while (SystemClock.uptimeMillis() - start < 75_000) {
                SystemClock.sleep(1000)
                val page = eval(READ)
                if (page.isEmpty()) continue
                val r = try { JSONObject(Brain.aiModePage(page, prompt)) } catch (_: Throwable) { continue }
                when (r.optString("state")) {
                    "blocked" -> { lastProblem = "blocked"; return null }
                    "consent" -> { if (!consentTried) { consentTried = true; eval(ACCEPT) }; continue }
                }
                val arr = r.optJSONArray("lines") ?: continue
                var len = 0
                for (i in 0 until arr.length()) len += arr.getString(i).length
                if (len < 40) { stable = 0; continue }
                best = arr.toString()
                if (len == last) stable++ else stable = 0
                last = len
                if ((r.optBoolean("done") && stable >= 1) || stable >= 4) return best
            }
            lastProblem = "timeout"
            return null
        } catch (t: Throwable) {
            lastProblem = "error"
            return null
        } finally {
            ui.postDelayed(idleKill, 180_000)        // kept warm for the next question, freed after three quiet minutes
            ui.post { try { web?.loadUrl("about:blank") } catch (_: Throwable) {} }
        }
    }
}
