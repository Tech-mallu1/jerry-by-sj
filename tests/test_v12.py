import json, unittest, brain, memory, cyber_tutor


def h(p):
    return json.loads(brain.handle(p))


class Tutor(unittest.TestCase):
    def setUp(self):
        memory.reset_for_tests()
        brain.reset_all()
        cyber_tutor._ctx.update(stage=0, quiz=None, qi=0, score=0, given=False)

    def test_lesson_and_quiz_pass(self):
        r = h("teach me cyber security")
        self.assertEqual(r["type"], "say")
        self.assertIn("Stage 1", r["say"])
        r = h("quiz me")
        self.assertIn("Question 1", r["say"])
        self.assertEqual(brain._S["wait"], "tutor_quiz")
        h("b")
        h("option b")
        r = h("a")
        self.assertIn("3 out of 3", r["say"])
        self.assertIsNone(brain._S["wait"])
        self.assertEqual(cyber_tutor._done(), [0])
        self.assertIn("stage 2", h("cyber progress")["say"].lower())
        self.assertIn("Stage 2", h("next cyber lesson")["say"])

    def test_fail_and_bad_answer(self):
        h("cyber lesson")
        h("quiz me")
        r = h("banana")
        self.assertIn("Say a, b or c", r["say"])
        h("a"); h("a")
        r = h("c")
        self.assertIn("Let's go over", r["say"])
        self.assertEqual(cyber_tutor._done(), [])

    def test_stop_quiz(self):
        h("cyber lesson"); h("quiz me")
        self.assertIn("stopped", h("stop quiz")["say"])
        self.assertIsNone(brain._S["wait"])

    def test_stage_number(self):
        self.assertIn("Stage 5", h("cyber stage 5")["say"])

    def test_all_stages_well_formed(self):
        for s in cyber_tutor.STAGES:
            self.assertEqual(len(s["quiz"]), 3)
            for q, o, a, w in s["quiz"]:
                self.assertEqual(len(o), 3)
                self.assertIn(a, (0, 1, 2))


class Ops(unittest.TestCase):
    def setUp(self):
        brain.reset_all()
        brain._cfg["auto"] = False
        brain.set_context(json.dumps([{"name": "Amma", "phone": "+911234567890"}]), "[]")

    def test_update_and_lock(self):
        self.assertEqual(h("check for updates")["action"]["kind"], "update_check")
        a = h("lock the phone")["action"]
        self.assertEqual((a["kind"], a["op"]), ("priv", "lock"))
        a = h("focus mode on")["action"]
        self.assertTrue(a["on"])
        self.assertEqual(h("root turn off wifi")["action"]["what"], "wifi")

    def test_reboot_needs_confirm(self):
        r = h("reboot the phone")
        self.assertEqual(r["type"], "confirm")
        r = h("yes")
        self.assertEqual(r["action"]["op"], "reboot")

    def test_relay_plan(self):
        r = h("call Amma at 7 pm and tell her happy birthday")
        if r["type"] == "confirm":
            self.assertEqual(r["action"]["kind"], "relay_call")
            self.assertEqual(r["action"]["hour"], 19)
            self.assertEqual(r["action"]["message"], "happy birthday")
            self.assertIn("recorded", r["say"])
        else:
            self.fail(r)
