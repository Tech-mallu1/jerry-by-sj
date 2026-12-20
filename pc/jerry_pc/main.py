"""Jerry PC: one window with a chat, a microphone button and the mode switches.  Same brain as the phone (shared Python files)."""
import json
import re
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
        self.voice = voice.Voice(self.cfg, self.on_heard, lambda s: self.ui.put(("status", s)), lambda on: self.ui.put(("mic", (on, self.voice.wake))))
        self.tg = Tg(self.cfg, self.ask_on_ui, lambda t: self.say(t))
        self.web = Web(self.cfg)
        self.ex = executor.Executor(self.cfg, self.bandit, self.tg, self.web, self.say, lambda t: self.ui.put(("jerry", t)))
        self.ex.ask, self.ex.open_flows = self.ask_on_ui, lambda: self.ui.put(("flows", None))
        try:
            self.server = sync_server.SyncServer(int(self.cfg["sync_port"]), self.cfg["sync_token"], self.get_bundle, self.merge_bundle).start()
            self.status("Sync address: %s:%s   token: %s" % (sync_server.local_ip(), self.server.port, self.cfg["sync_token"]))
        except Exception as e:
            self.status("Sync is off (%s)" % str(e)[:50])
        threading.Thread(target=self._worker, daemon=True).start()
        self.root.after(150, self._pump)
        if self.cfg.get("always_listen"): self.always_var.set(True); self.toggle_always()
        self.add("jerry", "Hello %s. Press the mic once and talk; I keep listening until you say 'stop listening' or press it again. Say 'sync with phone' for the sync address." % self.cfg["name"])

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
        self.mic_btn = tk.Button(bar, text="🎤 Mic off", command=self.toggle_mic, width=10); self.mic_btn.pack(side="left")
        tk.Button(bar, text="Stop", command=self.stop_all, width=5).pack(side="left", padx=2)
        tk.Button(bar, text="Flowcharts", command=self.flows_window).pack(side="left", padx=2)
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
                elif kind == "mic":
                    on, wake = val
                    self.mic_btn.config(text=("🎤 Listening" if not wake else "🎤 Wake") if on else "🎤 Mic off", bg="#2e7d32" if on else "SystemButtonFace")
                    if wake != self.always_var.get() and on: self.always_var.set(wake)
                elif kind == "flows": self.flows_window()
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

    def toggle_mic(self):
        """One press = one whole conversation. No need to press again after each command."""
        self.voice.toggle_session()

    def toggle_always(self):
        if self.always_var.get(): self.voice.start_session(wake=True); self.status("Waiting for 'Jerry …'.")
        else: self.voice.stop_session("")
        self.cfg["always_listen"] = self.always_var.get(); config.save(self.cfg)

    def stop_all(self):
        self.ex.stop_job(); self.status("Stopped.")

    def flows_window(self):
        import flowchart
        w = tk.Toplevel(self.root); w.title("Flowcharts"); w.geometry("420x360")
        lb = tk.Listbox(w, font=("Segoe UI", 11)); lb.pack(fill="both", expand=True, padx=8, pady=8)
        def fill():
            lb.delete(0, "end")
            try:
                d = json.loads(flowchart.lists()); names = sorted(set(list(d.get("charts", {}).keys()) + list(d.get("flows", []))))
            except Exception: names = []
            for n in names: lb.insert("end", n)
            if not names: lb.insert("end", "(none yet. Make them on the phone and sync, or say: create a flowchart)")
        def pick():
            sel = lb.curselection(); return lb.get(sel[0]) if sel and not lb.get(sel[0]).startswith("(") else ""
        def run():
            n = pick()
            if n: self.on_heard("run flowchart " + n)
        def delete():
            n = pick()
            if n and messagebox.askyesno("Jerry PC", "Delete %s?" % n, parent=w): self.on_heard("delete flowchart " + n); w.after(600, fill)
        bar = tk.Frame(w); bar.pack(fill="x", padx=8, pady=(0, 8))
        tk.Button(bar, text="Run", command=run).pack(side="left"); tk.Button(bar, text="Delete", command=delete).pack(side="left", padx=6)
        tk.Button(bar, text="Refresh", command=fill).pack(side="left"); fill()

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
        if re.fullmatch(r"(?i)\s*(jerry[, ]+)?(stop|cancel|abort)( (it|that|now|everything|instagram|the job|scrolling|following))?\s*[.!]?", text):
            self.say(self.ex.stop_job()[1]); return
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
                  ("ig_cap", "Instagram: most actions per run (0 = 200)"), ("ig_min", "Instagram: pause min seconds (0 = none)"), ("ig_max", "Instagram: pause max seconds"), ("ig_batch", "Instagram: rest after this many (0 = never)"), ("ig_rest", "Instagram: rest minutes"), ("mic_idle_s", "Mic: stop after this many silent seconds (0 = never)"), ("sync_port", "Sync port"), ("sync_token", "Sync token")]
        vars_ = {}
        for i, (k, lab) in enumerate(fields):
            tk.Label(w, text=lab).grid(row=i, column=0, sticky="w", padx=8, pady=3)
            v = tk.StringVar(value=str(self.cfg.get(k, ""))); vars_[k] = v
            tk.Entry(w, textvariable=v, width=44).grid(row=i, column=1, padx=8)
        def save():
            for k, v in vars_.items():
                val = v.get().strip()
                self.cfg[k] = int(val) if k in ("jobs_per_site", "sync_port", "ig_cap", "ig_min", "ig_max", "ig_batch", "ig_rest", "mic_idle_s") and val.isdigit() else val
            config.save(self.cfg); w.destroy(); messagebox.showinfo("Jerry PC", "Saved. Restart Jerry PC for sync port and voice language changes.")
        tk.Button(w, text="Save", command=save).grid(row=len(fields), column=1, pady=8, sticky="e", padx=8)

    def run(self): self.root.mainloop()


if __name__ == "__main__":
    App().run()
