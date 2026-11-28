# Jerry – Malayalam + English voice assistant (Android, Kotlin + Python)

Tap the orb once → the mic stays open and Jerry answers everything you say.
Jerry **always asks before it acts** ("Send email to … ? Shall I go ahead?" → say *yes / അതെ*).

## Build the APK on GitHub
1. Create a new repo and upload everything in this folder (keep `.github/workflows/build.yml`).
2. Open the **Actions** tab → *Build Jerry APK* → wait ~8 min.
3. Download the artifact **Jerry-debug-apk** → install `app-debug.apk`.

(`build.yml` is also in the project root for convenience; GitHub only runs the copy under `.github/workflows/`.)

## First run (Settings card in the app)
Microphone → Contacts/calls → **Accessibility** (screen control) → Notification access →
Display over other apps → Location. Android 13+: if Accessibility is greyed out, open
*App info → ⋮ → Allow restricted settings* first. Xiaomi: Autostart ON, Battery: No restrictions.
Install the **Malayalam voice** in Google Text-to-speech for spoken Malayalam replies.

## Things to say
- "Send email" → Jerry asks who/subject/message. Say the Gmail ID like *john dot doe at gmail dot com* (spaces removed automatically).
- "Send WhatsApp to Amma saying I'll be late" · "Telegram Anu hi" · "Call John" · "ജോണിനെ വിളിക്കൂ"
- "Like" / "Subscribe" / "Share" / "Click Search" / "Scroll down" / "Next video" / "Go back"
- "What's on the screen?" · "Open YouTube" · "What's the weather?"
- "Stop listening" / "നിർത്തൂ"

## Layout
- `app/src/main/python/` – the brain (intents, Malayalam, confirm flow, weather text). Tests: `tests/`.
- `app/src/main/kotlin/` – voice loop, accessibility control, announcements, UI.

## Known limits (v0.1)
- Beep suppression mutes system streams while the mic is open; "Silent mic" (Do-Not-Disturb access) helps on newer Android.
- Telegram sending clicks the chat by name in Telegram's share list; WhatsApp/Gmail press their *Send* button.
- Calls go through Android's call system (in-call screen = your default phone app).
- Screens that hide their UI from accessibility (banking apps, some games) can't be read; OCR is planned.

## v0.2 changes
- Better screen reading (picks the real app window, uses view ids for icon-only buttons, lists what it sees when a target is missing).
- Typing: "type hello", or "start typing" to dictate everything until "stop typing".
- Telegram X supported (tried first).
- Alarms and timers (own alarm: rings, greets you, reads weather, messages, notifications). Manage them in the app.
- "Install instagram" opens the Play Store and presses Install (confirms first).
- Google / YouTube search by voice.
- Toggles: torch, Wi-Fi, Bluetooth (direct on older phones), flight mode, data, hotspot, location, DND, rotation, etc. (others use the Quick Settings tiles; MIUI layouts may vary).
- Camera: take photo, selfie, switch camera, record / stop video.
- Volume up/down/mute, double tap, recents, notification panel.
Xiaomi: enable Autostart, "pop-up windows in background" and no battery restriction so alarms work.

## v0.3 changes
- Jerry's own camera screen (CameraX): take photo, selfie, switch camera, record/stop video (no sound in video, the mic belongs to Jerry). Saved in Pictures/Jerry and Movies/Jerry.
- "Open WhatsApp" now only opens it, then asks: chat, voice call, video call or status (Telegram and Gmail ask a short follow-up too).
- "Play <name> on YouTube", bare "play" / "pause" press the play icon.
- "Show me videos": Jerry circles a video, asks "play this or move down?", and keeps scrolling to the next one.
- Continuous scrolling: "scroll down continuously / slowly / fast", change direction or speed by voice, "stop" ends it.
- "What colour is this?": reads colours from the screen (Android 11+).
- Wi-Fi, Bluetooth, location, flight mode, NFC, battery saver are switched on their real Settings page (works on HyperOS); other tiles use the Control Center, opened from the top-right edge.

## v0.4 changes
- YouTube no longer stays paused: Jerry ducks (not pauses) other audio when speaking, and presses Play again if a video it paused by listening. Switch: "Keep videos playing while Jerry listens".
- After typing, say "send" (or "type hello and send") and Jerry presses the Send button.
- Saying just "Jerry" answers "Tell, Sai." (name set in the app).
- "Show me videos" only picks wide (rectangular) videos, skipping Shorts and portrait cards.
- Learning mode: say or type "learning mode", do the steps yourself, say "done learning", name the skill. Say or type that name later to replay it. Type commands in the app's "Type a command" box.

## v0.5
- Skills list has a **Delete** button per skill (voice "delete skill <name>" still works).
- Gemini removed.
- Video detection rewritten: Jerry finds clickable video cards (ViewGroup/FrameLayout with a title/channel/views/duration description, wide, mostly visible), skips Shorts, and classifies the screen as watch / Shorts / feed. On Shorts, "show me videos" goes back to the feed first.
- **Meow Ultimate** (any app whose package or name contains "meow") is treated as YouTube. "Play X on Meow Ultimate" / "search X on Meow Ultimate" opens the app, uses its Search box, and plays the first card.
- Battery reminder below 20% (not while charging, repeats at most every 30 min) and a drink-water reminder every 4 hours (paused in quiet hours). Both have switches.
- Not compiled here: the Kotlin was reviewed by eye only. Meow's real accessibility labels are unknown, so its search flow is a best guess.
- Own microphone (Android 13+): Jerry records with VOICE_RECOGNITION and streams it to the speech recognizer, so the recognizer doesn't open the mic itself. Falls back to the normal mic after two failures. Switch in Behaviour. Whether it stops videos pausing depends on the phone's Google speech service.

## v0.6
- **Hey Jerry while media plays:** when a video or song is playing, Jerry ignores speech until it hears "Jerry" / "hey Jerry", then stays awake 30 s. Switch in Behaviour.
- **Analyze mode:** "search information about iPhone 18 pro features", "tell me about…", "analyze…", or a plain question like "why does a rainbow have 7 colours". Jerry looks it up (Google results page, then DuckDuckGo, then Wikipedia), picks the sentences that best answer the question and reads them out. No AI model: it ranks snippets by relevance, so answers are only as good as what the sources show. "Search X on Google" still just opens Google.
