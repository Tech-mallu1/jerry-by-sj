"""Telegram through your own account (Telethon): the Truecaller bot lookup and the movie bot.  No screen tapping: Jerry talks to the bots directly.
First run asks for the Telegram login code. You need an api_id and api_hash from https://my.telegram.org (free), typed in Settings."""
import asyncio
import json
import os
import re
import threading
import time

import tgbot


class Tg:
    def __init__(self, cfg, ask_input, notify):
        self.cfg, self.ask, self.notify = cfg, ask_input, notify
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True).start()
        self.client = None
        self.pending = None        # the movie bot's message with options, and the payload of the last /start

    def _run(self, coro, timeout=60):
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result(timeout)

    # ---------------------------------------------------------------- login
    async def _connect(self):
        if self.client and self.client.is_connected():
            return True
        from telethon import TelegramClient
        api_id, api_hash = str(self.cfg.get("tg_api_id", "")).strip(), self.cfg.get("tg_api_hash", "").strip()
        if not api_id or not api_hash:
            return False
        from . import config
        self.client = TelegramClient(config.path("telegram_session"), int(api_id), api_hash)
        await self.client.connect()
        if not await self.client.is_user_authorized():
            phone = self.cfg.get("tg_phone", "").strip() or self.ask("Telegram phone number with country code", False)
            await self.client.send_code_request(phone)
            code = self.ask("Telegram login code (check Telegram on your phone)", False)
            try:
                await self.client.sign_in(phone, code)
            except Exception as e:
                if "password" in str(e).lower() or "SessionPasswordNeeded" in type(e).__name__:
                    await self.client.sign_in(password=self.ask("Telegram two-step password", True))
                else:
                    raise
        return True

    # ---------------------------------------------------------------- helpers
    async def _wait_reply(self, bot, after_id, timeout=25, want=None):
        end = time.time() + timeout
        while time.time() < end:
            msgs = await self.client.get_messages(bot, limit=6)
            new = [m for m in msgs if m.id > after_id and not m.out]
            new = [m for m in new if (want is None or want(m))]
            if new:
                await asyncio.sleep(1.2)                                   # let a second part of the reply arrive
                msgs = await self.client.get_messages(bot, limit=6)
                return sorted([m for m in msgs if m.id > after_id and not m.out], key=lambda m: m.id)
            await asyncio.sleep(1.0)
        return []

    @staticmethod
    def _flat_buttons(m):
        out = []
        for r, row in enumerate(m.buttons or []):
            for b in row:
                out.append(b)
        return out

    def _options_of(self, msgs):
        """Turn the bot's messages into the same node list the phone code reads, so the same quality parser is used."""
        nodes, opts_src, y = [], [], 0
        for m in msgs:
            for b in self._flat_buttons(m):
                nodes.append({"t": b.text, "d": "", "b": [0, y, 100, y + 60], "c": True}); opts_src.append(("button", m, b)); y += 100
            ents = [e for e in (m.entities or []) if getattr(e, "url", None)]
            text = m.raw_text or ""
            for e in ents:
                label = text[e.offset:e.offset + e.length]
                nodes.append({"t": label, "d": "", "b": [0, y, 100, y + 60], "c": True}); opts_src.append(("url", m, e.url)); y += 100
            for ln in text.split("\n"):
                if ln.strip():
                    nodes.append({"t": ln.strip(), "d": "", "b": [0, y, 100, y + 60]}); opts_src.append(("text", m, ln)); y += 100
        return nodes, opts_src

    # ---------------------------------------------------------------- Truecaller bot
    def lookup(self, number):
        try:
            return self._run(self._lookup(number), 90)
        except Exception as e:
            return "I couldn't ask the Truecaller bot: %s" % str(e)[:80]

    async def _lookup(self, number):
        if not await self._connect():
            return "Add your Telegram api id and hash in Settings first."
        bot = self.cfg.get("tg_true_bot") or "TrueCalleRobot"
        sent = await self.client.send_message(bot, number)
        msgs = await self._wait_reply(bot, sent.id, 30)
        if not msgs:
            return "The Truecaller bot didn't answer."
        text = "\n".join(m.raw_text or "" for m in msgs)
        return tgbot.finish_lookup(number, text)

    # ---------------------------------------------------------------- movie bot
    def movie(self, name):
        """Returns ('choice', spoken text) when the bot offered qualities, else ('say', text)."""
        try:
            return self._run(self._movie(name), 120)
        except Exception as e:
            return "say", "I couldn't reach the movie bot: %s" % str(e)[:80]

    async def _movie(self, name):
        if not await self._connect():
            return "say", "Add your Telegram api id and hash in Settings first."
        bot = self.cfg.get("tg_movie_bot") or "PeruchazhiX1bot"
        sent = await self.client.send_message(bot, name)
        msgs = await self._wait_reply(bot, sent.id, 30)
        if not msgs:
            return "say", "The movie bot didn't answer."
        nodes, src = self._options_of(msgs)
        opts = tgbot.parse_options(json.dumps(nodes))
        if not opts:
            return "say", ("The bot said: " + " ".join((m.raw_text or "") for m in msgs)[:300]).strip()
        for o in opts:
            o["src"] = int(o["b"][1] // 100)
        self.pending = {"bot": bot, "src": src, "opts": opts, "after": msgs[-1].id}
        return "choice", tgbot.need_choice(json.dumps([{k: v for k, v in o.items() if k != "src"} for o in opts]), 60)

    def pick(self, idx):
        if not self.pending:
            return "There is nothing to pick."
        if idx == -2:
            self.pending = None; return "Okay, cancelled."
        try:
            return self._run(self._pick(idx), 60)
        except Exception as e:
            return "I couldn't choose that: %s" % str(e)[:80]

    async def _pick(self, idx):
        p = self.pending
        opts = p["opts"]
        idx = idx if 0 <= idx < len(opts) else tgbot.default_index(json.dumps(opts))
        kind, m, ref = p["src"][opts[idx]["src"]]
        bot = p["bot"]
        start = None
        if kind == "button":
            if getattr(ref, "url", None):
                start = ref.url
            else:
                await ref.click()
        elif kind == "url":
            start = ref
        label = opts[idx]["label"]
        threading.Thread(target=lambda: asyncio.run_coroutine_threadsafe(self._follow(bot, start, p["after"]), self.loop), daemon=True).start()
        self.pending = None
        return "Getting %s. I'll tell you when the file is ready." % label

    async def _send_start(self, bot, url):
        mm = re.search(r"start=([\w\-]+)", url or "")
        if mm:
            await self.client.send_message(bot, "/start " + mm.group(1))
            return mm.group(1)
        return None

    async def _join(self, link):
        from telethon.tl.functions.channels import JoinChannelRequest
        from telethon.tl.functions.messages import ImportChatInviteRequest
        mm = re.search(r"t\.me/(?:\+|joinchat/)([\w\-]+)", link)
        try:
            if mm:
                await self.client(ImportChatInviteRequest(mm.group(1)))
            else:
                u = re.search(r"t\.me/([\w]+)", link)
                if u:
                    await self.client(JoinChannelRequest(u.group(1)))
            return True
        except Exception as e:
            return "InviteRequestSent" in type(e).__name__ or "request" in str(e).lower()      # "request to join" is fine: wait for approval

    async def _follow(self, bot, start_url, after):
        try:
            payload = await self._send_start(bot, start_url) if start_url else None
            joined, resent = set(), 0
            end = time.time() + 240
            seen = after
            while time.time() < end:
                msgs = [m for m in await self.client.get_messages(bot, limit=8) if m.id > seen and not m.out]
                for m in sorted(msgs, key=lambda x: x.id):
                    seen = max(seen, m.id)
                    if m.document or m.video:
                        d = self.cfg["movie_dir"]; os.makedirs(d, exist_ok=True)
                        self.notify("Downloading the movie file.")
                        path = await self.client.download_media(m, file=d)
                        self.notify("The movie is saved: %s" % os.path.basename(str(path)))
                        return
                    links = [b.url for b in self._flat_buttons(m) if getattr(b, "url", None)] + [e.url for e in (m.entities or []) if getattr(e, "url", None)]
                    for l in links:
                        if re.search(r"t\.me/(?:\+|joinchat/|[A-Za-z]\w{4,})", l) and "start=" not in l and l not in joined and re.search(r"join|channel|update|subscribe", (m.raw_text or "") + " ".join(b.text for b in self._flat_buttons(m)), re.I):
                            joined.add(l)
                            await self._join(l)
                            await asyncio.sleep(3)
                            if payload and resent < 2:
                                await self.client.send_message(bot, "/start " + payload); resent += 1
                await asyncio.sleep(2)
            self.notify("The movie bot didn't send the file in time. Check the Telegram chat.")
        except Exception as e:
            self.notify("The movie download stopped: %s" % str(e)[:80])
