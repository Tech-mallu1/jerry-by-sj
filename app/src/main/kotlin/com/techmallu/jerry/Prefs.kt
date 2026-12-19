package com.techmallu.jerry

import android.content.Context

/** Tiny SharedPreferences wrapper. */
object Prefs {
    const val LANG = "lang"                     // auto | en | ml
    const val LAST_LANG = "last_lang"           // en | ml  (last language you spoke)
    const val CONFIRM_SCREEN = "confirm_screen" // ask before tapping things on screen
    const val NO_CONFIRM = "no_confirm"         // act without asking (emails/messages still confirmed)
    const val ANN_CALLS = "ann_calls"
    const val ANN_MSGS = "ann_msgs"
    const val ANN_PREVIEW = "ann_preview"       // read message text, not just the sender
    const val ANN_NOTIFS = "ann_notifs"         // every other notification
    const val ANN_WEATHER = "ann_weather"
    const val QUIET_HOURS = "quiet_hours"       // 22:00 - 06:00 (never silences calls)
    const val KEEP_MEDIA = "keep_media"         // resume a video that Jerry's listening paused
    const val REM_BATTERY = "rem_battery"       // remind to charge below 20%
    const val REM_WATER = "rem_water"           // drink-water reminder every 4 hours
    const val OWN_MIC = "own_mic"               // Jerry records the mic itself (Android 13+), keeps media playing
    const val MEDIA_WAKE = "media_wake"         // while media plays, only react after "Jerry"
    const val PRO_MAIL = "pro_mail"             // greeting, blank line, message, sign-off in emails
    const val AIR_BACK_FLIP = "air_back_flip"   // swap palm / back-of-hand detection if "back" fires on the wrong side
    const val MEDIA_AIR = "media_air"           // while media plays: mic off, air hand on; tap the dot to talk
    const val HUMAN_VOICE = "human_voice"       // pauses and tone changes while speaking
    const val HUMAN_TALK = "human_talk"         // varied replies, small talk, "Sure." openers
    const val BARGE_IN = "barge_in"             // talk over Jerry to stop it
    const val SILENT_MIC = "silent_mic"         // mute system beeps while listening
    const val REM_CLOCK = "rem_clock"            // clock times for reminders also set a clock-app alarm
    const val TV_NAME = "tv_name"                // the TV's name in YouTube's cast list
    const val TG_TRUE_USER = "tg_true_user"      // @username of the Truecaller bot
    const val TG_MOVIE_USER = "tg_movie_user"    // @username of the movie bot
    const val STRICT_MEDIA = "strict_media"      // mic fully off in video / music players while they play
    const val BUBBLE_SEE = "bubble_see"          // show the mic bubble faintly (default: fully transparent)
    const val WAKE_WORD = "wake_word"           // say "Jerry" or "eda Jerry" to wake Jerry
    const val WAKE_CHARGING = "wake_charging"   // ... but only while charging
    const val MODE_NAV = "mode_navigation"; const val MODE_JOB = "mode_job_hunt"; const val MODE_LEARN = "mode_learning"; const val MODE_AUTO = "mode_automation"
    const val REPLY_SPEED = "reply_speed"; const val EARLY_ACT = "early_act"; const val VISION_AUTO = "vision_auto"; const val NUMBER_VIDEOS = "number_videos"; const val SKIP_ADS = "skip_ads"; const val VAD = "vad_on"; const val HEAR_MS = "hear_ms"; const val CAPTIONS = "captions_on"; const val CAPTION_POS = "caption_pos"; const val CAPTION_SIZE = "caption_size"; const val PAY_PAUSE = "pay_pause"; const val PAY_APPS = "pay_apps"; const val IG_CAP = "ig_cap"; const val IG_MIN = "ig_min"; const val IG_MAX = "ig_max"; const val IG_BATCH = "ig_batch"; const val IG_REST = "ig_rest"
    const val AI_ON = "ai_on"                   // open questions go to Google AI Mode
    const val AI_WEB = "ai_web"                 // ask AI Mode in Jerry's own hidden browser (falls back to the screen way)
    const val GBOARD_MIC = "gboard_mic"         // hear me through the Gboard mic key instead of the speech recogniser (experimental)
    const val GH_TOKEN = "gh_token"             // GitHub token (kept only in these settings)
    const val GH_REPO = "gh_repo"               // owner/name, blank = Tech-mallu1/jerry-by-sj
    const val GM_USER = "gm_user"               // Gmail address for the address scan
    const val GM_PASS = "gm_pass"               // Gmail app password (kept only on this phone)
    const val GH_BRANCH = "gh_branch"           // blank = main

    private fun sp(c: Context) =
        c.applicationContext.getSharedPreferences("jerry", Context.MODE_PRIVATE)

    fun flag(c: Context, key: String, def: Boolean): Boolean = sp(c).getBoolean(key, def)
    fun setFlag(c: Context, key: String, v: Boolean) = sp(c).edit().putBoolean(key, v).apply()
    fun str(c: Context, key: String, def: String): String = sp(c).getString(key, def) ?: def
    fun setStr(c: Context, key: String, v: String) = sp(c).edit().putString(key, v).apply()
    fun long(c: Context, key: String, def: Long): Long = sp(c).getLong(key, def)
    fun setLong(c: Context, key: String, v: Long) = sp(c).edit().putLong(key, v).apply()

    fun lang(c: Context) = str(c, LANG, "auto")
}
