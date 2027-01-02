#!/usr/bin/env python3
"""
世界かんがい施設遺産（日本）CSV → RDF(Turtle) / GeoJSON 変換スクリプト

使い方:
  pip install rdflib
  python csv_to_rdf.py --csv ../data/whis_japan.csv \
      --base https://YOUR_GITHUB_NAME.github.io/whis-lod/ \
      --prefqid ../data/prefecture_qid.csv \
      --out-ttl ../data/whis_japan.ttl \
      --out-geojson ../viewer/whis_japan.geojson

方針:
- owl:sameAs（Wikidataとの同一関係）は verified=1 の行だけに付ける。
- 遺産の一部分（構成施設）だけが Wikidata にある場合は wikidata_related に QID を書き（複数は ; 区切り）、
  schema:hasPart で結ぶ（同一ではないので sameAs にはしない）。
- 水源の川・湖が Wikidata にあるときは water_source_river_qid に QID を書き（複数は ; 区切り）、
  whis:waterSource で Wikidata の IRI に結ぶ。名前は whis:waterSourceName に必ず残す。
  （自動で候補を探しても、本人が確かめるまでは「同じもの」とは言わない）
- 座標がない行も RDF には出す。GeoJSON（地図用）には座標がある行だけ出す。
- 語彙は schema.org / GeoSPARQL / W3C Basic Geo / DCMI / DCAT / PROV-O を使い、
  足りない分だけ独自語彙 whis: を最小限で定義する。
- 施設・人物・座標など、このデータで作る URI は、すべてブラウザで開ける形にする（# より前が公開しているページになる）。
- 造った人（計画・設計・工事・命令・改修などで関わった人）は、data/people.csv（人物）と data/builders.csv（施設との関わり。
  1件ごとに出典つき）に書き、prov:qualifiedAttribution で結ぶ。資料に名前がない施設は data/builders_unknown.csv に書く。
- だれが始めたかは data/origins.csv、いまだれが守っているかは data/caretakers.csv に書く（scripts/origins_page.py）。
- 工期・長さ・面積など、資料に書かれた数字は data/facts.csv に1行1つずつ書く（scripts/facts_page.py）。
"""
import argparse
import os
import re
import csv
import json
import sys
from pathlib import Path

from rdflib import Graph, Literal, Namespace, URIRef, BNode
from rdflib.namespace import RDF, RDFS, OWL, XSD, DCTERMS, DCAT, SKOS

SCHEMA = Namespace("https://schema.org/")
GEO = Namespace("http://www.opengis.net/ont/geosparql#")
WGS = Namespace("http://www.w3.org/2003/01/geo/wgs84_pos#")
WD = Namespace("http://www.wikidata.org/entity/")
AGROVOC = Namespace("http://aims.fao.org/aos/agrovoc/")

# 施設の種類（SKOS の概念）。国際的な語彙とのつながり：
#  - AGROVOC（国連食糧農業機関 FAO の多言語シソーラス）
#  - Wikidata のクラス
# どの概念に当たるかは 2026-11-23 に AGROVOC の検索API・Wikidata の項目（ラベル・説明・上位クラス）を見て作成者が判断した。
# 意味の範囲が完全には同じと言えないものは closeMatch、相手の方が広いものは broadMatch にしている。
FACILITY_TYPE_CONCEPTS = {
    # 種類: (IRIの末尾, 英語名, 説明, [(関係, 相手のIRI), ...])
    "水路": ("canal", "irrigation canal",
             "水源から田畑へ水を運ぶ水路（トンネル・水路橋などを含む）。",
             [("closeMatch", AGROVOC["c_25340"]), ("exactMatch", WD["Q2935978"])]),
    "用水群": ("irrigation-system", "irrigation system",
               "取水施設・水路・ため池などがまとまって一つの用水の仕組みになっているもの。",
               [("closeMatch", AGROVOC["c_25332"]), ("closeMatch", WD["Q6129871"])]),
    "ため池": ("tameike", "irrigation reservoir (tameike)",
               "主に農業用水のために水をためる人工の池。",
               [("broadMatch", AGROVOC["c_8324"]), ("exactMatch", WD["Q112083751"])]),
    "堰": ("weir", "weir",
           "川をせき止めて水位を上げ、用水路へ水を取り入れる施設。",
           [("closeMatch", AGROVOC["c_8352"]), ("exactMatch", WD["Q1066997"])]),
    "揚水機場": ("pumping-station", "pumping station",
                 "ポンプで水をくみ上げて用水路へ送る施設。",
                 [("closeMatch", AGROVOC["c_535a6d71"]), ("closeMatch", WD["Q446013"])]),
}

# 造った人の役割（SKOS の概念）
BUILDER_ROLES = {
    # 記号: (日本語, 英語, 説明)
    "plan": ("計画・提案", "planning", "水を引くことを考え、計画をたてたり、願い出たりした。"),
    "design": ("設計", "design", "測量や設計をした。"),
    "construction": ("工事", "construction", "工事を指揮して造った。または、造る事業を進めた。"),
    "order": ("命令・許可", "commission or permission", "領主などとして、造ることを命じた、または許した。"),
    "rebuild": ("改修・拡張", "rebuilding or extension", "すでにあった施設を、直した、広げた、または築き直した。"),
    "prerequisite": ("きっかけの工事", "related prior works", "施設が造られるきっかけになった、別の工事に取り組んだ。"),
}
CERTAINTY = {"記載", "伝承"}   # 記載＝資料が事実として書いている。伝承＝資料が「といわれる」「とされる」などと書いている

