import json, unittest, brain


def h(x):
    return json.loads(brain.handle(x))


class V02(unittest.TestCase):
    def setUp(self):
        brain.reset_all()
        brain.set_context("[]", json.dumps([{"label": "Instagram", "pkg": "com.instagram.android"}]))

    def test_alarm_flow(self):
        r = h("set alarm for 6 30 am")
        self.assertEqual(r["type"], "confirm")
        r = h("yes")
        self.assertEqual((r["action"]["kind"], r["action"]["hour"], r["action"]["minute"]), ("alarm", 6, 30))

    def test_alarm_asks_time(self):
        self.assertEqual(h("set an alarm")["type"], "say")
        self.assertEqual(h("7 pm")["action"]["hour"], 19)

    def test_timer(self):
        self.assertEqual(h("timer for 10 minutes")["action"]["seconds"], 600)

    def test_install_fuzzy(self):
        self.assertEqual(h("install instageam")["action"]["package"], "com.instagram.android")

    def test_install_not_whatsapp(self):
        self.assertEqual(h("install whatsapp")["action"]["kind"], "install")

    def test_search(self):
        a = h("search google for best phones")["action"]
        self.assertEqual((a["kind"], a["query"]), ("web_search", "best phones"))

    def test_toggles(self):
        self.assertEqual(h("turn on torch")["type"], "execute")
        self.assertEqual(h("turn off wifi")["type"], "confirm")

    def test_camera(self):
        self.assertEqual((h("take a photo")["action"]["kind"], h("take a photo")["action"]["cmd"]), ("micam", "photo"))
        self.assertEqual(h("stop recording")["action"]["cmd"], "video_stop")

    def test_typing_mode(self):
        h("start typing")
        self.assertEqual(h("how are you")["action"]["text"], "how are you")
        self.assertEqual(h("stop typing")["type"], "say")

    def test_alarm_list(self):
        self.assertEqual(h("show my alarms")["action"]["kind"], "alarm_list")


if __name__ == "__main__":
    unittest.main()
