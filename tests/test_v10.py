import unittest, brain


class AirHand(unittest.TestCase):
    def setUp(self):
        brain.reset_all()

    def test_on(self):
        for p in ["air hand mode", "start air hand mode", "Air Hand Mode on"]:
            r = brain.handle_json(p) if hasattr(brain, "handle_json") else __import__("json").loads(brain.handle(p))
            self.assertEqual(r["action"]["kind"], "airhand", p)
            self.assertTrue(r["action"]["on"])

    def test_off(self):
        import json
        r = json.loads(brain.handle("stop air hand mode"))
        self.assertEqual(r["action"]["kind"], "airhand")
        self.assertFalse(r["action"]["on"])


if __name__ == "__main__":
    unittest.main()


class ClickByPlace(unittest.TestCase):
    def setUp(self):
        brain.reset_all()

    def act(self, p):
        import json
        return json.loads(brain.handle(p)).get("action", {})

    def test_corners(self):
        a = self.act("click top right corner")
        self.assertEqual((a["kind"], a["x"], a["y"]), ("tap_at", 0.94, 0.08))
        a = self.act("tap bottom left corner")
        self.assertEqual((a["x"], a["y"]), (0.06, 0.90))
        self.assertEqual(self.act("click top left")["x"], 0.06)
        self.assertEqual(self.act("click bottom right corner")["x"], 0.94)
        self.assertEqual(self.act("click the center")["x"], 0.5)

    def test_colours(self):
        for p, c in [("click red", "red"), ("tap the blue button", "blue"), ("click on green colour", "green")]:
            a = self.act(p)
            self.assertEqual((a["kind"], a["color"]), ("click_color", c), p)

    def test_not_confused(self):
        self.assertNotEqual(self.act("click the left button").get("kind"), "tap_at")


class Human(unittest.TestCase):
    def setUp(self):
        import json
        brain.reset_all()
        brain.set_context("[]", json.dumps([{"label": "YouTube", "pkg": "com.google.android.youtube"}]))

    def say(self, p):
        import json
        return json.loads(brain.handle(p))

    def test_small_talk(self):
        for p in ["how are you", "thank you", "good morning", "tell me a joke", "who are you", "good night", "flip a coin"]:
            r = self.say(p)
            self.assertEqual(r["type"], "say", p)
            self.assertTrue(len(r["say"]) > 3, p)

    def test_malayalam_small_talk(self):
        self.assertEqual(self.say("നന്ദി")["type"], "say")

    def test_varied(self):
        seen = {self.say("thanks")["say"] for _ in range(30)}
        self.assertGreater(len(seen), 1)

    def test_offer_yes_and_no(self):
        r = self.say("i'm bored")
        self.assertIn("Want me to open", r["say"])
        r = self.say("yes")
        self.assertEqual(r["type"], "execute")
        self.say("i'm bored")
        self.assertEqual(self.say("no")["type"], "say")

    def test_opener_only_before_actions(self):
        outs = [self.say("click red") for _ in range(30)]
        self.assertTrue(all(o["type"] in ("execute", "confirm", "screen") for o in outs))
        self.assertTrue(any(o["say"] for o in outs))      # sometimes says "Sure."
        self.assertTrue(any(not o["say"] for o in outs))

    def test_commands_still_work(self):
        self.assertEqual(self.say("what is the time")["type"], "say")


class Dataset(unittest.TestCase):
    def setUp(self):
        brain.reset_all()

    def say(self, p):
        import json
        return json.loads(brain.handle(p))

    def test_pairs(self):
        for p in ["are you a robot", "cheer me up", "motivate me", "i'm hungry", "i'm stressed out", "tell me a riddle",
                  "tell me a fun fact", "roast me", "do you have feelings", "i feel lazy", "give me a compliment"]:
            r = self.say(p)
            self.assertEqual(r["type"], "say", p)
            self.assertNotIn("don't know", r["say"], p)

    def test_no_action_tags(self):
        import chat_data
        for v in chat_data.PAIRS.values():
            for o in v:
                self.assertNotIn("[ACTION", o)
                self.assertNotIn("`", o)

    def test_honest(self):
        import chat_data
        self.assertNotIn("do you need internet", chat_data.PAIRS)
        self.assertNotIn("are you spying on me", chat_data.PAIRS)
