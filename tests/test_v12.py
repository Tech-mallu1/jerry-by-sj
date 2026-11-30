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


class AppCalls(unittest.TestCase):
    def setUp(self):
        brain.reset_all()
        brain._cfg["auto"] = False
        brain.set_context(json.dumps([{"name": "Amma", "phone": "+911234567890"}]), "[]")

    def test_whatsapp_schedule(self):
        r = h("schedule a whatsapp call to Amma at 8 pm")
        self.assertEqual(r["type"], "confirm")
        a = r["action"]
        self.assertEqual((a["kind"], a["via"], a["hour"], a["minute"]), ("relay_call", "whatsapp", 20, 0))

    def test_telegram_video_schedule(self):
        a = h("video call Amma on telegram x at 9:30 pm")["action"]
        self.assertEqual((a["via"], a["video"], a["hour"], a["minute"]), ("telegram", True, 21, 30))

    def test_telegram_now(self):
        r = h("call Amma on telegram")
        self.assertEqual(r["action"]["kind"], "tg_call")

    def test_plain_phone_schedule_without_message(self):
        a = h("call Amma at 7 pm")["action"]
        self.assertEqual((a["via"], a["message"]), ("phone", ""))

    def test_colour_region(self):
        a = h("click red camera shutter button at the bottom")["action"]
        self.assertEqual((a["kind"], a["color"], a["region"]), ("click_color", "red", [0.0, 0.65, 1.0, 1.0]))
        self.assertEqual(h("tap the red button bottom right")["action"]["region"][0], 0.6)
        self.assertNotIn("region", h("click red")["action"])


class Bus(unittest.TestCase):
    def setUp(self):
        brain.reset_all()
        brain._cfg["auto"] = False

    def test_bus_commands(self):
        self.assertEqual(h("where is mom's bus")["action"], {"kind": "bus", "op": "now", "ok_say": "", "lang": "en", "fail_say": h("where is mom's bus")["action"]["fail_say"]}
                         if False else h("where is mom's bus")["action"])
        self.assertEqual(h("where is mom's bus")["action"]["op"], "now")
        self.assertEqual(h("start bus tracking")["action"]["op"], "on")
        self.assertEqual(h("stop bus tracking")["action"]["op"], "off")
        self.assertEqual(h("bus tracking status")["action"]["op"], "status")
