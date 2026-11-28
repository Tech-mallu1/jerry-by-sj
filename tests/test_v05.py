import json, unittest, brain

APPS = [{"label": "Meow Ultimate", "pkg": "com.techmallu.meow"}, {"label": "YouTube", "pkg": "com.google.android.youtube"}]


def h(x):
    return json.loads(brain.handle(x))


def card(label, b, v=True):
    return {"t": "", "d": label, "lb": label, "c": True, "b": b, "v": v}


class V05(unittest.TestCase):
    def setUp(self):
        brain.reset_all()
        brain.configure(json.dumps({"name": "Sai"}))
        brain.set_context("[]", json.dumps(APPS))
        brain.set_skills("[]")

    def test_cards_all_found(self):
        nodes = [card("A video 10 minutes, 3 seconds - Go to channel", [0, 300, 1080, 900]),
                 card("B video 4 minutes, 1 second - Go to channel", [0, 1000, 1080, 1600])]
        h("show me videos")
        r1 = json.loads(brain.handle_screen("browse", "", json.dumps(nodes), "YouTube", "feed"))
        self.assertEqual(r1["action"]["kind"], "highlight")
        h("move down")
        r2 = json.loads(brain.handle_screen("browse", "", json.dumps(nodes), "YouTube", "feed"))
        self.assertEqual(r2["action"]["kind"], "highlight")
        self.assertNotEqual(r1["action"].get("b"), r2["action"].get("b"))

    def test_shorts_goes_back(self):
        h("show me videos")
        r = json.loads(brain.handle_screen("browse", "", "[]", "YouTube", "shorts"))
        self.assertEqual(r["action"]["kind"], "back")
        self.assertEqual(r["action"]["then"], "browse")

    def test_meow_is_youtube(self):
        self.assertEqual(brain._app_key("com.techmallu.meow"), "youtube")

    def test_play_on_meow(self):
        r = h("play despacito on meow ultimate")
        self.assertEqual(r["type"], "execute")
        self.assertEqual(r["action"]["kind"], "play_video")
        self.assertEqual(r["action"]["pkg"], "com.techmallu.meow")

    def test_no_gemini(self):
        self.assertNotIn("emini", h("ask gemini what is rain").get("say", ""))
