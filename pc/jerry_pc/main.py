"""Jerry PC: one window with a chat, a microphone button and the mode switches.  Same brain as the phone (shared Python files)."""
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, simpledialog, messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
for p in (os.path.join(HERE, "..", "core"), os.path.join(HERE, "..", "..", "app", "src", "main", "python"), os.path.dirname(HERE)):
    if os.path.isdir(p) and os.path.abspath(p) not in sys.path:
        sys.path.insert(0, os.path.abspath(p))
if getattr(sys, "frozen", False):
    sys.path.insert(0, sys._MEIPASS)

import brain, modes, sync, tgbot  # noqa: E402
from jerry_pc import config, executor, rl, sync_server, voice  # noqa: E402
from jerry_pc.tg import Tg  # noqa: E402
from jerry_pc.web import Web  # noqa: E402

PC_MODES = [("google_ai", "Google AI"), ("navigation", "Basic navigation"), ("job_hunt", "Job hunt"), ("learning", "My learning"), ("automation", "Automation (movies)")]


class App:
    def __init__(self):
        self.cfg = config.load()
        self.root = tk.Tk()
        self.root.title("Jerry PC"); self.root.geometry("760x640"); self.root.configure(bg="#0e1621")
        self.ui = queue.Queue()
        self.work = queue.Queue()
        self._build()
        brain.configure(json.dumps({"store": config.path("brain_memory.json"), "ai": True, "name": self.cfg["name"], "auto": True}))
        brain.set_context("[]", json.dumps(executor.start_menu_apps()))
        self.apply_modes()
        self.bandit = rl.Bandit(config.path("rl_scores.json"))
        self.voice = voice.Voice(self.cfg, self.on_heard, lambda s: self.ui.put(("status", s)))
        self.tg = Tg(self.cfg, self.ask_on_ui, lambda t: self.say(t))
        self.web = Web(self.cfg)
        self.ex = executor.Executor(self.cfg, self.bandit, self.tg, self.web, self.say, lambda t: self.ui.put(("jerry", t)))
        try:
            self.server = sync_server.SyncServer(int(self.cfg["sync_port"]), self.cfg["sync_token"], self.get_bundle, self.merge_bundle).start()
            self.status("Sync address: %s:%s   token: %s" % (sync_server.local_ip(), self.server.port, self.cfg["sync_token"]))
        except Exception as e:
            self.status("Sync is off (%s)" % str(e)[:50])
        threading.Thread(target=self._worker, daemon=True).start()
        self.root.after(150, self._pump)
        if self.cfg.get("always_listen"): self.always_var.set(True); self.toggle_always()
        self.add("jerry", "Hello %s. Type or press the mic and speak. Say 'sync with phone' for the sync address." % self.cfg["name"])

    # ---------------------------------------------------------------- window
    def _build(self):
        r = self.root
        top = tk.Frame(r, bg="#0e1621"); top.pack(fill="x", padx=10, pady=(10, 0))
        self.mode_vars = {}
        for key, label in PC_MODES:
            v = tk.BooleanVar(value=self.cfg["modes"].get(key, True)); self.mode_vars[key] = v
            tk.Checkbutton(top, text=label, variable=v, command=self.apply_modes, bg="#0e1621", fg="#e6edf3", selectcolor="#1c2a3a", activebackground="#0e1621").pack(side="left", padx=4)
        tk.Button(top, text="Settings", command=self.settings).pack(side="right")
        self.chat = tk.Text(r, bg="#131d2a", fg="#e6edf3", wrap="word", state="disabled", font=("Segoe UI", 11), relief="flat", padx=8, pady=8)
        self.chat.tag_config("you", foreground="#7fd1ff"); self.chat.tag_config("jerry", foreground="#e6edf3")
        self.chat.pack(fill="both", expand=True, padx=10, pady=8)
        bar = tk.Frame(r, bg="#0e1621"); bar.pack(fill="x", padx=10, pady=(0, 6))
        self.entry = tk.Entry(bar, font=("Segoe UI", 12)); self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda e: self.send())
        tk.Button(bar, text="Send", command=self.send).pack(side="left", padx=4)
        tk.Button(bar, text="🎤", command=lambda: self.voice.listen_once(), width=3).pack(side="left")
        self.always_var = tk.BooleanVar(value=False)
        tk.Checkbutton(bar, text="Always listen (say 'Jerry …')", variable=self.always_var, command=self.toggle_always, bg="#0e1621", fg="#e6edf3", selectcolor="#1c2a3a", activebackground="#0e1621").pack(side="left", padx=6)
        self.status_var = tk.StringVar()
        tk.Label(r, textvariable=self.status_var, anchor="w", bg="#0e1621", fg="#8aa0b4").pack(fill="x", padx=10, pady=(0, 8))

    def add(self, who, text):
        self.chat.config(state="normal")
        self.chat.insert("end", ("You: " if who == "you" else "Jerry: ") + text + "\n\n", who)
        self.chat.config(state="disabled"); self.chat.see("end")

    def status(self, s): self.ui.put(("status", s))

    def _pump(self):
        try:
            while True:
                kind, val = self.ui.get_nowait()
                if kind == "status": self.status_var.set(val)
                else: self.add(kind, val)
        except queue.Empty:
            pass
        self.root.after(150, self._pump)

    # ---------------------------------------------------------------- flow
    def say(self, text):
        self.ui.put(("jerry", text)); self.voice.speak(text)

    def on_heard(self, text):
        self.ui.put(("you", text)); self.work.put(text)

    def send(self):
        t = self.entry.get().strip()
        if t:
            self.entry.delete(0, "end"); self.on_heard(t)

    def toggle_always(self):
        if self.always_var.get(): self.voice.start_always(); self.status("Always listening. Start with 'Jerry'.")
        else: self.voice.stop_always()
        self.cfg["always_listen"] = self.always_var.get(); config.save(self.cfg)

    def apply_modes(self):
        m = {k: v.get() for k, v in self.mode_vars.items()}
        m["air_hand"] = False
        self.cfg["modes"].update(m); config.save(self.cfg)
        modes.set_modes(json.dumps(m))

    def _worker(self):
        while True:
            text = self.work.get()
            try:
                self.handle(text)
            except Exception as e:
                self.say("Something went wrong: %s" % str(e)[:100])

    def handle(self, text):
        low = text.lower()
        fb = rl.feedback(text)
        if fb and self.bandit.reward(fb):
            self.say("Thanks, I'll remember that." if fb > 0 else "Okay, I'll try another way next time."); return
        if "sync" in low and ("phone" in low or "mobile" in low):
            self.say("On the phone open Jerry settings, PC sync, and enter %s port %s token %s. Both must be on the same Wi-Fi." % (sync_server.local_ip(), self.cfg["sync_port"], self.cfg["sync_token"])); return
        resp = brain.handle(text)
        self.ex.perform(resp)

    # ---------------------------------------------------------------- sync
    def get_bundle(self): return sync.bundle()

    def merge_bundle(self, incoming):
        out = sync.merge(incoming)
        self.status("Synced with the phone at %s" % time.strftime("%H:%M"))
        return out

    # ---------------------------------------------------------------- dialogs
    def ask_on_ui(self, prompt, secret):
        box, ev = {}, threading.Event()
        def show():
            box["v"] = simpledialog.askstring("Jerry PC", prompt, show="*" if secret else None, parent=self.root) or ""
            ev.set()
        self.root.after(0, show); ev.wait(300)
        return box.get("v", "")

    def settings(self):
        w = tk.Toplevel(self.root); w.title("Settings")
        fields = [("name", "Your name"), ("tg_api_id", "Telegram api_id"), ("tg_api_hash", "Telegram api_hash"), ("tg_phone", "Telegram phone (+91…)"),
                  ("tg_movie_bot", "Movie bot username"), ("tg_true_bot", "Truecaller bot username"), ("resume_path", "Resume PDF path (for Naukri)"),
                  ("movie_dir", "Movie download folder"), ("jobs_per_site", "Applications per site per run"), ("voice_lang", "Voice language (en-IN or ml-IN)"),
                  ("sync_port", "Sync port"), ("sync_token", "Sync token")]
        vars_ = {}
        for i, (k, lab) in enumerate(fields):
            tk.Label(w, text=lab).grid(row=i, column=0, sticky="w", padx=8, pady=3)
            v = tk.StringVar(value=str(self.cfg.get(k, ""))); vars_[k] = v
            tk.Entry(w, textvariable=v, width=44).grid(row=i, column=1, padx=8)
        def save():
            for k, v in vars_.items():
                val = v.get().strip()
                self.cfg[k] = int(val) if k in ("jobs_per_site", "sync_port") and val.isdigit() else val
            config.save(self.cfg); w.destroy(); messagebox.showinfo("Jerry PC", "Saved. Restart Jerry PC for sync port and voice language changes.")
        tk.Button(w, text="Save", command=save).grid(row=len(fields), column=1, pady=8, sticky="e", padx=8)

    def run(self): self.root.mainloop()


if __name__ == "__main__":
    App().run()
