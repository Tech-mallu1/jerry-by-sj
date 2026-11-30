package com.techmallu.jerry

import android.app.admin.DevicePolicyManager
import android.content.ComponentName
import android.content.Context
import android.content.pm.PackageManager
import org.json.JSONObject

/**
 * The two kinds of extra power Jerry can have:
 *  - Device Owner (given once over ADB): lock, reboot, suspend apps, grant its own permissions.
 *  - Root (KernelSU / Magisk `su`): network switches, reboot, suspend apps, call state.
 * Every function reports what is missing instead of failing silently. Call [run] off the main thread.
 */
object Priv {
    private fun dpm(ctx: Context) = ctx.getSystemService(Context.DEVICE_POLICY_SERVICE) as DevicePolicyManager
    private fun admin(ctx: Context) = ComponentName(ctx, AdminReceiver::class.java)

    fun isOwner(ctx: Context): Boolean = try { dpm(ctx).isDeviceOwnerApp(ctx.packageName) } catch (_: Throwable) { false }
    fun isAdmin(ctx: Context): Boolean = try { dpm(ctx).isAdminActive(admin(ctx)) } catch (_: Throwable) { false }

    @Volatile private var rootCache: Boolean? = null
    fun hasRoot(refresh: Boolean = false): Boolean {
        if (!refresh) rootCache?.let { return it }
        val r = su("id -u")?.second?.trim() == "0"
        rootCache = r
        return r
    }

    /** Runs a command as root. Returns (exit code, output) or null if su is missing / refused. */
    fun su(cmd: String): Pair<Int, String>? = try {
        val p = ProcessBuilder("su", "-c", cmd).redirectErrorStream(true).start()
        val out = p.inputStream.bufferedReader().readText()
        Pair(p.waitFor(), out)
    } catch (_: Throwable) { null }

    fun status(ctx: Context): String =
        "Device Owner: " + (if (isOwner(ctx)) "yes" else "no") +
            "\nDevice admin: " + (if (isAdmin(ctx)) "yes" else "no") +
            "\nRoot: " + (if (hasRoot(true)) "yes" else "no or not granted")

    private val FOCUS_DEFAULT = "com.instagram.android,com.facebook.katana,com.zhiliaoapp.musically,com.twitter.android,com.snapchat.android"

    fun focusList(ctx: Context): List<String> =
        Prefs.str(ctx, "focus_pkgs", FOCUS_DEFAULT).split(",").map { it.trim() }.filter { it.isNotEmpty() }

    fun run(ctx: Context, a: JSONObject): Pair<Boolean, String> = try {
        when (a.optString("op")) {
            "lock" -> lock(ctx)
            "reboot" -> reboot(ctx)
            "focus" -> focus(ctx, a.optBoolean("on"))
            "net" -> net(a.optString("what"), a.optBoolean("on"))
            "charge_limit" -> chargeLimit(a.optInt("pct", 80))
            "camera" -> camera(ctx, a.optBoolean("on"))
            "clip_clear" -> clipClear(ctx)
            else -> Pair(false, "I don't know that control.")
        }
    } catch (t: Throwable) { Pair(false, "That failed: " + (t.message ?: "unknown error")) }

    /** Device Owner only: switch every camera off (privacy) or back on. */
    private fun camera(ctx: Context, on: Boolean): Pair<Boolean, String> {
        if (!isOwner(ctx)) return Pair(false, "Switching cameras off for the whole phone needs Device Owner.")
        dpm(ctx).setCameraDisabled(admin(ctx), !on)
        return Pair(true, if (on) "Cameras are back on." else "All cameras are off. Say enable cameras to bring them back.")
    }

