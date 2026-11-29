import json, os, tempfile, unittest, brain, memory, mind

APPS = [{"label": "Instagram", "pkg": "com.instagram.android"}, {"label": "YouTube", "pkg": "com.google.android.youtube"}]
CONTACTS = [{"name": "Sam", "phone": "+911234567890", "email": "sam@x.com"}]


def h(x):
    return json.loads(brain.handle(x))


class V08(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.store = os.path.join(self.dir, "brain.json")
        brain.reset_all()
        brain.configure(json.dumps({"name": "Sai", "auto": True, "confirm_screen": False, "store": self.store}))
        brain.set_context(json.dumps(CONTACTS), json.dumps(APPS))
        memory.init(self.store)

    def test_curiosity_then_learns_phrase(self):
        r = h("fire up the tube")
        self.assertEqual(r["type"], "say")
        self.assertIn("What should I do", r["say"])
        r2 = h("open youtube")
        self.assertEqual(r2["type"], "execute")
        r3 = h("fire up the tube")
        self.assertEqual(r3["type"], "execute")
        self.assertEqual(r3["action"]["package"], "com.google.android.youtube")

    def test_curiosity_can_be_declined(self):
        h("blah blah thing")
        r = h("never mind")
        self.assertIn("cancel", r["say"].lower())
        self.assertEqual(h("blah blah thing")["type"], "say")

    def test_learned_survives_restart(self):
        h("fire up the tube"); h("open youtube")
        memory.init(self.store)
        brain.reset_all()
        brain.set_context(json.dumps(CONTACTS), json.dumps(APPS))
        self.assertEqual(h("fire up the tube")["type"], "execute")

    def test_forget_phrase(self):
        h("fire up the tube"); h("open youtube")
        self.assertIn("Forgotten", h("forget fire up the tube")["say"])
        self.assertEqual(h("fire up the tube")["type"], "say")

    def test_heal_renamed_button(self):
        nodes = [{"t": "", "d": "Reels tab", "c": True}, {"t": "Home", "c": True}, {"t": "", "d": "Profile", "c": True}]
        self.assertEqual(memory.heal("instagram", ["Reels"], nodes), "Reels tab")
        self.assertEqual(memory.heal("instagram", ["Zebra"], nodes), "")
        memory.learn_alias("instagram", "Reels", "Reels tab")
        a = h("open reels in instagram")["action"]
        click = [s for s in a["steps"] if s["op"] == "click"][0]
        self.assertEqual(click["labels"][0], "Reels tab")

    def test_links_choose_chat_app(self):
        memory.link("contact:sam", "app:telegram")
        r = h("message sam saying hello there")
        self.assertEqual(r["action"]["kind"], "telegram")

    def test_media_description(self):
        nodes = [{"m": "video", "b": [0, 200, 1080, 800]}, {"m": "image", "b": [0, 900, 400, 1500]}]
        out = json.loads(brain.handle_screen("media", "", json.dumps(nodes), "Instagram", "", "com.instagram.android"))
        self.assertIn("1 video", out["say"])
        self.assertIn("1 picture", out["say"])

    def test_learned_summary(self):
        self.assertIn("learned", h("what have you learned")["say"])

    def test_heal_json(self):
        nodes = [{"t": "", "d": "Reels tab", "c": True}]
        self.assertEqual(memory.heal_json("instagram", json.dumps(["Reels"]), json.dumps(nodes)), "Reels tab")
