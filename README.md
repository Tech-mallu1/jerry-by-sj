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
- Camera: Jerry has no camera of its own any more. Every camera command drives your installed Mi Camera (photo, selfie, switch, video start/stop, modes like Portrait / Night / Slow motion / VLOG, zoom 0.6 / 1X / 2, flash, HDR, gallery). It presses by label and falls back to screen positions measured on the Mi Camera layout. It cannot press the volume key, so the shutter is always a tap.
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

## v0.7
- **Removed:** learning mode and analyze mode (and the skills list / Delete buttons).
- **Just do it mode** (Behaviour switch, on by default): Jerry acts without asking. Emails, WhatsApp and Telegram messages are still confirmed before sending. Calls go straight through.
- **Own microphone fix:** Jerry submits your sentence itself after ~1.8 s of silence. While a video plays and Jerry ignores speech, the orb shows a hint to say "hey Jerry".
- **The 5-layer brain** (`mind.py` + `PlanRunner.kt`):
  1. Sensory: reads the screen and works out the app and screen (watch / Shorts / feed ...).
  2. World model: app profiles for YouTube (and Meow), WhatsApp, Telegram X, Chrome, Google, Gmail, Camera, JioHotstar, Play Store, Phone, LinkedIn, Instagram, Facebook Lite and X: their tabs, menus, buttons and what should appear after a press.
  3. Planner: turns "search X in Instagram", "open reels in Instagram", "open incognito in Chrome", "play X on Hotstar", "open example.com" into steps with label alternatives.
  4. Policy: `PlanRunner` presses, types, scrolls and taps the first result, trying exact then partial labels, with one scroll-and-retry.
  5. Reflex: failed steps are reported by name; "like" etc. check that the screen changed; messages and emails always ask; the video keeps playing.
- New voice ops in the current app: like, dislike, comment, share, save/bookmark, subscribe, follow, repost, reply, connect, download, fullscreen, captions, forward/rewind, post it, add friend, easy apply. Say "where am I" to hear which app and screen Jerry sees.
- **Honest limits:** this is rule-based, not a learned model. The button labels come from my knowledge of these apps, not from testing on your phone, and apps rename things between versions. If a step fails Jerry says which one. Tell me the failing app and phrase and I'll add the real label.

