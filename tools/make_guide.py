"""Builds app/src/main/assets/guide.json and GUIDE.md from the list below. Edit here, then run: python3 tools/make_guide.py"""
import json, os

G = []
def S(group, title, what, how, tips=None, check=None):
    G.append({"group": group, "title": title, "what": what, "how": how, "tips": tips or [], "check": check or []})

S("Start here", "Talking to Jerry", "Jerry listens in English and Malayalam and answers in the language you used.",
  ["Say \"Hey Jerry\" or just \"Jerry\" (wake word; add your own extra wake words with the + button in the Wake word card, or say \"add wake word buddy\"), or use the power-button assistant shortcut.",
   "Then say the command: \"Jerry open YouTube\" works in one go.",
   "\"Stop listening\" / \"നിർത്തൂ\" stops him.",
   "Type instead: the \"Type a command\" card at the bottom of the app."],
  ["Short, clear commands work best: verb first (open, click, call, play, search).",
   "In Live eyes and ears, set Reply speed (fast / normal / patient). Fast answers sooner but may cut you off if you pause mid-sentence.",
   "Turn on \"Act early on safe commands\" so scroll, back, home, volume and open-app start before you finish the sentence."],
  ["Mic permission on, Jerry not battery-restricted (HyperOS: Battery → No restrictions, Autostart on)."])

S("Start here", "The six modes (filters)", "Every command goes through six filters. Switch any of them off in the Modes card.",
  ["1 Google AI mode: open questions go to Google AI Mode. Off = Jerry never uses Google for answers.",
   "2 Basic navigation: calls, apps, clicks, Claude/GitHub, TV, alarms, mark mode, Truecaller bot.",
   "3 Air hand mode: hand gestures through the front camera.",
   "4 Job hunt: Naukri / LinkedIn / Indeed / Apna, Gmail jobs, resume.",
   "5 My learning: whatever Jerry can't do is saved with a number to learn from later.",
   "6 Automation: Telegram movie bot and similar."],
  ["If a command says \"<mode> is switched off\", turn that mode on in the Modes card."])

S("Start here", "Calls, messages, email, apps", "The everyday phone commands.",
  ["\"Call John\", \"ജോണിനെ വിളിക്കൂ\".", "\"Send WhatsApp to Amma saying I'll be late\", \"Telegram Anu hi\".",
   "\"Send email\" → Jerry asks who, subject and message. Say addresses like john dot doe at gmail dot com.",
   "\"Open YouTube\", \"What's the weather?\", \"What's on the screen?\""],
  ["Opening an app no longer chats afterwards, so you can scroll and pick yourself.",
   "Emails and messages are always confirmed before sending."])

S("Screen control", "Click anything you can read", "Say the words on the screen and Jerry taps them.",
  ["\"Click Telegram\", \"tap 256GB\", \"select Notifications\".",
   "Corners and colours: \"click top right corner\", \"tap the blue button\".",
   "\"Scroll down\", \"go back\", \"next video\", \"like\", \"subscribe\", \"share\"."],
  ["Say the most distinctive word of the item. If two things match, Jerry asks which one.",
   "If Jerry can't find it by text he reads a screenshot (OCR); this is slower."],
  ["Accessibility service on. Screenshot reading needs Android 11+."])

S("Screen control", "Live eyes and ears", "Jerry watches the screen (and hears device audio) live so actions are faster and he can check that a tap worked.",
  ["Say \"start live screen\" and accept the screen-capture prompt once. \"Stop live screen\" ends it.",
   "\"What is playing?\" listens to the audio on the phone and tells you.",
   "The Live eyes and ears card shows the live view, reply speed and the early-act switch."],
  ["Live screen uses battery. Turn it on for taught workflows and job hunt, off otherwise.",
   "Android shows a screen-sharing icon while it runs; that is normal."],
  ["Screen capture permission (asked when you start it)."])

S("YouTube", "Numbered videos", "On YouTube (and similar apps) every video, Short and post gets a number badge so you can say the number.",
  ["Open YouTube and wait a second: badges appear on each card and follow your scrolling.",
   "\"Play video 3\", \"number 3\", \"watch number five\", \"play the second video\".",
   "\"Play short 2\", \"open post 3\" count only that kind.",
   "Switch: Live eyes and ears → \"Number the videos\"."],
  ["The numbers come from reading the screen picture. If one is wrong, say \"teach screen\" and correct it (see Teach by drawing).",
   "Full-screen videos and ads get no number."],
  ["Draw-over-other-apps permission for Jerry."])