    private fun clipClear(ctx: Context): Pair<Boolean, String> {
        val cm = ctx.getSystemService(Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
        if (android.os.Build.VERSION.SDK_INT >= 28) cm.clearPrimaryClip()
        else cm.setPrimaryClip(android.content.ClipData.newPlainText("", ""))
        return Pair(true, "")
    }

    /** Spoken self check: what is switched on and what is missing. */
    fun health(ctx: Context): String {
        val parts = ArrayList<String>()
        parts.add(if (JerryAccessibilityService.instance != null) "Screen access is on" else "Screen access is OFF")
        parts.add(if (isOwner(ctx)) "Device Owner is set" else "Device Owner is not set")
        parts.add(if (hasRoot(true)) "root works" else "no root")
        parts.add(if (Prefs.flag(ctx, "jobwatch_on", false)) "job alerts every 4 hours are on" else "job alerts are off")
        parts.add(if (Prefs.flag(ctx, BusWatch.ON, false)) "mom's bus tracking is on" else "bus tracking is off")
        parts.add(if (Prefs.str(ctx, AutoUpdate.KEY_URL, "").isNotBlank()) "update address is set" else "no update address")
        val py = try { Brain.skillsJson(); "the Python brain answers" } catch (_: Throwable) { "the Python brain did not answer" }
        parts.add(py)
        return parts.joinToString(". ") + "."
    }

    private fun lock(ctx: Context): Pair<Boolean, String> {
        if (isAdmin(ctx)) { dpm(ctx).lockNow(); return Pair(true, "") }
        if (hasRoot()) { su("input keyevent 223"); return Pair(true, "") }
        return Pair(false, "To lock the phone I need Device Owner or root. Open the Jerry app and see the Device power card.")
    }

    private fun reboot(ctx: Context): Pair<Boolean, String> {
        if (isOwner(ctx)) { dpm(ctx).reboot(admin(ctx)); return Pair(true, "") }
        if (hasRoot()) { su("reboot"); return Pair(true, "") }
        return Pair(false, "Rebooting needs Device Owner or root.")
    }

    private fun focus(ctx: Context, on: Boolean): Pair<Boolean, String> {
        val pkgs = focusList(ctx).filter { p ->
            try { ctx.packageManager.getPackageInfo(p, 0); true } catch (_: PackageManager.NameNotFoundException) { false }
        }
        if (pkgs.isEmpty()) return Pair(true, "None of your distracting apps are installed.")
        if (isOwner(ctx)) {
            val failed = dpm(ctx).setPackagesSuspended(admin(ctx), pkgs.toTypedArray(), on)
            return Pair(failed.size < pkgs.size, "")
        }
        if (hasRoot()) {
            for (p in pkgs) su(if (on) "pm suspend $p" else "pm unsuspend $p")
            return Pair(true, "")
        }
        return Pair(false, "Focus mode needs Device Owner or root.")
    }

    private fun net(what: String, on: Boolean): Pair<Boolean, String> {
        if (!hasRoot()) return Pair(false, "That switch needs root access. Grant Jerry root in KernelSU first.")
        val word = if (on) "enable" else "disable"
        val r = when (what) {
            "wifi" -> su("svc wifi $word")
            "data" -> su("svc data $word")
            "airplane" -> su("cmd connectivity airplane-mode $word")
            else -> null
        }
        return Pair(r != null && r.first == 0, "")
    }

    /** Best effort: some kernels expose a charge-stop threshold. Most Xiaomi phones do not; Battery protection in Settings is the fallback. */
    private fun chargeLimit(pct: Int): Pair<Boolean, String> {
        if (!hasRoot()) return Pair(false, "Setting a charge limit needs root.")
        val nodes = listOf(
            "/sys/class/power_supply/battery/charge_control_end_threshold",
            "/sys/class/power_supply/battery/charge_stop_level",
            "/sys/devices/platform/battery/charge_limit"
        )
        for (n in nodes) {
            val ok = su("test -w $n && echo $pct > $n")
            if (ok != null && ok.first == 0) return Pair(true, "Charge limit set to $pct percent. It resets after a reboot.")
        }
        return Pair(false, "This phone has no charge limit switch I can reach. Try Battery protection in Settings.")
    }

    /** Device Owner only: pre-approve the permissions Jerry needs so no dialogs appear. */
    fun grantOwnPermissions(ctx: Context): Pair<Boolean, String> {
        if (!isOwner(ctx)) return Pair(false, "Device Owner is not set.")
        val perms = listOf(
            android.Manifest.permission.RECORD_AUDIO, android.Manifest.permission.CALL_PHONE,
            android.Manifest.permission.READ_CONTACTS, android.Manifest.permission.READ_PHONE_STATE,
            android.Manifest.permission.READ_CALL_LOG, android.Manifest.permission.CAMERA,
            android.Manifest.permission.ANSWER_PHONE_CALLS
        )
        var n = 0
        for (p in perms) {
            if (dpm(ctx).setPermissionGrantState(admin(ctx), ctx.packageName, p, DevicePolicyManager.PERMISSION_GRANT_STATE_GRANTED)) n++
        }
        return Pair(n > 0, "Granted $n permissions.")
    }

    /** The safety button: gives Device Owner back so the app can be uninstalled normally. */
    fun release(ctx: Context): Boolean = try {
        if (isOwner(ctx)) { dpm(ctx).clearDeviceOwnerApp(ctx.packageName); true } else false
    } catch (_: Throwable) { false }
}
