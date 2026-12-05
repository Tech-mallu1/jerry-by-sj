"""Listening (speech_recognition, needs a microphone and internet for Google's recogniser) and speaking (Windows voices through pyttsx3)."""
import queue
import re
import threading


class Voice:
    def __init__(self, cfg, on_text, on_status):
        self.cfg, self.on_text, self.on_status = cfg, on_text, on_status
        self.q = queue.Queue()
        self.always = False
        threading.Thread(target=self._speaker, daemon=True).start()

    # ---------------------------------------------------------------- speaking
    def speak(self, text):
        if text and text.strip(): self.q.put(text)

    def _speaker(self):
        try:
            import pyttsx3
            eng = pyttsx3.init()
        except Exception:
            eng = None
        while True:
            t = self.q.get()
            if not eng or re.search(r"[ഀ-ൿ]", t):           # no Malayalam voice on most PCs: text only
                continue
            try:
                eng.say(t); eng.runAndWait()
            except Exception:
                pass

    # ---------------------------------------------------------------- listening
    def _recognize(self, phrase_limit=12):
        import speech_recognition as sr
        r = sr.Recognizer()
        with sr.Microphone() as src:
            r.adjust_for_ambient_noise(src, 0.4)
            self.on_status("Listening…")
            audio = r.listen(src, timeout=8, phrase_time_limit=phrase_limit)
        self.on_status("Thinking…")
        return r.recognize_google(audio, language=self.cfg.get("voice_lang", "en-IN"))

    def listen_once(self):
        def go():
            try:
                text = self._recognize()
                self.on_text(text)
            except Exception as e:
                name = type(e).__name__
                self.on_status("I didn't catch that." if name in ("WaitTimeoutError", "UnknownValueError") else "Voice problem: %s" % str(e)[:60])
        threading.Thread(target=go, daemon=True).start()

    def start_always(self):
        if self.always: return
        self.always = True
        def loop():
            while self.always:
                try:
                    text = self._recognize(15)
                except Exception:
                    continue
                m = re.match(r"(?i)^(?:hey |ok |okay )?(jerry|ജെറി)\b[ ,]*(.*)$", text.strip())
                if m and m.group(2).strip():
                    self.on_text(m.group(2))
                elif m:
                    self.speak("Tell, %s." % self.cfg.get("name", "Sai"))
        threading.Thread(target=loop, daemon=True).start()

    def stop_always(self):
        self.always = False
        self.on_status("")
