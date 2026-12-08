package com.techmallu.jerry

import android.content.Context

/** The one transparent mic bubble, shared by the wake-word service and the session so it never disappears while a video plays. */
object Bubble {
    private var orb: OverlayOrb? = null

    fun show(ctx: Context) {
        if (orb != null) return
        val app = ctx.applicationContext
        orb = OverlayOrb(app) { JerryService.bubbleTap(app) }.also { it.show() }
        Captions.show(app)
    }

    fun hide() { orb?.hide(); orb = null; Captions.hide() }

    fun isShown() = orb != null

    fun dim(on: Boolean) { orb?.setDim(on) }
}
