import json, unittest, brain, career


def h(p):
    return json.loads(brain.handle(p))


class Career(unittest.TestCase):
    def setUp(self):
        brain.reset_all()

    def act(self, p):
        return h(p)["action"]

    def test_resume(self):
        a = self.act("add skill burp suite")
        self.assertEqual((a["kind"], a["op"], a["value"]), ("resume", "add_skill", "Burp Suite"))
        self.assertEqual(self.act("remove skill excel")["op"], "remove_skill")
        a = self.act("update resume summary Forensics graduate looking for SOC roles")
        self.assertEqual((a["op"], a["value"]), ("summary", "Forensics graduate looking for SOC roles"))
        self.assertEqual(self.act("update my resume title to security analyst")["value"], "Security Analyst")
        for p in ["export resume", "generate resume pdf", "export resume PDF"]:
            self.assertEqual(self.act(p)["op"], "export", p)
        self.assertEqual(self.act("read my resume")["op"], "read")

    def test_jobs(self):
        a = self.act("search linkedin jobs")
        self.assertEqual(a["kind"], "open_url")
        self.assertIn("linkedin.com/jobs/search", a["url"])
        self.assertIn("f_E=1%2C2", a["url"])
        a = self.act("search naukri jobs for soc analyst")
        self.assertEqual(a["url"], "https://www.naukri.com/soc-analyst-jobs?experience=0")
        a = self.act("search naukri")
        self.assertIn("naukri.com", a["url"])
        r = h("filter jobs")
        self.assertEqual((r["type"], r["op"]), ("screen", "jobs"))

    def test_news(self):
        self.assertEqual(self.act("latest tech news")["feed"], "tech")
        self.assertEqual(self.act("cybersecurity news")["feed"], "cyber")
        self.assertEqual(self.act("give me digital forensics news")["feed"], "forensics")
        a = self.act("open linkedin cyber facts")
        self.assertEqual(a["feed"], "cyber")
        self.assertIn("linkedin.com/feed/hashtag/cybersecurity", a["open"])
        a = self.act("forensic facts")
        self.assertIn("digitalforensics", a["open"])

    def test_job_filter(self):
        nodes = [{"t": t} for t in [
            "Cyber Security Analyst", "Acme Pvt Ltd", "0-2 Yrs", "Kochi (Hybrid)",
            "Senior SOC Manager", "Big Corp", "8-12 Yrs",
            "VAPT Engineer", "Foo Labs", "5-10 Yrs", "Remote",
            "Digital Forensics Intern", "NFSU", "Fresher", "Remote",
            "Marketing Executive", "Bar Ltd", "1-3 Yrs"]]
        jobs = career.analyze_jobs(nodes)
        titles = [j[0] for j in jobs]
        self.assertIn("Cyber Security Analyst", titles)
        self.assertIn("Digital Forensics Intern", titles)
        self.assertNotIn("Senior SOC Manager", titles)
        self.assertNotIn("VAPT Engineer", titles)
        self.assertNotIn("Marketing Executive", titles)
        r = json.loads(brain.handle_screen("jobs", "", json.dumps(nodes), "LinkedIn", "", "com.linkedin.android"))
        self.assertEqual(r["type"], "say")
        self.assertIn("Found", r["say"])
        r = json.loads(brain.handle_screen("jobs", "", "[]", "LinkedIn", "", "com.linkedin.android"))
        self.assertIn("can't see", r["say"])

    def test_not_stolen(self):
        self.assertEqual(h("what is the time")["type"], "say")
        self.assertNotEqual(h("open linkedin").get("action", {}).get("kind"), "open_url")
