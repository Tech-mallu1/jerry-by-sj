import json

import brain, memory, screenhash, skillcard, teach


def H(t):
    return json.loads(brain.handle(t))


def setup_function(_):
    brain.configure(json.dumps({"ai": False, "store": ""}))
    memory.reset_for_tests()
    teach.reset()


def N(t="", d="", r="", b=(0, 0, 100, 100), e=False):
    return {"t": t, "d": d, "r": r, "b": list(b), "e": e}


HOME = [N("Home", r="id/home", b=(0, 2200, 200, 2300)), N("Marketplace", d="Marketplace", r="id/mp", b=(200, 2200, 400, 2300)), N("Feed post", b=(0, 300, 1000, 600))]
MP = [N("Marketplace", r="id/title", b=(0, 100, 600, 200)), N("Sell", d="Sell", r="id/sell", b=(800, 100, 1000, 200)), N("Cars", b=(0, 300, 500, 600))]


def test_hash_is_stable_and_structural():
    a = screenhash.hash64(json.dumps(HOME), "com.x")
    assert a == screenhash.hash64(json.dumps(HOME), "com.x") and len(a) == 16
    renamed = [dict(n, t="Different words") if n["t"] == "Feed post" else n for n in HOME]
    assert screenhash.hash64(json.dumps(renamed), "com.x") == a            # words don't change the structure
    assert screenhash.hash64(json.dumps(MP), "com.x") != a
    assert screenhash.hash64(json.dumps(HOME), "com.y") != a


def test_diff_percent():
    assert screenhash.diff(json.dumps(HOME), json.dumps(HOME)) == 0
    assert screenhash.diff(json.dumps(HOME), json.dumps(MP)) > 60
    assert screenhash.diff("[]", "[]") == 0


def test_blocker_detection():
    ad = [N("Turn on notifications?"), N("Not now", b=(0, 1500, 400, 1600)), N("Turn on", b=(500, 1500, 900, 1600))]
    assert screenhash.blocker(json.dumps(ad), "com.app", "com.app", []) == "Not now"
    assert screenhash.blocker(json.dumps(ad), "com.app", "com.app", ["not now"]) == ""          # the step wants that button itself
    perm = [N("Allow Camera to take pictures?"), N("Don't allow"), N("While using the app")]
    assert screenhash.blocker(json.dumps(perm), "com.google.android.permissioncontroller", "com.app", []) == "Don't allow"
    assert screenhash.blocker(json.dumps(perm), "com.other.app", "com.app", []) == ""            # another app: leave it
    assert screenhash.blocker(json.dumps([N("Close")]), "com.app", "com.app", []) == ""          # 'Close' inside the app is not touched
    assert screenhash.blocker(json.dumps(HOME), "com.app", "com.app", []) == ""


CARD = {"skill_id": "fb_lite_open_marketplace", "version": "1.0.0", "mode": "DETERMINISTIC_ZERO_EMOTION",
        "trigger": {"voice_patterns": ["open facebook marketplace", "go to marketplace"], "required_network": True},
        "guardrails": {"max_execution_time_ms": 8000, "abort_on_unknown_package": True},
        "steps": [{"step_id": 1, "action": "LAUNCH_PACKAGE", "target_package": "com.facebook.lite", "verify_state": {"timeout_ms": 3000, "expected_package": "com.facebook.lite"}},
                  {"step_id": 2, "action": "MULTI_MODAL_TAP",
                   "selectors": [{"type": "CONTENT_DESC", "value": "Marketplace", "priority": 1}, {"type": "OCR_TEXT", "value": "Marketplace", "priority": 2},
                                 {"type": "RESOURCE_ID", "value": "id/mp", "priority": 3}],
                   "retry_policy": {"max_attempts": 2, "backoff_ms": 400, "on_popup_blocker": "DISMISS_BLOCKER"},
                   "verify_state": {"timeout_ms": 2500, "screen_diff_min_percent": 15}}],
        "on_complete": {"tts_output": "Marketplace active."}}


def test_import_validate_and_run_by_voice():
    assert skillcard.validate(CARD) == ""
    bad = json.loads(json.dumps(CARD)); bad["steps"][1]["selectors"][0]["type"] = "PIXEL"
    assert "bad selectors" in skillcard.validate(bad)
    assert "valid JSON" in skillcard.import_json("{nope")
    assert "Added 1 skill" in skillcard.import_json(json.dumps(CARD))
    r = H("open facebook marketplace")
    a = r["action"]
    assert a["kind"] == "plan" and a["pkg"] == "com.facebook.lite" and a["deadline_ms"] == 8000 and a["ok_say"] == "Marketplace active."
    click = a["steps"][1]
    assert click["op"] == "click" and click["labels"][0] == "Marketplace" and "id:id/mp" in click["labels"] and click["ocr"] == ["Marketplace"] and click["verify"] == 15.0
    assert H("go to marketplace")["action"]["kind"] == "plan"


def test_export_taught_flow_round_trip():
    teach._D["flows"]["take photo"] = {"name": "take photo", "pkg": "com.cam", "steps": [
        {"k": "click", "s": {"pkg": "com.cam", "r": "id/shutter", "t": "", "d": "Shutter", "cl": "Button", "b": [1, 2, 3, 4]}, "l": ""},
        {"k": "scroll", "dir": "down"}]}
    c = skillcard.from_flow("take photo")
    assert c["steps"][0]["action"] == "LAUNCH_PACKAGE" and c["steps"][1]["action"] == "MULTI_MODAL_TAP" and c["steps"][2]["action"] == "SWIPE"
    r = H("export skill take photo")
    assert r["action"]["kind"] == "skill_export" and json.loads(r["action"]["json"])["skill_id"] == "take_photo"
    teach._D["flows"].clear()
    assert "Added 1" in skillcard.import_json(r["action"]["json"])
    assert H("take photo")["action"]["kind"] == "plan"
    assert H("import skill card")["action"]["kind"] == "skill_import"
    assert "have no workflow" in H("export skill nothing here")["say"]


def test_bridges():
    assert len(brain.screen_hash(json.dumps(HOME), "p")) == 16
    assert brain.screen_diff(json.dumps(HOME), json.dumps(MP)) > 50
    ad = json.dumps([N("Not now")])
    assert brain.screen_blocker(ad, "a", "a", "[]") == "Not now"
