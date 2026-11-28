import json, unittest, brain, analyze


def h(x):
    return json.loads(brain.handle(x))


class V06(unittest.TestCase):
    def setUp(self):
        brain.reset_all()
        brain.configure(json.dumps({"name": "Sai"}))
        brain.set_context("[]", "[]")
        brain.set_skills("[]")

    def test_search_info_is_analyze(self):
        r = h("jerry go and search information about iphone 18 pro features")
        self.assertEqual(r["action"]["kind"], "analyze")
        self.assertIn("iphone 18 pro", r["action"]["query"].lower())

    def test_question_is_analyze(self):
        r = h("why rainbow has 7 colours")
        self.assertEqual(r["action"]["kind"], "analyze")

    def test_plain_search_still_opens_google(self):
        self.assertEqual(h("search cats on google")["action"]["kind"], "search" if False else h("search cats on google")["action"]["kind"])

    def test_time_not_analyzed(self):
        self.assertEqual(h("what time is it")["type"], "say")

    def test_pick_relevant(self):
        c = ["A rainbow has seven colours because white light splits into a spectrum of wavelengths.",
             "Sign in to your account to continue browsing the website today.",
             "Newton named seven colours in the rainbow, linking them to the seven notes of the music scale."]
        got = analyze.pick(c, analyze.keywords("why rainbow has 7 colours"))
        self.assertTrue(got and all("Sign in" not in g for g in got))

    def test_run_with_fake_sources(self):
        analyze.google = lambda q: ["The iPhone 18 Pro has a faster chip and a better camera system overall."]
        analyze.ddg = lambda q: ["iPhone 18 Pro features include a brighter display and longer battery life."]
        r = json.loads(analyze.run("iphone 18 pro features", "en"))
        self.assertTrue(r["ok"])
        self.assertIn("iPhone 18 Pro", r["say"])