S("YouTube", "Auto-skip ads", "Presses the Skip button of video ads for you.",
  ["On by default: Live eyes and ears → \"Auto-skip video ads\".", "\"Turn on skip ads\" / \"stop skipping ads\"."],
  ["It presses \"Skip ad\" always, and a plain \"Skip\" only when the screen says Sponsored/Ad, so \"Skip intro\" is left alone.",
   "Ads without a skip button still play."])

S("Teaching Jerry", "Teach by drawing", "Show Jerry what something looks like: draw it and give it a label.",
  ["Open the app, say \"teach screen\" (or \"draw and label\").",
   "Pick Box, Outline or Cutout (tap an object). Tap a cyan number to correct one of Jerry's guesses.",
   "Choose a label (video, short, post, ad, person, button) or type your own, press Save, then Done."],
  ["Label 10–20 items per app to see numbering improve.", "Apps that block screenshots can't be taught."])

S("Teaching Jerry", "Let's learn and Mark mode", "Teach Jerry a button or a workflow by doing it once.",
  ["\"Let's learn\": use the phone normally; after a tap say \"that's the shutter button\". \"Done learning\", then \"save this as take photo\". Replay: \"run workflow take photo\".",
   "\"Mark mode\": tap the exact spot, say its name. Then \"click shutter\" taps it. \"Show my marks\", \"forget shutter\", \"cancel\".",
   "\"When I say capture, click shutter\" makes a spoken shortcut."],
  ["Marks are per app. Use marks for buttons that apps don't report (cameras).", "Keyboard taps and typed text are never recorded."])

S("Teaching Jerry", "Learned section (your teachings)", "Everything you taught lives in the Learned card of the app.",
  ["Each marked spot, button, workflow and phrase can be renamed or deleted.", "Workflows and flowcharts also have Run and Edit.",
   "\"Re-mark\" if an app moved a button."], ["Name things with one or two clear words."])

S("Teaching Jerry", "Flowchart maker", "Join marked spots, taught workflows and app steps into one workflow.",
  ["Say \"open flowchart\" (or Learned → Flowchart maker).",
   "Add blocks: marked spot, workflow, open app, close app, Google search, find & tap text/site, type, press search, wait, back, home, scroll.",
   "Tap a block to change it; ↑ ↓ reorder; ✕ removes. Name it and Save (or Save & run).",
   "Run: \"run flowchart <name>\" or \"run workflow <name>\".",
   "Example: Google \"kerala tourism\" → Find & tap keralatourism.org → Find & tap Packages."],
  ["For a website, type the address (https:// and the path are ignored).", "Add a Wait block after steps that load slowly.",
   "Closing an app = Home + ending its background process; some apps restart themselves."])

S("Teaching Jerry", "Skill cards", "Workflows as JSON files you can export, edit, share and import.",
  ["\"Export skill <name>\" saves a card to Downloads.", "\"Import skill\" opens a file picker.", "\"List skill cards\", \"delete skill card <name>\"."],
  ["Edit the JSON by hand to add selectors or fix a step."])

S("Teaching Jerry", "My learning (unknown commands)", "Anything Jerry can't answer or do is saved with a number so he can learn it.",
  ["\"My learning\" / \"show learning\" reads the latest; \"learning item 5\"; \"how many learning\"; \"clear learning\".",
   "\"Send unlearned commands to Claude\" types the unsent ones into the Claude app asking for solutions. \"…all again\" resends everything."],
  ["Open your Jerry Android assistant chat in Claude first.", "The same list syncs to Jerry PC."])

S("Answers and search", "Google AI Mode", "Questions Jerry has no command for are asked to Google AI Mode and read aloud.",
  ["Just ask. Or \"ask Google AI mode …\" to force a fresh answer.", "\"New chat\" starts over; \"close chat\" / \"that's all\" hides the panel."],
  ["Repeat questions are answered from saved notes (\"From my notes\").", "Switch it off in the Modes card to stop Jerry using Google."],
  ["Google app signed in with AI Mode available."])

