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
