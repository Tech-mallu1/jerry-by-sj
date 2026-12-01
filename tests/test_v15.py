import json, unittest, brain, memory, phones, shop

PAGE = """<h1 class="specs-phone-name-title" data-spec="modelname">Test Phone X1</h1><table>
<tr><th rowspan="2">Display</th><td class="ttl"><a>Type</a></td><td class="nfo" data-spec="displaytype">AMOLED, 120Hz, HDR10+</td></tr>
<tr><td class="ttl"><a>Size</a></td><td class="nfo">6.7 inches, 108.0 cm2</td></tr>
<tr><th>Platform</th><td class="ttl"><a>OS</a></td><td class="nfo">Android 14, up to 4 major updates</td></tr>
<tr><td class="ttl"><a>Chipset</a></td><td class="nfo">Qualcomm Snapdragon 7 Gen 3 (4 nm)</td></tr>
<tr><th>Memory</th><td class="ttl"><a>Card slot</a></td><td class="nfo">No</td></tr>
<tr><td class="ttl"><a>Internal</a></td><td class="nfo">256GB 8GB RAM, UFS 3.1</td></tr>
<tr><th>Battery</th><td class="ttl"><a>Type</a></td><td class="nfo">5000 mAh</td></tr>
<tr><td class="ttl"><a>Charging</a></td><td class="nfo">45W wired</td></tr>
<tr><th>Network</th><td class="ttl"><a>Technology</a></td><td class="nfo">GSM / LTE / 5G</td></tr>
<tr><th>Sound</th><td class="ttl"><a>3.5mm jack</a></td><td class="nfo">No</td></tr>
<tr><th>Comms</th><td class="ttl"><a>NFC</a></td><td class="nfo">Yes</td></tr></table>"""


def h(p):
    return json.loads(brain.handle(p))


class Phone(unittest.TestCase):
    def test_single_feature_only(self):
        r = phones.answer_html(PAGE, "battery")
        self.assertIn("5000 mAh", r)
        self.assertNotIn("Snapdragon", r)

    def test_overview_pros_cons(self):
        r = phones.answer_html(PAGE, None)
        self.assertIn("Snapdragon 7 Gen 3", r)
        self.assertIn("120 Hz refresh rate", r)
        self.assertIn("large 5000 mAh battery", r)
        self.assertIn("no microSD slot", r)
        self.assertIn("no 3.5 mm headphone jack", r)

    def test_route(self):
        memory.reset_for_tests(); brain.reset_all(); brain._cfg["auto"] = False
        r = h("what is the battery of samsung galaxy m35")
        self.assertEqual(r["type"], "confirm")                     # always checks what it heard first
        self.assertIn("I heard Samsung Galaxy M35", r["say"])
        a = r["action"]
        self.assertEqual((a["kind"], a["feature"]), ("phone_info", "battery"))
        r = h("yes")
        self.assertEqual(r["type"], "execute")
        brain.reset()
        self.assertEqual(h("tell me about redmi note 13 pro")["action"]["feature"], "")
        brain.reset()
        r = h("tell me about redmi note 12 pro +")
        self.assertIn("Redmi Note 12 Pro Plus", r["say"])
        self.assertEqual(r["action"]["query"], "Redmi Note 12 Pro Plus")
        self.assertIn("Heads up", phones.mismatch("Xiaomi Redmi Note 12 Pro", "Redmi Note 12 Pro Plus"))
        self.assertEqual(phones.mismatch("Xiaomi Redmi Note 12 Pro Plus", "Redmi Note 12 Pro Plus"), "")


class Shop(unittest.TestCase):
    def test_route(self):
        memory.reset_for_tests(); brain.reset_all(); brain._cfg["auto"] = False
        r = h("best price for boat airdopes 141")
        self.assertEqual(r["type"], "confirm")
        self.assertIn("I heard boat airdopes 141", r["say"])
        a = r["action"]
        self.assertEqual(a["kind"], "shop")
        self.assertIn("amazon", a["sites"])
        brain.reset()
        self.assertEqual(h("cheapest price of amul butter on instamart")["action"]["sites"], ["instamart"])

    def test_screen(self):
        lines = ["Sponsored", "boAt Airdopes 141 Bluetooth Truly Wireless Earbuds", "₹1,099", "M.R.P: ₹4,490",
                 "Random Cable Black 1m", "₹199", "boAt Airdopes 141 ANC Earbuds Blue", "₹1,299 ₹3,990 67% off"]
        r = shop.parse_screen(lines, "boat airdopes 141", "amazon")
        self.assertEqual([x["price"] for x in r], [1099.0, 1299.0])
        res = {"amazon": r, "flipkart": [{"title": "boAt Airdopes 141", "price": 999.0}]}
        s = shop.summary(res, "boat airdopes 141")
        self.assertIn("999 rupees on Flipkart", s)
        self.assertIn("Amazon 1,099", s)


class Guard(unittest.TestCase):
    def test_own_phone(self):
        self.assertIsNone(phones.parse("what is my phone battery percentage", "what is my phone battery percentage"))