S("Answers and search", "Dork (smart Google search)", "Say plain words; Jerry builds Google's search operators and opens the search.",
  ["\"Dork cyber crime on 6th december 2026\" → \"cyber crime\" after:2026-12-06 before:2026-12-07.",
   "File types: \"dork pdf digital forensics\", mp4, ppt, doc, xls …", "Sites: \"dork site gov dot in pdf cyber crime\", \"government\", \"university\".",
   "Dates: after / before / yesterday / today / last week / month / year."],
  ["Use it for study material, official reports and public information.", "Files found this way can be unauthorised copies; check the source."])

S("Answers and search", "Press search / click a result", "In Chrome or any search box.",
  ["\"Do a search\" or \"press the search button\" presses the keyboard search key or the Search/Go button.",
   "For picking a result, build a flowchart: Google search → Find & tap <term or site>."], [])

S("Everyday", "Find and read on screen", "Look for words on the current screen, scrolling as needed, and read out the text around them.",
  ["Say \"find refund policy on this screen\", \"where is battery on this page\" or \"find warranty and read it\".",
   "Jerry scrolls down, then back up, until the words appear, and reads the lines around them. \"scroll down and click all details\" does the same and taps it."],
  ["It reads what accessibility can see; text drawn inside pictures may be missed."], ["Accessibility on."])
S("Learning", "Build a flowchart by talking", "Jerry asks for each step, one at a time, then asks for a name.",
  ["Say \"create a flowchart\". Jerry asks \"Step 1?\". Say a step, for example \"open chrome\".",
   "Then \"search kerala example login\", \"zoom towards user id\", \"tap login id\", \"wait 5 seconds\"...",
   "Say \"undo\" to remove the last step, \"cancel\" to throw it away, \"done\" to save. Jerry asks for a name."],
  ["\"zoom towards user id\" also works by itself: it finds the text and double-taps it."], ["Accessibility on."])
S("Apps", "Instagram control", "Control Instagram by voice: tabs, likes, stories, messages, search, profile and bulk follow/like.",
  ["Say \"instagram home\", \"instagram reels\", \"instagram messages\", \"instagram search lofi\", \"instagram profile\". After that, for 15 minutes you can say plain things like \"next\", \"like\", \"save\", \"open comments\", \"next story slide\", \"open messages\".",
   "\"follow all\" taps every Follow button from the top down, then scrolls slowly and keeps going to the end of the list. \"follow all on this screen\" stops after the screen you see. \"follow 20\", \"follow back all\", \"like all\", \"like 10 posts\", \"accept all follow requests\" work on any list.",
   "\"like my friends' new posts\" opens your Following feed and likes down to the first post you already liked.",
   "Risky ones ask first: \"unfollow all\", \"unfollow 10\", \"unfollow non followers\" (say \"save my followers list\" and \"save my following list\" on those pages first), \"cancel all pending follow requests\", \"delete all message requests\".",
   "\"preview follow all\" or \"dry run unfollow all\" only lists who it would touch. Add a filter: \"follow all with tech or kerala\".",
   "\"stop instagram\" stops a running job. \"show my instagram log\" tells you what it did. Jerry remembers who it already followed, so nobody is done twice."],
  ["Taps as fast as it can. Stops at 200 per command and at once on \"Try again later\". You can add pauses, rests and a lower limit in settings, Instagram control.",
   "Instagram forbids automation. Too much can get the account limited. Keep the limits low."], ["Accessibility on.", "Instagram installed. Button names can differ between Instagram versions."])
S("Learning", "Say a flowchart's name, repeats and conditions", "Run a flowchart by name, and make it skip items that do not fit.",
  ["Name it for what it does, for example \"psc login\". Then say \"psc login\", \"log in to psc please\" or \"can you please log in to psc\". No need to say run flowchart.",
   "Repeat and decide: \"+ For each…\" (button text such as Check Eligibility), blocks to do for each one, \"+ If screen shows…\" (such as Ineligible, then Tap Back, next one), and \"+ End of each\"."],
  ["Eligible posts carry on with the blocks after the If; ineligible ones go back and Jerry takes the next."], ["Accessibility on."])