## v0.8: self-learning (on the phone, no API)
Jerry keeps one small file (`brain_memory.json` in the app's private storage). Nothing leaves the phone.
- **Curiosity:** when it doesn't understand a phrase it asks what to do, runs your answer, and remembers the phrase. Say "forget <phrase>" to unlearn it, or "what have you learned".
- **Self-healing buttons:** if a button isn't found (an app renamed it), Jerry presses the closest-looking visible one and remembers the new name for next time.
- **Connections:** it links people to the apps you use with them ("message Sam" picks the chat app you usually use for Sam) and counts which apps you use most.
- **Eyes:** it learns which buttons each app really shows. "What pictures are on screen" / "find the video" counts pictures and videos using the app's own picture and video views and says where they are. It does not cut a subject out of a photo's background.
- **Limits:** it learns only from what you say and press. It cannot reason, watch YouTube tutorials or search for answers by itself.

## v0.9: rules, Learned section, card file, Mi Camera
- **Listening rules per app** (main screen, "Listening rules"): each app is *Listens*, *Mic off while media plays* or *Mic always off here*. YouTube/Meow Ultimate and JioHotstar default to mic off while playing so the video keeps its sound; tap the orb to talk anyway (60 s).
- **Learned section:** every learned phrase shows with its commands and rules. "Teach Jerry" / "Edit / Rules" lets you set the phrase(s), the commands to run in order, and conditions: apps, media playing/idle, time window, battery below, days, on/off. Out-of-rule phrases answer "Not now: <reason>".
- **Card file:** "Export card" saves `jerry-card.json` (skills, aliases, links, habits); "Load card" merges it into a newer version.
- **Gmail:** the Send button is tried by label, by partial label, by id, then by position in the top bar. Emails are formatted as greeting, blank line, message, blank line, "Best regards, <name>" (switch in Behaviour).
- **Downloads:** "open downloads" goes straight to the Downloads tab in YouTube/Meow Ultimate, Chrome, browsers (Meow Browser etc.) and JioHotstar.
- **Honest limits:** the Kotlin has not been compiled or run on a phone by me; button labels and Mi Camera screen positions are best guesses and may need adjusting.

## v1.4: Air hand mode (fixed cursor) and click by colour / corner
Say "air hand mode" (stop: "stop air hand mode"). The front camera tracks your hand on the phone and a cursor dot sits in the middle of the screen (it does not move).
- **Index + middle finger up, ring + little finger folded** (hold 0.25 s): click at the cursor.
- **Fold the index finger**: scroll up until you unfold it. **Fold the ring finger** (alone): scroll down.
- **Back of an open hand** (hold 0.5 s): Back. If it fires on your palm, use the swap switch in Behaviour.
- **Little, middle, ring fingers up, thumb touching index (OK sign)**: Home.

Click by place or colour (voice):
- "click top right corner", "tap bottom left", "click the center" (top-left, top-right, bottom-left, bottom-right, centre).
- "click red", "tap the blue button": Jerry takes a screenshot (Android 11+), finds the biggest patch of that colour (red, orange, yellow, green, teal, cyan, blue, purple, magenta, pink, black, white, gray) and taps its middle. It can mistake Jerry's own cyan orb/cursor for "cyan".
- **Honest limits:** untested on a phone; thresholds may need tuning.

## v1.5: Jerry talks more like a person
- **Voice:** replies are spoken in short phrases with pauses after commas and sentences, questions rise a little, and sentences end slightly lower. Pick a voice per language and a speaking speed in "Voice and manner" (tap to hear the next voice). Malayalam still needs the Malayalam voice installed in Google text-to-speech.
- **Manner:** the same answer comes in different words ("Okay." / "Sure." / "Got it."), and before an action Jerry sometimes says "Sure." or "One sec." first.
- **Small talk:** how are you, thanks, good morning/night, who are you, tell me a joke, I'm bored (offers your most-used app), I'm tired (offers an alarm), flip a coin, roll a dice, and some Malayalam equivalents. Answer "yes" to an offer and Jerry does it.
- **Interrupt Jerry:** the switch "Let me interrupt Jerry by talking" watches the mic while Jerry speaks and stops when you talk over it. Best with earphones; on the speaker it may hear itself.
- Switches: "Talk like a person" (needs a restart of Jerry), "Natural pauses and tone".
- **Honest limits:** this is a set of rules and word variations, not free conversation; anything outside it still gets "I don't know that yet". The voice is still the phone's text-to-speech engine. Untested on a phone.

## v1.6: more chat (from your 150-pair list)
`chat_data.py` holds 79 phrases (about 100 pairs) from the list you pasted: greetings, who/what is Jerry, moods (sad, stressed, hungry, lonely…), jokes, riddles, fun facts, motivation, roast, compliment. Phrases must match as a whole ("cheer me up"), so they don't fire inside commands. Several answers per phrase are rotated. I left out the `[ACTION:...]` pairs (Jerry already has real commands for them) and a few replies that weren't true for Jerry (needs no internet, always awake, nothing leaves the phone).

## v1.7: career, resume and news (from your Jerry career design)
- **Resume** (stored on the phone in `resume.json`, first filled from the profile in your design; edit it by voice): "add skill Burp Suite", "remove skill Excel", "update resume summary <text>", "update my resume title to <role>", "read my resume", "export resume" (PDF, several pages if needed, saved in Downloads).
- **Jobs:** "search linkedin jobs" (last 24 h, internship/entry level), "search naukri jobs" (0 years), either with "for <role>", e.g. "search naukri jobs for soc analyst". Then say **"filter jobs"** on the results page: Jerry reads the visible job cards and keeps cyber / forensics / SOC / VAPT roles asking 2 years or less, skips senior, lead, manager and 3+ year roles, and favours fresher, remote and Kerala. It speaks the top three.
- **News** (Google News RSS, no key): "latest tech news", "cybersecurity news", "digital forensics news"; "linkedin cyber facts" / "forensic facts" opens the LinkedIn hashtag page and reads three headlines.
- **Not built yet:** auto-scroll through several pages with a saved shortlist, and tailoring the resume to a job description.
- **Honest limits:** untested on a phone. LinkedIn and Naukri change their screens, so "filter jobs" depends on the job titles being readable text; link formats are from your design. Your name, email and phone are in the first resume file on the phone only.

## v1.8 - cyber tutor, updates, Device Owner / root, relay calls

**Cyber tutor** (no setup): "teach me cyber security", "quiz me" (answer a, b or c), "cyber progress", "cyber stage 3". Six stages, three-question quizzes, 2 of 3 to pass. Progress is saved and travels in the card file.

**Updates**: host a JSON file, e.g. `{"versionCode": 19, "versionName": "1.8.1", "url": "https://.../app-debug.apk", "sha256": "optional", "notes": ""}`, paste its address in the app (Device power and updates). Say "check for updates" / "install the update". With Device Owner the install is silent, and a nightly check can install by itself. The new APK must be signed with the same key as the installed one; GitHub Actions debug builds can get a different key per run, so commit a fixed keystore or the update is refused.

**Device Owner**: run `./provision_jerry.sh app-debug.apk` from a PC (no accounts on the phone at that time). Then: "lock the phone", "focus mode on/off" (suspends the apps listed in the card), "reboot the phone" (asks first). The card has Grant permissions and a Release Device Owner button. There is deliberately no wipe-data policy.

**Root** (KernelSU): "root turn off wifi", "root turn on airplane mode", "set charge limit to 80" (only if your kernel exposes a switch). Without root Jerry says so.

**Relay call**: "call Amma at 7 pm and tell her happy birthday" -> asks to confirm -> at 7 pm Jerry rings, says it is Jerry and the call is recorded, reads the message on speaker, records 25 s, hangs up. On unlock it plays the reply ("play the replies" also works). Android may silence the mic or block TTS audio on calls on some phones: test with a friend first. Without root the pickup is guessed by a 22 s ring wait.

## v1.9.0 - app calls, mic gesture, colour areas

- **Scheduled calls on Telegram X and WhatsApp**: "call Amma on telegram at 7 pm", "schedule a whatsapp video call to Appu at 9:30 pm". Jerry confirms, and at the time wakes the screen, opens the chat and presses Call (Telegram X steps copied from your recording: chat, top-right menu, Call, allow microphone). The phone must be unlocked (or have no secure lock; with root Jerry tries to dismiss the lock screen). "call Amma on telegram" starts one now. If Telegram X words the Call item differently, edit "Telegram X call button names" in the app card. Message-reading calls only work on normal phone calls, not on app calls.
- **Air hand**: cursor mode is gone; the cursor always sits in the middle. New gesture: index + middle + ring up, thumb tucked, little finger folded, hold 0.6 s = Jerry's mic on (same as tapping the dot, 60 s). While media plays Jerry's mic stays off and air hand turns on by itself (also if the media starts while Jerry is already listening).
- **Colour clicks with areas**: "click red camera shutter button at the bottom", "tap the red button bottom right", "click green at the top", "click blue in the middle". Areas: top, middle, bottom, left, right and combinations.

## v1.9.1 - Mom's morning bus (Chalo)

Open the app card "Mom's morning bus (Chalo)" and fill in: her name and phone, from/to words, "Chalo taps" (comma separated texts Jerry taps in Chalo to reach the live screen, for example the saved route name), start 06:30, end 07:30, minutes between checks 10. Switch "Bus tracking on every morning". Every 10 minutes in that window Jerry wakes the screen, opens Chalo (package `app.zophop`), taps your words, reads "n min", "arriving", "next stop", shows the result in a notification and the card, and phones her to say it (Malayalam by default, no recording). It does not phone her when nothing readable was found; the notification then lists the raw screen text so it can be tuned. Voice: "where is mom's bus", "start / stop bus tracking", "bus tracking status". "Check now" in the card tests it.
Needs: Accessibility on, phone unlocked (or no secure lock), and Device Owner for the most reliable background start.

## v1.9.2 - skills pack 1 (offline cyber / forensics / career)

Voice or typed. Reference: "event id 4625", "port 3389", "mitre T1566", "magic bytes for pdf", "wireshark filter for dns", "volatility plugins", "regex for ip", "give me an nmap command for stealth scan of 10.0.0.5" (own or authorised targets only).
Tools: "md5 / sha256 of hello", "base64 encode/decode ...", "hex encode ...", "url decode ...", "defang http://evil.com", "generate a password 20", "check this url ...", "is this job offer a scam: ...", "cvss AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H".
Drills and mock interviews (answer by voice, say stop to quit): "quiz me on windows events / ports / linux forensics / crypto / android forensics / incident response", "mock interview soc / dfir / vapt".
Daily: "lab idea for today", "cyber term of the day", "star method".
Career: "applied to Acme for SOC Analyst", "move Acme to assessment", "job pipeline", "this week job stats", "save this job: ...", "shortlist", "write a cover letter for SOC Analyst at Foo", "any new job alerts".
Job alerts: the card "Job and vacancy alerts" switch checks Google News every 4 hours for Kerala PSC, forensic / cyber openings and CERT-In / CFSL / NFSU recruitment, keeps only new ones and shows a notification. These are news headlines, not the job portals' own listings.
Device: "camera privacy" / "enable cameras" (Device Owner), "clear the clipboard", "jerry health check".
Not built from the 100 list: portal logins and auto-apply flows (PSC Thulasi, LinkedIn Easy Apply, Naukri chatbot and headline refresh), intruder selfie, OCR fallback, salary benchmarks, alumni and company-page scrapers.

## v1.9.3 - skills pack 2
New `skills200.py` (offline, English). Examples: "quiz me on it act / kerala gk / owasp api / burp / social engineering", "where is android sms artifact path", "registry forensic artifacts", "memory triage", "pcap checklist", "malware static triage", "unix time 1700000000", "compare hashes A B", "extract iocs: ...", "chain of custody form case 12" (saves to Downloads), "email header: ...", "jwt decode <token>", "linux privesc checklist", "explain kerberoasting", "sql injection steps", "how to fix xss", "6 lpa ctc in hand", "check this job description: ...", "write a connection note at Acme", "follow up with Acme in 7 days", "log 3 applications", "psc score 60 right 30 wrong", "route to exam centre X", "start pomodoro 25", "calculate 255 to hex", "subnet 10.0.0.0/24". Job alerts now also watch DFSS/CFSL, RBI/NABARD, DRDO/ISRO/C-DAC, Technopark/Infopark and PSC lists. New action `save_note`.

## v1.9.4 - bus skill tuned to Chalo
Reads "Boarding stop", the stop name, bus number and "In N min" from Chalo's route screen (ignores ride time like 1hr 10min). Default taps: ?Close, ?Cancel (optional, only if present), Vithura Jersey Farm (home chip), View details. A "?" before a tap name makes it optional. If the boarding stop is scrolled away it reports the first "In N min" with its stop name.

## v1.9.5
Say "open facebook marketplace" (or "fb lite marketplace"): opens Facebook Lite, then taps its Marketplace tab.

## v1.9.6 - course assignment coach
"help with module 6 assignment" (modules 3 to 6), "log finding: ...", "write my report" (saves a report skeleton to Downloads).

## v1.9.8 - best price and phone specs
- "best price for boat airdopes 141" (optionally "on amazon and flipkart"): opens each shop's search page (Amazon, Flipkart, Croma, Reliance Digital by default; Myntra for clothes; Instamart/BigBasket for groceries), reads the prices off the screen, and tells you the lowest plus the others, also as a notification. Needs the Accessibility service. It reads the first matching result per page, so check model, seller and delivery.
- "tell me about Redmi Note 13 Pro" gives key specs, pros and cons. "battery of Samsung Galaxy M35" gives only the battery. Specs are read live from GSMArena; pros/cons are judged from the listed specs.

## v1.10.0 - speed, location, gallery, resume editor
- "check my internet speed" (download, upload, delay; about 35 MB of data).
- "what is my location" speaks where you are. "send my location to Amma" asks first, then sends a WhatsApp message with a Google Maps link.
- Gallery: "show me photos from yesterday", "videos from last week", "photos from November", "show my screenshots", "play my last video", "send my last photo to Amma", "send yesterday's photos to Amma on WhatsApp" (sends up to 10 at a time, asks first). Needs the new "Photos and videos" and "Location" permissions on the main screen. Photos of a person ("photos of me") are not supported because Jerry does not do face recognition.
- Resume editor card on the main screen: edit every section, Save, or Save and make PDF (Downloads).

## v1.10.1 - Jerry browser
Phone specs and prices now run inside Jerry's own browser (the "Jerry browser" screen, with an address bar, Back and X). "Tell me about Redmi Note 13 Pro" or "battery of Galaxy M35": it searches GSMArena, opens the spec page, marks the requested rows in yellow and speaks the answer (only the feature you asked for). "Best price for X": it visits each shop, reads the prices, returns to the cheapest shop and marks that price. Sign-ins and cookies are kept. It does not log in or apply to jobs by itself.

## v1.10.3 - verify, then search like a person
Phone and price requests first say what Jerry heard ("I heard Redmi Note 12 Pro Plus. Show its battery? Say yes or no.") and only search after yes. A "+" is read as "Plus". In Jerry browser it opens Google, searches "<phone> gsmarena", clicks the first gsmarena.com link (outlined in yellow), reads the spec page and marks the rows. If Google shows no GSMArena link (or a consent/captcha page) it uses GSMArena's own search. If the page opened doesn't match the name you said, Jerry warns you.

## v1.10.4 fixes
- **Calls with a spoken message**: Jerry now turns the speakerphone and call volume to maximum, unmutes the mic, and speaks on the voice-call stream so the other person hears it through the phone's mic. Recording uses the no-echo-cancel source. Volumes are restored afterwards. Hold the phone flat, away from your ear; Android does not let normal apps inject audio into or record the other side of a call directly.
- **Price check**: results must be the exact model. "12 pro max" no longer accepts "12 pro", and "12 pro" no longer accepts "12 pro max". The browser panel now lists each shop's price and title (or "no exact match") as it goes.
- **Phone specs**: Jerry now loads the GSMArena link itself instead of clicking the Google result, which gave a blank page.

## v1.11.0 teach mode and alarms
- **Alarms**: "how many alarms do I have", "what is my next alarm", "check my alarms". Jerry lists his own alarms, the phone's next alarm, and opens the Clock app to read its alarm list (needs screen access). It can't see which Clock alarms are switched on.
- **Learn mode**: say "let's learn". Use the phone normally; Jerry watches your taps and scrolls. After a tap say "that's the shutter button" to name it. "Done learning", then "save this as take photo". Replay with "run workflow take photo". Also: "list my workflows", "forget <name>".
- **Show me where**: "click the 3 dots" when Jerry can't find it: he says so, you tap it once, he remembers (id, description, text, class, size, place). More samples in other apps make it more reliable. "3 dots/more options" has a built-in guess.
- Matching uses what Android reports about a button, not pictures. Typed text, passwords and keyboard taps are never recorded. Needs screen access on; learning is English voice only for now.

## v1.11.1
- **Brands**: a long list (Apple/iPhone, Samsung/Galaxy, Xiaomi/Redmi/Mi/Poco, Realme/Narzo, Nothing Phone, Asus/ROG, Moto, Infinix, Tecno, AI+, Lava, Lenovo, Honor, HMD and more). Saying a bare model such as "iPhone 12 Pro" now looks it up as a phone. Common mis-spellings (nazro, techno) are fixed.
- **Learn mode, exact touches**: on a rooted phone Jerry reads the touch screen directly, so apps that don't report clicks to accessibility (cameras) work. The button under your finger is identified from the screen captured just before the tap, and its exact point is saved. Keyboard taps are skipped. Without root it uses click events. Portrait only.
- **"Click shutter button"** no longer hits "Switch camera" (generic words like button/icon are ignored in matching); in a camera app an untaught "shutter" uses the camera's own photo command.
- **GSMArena**: waits for the "verifying you are human" page to finish, opens the matching product title on the list, then highlights the specs.
- **People photos**: "show photos of Anu" opens Google Photos > Search, taps the name under People & pets (typing "people" if needed). The face must be named in Google Photos.

## v1.11.2 mark mode (coordinate clicks)
- "Mark mode": a see-through layer covers the screen. Tap the exact spot (the app underneath doesn't get the tap), then say its name ("call it shutter"). Works without root.
- "Click shutter": Jerry taps that exact point and says "Tapped shutter." Marks are per app; marking the same name again in the same app replaces it.
- "Show my marks": draws the current app's marked spots with their names for 6 seconds.
- "When I say capture, click shutter": a spoken phrase that runs the click. "Forget shutter" removes it.
- "Cancel" leaves mark mode.

## v1.11.3
- **Taught buttons and marked spots** section in the app's Learned card: every mark, taught button, workflow and spoken shortcut, with Rename, Re-mark (opens the app, you tap the new spot) and Delete. Voice: "rename capture to shutter".
- Fix: Jerry's own question ("what should I call it") was picked up by the mic and read as a call command. The prompt is now just "Name?", and any echo of it is ignored.
- Fix: "click capture" said "I can't see the screen" when Jerry's own screen was in front. Marked spots are points, so they no longer need to read the screen.

## v1.11.4
- **Marked names come first** (on by default): saying a taught name, or "click <name>", taps it before any other command is considered, so "click capture" no longer becomes the camera's own capture command. Switch in the Learned card, or say "turn off mark commands first" / "turn on mark commands first".
- "Mark mod", "mark mood" and similar mis-hearings start mark mode too.
- A spot marked in another app is still tapped when nothing better exists on the current screen.
- **Show** button on each marked spot: opens its app and draws the spot so you can check the coordinates.

## v1.11.5
- **Playing videos**: after searching, Jerry used to wait for a card labelled "play video" and gave up silently when the app (Meow Ultimate, newer YouTube) didn't label cards that way. Now, after 4.5 s he opens the first large tappable result under the search box, and as a last resort taps the upper-middle of the list.

## v1.11.6 faster listening
- The speech recognizer is now kept alive between turns and prepared while Jerry is still talking, instead of being destroyed and rebuilt after every reply, and listening starts with no extra delay. Text-to-speech no longer resets its audio settings on every sentence (added in 1.10.4).

## update.json is automatic
After each successful build on `main`, the workflow writes `update.json` (versionCode and versionName from `app/build.gradle.kts`, the release URL for that build) and commits it to the repo with `[skip ci]`, so it does not start another build. Nothing to edit by hand. Always raise `versionCode` in `app/build.gradle.kts` for each release, as before. When you next `git push -f`, run `git pull` first (or just push; the next build rewrites update.json again).

## v1.12.0
- **Phone features**: Jerry searches Google for exactly "features of <phone>", then opens the link that starts with https://m.gsmarena.com (any other GSMArena phone page if there is none), waits out the verification check, and reads/highlights the specs. The spec reader also copes with the mobile page layout.
- **Look at a product in a shopping app**: "checkout realme p4x 5g in Flipkart" (also Amazon, Myntra, Ajio, Meesho, BigBasket, Instamart, Tata CLiQ, Croma; "find/open/show me/look up ... on <shop>"). Jerry opens the app, closes pop-ups (Close, Skip, Not now, a "Don't allow" permission box), searches, opens the matching result, and if it comes in several colours or storages asks "Which one do you want?". Answer "256", "blue", "blue 512 gb" or "any". He then shows the photos full screen, swipes through a few, opens the specifications, scrolls through them and reads out RAM, storage, display, processor, camera, battery and so on. He never buys or adds to a cart. Price questions ("price of ... in Flipkart") still use the price check.
- Each shop's screens differ, so this is best-effort: when a step can't find its button, Jerry says which step failed.

## v1.13.0
- **Gemini for open questions.** Anything Jerry has no command for is asked to Gemini and the answer is read out; also "ask Gemini ...".
  Settings > Gemini: paste a free key from aistudio.google.com (Google AI Pro does *not* include API use), optional model name, "Test Gemini".
  The key stays on the phone. Passwords, OTPs and card numbers are never sent. Limit reached, wrong key or offline are spoken in plain words.
- **Backup spec sites.** If GSMArena is blocked, blank or has no such phone, Jerry tries Smartprix, then 91mobiles, then Beebom Gadgets
  (found through Google) and says which one the answer came from.
- **Flipkart/Amazon.** The search box is found by label, then by shape (Flipkart's shows a changing hint), then by position, and a text
  field must really open. It scrolls to "All details", taps the "Specifications" chip, opens "Show More", reads.
  "Price of X on Amazon/Flipkart" reads the price in the app; "checkout X" now also says the listed price.
  "Dump screen" copies what Jerry sees to the clipboard, to paste when a button can't be found.
- **Talk over Jerry.** Switched on by default (Settings > Voice): if you speak while Jerry talks it stops, keeps the first words you said,
  and answers. What the recogniser hears of Jerry's own voice is removed by comparing it with what Jerry just said.
  Works best with earphones; off during calls.

## v1.14.0 - Jerry as the phone's assistant
- Jerry now registers as a digital assistant app. In Jerry's settings, "Jerry as the phone's assistant": the first button opens the
  system's own picker (or Settings > Apps > Default apps > Digital assistant app); the second sets it with root.
- Then point the power button at the voice assistant (HyperOS: Settings > Additional settings > Button shortcuts > Long press power
  button). Jerry wakes and listens, with no window of its own. Also answers the ASSIST / VOICE_COMMAND intents.
- The system gives the assistant's speech recogniser to every app that asks for "the default" (keyboards, search boxes). Jerry's
  own recogniser passes those requests on to Google's, so voice typing elsewhere keeps working, and Jerry itself asks Google's directly.
- The root button also tries `power_button_long_press = 5` (assistant). Xiaomi may ignore it; the menu path above is the sure way.

## v1.15.0 - "Hey Jerry"
- Settings > Hey Jerry: switch on "Wake Jerry with Hey Jerry". The first time, Jerry downloads a small offline speech model (about 40 MB,
  Vosk) and then listens for that one phrase in a quiet foreground service ("Hey Jerry is on" notice). Nothing leaves the phone.
- It steps aside while Jerry is already listening, during calls, and (optional) when the phone is not charging. It also restarts after a reboot.
- If Android refuses to start Jerry from the background, the wake word starts him through root (`am start-foreground-service`).
- New build dependency: `com.alphacephei:vosk-android` and `net.java.dev.jna:jna` (both on Maven Central). If the build says it can't resolve them, send me the log.
- The phrase must be said as "hey Jerry". Noisy rooms can cause a miss or a false wake; tell me which and I will tune it.

## v1.16.0 - Claude + GitHub loop
- **Type in Claude.** "Type in Claude <message>" (or "tell Claude to continue") opens the Claude app, types it and presses Send.
- **Push to GitHub.** "Push the zip to GitHub" / "update Jerry from Claude": Jerry takes the newest zip in Downloads (needs root; otherwise use
  Settings > "Pick a zip and push"), checks it is the Jerry project, uploads only the changed files as one commit on the branch and
  removes files the zip no longer has (like a forced push). Secrets, build folders and `.git` are never uploaded; `update.json` is kept.
- **Build watch.** Jerry checks the GitHub Actions run every 20 s (up to 40 min). On success he waits for the new `update.json` and installs
  the update (read through the API, so no 5-minute raw-file delay). On failure he copies the failed step and error lines to the clipboard
  and types them into Claude with a request to fix and resend the zip. Then say "update from Claude" when the new zip is ready (it is not looped automatically).
- **Claude's limit.** After each message sent, Jerry reads Claude's screen; if it says the limit is reached ("resets at 4:30 PM" / "in 2 hours")
  he sets an exact alarm and types "continue" then. If the phone is locked he only announces it. Also say "Claude limit" to check now.
- Setup: Settings > "Claude and GitHub": paste a token from github.com/settings/tokens (repo Contents: write, Actions: read). It stays on the phone only.
- Honest limits: the Claude app's button names are unseen, so Send is found by label then by position; "get the zip from Claude" only tries a visible "Download" button.
  Send me a "dump screen" from the Claude app if typing or Send misses.

## v1.18.0 - Google AI Mode instead of an API (Gemini API removed)
- **No API, no key.** The Gemini API code, key box and model box are gone. Anything Jerry has no command for (or "ask Google AI mode ...",
  "ask Gemini ...", "ask AI ...") is asked to **AI Mode in the Google app**, through the screen: Jerry opens a new AI Mode chat with the question
  (`google.com/search?udm=50`), waits until the answer has stopped growing, scrolls through the whole page collecting the lines (header,
  "Ask anything" bar, source chips and the question bubble are left out), and reads it all out.
- **Chat window.** The answer is typed out letter by letter in a floating panel while Jerry reads it. The next question is typed into the **same**
  AI Mode chat ("Ask anything" box) and continues in the same panel. It hides after 2.5 minutes of quiet, on the cross, or on "close chat" / "that's all".
  "New chat" starts a fresh AI Mode chat.
- **Saved notes.** Each answer is saved in Jerry's memory. Asking the same thing again (30 days, not news/price/weather) is answered from the notes
  ("From my notes ..."); "ask Google AI mode ..." asks again. "What did you tell me about X" / "what did I ask" read the notes back.
  This is memory, not training of any model.
- **Needs** the accessibility service and the Google app signed in with AI Mode available. Jerry never asks about passwords, OTPs or card numbers.
  Not done yet: sending a screenshot to AI Mode (camera / gallery picker steps unseen); send me screenshots of that flow.
- **Hear me with the Gboard mic (experimental, off by default).** Settings > Google AI Mode. Needs Gboard as the keyboard. A see-through box opens, the keyboard
  shows, Jerry presses Gboard's mic key and uses the text Gboard types. If the key isn't found twice, Jerry goes back to his normal ears.
  It does not work together with "Hey Jerry" while a dictation is open, nor with talking over Jerry. The normal ears already use Google's recogniser,
  so try it and tell me if it hears you better.


## v1.19.0 - Quiet, in the background, with history
- **Silent start.** Jerry no longer says "Asking Google AI Mode". The chat panel shows your question; he speaks when the answer is ready.
- **Fixed (from your video):** the question opened in **Chrome**, not the Google app, and Jerry gave up even though the answer was on screen. Any page that shows "AI Mode"
  now works (Google app first, then Chrome). Chrome's address bar and "Sign in" are ignored when reading.
- **Background.** Before opening the page Jerry takes a picture of your screen and lays it over everything (touches pass through), with the chat panel above it. You keep seeing
  your own screen; behind it Chrome loads AI Mode, Jerry reads and scrolls the answer, then your previous app (or the home screen) is brought back and the picture is removed.
  Needs Android 11+ for the screen picture (otherwise a dark cover is used). Chrome keeps a tab per question; close them now and then.
- **History.** The panel has a "History" button (or say "open history"): saved questions, newest first. Tap one and its question and answer come back in the panel.
  The next question carries on from it: Jerry sends the last two answers from the panel to AI Mode as context ("Earlier I asked ... the answer was ... Now answer my follow-up ..."),
  because every question is a fresh page in the background. Answers can be a little less connected than in one unbroken AI Mode chat.

## v1.20.0 - AI Mode in Jerry's own hidden browser, smoother chat panel
- **No app, no cover, no flicker.** AI Mode is now asked inside an invisible WebView that belongs to Jerry (`AiWeb.kt`): full-size but see-through, touches pass through,
  Chrome-on-phone identity so Google serves the normal page. The page text is read with JavaScript every second until the answer stops growing (or the
  "AI responses may include mistakes" note shows), then `aimode.py` turns it into lines. It shares cookies with Jerry's browser, so signing in to Google once there is used.
  If Google shows a robot check, a consent page it can't pass, or nothing answers in 75 s, Jerry falls back to the v1.19 on-screen way (picture over the screen + Chrome).
  Settings > Google AI Mode > "Ask in Jerry's hidden browser" turns it off. The browser is freed after 3 quiet minutes.
- **Bigger panel** (80% of the screen; the corner button makes it 94%), with the text following as it types.
- **Animations:** the panel slides and fades in/out, each bubble fades up, a "Thinking..." bubble with moving dots shows while waiting and turns into the answer,
  and the typing is smooth (33 ms steps, faster for long answers) with one scroll per step.
- Not verified on a phone: Google's page layout for AI Mode in a WebView. If Jerry always falls back to the screen way, send me a screenshot of what "Ask in Jerry's browser" shows.

## v1.21.0 - mic released after use, dictionaries and books, Gmail address scan

**Mic and "Google speech synthesis"**
- The speech engine now shuts down 20 seconds after Jerry last spoke (and when the service stops); it restarts by itself when needed.
- The speech recogniser is released while the mic is held off (media playing / per-app rules). New setting "Sleep after silence" (30 s, 1, 2, 5 min; default 1 min) ends the session, which frees the mic.
- The "Hey Jerry" wake word listens all the time by design (that is what the mic icon is). Turn it off, or set it to charging only, if you don't want that.

**Library** (`library.py`, one file `library.db` on the phone)
- Say: `download English dictionary`, `download Hindi dictionary`, `download Python book`, `download Kotlin book`, `download all dictionaries`; or use the buttons in Settings > Library.
- Sources (free only): Wordset English dictionary (falls back to Webster's 1913), FreeDict English-Hindi (small and rough; also works Hindi to English), Python 3.12 docs (plain text), Kotlin docs (JetBrains, Apache 2.0). Everything downloads on the phone at run time; links are discovered from the sites themselves.
- Say: `meaning of serendipity`, `dog in Hindi`, `what does नमस्ते mean`, `search my books for coroutines`, `library status`, `add a book`, `remove book <name>`.
- Questions that your books clearly answer are answered from them first ("From my books ...") before Google AI Mode; works even with AI Mode off.
- Add your own txt / md / html / epub / zip files (Settings > Library > Add my own book, or say `add a book`). PDF is not read directly. Please add only books you may legally keep.

**Gmail address scan** (`gmailscan.py`)
- Settings > Gmail address scan: your Gmail address and a Google *app password* (2-step verification on, IMAP on). Stored only on the phone.
- Reads headers only (From/To/Cc/Bcc/Reply-To), changes nothing in the mailbox, resumes where it stopped, only reads new mail on later scans.
- Say: `scan my Gmail`, `how many email addresses`, `email address of Ravi`, `list email addresses`.

Tests: 238 pass (`tests/test_v23.py`). Delete the old `Gemini.kt` if it is still in your repository.

## v1.21.1
- Fixed: the second (follow-up) question in the chat window started with the first answer. The context sent to AI Mode was being read back as part of the new answer; it is now cut away (test added).
- Long-press / assistant gesture: if Jerry was already running but quiet or stuck, the gesture did nothing. Now it always stops any speech and starts listening; a stopped Jerry is started fresh.

## v1.22.0 - short answers and a voice lock
- **One-word answers.** Who / whom / when / where / which / how many / how old / name-of / capital-of questions now get just the answer ("Donald Trump"); the prompt tells AI Mode to reply in one to five words and only the first line is kept. Explain, how, what, why, difference and similar questions keep full descriptions. (`aimode.style`, tests in `test_v23.py`.)
- **Voice lock.** Say "learn my voice" and speak three different sentences (or use Settings > Voice lock). Then say "only listen to my voice"; "listen to everyone" turns it off, "forget my voice" deletes it. Jerry compares each sentence's voice print (Vosk speaker model `vosk-model-spk-0.4`, about 13 MB, downloaded once; also needs the Hey Jerry model) with yours and ignores other voices. Strict / Normal / Loose matching in Settings. Sentences with no recorded sound to check are let through. The wake word itself still reacts to anyone, only commands are filtered. Everything is on the phone.

## v1.23.0 - closed loop: screen check, pop-up dismissal, OCR taps, skill cards
- **Screen hash and state check** (`screenhash.py`, `PlanRunner.kt`): a 64-bit structural hash of the screen (package + shape of the screen tree), a percent "how much changed" diff, and pop-up detection. Before each tap Jerry presses a safe "Not now / No thanks / Maybe later / Skip" button if an ad or notification prompt is in the way (system permission boxes: "Don't allow"). Steps that carry `verify` (percent) check that the screen really changed after the tap; if not, they dismiss a blocker and retry once, else fail with the exact step.
- **OCR tap fallback** (`Ocr.kt`, ML Kit, offline, Latin + Devanagari): when the screen tree has nothing matching, Jerry takes a screenshot (Android 11+), reads the words and taps them. Plan op `ocr_click` does this directly.
- **Exact failure reports**: when a plan stops Jerry says which step and button ("I got stuck at step 3, Marketplace").
- **Skill cards** (`skillcard.py`, schema in the module doc): taught workflows <-> JSON files with guardrails (time limit, only the named app). Say `export skill <name>` or `export skill all` (saves to Downloads), `import skill card` (file picker), `list skill cards`, `delete skill card <name>`. An imported card runs when you say one of its `voice_patterns`. Actions: LAUNCH_PACKAGE, MULTI_MODAL_TAP (RESOURCE_ID, CONTENT_DESC, TEXT, OCR_TEXT selectors), SWIPE, WAIT, TYPE_TEXT, BACK.
- Not built, on purpose: a 20-60 Hz loop (battery), template-icon matching (OpenCV), a reflex cache keyed by the hash, AppFunctions, CPU governor control.

## v1.24.0

- **Wake word is now "Jerry" / "eda Jerry"** (no more "Hey Jerry"). The words after the name are captured in the same breath, so "eda Jerry open YouTube" runs at once without waiting for Jerry to wake. Inline commands use the English Vosk model.
- **Strict media mute**: in YouTube, Meow Ultimate, VLC, MX Player, Sky Arc Player and other player apps, while sound or video plays, neither Jerry nor the wake-word listener touches the mic (setting: "Strict"). The bubble overrides it for 5 minutes.
- **Camera by your marks**: mark spots in mark mode with these names: `photo` (shutter), `video` (record), `selfie` (flip camera), optional `video mode`, `portrait mode` (or `<mode> mode`), `stop recording`. "Take photo / record video / take a selfie / selfie video / portrait / stop recording" opens the camera and presses them.
- **Transparent bubble**: one shared bubble, fully transparent by default (a setting shows it faintly). Tap = mic on, tap again = mic off. It never ends the session and stays over players.
- **Quick settings swipes**: "swipe from top right" / "control center" / "quick settings", "expanded quick settings" (pulls twice), "swipe from top left" = notifications.

## v1.25.0

- **Reminders**: "remind me to drink water at 3 pm" or "... after 5 minutes" (also "in 2 hours", "tomorrow at 8 am", Malayalam "5 മിനിറ്റ് കഴിഞ്ഞ്"). Scheduled with an exact alarm-clock alarm that survives Doze and reboot. When it fires Jerry shows a loud notification and says "Reminder: drink water", repeating after 1 and 3 minutes until you tap Done. Clock times also set a clock-app alarm labelled with the topic (switch in settings). "Show my reminders", "cancel the water reminder", "cancel all reminders".
- **KPSC Thulasi**: save your user ID and password in settings (encrypted with an Android Keystore key). "Check PSC notifications" opens thulasi.psc.kerala.gov.in, logs in, reads the access code (on-device OCR on a crop of the captcha, 3 tries with refresh; then it plays the audio code and you say the letters: "capital Y, three, capital M ...", letters default to capitals, say "small" for lowercase), opens Notifications, presses Check Eligibility on every post in every category, and tells you which you are eligible for and which are new since last time. "Apply PSC 175" opens that post's Apply page and stops; it never submits. "Last PSC result", "forget PSC login". Safety: it stops at once if Thulasi rejects the user ID or password (to avoid locking the account) and never makes more than 5 login attempts.

### v1.25.1 (Thulasi login fix)

From a screen recording: the Thulasi page opens zoomed out (desktop layout) with tiny login boxes, and Jerry looped silently without typing. Now: Jerry double-taps the login box to zoom in; if typing into a box fails it pastes with the root shell; if the page's controls can't be read it reads the screen as a picture (OCR) to find "User ID", "Password", "Access Code" and the captcha, taps the boxes by position, and submits with Enter. When stuck it says what it can see ("I can see N items and M text boxes").

## v1.26.0

- **Thulasi in Jerry's own browser.** "Check PSC notifications" now opens Jerry's built-in browser window and drives the page directly (fills the boxes, reads the captcha from the page's own image, presses Log In and Check Eligibility), instead of tapping Chrome. You can watch it and pinch to zoom; "Close" is at the bottom right.
- **Who is this number?** Copy a number, say "who is this number" (or "who is 98 76 54 32 10", or "who called me" for the newest unknown caller in your call log). Jerry opens the Truecaller chat in Telegram (Telegram X first), pastes/sends the number, reads the bot's reply, saves the name in its own number book, and says it. Saved numbers are answered instantly next time; say "again" to ask Telegram afresh.
- **Download a movie.** "Download movie <name>" opens the പെരുച്ചാഴി chat in Telegram, sends the name, reads the quality buttons, and asks you which size. If you don't answer within a minute it takes 1080p. Then it taps the option and the file's download button.

## v1.26.1
- Thulasi browser: white background, force-dark off, page/SSL errors are spoken instead of a black screen.
- Telegram: new settings card for the Truecaller and movie bot @usernames; chats open via tg://resolve (Telegram X first), fallback to search and tapping the first result.
- Telegram X draws its own rows, so Jerry now also reads the screen by OCR.
- Truecaller replies: picks your own message, "Name: Not Found" handled (reports carrier), invalid-number reply spoken.

## v1.26.2
- Truecaller: no more guessing a name from stray lines (it read "going back"); only a "Name:" line counts.
- Movie: after choosing a size Jerry taps Join Channel, goes back, then taps Download / the file to start it.

## v1.26.3
- Telegram X (from your video): opens bot chats by search icon, typing, tapping the first result ("Truecaller", "Peru" finds the Malayalam name); reads everything by OCR; send arrow found at the right end of the message box.
- Movie options in Telegram X are wrapped text links ("[1021 MB] name / 1080p ...") and are now merged and tapped; the file card downloads via its round icon; Join Channel is tapped by OCR.

## v1.26.4
- Bots open from built-in defaults (t.me/TrueCalleRobot, t.me/PeruchazhiX1bot); in Telegram X the bot profile page is passed by tapping its message button.
- Movie: after the quality tap Jerry presses START, then JOIN UPDATES CHANNEL, then JOIN / REQUEST TO JOIN on the channel page, goes back and taps the file card icon (never taps a download already running).

## v1.26.5
- Thulasi now runs in the real Chrome by default (switch in Settings): opens the site, double-taps the login form until it is readable, reads the captcha from a screenshot (voice fallback as before), pastes ID/password/code through the clipboard with the root paste key, presses Enter or Log In, then does the notification check from Chrome's page text (accessibility tree, OCR as a fallback).

## v1.26.6
- Chrome typing now uses root key events (`input text`) instead of the paste key.
- Thulasi asks for an OTP after login: Jerry asks you to say the digits, types them and presses Verify OTP.

## v1.27.0
- Thulasi in Chrome: fixed the zoom loop (a double-tap toggles zoom, so Jerry zoomed in and straight back out). It now zooms only while the page is tiny. Typing is root key events only (the site blocks paste).
- Numbered photos: the gallery grid shows 1, 2, 3 on each picture; say "open photo 3" or "share photo 2 to WhatsApp / Telegram / Gmail / any app".
- Google Maps: "navigate to ...", "take me to ...", "walk to ...", "drive to ... avoiding tolls", "stop navigation". Location is switched on first if it is off (root).

## v1.27.1
- TV control through your "Remote for Android TV" app: "turn on/off tv", "tv volume up 5", "mute the tv", "tv channel next", "tv home/back/menu/ok/up/down/left/right", "pause the tv", "open YouTube/Netflix/Prime Video on tv". Reports if the TV is unreachable.

## v1.27.2
- Calculator: say or type any sum ("1+3", "what is 15 percent of 2400", "square root of 144", "two hundred times twelve", "1.5 lakh divided by 12", "5 factorial") and Jerry answers it.
- TV: the remote app opens on a device list, so Jerry taps your paired TV first and waits for "Connected" (says so if the TV stays unreachable).

## v1.27.3
- TV: from your video Jerry connected and then pressed Back, which only returned the remote app to its TV list, and it pressed before the TV link was ready. Now it waits about 3 s after connecting, presses the button (by label, or by its place on screen if the label is not found) and stays in the remote app.

## v1.27.4
- TV: the remote app's buttons are custom-drawn and ignore accessibility clicks (Jerry "clicked" but nothing happened). Jerry now taps their centre with a real finger press instead.

## v1.28.0
- "play khali bali on tv" (also "cast X to tv", "put on X on the tv"): opens YouTube search results, connects the cast button to your TV, taps the first real video (skips sponsored cards) and checks it says "Playing on ...". TV name is a setting (default Living Room TV).

## v1.28.1
- Play on tv, reordered as you described: open the first real video and check it is actually playing on the phone, single tap on the player so the controls show, tap the cast button, choose the TV, confirm "Playing on ...". Retries the video tap if the player did not open.

## v1.29.0
- **Jerry the Jyotishi** (`jyotish.py`, offline): say "astrology" or give date, time and place of birth (Kerala towns, Indian cities, Gulf and world cities built in). Jerry saves it (also "birth details for wife…") and answers rasi, nakshatra, lagna, dasha/antardasha, doshas and yogas, career/marriage/wealth/health/education/children/property/foreign topics by house and lord, remedies, transits (Sade Sati), today's panchang and Rahu kalam, ashtakoota porutham between two saved people, and a full reading, with Gita and Mahabharata touches. Sidereal Lahiri, whole-sign houses.
- **Play on TV**: after the YouTube search Jerry now scrolls past sponsored/ad videos, opens the first real video, taps once for the Cast button, then casts to the TV.

## v1.30.0
- **Job hunt in the Naukri and LinkedIn apps**: say "apply for jobs" (or "update my resume on naukri"). Jerry copies your resume (bundled `assets/resume.pdf`) to Download, re-uploads it on Naukri, then applies to beginner cyber security / digital forensic roles in both apps (Easy Apply only on LinkedIn, skips forms with questions it can't answer). Limit per site per run is set in the "Job hunt" card; optional daily 9 am run. Resume seed now matches your updated PDF.

## v1.30.1
- Settings sections are now collapsible: tap a section title to expand it; only one stays open and the last one you opened is remembered.

## v1.31.0 - the six filters
- New `modes.py`: every command is sorted into Google AI mode, Basic navigation, Air hand mode, Job hunt mode, My learning mode or Automation mode. Each has a switch in the new "Modes" card; a switched-off mode says so instead of acting.
- **My learning**: anything Jerry can't answer or do (also questions sent to Google AI) is saved with a number (`brain_memory.json.learning.json`, plus a `.learning.jsonl` copy for training). Say "show my learning", "learning item 3", "how many in my learning", "clear my learning".

## v1.32.0 - Jerry PC
- New `pc/` folder: Jerry for Windows 11 (window, typed + voice, Google AI mode, Naukri/LinkedIn job hunt in Chrome, Telegram movie + Truecaller bots through your account, simple reinforcement learning). Built by the new `Build Jerry PC` workflow into `JerryPC.exe`. See `pc/README.md`.
- **PC sync** over Wi-Fi: say "sync with pc" on the phone (set address and token in the new "PC sync" section). Learning items and astrology profiles merge both ways.

## v1.33.0 - live eyes and ears
- **Live screen** (`Vision.kt`): Android screen capture streams the screen to Jerry (accept once per start; "start live screen"). While on, screenshots are the newest frame (no one-per-second limit), and the job hunt, Telegram and cast flows wait until the screen settles instead of fixed delays and check that a tap changed something (one retry). Buttons Jerry has tapped are remembered as small pictures and found again by looks when their text can't be read.
- **Live view** window in the new "Live eyes and ears" section.
- **Faster listening**: "Reply speed" (fast/normal/patient) and early commit of short safe commands (scroll, back, volume, open an app) once the words stop changing. Messages, calls, deletes etc. always wait for the full sentence.
- **Hear what plays** ("what is playing"): records the sound apps play (needs live screen; many apps block it) and turns it into text. Experimental.
- Taps still go through accessibility; screen capture only looks. Not included: Shizuku, Jerry launcher.

## v1.33.1
- **Fix**: "click telegram" (or "tap <word>") is now a tap on the screen. Before, the word Telegram made Jerry think "message someone", and a contact named "Clk" matched "click". Real messages ("message amma on telegram", "click send") are unchanged.
- **Click the text you read**: when you say words that are on screen ("click 256GB", "tap Mark Henry") Jerry taps them straight away, with no "Click ...?" question, unless the label is a risky one (send, pay, buy, delete, install...). "256 GB" is understood as "256GB". If the app gives no readable button for it, Jerry reads the screen picture (the live frame when the live screen is on) and taps the matching words, including text drawn on thumbnails. Only if that fails does it ask you to teach it.

## v1.33.2 — numbered YouTube videos, no "app is open" chatter
- Opening YouTube, WhatsApp, Telegram, Gmail or the camera now just opens it ("Opening X.") — no follow-up questions, so you can scroll and pick freely. (Set `open_prompts` true in config to bring them back.)
- On YouTube (and Meow) Jerry badges every video card with a number (Live eyes and ears card → "Number the videos"). Say "play video 3", "number 3" or "watch number five". Needs the draw-over-apps permission; badges follow scrolling.

## v1.33.3 — numbering by looking at the pixels
The accessibility tree of the YouTube app didn't expose its video cards, so numbering now works from a screenshot: big thumbnail blocks (videos, Shorts tiles, posts/ads) are found by how much they differ from the dark page background, then numbered top→bottom, left→right. Falls back to the accessibility tree if no screenshot is available. The algorithm was tuned on a screen recording (`tools/video_detect_prototype.py`); the Kotlin port in `VideoNumbers.fromPixels` mirrors it.

## v1.34.0 — teach by drawing, and "my life timeline"
- **Teach screen** (say "teach screen" / "draw and label", while the app is open): freezes the screen. Draw a **Box**, an **Outline**, or **tap an object** (on-device cutout via ML Kit subject segmentation), or tap one of Jerry's cyan numbered boxes to correct it. Pick a label (video, short, post, ad, person, button, or type your own) and Save. Examples are stored per app in `files/teach/` (index.json + crop PNGs) by `LabelStore`; the numbering overlay then labels each box from your nearest example, with shape defaults (short / video / post) when nothing is taught. New voice forms: "play short 2", "open post 3".
- **My life timeline** (say "my timeline"; or the button in Live eyes and ears): scans your gallery on the phone (ML Kit face detection, ≤40 photos per year, screenshots skipped), shows single-person photos per year, you tap the one that is you, optionally enter birth year, add today's selfie, then Play. Nothing leaves the phone. AI age/baby estimates are not included.
- New dependencies: `play-services-mlkit-subject-segmentation`, `face-detection`.

## v1.34.1 — auto-skip ads
While a video app (YouTube, Meow, Hotstar, JioCinema, SonyLIV, ZEE5, MX Player …) is on screen, Jerry checks once a second for a Skip button and presses it. "Skip ad(s)" is always pressed; a plain "Skip" is pressed only when the screen also says Sponsored / Ad, so "Skip intro" and sign-up "Skip" buttons are left alone. Switch in Live eyes and ears ("Auto-skip video ads", on by default); voice: "turn on skip ads" / "stop skipping ads". Full-screen videos and ads no longer get a number badge.

## v1.35.0 — flowcharts, "do a search", faster wake, resume check
- **Flowchart maker** (Learned card → "Flowchart maker", or say "open flowchart"): stack blocks — marked spot/button, taught workflow, **open app**, **close app**, type, press search, wait, back, home, scroll — reorder with ↑/↓, name it, Save. Saved as a normal taught workflow: say "run flowchart <name>" (or "run workflow <name>"). Close app = Home + end the background process (`KILL_BACKGROUND_PROCESSES`; force-stop too if root/Shizuku is present).
- **"do a search" / "press the search button"**: presses the keyboard search key, else a Search/Go button.
- **Saying "Jerry"** notes the wake so the media guard puts a paused video back within ~0.1 s (it was 0.4 s).
- **Job hunt resume check**: the Naukri resume update must be *confirmed by the app* before any applying. If not, Jerry opens a file picker (you choose a PDF/Word file; kept until you choose another — "choose resume" or the button in Job hunt), retries, and if it still isn't updated it does not apply. The daily 9 am run can't ask, so it skips applying and says to run "choose resume". LinkedIn Easy Apply uploads the staged resume when a form asks.

## v1.35.1
- **Learned section**: every workflow row now has **Run** and **Edit** (plus Rename/Delete). Edit opens the flowchart editor with that chart (a recorded workflow opens as one block); tap any block to change its text / seconds / app / spot; "Save & run" in the editor. Renaming or deleting a flow also renames/deletes its chart.
- "flowchart", "flow chart", "open flowchart", "open flow chart" all open the maker.
- "do job hunt" / "job hunting" / "hunt for jobs" start the job hunt. If it still doesn't start by voice, check Modes → "Job hunt" is on (a switched-off mode says so) and that the phrase was heard correctly.
- **Unlearned commands → Claude**: say "send unlearned commands to claude" (or "dump learning to claude", "ask claude to solve my learning"). Jerry types every unanswered My learning item not yet sent into the Claude app, asking for what each should do and the code to add. "…all again" resends everything. Open your Jerry Android assistant chat/project in Claude first, since Jerry types into whichever chat opens.
- Mark mode and air hand mode no longer announce themselves (errors are still spoken).

## v1.35.2 — dork
Say "dork <words>" and Jerry builds the Google operators and opens the search. Dates: "on 6th december 2026" → `after:2026-12-06 before:2026-12-07`; "after/before <date>", "yesterday", "today", "last/past week|month|year|24 hours" (Google time filter). Also pdf/ppt/doc/xls/txt/csv types, "site gov dot in", "government"/"university" shortcuts, "title …", "url …". Also video/audio types (mp4, mkv, avi, mov, webm, mp3, "video"). No credential-hunting templates.

## v1.35.4 — flowchart: Google search + find-and-tap
Two new flowchart blocks. **Google search** opens a Google search for your words in Chrome. **Find & tap text/site** looks on the screen for a word, a title or a web address (https://, www. and the path are ignored: `https://thulasi.psc.kerala.gov.in/thulasi/` matches the result line `thulasi.psc.kerala.gov.in`), scrolls down up to 8 times if it is not visible, and taps it; if the screen has no readable text it reads the screenshot instead. Chain them: Google "kerala psc thulasi" → Find & tap "thulasi.psc.kerala.gov.in" → Find & tap "Notifications". If a term can't be found the run stops and says which one.

## v1.36.0 — the Jerry guide
A **Guide** button at the top of the app (or say "open guide", "how to use Jerry", "guide for flowchart") opens every feature with what it does, how to use it, the best way and what it needs; tap a title to open it, type to search. Content lives in `tools/make_guide.py` (edit, then run `python3 tools/make_guide.py` → `app/src/main/assets/guide.json` and `GUIDE.md`).

## v1.37.0 — touch stops scrolling, close <app>, live eyes by default, quicker actions
- While Jerry is auto-scrolling, touching the screen stops it (accessibility touch-start event; Jerry's own swipes are ignored for their duration + 350 ms).
- "close youtube", "close.youtube", "close the whatsapp app", "close this app" close that app (home + kill background + force-stop if rooted). Bare "close", "close chat/tab/all" are unchanged.
- Live eyes and ears is on by default: Jerry asks for screen sharing when it opens (Android needs your tap each time). Switch in "Live eyes and ears".
- Latency: taps are 30 ms; scroll/back/home/open/close/pick actions run before the confirmation is spoken.
- Not added (large, untested on device): Silero VAD, Sherpa keyword spotting, node cache. Already present: streaming recognition, early commit on safe commands, regex router, direct intents.

## v1.37.1 — fast end-of-speech detection (VAD)
- Jerry's own microphone stream now feeds a small adaptive-loudness voice detector (20 ms frames, noise floor tracking). When you stop talking it commits the sentence after 350 ms (fast) / 600 ms (normal) / 1200 ms (patient) of silence, 150 ms later, instead of waiting 0.9–2.4 s for the recognizer timeout. Speaking again cancels the commit.
- Only on Android 13+ with the own-microphone path (the same condition as early commit). Switch: "Fast end-of-speech detection". It is a built-in detector, not the Silero neural model: that needs a model file and ONNX runtime that cannot be downloaded in the build environment.

## v1.38.0 — daily dated backup of cards
- Every day at 4 am (and on "back up my cards" / the button in Learned) Jerry writes `Documents/Jerry cards/jerry-cards-YYYY-MM-DD.zip` and keeps the newest 30. Contents: every .json/.jsonl in Jerry's data (My learning, taught spots and flowcharts, astrology profiles, notes, resume), the chosen resume file, drawn examples and the library. Voice models and logins are not included.
- No root needed (MediaStore, shared Documents). Switch: "Back up my cards every day at 4 am". HyperOS may delay 4 am unless Jerry is set to "No restrictions"/autostart.
- There is no restore feature yet: Jerry's data folder is private, so the zips are safe copies to keep or move to a new phone once restore is built.

## v1.38.1 — "open" cut-off fix and a hearing-time setting
- Cause: "open you" (half of "open youtube") counted as a safe command, so Jerry committed it after 450 ms; the speech-end detector could also fire in a pause after "open". Now an early "open X" is sent only when X is exactly an installed app name and no longer app name starts with it.
- New setting "Wait after I stop talking (ms)" in Live eyes and ears: your own number (300–5000) for the speech-end wait; empty follows Reply speed.

## v1.39.0 — Chalo removed, Indeed + Apna job hunt, see-through captions
- Removed Mom's morning bus (Chalo): the card, the BusWatch service/receiver, its voice commands, settings and guide text. The notification used by job alerts and job hunt moved to `Notice.kt`.
- Job hunt now covers Naukri, LinkedIn, Indeed and Apna. "Do job hunt" runs all four; "apply on Indeed" / "apply on Apna" runs one. Indeed opens a filtered search (last 7 days, entry level) and Apna searches inside its app (packages com.indeed.android.jobsearch, com.apnatime). Same safety rules as before: Jerry presses Continue through plain steps, picks the chosen resume in the upload step, and backs out of any question it cannot answer. Written without the apps' screens in front of me, so button names may need tuning from a recording.
- See-through captions (Captions.kt): no background, white text with a dark glow, never takes touches, over every app while Jerry's bubble is on. A light-blue line shows what Jerry hears live, a white line shows what Jerry says; fades after 7–9 s. Settings (Live eyes and ears): switch, position (bottom/top), text size (11–30). Needs the "display over other apps" permission Jerry already uses for its bubble.

## v1.39.1 — build check fix
- The workflow's "upload is complete" check still required BusWatch.kt (removed with Chalo); it now checks Notice.kt. Replace .github/workflows/build.yml in the repo with the one in this zip.

## v1.39.2 — build fix
- MainActivity: unescaped quotes in the Job hunt card text (said "apply on Indeed") broke Kotlin compilation; escaped.

## v1.40.0 — extra wake words, real app closing, analyze mode maker
- Wake word card: a + button adds names that wake Jerry like "Jerry" (up to 8, letters a–z, up to 3 words; the Vosk word list and the match are rebuilt and the listener restarted). "add wake word buddy" / "remove wake word buddy" work by voice. Uncommon sounds work best; common words cause false wakes.
- "close <app>" now opens the app's App info page and presses Force stop, then OK, through accessibility (no root), then goes home; the old home + kill-background method is the fallback when accessibility is off.
- Analyze mode maker. New flowchart blocks: Open best match (tap the on-screen result that has ≥60 % of the words), Read screen (n scrolls), Pictures (swipe the carousel n times), Say findings. `{keyword}` in Type / Google / Find-and-tap / Open-best-match text is filled in at run time. Say "analyze iphone 17 pro in flipkart": the chart whose name or Open-app block matches "flipkart" runs with that keyword, then Jerry says price (Indian digit grouping), rating and count, colours, memory/storage options, key specifications and how many other results matched. Reads text only (no picture judging, no variant tapping yet).
- Not tried on a phone: the Flipkart screen layout will need a recording to tune waits and scroll counts.

## v1.41.0 — open Jerry, recents + force stop, scroll and click, spoken prices
- "open jerry" / "open jerry app" opens Jerry's own screen (it used to look for an installed app called Jerry).
- "close <app>" now works like by hand: open recents, swipe that app's card up and away (found by its name on the recents screen), then App info → Force stop → OK, then home. "close jerry" does the same to Jerry itself (the listener stops; open Jerry again to restart it). If accessibility is off, the old home + kill-background method is used for other apps.
- "scroll down and click all details", "scroll to reviews and tap it", "find buy now and click it": Jerry reads the screen text (accessibility, then OCR if needed), scrolling up to 14 times until the words appear, and taps them. "scroll up and click X" scrolls the other way.
- Prices in the analyze summary are spoken in the Indian way: 174501 → "1 lakh 74 thousand 5 hundred and 1 rupees".

## v1.42.0 — "open claude and upload the latest jerry zip to github"
- Say "open claude and upload the latest jerry zip to github" (also "...push the newest zip to github"). Jerry opens the Claude app, opens the chat list (menu button), taps the chat named "Jerry android assistant" (change it in the GitHub card, "Claude chat that holds the Jerry zips"), scrolls to the end, finds the last item whose name contains ".zip" (scrolling back up a little at a time), taps it and presses Download. After 6 s it takes the newest zip in the Download folder (only if it is newer than the start of the run) and pushes it to GitHub with the existing push, then watches the build as before.
- Needs "All files access" for Jerry (Jerry opens that settings page the first time) so it can read the downloaded zip without root, and your GitHub token in the GitHub card.
- Written without Claude's screens in front of me: the menu button name, chat list and zip card names are guesses with a few alternatives. Every step says which one failed. A screen recording of opening that chat in Claude would let me tune it.

## v1.43.0 — "hit enter" like a keyboard, typing mode asks about Enter
- "hit enter", "press the enter key", "enter", "hit return", "press search/go" press the keyboard's Enter/Search/Go in the text box you are in (Chrome, Flipkart, anywhere). Order tried: the box's own IME Enter action; an on-screen Search/Go/Done/Send button; a real Enter key press when rooted; and last, a tap on the bottom-right key of the on-screen keyboard.
- Typing mode: after something has been typed, 2 seconds with no speech and Jerry leaves typing mode and asks "Can I hit enter?". "Yes" (or "enter", "search") presses Enter; anything else leaves the text as it is. If nothing was typed yet, it keeps waiting without asking.

## v1.44.0 — find and read, record a flowchart, calls with speaker/recording/notes, job log
- "find refund policy on this screen" / "where is battery on this page" / "find warranty and read it": scrolls down then back up until the words are on screen, then reads the lines around them (ScreenFind.kt).
- "create a flowchart from opening flipkart": opens the app and records what you do through accessibility events (app opened, buttons tapped by their words, text typed, scrolling; passwords skipped; a typed word in a search field gets a Search block). "save the flowchart" saves it under the app's name (FlowRecorder.kt). Always-on watching is not built: recording is only on request.
- "call amma on speaker", "...with recording", "...on speaker and record": after the call starts Jerry presses the dialer's Speaker button and its Record button (CallAssist.kt). Android does not allow ordinary apps to record the other person, so recording depends on your dialer having a Record button.
- "take notes from call" / "stop notes": while on, everything Jerry hears is written, with times, to Documents/Jerry call notes/call-notes-DATE.txt instead of being run as commands. Works only if the phone lets Jerry's microphone hear the call (usually with speaker on).
- "have you applied for anything" / "jobs applied till now": says the total, per site, today's count and the latest five. Jobs are logged (JobLog.kt, job_log.json, included in the card backup) from this version on.

## v1.45.0 — moving dot for mark mode, captcha through Google Lens
- Mark mode now shows a dot with thin guide lines across the screen. Drag anywhere to slide it (like a trackpad, so your finger never covers it), tap to jump it, use ◀ ▲ ▼ ▶ to nudge it 4 px, then press MARK HERE and say the name. CANCEL closes it. The button panel moves to the top when the dot is in the lower half. Re-marking a moved spot uses the same dot.
- New flowchart blocks: "+ Captcha (Google Lens)" (pick the marked spot that sits on the captcha picture) and "+ Type captcha" (a Type block holding `{captcha}`). The captcha block long-presses the bottom bar handle to start Circle to Search, circles the marked spot, waits up to ~30 s for the AI answer, reads the letters (e.g. "D G X Q V Q" → DGXQVQ, case kept), presses back until the original app is in front, and keeps them for `{captcha}`.
- Thulasi chart: Open Chrome → Open web address → Wait 4 s → Marked spot "psc user id" → Wait (say your ID) → Marked spot "psc password" → Wait (say your password) → Captcha (Google Lens) "psc captcha picture" → Marked spot "psc captcha box" → Type captcha.
- Needs Circle to Search switched on and started by long-pressing the navigation handle (gesture navigation). With 3-button navigation the long-press point is wrong. Not compiled; not tried on a phone. The answer text must contain the letters spaced out or after "code/characters/text"; if the AI Overview words it differently the block says "I couldn't read the captcha".

## v1.46.0 — build a flowchart by talking, zoom towards text
- Say "create a flowchart" (also "make / build / start a flowchart", "help me create a flowchart"). Jerry asks "Step 1?". Say one step at a time: "open chrome", "search kerala psc thulasi login", "go to thulasi dot psc dot kerala dot gov dot in", "zoom towards user id", "tap psc user id" (a marked spot with that name, otherwise find-and-tap the text), "type hello", "hit enter", "wait 5 seconds", "scroll down", "go back", "close chrome". After each step Jerry repeats it and asks for the next. "Undo" removes the last step, "cancel" throws it away, "done" asks "What should I call it?" and saves under the name you say. "Search X" is a Google search in Chrome, or, right after opening another app, typing X and pressing search. "Create a flowchart from opening flipkart" still means recording what you do.
- "zoom towards user id" / "zoom into the password box": finds that text on the screen through accessibility and double-taps it, so Chrome zooms to that part of the page. New flowchart blocks: "+ Zoom to text" and Open web address (made by voice). If the text is not found after 4 tries Jerry says so. Text drawn inside a picture is not found.
- Not compiled; not tried on a phone.

## v1.47.0 — numbered flowcharts, delete, steps that run as you say them
- Flowcharts are numbered in the order they were first saved (1, 2, 3 ...). Say "run flowchart 2", "run flowchart number 2" or just "flowchart 2" (a name still works). "List flowcharts" says "Flowcharts: 1 psc login, 2 flipkart." Saving says which number it got. Deleting one moves the later numbers up by one.
- Delete: in the flowchart screen the saved list shows "1. name", "2. name"; tap one to load it, then "Delete" (confirm), or long-press the chip. By voice: "delete flowchart 2" / "delete flowchart psc login".
- "Create a flowchart" now does each step for real as you say it: "open chrome" opens Chrome, and only then Jerry asks "Step 2?". The same for search, zoom, tap, type, wait, scroll, back. If a step fails Jerry says so and you can say "undo" (removes it from the chart; it does not undo the action on the phone) or say the step again.
- Not compiled; not tried on a phone.

## v1.47.1 — KPSC Thulasi removed
- Removed the whole Thulasi feature: the "KPSC Thulasi" settings card (saved login, Chrome switch, check/forget buttons), the login and notification checker, Jerry's own Thulasi browser window, the encrypted login store, the voice commands ("check psc notifications", "apply psc 175", spoken access code) and their tests. The saved encrypted login is wiped from the phone the first time this version starts.
- Kept: the "Job and vacancy alerts" news switch (Google News for new Kerala PSC, forensic and cyber openings), PSC score calculator, and flowcharts, which still open any web address you give them.
- Not compiled; not tried on a phone.

## v1.48.0 — captcha through Photos + Google Lens (as in your screen recording)
- New flowchart block "+ Captcha via Photos" (by voice while building a flowchart: "read captcha"). It does what you did by hand: takes a screenshot, opens Google Photos, opens the newest photo (the first square thumbnail that is not a video), taps the 3 dots at the top right, taps Google Lens, waits up to 40 s for the answer and reads the letters from the AI Overview ("The access code shown is NQQ55F ..."), then brings the original app (Chrome) back.
- Then add a marked spot on the captcha box and "+ Type captcha" (by voice: "type captcha"). The letters are kept between steps, so building by voice works too. The screenshot stays in your gallery; delete it yourself.
- Needs accessibility on, Android 9 or newer for the screenshot, Google Photos and Google Lens. Unlike the Circle to Search block, nothing depends on the bottom-bar long press. If Photos shows a different newest picture first (for example it has not found the screenshot yet) the wrong picture is read and Jerry says it couldn't read the captcha.
- Not compiled; not tried on a phone.

## v1.48.1 — captcha via Photos: reads the letters when Lens shows them on their own line, copies them
- Fix: Lens sometimes answers "The access code in the selected box is:" and puts the letters alone in a box below. Jerry now reads that form too (before it only understood the letters inside a sentence, so it said "I couldn't read the captcha").
- Jerry now selects the letters (long press) and presses Copy like you do; if the Copy button is not found it puts the letters on the clipboard directly. "Type captcha" then types them.
- 3 more seconds of waiting after Google Photos opens (6.5 s in all).
- Not compiled; not tried on a phone.

## v1.48.2 — tap the keyboard's clipboard chip
- Cause of the stuck step: "Find and tap" only looked in the page window, and the keyboard is a separate window, so the chip showing the copied captcha (for example BVKT9P) was never touched; the Type block before it also had empty text.
- New block "+ Type captcha" (by voice "type captcha"): taps the keyboard chip that holds the captcha letters, and if there is none types the letters straight into the box. Use it in place of the blank Type and "Tap paste" blocks: ... Read captcha (Photos) → Marked spot on the captcha box → Type captcha.
- "Find and tap text" now also looks in the keyboard window, so you can tap a keyboard chip or key by its words. A Type block with no text now types the captcha when one has been read.
- Not compiled; not tried on a phone.

## v1.49.0 — read the newest OTP straight from the Messages screen
- Why Lens picked the old code: a conversation shows several OTP messages and Lens answers with the first one it likes. For a one-time password Jerry now reads the screen text itself.
- New flowchart block "+ Read OTP from screen" (by voice while building: "read otp"): scrolls down to the bottom of the conversation, reads the screen, takes the message that is lowest on the screen (the newest) that contains "OTP / one time password / verification / code", keeps its digits (a 6-digit number first) and puts them on the clipboard. Follow it with Open Chrome, a marked spot on the OTP box and "+ Type captcha" (it types the OTP too: it taps the keyboard chip or types the digits).
- Use it in place of "Read captcha (screenshot, Photos, Google Lens)" for the OTP. The Lens block stays for the captcha picture.
- Scrolling to the bottom is done with swipes; if the message list is not a normal scrolling list it may stay where it is. Not compiled; not tried on a phone.

## v1.50.0 — a flowchart by just saying its name, and conditions
- **Bare names.** Say the flowchart's name, no "run flowchart": "psc login", "log in to psc please", "can you please log in to psc", "login to psc", "sign in to psc". Politeness, "run/start/do", "log in / login / sign in" are ignored; what is left must be exactly the words of a saved flowchart's name ("psc login" = psc + login). So "open psc" or "psc" alone do not start it. If a flowchart has the same name as a built-in command (for example "record video") the flowchart now wins. "Run flowchart 2" and numbers still work.
- **Conditions and repeats**, for pages like the Kerala PSC notifications list where every post has a Check Eligibility button and the result says INELIGIBLE with a Back button:
  - "+ For each…" (text, e.g. Check Eligibility): taps the 1st match on the screen (top to bottom), runs the blocks below it up to "+ End of each", then comes back and taps the 2nd, the 3rd ... until there are no more (at most 40; it scrolls down a little if the next one is not visible).
  - "+ If screen shows…" (words, e.g. Ineligible; whole words, so "eligible" does not match "ineligible"): waits up to 6 s for the words, and if they show: "Tap Back, then go to the next one" (taps the Back button on the page, otherwise Android back), "Go to the next one" or "Stop the flowchart". If the words do not show, the next blocks run: that is the eligible path (for example Find and tap Apply).
  - Example: For each "Check Eligibility" → Wait 3 s → If screen shows "Ineligible" → tap Back, next one → (eligible path blocks) → End of each. At the end Jerry says how many it went through and how many it skipped.
- Limits: the n-th match is counted from the top of what is on the screen, so keep the page zoomed the same way after Back (the whole list on screen as in your recording works best). No nesting of repeats, no "else" branch blocks. Not compiled; not tried on a phone.

## v1.51.0 — Payment pause (Google Pay and bank apps)
- Why: Google Pay and many bank apps refuse to run while any accessibility service is on. Jerry does not hide from that check (it protects your payments). Instead it steps aside.
- New card "Payment pause" in settings. Switch it on and, when Google Pay, PhonePe, Paytm, BHIM, SBI, HDFC, ICICI, Axis or Kotak (or the package names you list) comes to the front, Jerry switches its own screen access off and shows a notification "Jerry's screen access is off" with a button "Turn screen access on".
- Turning it back on: say "screen access on" / "turn accessibility on" / "I'm done paying", or press the notification button, or the button in the card. This works by itself only after a one-time grant from a computer: `adb shell pm grant com.techmallu.jerry android.permission.WRITE_SECURE_SETTINGS` (Xiaomi: turn on USB debugging (Security settings) first). Without it the button/voice opens Android's accessibility settings and you switch Jerry on there.
- Limits: Jerry notices the payment app only after it opens, so the first open can still show the warning; close it and open it again. While screen access is off flowcharts and screen control do not work. Jerry ignores window changes for 20 s after it is switched on, so turning it on while still in the payment app does not switch it off again straight away. Not compiled; not tried on a phone.

## v1.51.1 — Fix: Payment pause adb grant
- Fix: the app did not declare `WRITE_SECURE_SETTINGS`, so `adb shell pm grant ... WRITE_SECURE_SETTINGS` failed with "has not requested permission". It is now declared in the manifest. Install this version, then run the grant again. Not compiled; not tried on a phone.

## v1.52.0 — Instagram control
- Tabs by voice: "instagram home / reels / messages / search / profile". After one Instagram command, Instagram mode stays on for 15 minutes, so plain "next", "like", "save", "open comments", "next story slide", "open messages" work without saying Instagram. "close instagram" turns the mode off. "open reels in instagram" and "search X in instagram" still use the older planner.
- Bulk (works on any screen that has the buttons): "follow all" = every Follow button on this screen; "follow all and keep scrolling", "follow 20", "follow back all", "unfollow all/N", "unfollow non followers", "cancel all pending follow requests", "accept all follow requests", "like all", "like 10 posts", "like my friends' new posts", keyword filter ("follow all with tech or kerala").
- Safety: random pauses (default 3-8 s), a rest after each batch (15 actions, 5 min), a session limit (25), a kill switch that stops at "Try again later" / "We restrict certain activity", a dry run ("preview follow all"), a memory of who was already followed/unfollowed (`ig_done.txt`, `ig_log.txt`), confirmation before unfollow/decline/delete. All limits are settings under "Instagram control". "stop instagram" stops a job.
- About 80 of the 125 listed tasks have a voice command (feed, reels, stories, messages, search, create post, profile, dashboard, bulk). See the in-app guide, "Instagram control".
- Not built or not possible: reading the post as an image (OCR; Jerry reads the text Instagram gives to screen access), edit/unsend/react to a chosen message, sending a gallery photo, scheduling, AI stickers/lip-sync translation (it only opens the screen), real AI-written captions (caption and hashtags are simple templates, no AI), auto-answer FAQs, unsave all, archive/hide all, mute all, removing bot followers, marking all DMs read, follow all commenters / hashtag creators, skipping private accounts (Instagram lists do not show that).
- Not compiled; not tried on a phone. Instagram button names change between versions; when one is missing Jerry says which.

## v1.52.1 — Fix: build error in IgBulk.kt
- Fix: `break` inside a lambda (line 144 of IgBulk.kt) is not allowed by this Kotlin version; now a plain `if`. The build log reported only that one error. Not compiled here; not tried on a phone.

## v1.52.2 — Instagram: fast, top to bottom, no skipped rows
- "follow all" now taps the top-most Follow button, reads the screen again, taps the next one, and so on down the screen; then it scrolls slowly (a third of a screen, no fling, so no rows are jumped over) and carries on until the list stops moving. "follow all on this screen" stops after the visible screen.
- No pause between taps by default (about a quarter of a second for the tap to register). The default limit is now 200 per command and there is no rest between batches. You can set pauses, rests and a lower limit in settings, Instagram control. The kill switch ("Try again later") still stops the job.
- Not compiled; not tried on a phone. Fast, large runs are what Instagram limits accounts for.

## v1.53.1 — Jerry PC fixes: voice, doubled commands, Brave, follow all, close tab, read screen
See `pc/README.md`. Python tests only; not run on Windows.

## v1.53.0 — Jerry PC: all features + mic stays on
Jerry PC now runs Instagram control (instagram.com in its Chrome) and flowcharts, plus typing/scroll/click commands, and the mic is a continuous session (press once, stop with "stop listening"). Details in `pc/README.md`. Python tests only; nothing was run on Windows or on the live Instagram site. Also fixed: the "try again later" safety check was case-sensitive.

## v1.52.3 — Instagram: sideways lists, no stray profile taps (from your screen recording)
- What the recording showed: "follow all" on a Following list worked from the top, but a tap landed on a row while the list was still moving, opened a profile, and the job carried on there ("Followed 20." on someone's profile). The profile page "Discover people" row also has Follow buttons that run off the right edge.
- Fix 1: after every scroll Jerry waits until two reads of the screen agree before tapping, so it never taps a row that is still moving.
- Fix 2: after every tap Jerry checks the screen; if most of the text changed (a profile or another screen opened) it presses Back, does not count it, and carries on. It stops after 12 of these.
- Fix 3: sideways lists: buttons cut off at the screen edge are not tapped; when none are left, Jerry scrolls that row slowly to the left (about half a screen, no fling) and taps the new ones, until the row stops moving. Then it scrolls down.
- Fix 4: taps go top to bottom, left to right. A card's name (shown above its button) is read, so the result says who was followed instead of "someone".
- Not compiled; not tried on a phone.
