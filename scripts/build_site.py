#!/usr/bin/env python3
"""
公開用サイト（GitHub Pages の docs/ フォルダ）を一式つくるスクリプト。

  python build_site.py --base https://【ユーザー名】.github.io/whis-lod/ --creator "【氏名またはハンドルネーム】"

つくるもの（すべて docs/ の中）:
  whis_japan.ttl / whis_japan.jsonld / whis_japan.geojson / whis_japan.csv  … データ本体
  resource/WHIS-JP-001.html …                                             … 施設ごとのページ（URIを開くと読める）
  ontology.html                                                           … 独自語彙 whis: の説明
  people.html / people.ttl                                                … 造った人（scripts/people_page.py）
  origins.html                                                            … だれが始め、いまだれが守っているか（scripts/origins_page.py）
  facts.html                                                              … 資料に書かれた工期・長さ・面積など（scripts/facts_page.py）
  index.html（地図）はリポジトリにあるものをそのまま使う

GitHub Pages は「/resource/WHIS-JP-001」へのアクセスに「resource/WHIS-JP-001.html」を返すので、
RDF の中の URI（https://…/resource/WHIS-JP-001）をブラウザで開くと、その施設のページが表示される。
各ページには schema.org の JSON-LD を埋め込み、検索エンジンや他のプログラムも読めるようにしている。
"""
import argparse
import csv
import html
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import csv_to_rdf as conv  # noqa: E402
import people_page as people_mod  # noqa: E402
import origins_page as origins_mod  # noqa: E402
import facts_page as facts_mod  # noqa: E402


def stable_nt(g):
    """N-Triples を行の順に並べて書く（毎回同じ順番になり、変更の差分が読みやすい）。"""
    lines = {ln for ln in g.serialize(format="nt").splitlines() if ln.strip()}
    return "\n".join(sorted(lines)) + "\n"


def stable_jsonld(g, **kw):
    """JSON-LD の中の並び順を毎回同じにして書く（@list の中の順番は意味があるので変えない）。"""
    def canon(x, key=None):
        if isinstance(x, dict):
            return {k: canon(v, k) for k, v in x.items()}
        if isinstance(x, list):
            items = [canon(v) for v in x]
            return items if key == "@list" else sorted(
                items, key=lambda v: json.dumps(v, ensure_ascii=False, sort_keys=True))
        return x
    return json.dumps(canon(json.loads(g.serialize(format="json-ld", **kw))), ensure_ascii=False, indent=1) + "\n"


def wikidata_crosscheck_current(rows):
    """data/wikidata_crosscheck.csv（Wikidata 側の値を取った記録）を、いまのデータの建設年・座標で比べ直す。
    データを直したあとに、古い値のまま比べてしまわないようにするため。"""
    import math
    cc = ROOT / "data" / "wikidata_crosscheck.csv"
    if not cc.exists():
        return None
    cur = {r["id"]: r for r in rows}
    out = []
    for x in conv.load_rows(str(cc)):
        r = cur.get(x["id"])
        if not r:
            continue
        x = dict(x, our_built_year=(r.get("built_year") or "").strip(), our_lat=r.get("lat", ""), our_lon=r.get("lon", ""))
        try:
            wlon, wlat = (float(v) for v in x["wd_coord"].split())
            la1, lo1, la2, lo2 = map(math.radians, (float(r["lat"]), float(r["lon"]), wlat, wlon))
            h = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
            x["distance_km"] = f"{2 * 6371.0088 * math.asin(math.sqrt(h)):.2f}"
        except (KeyError, ValueError, TypeError):
            x["distance_km"] = ""
        out.append(x)
    return out


def wikidata_status(rows):
    """docs/wikidata_backlinks.csv（scripts/wikidata_sync.py が毎月書く）を読み、件数と、まだつないでいない項目を返す。"""
    wd = ROOT / "docs" / "wikidata_backlinks.csv"
    if not wd.exists():
        return None
    xs = conv.load_rows(str(wd))
    ours = {r["id"]: (r.get("wikidata_qid") or "").strip() for r in rows}
    back = [x for x in xs if x.get("facility_id")]
    pending = [x for x in back for f in x["facility_id"].split(";") if f in ours and ours[f] != x["qid"]]
    return {"jp_whis": sum(1 for x in xs if x.get("whis") == "1" and x.get("japan") == "1"),
            "facilities": len({f for x in back for f in x["facility_id"].split(";") if f}),
            "items": len(back), "pending": pending,
            "checked": max((x.get("retrieved", "") for x in xs), default="")}


def link_report_current():
    """リンク健康診断の結果（docs/link_report.csv）のうち、いまのデータにあるURLだけを返す。
    あわせて、いまのデータにあるのに診断結果にないURL（診断のあとに加えたもの）の数も返す。
    データから外したURLや、公開元で消えたと記録したURL（data/source_status.csv）は数えない。"""
    lr = ROOT / "docs" / "link_report.csv"
    if not lr.exists():
        return None, 0
    import check_links  # 同じフォルダの scripts/check_links.py（URLの集め方を共通にする）
    cur = {u for _, u, _ in check_links.collect()}
    rep = [x for x in conv.load_rows(str(lr)) if x.get("url") in cur]
    return rep, len(cur - {x["url"] for x in rep})

ONTOLOGY_TERMS = [
    ("HeritageIrrigationStructure", "クラス", "世界かんがい施設遺産に登録された施設。schema:LandmarksOrHistoricalBuildings のサブクラス。"),
    ("registeredYear", "xsd:gYear", "ICID（国際かんがい排水委員会）による登録年。"),
    ("builtYear", "xsd:gYear", "建設年。着工・完成・供用開始のどれかは builtYearBasis に書く。"),
    ("builtYearBasis", "文字列", "builtYear の根拠（着工・完成・供用開始・資料記載年など）。"),
    ("builtPeriod", "文字列", "建設時期。資料に西暦の年がない施設について、資料の表現のまま記録したもの（例：「およそ400年前に建設」「4世紀前半に築造」）。年への換算はしていない。builtYear がある施設には使わない。"),
    ("facilityType", "文字列", "施設の種類（水路・ため池・堰・用水群・揚水機場）。農林水産省が示す対象施設の例（ダム、ため池などの貯水施設、堰・分水施設、水路など）を参考に作成者が分類した。"),
    ("waterSource", "Wikidataの項目（なければ文字列）", "水源の川・湖など。Wikidata に同じ川・湖の項目があるときは、その IRI で示す（複数あり得る）。"),
    ("waterSourceName", "文字列", "水源の名前を資料の表記のまま記録したもの（例：奥入瀬川（十和田湖））。"),
    ("prefectureCode", "文字列", "都道府県コード（ISO 3166-2:JP 形式、例: JP-04）。"),
    ("irrigatedArea", "xsd:decimal", "いまのかんがい面積（ha）。資料の差が1割より大きいものは空欄にした。昔の値や、資料ごとの値は sourcedValue にある。"),
    ("managedBy", "文字列", "管理者（土地改良区など）。"),
    ("representativePoint", "文字列", "座標を取った代表地点の名前（取水口・堰・池など）。"),
    ("facilityCategory", "SKOS の概念", "施設の種類を、下の「施設の種類（SKOS）」の概念で表したもの。国連食糧農業機関（FAO）の多言語シソーラス AGROVOC と Wikidata のクラスにつながる。"),
    ("pointElevation", "数値（m）", "代表地点の標高（東京湾平均海面からの高さ）。国土地理院の標高タイル（地理院タイル）で、細かいものから順に 1mメッシュ（DEM1A）→5mメッシュ（DEM5A→DEM5B→DEM5C）→10mメッシュ（DEM10B）の値を使った（地理院地図の標高表示と同じ順）。池や川の上の点は水面の高さになる。目安の値。"),
    ("pointAddressArea", "IRI（住所LOD）", "代表地点がある大字・町丁目を表す、住所LOD（Linked Open Addresses Japan）の IRI。住所LODに大字の項目がないときは市区町村の IRI。"),
    ("pointMunicipality", "IRI（統計LOD）", "代表地点がある市区町村を表す、統計LOD（政府統計の総合窓口 e-Stat）の標準地域コードの IRI。人口などの統計とつなげられる。"),
    ("pointElevationSource", "文字列", "標高を求めた数値標高モデルの種類（DEM1A＝航空レーザ測量の1mメッシュ、DEM5A＝5mメッシュ、DEM10B＝10mメッシュ など）。"),
    ("pointAddress", "文字列", "代表地点の座標がある場所の住所（市区町村・大字）。国土地理院の逆ジオコーダで座標から求めた。川の上の堰などは、隣の市町村になることがある。"),
    ("contributor", "IRI（人物・組織）", "造ることに関わった人や組織。計画・設計・工事・命令・改修などを含む。役割、したこと、いつ、出典は、prov:qualifiedAttribution の先（prov:Attribution）に1人ずつ書く。dcterms:contributor と prov:wasAttributedTo のサブプロパティ。"),
    ("contribution", "文字列", "その人がしたこと。資料をもとにまとめ直した文（prov:Attribution につく）。"),
    ("contributionPeriod", "文字列", "いつのことか。資料の年や時代のまま（prov:Attribution につく）。"),
    ("certainty", "「記載」か「伝承」", "資料が事実として書いていれば「記載」、「といわれる」「とされる」などと書いていれば「伝承」（prov:Attribution につく）。"),
    ("curriculumItem", "IRI（学習指導要領LOD）", "関係する学習指導要領の項目。造った人の名前がわかる施設を、小学校4年社会の「地域の発展に尽くした先人」につなぐ。つなぐ判断は作成者による。"),
    ("farmlandArea", "IRI（農地取引価格LOD）", "代表地点がある市区町村を表す、農地取引価格LOD の IRI。農地の取引価格や米の収量とつなげられる。値は市区町村全体のもので、施設の受益地の値ではない。"),
    ("origin", "prov:Activity", "始まり。だれが始めたかの種類（originType）・根拠（originBasis）・確かさ・関わった人（prov:wasAssociatedWith）・出典を、つないだ先に書く。"),
    ("originType", "SKOS の概念", "始めた側（治める側・地元の人・僧・不明）。藩の許可や手伝いがあっても、最初に言い出した側で分ける。"),
    ("originBasis", "文字列", "始めた側をそう分けた根拠。資料の文を写さず、短くまとめ直した。"),
    ("caretaking", "prov:Activity", "いまの管理。だれが守っているかの種類（caretakerType）・名前・根拠の種類・出典を、つないだ先に書く。"),
    ("caretakerType", "SKOS の概念", "いま守っている側（農家の団体・農家の団体と行政や住民・地元の住民・県・不明）。"),
    ("caretakerName", "文字列", "いま守っている人や団体の名前。資料の表記をもとにした。"),
    ("caretakerEvidence", "文字列", "根拠の種類。記載＝資料に管理している（所有している・手入れしている）と書いてある。問い合わせ先＝資料の問い合わせ先か申請者になっているだけ。"),
    ("SourcedValue", "クラス", "資料に書かれた数字。1つの数字と1つの出典の組。資料によって数字が違うときは、どちらも残す。"),
    ("sourcedValue", "SourcedValue", "その施設について資料に書かれた数字。値（rdf:value）・単位（qudt:unit、QUDT の URI）・種類・いつの値か・引用・出典を、つないだ先に書く。"),
    ("valueKind", "SKOS の概念", "数字の種類（始めた年・できた年・工期・長さ・働いた人・かんがい面積・貯水量）。年は xsd:gYear、ほかは xsd:decimal。働いた人の単位は「人」で、多くは延べの数。"),
    ("valueTime", "SKOS の概念", "いつの値か（いま・造ったころ・昔・計画）。資料から決められないときは付けない。"),
    ("valuePart", "文字列", "施設のどの部分の値か（例：幹線水路、淡河川疏水）。付いていなければ全体の値。"),
    ("quotation", "文字列", "出典の文の短い抜き書き。"),
    ("checkedBy", "文字列", "確かめ方。本文＝抜き書きが出典の本文にあることをプログラムで確かめた。画像＝文字が画像になっているなどでプログラムでは照合できず、生成AIが読み取って、文字認識などで確かめ直した。消失＝公開元から消えた資料。"),
    ("checkedOn", "xsd:date", "確かめた日。"),
]

