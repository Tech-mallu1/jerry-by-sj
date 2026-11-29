import json, unittest, brain

APPS = [{"label": "WhatsApp", "pkg": "com.whatsapp"}, {"label": "YouTube", "pkg": "com.google.android.youtube"}]


def h(x):
    return json.loads(brain.handle(x))


class V04(unittest.TestCase):
    def setUp(self):
        brain.reset_all()
        brain.configure(json.dumps({"name": "Sai"}))
        brain.set_context("[]", json.dumps(APPS))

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

