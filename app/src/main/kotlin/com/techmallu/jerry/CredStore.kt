package com.techmallu.jerry

import android.content.Context
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.Base64
import java.security.KeyStore
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import javax.crypto.spec.GCMParameterSpec

/** Your Thulasi user ID and password, encrypted with a key that lives in the Android Keystore (never leaves the phone, never in a plain file). */
object CredStore {
    private const val ALIAS = "jerry_psc_key"

    private fun key(): SecretKey {
        val ks = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        (ks.getKey(ALIAS, null) as? SecretKey)?.let { return it }
        val g = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
        g.init(KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).setKeySize(256).build())
        return g.generateKey()
    }

    private fun enc(s: String): String {
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.ENCRYPT_MODE, key())
        return Base64.encodeToString(c.iv + c.doFinal(s.toByteArray(Charsets.UTF_8)), Base64.NO_WRAP)
    }

    private fun dec(s: String): String {
        val raw = Base64.decode(s, Base64.NO_WRAP)
        val c = Cipher.getInstance("AES/GCM/NoPadding")
        c.init(Cipher.DECRYPT_MODE, key(), GCMParameterSpec(128, raw, 0, 12))
        return String(c.doFinal(raw, 12, raw.size - 12), Charsets.UTF_8)
    }

    fun save(ctx: Context, user: String, pass: String): Boolean = try {
        Prefs.setStr(ctx, Prefs.PSC_USER, enc(user.trim()))
        Prefs.setStr(ctx, Prefs.PSC_PASS, enc(pass))
        true
    } catch (_: Throwable) { false }

    /** (user, password) or null when none is saved. */
    fun get(ctx: Context): Pair<String, String>? = try {
        val u = Prefs.str(ctx, Prefs.PSC_USER, ""); val p = Prefs.str(ctx, Prefs.PSC_PASS, "")
        if (u.isEmpty() || p.isEmpty()) null else dec(u) to dec(p)
    } catch (_: Throwable) { null }

    fun has(ctx: Context) = Prefs.str(ctx, Prefs.PSC_USER, "").isNotEmpty()

    fun clear(ctx: Context) { Prefs.setStr(ctx, Prefs.PSC_USER, ""); Prefs.setStr(ctx, Prefs.PSC_PASS, "") }
}