S("Learning", "Captcha through Photos and Google Lens", "Reads a captcha the way you did in your recording.",
  ["In the flowchart maker add \"+ Captcha via Photos\", then a marked spot on the captcha box, then \"+ Type captcha\". By voice say \"read captcha\" then tap the box then \"type captcha\"."],
  ["Takes a screenshot, opens Google Photos, the newest picture, 3 dots, Google Lens, reads the letters, returns to the page."], ["Accessibility on.", "Google Photos and Google Lens installed."])
S("Learning", "Mark with the moving dot, captcha with Lens", "Place a dot exactly on a box, and let Google Lens read a captcha.",
  ["Say \"mark mode\". Drag anywhere to move the dot, tap to jump it, use the arrows to nudge it, press MARK HERE, then say the name.",
   "In the flowchart maker add \"+ Captcha (Google Lens)\" with the spot on the captcha picture, then a marked spot for the box, then \"+ Type captcha\"."],
  ["Needs Circle to Search (long-press the navigation handle)."], ["Accessibility on."])
S("Learning", "Record a flowchart from what you do", "Do the steps by hand once; Jerry writes them down as a flowchart.",
  ["Say \"create a flowchart from opening flipkart\". Jerry opens the app and starts watching.",
   "Do the steps yourself: tap, type, scroll. Say \"save the flowchart\" when done. It is saved under the app's name and appears in the Learned card, where you can edit it.",
   "Taps are saved by the words on the button; passwords are never recorded."],
  ["Replace a typed word with {keyword} in the editor to turn it into an analyze chart."], ["Accessibility on."])
S("Everyday", "Calls with speaker, recording and notes", "Place a call with the speaker on, with the dialer's recording on, and write down what is said.",
  ["\"call amma on speaker\", \"call amma with recording\", \"call amma on speaker and record\".",
   "\"take notes from call\" writes what Jerry hears into Documents/Jerry call notes until you say \"stop notes\"."],
  ["Android does not let apps record the other person, so recording presses the Record button of your dialer, if it has one.",
   "Call notes only work if the phone lets Jerry's microphone hear the call, normally with the speaker on."], ["Accessibility on and phone permission."])
S("Work and career", "What have you applied for", "Ask Jerry which jobs it applied to.",
  ["Say \"have you applied for anything\" or \"jobs applied till now\". Jerry says the total, per site, how many today and the latest five."],
  ["The list starts from the first job applied after this update."], [])
S("Work and career", "Analyze mode maker", "Teach Jerry to look a product up in a shopping app and tell you what it found.",
  ["Open the flowchart maker. Build a chart for the app, for example: Open app Flipkart, Tap the search box, Type {keyword}, Search, Open best match, Pictures 3, Read screen 4 times. Name it flipkart.",
   "Then say \"analyze iphone 17 pro in flipkart\". Jerry fills {keyword}, runs the chart and says price, rating, colours, storage and key specifications.",
   "Make one chart per app. The app name in the sentence picks the chart whose name or Open-app block matches."],
  ["Keep the phone unlocked while it runs. Apps change their screens, so a chart may need an extra Wait or one more scroll.",
   "Jerry reads the text on screen only; he cannot judge a picture. If an app hides its text, the summary will say so."],
  ["Accessibility on. Learn the search box with mark mode first."])
S("Work and career", "Job hunt (Naukri, LinkedIn, Indeed, Apna)", "Updates your resume, then applies to beginner cyber security / digital forensics jobs in the apps.",
  ["\"Do job hunt\" runs all four; \"apply on Naukri\", \"apply on LinkedIn\", \"apply on Indeed\" or \"apply on Apna\" one only.", "\"Update my resume on Naukri\" updates without applying.",
   "\"Choose resume\" picks the file to upload (kept until you pick another)."],
  ["Keep the phone unlocked while it runs. A daily 9 am run can be switched on in the Job hunt card.",
   "Jerry applies only after the app confirms the resume update; if not, he asks you to choose a resume and does not apply otherwise.",
   "Jerry stops a job when a form asks something he can't answer; he never invents answers."],
  ["Naukri, LinkedIn, Indeed and Apna apps installed (any you skip are reported as not installed) and signed in; accessibility on."])

S("Work and career", "Resume editor and career help", "Edit your stored resume by voice and export a PDF.",
  ["See the Resume editor card: add/remove skills, set title and summary, read it back, export PDF.", "\"Update my resume title to …\"."],
  ["Update the resume here first, then run job hunt."])

