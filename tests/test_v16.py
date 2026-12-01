import datetime, json, unittest, brain, memory, phonetools


def h(p):
    return json.loads(brain.handle(p))


class Tools(unittest.TestCase):
    def setUp(self):
        memory.reset_for_tests(); brain.reset_all(); brain._cfg["auto"] = False

    def test_ranges(self):
        d = datetime.date(2026, 12, 1)
        a, b, l = phonetools.date_range("photos from yesterday", d)
        self.assertEqual(datetime.datetime.fromtimestamp(a / 1000).date(), datetime.date(2026, 11, 30))
        self.assertEqual(l, "yesterday")
        a, b, l = phonetools.date_range("videos from november", d)
        self.assertEqual((datetime.datetime.fromtimestamp(a / 1000).date(), datetime.datetime.fromtimestamp(b / 1000).date()),
                         (datetime.date(2026, 11, 1), datetime.date(2026, 11, 30)))
        self.assertIsNone(phonetools.date_range("show my photos", d))

    def test_speed_and_location(self):
        self.assertEqual(h("check my internet speed")["action"]["kind"], "speedtest")
        self.assertEqual(h("what is my location")["action"]["kind"], "location")

    def test_gallery(self):
        a = h("show me photos of yesterday")["action"]
        self.assertEqual((a["kind"], a["media"], a["op"]), ("gallery", "image", "show"))
        self.assertGreater(a["from"], 0)
        a = h("play my last video")["action"]
        self.assertEqual((a["media"], a["limit"], a["op"]), ("video", 1, "play"))
        self.assertEqual(h("show my screenshots")["action"]["bucket"], "Screenshots")

    def test_faces_refused(self):
        self.assertIn("can't recognise faces", h("show me photos of me")["say"])

    def test_not_stolen(self):
        r = h("take a photo")
        self.assertNotEqual(r.get("action", {}).get("kind"), "gallery")
