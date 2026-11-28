import json, unittest, brain, mind

APPS = [{"label": "YouTube", "pkg": "com.google.android.youtube"},
        {"label": "Instagram", "pkg": "com.instagram.android"},
        {"label": "Telegram X", "pkg": "org.thunderdog.challegram"},
        {"label": "Chrome", "pkg": "com.android.chrome"},
        {"label": "JioHotstar", "pkg": "in.startv.hotstar"},
        {"label": "X", "pkg": "com.twitter.android"},
        {"label": "Play Store", "pkg": "com.android.vending"},
        {"label": "Phone", "pkg": "com.google.android.dialer"},
        {"label": "Meow Ultimate", "pkg": "com.techmallu.meow"}]


def h(x):
    return json.loads(brain.handle(x))


def scr(op, target, nodes, label, pkg, ctx=""):
    return json.loads(brain.handle_screen(op, target, json.dumps(nodes), label, ctx, pkg))


class V07(unittest.TestCase):
    def setUp(self):
        brain.reset_all()
        brain.configure(json.dumps({"name": "Sai", "auto": True, "confirm_screen": False}))
        brain.set_context("[]", json.dumps(APPS))

    def test_no_learning_or_analyze(self):
        r = h("learning mode")
        self.assertNotIn("learn", json.dumps(r).lower())
        self.assertNotEqual(h("why rainbow has 7 colours").get("action", {}).get("kind"), "analyze")

    def test_search_in_instagram_plan(self):
        r = h("search travel reels in instagram")
        a = r["action"]
        self.assertEqual(a["kind"], "plan")
        ops = [s["op"] for s in a["steps"]]
        self.assertEqual(ops[0], "open")
        self.assertIn("type", ops)
        self.assertEqual(a["steps"][0]["pkg"], "com.instagram.android")

    def test_tab_in_app(self):
        a = h("open reels in instagram")["action"]
        self.assertEqual(a["kind"], "plan")
        clicks = [s for s in a["steps"] if s["op"] == "click"]
        self.assertIn("Reels", clicks[0]["labels"])

    def test_menu_tab_chrome_incognito(self):
        a = h("open incognito in chrome")["action"]
        clicks = [s for s in a["steps"] if s["op"] == "click"]
        self.assertEqual(len(clicks), 2)
        self.assertIn("New Incognito tab", clicks[1]["labels"])

    def test_website(self):
        a = h("open example.com")["action"]
        self.assertEqual(a["steps"][0]["op"], "url")
        self.assertEqual(a["steps"][0]["pkg"], "com.android.chrome")

    def test_bare_tab_goes_to_screen(self):
        r = h("go to shorts")
        self.assertEqual(r["type"], "screen")
        self.assertEqual(r["op"], "tab")
        out = scr("tab", "shorts", [], "YouTube", "com.google.android.youtube")
        self.assertEqual(out["action"]["kind"], "plan")

    def test_app_labels_for_like(self):
        nodes = [{"t": "", "d": "Like this video", "c": True, "b": [0, 0, 100, 100]},
                 {"t": "", "d": "Dislike this video", "c": True, "b": [100, 0, 200, 100]}]
        h("like this video")
        r = scr("like", "", nodes, "YouTube", "com.google.android.youtube")
        self.assertEqual(r["action"]["kind"], "ui_click")
        self.assertIn("Like this video", r["action"]["label"])

    def test_new_ops(self):
        for phrase, op in (("repost this", "repost"), ("save this", "save"), ("comment", "comment")):
            brain.reset()
            r = h(phrase)
            self.assertEqual((r["type"], r.get("op")), ("screen", op), phrase)

    def test_where_am_i(self):
        r = h("where am i")
        self.assertEqual(r["op"], "where")
        out = scr("where", "", [], "Instagram", "com.instagram.android")
        self.assertIn("Instagram", out["say"])

    def test_auto_mode_toggle_no_confirm(self):
        r = h("turn on wifi")
        self.assertEqual(r["type"], "execute")

    def test_messages_still_confirm(self):
        r = h("send telegram message to sam hello there")
        self.assertIn(r["type"], ("confirm", "say"))
        self.assertNotEqual(r["type"], "execute")

    def test_hotstar_names(self):
        self.assertEqual(mind.find_app("search kalki in jio hotstar")[0], "hotstar")
        self.assertEqual(mind.find_app("open feed on x")[0], "x")
        self.assertEqual(mind.find_app("message on telegram x")[0], "telegramx")

    def test_profiles_cover_apps(self):
        for k in ("youtube", "whatsapp", "telegramx", "chrome", "google", "gmail", "camera", "hotstar",
                  "playstore", "phone", "linkedin", "instagram", "fblite", "x"):
            self.assertIn(k, mind.PROFILES)

    def test_play_on_hotstar(self):
        a = h("play kalki on jio hotstar")["action"]
        self.assertEqual(a["kind"], "plan")
        self.assertIn("first_result", [s["op"] for s in a["steps"]])

    def test_play_on_meow_still_video(self):
        self.assertEqual(h("play despacito on meow ultimate")["action"]["kind"], "play_video")
