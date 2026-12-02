import json
import shop


def test_variant_exact():
    assert shop.title_matches("Apple iPhone 12 Pro Max 128GB", "12 pro max")
    assert not shop.title_matches("Apple iPhone 12 Pro (128 GB) Graphite", "12 pro max")
    assert not shop.title_matches("Apple iPhone 12 Pro Max 128GB", "12 pro")
    assert shop.title_matches("Apple iPhone 12 Pro 128GB", "12 pro")
    assert not shop.title_matches("Apple iPhone 12 Pro 128GB", "12")
    assert shop.title_matches("Redmi Note 12 Pro+ 5G", "redmi note 12 pro plus")
    assert shop.title_matches("Samsung Galaxy M35 5G", "m35")


def test_parse_screen_rejects_sibling():
    lines = ["Apple iPhone 12 Pro (128 GB) - Graphite", "₹49,999",
             "Apple iPhone 12 Pro Max (256 GB) - Pacific Blue", "₹59,999"]
    r = shop.parse_screen(lines, "12 pro max", "amazon")
    assert len(r) == 1 and r[0]["price"] == 59999


def test_lines():
    res = {"amazon": [{"title": "iPhone 12 Pro Max", "price": 59999.0}], "flipkart": []}
    out = json.loads(shop.lines_json(json.dumps(res)))
    assert "59,999" in out[0] and out[1].endswith("no exact match")
