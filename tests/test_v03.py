import json, unittest, brain

APPS = [{"label": "WhatsApp", "pkg": "com.whatsapp"}, {"label": "Telegram X", "pkg": "org.thunderdog.challegram"},
        {"label": "YouTube", "pkg": "com.google.android.youtube"}]
CONTACTS = [{"name": "Anu Thomas", "phone": "+919999911111", "email": ""}]


def h(x):
    return json.loads(brain.handle(x))


class V03(unittest.TestCase):
    def setUp(self):
        brain.reset_all()
        brain.set_context(json.dumps(CONTACTS), json.dumps(APPS))
        brain.configure(json.dumps({"open_prompts": True}))

    def test_open_whatsapp_just_opens(self):
        r = h("open whatsapp")
        self.assertEqual(r["action"]["kind"], "open_app")
        self.assertIn("video call", r["action"]["ok_say"])

    def test_whatsapp_status(self):
        h("open whatsapp")
        self.assertEqual(h("status")["action"]["kind"], "click_any")

    def test_whatsapp_video_call(self):
        h("open whatsapp")
        self.assertEqual(h("video call")["type"], "say")
        r = h("anu")
        self.assertEqual((r["type"], r["action"]["kind"], r["action"]["video"]), ("confirm", "wa_call", True))

    def test_whatsapp_chat_flow(self):
        h("open whatsapp")
        h("chat")
        h("anu")
        self.assertEqual(h("hello")["action"]["kind"], "whatsapp")

    def test_other_command_after_open(self):
        h("open whatsapp")
        self.assertEqual(h("what is the weather")["type"], "weather")

    def test_autoscroll(self):
        a = h("scroll down slowly")["action"]
        self.assertEqual((a["kind"], a["speed"]), ("autoscroll", "slow"))
        self.assertEqual(h("faster")["action"]["speed"], "fast")
        self.assertEqual(h("scroll up")["action"]["dir"], "up")
        self.assertEqual(h("stop")["action"]["kind"], "autoscroll_stop")

    def test_play_youtube(self):
        a = h("play despacito on youtube")["action"]
        self.assertEqual((a["kind"], a["query"]), ("play_video", "despacito"))

    def test_play_icon(self):
        self.assertEqual((h("play")["type"], h("pause")["op"]), ("screen", "pause"))

    def test_open_camera(self):
        self.assertEqual(h("open camera")["action"]["cmd"], "open")

    def test_colors(self):
        self.assertEqual(h("what colour is this")["action"]["kind"], "colors")
        out = json.loads(brain.describe_colors(json.dumps({"grid": [[255, 0, 0]] * 4, "center": [250, 10, 10]}), "en"))
        self.assertEqual(out["center"], "red")

    def test_browse_highlight_flow(self):
        nodes = [{"t": "", "d": "Song A - 3 minutes - play video", "r": "", "c": True, "e": False, "b": [0, 300, 1080, 700]},
                 {"t": "", "d": "Song B - 4 minutes - play video", "r": "", "c": True, "e": False, "b": [0, 720, 1080, 1100]}]
        self.assertEqual(h("show me videos")["op"], "browse")
        r = json.loads(brain.handle_screen("browse", "", json.dumps(nodes), "YouTube"))
        self.assertEqual(r["action"]["kind"], "highlight")
        self.assertEqual(h("move down")["op"], "browse")
        r = json.loads(brain.handle_screen("browse", "", json.dumps(nodes), "YouTube"))
        self.assertEqual(r["action"]["b"], [0, 720, 1080, 1100])
        self.assertEqual(h("play")["action"]["kind"], "tap_rect")

    def test_browse_scrolls_when_empty(self):
        h("show me videos")
        r = json.loads(brain.handle_screen("browse", "", json.dumps([{"t": "x", "c": False}]), "YouTube"))
        self.assertEqual(r["action"]["then"], "browse")


if __name__ == "__main__":
    unittest.main()
