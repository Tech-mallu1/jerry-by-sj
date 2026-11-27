package com.techmallu.jerry

import android.Manifest
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.provider.ContactsContract
import androidx.core.content.ContextCompat
import org.json.JSONArray
import org.json.JSONObject

object Contacts {
    fun allowed(ctx: Context) =
        ContextCompat.checkSelfPermission(ctx, Manifest.permission.READ_CONTACTS) == PackageManager.PERMISSION_GRANTED

    /** [{name, phone, email}] - one entry per contact (first number / first email). */
    fun json(ctx: Context): String {
        if (!allowed(ctx)) return "[]"
        val byId = LinkedHashMap<Long, JSONObject>()
        try {
            ctx.contentResolver.query(
                ContactsContract.CommonDataKinds.Phone.CONTENT_URI,
                arrayOf(
                    ContactsContract.CommonDataKinds.Phone.CONTACT_ID,
                    ContactsContract.CommonDataKinds.Phone.DISPLAY_NAME,
                    ContactsContract.CommonDataKinds.Phone.NUMBER
                ), null, null, null
            )?.use { c ->
                while (c.moveToNext() && byId.size < 4000) {
                    val id = c.getLong(0)
                    if (byId.containsKey(id)) continue
                    val name = c.getString(1) ?: continue
                    byId[id] = JSONObject().put("name", name).put("phone", c.getString(2) ?: "").put("email", "")
                }
            }
            ctx.contentResolver.query(
                ContactsContract.CommonDataKinds.Email.CONTENT_URI,
                arrayOf(
                    ContactsContract.CommonDataKinds.Email.CONTACT_ID,
                    ContactsContract.CommonDataKinds.Email.DISPLAY_NAME,
                    ContactsContract.CommonDataKinds.Email.ADDRESS
                ), null, null, null
            )?.use { c ->
                while (c.moveToNext()) {
                    val id = c.getLong(0)
                    val addr = c.getString(2) ?: continue
                    val existing = byId[id]
                    if (existing != null) {
                        if (existing.optString("email").isEmpty()) existing.put("email", addr)
                    } else if (byId.size < 4000) {
                        val name = c.getString(1) ?: continue
                        byId[id] = JSONObject().put("name", name).put("phone", "").put("email", addr)
                    }
                }
            }
        } catch (_: Exception) {}
        val arr = JSONArray()
        for (o in byId.values) arr.put(o)
        return arr.toString()
    }

    fun nameForNumber(ctx: Context, number: String?): String? {
        if (number.isNullOrBlank() || !allowed(ctx)) return null
        return try {
            val uri = Uri.withAppendedPath(ContactsContract.PhoneLookup.CONTENT_FILTER_URI, Uri.encode(number))
            ctx.contentResolver.query(uri, arrayOf(ContactsContract.PhoneLookup.DISPLAY_NAME), null, null, null)
                ?.use { if (it.moveToFirst()) it.getString(0) else null }
        } catch (_: Exception) { null }
    }
}

object Apps {
    /** [{label, pkg}] for every launchable app. */
    fun json(ctx: Context): String {
        val pm = ctx.packageManager
        val intent = Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        val arr = JSONArray()
        try {
            for (ri in pm.queryIntentActivities(intent, 0)) {
                arr.put(JSONObject().put("label", ri.loadLabel(pm).toString()).put("pkg", ri.activityInfo.packageName))
            }
        } catch (_: Exception) {}
        return arr.toString()
    }

    fun label(ctx: Context, pkg: String): String = try {
        val pm = ctx.packageManager
        pm.getApplicationLabel(pm.getApplicationInfo(pkg, 0)).toString()
    } catch (_: Exception) { "" }

    fun installed(ctx: Context, pkg: String): Boolean = try {
        ctx.packageManager.getPackageInfo(pkg, 0); true
    } catch (_: Exception) { false }
}