S("Work and career", "Vacancy alerts and Gmail jobs", "News about new Kerala PSC, forensic and cyber openings, and job mails.",
  ["Set it up in the Job and vacancy alerts card and the Gmail jobs card."], [])

S("Life and fun", "Astrology", "Offline Vedic charts: rasi chart, dasha, doshas, panchang, marriage matching.",
  ["Give birth details once, then ask for chart, today's panchang or matching (\"porutham with wife\").",
   "Profiles are stored on the phone and sync to Jerry PC."], ["Birth time matters: a few minutes can change the ascendant."])

S("Life and fun", "My life timeline", "Photos of you from your gallery, year by year.",
  ["Say \"my timeline\" (or the button in Live eyes and ears), press Scan gallery, tap the photo that is you for each year, then Play.",
   "Enter your birth year to see your age; \"Take selfie\" adds today."],
  ["Everything runs on the phone."])

S("Life and fun", "Camera and gallery", "Camera modes by voice (using the spots you marked) and opening photos by number.",
  ["Mark the shutter etc. once in mark mode; then \"take photo\", \"selfie\", \"portrait\".", "\"Open photo 3\" in the gallery list."], [])

S("Life and fun", "Air hand mode", "Control the phone with hand gestures in front of the front camera.",
  ["Say \"air hand mode\" (stop: \"stop air hand mode\").", "Index + middle up = click; fold index = scroll up; fold ring = scroll down; back of hand = back; OK sign = home."],
  ["Good light helps. Swap the back gesture in Behaviour if it fires on your palm."], ["Camera permission."])

S("Connected devices", "Jerry PC and sync", "The Windows 11 app with the same features and sync over Wi-Fi.",
  ["Build it with the pc-build GitHub workflow, run it, and say \"sync with phone\" there to see the address and token.",
   "On the phone say \"sync with pc\". Learning items and astrology profiles merge; logins never leave a device."],
  ["Phone and PC on the same Wi-Fi."])

S("Connected devices", "TV, Telegram bots", "Play on a TV; look up numbers or movies through Telegram bots.",
  ["\"Play … on TV\", TV remote commands; see the TV card.", "Truecaller and movie bots: see the Telegram bots card (needs your Telegram login on the phone)."], [])

S("Connected devices", "Claude and GitHub loop", "Type in the Claude app, push zips to GitHub, watch builds, install updates.",
  ["\"Type in Claude <message>\"; \"push the zip to GitHub\"; \"update Jerry from Claude\"; \"build status\"; \"Claude limit\"."],
  ["Set the GitHub token in the Claude and GitHub card."])

S("Daily helpers", "Alarms and reminders", "Alarms and reminders.",
  ["\"What is my next alarm\"; the Alarms card; the Reminders card."], [])

S("Daily helpers", "Voice lock, library, Gmail scan", "Respond only to your voice; dictionaries and books; Gmail address scan.",
  ["\"Learn my voice\", \"only listen to me\", \"listen to everyone\".", "\"Meaning of serendipity\", \"dog in hindi\", \"download hindi dictionary\"."], [])

S("Troubleshooting", "If something doesn't work", "Quick checks.",
  ["Accessibility service on (Setup card). Draw-over-apps allowed. Mic, notification, photo and screen-capture permissions given.",
   "HyperOS: Battery saver → No restrictions for Jerry, Autostart on, lock Jerry in recents.",
   "A command says a mode is off: Modes card.", "Wrong tap: use Teach by drawing or Mark mode for that screen.",
   "Send me a screen recording or the build log when something fails."], [])

os.makedirs("app/src/main/assets", exist_ok=True)
json.dump(G, open("app/src/main/assets/guide.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
out = ["# Jerry guide\n"]
last = None
for g in G:
    if g["group"] != last:
        out.append("\n## %s\n" % g["group"]); last = g["group"]
    out.append("\n### %s\n%s\n" % (g["title"], g["what"]))
    out += ["- " + h for h in g["how"]]
    if g["tips"]:
        out.append("\n**Best way:**"); out += ["- " + t for t in g["tips"]]
    if g["check"]:
        out.append("\n**Needs:** " + "; ".join(g["check"]))
open("GUIDE.md", "w", encoding="utf-8").write("\n".join(out) + "\n")
print(len(G), "sections")
