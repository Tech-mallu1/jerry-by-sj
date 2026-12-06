import json
import brain
import teach


def setup_function(_):
    teach.reset()
    brain.reset_all()


def ev(pkg="com.cam", r="shutter", t="", d="Shutter", cl="ImageView", b=(450, 2000, 630, 2180)):
    return json.dumps({"pkg": pkg, "r": r, "t": t, "d": d, "cl": cl, "b": list(b), "sw": 1080, "sh": 2400})


def say(text):
    return json.loads(brain.handle(text))


def test_learn_flow_and_replay():
    assert "Let's go" in say("hey jerry let's learn")["say"]
    assert teach.wants()
    teach.event(ev(pkg="com.cam", r="shutter", d="Shutter"))
    assert "shutter" in say("that's the shutter button")["say"]
    assert "Learned 1 step" in say("done learning")["say"]
    assert not teach.wants()
    assert "Saved the workflow take photo" in say("save this as take photo")["say"]
    out = say("run workflow take photo")
    assert out["type"] == "execute" and out["action"]["kind"] == "teach"
    assert out["action"]["flow"]["pkg"] == "com.cam"


def test_unknown_workflow():
    assert "don't have a workflow" in say("run workflow nothing")["say"]


def test_keyboard_and_own_app_ignored():
    say("let's learn")
    teach.event(ev(pkg="com.google.android.inputmethod.latin"))
    teach.event(ev(pkg="com.techmallu.jerry"))
    assert "didn't see any taps" in say("done learning")["say"]


def test_ask_then_learn_then_find():
    nodes = [{"i": 0, "t": "", "d": "More options", "r": "", "c": True, "cl": "ImageView", "b": [950, 100, 1050, 200]}]
    # unknown label, nothing matching -> asks
    out = brain.handle_screen("click", "bell icon", json.dumps(nodes), "Mail", "", "com.mail")
    assert "tap it once" in json.loads(out)["action"]["fail_say"].lower()
    assert teach.wants()
    r = json.loads(teach.event(ev(pkg="com.mail", r="bell", d="Notifications", cl="ImageView", b=(800, 100, 900, 200))))
    assert "bell" in r["say"]
    nodes2 = [{"i": 0, "t": "", "d": "Notifications", "r": "bell", "c": True, "cl": "ImageView", "b": [790, 105, 905, 205]},
              {"i": 1, "t": "", "d": "Search", "r": "search", "c": True, "cl": "ImageView", "b": [600, 100, 700, 200]}]
    out = json.loads(brain.handle_screen("click", "the bell icon", json.dumps(nodes2), "Mail", "", "com.mail"))
    assert out["type"] == "execute" and out["action"]["kind"] == "tap_rect"
    assert out["action"]["b"] == [790, 105, 905, 205]


def test_three_dots_seed_and_multiple_appearances():
    # built-in hint: "More options" is the 3 dots; picks the top-right one
    nodes = [{"i": 0, "t": "", "d": "More options", "r": "", "c": True, "cl": "ImageView", "b": [950, 100, 1050, 200]},
             {"i": 1, "t": "", "d": "More options", "r": "", "c": True, "cl": "ImageView", "b": [900, 1500, 1000, 1600]}]
    out = json.loads(brain.handle_screen("click", "3 dots", json.dumps(nodes), "Mail", "", "com.mail"))
    assert out["action"]["b"] == [950, 100, 1050, 200]
    # a different app uses another look; taught once, found later
    teach.add_sample("3 dots", json.loads(ev(pkg="com.x", r="kebab", d="", cl="ImageButton", b=(960, 90, 1060, 190))))
    nodes2 = [{"i": 0, "t": "Title", "d": "", "r": "title", "c": False, "cl": "TextView", "b": [50, 90, 600, 190]},
              {"i": 1, "t": "", "d": "", "r": "kebab", "c": True, "cl": "ImageButton", "b": [955, 95, 1055, 195]}]
    out = json.loads(brain.handle_screen("click", "three dots", json.dumps(nodes2), "X", "", "com.x"))
    assert out["action"]["b"] == [955, 95, 1055, 195]


