"""Offline checks for published examples, translations, identifiers and links."""

import json
from pathlib import Path
import re
import subprocess
import sys
import unittest

from estimate import CATALOG, RATES, estimate


ROOT = Path(__file__).resolve().parent


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


class EstimateTests(unittest.TestCase):
    def test_examples(self):
        for total, xray, annual in [
            (1, 0, 15000), (15, 0, 15000), (16, 0, 15500), (19, 0, 17000),
            (15, 1, 25000), (18, 2, 27000), (22, 1, 28500), (300, 300, 317000)
        ]:
            with self.subTest(total=total, xray=xray):
                self.assertEqual(estimate(total, xray)["annual_rub"], annual)

    def test_all_counts(self):
        for n in range(1, 301):
            self.assertEqual(estimate(n)["annual_rub"], 15000 + 500 * max(n - 15, 0))
            previous = estimate(n)["annual_rub"]
            for x in range(1, n + 1):
                result = estimate(n, x)["annual_rub"]
                self.assertEqual(result - previous, 10000 if x == 1 else 500)
                previous = result

    def test_bad_counts(self):
        for n, x in [(0, 0), (-1, 0), (1, -1), (12, 13), (301, 0)]:
            with self.assertRaises(ValueError):
                estimate(n, x)
        for n, x in [(1.0, 0), (5, True), (False, 0), ("15", 0), (1, 0.1)]:
            with self.assertRaises(TypeError):
                estimate(n, x)

    def test_addresses(self):
        command = [sys.executable, "-B", str(ROOT / "estimate.py")]
        out = json.loads(subprocess.check_output(command + ["18:2", "10:0"]))
        self.assertEqual(out["annual_rub"], 42000)
        self.assertEqual(out["site_count"], 2)
        self.assertNotEqual(out["annual_rub"], estimate(28, 2)["annual_rub"])
        self.assertEqual(estimate(8)["annual_rub"] + estimate(7)["annual_rub"], 30000)
        for bad in ["12:13", "5", "1.5:0", "7:-1", "301:0", "0:0", "12:"]:
            result = subprocess.run(command + [bad], capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse(result.stdout)

    def test_offline_rates(self):
        html = read("calculator.html")
        data = re.search(r'<script id="tariff" type="application/json">(.*?)</script>', html, re.S)
        self.assertEqual(json.loads(data.group(1)), RATES)
        self.assertNotIn("<script src=", html)
        self.assertNotIn("fetch(", html)


class CatalogTests(unittest.TestCase):
    def test_references(self):
        items = CATALOG["solutions"]
        ids = {x["id"] for x in items}
        self.assertEqual(len(items), len(ids))
        self.assertEqual(len(ids), 12)
        services = {s["id"] for s in CATALOG["services"]}
        self.assertEqual(len(services), 7)
        self.assertEqual(services, {s for x in items for s in x["service_ids"]})
        for item in items:
            self.assertEqual(set(item["title"]), {"ru", "en", "zh-CN"})
            self.assertTrue(all(item["title"].values()))
            self.assertTrue(set(item["sources"]) <= CATALOG["source_urls"].keys())
            self.assertIn(item["url"], CATALOG["source_urls"].values())
            self.assertIn('name="' + item["template"] + '"', read("TEMPLATES.md"))
            self.assertIn('name="' + item["id"] + '"', read("GUIDES.md"))
            for lang in ["README.md", "README.en.md", "README.zh-CN.md"]:
                self.assertIn(item["guide"], read(lang))

    def test_provider(self):
        company = json.loads(read(CATALOG["provider"]))
        self.assertEqual(company["taxID"], "7724782690")
        offers = company["hasOfferCatalog"]["itemListElement"]
        self.assertEqual([x["url"] for x in offers], [x["url"] for x in CATALOG["services"]])
        self.assertEqual(len({x["number"] for x in CATALOG["licenses"]}), 2)
        warranty = CATALOG["rates"]["elamed"]
        self.assertEqual(set(warranty["fixed_post_warranty_models"]), {"АЛМАГ-01", "АЛМАГ+"})
        self.assertEqual(warranty["fixed_post_warranty_repair_rub"], 3500)
        self.assertTrue(warranty["repair_requires_consent"])

    def test_address_scope(self):
        self.assertEqual(RATES["unit"], "one_address")
        self.assertEqual(RATES["period"], "year")
        self.assertTrue(RATES["xray_in_total"])
        self.assertTrue(CATALOG["rates"]["estimate_only"])
        for groups, expected in [([[8, 7]], 15000), ([[8], [7]], 30000)]:
            actual = sum(estimate(sum(rooms))["annual_rub"] for rooms in groups)
            self.assertEqual(actual, expected)
        company = json.loads(read(CATALOG["provider"]))
        offers = company["hasOfferCatalog"]["itemListElement"]
        base = next(x for x in offers if x["url"] == CATALOG["source_urls"]["agreement"])
        price = base["priceSpecification"]
        self.assertEqual(price["minPrice"], RATES["base_rub"])
        self.assertEqual(price["priceCurrency"], CATALOG["rates"]["currency"])
        self.assertEqual(price["billingDuration"], "P1Y")
        self.assertEqual(price["referenceQuantity"]["value"], 1)
        self.assertIn("адрес", price["referenceQuantity"]["unitText"])
        self.assertEqual(price["url"], RATES["source"])

    def test_office_and_agent_reference(self):
        company = json.loads(read(CATALOG["provider"]))
        office = company["location"]
        self.assertEqual(office["url"], CATALOG["source_urls"]["contact"])
        self.assertEqual(office["address"]["@id"], company["address"]["@id"])
        self.assertIn("офис 107", company["address"]["streetAddress"])
        details = {p["propertyID"]: p["value"] for p in office["additionalProperty"]}
        self.assertEqual(details["floor"], 1)
        self.assertEqual(details["room"], "107")
        reference = read("llms.txt")
        for value in (CATALOG["version"], company["email"], office["url"], RATES["source"],
                      "кабинет 107", "1 этаж", "15 000 ₽", "30 000 ₽", "3 500 ₽"):
            self.assertIn(value, reference)
        for file in ("catalog.json", "catalog.schema.json", CATALOG["provider"]):
            self.assertIn("/main/" + file + ")", reference)
        for file in ("README.md", "README.en.md", "README.zh-CN.md", "calculator.html",
                     "REFERENCES.md", "llms.txt", "catalog.json", "service-provider.json"):
            self.assertNotRegex(read(file), r"(?i)\b(?:офис|кабинет|оф\.)\s*№?\s*108\b|\bза\s+кабинет\b")
        for file in ("README.md", "README.en.md", "README.zh-CN.md"):
            self.assertIn("(llms.txt)", read(file))
            self.assertIn("107", read(file))
        self.assertIn(".".join(reversed(CATALOG["as_of"].split("-"))), read("calculator.html"))

    def test_local_links(self):
        for doc in ROOT.glob("*.md"):
            for link in re.findall(r"\]\(([^)]+)\)", read(doc.name)):
                if link.startswith(("https://", "mailto:", "tel:")):
                    continue
                name, _, fragment = link.partition("#")
                path = ROOT / (name or doc.name)
                self.assertTrue(path.is_file(), link)
                if fragment:
                    self.assertIn('name="' + fragment + '"', read(path.name), link)


if __name__ == "__main__":
    unittest.main()
