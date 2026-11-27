package com.techmallu.jerry

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.telephony.PhoneNumberUtils
import android.telephony.TelephonyManager
import androidx.core.content.ContextCompat
import org.json.JSONObject
import java.util.Locale

/** Runs an action the user already confirmed. [done] is called once with success/failure. */
object Actions {
    private const val GMAIL = "com.google.android.gm"
    private val WHATSAPP = listOf("com.whatsapp", "com.whatsapp.w4b")
    private val TELEGRAM = listOf("org.telegram.messenger", "org.telegram.messenger.web")

    fun run(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        try {
            when (a.getString("kind")) {
                "email" -> email(ctx, a, done)
                "whatsapp" -> whatsapp(ctx, a, done)
                "telegram" -> telegram(ctx, a, done)
                "call" -> call(ctx, a, done)
                "open_app" -> done(openApp(ctx, a.getString("package")))
                "ui_click" -> a11y(done) { done(it.clickByLabel(a.getString("label"))) }
                "scroll" -> a11y(done) { done(it.swipe(a.getString("dir"))) }
                "back" -> a11y(done) { done(it.back()) }
                "home" -> a11y(done) { done(it.home()) }
                else -> done(false)
            }
        } catch (e: Exception) {
            done(false)
        }
    }

    private fun a11y(done: (Boolean) -> Unit, block: (JerryAccessibilityService) -> Unit) {
        val svc = JerryAccessibilityService.instance
        if (svc == null) done(false) else block(svc)
    }

    private fun start(ctx: Context, i: Intent): Boolean = try {
        i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        ctx.startActivity(i); true
    } catch (e: Exception) { false }

    // ------------------------------------------------------------ Gmail
    private fun email(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val i = Intent(Intent.ACTION_SENDTO).apply {
            data = Uri.parse("mailto:")
            putExtra(Intent.EXTRA_EMAIL, arrayOf(a.getString("to")))
            putExtra(Intent.EXTRA_SUBJECT, a.optString("subject"))
            putExtra(Intent.EXTRA_TEXT, a.optString("body"))
        }
        val inGmail = start(ctx, Intent(i).setPackage(GMAIL))
        if (!inGmail && !start(ctx, i)) { done(false); return }
        clickSend(if (inGmail) setOf(GMAIL) else null, done)
    }

    private fun clickSend(pkgs: Collection<String>?, done: (Boolean) -> Unit) {
        val svc = JerryAccessibilityService.instance
        if (svc == null) { done(false); return }
        svc.waitAndClick(JerryAccessibilityService.SEND_LABELS, pkgs, true, 10_000, 1_800, done)
    }

    // ------------------------------------------------------------ WhatsApp
    private fun whatsapp(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val digits = e164(ctx, a.optString("phone"))
        if (digits.isEmpty()) { done(false); return }
        val uri = Uri.parse("https://wa.me/$digits?text=" + Uri.encode(a.optString("text")))
        val i = Intent(Intent.ACTION_VIEW, uri)
        WHATSAPP.firstOrNull { Apps.installed(ctx, it) }?.let { i.setPackage(it) }
        if (!start(ctx, i)) { done(false); return }
        clickSend(WHATSAPP.toSet(), done)
    }

    // ------------------------------------------------------------ Telegram
    private fun telegram(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val pkg = TELEGRAM.firstOrNull { Apps.installed(ctx, it) }
        val svc = JerryAccessibilityService.instance
        if (pkg == null || svc == null) { done(false); return }
        val names = ArrayList<String>()
        names.add(a.optString("name"))
        a.optJSONArray("alt_names")?.let { arr -> for (k in 0 until arr.length()) names.add(arr.getString(k)) }
        val i = Intent(Intent.ACTION_SEND).apply {
            type = "text/plain"
            putExtra(Intent.EXTRA_TEXT, a.optString("text"))
            setPackage(pkg)
        }
        if (!start(ctx, i)) { done(false); return }
        val pkgs = TELEGRAM.toSet()
        // 1) pick the chat in Telegram's share list, 2) press Send in the confirm sheet
        svc.waitAndClick(names.filter { it.isNotBlank() }.distinct(), pkgs, false, 8_000, 1_800) { picked ->
            if (!picked) done(false)
            else svc.waitAndClick(JerryAccessibilityService.SEND_LABELS, pkgs, true, 6_000, 900, done)
        }
    }

    // ------------------------------------------------------------ calls + apps
    private fun call(ctx: Context, a: JSONObject, done: (Boolean) -> Unit) {
        val granted = ContextCompat.checkSelfPermission(ctx, Manifest.permission.CALL_PHONE) == PackageManager.PERMISSION_GRANTED
        val action = if (granted) Intent.ACTION_CALL else Intent.ACTION_DIAL
        done(start(ctx, Intent(action, Uri.fromParts("tel", a.getString("phone"), null))))
    }

    private fun openApp(ctx: Context, pkg: String): Boolean {
        val i = ctx.packageManager.getLaunchIntentForPackage(pkg) ?: return false
        return start(ctx, i)
    }

    private fun e164(ctx: Context, raw: String): String {
        if (raw.isBlank()) return ""
        val tm = ctx.getSystemService(Context.TELEPHONY_SERVICE) as? TelephonyManager
        val iso = (tm?.simCountryIso?.takeIf { it.isNotBlank() }
            ?: tm?.networkCountryIso?.takeIf { it.isNotBlank() }
            ?: Locale.getDefault().country.takeIf { it.isNotBlank() } ?: "IN").uppercase()
        val formatted = try { PhoneNumberUtils.formatNumberToE164(raw, iso) } catch (_: Exception) { null }
        val digits = (formatted ?: raw).filter { it.isDigit() }
        return if (formatted == null && digits.length == 10 && iso == "IN") "91$digits" else digits
    }
}
