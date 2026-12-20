"""Listening (speech_recognition, needs a microphone and internet for Google's recogniser) and speaking (Windows voices through pyttsx3).

Listening works as a conversation: press the mic once and it stays on. Every sentence you say is a command; Jerry waits while it is
speaking (so it does not hear itself), then listens again. It switches off when you say "stop listening" / "mic off", press the mic
again, or after a quiet spell (setting `mic_idle_s`, default 180 seconds, 0 = never).
"""
import queue
import re
import threading
import time

STOP_WORDS = re.compile(r"(?i)^\s*(?:ok(?:ay)?[, ]+)?(?:jerry[, ]+)?(?:please )?(?:stop listening|stop the mic|mic off|turn off (?:the )?mic(?:rophone)?|"
                        r"microphone off|that'?s all|that is all|go to sleep|goodbye|bye bye|bye|nothing else|മൈക്ക് ഓഫ്|നിർത്തൂ)\s*[.!]*\s*$")
WAKE = re.compile(r"(?i)^(?:hey |ok |okay )?(jerry|ജെറി)\b[ ,]*(.*)$")


class Voice:
    def __init__(self, cfg, on_text, on_status, on_state=None):
        self.cfg, self.on_text, self.on_status = cfg, on_text, on_status
        self.on_state = on_state or (lambda on: None)      # called with True/False when the mic session starts or ends
        self.q = queue.Queue()
        self.pending = 0                                   # sentences queued or being spoken
        self.lock = threading.Lock()
        self.session = False                               # the mic stays on
        self.wake = False                                  # in a session, only react to sentences that start with "Jerry"
        self.always = False                                # kept for the older "always listen" checkbox
        self.last_spoken = 0.0
        self._thread = None
        threading.Thread(target=self._speaker, daemon=True).start()

    # ---------------------------------------------------------------- speaking
    def speak(self, text):
        if text and text.strip():
            with self.lock: self.pending += 1
            self.q.put(text)

    def busy(self):
        return self.pending > 0 or (time.time() - self.last_spoken) < 0.6

    def _speaker(self):
        try:
            import pyttsx3
            eng = pyttsx3.init()
        except Exception:
            eng = None
        while True:
            t = self.q.get()
            try:
                if eng and not re.search(r"[ഀ-ൿ]", t):          # no Malayalam voice on most PCs: text only
                    eng.say(t); eng.runAndWait()
            except Exception:
                pass
            finally:
                with self.lock: self.pending = max(0, self.pending - 1)
                self.last_spoken = time.time()

    # ---------------------------------------------------------------- listening (these three are what a test replaces)
    def _open_source(self):
        import speech_recognition as sr
        self._sr = sr
        self._rec = sr.Recognizer()
        src = sr.Microphone()
        return src

    def _listen(self, src, phrase_limit=15):
        return self._rec.listen(src, timeout=5, phrase_time_limit=phrase_limit)

    def _transcribe(self, audio):
        return self._rec.recognize_google(audio, language=self.cfg.get("voice_lang", "en-IN"))

    # ---------------------------------------------------------------- one sentence (the old mic button)
    def listen_once(self):
        def go():
            try:
                src = self._open_source()
                with src as s:
                    self._rec.adjust_for_ambient_noise(s, 0.4)
                    self.on_status("Listening…")
                    audio = self._listen(s, 12)
                self.on_status("Thinking…")
                self.on_text(self._transcribe(audio))
            except Exception as e:
                name = type(e).__name__
                self.on_status("I didn't catch that." if name in ("WaitTimeoutError", "UnknownValueError") else "Voice problem: %s" % str(e)[:60])
        threading.Thread(target=go, daemon=True).start()

    # ---------------------------------------------------------------- the conversation
    def start_session(self, wake=False):
        if self.session: return
        self.session, self.wake = True, wake
        self.on_state(True)
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop_session(self, why=""):
        was = self.session
        self.session = False
        if was:
            self.on_state(False)
            self.on_status(why or "Mic off.")

    def toggle_session(self):
        if self.session: self.stop_session()
        else: self.start_session(False)

    def _idle_limit(self):
        try: return float(self.cfg.get("mic_idle_s", 180))
        except Exception: return 180.0

    def _loop(self):
        fails = 0
        idle_end = None
        while self.session:
            try:
                src = self._open_source()
                with src as s:
                    self._rec.adjust_for_ambient_noise(s, 0.5)       # once for the whole conversation, not before every command
                    fails = 0
                    while self.session:
                        lim = self._idle_limit()
                        if idle_end is None or lim == 0: idle_end = time.time() + (lim or 1e9)
                        if self.busy():                              # Jerry is talking: do not listen to itself
                            time.sleep(0.15); idle_end += 0.15
                            continue
                        self.on_status("Listening… (say 'stop listening' to switch off)")
                        try:
                            audio = self._listen(s)
                        except Exception as e:
                            if type(e).__name__ == "WaitTimeoutError":
                                if time.time() > idle_end:
                                    self.stop_session("Mic off after a quiet spell. Press the mic to start again.")
                                continue
                            raise
                        if self.busy():                              # it started talking while we were recording: drop that
                            continue
                        self.on_status("Thinking…")
                        try:
                            text = self._transcribe(audio).strip()
                        except Exception as e:
                            if type(e).__name__ == "UnknownValueError": continue
                            raise
                        if not text: continue
                        idle_end = None
                        if STOP_WORDS.match(text):
                            self.stop_session("Mic off.")
                            self.speak("Okay, mic off.")
                            return
                        if self.wake:
                            m = WAKE.match(text)
                            if not m: continue
                            if not m.group(2).strip():
                                self.speak("Tell, %s." % self.cfg.get("name", "Sai")); continue
                            text = m.group(2)
                        self.on_text(text)
            except Exception as e:
                fails += 1
                self.on_status("Voice problem: %s" % str(e)[:60])
                if fails >= 3:
                    self.stop_session("The microphone isn't working: %s" % str(e)[:60])
                    return
                time.sleep(1.5)

    # ---------------------------------------------------------------- older names the window used
    def start_always(self): self.start_session(wake=True)

    def stop_always(self): self.stop_session("")