FIELD_LABELS = [
    ("name_en", "英語名"), ("prefecture", "都道府県"), ("municipality", "市町村"),
    ("registered_year", "登録年"), ("built_year", "建設年"), ("built_year_basis", "建設年の根拠"),
    ("built_period", "建設時期（資料の表現）"),
    ("facility_type", "種類"), ("water_source_river", "水源"), ("managing_org", "管理者"),
    ("irrigated_area_ha", "かんがい面積（ha）"), ("representative_point", "代表地点"),
    ("point_address", "代表地点の住所（座標から）"),
    ("lat", "緯度"), ("lon", "経度"), ("note", "注記"),
]


def jsonld_for(r, base):
    """施設ページに埋め込む schema.org の JSON-LD。"""
    uri = base + "resource/" + r["id"]
    d = {
        "@context": "https://schema.org",
        "@type": "LandmarksOrHistoricalBuildings",
        "@id": uri,
        "identifier": r["id"],
        "name": [{"@value": r["name_ja"], "@language": "ja"}] +
                ([{"@value": r["name_en"], "@language": "en"}] if r.get("name_en") else []),
        "address": {"@type": "PostalAddress", "addressCountry": "JP",
                    "addressRegion": r["prefecture"], "addressLocality": r.get("municipality", "")},
        "url": uri,
        "isPartOf": base + "dataset",
        "citation": conv.split_urls(r.get("source_url")),
    }
    lat, lon = conv.parse_float(r.get("lat")), conv.parse_float(r.get("lon"))
    if lat is not None and lon is not None:
        d["geo"] = {"@type": "GeoCoordinates", "latitude": lat, "longitude": lon}
    if r.get("verified") == "1" and r.get("wikidata_qid"):
        d["sameAs"] = "http://www.wikidata.org/entity/" + r["wikidata_qid"]
    rel = conv.split_qids(r.get("wikidata_related"))
    if rel:
        d["hasPart"] = [{"@id": "http://www.wikidata.org/entity/" + q} for q in rel]
    return d


def add_media(d, imgs, exts):
    if imgs:
        d["image"] = [{"@type": "ImageObject", "contentUrl": im["image_url"], "url": im["file_page"],
                       "creditText": im.get("artist", ""), "license": im.get("license_url") or im.get("license", "")}
                      for im in imgs]
    same_ext = [x["url"] for x in (exts or []) if x["relation"] == "same"]
    if same_ext:
        d["subjectOf"] = same_ext
    return d


LIGHTBOX = """<div id="lb" onclick="if(event.target===this)this.style.display='none'"><div><img id="lbimg" alt=""><p id="lbcap"></p><button onclick="document.getElementById('lb').style.display='none'">閉じる</button></div></div>
<script>
function openImg(a){var d=a.dataset;document.getElementById('lbimg').src=d.big;document.getElementById('lbimg').alt=d.alt;
document.getElementById('lbcap').innerHTML=d.cap;document.getElementById('lb').style.display='flex';return false;}
document.addEventListener('keydown',function(e){if(e.key==='Escape')document.getElementById('lb').style.display='none';});
</script>"""

PAGE_CSS = """body{font-family:system-ui,-apple-system,"Hiragino Sans","Noto Sans JP",sans-serif;max-width:820px;margin:24px auto;padding:0 16px;line-height:1.6}
table{border-collapse:collapse;width:100%}td,th{border-bottom:1px solid #eee;padding:6px;text-align:left;vertical-align:top}
th{width:11em;color:#444}code{background:#f4f4f4;padding:1px 4px}nav a{margin-right:12px}small{color:#666}
.who h3{font-size:17px;margin:14px 0 2px}.who h3 small{font-weight:400;margin-left:6px}.who p{margin:0 0 10px}
.den{border:1px solid #b4531f;color:#8f3f14;padding:0 5px;font-size:12px;margin-right:6px;white-space:nowrap}
.gallery{display:flex;flex-wrap:wrap;gap:12px}.gallery figure{margin:0;width:240px}.gallery img{width:240px;height:170px;object-fit:cover;border-radius:4px;cursor:zoom-in;display:block}
.gallery figcaption{font-size:12px;color:#555;line-height:1.4;margin-top:4px}
#lb{display:none;position:fixed;inset:0;background:rgba(0,0,0,.85);z-index:9999;align-items:center;justify-content:center}
#lb>div{max-width:92vw;max-height:92vh;text-align:center;color:#fff}#lb img{max-width:92vw;max-height:78vh}#lb p{font-size:13px}#lb a{color:#9cf}
#lb button{font-size:14px;padding:4px 14px}
a,td,th,code{overflow-wrap:anywhere}
@media (max-width:600px){th{width:auto;min-width:5.5em}td,th{padding:5px 4px}}"""


def gallery_html(imgs):
    """Wikimedia Commons の写真（押すと大きく表示。作者・ライセンス・出典つき）。"""
    if not imgs:
        return ""
    e = html.escape
    figs = []
    for im in imgs:
        lic = (f'<a href="{e(im["license_url"])}">{e(im["license"])}</a>' if im.get("license_url") else e(im.get("license", "")))
        who = ("" if im["relation"] == "same" else f"構成施設「{e(im['label'])}」　")
        cap = (f'{who}撮影：{e(im.get("artist", ""))}／{lic}／'
               f'<a href="{e(im["file_page"])}">Wikimedia Commons</a>')
        figs.append(
            f'<figure><a href="{e(im["file_page"])}" onclick="return openImg(this)" '
            f'data-big="{e(im["image_url"])}?width=1280" data-alt="{e(im["label"])}" data-cap="{e(cap)}">'
            f'<img src="{e(im["image_url"])}?width=500" alt="{e(im["label"])}の写真" loading="lazy"></a>'
            f'<figcaption>{cap}</figcaption></figure>')
    return ('<h2>写真</h2><p><small>Wikidata の項目に登録されている Wikimedia Commons の写真です。押すと大きく表示されます。'
            'このデータセットのライセンス（CC BY 4.0）ではなく、各写真のライセンスに従います。</small></p>'
            f'<div class="gallery">{"".join(figs)}</div>')


def ext_html(exts):
    """Wikidata 経由でつながる外部のデータベース・百科事典。"""
    if not exts:
        return ""
    e = html.escape
    items = []
    for x in exts:
        who = "" if x["relation"] == "same" else f"（構成施設「{e(x['label'])}」）"
        items.append(f'<li>{e(x["source_label"])}{who}：<a href="{e(x["url"])}">{e(x["value"])}</a></li>')
    return ('<h2>ほかのデータベース・百科事典</h2><p><small>つながっている Wikidata の項目に登録されている外部ID・記事です'
            f'（{e(exts[0].get("retrieved", ""))} 時点）。</small></p><ul>{"".join(items)}</ul>')


def dead_sources():
    """公開元から消えた出典（data/source_status.csv の status=消失）。ページに「リンク切れ」と出す。"""
    p = ROOT / "data" / "source_status.csv"
    return {x["url"]: x for x in conv.load_rows(str(p)) if x.get("status") == "消失"} if p.exists() else {}


def current_terrain(r, terrain):
    """今の座標で求めた標高・空中写真の記録だけを返す（座標を直したあとの古い値は使わない）。"""
    t = (terrain or [{}])[0]
    try:
        if abs(float(t["lat"]) - float(r["lat"])) < 1e-7 and abs(float(t["lon"]) - float(r["lon"])) < 1e-7:
            return t
    except (KeyError, ValueError, TypeError):
        pass
    return {}


def aerial_html(r, terrain):
    """代表地点の航空写真（最新・昔）と地形を、その場で切り替えて見る小さな地図。"""
    if not (r.get("lat") and r.get("lon")):
        return ""
    e = html.escape
    t = current_terrain(r, terrain)
    avail = [k for k, col in [("p1974", "aerial_1974_1978"), ("p1961", "aerial_1961_1969"), ("p1945", "aerial_1945_1950")]
             if t.get(col) == "1"]
    years = "・".join(lbl for k, lbl in [("p1945", "1945〜1950年"), ("p1961", "1961〜1969年"), ("p1974", "1974〜1978年")] if k in avail)
    lat, lon = float(r["lat"]), float(r["lon"])
    gsi = f"https://maps.gsi.go.jp/#17/{lat:.6f}/{lon:.6f}/&base=std&ls=std%7Cseamlessphoto&disp=01"
    return f"""<h2>航空写真・地形で見る</h2>
<p><small>代表地点（{e(r.get('representative_point') or '—')}）のまわりです。右上で背景を「航空写真（最新）」「色別標高図」などに切り替えられます。
この地点で見つかった昔の空中写真：{e(years or 'なし')}。「昔の航空写真を重ねる」で選び、「濃さ」を動かすと今と比べられます。
（出典：国土地理院 地理院タイル）　<a href="{e(gsi)}">地理院地図で開く</a></small></p>
<div id="amap" style="height:380px;border-radius:6px"></div>
<link rel="stylesheet" href="../vendor/leaflet/leaflet.css" integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=">
<script src="../vendor/leaflet/leaflet.js" integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo="></script>
<script src="../gsi_layers.js"></script>
<script>
(function(){{
  if (!window.L || !window.WHIS_GSI) {{ document.getElementById('amap').textContent = '地図を読み込めませんでした。'; return; }}
  const m = L.map('amap', {{ scrollWheelZoom: false }}).setView([{lat}, {lon}], 16);
  WHIS_GSI.setup(m, {{ base: '航空写真（最新）', available: {json.dumps(avail)}, collapsed: true }});
  L.circleMarker([{lat}, {lon}], {{ radius: 8, weight: 2, color: '#fff', fillColor: '#e53e3e', fillOpacity: 1 }})
    .bindTooltip({json.dumps(r.get('representative_point') or r['name_ja'], ensure_ascii=False)}).addTo(m);
}})();
</script>"""


