# Jerry PC (Windows 11)

Same brain as Jerry on the phone (the shared Python files), with Windows actions. Build: push to GitHub, open Actions > "Build Jerry PC", download `JerryPC-exe`.

Needs on the PC: Google Chrome installed, a microphone (for voice), internet.

First run:
1. Settings: Telegram `api_id` and `api_hash` from https://my.telegram.org (free), your phone number, resume PDF path.
2. The first Telegram command asks for the login code Telegram sends to your phone.
3. First job hunt: Chrome opens with Jerry's own profile; sign in to Naukri and LinkedIn once, then say "apply for jobs".
4. Phone sync: say "sync with phone" for the address, port and token; type them in the phone's "PC sync" section, then say "sync with pc" on the phone. Same Wi-Fi.

Reinforcement learning (`rl.py`): for tasks with several ways (opening an app), Jerry scores every try, favours what works and sometimes tries another way. Say "good job" or "that was wrong" to score the last try. Risky tasks (applying, sending, deleting, paying) never explore.

## v1.53.0 — mic stays on, Instagram and flowcharts on the PC
- **Mic**: press 🎤 once and keep talking. It stays on until you say "stop listening" / "mic off" / "that's all", press the button again, or it hears nothing for `mic_idle_s` seconds (Settings, default 180, 0 = never). It pauses while Jerry speaks. The "Always listen" box is the same thing but only reacts to "Jerry …".
- **Stop** button (or typing/saying "stop"): stops a running Instagram job, flowchart or auto-scroll.
- **Instagram** (instagram.com in Jerry's own Chrome; sign in once): the same spoken commands as the phone: follow all, unfollow non-followers, accept/decline requests, like, unsave, save followers list, dry run, limits and pauses (Settings). Same account protection: stops on "try again later" style messages, remembers who was already followed.
- **Flowcharts**: run, step-by-step building and the Flowcharts window (Run / Delete). Web steps run in Chrome, app steps in the window in front. Captcha and OTP ask you to type the letters in a box.
- Typing, scrolling, clicking text, double-click, close app, news, speed test, shopping search now work.
- Not on the PC (phone only): captcha via Photos/Lens, Payment pause, mark dot, accessibility taps, calls, alarms, TV remote, recording by watching.
- Not tried on a real Windows PC or the live Instagram website: its page buttons can differ. Tell me what fails.

## v1.53.1 — fixes from your PC recording
- **Voice**: Jerry now speaks through Windows' own speech (SAPI), with pyttsx3 and PowerShell as backups. Before, the voice could stay silent when started from a background thread. If it still can't speak, the status line says why.
- **Doubled commands** ("open Chrome" run twice): pressing the mic while "Always listen" was on could leave two listeners running. Only one can run now.
- **Brave is the default browser**: Jerry's own browser window, links it opens, and the app list use Brave if installed (profile folder `brave_profile`, so sign in once again). Settings > `browser` = `chrome` to go back.
- **Follow all** did nothing because Jerry's browser was on another tab (Naukri/LinkedIn). It now uses an open instagram.com tab; if there is none it opens Instagram and asks you to open the list and say it again.
- "close this tab" closes the tab (Ctrl+W); "close this window" closes the window. "read my screen" reads the window in front aloud.
