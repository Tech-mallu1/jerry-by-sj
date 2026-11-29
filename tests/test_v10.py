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
