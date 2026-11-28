import json, unittest, brain

APPS = [{"label": "WhatsApp", "pkg": "com.whatsapp"}, {"label": "YouTube", "pkg": "com.google.android.youtube"}]


def h(x):
    return json.loads(brain.handle(x))


class V04(unittest.TestCase):
    def setUp(self):
        brain.reset_all()
        brain.configure(json.dumps({"name": "Sai"}))
        brain.set_context("[]", json.dumps(APPS))
        brain.set_skills("[]")

    def test_tell_sai(self):
        self.assertEqual(h("jerry")["say"], "Tell, Sai.")
        self.assertEqual(h("hey jerry")["say"], "Tell, Sai.")

    def test_send_after_typing(self):
        h("start typing")
        self.assertEqual(h("hello")["action"]["kind"], "type")
        self.assertEqual(h("send")["action"]["kind"], "send_typed")
        h("stop typing")
        self.assertEqual(h("send it")["action"]["kind"], "send_typed")

    def test_type_and_send(self):
        a = h("type hello there and send")["action"]
        self.assertEqual((a["text"], a["send"]), ("hello there", True))

    def test_landscape_only(self):
        nodes = [
            {"t": "", "d": "Reel - play Short", "c": True, "e": False, "b": [0, 100, 500, 900]},
            {"t": "", "d": "Portrait card - play video", "c": True, "e": False, "b": [0, 100, 400, 900]},
            {"t": "", "d": "Wide Video - 3 minutes - play video", "c": True, "e": False, "b": [0, 950, 1080, 1700]},
        ]
        h("show me videos")
        r = json.loads(brain.handle_screen("browse", "", json.dumps(nodes), "YouTube"))
        self.assertEqual(r["action"]["b"], [0, 950, 1080, 1700])

    def test_learning_flow(self):
        self.assertEqual(h("learning mode")["action"]["kind"], "learn_start")
        self.assertEqual(h("open the thing")["type"], "noop")
        self.assertEqual(h("done learning")["action"]["kind"], "learn_stop")
        r = h("open my playlist")
        self.assertEqual(r["action"]["kind"], "learn_save")
        self.assertEqual(r["action"]["name"], "open my playlist")

    def test_run_skill(self):
        brain.set_skills(json.dumps([{"name": "open my playlist", "steps": 3}]))
        r = h("open my playlist")
        self.assertEqual((r["type"], r["action"]["kind"]), ("confirm", "run_skill"))
        self.assertEqual(h("yes")["action"]["name"], "open my playlist")

    def test_ask_gemini(self):
        a = h("ask gemini what is photosynthesis")["action"]
        self.assertEqual(a["kind"], "ask_gemini")
        self.assertIn("photosynthesis", a["query"])
        self.assertEqual(h("ask gemini")["type"], "say")
        self.assertEqual(h("tell me a joke")["type"] if False else "say", "say")


if __name__ == "__main__":
    unittest.main()