def resource_page(r, base, creator, imgs=None, exts=None, terrain=None, addr=None, builders="", farmland=""):
    e = html.escape
    t = current_terrain(r, terrain)
    al = (addr or [{}])[0]

    def cell(k):
        v = e(r.get(k, "") or "—")
        if k == "water_source_river":
            qs = conv.split_qids(r.get("water_source_river_qid"))
            if qs:
                v += "（Wikidata：" + "、".join(f'<a href="https://www.wikidata.org/wiki/{e(q)}">{e(q)}</a>' for q in qs) + "）"
        if k == "facility_type" and r.get(k) in conv.FACILITY_TYPE_CONCEPTS:
            slug = conv.FACILITY_TYPE_CONCEPTS[r[k]][0]
            v = f'<a href="../ontology.html#type-{e(slug)}">{v}</a>'
        if k == "point_address" and t.get("elevation_m"):
            v += f"（標高 約{e(t['elevation_m'])}m・{e(t.get('elevation_dem', ''))}）"
        if k == "point_address" and (al.get("loa_uri") or al.get("sac_uri")):
            links = []
            if al.get("loa_uri"):
                links.append(f'<a href="{e(al["loa_uri"])}">住所LOD</a>')
            if al.get("sac_uri"):
                links.append(f'<a href="{e(al["sac_uri"])}">統計LOD（標準地域コード {e(al.get("municipality_code", ""))}）</a>')
            v += "<br><small>" + "／".join(links) + "</small>"
        return v
    rows = "".join(f'<tr{" id=geometry" if k == "lat" else ""}><th>{e(lbl)}</th><td>{cell(k)}</td></tr>' for k, lbl in FIELD_LABELS)
    wd = (f'<a href="https://www.wikidata.org/wiki/{e(r["wikidata_qid"])}">{e(r["wikidata_qid"])}</a>（確認済み）'
          if r.get("verified") == "1" and r.get("wikidata_qid") else ("—" if not r.get("wikidata_related") else ""))
    rel = conv.split_qids(r.get("wikidata_related"))
    if rel:
        wd += "<br>構成施設：" + "、".join(f'<a href="https://www.wikidata.org/wiki/{e(q)}">{e(q)}</a>' for q in rel)
    dead = dead_sources()
    srcs = "".join(
        f'<li><a href="{e(u)}">{e(u)}</a>'
        + (f' <small>（リンク切れ：公開元から削除されました。{e(dead[u]["checked"])}確認。データ作成時に参照した資料'
           + (f'。<a href="{e(dead[u]["archive_url"])}">保存版（Internet Archive）</a>' if dead[u].get("archive_url") else "")
           + '）</small>' if u in dead else "")
        + '</li>' for u in conv.split_urls(r.get("source_url")))
    ld = json.dumps(add_media(jsonld_for(r, base), imgs, exts), ensure_ascii=False, indent=1).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(r['name_ja'])}｜世界かんがい施設遺産（日本）LOD</title>
<link rel="alternate" type="text/turtle" href="{e(r['id'])}.ttl">
<link rel="alternate" type="application/ld+json" href="{e(r['id'])}.jsonld">
<style>{PAGE_CSS}</style>
<script type="application/ld+json">
{ld}
</script></head><body>
<nav><a href="../index.html">地図</a><a href="../sparql.html">SPARQL</a><a href="../ontology.html">語彙</a><a href="../people.html">造った人</a><a href="../origins.html">始めた人と守る人</a><a href="../facts.html">工期と数字</a><a href="../watersystems.html">水系</a><a href="../quality.html">検証</a><a href="../whis_japan.ttl">全体のTurtle</a><a href="../whis_japan.csv">CSV</a><a href="../en.html">English</a></nav>
<h1>{e(r['name_ja'])}</h1>
<p><small>URI: <code>{e(base + 'resource/' + r['id'])}</code>　この施設のデータ：<a href="{e(r['id'])}.ttl">Turtle</a>／<a href="{e(r['id'])}.jsonld">JSON-LD</a></small></p>
<table>{rows}<tr><th>Wikidata</th><td>{wd}</td></tr></table>
{builders}
{gallery_html(imgs or [])}
{aerial_html(r, terrain)}
{farmland}
{ext_html(exts or [])}
<h2>出典</h2><ul>{srcs}</ul>
<p><small>データ: CC BY 4.0（作成: {e(creator)}）。数値は出典に書かれた範囲のみを記載し、資料で値が異なるものは空欄にして注記に両方を書いています。</small></p>
{LIGHTBOX}
</body></html>
"""


def ontology_page(base, metrics=()):
    e = html.escape
    rows = "".join(f'<tr id="{e(t)}"><th><code>whis:{e(t)}</code></th><td>{e(k)}</td><td>{e(d)}</td></tr>'
                   for t, k, d in ONTOLOGY_TERMS)

    def target(u):
        u = str(u)
        if u.startswith("http://aims.fao.org/aos/agrovoc/"):
            cid = u.rsplit("/", 1)[1]
            return f'<a href="https://agrovoc.fao.org/browse/agrovoc/en/page/{e(cid)}">AGROVOC {e(cid)}</a>'
        if u.startswith("http://www.wikidata.org/entity/"):
            q = u.rsplit("/", 1)[1]
            return f'<a href="https://www.wikidata.org/wiki/{e(q)}">Wikidata {e(q)}</a>'
        return e(u)
    concepts = "".join(
        f'<tr id="type-{e(slug)}"><th><code>whis:type-{e(slug)}</code><br>{e(ja)}／{e(en)}</th><td>{e(d)}</td>'
        f'<td>{"<br>".join(f"<code>skos:{e(rel)}</code> {target(u)}" for rel, u in m)}</td></tr>'
        for ja, (slug, en, d, m) in conv.FACILITY_TYPE_CONCEPTS.items())
    roles = "".join(f'<tr id="role-{e(slug)}"><th><code>whis:role-{e(slug)}</code></th><td>{e(ja)}／{e(en)}</td><td>{e(d)}</td></tr>'
                    for slug, (ja, en, d) in conv.BUILDER_ROLES.items())
    ms = "".join(f'<tr id="{e(k)}"><th><code>whis:{e(k)}</code></th><td>{e(lab)}</td><td>{e(d)}</td></tr>' for k, lab, d in metrics)
    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>語彙 whis:｜世界かんがい施設遺産（日本）LOD</title><style>{PAGE_CSS}</style></head><body>
<nav><a href="index.html">地図</a><a href="people.html">造った人</a><a href="sparql.html">SPARQL</a><a href="quality.html">検証</a><a href="whis_japan.ttl">Turtle</a><a href="shapes.ttl">SHACL</a><a href="en.html">English</a></nav>
<h1>独自語彙 whis:</h1>
<p>名前空間: <code>{e(base)}ontology#</code><br>
既存の語彙（schema.org、GeoSPARQL、W3C Basic Geo、DCMI Terms、DCAT、PROV-O、SKOS、OWL）で表せない項目だけを定義しています。</p>
<table><tr><th>用語</th><td><b>値</b></td><td><b>説明</b></td></tr>{rows}</table>
<h2 id="facilityTypeScheme">施設の種類（SKOS）</h2>
<p>農林水産省が示す世界かんがい施設遺産の対象施設の例（ダム、ため池などの貯水施設、堰・分水施設、水路など）を参考に作成者が分類し、
国連食糧農業機関（FAO）の多言語シソーラス <a href="https://agrovoc.fao.org/">AGROVOC</a> と Wikidata のクラスに結びました（2026-11-23 確認）。
意味の範囲が完全に同じとは言えないものは <code>skos:closeMatch</code>、相手のほうが広いものは <code>skos:broadMatch</code> です。</p>
<table><tr><th>概念</th><td><b>説明</b></td><td><b>AGROVOC・Wikidata</b></td></tr>{concepts}</table>
<h2 id="builderRoleScheme">造った人の役割（SKOS）</h2>
<p><a href="people.html">造った人</a>が何をしたかを表す概念です。1人が2つ以上の役割をもつことがあります。</p>
<table><tr><th>概念</th><td><b>名前</b></td><td><b>説明</b></td></tr>{roles}</table>
{origins_mod.ontology_html()}{facts_mod.ontology_html()}<h2 id="metrics">データの品質の指標（DQV）</h2>
<p><a href="quality.ttl">quality.ttl</a> で使っている指標です。値は<a href="quality.html">検証レポート</a>にも出しています。</p>
<table><tr><th>指標</th><td><b>名前</b></td><td><b>計算のしかた</b></td></tr>{ms}</table>
</body></html>
"""


def void_ttl(g, base):
    """VoID（データセットの説明）。ほかのデータとのつながり（リンクセット）の数を数えて書く。"""
    from rdflib import Graph, Literal, Namespace, URIRef, RDF
    from rdflib.namespace import DCTERMS, OWL, RDFS, SKOS, XSD
    VOID = Namespace("http://rdfs.org/ns/void#")
    SCHEMA = Namespace("https://schema.org/")
    WHIS = Namespace(base + "ontology#")
    v = Graph()
    v.bind("void", VOID); v.bind("dcterms", DCTERMS)
    ds = URIRef(base + "void.ttl#dataset")
    v.add((ds, RDF.type, VOID.Dataset))
    v.add((ds, DCTERMS.title, Literal("世界かんがい施設遺産（日本）Linked Open Data", lang="ja")))
    v.add((ds, DCTERMS.title, Literal("World Heritage Irrigation Structures in Japan as Linked Open Data", lang="en")))
    v.add((ds, DCTERMS.license, URIRef("https://creativecommons.org/licenses/by/4.0/")))
    v.add((ds, VOID.dataDump, URIRef(base + "whis_japan.ttl")))
    v.add((ds, VOID.uriSpace, Literal(base + "resource/")))
    v.add((ds, VOID.exampleResource, URIRef(base + "resource/WHIS-JP-026")))
    v.add((ds, VOID.exampleResource, URIRef(base + "people#WHIS-P-001")))
    v.add((ds, VOID.triples, Literal(len(g), datatype=XSD.integer)))
    ents = set(g.subjects(RDF.type, WHIS.HeritageIrrigationStructure))
    v.add((ds, VOID.entities, Literal(len(ents), datatype=XSD.integer)))
    v.add((ds, DCTERMS.subject, URIRef("http://www.wikidata.org/entity/Q22127466")))
    v.add((ds, RDFS.seeAlso, URIRef(base + "dataset")))
    for ns in ["https://schema.org/", "http://www.opengis.net/ont/geosparql#", "http://www.w3.org/2003/01/geo/wgs84_pos#",
               "http://purl.org/dc/terms/", "http://www.w3.org/ns/dcat#", "http://www.w3.org/2004/02/skos/core#",
               "http://www.w3.org/2002/07/owl#", "http://www.w3.org/ns/prov#", "http://qudt.org/schema/qudt/", base + "ontology#"]:
        v.add((ds, VOID.vocabulary, URIRef(ns)))
    targets = {
        "wikidata": ("Wikidata", "https://www.wikidata.org/", "http://www.wikidata.org/entity/"),
        "agrovoc": ("AGROVOC", "https://agrovoc.fao.org/", "http://aims.fao.org/aos/agrovoc/"),
        "commons": ("Wikimedia Commons", "https://commons.wikimedia.org/", "https://commons.wikimedia.org/"),
        "jawiki": ("ウィキペディア日本語版", "https://ja.wikipedia.org/", "https://ja.wikipedia.org/"),
        "osm": ("OpenStreetMap", "https://www.openstreetmap.org/", "https://www.openstreetmap.org/"),
        "geonames": ("GeoNames", "https://www.geonames.org/", "https://sws.geonames.org/"),
        "ndl": ("国立国会図書館典拠", "https://id.ndl.go.jp/", "https://id.ndl.go.jp/"),
        "kunishitei": ("国指定文化財等データベース", "https://kunishitei.bunka.go.jp/", "https://kunishitei.bunka.go.jp/"),
        "bunka": ("文化遺産オンライン", "https://bunka.nii.ac.jp/", "https://bunka.nii.ac.jp/"),
        "loa": ("住所LOD（Linked Open Addresses Japan）", "https://uedayou.net/loa/", "https://uedayou.net/loa/"),
        "estat": ("統計LOD（標準地域コード）", "https://data.e-stat.go.jp/lodw/", "http://data.e-stat.go.jp/lod/sac/"),
        "jpcos": ("学習指導要領LOD", "https://w3id.org/jp-cos/", "https://w3id.org/jp-cos/"),
        "farmland": ("農地取引価格LOD", "https://lod.furrow.land/", "https://lod.furrow.land/id/area/"),
        "qudt": ("QUDT（単位）", "https://qudt.org/", "http://qudt.org/vocab/unit/"),
    }
    # 都道府県（schema:containedInPlace）も数える
    for key, (title, home, prefix) in targets.items():
        t = URIRef(base + "void.ttl#" + key)
        v.add((t, RDF.type, VOID.Dataset)); v.add((t, DCTERMS.title, Literal(title))); v.add((t, VOID.uriSpace, Literal(prefix)))
        v.add((t, RDFS.seeAlso, URIRef(home)))
    for pred, name in [(OWL.sameAs, "sameAs"), (SCHEMA.hasPart, "hasPart"), (WHIS.waterSource, "waterSource"),
                       (RDFS.seeAlso, "seeAlso"), (SCHEMA.image, "image"),
                       (WHIS.pointAddressArea, "pointAddressArea"), (WHIS.pointMunicipality, "pointMunicipality"),
                       (WHIS.farmlandArea, "farmlandArea"), (WHIS.curriculumItem, "curriculumItem"),
                       (SCHEMA.containedInPlace, "containedInPlace"), (URIRef("http://qudt.org/schema/qudt/unit"), "unit"),
                       (SKOS.exactMatch, "exactMatch"), (SKOS.closeMatch, "closeMatch"), (SKOS.broadMatch, "broadMatch")]:
        counts = {}
        for o in g.objects(None, pred):
            if not isinstance(o, URIRef):
                continue
            for key, (_, _, prefix) in targets.items():
                if str(o).startswith(prefix):
                    counts[key] = counts.get(key, 0) + 1
                    break
        for key, n in counts.items():
            ls = URIRef(base + f"void.ttl#{name}-{key}")
            v.add((ds, VOID.subset, ls))
            v.add((ls, RDF.type, VOID.Linkset))
            v.add((ls, VOID.linkPredicate, pred))
            v.add((ls, VOID.subjectsTarget, ds))
            v.add((ls, VOID.objectsTarget, URIRef(base + "void.ttl#" + key)))
            v.add((ls, VOID.triples, Literal(n, datatype=XSD.integer)))
    return v.serialize(format="turtle")


