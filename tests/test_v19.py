import json
import brain
import shopapp


def setup_function(_):
    shopapp.reset()
    brain.reset_all()


def say(t):
    return json.loads(brain.handle(t))


def test_checkout_in_app():
    out = say("checkout realme p4x 5g in flipkart")
    a = out["action"]
    assert a["kind"] == "shop_app" and a["site"] == "flipkart" and a["query"] == "realme p4x 5g"
    assert "com.flipkart.android" in a["pkgs"]
    assert say("find samsung galaxy m35 on amazon")["action"]["site"] == "amazon"
    # price questions still go to the price check
    assert say("price of realme p4x 5g in flipkart")["action"]["mode"] == "price"      # a price in one named app is read inside it
    assert say("cheapest realme p4x 5g on flipkart").get("action", {}).get("kind") != "shop_app"


def test_result_and_variants_and_choice():
    nodes = [{"t": "Sponsored", "b": [20, 300, 400, 340]},
             {"t": "realme P4x 5G (Elegant Pink, 128 GB)", "b": [20, 500, 1000, 640], "cl": "TextView"},
             {"t": "realme P4 Pro 5G", "b": [20, 900, 1000, 1040]}]
    b = json.loads(shopapp.result_bounds(json.dumps(nodes), "realme p4x 5g"))
    assert b == [20, 500, 1000, 640]
    texts = ["Colour", "Black", "Blue", "Storage", "256 GB", "512 GB", "₹17,999", "4.3", "8 GB RAM", "Midnight Black Edition 5G"]
    q = shopapp.ask(json.dumps(texts), "flipkart", "realme p4x 5g", "com.flipkart.android")
    assert "Black and Blue" in q and "256 GB and 512 GB" in q
    out = say("256")
    assert out["action"]["op"] == "pick" and out["action"]["labels"] == ["256 GB"]
    assert not shopapp.pending()


def test_choose_colour_and_storage_and_any():
    t = json.dumps(["Black", "Blue", "256 GB", "512 GB"])
    shopapp.ask(t, "flipkart", "x", "p")
    assert say("blue 512 gb")["action"]["labels"] == ["512 GB", "Blue"]
    shopapp.ask(t, "flipkart", "x", "p")
    assert say("any")["action"]["labels"] == []
    shopapp.ask(t, "flipkart", "x", "p")
    assert "which one" in say("hmm")["say"].lower()


def test_no_question_when_single_option():
    assert shopapp.ask(json.dumps(["Black", "256 GB"]), "flipkart", "x", "p") == ""


def test_spec_summary():
    texts = ["Specifications", "General", "RAM", "8 GB", "Internal Storage", "256 GB", "Display Size", "6.72 inch (17.07 cm)",
             "Processor Type", "Dimensity 7300", "Battery Capacity", "6000 mAh", "Primary Camera", "50MP + 2MP"]
    s = shopapp.spec_summary(json.dumps(texts), "realme P4x 5G")
    assert "RAM 8 GB" in s and "Battery 6000 mAh" in s and "Processor Dimensity 7300" in s
    assert "couldn't read" in shopapp.spec_summary("[]")


def test_image_bounds():
    nodes = [{"cl": "FrameLayout", "b": [0, 0, 1080, 2400]}, {"cl": "ImageView", "b": [0, 200, 1080, 1300]}, {"cl": "TextView", "b": [0, 1400, 900, 1500]}]
    assert json.loads(shopapp.image_bounds(json.dumps(nodes))) == [0, 200, 1080, 1300]
