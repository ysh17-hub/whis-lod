"""whis-lod の自動テスト。

使い方（リポジトリのいちばん上のフォルダで）：
    python lod.py build                      # 先にサイトを作る
    python -m unittest discover -s tests -v

GitHub Actions でも、build のあとにこのテストを実行し、通らなければ公開しない。
"""
import csv
import json
import re
import sys
import unittest
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit, unquote

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
sys.path.insert(0, str(ROOT / "scripts"))

import csv_to_rdf as conv  # noqa: E402


def load_rows():
    with open(ROOT / "data" / "whis_japan.csv", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def site_base():
    cfg = json.loads((ROOT / "site_config.json").read_text(encoding="utf-8"))
    return cfg.get("uri_base") or f"https://{cfg['github_user'].lower()}.github.io/{cfg['repo']}/"


def built():
    return (DOCS / "whis_japan.ttl").exists() and (DOCS / "resource").is_dir()


class TestData(unittest.TestCase):
    """元データ（data/whis_japan.csv）が、README に書いた決まりを守っているか。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = load_rows()

    def test_validate_has_no_problems(self):
        # 年が一つに決まらない値を建設年に入れない、何の年かを必ず書く、などの決まり（csv_to_rdf.validate）
        self.assertEqual(conv.validate(conv.load_rows(str(ROOT / "data" / "whis_japan.csv"))), [])

    def test_ids_are_unique_and_well_formed(self):
        ids = [r["id"] for r in self.rows]
        self.assertEqual(len(ids), len(set(ids)))
        for i in ids:
            self.assertRegex(i, r"^WHIS-JP-\d{3}$")

    def test_no_column_is_entirely_empty(self):
        for col in self.rows[0]:
            with self.subTest(column=col):
                self.assertTrue(any((r.get(col) or "").strip() for r in self.rows), f"{col} の列がすべて空です")

    def test_every_row_has_a_source_url(self):
        for r in self.rows:
            with self.subTest(id=r["id"]):
                urls = [u.strip() for u in re.split(r"\s*\|\s*", r["source_url"]) if u.strip()]
                self.assertTrue(urls)
                for u in urls:
                    self.assertRegex(u, r"^https?://")

    def test_built_year_rules(self):
        for r in self.rows:
            by, basis, period = r["built_year"].strip(), r["built_year_basis"].strip(), r["built_period"].strip()
            with self.subTest(id=r["id"]):
                if by:
                    self.assertRegex(by, r"^\d{3,4}$")
                    self.assertTrue(basis, "建設年には、何の年かを書く")
                    self.assertFalse(period, "建設年があるときは建設時期を使わない")
                else:
                    self.assertFalse(basis, "建設年がないのに、何の年かが書いてある")

    def test_english_names_are_latin(self):
        for r in self.rows:
            with self.subTest(id=r["id"]):
                self.assertTrue(all(32 <= ord(ch) < 127 for ch in r["name_en"]), r["name_en"])

    def test_source_status_matches_data(self):
        # リンク切れと記録した出典は、いまのデータにあるURLで、その施設に別の出典も残っている
        with open(ROOT / "data" / "source_status.csv", encoding="utf-8-sig", newline="") as f:
            dead = list(csv.DictReader(f))
        gone = {d["url"] for d in dead}
        rows = {r["id"]: {u.strip() for u in r["source_url"].split("|")} for r in self.rows}
        for d in dead:
            with self.subTest(url=d["url"]):
                self.assertIn(d["url"], rows[d["id"]])
                self.assertTrue(rows[d["id"]] - gone, "開ける出典が残っていません")
                self.assertRegex(d["archive_url"] or "https://web.archive.org/", r"^https://web\.archive\.org/")

    def test_every_basin_has_a_river_mouth(self):
        # 水源の川が海へ注ぐ施設は、その川の河口の座標が data/river_mouth.csv にある（「水系でみる」の地図に必要）
        import build_site
        flow = conv.load_rows(str(ROOT / "data" / "river_flow.csv"))
        mouths = {m["river_qid"]: m for m in conv.load_rows(str(ROOT / "data" / "river_mouth.csv"))}
        basins = {c["basin"] for c in build_site.water_chains(self.rows, flow)[0] if c["basin"]}
        self.assertEqual(basins - set(mouths), set())
        for m in mouths.values():
            self.assertTrue(30 <= float(m["lat"]) <= 46 and 128 <= float(m["lon"]) <= 146, m)

    def test_numbers_are_numbers(self):
        for r in self.rows:
            with self.subTest(id=r["id"]):
                if r["irrigated_area_ha"].strip():
                    self.assertRegex(r["irrigated_area_ha"].strip(), r"^\d+(\.\d+)?$")
                if r["lat"].strip():
                    self.assertTrue(20 <= float(r["lat"]) <= 46 and 122 <= float(r["lon"]) <= 154)


class TestWikidataSync(unittest.TestCase):
    """Wikidata 側の記録の読み取り（scripts/wikidata_sync.py）。ネットにはつながず、保存した結果で確かめる。"""
    PREFIXES = ["https://w3id.org/whis-lod/resource/", "https://ysh17-hub.github.io/whis-lod/resource/"]

    def test_parse_saved_response(self):
        import wikidata_sync as w
        # 2026-11-27 に Wikidata Query Service で実際に得た結果（日本の遺産の項目9件、このデータへのリンクなし）
        res = json.loads((ROOT / "tests" / "fixtures" / "wdqs_20261127.json").read_text(encoding="utf-8"))
        rows = w.parse(res, self.PREFIXES, "2026-11-27")
        self.assertEqual(len(rows), 9)
        self.assertTrue(all(r["whis"] == "1" and r["japan"] == "1" and r["facility_id"] == "" for r in rows))

    def test_parse_links_from_both_url_forms(self):
        import wikidata_sync as w
        # P973 が w3id.org の URI のものと GitHub Pages の URL のものを、どちらも施設に結びつける（テスト用に作った結果）
        res = json.loads((ROOT / "tests" / "fixtures" / "wdqs_example_with_links.json").read_text(encoding="utf-8"))
        rows = {r["qid"]: r for r in w.parse(res, self.PREFIXES, "2026-11-27")}
        self.assertEqual(rows["Q20983084"]["facility_id"], "WHIS-JP-026")
        self.assertEqual(rows["Q20983084"]["whis"], "1")
        self.assertEqual(rows["Q99999999"]["facility_id"], "WHIS-JP-002")
        self.assertEqual(rows["Q99999999"]["whis"], "0")

    def test_query_looks_up_every_facility_page(self):
        import wikidata_sync as w
        ids = [r["id"] for r in load_rows()]
        q = w.query(ids, self.PREFIXES)
        for i in ids:
            for p in self.PREFIXES:
                self.assertIn(f"<{p}{i}>", q)


@unittest.skipUnless(built(), "先に python lod.py build を実行してください")
class TestSite(unittest.TestCase):
    """作ったサイト（docs/）が壊れていないか。"""

    @classmethod
    def setUpClass(cls):
        cls.rows = load_rows()
        cls.base = site_base()

    def test_shacl_conforms(self):
        import pyshacl
        from rdflib import Graph
        data = Graph().parse(DOCS / "whis_japan.ttl", format="turtle")
        shapes = Graph().parse(DOCS / "shapes.ttl", format="turtle")
        conforms, _, text = pyshacl.validate(data, shacl_graph=shapes, inference="none")
        self.assertTrue(conforms, text)

    def test_every_facility_has_page_and_rdf(self):
        from rdflib import Graph, URIRef
        for r in self.rows:
            with self.subTest(id=r["id"]):
                for ext in ("html", "ttl", "jsonld"):
                    self.assertTrue((DOCS / "resource" / f"{r['id']}.{ext}").exists(), ext)
                g = Graph().parse(DOCS / "resource" / f"{r['id']}.ttl", format="turtle")
                self.assertIn(URIRef(self.base + "resource/" + r["id"]), set(g.subjects()))
                json.loads((DOCS / "resource" / f"{r['id']}.jsonld").read_text(encoding="utf-8"))

    def test_outputs_are_in_stable_order(self):
        # 同じデータからは同じファイルになるように、N-Triples は行の順、JSON-LD は中身の順に並べて書く
        lines = (DOCS / "whis_japan.nt").read_text(encoding="utf-8").splitlines()
        self.assertEqual(lines, sorted(set(lines)))
        import build_site
        for p in [DOCS / "whis_japan.jsonld", DOCS / "resource" / f"{self.rows[0]['id']}.jsonld"]:
            with self.subTest(file=p.name):
                from rdflib import Graph
                text = p.read_text(encoding="utf-8")
                again = build_site.stable_jsonld(Graph().parse(data=text, format="json-ld"))
                self.assertEqual(json.loads(text), json.loads(again))

    def test_no_broken_internal_links(self):
        class Links(HTMLParser):
            def __init__(self):
                super().__init__()
                self.found = []

            def handle_starttag(self, tag, attrs):
                for k, v in attrs:
                    if k in ("href", "src") and v:
                        self.found.append(v)

        pages = sorted(DOCS.glob("*.html")) + sorted((DOCS / "resource").glob("*.html"))
        broken = []
        for page in pages:
            p = Links()
            p.feed(page.read_text(encoding="utf-8"))
            for link in p.found:
                if link.startswith(self.base):
                    target = DOCS / unquote(urlsplit(link).path[len(urlsplit(self.base).path):])
                elif re.match(r"^(https?:|mailto:|data:|javascript:|#|//)", link) or "${" in link:
                    continue
                else:
                    target = (page.parent / unquote(urlsplit(link).path)).resolve()
                if target.is_dir():
                    target = target / "index.html"
                if not (target.exists() or target.with_suffix(target.suffix + ".html").exists()
                        or Path(str(target) + ".html").exists()):
                    broken.append(f"{page.relative_to(DOCS)} → {link}")
        self.assertEqual(broken, [])

    def test_front_page_numbers_match_data(self):
        text = (DOCS / "index.html").read_text(encoding="utf-8")
        nums = dict(re.findall(r'<span data-n="(\w+)">(\d+)</span>', text))
        self.assertEqual(nums["facilities"], str(len(self.rows)))
        self.assertEqual(nums["sources"], str(len({u.strip() for r in self.rows for u in r["source_url"].split("|") if u.strip()})))
        self.assertIn("CC BY-SA 3.0", text)   # はじめの写真の撮影者とライセンスを必ず書く
        self.assertIn("masamic", text)

    def test_water_page_shows_every_facility(self):
        text = (DOCS / "watersystems.html").read_text(encoding="utf-8")
        data = json.loads(re.search(r'<script type="application/json" id="wdata">(.*?)</script>', text, re.S)[1])
        self.assertEqual({f["id"] for f in data["facilities"]}, {r["id"] for r in self.rows if r["lat"]})
        for f in data["facilities"]:
            for w in f["ways"]:
                self.assertTrue(w["basin"] is None or w["basin"] in data["basins"])

    def test_readme_has_no_unfilled_placeholders(self):
        self.assertNotIn("%%", (ROOT / "README.md").read_text(encoding="utf-8"))

    def test_scripts_and_styles_are_served_with_the_site(self):
        # 地図などのライブラリを外部の配信サイトから読み込まない（配信サイトが止まっても表示できるように）
        pat = re.compile(r'<(?:script[^>]+src|link[^>]+rel="stylesheet"[^>]+href)="(https?://[^"]+)"')
        for page in sorted(DOCS.glob("*.html")) + sorted((DOCS / "resource").glob("*.html")):
            with self.subTest(page=page.name):
                self.assertEqual(pat.findall(page.read_text(encoding="utf-8")), [])


if __name__ == "__main__":
    unittest.main()
