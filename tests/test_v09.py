import json, os, tempfile, unittest, brain, memory, mind

APPS = [{"label": "YouTube", "pkg": "com.google.android.youtube"}, {"label": "Chrome", "pkg": "com.android.chrome"},
        {"label": "JioHotstar", "pkg": "in.startv.hotstar"}, {"label": "Meow Browser", "pkg": "com.techmallu.meowbrowser"},
        {"label": "Camera", "pkg": "com.android.camera"}]


def h(x):
    return json.loads(brain.handle(x))


class V09(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.store = os.path.join(self.dir, "b.json")
        brain.reset_all()
        brain.configure(json.dumps({"name": "Sai", "auto": True, "confirm_screen": False, "store": self.store}))
        brain.set_context("[]", json.dumps(APPS))
        memory.init(self.store)
        memory.set_state("", False, 100)

    # ---- Mi Camera
    def test_mi_camera_commands(self):
        cases = {"take a photo": "photo", "take a selfie": "selfie", "switch camera": "switch",
                 "start recording": "video_start", "stop recording": "video_stop", "open camera": "open"}
        for phrase, cmd in cases.items():
            brain.reset()
            a = h(phrase)["action"]
            self.assertEqual((a["kind"], a["cmd"]), ("micam", cmd), phrase)

    def test_mi_camera_modes(self):
        a = h("slow motion")["action"]
        self.assertEqual((a["cmd"], a["mode"], a["shoot"]), ("mode", "Slow motion", False))
        a = h("record slow motion")["action"]
        self.assertTrue(a["shoot"])
        a = h("take a portrait photo")["action"]
        self.assertEqual((a["mode"], a["shoot"]), ("Portrait", True))
        self.assertEqual(h("time lapse")["action"]["mode"], "Time-lapse")
        self.assertEqual(h("zoom 2x")["action"]["zoom"], "2")
        self.assertEqual(h("wide angle")["action"]["zoom"], "0.6")

    # ---- professional email
    def test_email_format_greeting(self):
        out = brain.format_email("good morning sir i will send the report by evening", "", "Sai")
        self.assertEqual(out.split("\n")[0], "Good morning Sir,")
        self.assertEqual(out.split("\n")[1], "")
        self.assertIn("I will send the report by evening.", out)
        self.assertTrue(out.endswith("Best regards,\nSai"))

    def test_email_format_no_greeting(self):
        out = brain.format_email("please share the invoice", "Raju", "Sai")
        self.assertTrue(out.startswith("Hello Raju,\n\nPlease share the invoice."))

    # ---- downloads
    def test_downloads_in_apps(self):
        for app in ("youtube", "chrome", "jio hotstar", "meow ultimate"):
            brain.reset()
            r = h("open downloads in %s" % app)
            clicks = [s for s in r["action"]["steps"] if s["op"] == "click"]
            self.assertTrue(any("Downloads" in c["labels"] for c in clicks), app)

    def test_downloads_direct_first(self):
        r = h("open downloads in youtube")["action"]["steps"]
        first_click = [s for s in r if s["op"] == "click"][0]
        self.assertTrue(first_click.get("done_on_success"))

    def test_bare_downloads_uses_current_app(self):
        r = h("open downloads")
        self.assertEqual((r["type"], r["op"]), ("screen", "tab"))
        out = json.loads(brain.handle_screen("tab", "downloads", "[]", "Meow Browser", "", "com.techmallu.meowbrowser"))
        self.assertEqual(out["action"]["kind"], "plan")

    def test_meow_browser_is_not_meow_ultimate(self):
        self.assertEqual(mind.key_for_pkg("com.techmallu.meowbrowser", "Meow Browser"), "browser")
        self.assertEqual(mind.key_for_pkg("com.techmallu.meow", "Meow Ultimate"), "youtube")

    # ---- learned skills with rules
    def _skill(self, **rules):
        d = {"name": "evening wind down", "phrases": ["wind down"], "commands": ["turn on torch", "open youtube"],
             "rules": rules}
        self.assertEqual(memory.skill_save_json(json.dumps(d)), "ok")

    def test_skill_runs_commands_with_chain(self):
        self._skill()
        r = h("wind down")
        self.assertEqual(r["type"], "execute")
        self.assertEqual(r["chain"], ["open youtube"])

    def test_skill_rule_app(self):
        self._skill(apps=["youtube"])
        self.assertIn("only works in youtube", h("wind down")["say"])
        memory.set_state("youtube", False, 100)
        self.assertEqual(h("wind down")["type"], "execute")

    def test_skill_rule_media_and_battery(self):
        self._skill(media="playing")
        self.assertIn("media is playing", h("wind down")["say"])
        memory.set_state("", True, 100)
        self.assertEqual(h("wind down")["type"], "execute")
        self._skill(battery_below=20)
        self.assertIn("battery", h("wind down")["say"])
        memory.set_state("", False, 10)
        self.assertEqual(h("wind down")["type"], "execute")

    def test_skill_rule_time_window(self):
        sk = {"rules": {"from": "22:00", "to": "06:00"}}
        class T:  # a fake struct_time
            tm_hour, tm_min, tm_wday = 23, 30, 2
        self.assertTrue(memory.check_rules(sk, T)[0])
        T.tm_hour = 12
        self.assertFalse(memory.check_rules(sk, T)[0])

    def test_skill_validation(self):
        self.assertIn("name", memory.skill_save_json(json.dumps({"phrases": ["a"], "commands": ["b"]})))
        self.assertIn("phrase", memory.skill_save_json(json.dumps({"name": "x", "commands": ["b"]})))
        self.assertIn("command", memory.skill_save_json(json.dumps({"name": "x", "phrases": ["a"]})))

    def test_skill_edit_and_delete(self):
        self._skill()
        d = json.loads(memory.skills_json())[0]
        d["name"] = "night routine"
        memory.skill_save_json(json.dumps(d), old_name="evening wind down")
        names = [s["name"] for s in json.loads(memory.skills_json())]
        self.assertEqual(names, ["night routine"])
        self.assertTrue(memory.skill_delete("night routine"))
        self.assertEqual(json.loads(memory.skills_json()), [])

    # ---- card file
    def test_card_round_trip(self):
        self._skill(apps=["youtube"])
        memory.learn_alias("instagram", "Reels", "Reels tab")
        card = memory.export_card()
        self.assertEqual(json.loads(card)["format"], "jerry-card")
        memory.init(os.path.join(self.dir, "other.json"))
        self.assertEqual(json.loads(memory.skills_json()), [])
        self.assertIn("Loaded 1", memory.import_card(card))
        self.assertEqual(json.loads(memory.skills_json())[0]["rules"], {"apps": ["youtube"]})
        self.assertEqual(memory.aliases("instagram", ["Reels"]), ["Reels tab"])

    def test_card_rejects_other_files(self):
        self.assertIn("not a Jerry card", memory.import_card("{}"))
        self.assertIn("not a Jerry card", memory.import_card("garbage"))

    def test_curiosity_creates_skill(self):
        h("fire up the tube"); h("open youtube")
        sk = json.loads(memory.skills_json())
        self.assertEqual(sk[0]["commands"], ["open youtube"])
