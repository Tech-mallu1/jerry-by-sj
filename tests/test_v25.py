import json
import brain, teach


def H(t):
    return json.loads(brain.handle(t))


def test_eda_jerry_stripped():
    base = H("open youtube")
    assert H("eda jerry open youtube") == base
    assert H("jerry open youtube") == base


def test_quick_settings_swipe():
    a = H("swipe from top right")["action"]
    assert a["kind"] == "edge_swipe" and a["corner"] == "right" and not a["expanded"]
    b = H("expanded quick settings")["action"]
    assert b["kind"] == "edge_swipe" and b["expanded"]
    c = H("swipe from top left")["action"]
    assert c["corner"] == "left"


def _mark(label, x, y):
    teach._S["mark"] = {"pkg": "com.android.camera", "x": x, "y": y, "sw": 1080, "sh": 2400}
    teach._save_mark(label)


def test_camera_marks_plan():
    _mark("photo", 540, 2100)
    a = H("take photo")["action"]
    assert a["kind"] == "plan"
    ops = [s["op"] for s in a["steps"]]
    assert ops[0] == "open" and ops[-1] == "mark"
    assert a["steps"][-1]["x"] == 540 and a["steps"][-1]["sw"] == 1080


def test_camera_video_and_selfie_marks():
    _mark("photo", 540, 2100)
    _mark("video", 540, 2100)
    _mark("selfie", 900, 300)
    _mark("portrait mode", 400, 1900)
    v = H("record video")["action"]
    assert v["kind"] == "plan" and v["steps"][-1]["labels"] == ["video"]
    s = H("take a selfie")["action"]
    assert s["steps"][-2]["labels"] == ["selfie"] and s["steps"][-1]["labels"] == ["photo"]
    p = H("take a portrait")["action"]
    assert any(st.get("labels") == ["portrait mode"] for st in p["steps"])
    st = H("stop recording")["action"]
    assert st["kind"] == "plan"