PREF_EN = {
    "北海道": "Hokkaido", "青森県": "Aomori", "岩手県": "Iwate", "宮城県": "Miyagi", "秋田県": "Akita", "山形県": "Yamagata",
    "福島県": "Fukushima", "茨城県": "Ibaraki", "栃木県": "Tochigi", "群馬県": "Gunma", "埼玉県": "Saitama", "千葉県": "Chiba",
    "東京都": "Tokyo", "神奈川県": "Kanagawa", "新潟県": "Niigata", "富山県": "Toyama", "石川県": "Ishikawa", "福井県": "Fukui",
    "山梨県": "Yamanashi", "長野県": "Nagano", "岐阜県": "Gifu", "静岡県": "Shizuoka", "愛知県": "Aichi", "三重県": "Mie",
    "滋賀県": "Shiga", "京都府": "Kyoto", "大阪府": "Osaka", "兵庫県": "Hyogo", "奈良県": "Nara", "和歌山県": "Wakayama",
    "鳥取県": "Tottori", "島根県": "Shimane", "岡山県": "Okayama", "広島県": "Hiroshima", "山口県": "Yamaguchi", "徳島県": "Tokushima",
    "香川県": "Kagawa", "愛媛県": "Ehime", "高知県": "Kochi", "福岡県": "Fukuoka", "佐賀県": "Saga", "長崎県": "Nagasaki",
    "熊本県": "Kumamoto", "大分県": "Oita", "宮崎県": "Miyazaki", "鹿児島県": "Kagoshima", "沖縄県": "Okinawa",
}


def english_page(rows, base, terrain, imgs, st):
    """英語の入口ページ（海外の人・研究者向け）。施設ページは日本語なので、一覧と使い方を英語で示す。"""
    e = html.escape
    trs = []
    for r in rows:
        t = current_terrain(r, terrain.get(r["id"]))
        ft = conv.FACILITY_TYPE_CONCEPTS.get(r.get("facility_type", ""), ("", "", "", []))[1]
        wd = (f'<a href="https://www.wikidata.org/wiki/{e(r["wikidata_qid"])}">{e(r["wikidata_qid"])}</a>'
              if r.get("verified") == "1" and r.get("wikidata_qid") else "")
        name = e(r.get("name_en") or "") or f'<span lang="ja">{e(r["name_ja"])}</span>'
        trs.append(f'<tr><td>{e(r["id"].replace("WHIS-JP-", ""))}</td><td><a href="resource/{e(r["id"])}.html">{name}</a>'
                   f'{"" if not r.get("name_en") else "<br><small lang=ja>" + e(r["name_ja"]) + "</small>"}</td>'
                   f'<td>{e(PREF_EN.get(r["prefecture"], r["prefecture"]))}</td><td>{e(ft)}</td><td>{e(r["registered_year"])}</td>'
                   f'<td>{e(r.get("built_year") or "")}</td><td>{e(t.get("elevation_m", ""))}</td><td>{wd}</td>'
                   f'<td>{"✓" if imgs.get(r["id"]) else ""}</td></tr>')
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>World Heritage Irrigation Structures in Japan as Linked Open Data</title>
<link rel="alternate" hreflang="ja" href="index.html"><style>{PAGE_CSS}table{{font-size:13px}}</style></head><body>
<nav><a href="index.html">Map (Japanese)</a><a href="sparql.html">SPARQL</a><a href="ontology.html">Vocabulary</a><a href="quality.html">Quality report</a><a href="https://github.com/ysh17-hub/whis-lod">GitHub</a></nav>
<h1>World Heritage Irrigation Structures in Japan as Linked Open Data</h1>
<p>This dataset describes all {len(rows)} World Heritage Irrigation Structures (WHIS) in Japan recognized by the International Commission on Irrigation and Drainage (ICID) from 2014 to 2026. Every record cites its sources (official documents of the Ministry of Agriculture, Forestry and Fisheries, prefectures, municipalities and land improvement districts). Where sources disagree, each figure is kept with its own source.</p>
<ul>
<li><b>Data</b>: <a href="whis_japan.ttl">Turtle</a> · <a href="whis_japan.jsonld">JSON-LD</a> · <a href="whis_japan.geojson">GeoJSON</a> · <a href="whis_japan.csv">CSV</a> · <a href="void.ttl">VoID</a> · <a href="shapes.ttl">SHACL shapes</a> — licence <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a> (photos keep their own licences)</li>
<li><b>URIs</b>: one URI per structure, e.g. <code>{e(base)}resource/WHIS-JP-026</code> (Manno-ike), with HTML, Turtle and JSON-LD.</li>
<li><b>People</b>: who planned, designed, built, commissioned or rebuilt each structure — {st["persons"]} people and {st["orgs"]} organizations for {st["named"]} structures, each with a role, a source and a mark for oral tradition (<a href="people.html">page in Japanese</a>, <a href="people.ttl">Turtle</a>). For the other {st["unknown"]} structures the sources consulted do not name anyone, and that is recorded too.</li>
<li><b>From rulers to farmers</b>: of the {st["ruler"]} structures started by rulers, domains or the government, at least {st["ruler_kept"]} are now looked after by farmers' organizations or local residents, according to official sources. Of the {st["origin_known"]} structures whose initiator is known, {st["local"]} were started by local people (<a href="origins.html">all 60 compared, in Japanese</a>).</li>
<li><b>Figures with quotations</b>: {st["facts"]} figures (construction period, length, labour, irrigated area, storage) for {st["facts_fac"]} structures, each with a short quotation and its source. {st["fact_text"]} quotations were matched against the source text by a program. Where sources disagree ({st["fact_conflicts"]} cases), both figures are kept. Of the {st["works"]} works whose duration is known, {st["fast"]} are said to have taken a year or less and {st["slow"]} took ten years or more (<a href="facts.html">chart, in Japanese</a>).</li>
<li><b>Links</b>: Wikidata (same structure / components / water-source rivers / people), Linked Open Addresses Japan, e-Stat statistical LOD (standard area codes), FAO AGROVOC (facility types), the Japanese Course of Study LOD (grade 4 social studies), the Farmland Price LOD Japan (municipality of the representative point), OpenStreetMap, GeoNames and others.</li>
<li><b>Elevation</b> of each representative point from GSI DEM tiles (1 m mesh first), cross-checked against the GSI elevation service.</li>
<li><b>Map</b>: switch to aerial imagery or a colour relief map and overlay historical aerial photographs (1945–1950, 1961–1969, 1974–1978) from the Geospatial Information Authority of Japan.</li>
</ul>
<h2>All structures</h2>
<p><small>Names are shown in English where an official English name was found in the sources; otherwise in Japanese. Elevation is that of the representative point (m above mean sea level).</small></p>
<div style="overflow-x:auto"><table><tr><th>ID</th><th>Name</th><th>Prefecture</th><th>Type</th><th>Recognized</th><th>Built</th><th>Elevation (m)</th><th>Wikidata</th><th>Photo</th></tr>{"".join(trs)}</table></div>
<p><small>Map tiles, aerial photographs and elevation: <a href="https://maps.gsi.go.jp/development/ichiran.html">GSI Tiles (Geospatial Information Authority of Japan)</a>.</small></p>
</body></html>
"""


def own_uri_problems(g, base, docs):
    """このデータの URI（base で始まるもの）が、すべて公開しているページかファイルにつながるかを確かめる。
    # つきの URI は、# より前のページがあり、HTML ならその中に同じ id があることも見る。返すのは（種類の数, 問題の一覧）。"""
    from rdflib import URIRef
    ids, problems = {}, []
    uris = sorted({str(x) for t in g for x in t if isinstance(x, URIRef) and str(x).startswith(base)})
    for u in uris:
        path, _, frag = u[len(base):].partition("#")
        if path in ("", "dataset"):     # データセット全体の URI は、はじめのページに転送される（w3id.org の設定）
            path = "index"
        f = docs / path
        if not f.is_file():
            f = docs / (path + ".html")
        if not f.is_file():
            problems.append(f"{u}：ページもファイルもありません")
            continue
        if frag and f.suffix == ".html":
            if f not in ids:
                ids[f] = set(re.findall(r'\bid="?([\w-]+)', f.read_text(encoding="utf-8")))
            if frag not in ids[f]:
                problems.append(f"{u}：{f.name} に id がありません")
    return len(uris), problems


