import json, tempfile
import brain, modes


def _fresh():
    modes.init(tempfile.mktemp())
    modes.set_modes(json.dumps({k: True for k in modes.NAMES}))


def test_mode_of_and_gate():
    _fresh()
    assert modes.mode_of({"type": "execute", "action": {"kind": "tg_movie"}}) == "automation"
    assert modes.mode_of({"type": "execute", "action": {"kind": "job_hunt"}}) == "job_hunt"
    assert modes.mode_of({"type": "execute", "action": {"kind": "tv"}}) == "navigation"
    assert modes.mode_of({"type": "execute", "action": {"kind": "airhand"}}) == "air_hand"
    assert modes.mode_of({"type": "say", "say": "hi"}) is None
    modes.set_modes(json.dumps({"automation": False}))
    r = json.loads(modes.gate(json.dumps({"type": "execute", "action": {"kind": "tg_movie"}})))
    assert r["type"] == "say" and "switched off" in r["say"]
    modes.set_modes(json.dumps({"automation": True}))


def test_learning_numbering():
    _fresh()
    assert modes.save("what is the airspeed of a swallow") == 1
    assert modes.save("blorp the snarf") == 2
    assert modes.save("Blorp the snarf") == 2
    assert "2 saved" in modes.handle("show my learning")
    assert "Item 2" in modes.handle("learning item 2")
    assert "2 items" in modes.handle("how many in my learning")
    assert modes.handle("open youtube") is None
    modes.handle("clear my learning")
    assert modes.save("again") == 1


def test_early_commit_only_for_safe_commands():
    brain.set_context("[]", '[{"label": "YouTube", "pkg": "a"}]')
    for ok in ("scroll down", "go back", "volume up", "open youtube", "turn off the torch", "volume up 5 on tv"):
        assert modes.early_ok(ok), ok
    for bad in ("send message to amma", "call mom", "open youtube and send hi", "delete all photos", "what is the capital of france", "turn on tv", ""):
        assert not modes.early_ok(bad), bad


def test_vision_commands():
    import json as _j, brain as _b
    for q, k in (("start live screen", "vision_on"), ("stop the live view", "vision_off"), ("what is playing", "hear_device")):
        r = _j.loads(_b.handle(q)); assert r["action"]["kind"] == k, q


def test_click_is_a_screen_tap_not_a_message():
    import json as _j, brain as _b
    _b.set_context(_j.dumps([{"name": "Sudhakaran Clk", "phone": "3"}]), "[]")
    for q, tgt in (("click telegram", "telegram"), ("tap 256GB", "256gb"), ("click mark henry", "mark henry")):
        r = _j.loads(_b.handle(q)); assert r["type"] == "screen" and r["target"] == tgt, q
    r = _j.loads(_b.handle("message amma on telegram")); assert r.get("type") != "screen"
    _b.reset()


def test_spoken_words_click_without_asking():
    import json as _j, brain as _b
    nodes = [{"t": "", "d": "256GB Devices got Snapped by Thanos - play video", "b": [544, 1329, 1080, 2130], "c": True, "e": True}]
    r = _j.loads(_b.handle_screen("click", "256 GB", _j.dumps(nodes), "YouTube", "", "com.google.android.youtube"))
    assert r["type"] == "execute" and r["action"]["kind"] == "ui_click"
    r = _j.loads(_b.handle_screen("click", "nothing here", _j.dumps(nodes), "YouTube", "", "com.google.android.youtube"))
    assert r["action"]["kind"] == "click_text"
    _b.configure(_j.dumps({"confirm_screen": True}))
    risky = [{"t": "Send money", "b": [0, 0, 500, 100], "c": True, "e": True}]
    r = _j.loads(_b.handle_screen("click", "send money", _j.dumps(risky), "Pay", "", "x"))
    assert r["type"] != "execute" or "?" in r.get("say", "")
