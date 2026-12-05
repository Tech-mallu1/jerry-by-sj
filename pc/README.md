# Jerry PC (Windows 11)

Same brain as Jerry on the phone (the shared Python files), with Windows actions. Build: push to GitHub, open Actions > "Build Jerry PC", download `JerryPC-exe`.

Needs on the PC: Google Chrome installed, a microphone (for voice), internet.

First run:
1. Settings: Telegram `api_id` and `api_hash` from https://my.telegram.org (free), your phone number, resume PDF path.
2. The first Telegram command asks for the login code Telegram sends to your phone.
3. First job hunt: Chrome opens with Jerry's own profile; sign in to Naukri and LinkedIn once, then say "apply for jobs".
4. Phone sync: say "sync with phone" for the address, port and token; type them in the phone's "PC sync" section, then say "sync with pc" on the phone. Same Wi-Fi.

Reinforcement learning (`rl.py`): for tasks with several ways (opening an app), Jerry scores every try, favours what works and sometimes tries another way. Say "good job" or "that was wrong" to score the last try. Risky tasks (applying, sending, deleting, paying) never explore.