# 標高を求めた標高タイル（地理院タイル）
DEM_TILES = {
    "DEM1A": "https://cyberjapandata.gsi.go.jp/xyz/dem1a_png/{z}/{x}/{y}.png",
    "DEM5A": "https://cyberjapandata.gsi.go.jp/xyz/dem5a_png/{z}/{x}/{y}.png",
    "DEM5B": "https://cyberjapandata.gsi.go.jp/xyz/dem5b_png/{z}/{x}/{y}.png",
    "DEM5C": "https://cyberjapandata.gsi.go.jp/xyz/dem5c_png/{z}/{x}/{y}.png",
    "DEM10B": "https://cyberjapandata.gsi.go.jp/xyz/dem_png/{z}/{x}/{y}.png",
}

# JIS X 0401 都道府県コード（ISO 3166-2:JP の数字部分と同じ）
PREF_CODE = {
    "北海道": "01", "青森県": "02", "岩手県": "03", "宮城県": "04", "秋田県": "05",
    "山形県": "06", "福島県": "07", "茨城県": "08", "栃木県": "09", "群馬県": "10",
    "埼玉県": "11", "千葉県": "12", "東京都": "13", "神奈川県": "14", "新潟県": "15",
    "富山県": "16", "石川県": "17", "福井県": "18", "山梨県": "19", "長野県": "20",
    "岐阜県": "21", "静岡県": "22", "愛知県": "23", "三重県": "24", "滋賀県": "25",
    "京都府": "26", "大阪府": "27", "兵庫県": "28", "奈良県": "29", "和歌山県": "30",
    "鳥取県": "31", "島根県": "32", "岡山県": "33", "広島県": "34", "山口県": "35",
    "徳島県": "36", "香川県": "37", "愛媛県": "38", "高知県": "39", "福岡県": "40",
    "佐賀県": "41", "長崎県": "42", "熊本県": "43", "大分県": "44", "宮崎県": "45",
    "鹿児島県": "46", "沖縄県": "47",
}

# 農水省資料の対象施設区分（ダム、ため池等、堰・分水施設、水路、排水施設、古い水車 など）
FACILITY_TYPES = {"ダム", "ため池", "堰", "分水施設", "水路", "排水施設", "水車", "揚水機場", "用水群", "その他"}