def test_no_identity_button_uses_place():
    teach.add_sample("shutter", json.loads(ev(pkg="com.cam", r="", d="", t="", cl="View", b=(450, 2000, 630, 2180))))
    nodes = [{"i": 0, "t": "Photo", "d": "", "r": "mode", "c": False, "cl": "TextView", "b": [300, 1800, 500, 1900]}]
    m = teach.find("shutter", nodes, "com.cam")
    assert m and m["b"][0] < 540 < m["b"][2]


def test_forget_and_list():
    teach.add_sample("bell", json.loads(ev()))
    assert "bell" in say("what did i teach you")["say"]
    assert "forgotten" in say("forget bell")["say"]
    assert not teach.known("bell")


def test_alarm_summary():
    nodes = json.dumps([{"t": "06:30"}, {"t": "7:15 AM"}, {"t": "06:30"}, {"t": "Alarm"}])
    s = teach.alarm_summary(json.dumps(["7:00 AM daily"]), nodes, "Thursday 6:30 AM")
    assert "3 alarms in all" in s and "06:30" in s and "7:15 AM" in s and "Thursday" in s
    assert teach.alarm_summary("[]", "[]", "") == "I couldn't find any alarms set."


def test_alarm_phrases_route():
    for p in ["how many alarms do i have", "what is my next alarm", "check my alarms"]:
        out = say(p)
        assert out["type"] == "execute" and out["action"]["kind"] == "alarm_list", p


def test_brands_and_bare_product():
    import phones
    for phrase, want in [("iphone 12 pro", "iPhone 12 Pro"), ("nazro 70", "Narzo 70"), ("techno spark 20", "Tecno Spark 20"),
                         ("nothing phone 2a display", "Nothing Phone 2a"), ("ai+ pulse battery", "AI+ Pulse"),
                         ("lava agni 3 camera", "Lava Agni 3")]:
        r = phones.parse(phrase, phrase)
        assert r and r["action"]["query"] == want, phrase
    assert phones.parse("open samsung", "open samsung") is None


def test_people_photos_plan():
    import people
    assert people.person_name("show me photos of Anu") == "Anu"
    assert people.person_name("show Anu's photos") == "Anu"
    assert people.person_name("photos of yesterday") == ""
    assert people.person_name("photos of me") == ""
    out = say("show photos of Anu in google photos")
    assert out["type"] == "execute" and out["action"]["kind"] == "plan"
    ops = [s["op"] for s in out["action"]["steps"]]
    assert ops[0] == "open" and "type" in ops
    assert out["action"]["steps"][4]["labels"] == ["Anu"]


def test_shutter_and_precise_tap():
    camera = [{"i": 0, "t": "", "d": "Switch camera", "r": "flip", "c": True, "cl": "ImageView", "b": [900, 1900, 1020, 2020]},
              {"i": 1, "t": "Photo", "d": "", "r": "mode", "c": False, "cl": "TextView", "b": [400, 1700, 700, 1800]}]
    # untaught: shutter goes to the camera's own capture, not "Switch camera"
    out = json.loads(brain.handle_screen("click", "shutter button", json.dumps(camera), "Camera", "", "com.android.camera"))
    assert out["action"]["kind"] == "micam"
    # taught from an exact touch on a button with no label: tapped at that point later
    ev_ = {"pkg": "com.android.camera", "r": "", "t": "", "d": "", "cl": "", "b": [440, 1990, 640, 2190], "sw": 1080, "sh": 2400, "x": 540, "y": 2090}
    teach.event(json.dumps(ev_)) if False else None
    teach.add_sample("shutter", teach._clean(ev_))
    out = json.loads(brain.handle_screen("click", "the shutter button", json.dumps(camera), "Camera", "", "com.android.camera"))
    assert out["action"]["kind"] == "tap_rect" and out["action"]["b"][0] < 540 < out["action"]["b"][2]
    assert json.loads(teach.match_json(json.dumps(teach._clean(ev_)), "[]", "other.app", "1")) == [510, 2060, 570, 2120]


