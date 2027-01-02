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
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path
from unittest import mock
from urllib.parse import urlsplit, unquote

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"
sys.path.insert(0, str(ROOT / "scripts"))

import csv_to_rdf as conv  # noqa: E402


def load_rows():
    with open(ROOT / "data" / "whis_japan.csv", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def load_builders():
    return tuple(conv.load_rows(str(ROOT / "data" / f"{n}.csv")) for n in ("people", "builders", "builders_unknown"))


def load_origins():
    return tuple(conv.load_rows(str(ROOT / "data" / f"{n}.csv")) for n in ("origins", "caretakers"))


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


class TestBuilders(unittest.TestCase):
    """造った人（data/people.csv・builders.csv・builders_unknown.csv）と、ほかのLODとのつながり。"""

    def test_facts_are_valid(self):
        # 資料に書かれた数字の表に穴がなく、施設の表の面積・建設年と食い違っていないか
        import facts_page
        facts, rows = conv.load_rows(str(ROOT / "data" / "facts.csv")), load_rows()
        self.assertEqual(facts_page.validate(rows, facts), [])
        bad = [dict(facts[0], kind="深さ"), dict(facts[1], quote_ja="")] + facts[3:]
        text = "\n".join(facts_page.validate(rows, bad))
        for word in ("kind か unit", "引用・出典", "no は1から順に"):
            self.assertIn(word, text)
        # 昔の面積を「いま」の欄に入れたら見つかる（寺谷用水：造ったころ 2,000ha、いま 1,504ha）
        wrong = [dict(r, irrigated_area_ha="2000") if r["id"] == "WHIS-JP-046" else r for r in rows]
        self.assertTrue(any("WHIS-JP-046" in p for p in facts_page.validate(wrong, facts)))

    def test_fact_numbers_appear_in_their_quotations(self):
        # 表の数字が、抜き書きの中の数字と合っているか（単位を直したもの・漢数字・年号から決めたものは、下に理由つきで並べる）
        facts = conv.load_rows(str(ROOT / "data" / "facts.csv"))
        import unicodedata
        for f in facts:
            q = unicodedata.normalize("NFKC", f["quote_ja"]).replace(",", "").replace("、", "")
            v = float(f["value"])
            ok = {v}
            if f["unit"] == "か月":
                ok |= {v / 12, (v - 6) / 12}                    # 「4年」→48か月、「3年半」→42か月
            if f["unit"] == "km":
                ok |= {v * 1000}                                # 「1,280m」→1.28km
            if f["unit"] in ("人", "m3"):
                ok |= {v / 10000, v / 1000}                     # 「84万人」「15,187千m3」
            nums = {float(x) for x in re.findall(r"\d+(?:\.\d+)?", q)}
            if not ok & nums:
                self.assertIn((f["id"], f["kind"], f["value"]), self.READ_FROM_CONTEXT, f["quote_ja"])

    # 抜き書きの数字と、そのままでは一致しないもの：（施設, 種類, 値）: 理由
    READ_FROM_CONTEXT = {
        ("WHIS-JP-006", "働いた人", "83000"): "8万3千人",
        ("WHIS-JP-007", "できた年", "1915"): "大正4年", ("WHIS-JP-016", "始めた年", "1879"): "明治12年",
        ("WHIS-JP-016", "できた年", "1882"): "明治15年", ("WHIS-JP-029", "できた年", "1885"): "明治18年",
        ("WHIS-JP-008", "できた年", "1664"): "寛文4年春（前の文に寛文2〜3年＝1662〜63年）",
        ("WHIS-JP-034", "できた年", "1704"): "前の文に1704年の2月に始まったとある",
        ("WHIS-JP-036", "工期", "6"): "半年間", ("WHIS-JP-040", "工期", "36"): "三年間", ("WHIS-JP-041", "工期", "12"): "一年間",
        ("WHIS-JP-060", "工期", "8"): "1864年9月から1865年4月まで",
    }

    def test_months_are_written_naturally(self):
        import facts_page as fp
        self.assertEqual([fp.months(m) for m in (3, 12, 42, 1560, 14)], ["3か月", "1年", "3年半", "130年", "1年2か月"])
        self.assertEqual(fp.span({"lo": 5, "hi": 6, "calc": False}), "5〜6か月")
        self.assertEqual(fp.span({"lo": 1560, "hi": 2400, "calc": False}), "130〜200年")
        self.assertEqual(fp.span({"lo": 12, "hi": 12, "calc": True}), "約1年")

    def test_sources_that_disagree_are_shown_as_a_range(self):
        # 曽代用水：工期は「10年」、年の差は 1663〜1669年の6年。幅で示し、食い違いの表にも載せる
        import facts_page as fp
        facts = conv.load_rows(str(ROOT / "data" / "facts.csv"))
        w = [w for w in fp.works(facts) if w["id"] == "WHIS-JP-011"]
        self.assertEqual([fp.span(x) for x in w], ["6〜10年"])
        self.assertIn(("WHIS-JP-011", "工期", "", ""), [k for k, _ in fp.conflicts(facts)])
        # 「延べ」は、資料にそう書いてあるときだけ付ける
        for f in facts:
            if f["unit"] == "人":
                self.assertEqual(fp.show(f).startswith("延べ"), "延べ" in f["quote_ja"], f["quote_ja"])

    def test_quotation_check_ignores_only_notation(self):
        import check_facts
        self.assertEqual(check_facts.normalize("延⻑ ８，５００ｍ の水路、"), check_facts.normalize("延長8,500mの水路"))
        self.assertNotEqual(check_facts.normalize("8,500m"), check_facts.normalize("8,600m"))
        # 画像に付いた説明文（alt）も照合に使い、本文の文は切れない
        page = '<p>長さは<b>5</b>km<img src="a.png" alt="今も約652ヘクタール">です</p>'.encode()
        text = check_facts.normalize(check_facts.text_of(page, ""))
        self.assertIn("長さは5kmです", text)
        self.assertIn("今も約652ヘクタール", text)

    def test_origins_and_caretakers_are_valid(self):
        import origins_page
        people, (origins, caretakers) = load_builders()[0], load_origins()
        self.assertEqual(origins_page.validate(load_rows(), people, origins, caretakers), [])
        bad = [dict(origins[0], origin="殿様", source_url="")] + origins[1:-1]      # 知らない分け方・出典なし・1施設足りない
        text = "\n".join(origins_page.validate(load_rows(), people, bad, caretakers))
        for word in ("殿様", "出典", "足りない"):
            self.assertIn(word, text)

    def test_tables_have_no_problems(self):
        # 役割・出典・確かさがそろっているか、全施設に「造った人」か「名前がない記録」のどちらかがあるか
        self.assertEqual(conv.validate_builders(load_rows(), *load_builders()), [])

    def test_validation_finds_mistakes(self):
        # 確かめる仕組みそのものが、まちがいを見つけられるか
        people, builders, unknown = load_builders()
        bad = [dict(builders[0], role="build", source_url="")] + builders[1:]
        text = "\n".join(conv.validate_builders(load_rows(), people, bad, unknown[1:]))
        self.assertIn("role『build』", text)
        self.assertIn("出典", text)
        self.assertIn(unknown[0]["id"], text)

    def test_wikidata_items_are_used_once(self):
        q = [p["wikidata_qid"] for p in load_builders()[0] if p["wikidata_qid"]]
        self.assertEqual(len(q), len(set(q)))

    def test_life_years_are_in_order(self):
        for p in load_builders()[0]:
            if p["birth_year"] and p["death_year"]:
                with self.subTest(person=p["name_ja"]):
                    self.assertTrue(15 <= int(p["death_year"]) - int(p["birth_year"]) <= 100)

    def test_endless_redirect_is_not_counted_as_open(self):
        # 自動の確認を断るサイトは、同じURLへの転送をくり返し、urllib は 302 の HTTPError を出す（愛知県。2027-01-02 に確認）
        import urllib.error
        import check_links as c

        def refuse(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 302, "redirect loop", {}, None)
        status, note = c.check("https://example.com/a.pdf", refuse)
        self.assertEqual(status, 302)
        self.assertIn("転送", note)

        with tempfile.TemporaryDirectory() as d, mock.patch.object(c, "ROOT", Path(d)), \
                mock.patch.object(c, "collect", lambda: [("出典", "https://example.com/a.pdf", "WHIS-JP-001")]), \
                mock.patch.dict(sys.modules, {"wikidata_sync": mock.Mock(), "farmland_links": mock.Mock()}):
            c.main(opener=refuse, sleep=0)
            self.assertEqual(conv.load_rows(str(Path(d) / "docs" / "link_report.csv"))[0]["ok"], "0")

    def test_browser_checked_urls_are_still_in_use(self):
        import check_links as c
        used = {u for _, u, _ in c.collect()}   # 消えたと記録した出典は含まれない
        for r in conv.load_rows(str(ROOT / "data" / "browser_checked.csv")):
            with self.subTest(url=r["url"]):
                self.assertIn(r["url"], used)

    def test_farmland_links_match_municipality_codes(self):
        code = {r["id"]: r["municipality_code"] for r in conv.load_rows(str(ROOT / "data" / "address_links.csv"))}
        for r in conv.load_rows(str(ROOT / "data" / "farmland_links.csv")):
            with self.subTest(id=r["id"]):
                self.assertEqual(r["area_uri"], "https://lod.furrow.land/id/area/" + code[r["id"]])

    def test_parse_farmland_response(self):
        import farmland_links as f
        # 2027-01-02 に農地取引価格LOD の SPARQL で実際に得た結果の一部
        res = json.loads((ROOT / "tests" / "fixtures" / "farmland_20270102.json").read_text(encoding="utf-8"))
        rows = f.parse(res, {"WHIS-JP-001": "02206", "WHIS-JP-003": "14382", "WHIS-JP-035": "43101"}, "2027-01-02")
        self.assertEqual([r["id"] for r in rows], ["WHIS-JP-001", "WHIS-JP-003"])   # 相手に項目がない熊本市中央区は行を作らない
        self.assertEqual(rows[0]["median_price_yen_per_10a"], "147059")
        self.assertEqual(rows[1]["rice_people_ratio"], "")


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
        cls.people, cls.builders, cls.unknown = load_builders()
        cls.origins, cls.caretakers = load_origins()
        cls.facts = conv.load_rows(str(ROOT / "data" / "facts.csv"))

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
        self.assertEqual(nums["sources"], str(len({u.strip() for r in self.rows for u in r["source_url"].split("|") if u.strip()}
                                              | {b["source_url"] for b in self.builders + self.unknown}
                                              | {x["source_url"] for x in self.origins + self.caretakers + self.facts})))
        self.assertEqual(nums["named"], str(len({b["id"] for b in self.builders})))
        self.assertEqual(nums["persons"], str(sum(1 for p in self.people if p["kind"] == "人")))
        self.assertIn("CC BY-SA 3.0", text)   # はじめの写真の撮影者とライセンスを必ず書く
        self.assertIn("masamic", text)

    def test_every_own_uri_opens(self):
        # このデータで作った URI（施設・座標・人物・語彙など）が、すべて公開するページかファイルにつながるか
        import build_site
        from rdflib import Graph
        for name in ("whis_japan.ttl", "people.ttl", "void.ttl", "quality.ttl"):
            with self.subTest(file=name):
                n, problems = build_site.own_uri_problems(Graph().parse(DOCS / name, format="turtle"), self.base, DOCS)
                self.assertGreater(n, 0)
                self.assertEqual(problems, [])

    def test_people_page_has_everyone(self):
        text = (DOCS / "people.html").read_text(encoding="utf-8")
        ids = re.findall(r'class="who" id="(WHIS-P-\d{3})"', text)
        self.assertEqual(sorted(ids), sorted(p["person_id"] for p in self.people))
        for u in self.unknown:
            self.assertIn(u["note_ja"], text)
        ld = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', text, re.S)[1])
        self.assertEqual(len(ld["@graph"]), len(self.people))

    def test_origins_page_matches_data(self):
        # 図の四角の数・はじめのページの数が、表から数え直した数と合っているか
        text = (DOCS / "origins.html").read_text(encoding="utf-8")
        care = {c["id"]: c for c in self.caretakers}
        ruler = [o["id"] for o in self.origins if o["origin"] == "治める側"]
        kept = [i for i in ruler if care[i]["caretaker_type"] in ("農家の団体", "農家の団体と行政・住民", "地元の住民") and care[i]["evidence"] == "記載"]
        known = [o for o in self.origins if o["origin"] != "不明"]
        local = [o for o in self.origins if o["origin"] == "地元"]
        self.assertEqual(len(re.findall(r'<li><a class="s-', text)), len(self.rows))
        first = text.split('<div class="row">')[1]
        self.assertEqual((first.count('class="s-'), first.count('class="s-told"')), (len(ruler), len(kept)))
        self.assertIn(f"そのうち少なくとも{len(kept)}施設は", text)
        nums = dict(re.findall(r'<span data-n="(\w+)">(\d+)</span>', (DOCS / "index.html").read_text(encoding="utf-8")))
        self.assertEqual([nums[k] for k in ("ruler", "rulerkept", "known", "local")],
                         [str(len(x)) for x in (ruler, kept, known, local)])
        for o in self.origins:
            self.assertIn(o["basis_ja"], text)

    def test_facts_page_matches_data(self):
        # 図の行の数・はじめのページの数・施設ページの目印・RDF の数が、表から数え直した数と合っているか
        from rdflib import Graph, URIRef
        import facts_page as fp
        text, works = (DOCS / "facts.html").read_text(encoding="utf-8"), fp.works(self.facts)
        self.assertEqual(text.count('<a class="wk"'), len(works))
        fast = [w for w in works if w["hi"] <= 12 and not w["calc"]]
        slow = [w for w in works if w["lo"] >= 120]
        self.assertIn(f"1年以内に終えたと資料に書かれているものが{len(fast)}、10年以上かかったものが{len(slow)}ありました", text)
        nums = dict(re.findall(r'<span data-n="(\w+)">(\d+)</span>', (DOCS / "index.html").read_text(encoding="utf-8")))
        self.assertEqual([nums[k] for k in ("facts", "works", "fast", "slow")], [str(len(x)) for x in (self.facts, works, fast, slow)])
        for f in self.facts:
            page = (DOCS / "resource" / f"{f['id']}.html").read_text(encoding="utf-8")
            self.assertIn(f'id="fact-{f["no"]}"', page)
        g = Graph().parse(DOCS / "whis_japan.ttl", format="turtle")
        self.assertEqual(len(set(g.subject_objects(URIRef(self.base + "ontology#sourcedValue")))), len(self.facts))

    def test_lead_facts_are_in_the_data(self):
        # ページの最初の文（拾ヶ堰 15km・3か月、上江用水路 26km・130年、どちらも農家の団体が守る）が、表と合っているか
        have = {(f["id"], f["kind"], f["value"]) for f in self.facts}
        for x in [("WHIS-JP-019", "工期", "3"), ("WHIS-JP-019", "長さ", "15"), ("WHIS-JP-010", "工期", "1560"), ("WHIS-JP-010", "長さ", "26"),
                  ("WHIS-JP-026", "工期", "2"), ("WHIS-JP-034", "工期", "8"), ("WHIS-JP-060", "工期", "8"),
                  ("WHIS-JP-034", "かんがい面積", "4000"), ("WHIS-JP-034", "かんがい面積", "226"), ("WHIS-JP-017", "かんがい面積", "1700"),
                  ("WHIS-JP-017", "かんがい面積", "340"), ("WHIS-JP-016", "かんがい面積", "3000"), ("WHIS-JP-016", "かんがい面積", "9570")]:
            self.assertIn(x, have)
        care = {c["id"]: c for c in self.caretakers}
        for i in ("WHIS-JP-019", "WHIS-JP-010"):
            self.assertEqual((care[i]["caretaker_type"], care[i]["evidence"]), ("農家の団体", "記載"))

    def test_origins_query_gives_same_numbers(self):
        # RDF に書いた分け方を SPARQL で数えても、表と同じになるか
        from rdflib import Graph
        g = Graph().parse(DOCS / "whis_japan.ttl", format="turtle")
        q = f"""PREFIX w: <{self.base}ontology#> SELECT (COUNT(DISTINCT ?s) AS ?n) WHERE {{
            ?s w:origin/w:originType w:origin-ruler ; w:caretaking ?c . ?c w:caretakerEvidence "記載"@ja ; w:caretakerType ?t .
            FILTER(?t != w:care-prefecture) }}"""
        care = {c["id"]: c for c in self.caretakers}
        want = sum(1 for o in self.origins if o["origin"] == "治める側" and care[o["id"]]["evidence"] == "記載" and care[o["id"]]["caretaker_type"] != "県")
        self.assertEqual(int(next(iter(g.query(q)))[0]), want)

    def test_front_page_stories_match_data(self):
        # はじめのページの人物の名前とリンク先が、データの名前と合っているか
        text = (DOCS / "index.html").read_text(encoding="utf-8")
        name = {p["person_id"]: p["name_ja"] for p in self.people}
        links = re.findall(r'<a href="people\.html#(WHIS-P-\d{3})">([^<$]+)</a>', text)
        self.assertGreaterEqual(len(links), 4)
        for pid, label in links:
            self.assertEqual(name[pid], label)
        pairs = {(b["person_id"], b["id"]) for b in self.builders}
        for pid, fid in re.findall(r'<h3><a href="people\.html#(WHIS-P-\d{3})">.*?</h3><p>.*?resource/(WHIS-JP-\d{3})\.html', text):
            self.assertIn((pid, fid), pairs)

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