def quality_page(rows, base, terrain, addr, imgs, g, today, st, farmland, own):
    """検証レポート：どんなチェックをして、何件が合格したかを1ページで見せる。"""
    e = html.escape
    n = len(rows)
    t_ok = [current_terrain(r, terrain.get(r["id"])) for r in rows]
    elev = sum(1 for t in t_ok if t.get("elevation_m"))
    from decimal import Decimal, ROUND_HALF_UP
    mesh = {"DEM1A": "1m", "DEM5A": "5m", "DEM5B": "5m", "DEM5C": "5m", "DEM10B": "10m"}
    checked = same = 0
    for t in t_ok:
        if t.get("gsi_elevation_api_m"):
            checked += 1
            m = mesh.get(t.get("elevation_dem"), "")
            q = Decimal("1") if m == "10m" else Decimal("0.1")
            same += (Decimal(t["elevation_m"]).quantize(q, ROUND_HALF_UP) == Decimal(t["gsi_elevation_api_m"]).quantize(q, ROUND_HALF_UP)
                     and t.get("gsi_elevation_api_mesh") == m)
    loa = sum(1 for r in rows if (addr.get(r["id"]) or [{}])[0].get("loa_uri"))
    sac = sum(1 for r in rows if (addr.get(r["id"]) or [{}])[0].get("sac_uri"))
    all_src = {u for r in rows for u in conv.split_urls(r.get("source_url"))}
    srcs = len(all_src)
    n_dead = len(all_src & set(dead_sources()))
    maff_pdf = sum(1 for r in rows if any("/ICID/his/attach/pdf/" in u for u in conv.split_urls(r.get("source_url"))))
    same_wd = sum(1 for r in rows if r.get("verified") == "1" and r.get("wikidata_qid"))
    checked_wd = sum(1 for r in rows if r.get("wikidata_checked") == "1")
    n_img = sum(len(v) for v in imgs.values())
    checks = [
        ("出典", f"{n}/{n} 施設に出典URL（重複を除いて {srcs} 件の資料）。{maff_pdf}/{n} 施設に農林水産省の施設概要PDF（現行の番号）。公開元から消えた出典 {n_dead} 件は「リンク切れ」と表示",
         "出典URLのない行があると、SHACL のチェックで止まって公開されない。農林水産省の施設概要PDFは、登録施設の概要ページの現在のリンクと照合（2026-11-24）"),
        ("データの形（SHACL）", "%%SHACL_RESULT%%",
         "IDの形・登録年の型・座標の範囲・出典の有無・写真のライセンス・リンク先の形など。更新のたびに自動でチェック（shacl_report.txt）"),
        ("座標", f"{sum(1 for r in rows if r.get('lat'))}/{n} 施設", "代表地点を航空写真で確かめて1点ずつ入力"),
        ("標高", f"{elev}/{n} 地点。国土地理院の標高表示と照合：{checked} 地点中 {same} 地点で一致",
         "地理院タイルの標高タイル（1m→5m→10mメッシュ）。座標を直すと自動で計算し直し、古い値は使わない"),
        ("住所LOD", f"{loa}/{n} 地点の IRI が開けることを確認", "住所LODの階層をたどって照合（郡・大字・丁目の書き方の違いを合わせた）"),
        ("統計LOD（標準地域コード）", f"{sac}/{n} 地点", "統計LODの SPARQL で、市区町村コードの最新の項目を選んだ"),
        ("Wikidata", f"同じ施設 {same_wd} 件（{checked_wd} 施設を確認）、構成施設 {len({(r['id'], q) for r in rows for q in conv.split_qids(r.get('wikidata_related'))})} 件",
         "候補を1件ずつ開いて名前・場所・説明を確かめたものだけをつなぐ。同じ施設と構成施設に同じ項目を入れるとSHACLで止まる"),
        ("造った人", f"{st['named']}/{n} 施設で、{st['persons']} 人・{st['orgs']} 組織（つながり {st['links']} 件）。すべてに役割と出典。資料が言い伝えとして書いているもの {st['tradition']} 件。"
                    f"名前が見つからなかった {st['unknown']} 施設も、調べた結果を記録。Wikidata の人物とつないだもの {st['wikidata']} 件",
         "資料を1施設ずつ読み、造ることに関わったと書かれている人だけを記録。人名・年・数字が資料の本文にあることを照合（2027-01-02）。役割・出典がない行や、造った人の欄も調べた記録もない施設があると、公開されない"),
        ("始めた人と守る人", f"始めた側がわかる施設 {st['origin_known']}/{n}（治める側 {st['ruler']}、地元 {st['local']}、僧 {st['monk']}）。"
                           f"いま守る側がわかる施設 {n - st['care_unknown']}/{n}（資料に記載 {n - st['care_unknown'] - st['contact']}、問い合わせ先から {st['contact']}）",
         "全施設に根拠と出典。わからないものは「不明」と記録し、問い合わせ先になっているだけのものは分けて数える。分け方は作成者の判断で、origins.html に1施設ずつ根拠を書いた"),
        ("資料に書かれた数字", f"{st['facts']} 件（{st['facts_fac']} 施設、資料 {len(st['fact_sources'])} 件）。抜き書きが出典の本文にあることをプログラムで確かめたもの {st['fact_text']} 件、"
                           f"画像などから生成AIが読み取り、文字認識などで確かめ直したもの {st['fact_image']} 件、公開元から消えた資料のもの {st['fact_lost']} 件。資料どうしで数字が違うところ {st['fact_conflicts']} か所（{st['fact_conflict_fac']} 施設）は、どちらも残した",
         "scripts/check_facts.py が出典を1つずつ取ってきて、抜き書きと照らし合わせる（2027-01-02）。施設の表のかんがい面積と建設年に、この数字の裏づけがないと公開されない"),
        ("農地取引価格LOD", f"{len(farmland)}/{n} 施設。このうち農地の取引価格 {sum(1 for v in farmland.values() if v[0]['median_price_yen_per_10a'])} 施設、"
                         f"米の値 {sum(1 for v in farmland.values() if v[0]['rice_people_ratio'])} 施設",
         "代表地点の市区町村コードでつなぎ、項目があることを農地取引価格LOD の SPARQL で確かめたものだけ（scripts/farmland_links.py。毎月更新）"),
        ("URIが開けるか", f"このデータで作った URI {own[0]} 種類のうち {own[0] - len(own[1])} 種類がページかファイルにつながる",
         "施設・座標・人物・語彙などの URI を、公開するページとファイルに1つずつ当てて確かめる。1つでもつながらなければ公開されない"),
        ("写真", f"{n_img} 枚（{len(imgs)} 施設）すべてに撮影者とライセンス", "撮影者かライセンスが欠けるとSHACLで止まる"),
        ("全体", f"{len(g)} トリプル", "VoID（void.ttl）にほかのデータとのつながりの数"),
    ]
    xs = wikidata_crosscheck_current(rows)
    if xs:
        pts = [x for x in xs if x.get("facility_type") in ("ため池", "堰", "揚水機場") and x.get("distance_km")]
        near = [x for x in pts if float(x["distance_km"]) <= 1.0]
        cans = [float(x["distance_km"]) for x in xs if x.get("facility_type") not in ("ため池", "堰", "揚水機場") and x.get("distance_km")]
        yrs = [x for x in xs if x.get("our_built_year") and x.get("wd_inception_year")]
        same_y = [x for x in yrs if x["our_built_year"] == x["wd_inception_year"]]
        dec_y = [x for x in yrs if x not in same_y and x.get("wd_inception_precision") == "10年単位"
                 and int(x["our_built_year"]) // 10 == int(x["wd_inception_year"]) // 10]
        diff_y = [x for x in yrs if x not in same_y and x not in dec_y]
        when = max((x.get("retrieved", "") for x in xs), default="")
        checks.append(("Wikidata との突き合わせ（外部のデータとの照合）",
                       f"座標：点の施設（ため池・堰など）{len(near)}/{len(pts)} 件が Wikidata の座標から1km以内。"
                       f"水路は代表地点の選び方が違うため参考（{min(cans):.1f}〜{max(cans):.1f}km）。"
                       f"年：比べられる {len(yrs)} 件のうち一致 {len(same_y)}、10年単位で一致 {len(dec_y)}、差あり {len(diff_y)}"
                       + ("（" + "、".join(f"{x['id'].replace('WHIS-JP-', '')}：このデータ {x['our_built_year']}・Wikidata {x['wd_inception_year']}" for x in diff_y) + "）" if diff_y else "")
                       + f"（{when}）",
                       "「同じ施設」とした Wikidata 項目の座標（P625）と開始年（P571）を、このデータと自動で比べた（data/wikidata_crosscheck.csv）。年の差は、何の年（着工・完成など）を採ったかの違いもありうるので、このデータでは「建設年の根拠」欄に何の年かを書いている"))
    ws = wikidata_status(rows)
    if ws is not None:
        checks.append(("Wikidata 側の記録",
                       f"日本の世界かんがい施設遺産として記録された項目 {ws['jp_whis']} 件。"
                       f"このデータの施設ページにリンク（P973）している項目 {ws['items']} 件・{ws['facilities']} 施設（{ws['checked']}）"
                       + ("。まだこのデータでつないでいない項目：" + "、".join(f"{x['qid']}（{x['facility_id']}）" for x in ws["pending"][:10])
                          if ws["pending"] else ""),
                       "毎月 Wikidata Query Service で確かめる（scripts/wikidata_sync.py）。「同じ施設」としてつなぐかは作成者が確かめて決める"))
    rep, n_new = link_report_current()
    if rep is not None:
        okn = sum(1 for x in rep if x.get("ok") == "1")
        # 自動の確認を受け付けないサイトのURLは、ブラウザで開けることを確かめた記録（data/browser_checked.csv）と分けて書く
        seen = {x["url"]: x["checked"] for x in conv.load_rows(str(ROOT / "data" / "browser_checked.csv"))}
        ng = [x for x in rep if x.get("ok") != "1"]
        hand, bad = [x for x in ng if x["url"] in seen], [x for x in ng if x["url"] not in seen]
        when = max((x.get("checked", "") for x in rep), default="")
        checks.append(("リンクの健康診断", f"{len(rep)} 件中 {okn} 件が開けた（{when}）" +
                       ("" if not hand else f"。サイトが自動の確認を受け付けないので、ブラウザで開けることを確かめたもの {len(hand)} 件：" +
                        "、".join(f"{x['id']}（{seen[x['url']]}）" for x in hand)) +
                       ("" if not bad else "。開けなかったもの：" + "、".join(f"{x['id']}（{x['status']}）" for x in bad[:10])) +
                       (f"。この診断のあとに加えたURL {n_new} 件は、次の診断で確かめる" if n_new else ""),
                       "出典URL・外部リンク・写真・住所LODを毎月自動で確かめる（scripts/check_links.py）。"
                       "データから外したURLと、公開元で消えたと記録した出典（施設ページに「リンク切れ」と表示）は数えない"))
    else:
        checks.append(("リンクの健康診断", "まだ実行していません",
                       "出典URL・外部リンク・写真・住所LODを毎月自動で確かめる（scripts/check_links.py）"))
    rows_html = "".join(f"<tr><th>{e(a)}</th><td>{e(b)}</td><td><small>{e(c)}</small></td></tr>" for a, b, c in checks)
    cols = [(k, lbl) for k, lbl in FIELD_LABELS if k not in ("note",)]
    prof = "".join(
        f"<tr><th>{e(lbl)}</th><td>{sum(1 for r in rows if (r.get(k) or '').strip())}/{n}</td></tr>" for k, lbl in cols)
    prof += (f"<tr><th>建設年または建設時期</th><td>"
             f"{sum(1 for r in rows if (r.get('built_year') or r.get('built_period') or '').strip())}/{n}</td></tr>")
    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>検証レポート｜世界かんがい施設遺産（日本）LOD</title><style>{PAGE_CSS}</style></head><body>
<nav><a href="index.html">地図</a><a href="people.html">造った人</a><a href="sparql.html">SPARQL</a><a href="watersystems.html">水系</a><a href="ontology.html">語彙</a><a href="en.html">English</a></nav>
<h1>検証レポート</h1>
<p>このデータに対して行っているチェックと、その結果です（{e(today)} に作成）。サイトを作り直すたびに自動で作り直されます。
同じ数値を、W3C の Data Quality Vocabulary（DQV）で機械が読める形にした <a href="quality.ttl">quality.ttl</a> もあります。</p>
<table><tr><th>項目</th><td><b>結果</b></td><td><b>確かめ方</b></td></tr>{rows_html}</table>
<h2>項目ごとの値がある施設の数</h2>
<p><small>出典に書かれていない値や、資料で値が違う値は空欄にしています（空欄＝不明。0ではありません）。</small></p>
<table>{prof}</table>
</body></html>
"""


def water_chains(rows, flow):
    """各施設の水源の川を、Wikidata の「河口・流出先」（P403）で海・湖までたどる。
    返すもの：[{"row", "chain"（QID の並び。最後が海・湖）, "basin"（海へ注ぐ川。湖から直接引くときは None）}] と、水源の川が項目につながっていない施設。"""
    nxt = {f["from_qid"]: f["to_qid"] for f in flow}
    out, no_qid = [], []
    for r in rows:
        qs = conv.split_qids(r.get("water_source_river_qid"))
        if not qs:
            no_qid.append(r)
        for i, q in enumerate(qs):
            chain = [q]
            while chain[-1] in nxt and nxt[chain[-1]] not in chain:
                chain.append(nxt[chain[-1]])
            out.append({"row": r, "index": i, "chain": chain, "basin": chain[-2] if len(chain) > 1 else None})
    return out, no_qid


def shared_basins(rows, flow):
    """2つ以上の遺産が水を引いている水系を、多い順に返す：[(海へ注ぐ川の QID, [施設の行])]。"""
    b = {}
    for c in water_chains(rows, flow)[0]:
        if c["basin"] and c["row"] not in b.setdefault(c["basin"], []):
            b[c["basin"]].append(c["row"])
    return sorted(((q, rs) for q, rs in b.items() if len(rs) > 1), key=lambda x: (-len(x[1]), x[1][0]["id"]))


def river_labels(flow):
    label = {}
    lab_csv = ROOT / "data" / "wikidata_labels.csv"
    if lab_csv.exists():
        for x in conv.load_rows(str(lab_csv)):
            label[x["qid"]] = x["label_ja"]
    for f in flow:
        label[f["from_qid"]] = f["from_label"]
        label[f["to_qid"]] = f["to_label"]
    return label


WATER_CSS = """body{max-width:1040px}p{max-width:46em}h1{margin-bottom:.3em}
.lead{font-size:18px;line-height:1.8}
.pick{display:flex;flex-wrap:wrap;gap:8px;margin:20px 0 10px}
.pick button,.see{font:inherit;font-size:14px;color:#0e5273;background:#fff;border:1px solid #0e5273;border-radius:4px;padding:5px 12px;cursor:pointer}
.pick button[aria-pressed=true]{background:#0e5273;color:#fff}
.see{font-size:12px;font-weight:400;padding:2px 9px;margin-left:10px;vertical-align:3px}
button:focus-visible,a:focus-visible{outline:3px solid #e0a100;outline-offset:2px}
#wmap{height:min(620px,78vh);border:1px solid #cfd9d8;background:#fff}.mul{mix-blend-mode:multiply}
#wsay{min-height:1.7em;margin:10px 0 2px}
.key{display:flex;flex-wrap:wrap;gap:4px 18px;font-size:13px;color:#444;margin:8px 0 4px;padding:0;list-style:none}
.key i{display:inline-block;width:12px;height:12px;border-radius:50%;margin-right:5px;vertical-align:-1px;box-sizing:border-box}
.seas{columns:2;column-gap:40px}.seas section{break-inside:avoid;padding-bottom:6px}.seas h2{font-size:17px;margin:12px 0 2px}.seas ul{margin:0;padding-left:1.2em}
.leaflet-tooltip.mouth{background:#0e5273;color:#fff;border:0;font-weight:600}.leaflet-tooltip.mouth:before,.leaflet-tooltip.fname:before{display:none}
.leaflet-tooltip.fname{border:0;box-shadow:0 0 0 1px #b4531f;color:#1c2b31;font-weight:600;padding:2px 7px}
@media (max-width:700px){.leaflet-tooltip.fname,.leaflet-tooltip.mouth{font-size:11px;padding:1px 5px}}
@media (max-width:700px){.seas{columns:1}#wmap{height:64vh}}"""

WATER_JS = """(function () {
  const D = JSON.parse(document.getElementById('wdata').textContent), say = document.getElementById('wsay');
  if (!window.L) { document.getElementById('wmap').textContent = '地図を読み込めませんでした。下の一覧をご覧ください。'; return; }
  const narrow = document.getElementById('wmap').clientWidth < 600;   // せまい画面では、名札が地図の外に出ないように置く
  const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const map = L.map('wmap', { scrollWheelZoom: false, zoomSnap: .25, minZoom: 5, maxZoom: 14 });
  map.on('click', () => map.scrollWheelZoom.enable()); map.on('mouseout', () => map.scrollWheelZoom.disable());
  // 山と谷の形がわかる陰影起伏図に、海岸線と県境の白地図を重ねる（道路などの線がなく、水のつながりが見やすい）
  L.tileLayer('https://cyberjapandata.gsi.go.jp/xyz/hillshademap/{z}/{x}/{y}.png', { maxZoom: 14, opacity: .45 }).addTo(map);
  L.tileLayer('https://cyberjapandata.gsi.go.jp/xyz/blank/{z}/{x}/{y}.png', { maxZoom: 14, opacity: .8, className: 'mul',
    attribution: '<a href="https://maps.gsi.go.jp/development/ichiran.html">地理院タイル</a>｜河口・流れのつながり：<a href="https://www.wikidata.org/">Wikidata</a>' }).addTo(map);
  // 施設と河口を結ぶ、ゆるく曲げた線（目安。川の実際の流れではない）
  const bend = (a, b) => { const p = [], k = .14, mx = (a[0] + b[0]) / 2 + (b[1] - a[1]) * k, my = (a[1] + b[1]) / 2 - (b[0] - a[0]) * k;
    for (let i = 0; i <= 24; i++) { const t = i / 24, u = 1 - t; p.push([u * u * a[0] + 2 * u * t * mx + t * t * b[0], u * u * a[1] + 2 * u * t * my + t * t * b[1]]); } return p; };
  const items = [], mouths = {};
  for (const f of D.facilities) {
    const link = `<b>${esc(f.name)}</b>` + f.ways.map(w => '<br>' + esc(w.text)).join('') + `<br><a href="resource/${esc(f.id)}.html">この施設のページ</a>`;
    for (const w of f.ways) if (w.basin) items.push({ basin: w.basin, sea: w.sea, pts: [f.at, D.basins[w.basin].at],
      line: L.polyline(bend(f.at, D.basins[w.basin].at), { color: '#0e5273', weight: 2, opacity: .75, interactive: false }).addTo(map) });
    const none = !f.ways.length;
    const dot = L.circleMarker(f.at, none ? { radius: 4, weight: 1, color: '#777', fillColor: '#fff', fillOpacity: 1 }
      : { radius: 6, weight: 1.5, color: '#fff', fillColor: '#b4531f', fillOpacity: 1 })
      .bindPopup(link).addTo(map);
    items.push({ dot, at: f.at, ways: f.ways, name: f.name,
      tip: none ? esc(f.name) + '（水源の川は未接続）' : `<b>${esc(f.name)}</b>` + f.ways.map(w => '<br>' + esc(w.text)).join('') });
  }
  for (const [q, b] of Object.entries(D.basins)) mouths[q] = L.circleMarker(b.at, { radius: 4.5, weight: 2, color: '#0e5273', fillColor: '#fff', fillOpacity: 1 })
    .bindTooltip(`${esc(b.name)}の河口（${esc(b.sea)}）`).addTo(map);
  const all = L.latLngBounds(D.facilities.map(f => f.at)).pad(.04);
  function pick(kind, key, label) {
    const hit = w => kind === 'all' || w[kind] === key, names = [];
    let box = L.latLngBounds([]);
    // せまい画面で名札が重ならないよう、4つ以上のときは名札を出さず、地図の下に名前を並べる
    const tags = kind !== 'all' && !(narrow && items.filter(i => i.dot && i.ways.some(hit)).length > 3);
    for (const i of items) {
      if (i.line) { const on = hit(i); i.line.setStyle({ opacity: on ? .85 : .08, weight: kind !== 'all' && on ? 3.5 : 2 }); if (on) i.pts.forEach(p => box.extend(p)); }
      else { const on = kind === 'all' || i.ways.some(hit); i.dot.setStyle({ opacity: on ? 1 : .25, fillOpacity: on ? 1 : .18 }); 
        i.dot.unbindTooltip(); i.dot.bindTooltip(on && tags ? esc(i.name) : i.tip, on && tags ? { permanent: true, direction: 'left', offset: [-6, 0], className: 'fname' } : {});
        if (on && kind !== 'all') { names.push(i.name); box.extend(i.at); i.dot.bringToFront(); } }
    }
    for (const [q, m] of Object.entries(mouths)) {
      const on = kind === 'all' || (kind === 'basin' ? q === key : D.basins[q].seaq === key);
      m.setStyle({ opacity: on ? 1 : .1, fillOpacity: on ? 1 : .1 }); m.unbindTooltip();
      const name = `${esc(D.basins[q].name)}の河口`;
      if (on && kind === 'basin') m.bindTooltip(name, { permanent: true, direction: narrow ? 'bottom' : 'right', offset: narrow ? [0, 6] : [6, 0], className: 'mouth' }); else m.bindTooltip(`${name}（${esc(D.basins[q].sea)}）`);
    }
    map.fitBounds(kind === 'all' ? all : box, { maxZoom: 11, paddingTopLeft: kind === 'all' ? [0, 0] : [!tags ? 30 : narrow ? 96 : 150, 40], paddingBottomRight: kind === 'all' ? [0, 0] : [narrow ? 50 : 130, 50], animate: false });   // 動きの途中に次のボタンが押されると Leaflet が移動を無視するので、すぐ切り替える
    document.querySelectorAll('.pick button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.kind === kind && (b.dataset.key || '') === (key || ''))));
    say.textContent = kind === 'all' ? D.allText : `${label}：${names.join('、')}`;
  }
  document.querySelectorAll('button[data-kind]').forEach(b => b.addEventListener('click', () => {
    pick(b.dataset.kind, b.dataset.key || null, b.dataset.label || '');
    if (b.classList.contains('see')) document.getElementById('wmap').scrollIntoView({ block: 'center' });
  }));
  map.fitBounds(all); pick('all', null, '');
  const h = new URLSearchParams(location.search).get('basin'), b = h && document.querySelector(`.pick button[data-key="${CSS.escape(h)}"]`);
  if (b) b.click();
})();"""


def watersystem_page(rows, flow, mouths):
    """水系のページ：遺産の水源の川が、どの本流を通ってどの海（湖）へ注ぐかを、地図と一覧で見せる。"""
    e = html.escape
    label = river_labels(flow)
    chains, no_qid = water_chains(rows, flow)
    mouth = {m["river_qid"]: m for m in mouths}
    groups, fac, basins = {}, {}, {}
    for r in rows:
        if r.get("lat") and r.get("lon"):
            fac[r["id"]] = {"id": r["id"], "name": r["name_ja"], "at": [float(r["lat"]), float(r["lon"])], "ways": []}
    for c in chains:
        r, chain, basin = c["row"], c["chain"], c["basin"]
        names = [n.strip() for n in (r.get("water_source_river") or "").replace("、", ";").split(";")]

        def lab(q):
            return label.get(q) or (names[c["index"]] if q == chain[0] and c["index"] < len(names) else q)
        sea = lab(chain[-1])
        text = " → ".join(lab(q) for q in chain) if basin else f"{sea}から直接"
        groups.setdefault(chain[-1], []).append((text, r, sea, basin))
        if basin and basin in mouth:
            basins[basin] = {"name": lab(basin), "sea": sea, "seaq": chain[-1],
                             "at": [float(mouth[basin]["lat"]), float(mouth[basin]["lon"])]}
        if r["id"] in fac:
            fac[r["id"]]["ways"].append({"text": text, "sea": chain[-1], "basin": basin if basin in mouth else None})
    sec = []
    for term, items in sorted(groups.items(), key=lambda kv: (-len({x[1]["id"] for x in kv[1]}), kv[1][0][2])):
        n, sea = len({x[1]["id"] for x in items}), items[0][2]
        lis = "".join(f'<li><a href="resource/{e(r["id"])}.html">{e(r["name_ja"])}</a>（{e(text)}）</li>'
                      for text, r, _, _ in sorted(items, key=lambda x: x[0]))
        see = (f'<button type="button" class="see" data-kind="sea" data-key="{e(term)}" data-label="{e(sea)}へ注ぐ川から水を引く遺産">地図で見る</button>'
               if any(x[3] in mouth for x in items) else "")
        sec.append(f'<section><h2>{e(sea)}（{n}施設）{see}</h2><ul>{lis}</ul></section>')
    shared = shared_basins(rows, flow)
    top = shared[0] if shared else None
    lead = (f'{"・".join(e(r["name_ja"]) for r in top[1])}の{len(top[1])}つの遺産は、同じ<b>{e(label[top[0]])}水系</b>の水を引いています。' if top else "")
    btns = "".join(f'<button type="button" data-kind="basin" data-key="{e(q)}" aria-pressed="false" data-label="{e(label[q])}水系の水を引く遺産">'
                   f'{e(label[q])}水系（{len(rs)}）</button>' for q, rs in shared)
    n_linked = len({c["row"]["id"] for c in chains})
    when = max((m["retrieved"] for m in mouths), default="")
    data = {"facilities": list(fac.values()), "basins": basins,
            "allText": f"全国：水源の川・湖がわかる{n_linked}施設と、その川が注ぐ{len(basins)}の河口。"}
    data_json = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    rest = "、".join(f'<a href="resource/{e(r["id"])}.html">{e(r["name_ja"])}</a>' for r in no_qid)
    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>水系でみる｜世界かんがい施設遺産（日本）LOD</title>
<meta name="description" content="日本の世界かんがい施設遺産が、どの川の水を引き、その川がどの海へ注ぐかを地図で見るページです。">
<link rel="stylesheet" href="vendor/leaflet/leaflet.css" integrity="sha256-p4NxAoJBhIIN+hmNHrzRCf9tD/miZyoHS5obTRR9BMY=">
<style>{PAGE_CSS}
{WATER_CSS}</style></head><body>
<nav><a href="index.html">地図</a><a href="people.html">造った人</a><a href="sparql.html">SPARQL</a><a href="quality.html">検証</a><a href="ontology.html">語彙</a><a href="en.html">English</a></nav>
<h1>水系でみる世界かんがい施設遺産</h1>
<p class="lead">{lead}水源の川を海までたどると、離れた遺産どうしのつながりが見えてきます。</p>
<div class="pick" role="group" aria-label="地図で見る水系"><button type="button" data-kind="all" aria-pressed="true">全国</button>{btns}</div>
<div id="wmap" role="region" aria-label="遺産と河口の地図"></div>
<p id="wsay" aria-live="polite"></p>
<ul class="key"><li><i style="background:#b4531f"></i>遺産（代表地点）</li><li><i style="border:2.5px solid #0e5273"></i>水源の川の河口</li><li><i style="border:1px solid #777;transform:scale(.8)"></i>水源の川が Wikidata の項目につながっていない遺産</li></ul>
<p><small>線は、遺産の代表地点と、水源の川が海へ出る河口を結んだ目安で、川の実際の流れではありません。流れのつながり（P403）は {e(flow[0]["retrieved"]) if flow else ""}、河口の座標（P625）は {e(when)} に Wikidata（CC0）から写しました（<a href="river_flow.csv">river_flow.csv</a>、<a href="river_mouth.csv">river_mouth.csv</a>）。</small></p>
<h2>注ぐ海・湖ごとの一覧</h2>
<p>同じ本流に合流する川から水を引く遺産は、同じ水系の水を分け合っています。同じ海にまとめた遺産でも、水系は違うことがあります。</p>
<div class="seas">{"".join(sec)}</div>
<h2>水源の川・湖が Wikidata の項目につながっていない施設（{len(no_qid)}施設）</h2>
<p><small>湧水・地下水、小さな川など、Wikidata に項目が見つからなかったもの。</small><br>{rest}</p>
<script type="application/json" id="wdata">{data_json}</script>
<script src="vendor/leaflet/leaflet.js" integrity="sha256-20nQCchB9co0qIjJZRGuk2/Z9VM+kNiyxNV1lvTlZBo="></script>
<script>
{WATER_JS}
</script>
</body></html>
"""


def fill_index_numbers(docs, rows, flow, st):
    """トップページ（docs/index.html）の文の中の件数を、いまのデータの数に合わせる（<span data-n="…"> の中だけを書き換える）。"""
    p = docs / "index.html"
    if not p.exists():
        return
    shared = {river_labels(flow)[q]: len(rs) for q, rs in shared_basins(rows, flow)}
    nums = {"facilities": len(rows), "sources": len({u for r in rows for u in conv.split_urls(r.get("source_url"))} | st["sources"] | st["origin_sources"] | st["fact_sources"]),
            "tone": shared.get("利根川", 0), "named": st["named"], "persons": st["persons"], "orgs": st["orgs"],
            "unknown": st["unknown"], "ruler": st["ruler"], "rulerkept": st["ruler_kept"], "local": st["local"], "known": st["origin_known"],
            "facts": st["facts"], "works": st["works"], "fast": st["fast"], "slow": st["slow"]}
    old = p.read_text(encoding="utf-8")
    new = re.sub(r'(<span data-n="(\w+)">)\d*(</span>)', lambda m: f"{m[1]}{nums[m[2]]}{m[3]}", old)
    if new != old:
        p.write_text(new, encoding="utf-8")


def quality_ttl(rows, base, terrain, addr, imgs, today, st, own):
    """検証レポートの数値を、W3C の Data Quality Vocabulary（DQV）で機械が読める形にする（quality.ttl）。"""
    from rdflib import Graph, Literal, Namespace, URIRef, RDF
    from rdflib.namespace import XSD, SKOS, DCTERMS
    DQV = Namespace("http://www.w3.org/ns/dqv#")
    W = Namespace(base + "ontology#")
    q = Graph()
    q.bind("dqv", DQV); q.bind("skos", SKOS); q.bind("dcterms", DCTERMS); q.bind("whis", W)
    ds = URIRef(base + "dataset")
    n = len(rows)

    def measure(key, label, definition, value, dim):
        m = W["metric-" + key]
        q.add((m, RDF.type, DQV.Metric))
        q.add((m, SKOS.prefLabel, Literal(label, lang="ja")))
        q.add((m, SKOS.definition, Literal(definition, lang="ja")))
        q.add((m, DQV.expectedDataType, XSD.decimal))
        q.add((m, DQV.inDimension, W["dimension-" + dim]))
        qm = URIRef(base + f"quality.ttl#{key}")
        q.add((qm, RDF.type, DQV.QualityMeasurement))
        q.add((qm, DQV.computedOn, ds))
        q.add((qm, DQV.isMeasurementOf, m))
        q.add((qm, DQV.value, Literal(f"{value:.4f}", datatype=XSD.decimal)))
        q.add((qm, DCTERMS.date, Literal(today, datatype=XSD.date)))
        q.add((ds, DQV.hasQualityMeasurement, qm))

    for dim, lab in [("completeness", "完全性"), ("accuracy", "正確さ"), ("provenance", "来歴"), ("linkability", "つながり")]:
        d = W["dimension-" + dim]
        q.add((d, RDF.type, DQV.Dimension)); q.add((d, SKOS.prefLabel, Literal(lab, lang="ja")))
    measure("source-coverage", "出典のある施設の割合", "出典URLが1つ以上ある施設の数÷施設の数",
            sum(1 for r in rows if conv.split_urls(r.get("source_url"))) / n, "provenance")
    for col, lab in [("lat", "座標"), ("built_year", "建設年"), ("irrigated_area_ha", "かんがい面積"),
                     ("managing_org", "管理者"), ("name_en", "英語名")]:
        measure(f"completeness-{col}", f"{lab}がある施設の割合", f"{lab}の値がある施設の数÷施設の数（空欄は不明の意味）",
                sum(1 for r in rows if (r.get(col) or "").strip()) / n, "completeness")
    measure("completeness-built_year_or_period", "建設年または建設時期がある施設の割合",
            "建設年か、建設時期（資料の表現。年に換算しない）の値がある施設の数÷施設の数",
            sum(1 for r in rows if (r.get("built_year") or r.get("built_period") or "").strip()) / n, "completeness")
    ts = [current_terrain(r, terrain.get(r["id"])) for r in rows]
    chk = [t for t in ts if t.get("gsi_elevation_api_m")]
    if chk:
        from decimal import Decimal, ROUND_HALF_UP
        mesh = {"DEM1A": "1m", "DEM5A": "5m", "DEM5B": "5m", "DEM5C": "5m", "DEM10B": "10m"}
        ok = 0
        for t in chk:
            m_ = mesh.get(t.get("elevation_dem"), "")
            qq = Decimal("1") if m_ == "10m" else Decimal("0.1")
            ok += (Decimal(t["elevation_m"]).quantize(qq, ROUND_HALF_UP) == Decimal(t["gsi_elevation_api_m"]).quantize(qq, ROUND_HALF_UP)
                   and t.get("gsi_elevation_api_mesh") == m_)
        measure("elevation-agreement", "標高が国土地理院の標高表示と一致した割合",
                "国土地理院の標高APIの値（同じ単位に丸める）と、使った標高モデルの種類が一致した地点の数÷照合した地点の数", ok / len(chk), "accuracy")
    xs = [x for x in (wikidata_crosscheck_current(rows) or [])
          if x.get("facility_type") in ("ため池", "堰", "揚水機場") and x.get("distance_km")]
    if xs:
        measure("wikidata-point-agreement", "点の施設の座標が Wikidata と1km以内の割合",
                "ため池・堰・揚水機場で、Wikidata の座標（P625）から1km以内にある施設の数÷比べた施設の数",
                sum(1 for x in xs if float(x["distance_km"]) <= 1) / len(xs), "accuracy")
    measure("address-link-coverage", "住所LODにつないだ代表地点の割合", "住所LODの IRI がある施設の数÷施設の数",
            sum(1 for r in rows if (addr.get(r["id"]) or [{}])[0].get("loa_uri")) / n, "linkability")
    measure("wikidata-same-coverage", "Wikidata と「同じ施設」でつないだ施設の割合", "owl:sameAs がある施設の数÷施設の数",
            sum(1 for r in rows if r.get("verified") == "1" and r.get("wikidata_qid")) / n, "linkability")
    measure("builder-coverage", "造った人の名前がわかる施設の割合", "造ることに関わった人か組織が1つ以上記録されている施設の数÷施設の数",
            st["named"] / n, "completeness")
    measure("fact-quotation-verified", "抜き書きが出典の本文にあると確かめた数字の割合", "プログラムで出典の本文と照らし合わせて一致した数字の数÷資料に書かれた数字の数", st["fact_text"] / st["facts"], "provenance")
    measure("irrigated-area-now-coverage", "いまのかんがい面積が1つ以上の資料でわかる施設の割合", "いまのかんがい面積（一部の水路だけの値を含む）が書かれた資料がある施設の数÷施設の数", st["area_now"] / n, "completeness")
    measure("origin-coverage", "始めた側がわかる施設の割合", "だれが始めたかを、資料をもとに分けられた施設の数÷施設の数", st["origin_known"] / n, "completeness")
    measure("caretaker-coverage", "いま守っている側がわかる施設の割合", "いま守っている人や団体がわかる施設の数÷施設の数（問い合わせ先だけのものを含む）",
            (n - st["care_unknown"]) / n, "completeness")
    measure("own-uri-resolvable", "このデータの URI がページかファイルにつながる割合",
            "このデータで作った URI（施設・座標・人物・語彙など）のうち、公開しているページかファイルにつながるものの数÷URI の種類の数",
            (own[0] - len(own[1])) / own[0], "accuracy")
    ws = wikidata_status(rows)
    if ws is not None:
        measure("wikidata-backlinks", "Wikidata からリンクされている施設の割合",
                "Wikidata の項目の詳細情報URL（P973）からこのデータの施設ページにリンクされている施設の数÷施設の数",
                ws["facilities"] / n, "linkability")
    rep, _ = link_report_current()
    if rep:
        measure("link-health", "開けたリンクの割合", "毎月のリンク健康診断で開けたURLの数÷確かめたURLの数",
                sum(1 for x in rep if x.get("ok") == "1") / len(rep), "accuracy")
    return q.serialize(format="turtle")


def quality_terms(ttl, base):
    """quality.ttl で使う指標と観点の名前・説明（語彙のページに載せて、その URI を開けるようにする）。"""
    from rdflib import Graph, RDF, URIRef
    from rdflib.namespace import SKOS
    q = Graph().parse(data=ttl, format="turtle")
    out = []
    for kind, note in [("Metric", ""), ("Dimension", "指標をまとめる観点")]:
        for m in sorted(q.subjects(RDF.type, URIRef("http://www.w3.org/ns/dqv#" + kind))):
            out.append((str(m).rsplit("#", 1)[1], str(q.value(m, SKOS.prefLabel)), str(q.value(m, SKOS.definition) or note)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    ap.add_argument("--creator", default="【氏名またはハンドルネーム】")
    ap.add_argument("--modified", default="2026-12-31")
    ap.add_argument("--doi", default="")
    ap.add_argument("--csv", default=str(ROOT / "data" / "whis_japan.csv"))
    ap.add_argument("--prefqid", default=str(ROOT / "data" / "prefecture_qid.csv"))
    ap.add_argument("--docs", default=str(ROOT / "docs"))
    ap.add_argument("--images", default=str(ROOT / "data" / "images.csv"))
    ap.add_argument("--extlinks", default=str(ROOT / "data" / "external_links.csv"))
    ap.add_argument("--terrain", default=str(ROOT / "data" / "point_terrain.csv"))
    ap.add_argument("--addrlinks", default=str(ROOT / "data" / "address_links.csv"))
    ap.add_argument("--riverflow", default=str(ROOT / "data" / "river_flow.csv"))
    ap.add_argument("--rivermouth", default=str(ROOT / "data" / "river_mouth.csv"))
    for name in ["people", "builders", "builders_unknown", "farmland_links", "curriculum_links", "origins", "caretakers", "facts"]:
        ap.add_argument("--" + name.replace("_", "-"), default=str(ROOT / "data" / f"{name}.csv"))
    a = ap.parse_args(argv)
    base = a.base.rstrip("/") + "/"
    docs = Path(a.docs)
    (docs / "resource").mkdir(parents=True, exist_ok=True)

    rc = conv.main(["--csv", a.csv, "--base", base, "--prefqid", a.prefqid,
                    "--out-ttl", str(docs / "whis_japan.ttl"), "--out-geojson", str(docs / "whis_japan.geojson"),
                    "--creator", a.creator, "--modified", a.modified, "--doi", a.doi,
                    "--images", a.images, "--extlinks", a.extlinks, "--terrain", a.terrain, "--addrlinks", a.addrlinks,
                    "--riverflow", a.riverflow, "--wdlabels", str(ROOT / "data" / "wikidata_labels.csv"),
                    "--people", a.people, "--builders", a.builders, "--farmland", a.farmland_links, "--curriculum", a.curriculum_links,
                    "--origins", a.origins, "--caretakers", a.caretakers, "--facts", a.facts])
    from rdflib import Graph, URIRef
    g = Graph().parse(docs / "whis_japan.ttl", format="turtle")
    (docs / "whis_japan.jsonld").write_text(stable_jsonld(g), encoding="utf-8")
    (docs / "whis_japan.nt").write_text(stable_nt(g), encoding="utf-8")
    (docs / "site_base.js").write_text(
        "// lod.py build が作るファイル。施設などの URI の土台（SPARQL のページが使う）\n"
        f"window.WHIS_BASE = {json.dumps(base)};\n", encoding="utf-8")   # 1行1トリプル（大量処理・差分比較向け）
    shutil.copyfile(a.csv, docs / "whis_japan.csv")
    images = conv.load_optional_csv(a.images)
    exts = conv.load_optional_csv(a.extlinks)
    terrain = conv.load_optional_csv(a.terrain)
    addr = conv.load_optional_csv(a.addrlinks)
    flow = conv.load_rows(a.riverflow)
    mouths = conv.load_rows(a.rivermouth)
    people, builders = conv.load_rows(a.people), conv.load_rows(a.builders)
    unknown, curriculum = conv.load_rows(a.builders_unknown), conv.load_rows(a.curriculum_links)
    farmland = conv.load_optional_csv(a.farmland_links)
    origins, caretakers = conv.load_rows(a.origins), conv.load_rows(a.caretakers)
    facts = conv.load_rows(a.facts)
    st = dict(people_mod.stats(people, builders, unknown), **origins_mod.stats(origins, caretakers), **facts_mod.stats(facts))
    for src in [a.images, a.extlinks, a.terrain, a.addrlinks, a.riverflow, a.rivermouth,
                a.people, a.builders, a.builders_unknown, a.farmland_links, a.curriculum_links,
                a.origins, a.caretakers, a.facts, str(ROOT / "data" / "wikidata_labels.csv")]:
        if Path(src).exists():
            shutil.copyfile(src, docs / Path(src).name)
    # 地図の部品（背景の切り替え・昔の航空写真の重ね合わせ）
    shutil.copyfile(ROOT / "templates" / "gsi_layers.js", docs / "gsi_layers.js")
    (docs / "void.ttl").write_text(void_ttl(g, base), encoding="utf-8")
    shapes = ROOT / "shapes" / "whis_shapes.ttl"
    if shapes.exists():
        (docs / "shapes.ttl").write_text(
            shapes.read_text(encoding="utf-8").replace("REPLACE_BASE", base.rstrip("/")), encoding="utf-8")

    with open(a.csv, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        (docs / "resource" / f"{r['id']}.html").write_text(
            resource_page(r, base, a.creator, images.get(r["id"]), exts.get(r["id"]), terrain.get(r["id"]), addr.get(r["id"]),
                          people_mod.builders_html(r, builders, unknown, people, curriculum) + origins_mod.facility_html(r, origins, caretakers)
                          + facts_mod.facility_html(r, facts),
                          people_mod.farmland_html(farmland.get(r["id"]))),
            encoding="utf-8")
        # 施設ごとの機械可読ファイル（その施設を主語とする三つ組と、座標・造った人との関わり・人物・写真）
        s = URIRef(base + "resource/" + r["id"])
        sub = Graph()
        for pfx, ns in g.namespaces():
            sub.bind(pfx, ns)
        for t in g.triples((s, None, None)):
            sub.add(t)
        PROV = "http://www.w3.org/ns/prov#"
        nodes = {URIRef(str(s) + x) for x in ("#geometry", "#origin", "#care")} | set(g.objects(s, URIRef(PROV + "qualifiedAttribution")))
        nodes |= set(g.objects(s, URIRef(base + "ontology#contributor"))) | set(g.objects(s, URIRef(base + "ontology#sourcedValue")))
        nodes |= set(g.objects(s, URIRef(base + "ontology#farmlandArea"))) | set(g.objects(s, URIRef(base + "ontology#curriculumItem")))
        for node in nodes:
            for t in g.triples((node, None, None)):
                sub.add(t)
        for _, _, img in g.triples((s, URIRef("https://schema.org/image"), None)):
            for t in g.triples((img, None, None)):
                sub.add(t)
        (docs / "resource" / f"{r['id']}.ttl").write_text(sub.serialize(format="turtle"), encoding="utf-8")
        (docs / "resource" / f"{r['id']}.jsonld").write_text(stable_jsonld(sub), encoding="utf-8")
    (docs / "ontology.html").write_text(ontology_page(base, quality_terms(
        quality_ttl(rows, base, terrain, addr, images, a.modified, st, (1, [])), base)), encoding="utf-8")
    (docs / "en.html").write_text(english_page(rows, base, terrain, images, st), encoding="utf-8")
    (docs / "watersystems.html").write_text(watersystem_page(rows, flow, mouths), encoding="utf-8")
    (docs / "people.html").write_text(
        people_mod.people_page(rows, base, people, builders, unknown, curriculum, PAGE_CSS), encoding="utf-8")
    (docs / "people.ttl").write_text(people_mod.people_graph(g, base).serialize(format="turtle"), encoding="utf-8")
    (docs / "origins.html").write_text(origins_mod.page(rows, origins, caretakers, PAGE_CSS), encoding="utf-8")
    (docs / "facts.html").write_text(facts_mod.page(rows, facts, PAGE_CSS), encoding="utf-8")
    fill_index_numbers(docs, rows, flow, st)
    own = own_uri_problems(g, base, docs)
    if own[1]:
        print("このデータの URI のうち、開けないものがあります：\n  " + "\n  ".join(own[1][:20]), file=sys.stderr)
        return 1
    (docs / "quality.ttl").write_text(quality_ttl(rows, base, terrain, addr, images, a.modified, st, own), encoding="utf-8")
    (docs / "quality.html").write_text(quality_page(rows, base, terrain, addr, images, g, a.modified, st, farmland, own), encoding="utf-8")
    print(f"施設ページ {len(rows)} 件（HTML・Turtle・JSON-LD）、ontology.html、JSON-LD、CSV を {docs} に出力しました")
    return rc


if __name__ == "__main__":
    sys.exit(main())
