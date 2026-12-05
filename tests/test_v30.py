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