def test_mark_mode_roundtrip():
    out = say("hey jerry mark mode")
    assert out["action"]["kind"] == "mark" and out["action"]["op"] == "start"
    assert "Name?" in teach.mark_tap("com.android.camera", 540, 2090, 1080, 2400)
    assert "Saved" in say("call it the shutter")["say"]
    assert teach.marks()[0]["label"] == "shutter"
    nodes = [{"i": 0, "t": "Photo", "d": "", "r": "mode", "c": False, "cl": "TextView", "b": [400, 1700, 700, 1800]}]
    out = json.loads(brain.handle_screen("click", "shutter", json.dumps(nodes), "Camera", "", "com.android.camera"))
    # an untaught camera shutter would use micam; a marked one taps the exact point and says what it tapped
    assert out["action"]["kind"] == "tap_rect" and out["action"]["b"] == [480, 2030, 600, 2150]
    assert out["action"]["ok_say"] == "Tapped shutter."


def test_mark_show_cancel_and_alias():
    teach.mark_tap("com.x", 100, 200, 1080, 2400)
    assert "Saved" in say("search icon")["say"]
    out = say("show my marks")
    assert out["action"]["op"] == "show" and out["action"]["marks"][0]["x"] == 100
    teach.mark_tap("com.x", 5, 6, 1080, 2400)
    assert say("cancel")["say"] == "Okay, cancelled."
    assert "I'll tap the search" in say("when I say find it click search icon")["say"]
    out = say("find it")
    assert out["type"] == "screen" and out["target"] == "search"


def test_mark_echo_and_no_screen():
    say("mark mode")
    teach.mark_tap("", 540, 2090, 1080, 2400)
    # Jerry's own question picked up by the mic, then the name
    assert "listening" in say("got the spot name")["say"]
    assert "Saved" in say("what should I call it capture")["say"]
    # Jerry's own screen is in front: no nodes, no package
    out = json.loads(brain.handle_screen("click", "capture", "[]", "", "", ""))
    assert out["action"]["kind"] == "tap_rect" and out["action"]["b"] == [480, 2030, 600, 2150]


def test_manage_screen_ops():
    teach.mark_tap("com.x", 100, 200, 1080, 2400)
    say("shutter")
    teach.add_sample("bell", json.loads(ev()))
    rows = json.loads(teach.list_json())
    assert {r["label"] for r in rows} == {"shutter", "bell"}
    assert teach.rename_item("item", "shutter", "capture") == "1"
    assert teach.start_remark("capture") == "com.x"
    assert "Updated" in teach.mark_tap("com.x", 300, 400, 1080, 2400)
    assert [(m["x"], m["y"]) for m in teach.marks()] == [(300, 400)]
    assert teach.delete_item("item", "bell") == "1" and teach.delete_item("item", "bell") == "0"
    assert say("rename capture to shutter button")["say"].startswith("Renamed")


def test_override_beats_camera_command():
    teach.mark_tap("com.android.camera", 540, 2090, 1080, 2400)
    say("capture")                                   # names the spot (not a click, the mark is pending)
    for phrase in ["click capture", "capture", "hey jerry tap the capture"]:
        out = say(phrase)
        assert out["type"] == "screen" and out["target"] == "capture", phrase
    assert "after other commands" in say("turn off mark commands first")["say"]
    assert not teach.override_on()
    assert teach.override_target("capture") == ""
    assert say("capture").get("type") != "screen"              # a bare word is no longer a click
    assert "before other commands" in say("turn on mark commands first")["say"]
    assert teach.override_json() == "1"


def test_mark_mod_spelling_and_other_app():
    assert say("mark mod")["action"]["op"] == "start"
    teach.mark_tap("com.android.camera", 540, 2090, 1080, 2400)
    say("capture")
    nodes = [{"i": 0, "t": "Home", "d": "", "r": "h", "c": True, "cl": "TextView", "b": [0, 0, 200, 100]}]
    out = json.loads(brain.handle_screen("click", "capture", json.dumps(nodes), "Launcher", "", "com.miui.home"))
    assert out["action"]["kind"] == "tap_rect"