def load_pref_qids(path):
    """prefecture_qid.csv（列: prefecture,qid）を読む。なければ空。"""
    if not path or not Path(path).exists():
        return {}
    out = {}
    with open(path, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r.get("qid"):
                out[r["prefecture"]] = r["qid"].strip()
    return out


def parse_float(s):
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def split_qids(s):
    """wikidata_related は「;」区切りで複数可。"""
    return [q.strip() for q in (s or "").replace("；", ";").split(";") if q.strip()]


def split_urls(s):
    """source_url は「 | 」区切りで複数可。"""
    return [u.strip() for u in (s or "").split("|") if u.strip()]


def validate(rows):
    """データの穴と矛盾を一覧にする（止めずに警告だけ出す）。"""
    problems = []
    ids = set()
    for r in rows:
        rid = r["id"]
        if rid in ids:
            problems.append(f"{rid}: id が重複しています")
        ids.add(rid)
        if r["prefecture"] not in PREF_CODE:
            problems.append(f"{rid}: 都道府県名が不正です（{r['prefecture']}）")
        lat, lon = parse_float(r.get("lat")), parse_float(r.get("lon"))
        if (lat is None) != (lon is None):
            problems.append(f"{rid}: lat と lon の片方だけが入っています")
        if lat is not None and not (20 <= lat <= 46 and 122 <= lon <= 154):
            problems.append(f"{rid}: 座標が日本の範囲外です（{lat},{lon}）")
        y = r.get("registered_year", "")
        if not (y.isdigit() and 2014 <= int(y) <= 2100):
            problems.append(f"{rid}: registered_year が不正です（{y}）")
        for q in split_qids(r.get("wikidata_related")):
            if not re.fullmatch(r"Q\d+", q):
                problems.append(f"{rid}: wikidata_related の形が正しくありません（{q}）")
        for q in split_qids(r.get("water_source_river_qid")):
            if not re.fullmatch(r"Q\d+", q):
                problems.append(f"{rid}: water_source_river_qid の形が正しくありません（{q}）")
        if r.get("wikidata_qid") and r.get("wikidata_qid") in split_qids(r.get("wikidata_related")):
            problems.append(f"{rid}: 同じQIDが wikidata_qid と wikidata_related の両方にあります")
        if r.get("verified") == "1" and not r.get("wikidata_qid"):
            problems.append(f"{rid}: verified=1 なのに wikidata_qid が空です")
        by = r.get("built_year", "")
        if by and not by.isdigit():
            problems.append(f"{rid}: built_year は西暦の整数で（{by}）")
        elif by and y.isdigit() and int(y) - int(by) < 100:
            problems.append(f"{rid}: 登録基準（建設から100年以上）と矛盾します（built {by} / registered {y}）")
        if by and not r.get("built_year_basis"):
            problems.append(f"{rid}: built_year の根拠（built_year_basis）が空です")
        basis = r.get("built_year_basis", "")
        if by and (any(w in basis for w in ("資料記載", "頃", "ごろ", "約")) or re.search(r"\d\s*[〜~～]\s*\d", basis)):
            problems.append(f"{rid}: built_year_basis に、年が一つに決まらない表現か、何の年か分からない表現があります"
                            f"（{basis}）。年が一つに決まらないときは built_year を空にして built_period に書きます")
        if by and r.get("built_period"):
            problems.append(f"{rid}: built_period（建設時期）は built_year が空のときだけ使います")
        ft = r.get("facility_type", "")
        if ft and ft not in FACILITY_TYPES:
            problems.append(f"{rid}: facility_type『{ft}』は語彙にありません（{sorted(FACILITY_TYPES)}）")
    return problems


def validate_builders(rows, people, builders, unknown):
    """造った人の表（people.csv・builders.csv・builders_unknown.csv）の穴と矛盾を一覧にする。"""
    problems = []
    ids, pids = {r["id"] for r in rows}, [p["person_id"] for p in people]
    name = {p["person_id"]: p["name_ja"] for p in people}
    if len(pids) != len(set(pids)):
        problems.append("people.csv: person_id が重複しています")
    for p in people:
        k = p["person_id"]
        if not re.fullmatch(r"WHIS-P-\d{3}", k):
            problems.append(f"{k}: person_id の形が正しくありません")
        if p["kind"] not in ("人", "組織"):
            problems.append(f"{k}: kind は「人」か「組織」で（{p['kind']}）")
        if p["wikidata_qid"] and not re.fullmatch(r"Q\d+", p["wikidata_qid"]):
            problems.append(f"{k}: wikidata_qid の形が正しくありません（{p['wikidata_qid']}）")
        for c in ("birth_year", "death_year"):
            if p[c] and not p[c].isdigit():
                problems.append(f"{k}: {c} は西暦の整数で（{p[c]}）")
        if (p["birth_year"] or p["death_year"]) and not p["life_source_url"].startswith("http"):
            problems.append(f"{k}: 生没年の出典（life_source_url）が空です")
    seen = set()
    for b in builders:
        k = f"{b['id']}・{b['person_name']}"
        if b["id"] not in ids:
            problems.append(f"{k}: 施設の id がありません")
        if name.get(b["person_id"]) != b["person_name"]:
            problems.append(f"{k}: people.csv の名前と合いません（{b['person_id']}）")
        if (b["id"], b["person_id"]) in seen:
            problems.append(f"{k}: 同じ施設と人物の行が2つあります")
        seen.add((b["id"], b["person_id"]))
        for r in b["role"].split(";"):
            if r not in BUILDER_ROLES:
                problems.append(f"{k}: role『{r}』は決めた役割にありません")
        if b["certainty"] not in CERTAINTY:
            problems.append(f"{k}: certainty は {sorted(CERTAINTY)} のどれか（{b['certainty']}）")
        if not b["what_ja"] or not b["source_url"].startswith("http"):
            problems.append(f"{k}: したこと（what_ja）か出典（source_url）が空です")
        if not (b["century"].isdigit() and 1 <= int(b["century"]) <= 21):
            problems.append(f"{k}: century（世紀）が正しくありません（{b['century']}）")
    for p in people:
        if p["person_id"] not in {b["person_id"] for b in builders}:
            problems.append(f"{p['person_id']} {p['name_ja']}: どの施設にもつながっていません")
    known, unk = {b["id"] for b in builders}, {u["id"] for u in unknown}
    if known & unk:
        problems.append(f"造った人の名前があるのに builders_unknown.csv にもある施設：{sorted(known & unk)}")
    if ids - known - unk:
        problems.append(f"造った人の名前も、名前がないという記録もない施設：{sorted(ids - known - unk)}")
    return problems


def load_rows(path):
    """CSV をそのまま行のリストで読む（なければ空）。"""
    if path and Path(path).exists():
        with open(path, encoding="utf-8-sig") as f:
            return list(csv.DictReader(f))
    return []


def load_optional_csv(path):
    """data/images.csv や data/external_links.csv（なければ空）を id ごとにまとめて読む。"""
    out = {}
    if path and Path(path).exists():
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                out.setdefault(r["id"], []).append(r)
    return out


def build_graph(rows, base, pref_qids, dataset_meta, images=None, extlinks=None, terrain=None, addrlinks=None,
                river_flow=None, wd_labels=None, people=None, builders=None, farmland=None, curriculum=None,
                origins=None, caretakers=None, facts=None):
    people, farmland, curriculum = people or [], farmland or {}, curriculum or []
    by_facility = {}
    for b in (builders or []):
        by_facility.setdefault(b["id"], []).append(b)
    addrlinks = addrlinks or {}
    river_flow = river_flow or []
    images = images or {}
    extlinks = extlinks or {}
    terrain = terrain or {}
    base = base.rstrip("/") + "/"
    RES = Namespace(base + "resource/")
    WHIS = Namespace(base + "ontology#")
    PROV = Namespace("http://www.w3.org/ns/prov#")
    FURROW = Namespace("https://lod.furrow.land/id/area/")

    def person_uri(pid):
        return URIRef(base + "people#" + pid)

    g = Graph()
    for p, ns in [("schema", SCHEMA), ("geo", GEO), ("wgs84", WGS), ("wd", WD), ("whis", WHIS),
                  ("res", RES), ("dcterms", DCTERMS), ("dcat", DCAT), ("owl", OWL), ("skos", SKOS),
                  ("agrovoc", AGROVOC)]:
        g.bind(p, ns)

    # --- 最小限の独自語彙 ---
    g.add((WHIS.HeritageIrrigationStructure, RDF.type, OWL.Class))
    g.add((WHIS.HeritageIrrigationStructure, RDFS.subClassOf, SCHEMA.LandmarksOrHistoricalBuildings))
    g.add((WHIS.HeritageIrrigationStructure, RDFS.label, Literal("世界かんがい施設遺産", lang="ja")))
    g.add((WHIS.HeritageIrrigationStructure, RDFS.label, Literal("World Heritage Irrigation Structure", lang="en")))
    for prop, ja, en, rng in [
        (WHIS.registeredYear, "登録年", "year of registration", XSD.gYear),
        (WHIS.builtYear, "建設年（何の年かは builtYearBasis に記載）", "year built", XSD.gYear),
        (WHIS.facilityType, "施設の種類", "facility type", XSD.string),
        (WHIS.waterSource, "水源（川・湖など。Wikidataにあれば IRI）", "water source (river, lake, etc.)", None),
        (WHIS.waterSourceName, "水源の名前（資料の表記）", "name of the water source as written in the sources", None),
        (WHIS.prefectureCode, "都道府県コード（ISO 3166-2:JP）", "prefecture code", XSD.string),
        (WHIS.irrigatedArea, "かんがい面積（ha）", "irrigated area (ha)", XSD.decimal),
        (WHIS.managedBy, "管理者", "managing organization", XSD.string),
        (WHIS.builtYearBasis, "建設年の根拠（着工・完成・供用開始など）", "basis of built year", XSD.string),
        (WHIS.builtPeriod, "建設時期（資料に西暦の年がないとき、資料の表現のまま。年に換算していない）",
         "construction period as worded in the source (used only when no exact year is given)", XSD.string),
        (WHIS.representativePoint, "代表地点（座標を取る場所の名前）", "representative point name", XSD.string),
        (WHIS.pointAddress, "代表地点の住所（国土地理院の逆ジオコーダで座標から求めた市区町村・大字）",
         "address of the representative point (reverse-geocoded by GSI)", XSD.string),
        (WHIS.facilityCategory, "施設の種類（SKOS の概念。AGROVOC・Wikidata とつながる）",
         "facility category (SKOS concept linked to AGROVOC and Wikidata)", SKOS.Concept),
        (WHIS.pointElevation, "代表地点の標高（m。東京湾平均海面からの高さ。地理院タイルの標高タイルから求めた目安）",
         "elevation of the representative point in metres above mean sea level (from GSI DEM tiles)", XSD.decimal),
        (WHIS.pointAddressArea, "代表地点がある大字・町丁目（住所LOD の IRI）",
         "address area (oaza/chome) of the representative point in Linked Open Addresses Japan", None),
        (WHIS.pointMunicipality, "代表地点がある市区町村（統計LOD の標準地域コード）",
         "municipality of the representative point (standard area code in e-Stat statistical LOD)", None),
        (WHIS.pointElevationSource, "標高を求めた数値標高モデル（DEM1A＝1mメッシュ・航空レーザ測量、DEM5A＝5mメッシュ など）",
         "digital elevation model used for the elevation", XSD.string),
        (WHIS.contributor, "造ることに関わった人・組織（計画・設計・工事・命令・改修など。役割と出典は prov:qualifiedAttribution）",
         "person or organization involved in creating the structure (see prov:qualifiedAttribution for role and source)", None),
        (WHIS.contribution, "その人がしたこと（資料をもとにまとめ直した文）", "what the person did, summarized from the source", None),
        (WHIS.contributionPeriod, "いつのことか（資料の年や時代）", "when it happened, as given in the source", None),
        (WHIS.certainty, "確かさ（記載＝資料が事実として書いている、伝承＝資料が「といわれる」などと書いている）",
         "certainty: stated as fact in the source, or reported as tradition", None),
        (WHIS.curriculumItem, "関係する学習指導要領の項目（学習指導要領LOD の IRI。つなぐ判断は作成者）",
         "related item of the Japanese Course of Study (linked by the dataset author)", None),
        (WHIS.farmlandArea, "代表地点がある市区町村の、農地取引価格LOD の項目（市区町村全体の値で、施設の受益地の値ではない）",
         "municipality of the representative point in the Farmland Price LOD Japan", None),
    ]:
        g.add((prop, RDF.type, RDF.Property))
        g.add((prop, RDFS.label, Literal(ja, lang="ja")))
        g.add((prop, RDFS.label, Literal(en, lang="en")))
        if rng is not None:
            g.add((prop, RDFS.range, rng))
    g.add((WHIS.contributor, RDFS.subPropertyOf, PROV.wasAttributedTo))
    g.add((WHIS.contributor, RDFS.subPropertyOf, DCTERMS.contributor))

    # --- 施設の種類（SKOS） ---
    scheme = WHIS["facilityTypeScheme"]
    g.add((scheme, RDF.type, SKOS.ConceptScheme))
    g.add((scheme, SKOS.prefLabel, Literal("世界かんがい施設遺産の施設の種類", lang="ja")))
    g.add((scheme, SKOS.prefLabel, Literal("Facility types of World Heritage Irrigation Structures", lang="en")))
    g.add((scheme, DCTERMS.source, URIRef("https://www.maff.go.jp/j/press/nousin/kaigai/attach/pdf/251201-1.pdf")))
    for ja, (slug, en, definition, matches) in FACILITY_TYPE_CONCEPTS.items():
        c = WHIS["type-" + slug]
        g.add((c, RDF.type, SKOS.Concept))
        g.add((c, SKOS.inScheme, scheme))
        g.add((c, SKOS.topConceptOf, scheme))
        g.add((scheme, SKOS.hasTopConcept, c))
        g.add((c, SKOS.prefLabel, Literal(ja, lang="ja")))
        g.add((c, SKOS.prefLabel, Literal(en, lang="en")))
        g.add((c, SKOS.definition, Literal(definition, lang="ja")))
        for rel, target in matches:
            g.add((c, getattr(SKOS, rel), target))

    # --- 造った人の役割（SKOS） ---
    roles = WHIS["builderRoleScheme"]
    g.add((roles, RDF.type, SKOS.ConceptScheme))
    g.add((roles, SKOS.prefLabel, Literal("造った人の役割", lang="ja")))
    g.add((roles, SKOS.prefLabel, Literal("Roles in creating the structures", lang="en")))
    for slug, (ja, en, definition) in BUILDER_ROLES.items():
        c = WHIS["role-" + slug]
        g.add((c, RDF.type, SKOS.Concept))
        g.add((c, RDF.type, PROV.Role))
        g.add((c, SKOS.inScheme, roles))
        g.add((c, SKOS.topConceptOf, roles))
        g.add((roles, SKOS.hasTopConcept, c))
        g.add((c, SKOS.prefLabel, Literal(ja, lang="ja")))
        g.add((c, SKOS.prefLabel, Literal(en, lang="en")))
        g.add((c, SKOS.definition, Literal(definition, lang="ja")))

    # --- 造った人（data/people.csv）。Wikidata は、名前に加えて説明・生没年・関わった施設が合うものだけを同じ人とした ---
    for p in people:
        u = person_uri(p["person_id"])
        g.add((u, RDF.type, SCHEMA.Organization if p["kind"] == "組織" else SCHEMA.Person))
        g.add((u, DCTERMS.identifier, Literal(p["person_id"])))
        g.add((u, SCHEMA.name, Literal(p["name_ja"], lang="ja")))
        g.add((u, RDFS.label, Literal(p["name_ja"], lang="ja")))
        for alt in [x.strip() for x in p["name_alt"].split(";") if x.strip()]:
            g.add((u, SCHEMA.alternateName, Literal(alt, lang="ja")))
        if p["position"]:
            g.add((u, SCHEMA.description, Literal(p["position"], lang="ja")))
        for col, prop in [("birth_year", SCHEMA.birthDate), ("death_year", SCHEMA.deathDate)]:
            if p[col]:
                g.add((u, prop, Literal(p[col].zfill(4), datatype=XSD.gYear)))
        if p["life_source_url"]:
            g.add((u, DCTERMS.source, URIRef(p["life_source_url"])))
        if p["wikidata_qid"]:
            g.add((u, OWL.sameAs, WD[p["wikidata_qid"]]))
    for c in curriculum:     # つなぐ先の項目の文（学習指導要領LOD、CC BY 4.0）
        g.add((URIRef(c["uri"]), RDFS.label, Literal(c["label_ja"], lang="ja")))

    # --- 水源の川がどこへ流れるか（Wikidata の「河口・流出先」P403 を写したもの。Wikidata は CC0） ---
    # 手元の SPARQL だけで「同じ水系の遺産」を調べられるようにする。data/river_flow.csv
    P403 = URIRef("http://www.wikidata.org/prop/direct/P403")
    g.bind("wdt", "http://www.wikidata.org/prop/direct/")
    for e in river_flow:
        a, b = WD[e["from_qid"]], WD[e["to_qid"]]
        g.add((a, P403, b))
        for q, lab in [(a, e.get("from_label")), (b, e.get("to_label"))]:
            if lab:
                g.add((q, RDFS.label, Literal(lab, lang="ja")))
    for x in (wd_labels or []):          # 水源の川・湖の Wikidata の日本語ラベル（CC0）
        g.add((WD[x["qid"]], RDFS.label, Literal(x["label_ja"], lang="ja")))

    # --- データセットのメタデータ（LODチャレンジの審査観点「開放性」「持続可能性」向け） ---
    ds = URIRef(base + "dataset")
    g.add((ds, RDF.type, DCAT.Dataset))
    g.add((ds, DCTERMS.title, Literal(dataset_meta["title_ja"], lang="ja")))
    g.add((ds, DCTERMS.title, Literal(dataset_meta["title_en"], lang="en")))
    g.add((ds, DCTERMS.license, URIRef(dataset_meta["license"])))
    g.add((ds, DCTERMS.creator, Literal(dataset_meta["creator"])))
    g.add((ds, DCTERMS.modified, Literal(dataset_meta["modified"], datatype=XSD.date)))
    for s in dataset_meta["sources"]:
        g.add((ds, DCTERMS.source, URIRef(s)))
    g.add((ds, DCAT.landingPage, URIRef(base)))
    if dataset_meta.get("doi"):   # 長期保存先（Zenodo）の DOI
        g.add((ds, DCTERMS.identifier, Literal("https://doi.org/" + dataset_meta["doi"])))
        g.add((ds, RDFS.seeAlso, URIRef("https://doi.org/" + dataset_meta["doi"])))
    # 版と来歴（W3C PROV-O）：このデータが何から、いつ、どのプログラムで作られたか
    g.bind("prov", PROV)
    g.add((ds, DCAT.version, Literal(dataset_meta["modified"])))
    for src in ["https://www.maff.go.jp/j/nousin/kaigai/ICID/his/abstruct.html",   # 農林水産省 登録施設の概要
                "https://maps.gsi.go.jp/development/ichiran.html",                 # 地理院タイル（標高・空中写真）
                "https://www.wikidata.org/", "https://commons.wikimedia.org/",
                "https://uedayou.net/loa/", "https://data.e-stat.go.jp/lodw/", "https://agrovoc.fao.org/",
                "https://w3id.org/jp-cos/", "https://lod.furrow.land/"]:
        g.add((ds, PROV.wasDerivedFrom, URIRef(src)))
    act = URIRef(base + "dataset#build")
    g.add((ds, PROV.wasGeneratedBy, act))
    g.add((act, RDF.type, PROV.Activity))
    g.add((act, RDFS.label, Literal("CSV から RDF・サイトを作り、SHACL でチェックする処理（lod.py build）", lang="ja")))
    g.add((act, PROV.endedAtTime, Literal(dataset_meta.get("generated") or dataset_meta["modified"],
                                           datatype=XSD.dateTime if "T" in (dataset_meta.get("generated") or "") else XSD.date)))
    code = URIRef("https://github.com/ysh17-hub/whis-lod")
    g.add((act, PROV.used, code))
    sha = os.environ.get("WHIS_SOURCE_COMMIT") or os.environ.get("GITHUB_SHA")
    if sha:   # どのコミット（データや作り方を最後に変えたコミット）から作ったかも記録する
        g.add((act, PROV.used, URIRef(f"https://github.com/ysh17-hub/whis-lod/commit/{sha}")))
    g.add((ds, DCTERMS.spatial, WD["Q17"]))  # 日本
    g.add((ds, DCTERMS.language, URIRef("http://id.loc.gov/vocabulary/iso639-1/ja")))
    for kw in ["世界かんがい施設遺産", "World Heritage Irrigation Structures", "かんがい", "農業水利", "ICID"]:
        g.add((ds, DCAT.keyword, Literal(kw, lang="en" if kw.isascii() else "ja")))
    for fname, mtype, fmt in [("whis_japan.ttl", "text/turtle", "Turtle"),
                              ("whis_japan.jsonld", "application/ld+json", "JSON-LD"),
                              ("whis_japan.geojson", "application/geo+json", "GeoJSON"),
                              ("whis_japan.csv", "text/csv", "CSV")]:
        dist = URIRef(base + fname + "#distribution")
        g.add((ds, DCAT.distribution, dist))
        g.add((dist, RDF.type, DCAT.Distribution))
        g.add((dist, DCAT.downloadURL, URIRef(base + fname)))
        g.add((dist, DCAT.mediaType, URIRef("https://www.iana.org/assignments/media-types/" + mtype)))
        g.add((dist, DCTERMS.format, Literal(fmt)))
        g.add((dist, DCTERMS.license, URIRef(dataset_meta["license"])))

    for r in rows:
        s = RES[r["id"]]
        g.add((s, RDF.type, WHIS.HeritageIrrigationStructure))
        g.add((s, DCTERMS.identifier, Literal(r["id"])))
        g.add((s, SCHEMA.name, Literal(r["name_ja"], lang="ja")))
        g.add((s, RDFS.label, Literal(r["name_ja"], lang="ja")))
        if r.get("name_en"):
            g.add((s, SCHEMA.name, Literal(r["name_en"], lang="en")))
            g.add((s, RDFS.label, Literal(r["name_en"], lang="en")))
        g.add((s, DCTERMS.isPartOf, ds))

        # 所在地
        pref = r["prefecture"]
        g.add((s, SCHEMA.addressRegion, Literal(pref, lang="ja")))
        if pref in PREF_CODE:
            g.add((s, WHIS.prefectureCode, Literal("JP-" + PREF_CODE[pref])))
        if pref in pref_qids:
            g.add((s, SCHEMA.containedInPlace, WD[pref_qids[pref]]))
        if pref in PREF_CODE:   # 統計LOD の都道府県の標準地域コード（2026-11-23、統計LOD の SPARQL で確認：C○○000-19700401）
            g.add((s, SCHEMA.containedInPlace, URIRef(f"http://data.e-stat.go.jp/lod/sac/C{PREF_CODE[pref]}000-19700401")))
        if r.get("municipality"):
            g.add((s, SCHEMA.addressLocality, Literal(r["municipality"], lang="ja")))

        # 年
        if r.get("registered_year"):
            g.add((s, WHIS.registeredYear, Literal(r["registered_year"], datatype=XSD.gYear)))
        if r.get("built_year"):
            g.add((s, WHIS.builtYear, Literal(r["built_year"].zfill(4), datatype=XSD.gYear)))
        if r.get("built_year_basis"):
            g.add((s, WHIS.builtYearBasis, Literal(r["built_year_basis"], lang="ja")))
        if r.get("built_period"):
            g.add((s, WHIS.builtPeriod, Literal(r["built_period"], lang="ja")))
        if r.get("representative_point"):
            g.add((s, WHIS.representativePoint, Literal(r["representative_point"], lang="ja")))
        if r.get("point_address"):
            g.add((s, WHIS.pointAddress, Literal(r["point_address"], lang="ja")))

        # 種類・水源・管理者・面積
        if r.get("facility_type"):
            g.add((s, WHIS.facilityType, Literal(r["facility_type"], lang="ja")))
            if r["facility_type"] in FACILITY_TYPE_CONCEPTS:
                g.add((s, WHIS.facilityCategory, WHIS["type-" + FACILITY_TYPE_CONCEPTS[r["facility_type"]][0]]))
        # 代表地点の住所の IRI（住所LOD）と市区町村（統計LOD の標準地域コード）。data/address_links.csv
        for al in addrlinks.get(r["id"], [])[:1]:
            if al.get("loa_uri"):
                g.add((s, WHIS.pointAddressArea, URIRef(al["loa_uri"])))
            if al.get("sac_uri"):
                g.add((s, WHIS.pointMunicipality, URIRef(al["sac_uri"])))
        # 代表地点がある市区町村の農地のデータ（農地取引価格LOD の IRI。data/farmland_links.csv）
        for fl in farmland.get(r["id"], [])[:1]:
            g.add((s, WHIS.farmlandArea, URIRef(fl["area_uri"])))
            g.add((URIRef(fl["area_uri"]), RDFS.label, Literal(fl["area_name"], lang="ja")))
        # 造った人（data/builders.csv）。1人ずつ、役割・したこと・いつ・確かさ・出典をつける
        for n, b in enumerate(by_facility.get(r["id"], []), 1):
            who, a = person_uri(b["person_id"]), URIRef(f"{s}#who-{n}")
            g.add((s, WHIS.contributor, who))
            g.add((s, PROV.qualifiedAttribution, a))
            g.add((a, RDF.type, PROV.Attribution))
            g.add((a, RDFS.label, Literal(f"{r['name_ja']}と{b['person_name']}", lang="ja")))
            g.add((a, PROV.agent, who))
            for role in b["role"].split(";"):
                g.add((a, PROV.hadRole, WHIS["role-" + role]))
            g.add((a, WHIS.contribution, Literal(b["what_ja"], lang="ja")))
            if b["period"]:
                g.add((a, WHIS.contributionPeriod, Literal(b["period"], lang="ja")))
            g.add((a, WHIS.certainty, Literal(b["certainty"], lang="ja")))
            g.add((a, DCTERMS.source, URIRef(b["source_url"])))
        if by_facility.get(r["id"]):   # 小学校4年の社会「地域の発展に尽くした先人」
            for c in curriculum:
                g.add((s, WHIS.curriculumItem, URIRef(c["uri"])))
        # 代表地点の標高（data/point_terrain.csv。地理院タイルの標高タイルから求めた値）
        # 座標を直したのに標高が古いままにならないよう、求めたときの座標が今の座標と同じときだけ使う
        for t in terrain.get(r["id"], [])[:1]:
            same_point = (t.get("lat") and parse_float(r.get("lat")) is not None
                          and abs(float(t["lat"]) - float(r["lat"])) < 1e-7 and abs(float(t["lon"]) - float(r["lon"])) < 1e-7)
            if not same_point:
                print(f"警告: {r['id']} の標高は前の座標で求めたものなので使いません（python scripts/terrain.py で計算し直せます）",
                      file=sys.stderr)
                continue
            if t.get("elevation_m"):
                g.add((s, WHIS.pointElevation, Literal(t["elevation_m"], datatype=XSD.decimal)))
                g.add((s, WHIS.pointElevationSource, Literal(t.get("elevation_dem", ""))))
        river_qids = split_qids(r.get("water_source_river_qid"))
        for q in river_qids:
            g.add((s, WHIS.waterSource, WD[q]))
        if r.get("water_source_river"):
            g.add((s, WHIS.waterSourceName, Literal(r["water_source_river"], lang="ja")))
            if not river_qids:
                g.add((s, WHIS.waterSource, Literal(r["water_source_river"], lang="ja")))
        if r.get("managing_org"):
            g.add((s, WHIS.managedBy, Literal(r["managing_org"], lang="ja")))
        area = parse_float(r.get("irrigated_area_ha"))
        if area is not None:
            g.add((s, WHIS.irrigatedArea, Literal(str(area), datatype=XSD.decimal)))

        # 座標（GeoSPARQL と W3C Basic Geo の両方。使う側のツールを選ばないように）
        lat, lon = parse_float(r.get("lat")), parse_float(r.get("lon"))
        if lat is not None and lon is not None:
            g.add((s, WGS.lat, Literal(str(lat), datatype=XSD.decimal)))
            g.add((s, WGS.long, Literal(str(lon), datatype=XSD.decimal)))
            # 座標のノードは # つきの URI にする（# より前が施設のページなので、そのまま開ける。
            # 2027-01-02 までは「…/WHIS-JP-001/geometry」で、どのページにもつながらず開けなかった）
            geom = URIRef(str(s) + "#geometry")
            g.add((s, GEO.hasGeometry, geom))
            g.add((geom, RDFS.label, Literal(f"{r['name_ja']}の代表地点の座標", lang="ja")))
            g.add((geom, RDF.type, GEO.Geometry))
            g.add((geom, GEO.asWKT, Literal(f"POINT({lon} {lat})", datatype=GEO.wktLiteral)))

        # 外部リンク
        if r.get("verified") == "1" and r.get("wikidata_qid"):
            g.add((s, OWL.sameAs, WD[r["wikidata_qid"]]))
        for q in split_qids(r.get("wikidata_related")):
            g.add((s, SCHEMA.hasPart, WD[q]))
        for u in split_urls(r.get("source_url")):
            g.add((s, DCTERMS.source, URIRef(u)))
        # 写真（Wikidata の P18 にある Wikimedia Commons の画像。作者とライセンスつき）
        for im in images.get(r["id"], []):
            img = URIRef(im["file_page"])
            g.add((s, SCHEMA.image, img))
            g.add((img, RDF.type, SCHEMA.ImageObject))
            g.add((img, SCHEMA.contentUrl, URIRef(im["image_url"])))
            g.add((img, SCHEMA.name, Literal(im["file"])))
            if im.get("artist"):
                g.add((img, SCHEMA.creditText, Literal(im["artist"])))
            if im.get("license_url"):
                g.add((img, SCHEMA.license, URIRef(im["license_url"])))
            elif im.get("license"):
                g.add((img, SCHEMA.license, Literal(im["license"])))
            g.add((img, SCHEMA.about, WD[im["qid"]]))
        # 外部データベース：遺産と「同じ施設」の Wikidata 項目にある外部ID（GeoNames、OpenStreetMap など）
        for ex in extlinks.get(r["id"], []):
            if ex.get("relation") == "same":
                g.add((s, RDFS.seeAlso, URIRef(ex["url"])))
        if r.get("note"):
            g.add((s, RDFS.comment, Literal(r["note"], lang="ja")))
    if origins and caretakers:     # だれが始め、いまだれが守っているか
        import origins_page
        origins_page.add_to_graph(g, base, rows, origins, caretakers)
    if facts:                     # 資料に書かれた数字
        import facts_page
        facts_page.add_to_graph(g, base, facts)
    return g


def build_geojson(rows):
    feats = []
    for r in rows:
        lat, lon = parse_float(r.get("lat")), parse_float(r.get("lon"))
        if lat is None or lon is None:
            continue
        props = {k: r.get(k, "") for k in
                 ["id", "name_ja", "name_en", "prefecture", "municipality", "registered_year",
                  "built_year", "built_year_basis", "built_period", "facility_type", "water_source_river", "managing_org",
                  "irrigated_area_ha", "representative_point", "point_address", "wikidata_qid", "wikidata_related",
                  "water_source_river_qid", "verified", "source_url", "note"]}
        feats.append({"type": "Feature", "geometry": {"type": "Point", "coordinates": [lon, lat]},
                      "properties": props})
    return {"type": "FeatureCollection", "features": feats}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--base", required=True, help="公開先のURL（例: https://yourname.github.io/whis-lod/）")
    ap.add_argument("--prefqid", default=None)
    ap.add_argument("--out-ttl", required=True)
    ap.add_argument("--out-geojson", required=True)
    ap.add_argument("--creator", default="【氏名またはハンドルネーム】")
    ap.add_argument("--modified", default="2026-12-31")
    ap.add_argument("--images", default=None)
    ap.add_argument("--extlinks", default=None)
    ap.add_argument("--terrain", default=None)
    ap.add_argument("--addrlinks", default=None)
    ap.add_argument("--riverflow", default=None)
    ap.add_argument("--wdlabels", default=None)
    ap.add_argument("--people", default=None)
    ap.add_argument("--builders", default=None)
    ap.add_argument("--farmland", default=None)
    ap.add_argument("--curriculum", default=None)
    ap.add_argument("--origins", default=None)
    ap.add_argument("--caretakers", default=None)
    ap.add_argument("--facts", default=None)
    ap.add_argument("--doi", default="", help="Zenodo などで付いた DOI（例：10.5281/zenodo.1234567）")
    a = ap.parse_args(argv)

    with open(a.csv, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))

    problems = validate(rows)
    n_coord = sum(1 for r in rows if parse_float(r.get("lat")) is not None)
    n_ver = sum(1 for r in rows if r.get("verified") == "1")
    print(f"行数: {len(rows)} / 座標あり: {n_coord} / Wikidata確認済み: {n_ver}")
    for p in problems:
        print("警告:", p, file=sys.stderr)

    meta = {
        "title_ja": "世界かんがい施設遺産（日本）Linked Open Data",
        "title_en": "World Heritage Irrigation Structures in Japan as Linked Open Data",
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "creator": a.creator,
        "modified": a.modified,
        "sources": sorted({u for r in rows for u in split_urls(r.get("source_url"))}),
        "doi": (a.doi or "").strip(),
    }
    g = build_graph(rows, a.base, load_pref_qids(a.prefqid), meta,
                    load_optional_csv(a.images), load_optional_csv(a.extlinks), load_optional_csv(a.terrain),
                    load_optional_csv(a.addrlinks), load_rows(a.riverflow),
                    load_rows(a.wdlabels), load_rows(a.people), load_rows(a.builders), load_optional_csv(a.farmland),
                    load_rows(a.curriculum), load_rows(a.origins), load_rows(a.caretakers), load_rows(a.facts))
    Path(a.out_ttl).parent.mkdir(parents=True, exist_ok=True)
    g.serialize(destination=a.out_ttl, format="turtle")
    Path(a.out_geojson).parent.mkdir(parents=True, exist_ok=True)
    with open(a.out_geojson, "w", encoding="utf-8") as f:
        json.dump(build_geojson(rows), f, ensure_ascii=False, indent=1)
    print(f"トリプル数: {len(g)} → {a.out_ttl}")
    print(f"GeoJSON → {a.out_geojson}")
    return 0 if not any("重複" in p or "不正" in p for p in problems) else 1


if __name__ == "__main__":
    sys.exit(main())
