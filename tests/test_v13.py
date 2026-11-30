import json, unittest, brain, memory, skills100


def h(p):
    return json.loads(brain.handle(p))


class Pack(unittest.TestCase):
    def setUp(self):
        memory.reset_for_tests()
        brain.reset_all()
        brain._cfg["auto"] = False

    def say(self, p):
        r = h(p)
        self.assertEqual(r["type"], "say", r)
        return r["say"]

    def test_lookups(self):
        self.assertIn("failed logon", self.say("what is event id 4625"))
        self.assertIn("Remote Desktop", self.say("port 3389"))
        self.assertIn("T1566".upper(), self.say("mitre T1566"))
        self.assertIn("PDF", self.say("magic bytes for pdf"))
        self.assertIn("tcp.flags.syn", self.say("wireshark filter for syn"))
        self.assertIn("nmap -sS", self.say("give me an nmap command for stealth scan of 10.0.0.5"))
        self.assertIn("\\b(?:\\d{1,3}", self.say("regex for ip"))

    def test_hash_encode(self):
        self.assertIn("5d41402abc4b2a76b9719d911017c592", self.say("md5 of hello"))
        self.assertEqual(self.say("base64 encode hello"), "aGVsbG8=")
        self.assertEqual(self.say("base64 decode aGVsbG8="), "hello")
        self.assertEqual(self.say("defang http://evil.com"), "hxxp://evil[.]com")
        self.assertIn("screen", self.say("generate a password 20"))

    def test_cvss(self):
        self.assertEqual(skills100.cvss_score("AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"), 9.8)
        self.assertEqual(skills100.cvss_score("AV:N/AC:L/PR:N/UI:R/S:C/C:L/I:L/A:N"), 6.1)
        self.assertIn("9.8", self.say("cvss AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"))

    def test_triage_and_scam(self):
        self.assertIn("raw IP", self.say("check this url http://192.168.1.5/login"))
        self.assertIn("punycode", skills100.url_triage("http://xn--pple-43d.com"))
        self.assertIn("red flag", self.say("is this job offer a scam: pay registration fee and contact on whatsapp only"))

    def test_drill(self):
        r = h("quiz me on windows events")
        self.assertIn("failed logon", r["say"])
        self.assertEqual(brain._S["wait"], "drill")
        r = h("four six two five")
        self.assertIn("Correct", r["say"])
        h("stop")
        self.assertIsNone(brain._S["wait"])

    def test_mock_interview_wait(self):
        h("mock interview for soc")
        r = h("i would check the headers and the sender and open the link in a sandbox")
        self.assertIn("Correct", r["say"])

    def test_pipeline(self):
        self.assertIn("Tracked", self.say("applied to Acme for SOC Analyst"))
        self.assertIn("1 applied", self.say("job pipeline"))
        self.assertIn("assessment", self.say("move acme to assessment"))
        self.assertIn("Saved", self.say("save this job: Cyber analyst at Foo"))
        self.assertIn("Cover", "Cover") 
        self.assertIn("Dear Hiring Manager at Foo", self.say("write a cover letter for SOC Analyst at Foo"))

    def test_fresh_dedupe(self):
        items = [{"title": "Kerala PSC Scientific Officer forensic notification", "url": "u", "src": "x"},
                 {"title": "Senior Security Manager", "url": "u2", "src": "x"},
                 {"title": "Cake recipe", "url": "u3", "src": "x"}]
        first = skills100.fresh(items)
        self.assertEqual(len(first), 1)
        self.assertEqual(skills100.fresh(items), [])
        self.assertIn("Kerala PSC", skills100.digest())

    def test_device_actions(self):
        self.assertEqual(h("camera privacy")["action"]["op"], "camera")
        self.assertEqual(h("clear the clipboard")["action"]["op"], "clip_clear")
        self.assertEqual(h("jerry health check")["action"]["kind"], "health")
