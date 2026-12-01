import json, unittest, brain, memory, skills200


def h(p):
    return json.loads(brain.handle(p))


class Pack2(unittest.TestCase):
    def setUp(self):
        memory.reset_for_tests()
        brain.reset_all()
        brain._cfg["auto"] = False

    def say(self, p):
        r = h(p)
        self.assertIn(r["type"], ("say",), r)
        return r["say"]

    def test_pure(self):
        self.assertEqual(skills200.psc_score(60, 30), 50.0)
        self.assertEqual(skills200.epoch_convert("unix", 0), "01 January 1970, 05:30:00 AM IST")
        self.assertIn("big endian value 258", skills200.endian("0102"))
        self.assertIn("match exactly", skills200.compare_hashes("AB", "ab"))
        self.assertEqual(skills200.calc("2 plus 3 times 4"), "14")
        self.assertEqual(skills200.calc("255 to hex"), "0xff")
        self.assertIn("256 addresses", skills200.subnet("192.168.1.0/24"))
        self.assertLessEqual(len(skills200.connection_note("Acme")), 280)
        self.assertIn("bond", skills200.jd_flags("3 year bond and night shift"))
        self.assertEqual(skills200.ctc_to_inhand(6), round((600000 - 28800 - 2500) / 12))

    def test_routes(self):
        self.assertIn("mmssms", self.say("where is android sms artifact path"))
        self.assertIn("UserAssist", self.say("registry forensic artifacts"))
        self.assertIn("0xff", self.say("calculate 255 to hex"))
        self.assertIn("40", self.say("what is 6 lpa ctc in hand"))
        self.assertIn("Watch out", self.say("check this job description: 2 year bond, rotational shifts"))
        self.assertIn("50", self.say("psc score 60 right 30 wrong"))
        self.assertIn("Kerberoasting", self.say("explain kerberoasting"))
        self.assertIn("Header", self.say("jwt decode eyJhbGciOiJub25lIn0.eyJzdWIiOiIxIn0."))

    def test_followup_quota(self):
        self.assertIn("follow up with Acme", self.say("follow up with Acme in 7 days"))
        self.assertIn("1 of 10", self.say("log 1 application"))
        self.assertIn("No follow ups", self.say("follow ups due"))

    def test_action(self):
        r = h("chain of custody form case 12")
        self.assertEqual(r["action"]["kind"], "save_note")
        r = h("route to exam centre Kazhakoottam")
        self.assertEqual(r["action"]["kind"], "open_url")
        r = h("start pomodoro 25")
        self.assertEqual(r["action"]["kind"], "timer")

    def test_drill(self):
        r = h("quiz me on it act")
        self.assertIn("identity theft", r["say"])
        self.assertEqual(h("66c")["say"].split()[0] != "", True)


class Market(unittest.TestCase):
    def test_marketplace(self):
        memory.reset_for_tests(); brain.reset_all(); brain._cfg["auto"] = False
        r = json.loads(brain.handle("open facebook marketplace"))
        self.assertEqual(r["action"]["package"], "com.facebook.lite")
        self.assertEqual(r["chain"], ["click marketplace"])


class Assign(unittest.TestCase):
    def test_flow(self):
        memory.reset_for_tests(); brain.reset_all(); brain._cfg["auto"] = False
        self.assertIn("DVWA", json.loads(brain.handle("help with module 6 assignment"))["say"])
        self.assertIn("Fix noted", json.loads(brain.handle("log finding: reflected XSS on search page"))["say"])
        r = json.loads(brain.handle("write my report"))
        self.assertEqual(r["action"]["kind"], "save_note")
        self.assertIn("reflected XSS", r["action"]["text"])
