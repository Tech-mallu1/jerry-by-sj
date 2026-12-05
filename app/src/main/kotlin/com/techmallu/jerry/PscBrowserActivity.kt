package com.techmallu.jerry

import android.annotation.SuppressLint
import android.app.Activity
import android.content.Context
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.Canvas
import android.os.Bundle
import android.view.Gravity
import android.view.ViewGroup
import android.view.WindowManager
import android.webkit.CookieManager
import android.webkit.WebChromeClient
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.FrameLayout
import android.widget.TextView
import org.json.JSONArray
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * Jerry's own browser window. Jerry drives the page through its DOM (reads boxes and buttons, fills and clicks them directly),
 * so it does not depend on Chrome's accessibility tree or on tapping tiny zoomed-out boxes. You can watch it, and pinch to zoom.
 */
class PscBrowserActivity : Activity() {
    private var wv: WebView? = null

    companion object {
        @Volatile var inst: PscBrowserActivity? = null
        @Volatile var lastError: String = ""
        @Volatile var lastUrl: String = ""

        fun open(ctx: Context, url: String) {
            ctx.startActivity(Intent(ctx, PscBrowserActivity::class.java).putExtra("url", url).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP))
        }

        fun close() { inst?.runOnUiThread { inst?.finish() } }

        /** Run JavaScript and return what it returned as a string ("" on a failure). Call from a worker thread. */
        fun js(script: String, timeoutMs: Long = 9_000): String {
            val w = inst?.wv ?: return ""
            val latch = CountDownLatch(1)
            var out = ""
            w.post {
                try {
                    w.evaluateJavascript(script) { r ->
                        out = try { if (r == null || r == "null") "" else JSONArray("[$r]").optString(0) } catch (_: Exception) { "" }
                        latch.countDown()
                    }
                } catch (_: Throwable) { latch.countDown() }
            }
            latch.await(timeoutMs, TimeUnit.MILLISECONDS)
            return out
        }

        /** A picture of the page as shown now (for reading a captcha when the canvas route is blocked). */
        fun snap(): Bitmap? {
            val a = inst ?: return null
            val w = a.wv ?: return null
            val latch = CountDownLatch(1)
            var b: Bitmap? = null
            w.post {
                try { b = Bitmap.createBitmap(w.width, w.height, Bitmap.Config.ARGB_8888).also { w.draw(Canvas(it)) } } catch (_: Throwable) {}
                latch.countDown()
            }
            latch.await(5, TimeUnit.SECONDS)
            return b
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        val root = FrameLayout(this)
        val w = WebView(this)
        w.settings.apply {
            javaScriptEnabled = true; domStorageEnabled = true
            useWideViewPort = true; loadWithOverviewMode = true
            setSupportZoom(true); builtInZoomControls = true; displayZoomControls = false
            mixedContentMode = WebSettings.MIXED_CONTENT_COMPATIBILITY_MODE
        }
        CookieManager.getInstance().setAcceptCookie(true)
        w.setBackgroundColor(android.graphics.Color.WHITE)                  // never show the dark app background through the page
        if (android.os.Build.VERSION.SDK_INT in 29..32) {
            @Suppress("DEPRECATION") w.settings.forceDark = WebSettings.FORCE_DARK_OFF       // no automatic dark mode: it turned the page black
        }
        if (android.os.Build.VERSION.SDK_INT >= 33) w.settings.isAlgorithmicDarkeningAllowed = false
        w.webViewClient = object : WebViewClient() {
            override fun onReceivedError(view: WebView, req: android.webkit.WebResourceRequest, err: android.webkit.WebResourceError) {
                if (req.isForMainFrame) lastError = "${err.description} (${req.url.host})"
            }
            override fun onReceivedSslError(view: WebView, handler: android.webkit.SslErrorHandler, error: android.net.http.SslError) {
                lastError = "The site's security certificate was rejected"; handler.cancel()                // never send a password over a bad certificate
            }
            override fun onPageFinished(view: WebView, url: String) { lastUrl = url }
        }
        w.webChromeClient = WebChromeClient()
        root.addView(w, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        val x = TextView(this).apply {
            text = "  Close  "; textSize = 13f; setTextColor(0xFFFFFFFF.toInt()); setBackgroundColor(0xAA000000.toInt()); setPadding(24, 12, 24, 12)
            setOnClickListener { finish() }
        }
        root.addView(x, FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM or Gravity.END))
        setContentView(root)
        wv = w
        inst = this
        lastError = ""; lastUrl = ""
        w.loadUrl(intent.getStringExtra("url") ?: "about:blank")
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        intent.getStringExtra("url")?.let { wv?.loadUrl(it) }
    }

    @Deprecated("Deprecated in Java")
    override fun onBackPressed() { val w = wv; if (w != null && w.canGoBack()) w.goBack() else finish() }

    override fun onDestroy() {
        if (inst === this) inst = null
        wv?.destroy(); wv = null
        super.onDestroy()
    }
}
