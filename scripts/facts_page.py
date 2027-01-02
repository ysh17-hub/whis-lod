"""資料に書かれた数字（data/facts.csv）の検査・RDF・ページ。

  facts.html         「3か月で掘った用水、130年かけた用水」。工期の図、面積の昔と今、資料で数字が違うところ
  施設ページの節     「資料に書かれた数字」（…/resource/WHIS-JP-019#fact-3 のように、1つの数字ごとに開ける）

決まり：
  - 1行に1つの数字と、それが書いてある出典を1つ書く。資料で数字が違っても、どちらも残す。
  - quote_ja は、出典の文の短い抜き書き。checked が「本文」の行は、scripts/check_facts.py が出典の本文にあるかを機械で確かめる。
  - いつの値か（when_ja）を、いま・造ったころ・昔・計画に分ける。資料から決められないときは空にする。
  - whis_japan.csv のかんがい面積は「いま」の値だけ。資料の差が1割より大きいときは空欄にする（area_problem が確かめる）。
"""
import html
import re
from collections import defaultdict
from urllib.parse import urlsplit

e = html.escape
QUDT = "http://qudt.org/vocab/unit/"

KINDS = {
    # 表の値: (URI の末尾, 英語, 単位, QUDT の単位, 説明)
    "始めた年": ("start", "year the work began", "年", "", "工事に取りかかった年。許可を受けた年のときは、part にそう書く。"),
    "できた年": ("complete", "year completed or opened", "年", "", "完成した年、造られた年、使い始めた年。"),
    "工期": ("duration", "construction period", "か月", "MO", "工事にかかった期間。資料の「3年半」は42か月のように、月に直した。"),
    "長さ": ("length", "length", "km", "KiloM", "水路・トンネル・堰の長さ。"),
    "働いた人": ("workers", "labour (number of people)", "人", "NUM", "工事で働いた人の数。多くは延べの数で、資料が延べと書いているかは引用でわかる。"),
    "かんがい面積": ("area", "irrigated area", "ha", "HA", "水を引いている（いた）田畑の広さ。"),
    "貯水量": ("storage", "storage capacity", "m3", "M3", "ため池にためられる水の量。"),
}
WHENS = {
    "いま": ("now", "at present", "資料が、いまの値として書いている。"),
    "造ったころ": ("then", "when built", "造ったころの値。"),
    "昔": ("past", "in the past", "造ったあとの、昔の値（最盛期など）。"),
    "計画": ("plan", "planned", "計画した値。"),
}
CHECKED = {
    "本文": "引用が出典の本文にあることを、プログラムで確かめた",
    "画像": "文字が画像になっている資料か、プログラムでは取れない資料。生成AIが読み取り、文字認識などで確かめ直した",
    "消失": "公開元から消えた資料",
}
REWORK = re.compile("築き直し|改修|付け替え|まとめる")     # はじめて造った工事ではないもの


def num(f):
    v = float(f["value"])
    return int(v) if v == int(v) else v


def whole(f):
    """施設ぜんたいの値か（一部の水路だけの値ではないか）。"""
    return not f["part_ja"] or "合計" in f["part_ja"]


def by_id(facts):
    d = defaultdict(list)
    for f in facts:
        d[f["id"]].append(f)
    return d


def area_problem(r, fs):
    """whis_japan.csv のかんがい面積が、facts.csv の「いま」の値と合っているか。"""
    now = [f for f in fs if f["kind"] == "かんがい面積" and f["when_ja"] == "いま"]
    wh, parts = [num(f) for f in now if whole(f)], [num(f) for f in now if not whole(f)]
    main = float(r["irrigated_area_ha"]) if (r.get("irrigated_area_ha") or "").strip() else None
    if wh and max(wh) <= 1.1 * min(wh):
        return "" if main in wh else f"かんがい面積 {main} が、いまの値 {wh} のどれでもありません"
    if wh:
        return "" if main is None else f"いまのかんがい面積が資料で1割より違う（{wh}）ので、空欄にします"
    if main is not None and main != sum(parts):
        return f"かんがい面積 {main} の裏づけ（いまの値）が facts.csv にありません"
    return ""


def validate(rows, facts):
    problems, ids, fb = [], {r["id"] for r in rows}, by_id(facts)
    for i, fs in fb.items():
        if i not in ids:
            problems.append(f"facts.csv {i}: 施設がありません")
        if [f["no"] for f in fs] != [str(n + 1) for n in range(len(fs))]:
            problems.append(f"facts.csv {i}: no は1から順に（URI の一部なので、行を足すときは最後に足す）")
    for f in facts:
        k = f"facts.csv {f['id']} {f['no']}"
        if f["kind"] not in KINDS or f["unit"] != KINDS[f["kind"]][2]:
            problems.append(f"{k}: kind か unit が決めた値ではありません")
        elif not re.fullmatch(r"\d+(\.\d+)?", f["value"]) or float(f["value"]) <= 0:
            problems.append(f"{k}: value が数字ではありません（{f['value']}）")
        elif KINDS[f["kind"]][2] == "年" and not re.fullmatch(r"\d{3,4}", f["value"]):
            problems.append(f"{k}: 年は西暦で書きます（{f['value']}）")
        if f["when_ja"] and f["when_ja"] not in WHENS or f["checked"] not in CHECKED:
            problems.append(f"{k}: when_ja か checked が決めた値ではありません")
        if not f["quote_ja"] or not f["source_url"].startswith("http") or not re.fullmatch(r"\d{4}-\d\d-\d\d", f["checked_on"]):
            problems.append(f"{k}: 引用・出典・確かめた日のどれかが空です")
    for r in rows:
        fs = fb.get(r["id"], [])
        p = area_problem(r, fs)
        if p:
            problems.append(f"{r['id']}: {p}")
        years = {f["value"] for f in fs if f["unit"] == "年"}
        if r["built_year"] and r["built_year"] not in years:
            problems.append(f"{r['id']}: 建設年 {r['built_year']} の裏づけが facts.csv にありません")
    return problems


def years_differ(ps):
    """同じ工事の、資料に書かれた工期と、始めた年・できた年の差が、1年より違うか（曽代用水：「10年」と 1663〜1669年）。"""
    v = {k: [num(f) for f in ps if f["kind"] == k] for k in ("始めた年", "できた年", "工期")}
    return all(v.values()) and min(abs(d / 12 - (b - a)) for d in v["工期"] for a in v["始めた年"] for b in v["できた年"]) > 1


def works(facts):
    """工期のわかる工事を、短い順に並べる。資料に工期がなければ、始めた年とできた年の差を使う（calc）。
    資料の工期と年の差が1年より違うときは、両方を端にした幅で示す。"""
    out = []
    for i, fs in by_id(facts).items():
        parts = defaultdict(list)
        for f in fs:
            if not REWORK.search(f["part_ja"]):
                parts[f["part_ja"]].append(f)
        for part, ps in parts.items():
            got = [f for f in ps if f["kind"] == "工期"]
            years = {k: sorted(num(f) for f in ps if f["kind"] == k) for k in ("始めた年", "できた年")}
            if got:
                m = [num(f) for f in got]
                if years_differ(ps):
                    m.append(12 * (years["できた年"][-1] - years["始めた年"][0]))
                    got = got + [f for f in ps if f["kind"] in years]
                out.append({"id": i, "part": part, "lo": min(m), "hi": max(m), "calc": False, "facts": got})
            elif years["始めた年"] and years["できた年"] and years["できた年"][-1] > years["始めた年"][0]:
                m = 12 * (years["できた年"][-1] - years["始めた年"][0])
                out.append({"id": i, "part": part, "lo": m, "hi": m, "calc": True,
                            "facts": [f for f in ps if f["kind"] in years]})
    return sorted(out, key=lambda w: (w["lo"], w["hi"], w["id"]))


def conflicts(facts):
    """同じものの数字が資料で違うところ。年は1年でも、ほかは1割より違えば数える。"""
    groups = defaultdict(list)
    for f in facts:
        if f["kind"] != "始めた年" and not (f["kind"] == "かんがい面積" and not f["when_ja"]):
            groups[(f["id"], f["kind"], f["part_ja"], f["when_ja"])].append(f)
    out = []
    for key, fs in groups.items():
        v = [num(f) for f in fs]
        if max(v) > min(v) if fs[0]["unit"] == "年" else max(v) > 1.1 * min(v):
            out.append((key, sorted(fs, key=num)))
    parts = defaultdict(list)
    for f in facts:
        parts[(f["id"], f["part_ja"])].append(f)
    for (i, part), ps in parts.items():
        if years_differ(ps):
            out.append(((i, "工期", part, ""), [f for f in ps if f["kind"] in ("始めた年", "できた年", "工期")]))
    return sorted(out, key=lambda x: x[0][0])


def changes(facts):
    """施設ぜんたいの面積が、造ったころ・昔と、いまの両方わかるもの。[(id, 昔の事実, いまの事実または合計)]"""
    out = []
    for i, fs in by_id(facts).items():
        a = [f for f in fs if f["kind"] == "かんがい面積"]
        old = [f for f in a if whole(f) and f["when_ja"] in ("造ったころ", "昔")]
        now = [f for f in a if whole(f) and f["when_ja"] == "いま"]
        parts = [f for f in a if not whole(f) and f["when_ja"] == "いま"]
        if now and max(map(num, now)) > 1.1 * min(map(num, now)):
            continue
        n = num(max(now, key=num)) if now else sum(map(num, parts))
        if old and n:
            o = max(old, key=num)
            out.append((i, o, n, now or parts))
    return sorted(out, key=lambda x: x[2] / num(x[1]))


def stats(facts):
    w = works(facts)
    area = lambda when: {f["id"] for f in facts if f["kind"] == "かんがい面積" and f["when_ja"] == when}
    return {"facts": len(facts), "facts_fac": len({f["id"] for f in facts}), "fact_text": sum(f["checked"] == "本文" for f in facts),
            "fact_image": sum(f["checked"] == "画像" for f in facts), "fact_lost": sum(f["checked"] == "消失" for f in facts),
            "works": len(w), "works_fac": len({x["id"] for x in w}), "fast": sum(x["hi"] <= 12 and not x["calc"] for x in w), "slow": sum(x["lo"] >= 120 for x in w),
            "fact_conflicts": len(conflicts(facts)), "fact_conflict_fac": len({k[0] for k, _ in conflicts(facts)}),
            "area_now": len(area("いま")), "area_any": len({f["id"] for f in facts if f["kind"] == "かんがい面積"}),
            "fact_sources": {f["source_url"] for f in facts}}


def show(f):
    """数字を読みやすく書く。"""
    v, u = num(f), f["unit"]
    if u == "か月":
        return months(v)
    if u == "人":
        n = f"{v // 10000}万" + (f"{v % 10000:,}" if v % 10000 else "") if v >= 10000 else f"{v:,}"
        return ("延べ" if "延べ" in f["quote_ja"] else "") + n + "人"
    if u == "m3":
        return (f"{v // 10000:,}万m³" if v % 10000 == 0 else f"{v:,}m³")
    return f"{v}年" if u == "年" else f"{v:,}{u}"


def months(m):
    if m < 12:
        return f"{m}か月"
    return f"{m // 12}年" + ("" if m % 12 == 0 else "半" if m % 12 == 6 else f"{m % 12}か月")


def span(w):
    """工期の書き方。年の差から計算したものは「約」を付け、資料で違うものは「5〜6か月」のように書く。"""
    lo, hi = months(w["lo"]), months(w["hi"])
    unit = "か月" if lo.endswith("か月") and hi.endswith("か月") else "年" if lo.endswith("年") and hi.endswith("年") else ""
    return ("約" if w["calc"] else "") + (lo if lo == hi else f"{lo.removesuffix(unit)}〜{hi}")


def node(base, f):
    return f"{base}resource/{f['id']}#fact-{f['no']}"


def add_to_graph(g, base, facts):
    """RDF。施設 → #fact-番号。値は rdf:value、単位は QUDT、種類といつの値かは SKOS の概念。"""
    from rdflib import Literal, Namespace, RDF, RDFS, URIRef
    from rdflib.namespace import DCTERMS, SKOS, XSD
    W, Q = Namespace(base + "ontology#"), Namespace("http://qudt.org/schema/qudt/")
    g.bind("qudt", Q)
    g.add((W.SourcedValue, RDF.type, RDFS.Class))
    g.add((W.SourcedValue, RDFS.label, Literal("資料に書かれた数字（1つの数字と1つの出典）", lang="ja")))
    g.add((W.SourcedValue, RDFS.label, Literal("a figure stated in one source", lang="en")))
    for prop, ja, en in [
        (W.sourcedValue, "資料に書かれた数字（値・単位・引用・出典は、つないだ先に書く）", "a figure stated in a source (value, unit, quotation and source)"),
        (W.valueKind, "数字の種類（SKOS の概念。工期、長さ、かんがい面積など）", "what the figure measures (SKOS concept)"),
        (W.valueTime, "いつの値か（SKOS の概念。いま、造ったころ、昔、計画）", "when the figure applies (SKOS concept)"),
        (W.valuePart, "施設のどの部分の値か（空なら全体）", "which part of the structure the figure is about"),
        (W.quotation, "出典の文の短い抜き書き", "short quotation from the source"),
        (W.checkedBy, "確かめ方（本文＝引用が出典の本文にあることをプログラムで確かめた、画像＝生成AIが画像などから読み取り、文字認識などで確かめ直した、消失＝公開元から消えた資料）",
         "how the quotation was checked: matched by program, read from an image by AI and re-checked with OCR or a second reading, or source no longer online"),
        (W.checkedOn, "確かめた日", "date checked"),
    ]:
        g.add((prop, RDF.type, RDF.Property))
        g.add((prop, RDFS.label, Literal(ja, lang="ja")))
        g.add((prop, RDFS.label, Literal(en, lang="en")))
    for scheme, title, title_en, pre, items in [
            (W.valueKindScheme, "数字の種類", "Kinds of figures", "kind-", [(k, v[0], v[1], v[4]) for k, v in KINDS.items()]),
            (W.valueTimeScheme, "いつの値か", "When the figure applies", "time-", [(k, *v) for k, v in WHENS.items()])]:
        g.add((scheme, RDF.type, SKOS.ConceptScheme))
        g.add((scheme, SKOS.prefLabel, Literal(title, lang="ja")))
        g.add((scheme, SKOS.prefLabel, Literal(title_en, lang="en")))
        for ja, slug, en, d in items:
            c = W[pre + slug]
            for t in [(RDF.type, SKOS.Concept), (SKOS.inScheme, scheme), (SKOS.topConceptOf, scheme),
                      (SKOS.prefLabel, Literal(ja, lang="ja")), (SKOS.prefLabel, Literal(en, lang="en")), (SKOS.definition, Literal(d, lang="ja"))]:
                g.add((c, *t))
            g.add((scheme, SKOS.hasTopConcept, c))
    for f in facts:
        s, n, k = URIRef(base + "resource/" + f["id"]), URIRef(node(base, f)), KINDS[f["kind"]]
        g.add((s, W.sourcedValue, n))
        g.add((n, RDF.type, W.SourcedValue))
        g.add((n, W.valueKind, W["kind-" + k[0]]))
        year = f["unit"] == "年"
        g.add((n, RDF.value, Literal(f["value"].zfill(4) if year else f["value"], datatype=XSD.gYear if year else XSD.decimal)))
        if k[3]:
            g.add((n, Q.unit, URIRef(QUDT + k[3])))
        g.add((n, RDFS.label, Literal("：".join(x for x in [f["part_ja"], f["kind"]] if x) + " " + show(f) + (f"（{f['when_ja']}）" if f["when_ja"] else ""), lang="ja")))
        if f["part_ja"]:
            g.add((n, W.valuePart, Literal(f["part_ja"], lang="ja")))
        if f["when_ja"]:
            g.add((n, W.valueTime, W["time-" + WHENS[f["when_ja"]][0]]))
        g.add((n, W.quotation, Literal(f["quote_ja"], lang="ja")))
        g.add((n, W.checkedBy, Literal(f["checked"], lang="ja")))
        g.add((n, W.checkedOn, Literal(f["checked_on"], datatype=XSD.date)))
        g.add((n, DCTERMS.source, URIRef(f["source_url"])))


def src(f):
    return f'<a href="{e(f["source_url"])}">出典（{e(urlsplit(f["source_url"]).netloc)}）</a>'


def facility_html(r, facts):
    """施設ページの節。"""
    fs = by_id(facts).get(r["id"])
    if not fs:
        return ""
    trs = ""
    for f in fs:
        sub = "、".join(x for x in [f["part_ja"], f["when_ja"]] if x)
        how = "" if f["checked"] == "本文" else f"　<small>（{'画像などから読み取り' if f['checked'] == '画像' else '公開元から消えた資料'}）</small>"
        trs += (f'<tr id="fact-{e(f["no"])}"><th>{e(f["kind"])}' + (f'<br><small>{e(sub)}</small>' if sub else "") + '</th>'
                f'<td><b>{e(show(f))}</b>　「{e(f["quote_ja"])}」{how}<br><small>{src(f)}</small></td></tr>')
    return (f'<h2>資料に書かれた数字</h2><table>{trs}</table>'
            '<p><small>資料によって数字が違うときも、消さずに並べています。<a href="../facts.html">工期や面積をほかの遺産とくらべる</a>。</small></p>')


CSS = """body{max-width:960px}p{max-width:44em}
h1,h2{font-family:"Hiragino Mincho ProN","Yu Mincho","Noto Serif CJK JP","Noto Serif JP",serif;font-weight:600}
h1{font-size:clamp(26px,4vw,38px);line-height:1.45;margin:.7em 0 .5em}h1 span{display:inline-block}
h2{font-size:22px;margin:2.4em 0 .6em}.lead{font-size:16px;line-height:1.95}
.key{display:flex;flex-wrap:wrap;gap:6px 20px;margin:0 0 6px;padding:0;list-style:none;font-size:14px}
.key i{display:inline-block;width:12px;height:12px;border-radius:50%;box-sizing:border-box;background:#075c8c;vertical-align:-1px;margin-right:6px}
.key i.c{background:#fff;border:3px solid #075c8c}
.fig{margin:26px 0 8px;padding:0;position:relative}
.ax,.wk{display:grid;grid-template-columns:15.5em minmax(0,1fr) 9.5em;gap:0 14px;align-items:center}
.ax{font-size:12.5px;color:#56656b;height:24px;position:sticky;top:0;background:#fff;z-index:2}
.pl{position:relative;height:100%}
.ax .pl span{position:absolute;top:3px;transform:translateX(-50%);white-space:nowrap}.ax .pl span:first-child{transform:none}.ax .pl span:last-child{transform:translateX(-100%)}
.wk{min-height:34px;border-top:1px solid #e3eaea;color:inherit;text-decoration:none;font-size:14.5px;line-height:1.4}
.wk:last-of-type{border-bottom:1px solid #e3eaea}
.wk:hover,.wk:focus-visible{background:#eef5f8;outline:none}.wk:focus-visible{box-shadow:inset 0 0 0 2px #e0a100}
.wk .nm{padding:5px 0;color:#075c8c;text-decoration:underline;text-underline-offset:3px;text-decoration-color:#a9c6d6}.wk .nm small{display:block;color:#56656b}
.wk .v{white-space:nowrap}.wk .v b{font-weight:600}.wk .v small{color:#56656b}
.wk .pl{min-height:34px;background:linear-gradient(#dfe7e8,#dfe7e8) 0 50%/100% 1px no-repeat}
.wk .g{position:absolute;top:0;bottom:0;width:1px;background:#e9efef}
.dot{position:absolute;top:50%;width:14px;height:14px;margin:-7px 0 0 -7px;border-radius:50%;background:#075c8c;box-sizing:border-box;box-shadow:0 0 0 2px #fff}
.dot.c{background:#fff;border:3px solid #075c8c}
.ln{position:absolute;top:50%;height:4px;margin-top:-2px;background:#075c8c}
#osay{min-height:3.4em;margin:10px 0 0;font-size:14px;line-height:1.7;color:#37474f;max-width:none}
.can li{margin-bottom:10px;line-height:1.8;max-width:44em}
.wide table{font-size:14px;width:100%}.wide td{line-height:1.65}.wide th{white-space:nowrap}.wide .n{white-space:nowrap}
@media (max-width:640px){.ax,.wk{grid-template-columns:minmax(0,1fr) auto}.ax{display:none}.wk{padding:8px 0 10px;gap:0 10px}.wk .pl{grid-column:1/-1;min-height:20px}.wk .nm{padding:0}
.wide table,.wide tbody{display:block}.wide tr{display:block;padding:12px 0;border-bottom:1px solid #d5dde0}.wide tr:first-child{display:none}.wide td{display:block;border:0;padding:3px 0}.wide td[data-h]::before{content:attr(data-h);display:block;font-size:12.5px;color:#56656b;margin-top:4px}.can{padding-left:1.2em}}"""

JS = """(function () {
  var say = document.getElementById('osay'), first = say.textContent;
  document.querySelectorAll('.wk').forEach(function (a) {
    function on() { say.textContent = a.dataset.say; }
    a.addEventListener('mouseenter', on); a.addEventListener('focus', on);
  });
  document.querySelector('.fig').addEventListener('mouseleave', function () { say.textContent = first; });
})();"""


def pos(m):
    """対数の目もりの上の場所（%）。左はしが2か月、右はしが250年。"""
    from math import log
    return round(100 * (log(m) - log(2)) / (log(3000) - log(2)), 2)


def length_of(w, fb):
    """その工事の長さ（km）。同じ部分の長さだけを使う。昔と今があるときは造ったころを先に。"""
    fs = [f for f in fb[w["id"]] if f["kind"] == "長さ" and f["part_ja"] in (w["part"], w["part"] + "水路", "幹線水路" if not w["part"] else w["part"])]
    v = sorted({num(f) for f in fs})
    return "" if not v else f"{v[0]}km" if len(v) == 1 else f"{v[0]}〜{v[-1]}km"


def page(rows, facts, page_css):
    st, fac, fb = stats(facts), {r["id"]: r for r in rows}, by_id(facts)
    ticks = [(3, "3か月"), (12, "1年"), (36, "3年"), (120, "10年"), (360, "30年"), (1200, "100年")]
    grid = "".join(f'<i class="g" style="left:{pos(m)}%"></i>' for m, _ in ticks)
    bars = ""
    for w in works(facts):
        r = fac[w["id"]]
        label = span(w)
        km, c = length_of(w, fb), " c" if w["calc"] else ""
        ln = f'<i class="ln" style="left:{pos(w["lo"])}%;width:{pos(w["hi"]) - pos(w["lo"])}%"></i>' if w["hi"] != w["lo"] else ""
        dots = "".join(f'<i class="dot{c}" style="left:{pos(m)}%"></i>' for m in sorted({w["lo"], w["hi"]}))
        name = r["name_ja"] + (f"（{w['part']}）" if w["part"] else "")
        quote = "　".join(f"「{f['quote_ja']}」" for f in w["facts"])
        say = f"{name}　{label}{'（始めた年とできた年から計算）' if w['calc'] else ''}　資料の言葉：{quote}"
        bars += (f'<a class="wk" href="resource/{e(w["id"])}.html#fact-{e(w["facts"][0]["no"])}" data-say="{e(say)}"><span class="nm">{e(r["name_ja"])}'
                 f'<small>{e("、".join(x for x in [w["part"], r["prefecture"]] if x))}</small></span><span class="pl">{grid}{ln}{dots}</span>'
                 f'<span class="v"><b>{e(label)}</b>' + (f'　<small>{e(km)}</small>' if km else "") + '</span></a>')
    ch = ""
    for i, old, now, now_f in changes(facts):
        ratio = now / num(old)
        word = f"約{ratio:.1f}倍" if ratio >= 1.15 else f"{max(1, round(ratio * 100))}%" if ratio < 0.85 else "ほぼ同じ"
        ch += (f'<tr><td><a href="resource/{e(i)}.html">{e(fac[i]["name_ja"])}</a><br><small>{e(fac[i]["prefecture"])}</small></td>'
               f'<td data-h="昔" class="n">{e(show(old))}<br><small>{e(old["when_ja"])}。{src(old)}</small></td>'
               f'<td data-h="いま" class="n">{now:,}ha<br><small>{"合計。" if len(now_f) > 1 and not whole(now_f[0]) else ""}{src(now_f[0])}</small></td>'
               f'<td data-h="昔とくらべて" class="n"><b>{word}</b></td></tr>')
    cf = ""
    for (i, kind, part, when), fs in conflicts(facts):
        vals = "<br>".join(f'<b>{e(show(f))}</b>　「{e(f["quote_ja"])}」<small>　{src(f)}</small>' for f in fs)
        cf += (f'<tr><td><a href="resource/{e(i)}.html">{e(fac[i]["name_ja"])}</a></td><td data-h="何の数字か">{e(kind)}'
               f'<br><small>{e("、".join(x for x in [part, when] if x))}</small></td><td data-h="資料の数字">{vals}</td></tr>')
    kinds = "".join(f'<tr><td>{e(k)}</td><td data-h="数字の数" class="n">{sum(f["kind"] == k for f in facts)}</td>'
                    f'<td data-h="施設の数" class="n">{len({f["id"] for f in facts if f["kind"] == k})}</td><td data-h="説明">{e(v[4])}</td></tr>' for k, v in KINDS.items())
    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>3か月で掘った用水、130年かけた用水｜世界かんがい施設遺産（日本）LOD</title>
<meta name="description" content="世界かんがい施設遺産の工期・長さ・面積を、資料の言葉と出典つきで{st['facts']}件集めました。1年以内に掘り終えた用水も、10年以上かけた用水もあります。">
<style>{page_css}
{CSS}</style></head><body>
<nav><a href="index.html">地図</a><a href="people.html">造った人</a><a href="origins.html">始めた人と守る人</a><a href="watersystems.html">水系</a><a href="sparql.html">SPARQL</a><a href="quality.html">検証</a><a href="ontology.html">語彙</a><a href="en.html">English</a></nav>
<h1><span>3か月で掘った用水、</span><span>130年かけた用水</span></h1>
<p class="lead">長野県の拾ヶ堰は、約15kmの水路をわずか3か月で掘りました。新潟県の上江用水路は、地元の農民が130年（約200年とする資料もあります）にわたって掘り継ぎ、約26kmをつなぎました。どちらも、いまは農家の団体が守っています。</p>
<p class="lead">工期がわかる{st['works']}の工事をならべると、1年以内に終えたと資料に書かれているものが{st['fast']}、10年以上かかったものが{st['slow']}ありました。</p>
<div class="fig">
<ul class="key"><li><i></i>資料に書いてある工期</li><li><i class="c"></i>始めた年とできた年から計算</li></ul>
<div class="ax"><span></span><span class="pl">{"".join(f'<span style="left:{pos(m)}%">{t}</span>' for m, t in ticks)}</span><span></span></div>
{bars}
<p id="osay" aria-live="polite">1行が1つの工事です。さわると資料の言葉が出ます。押すと、施設のページの出典のところが開きます。目もりは、右へ行くほど1めもりの年数が長くなります。</p>
</div>
<h2>この図で言えること、言えないこと</h2>
<ul class="can">
<li>{len(rows)}施設のうち、工期か、始めた年とできた年の両方が資料でわかる{st['works_fac']}施設の工事です。工期がわからない施設のほうが多いので、全体の傾向とは言えません。</li>
<li>何の工事を1つと数えるかは、資料の書き方に従いました。途中で止まった期間が入っているものもあります。年の差から計算した工期（白い丸）は、1年ほどずれることがあります。</li>
<li>あとからの改修や、川の付け替えの工事は、この図に入れていません（満濃池の築き直しは2か月余り、大和川の付け替えは8か月、崇神天皇陵堀の改修は8か月）。それぞれの施設ページで見られます。</li>
</ul>
<h2>水を引く田畑は、減った用水も増えた用水もある</h2>
<p>面積は、同じ用水でも「造ったころ」と「いま」で大きく違います。資料のなかで混ざりやすいので、このデータでは、いつの値かを分けて記録しました。両方がわかる施設はこのとおりです。</p>
<div class="wide"><table><tr><th>施設</th><th>昔</th><th>いま</th><th>昔とくらべて</th></tr>{ch}</table></div>
<h2>同じ用水なのに、資料で数字が違う</h2>
<p>国や自治体の資料どうしでも、数字が合わないことがあります。年が違うところ、値が1割より違うところ、工期が始めた年・できた年と合わないところは、合わせて{st['fact_conflicts']}か所ありました。どちらが正しいかは、ここでは決めていません。どちらも消さずに、出典をつけて残しました。</p>
<div class="wide"><table><tr><th>施設</th><th>何の数字か</th><th>資料の数字</th></tr>{cf}</table></div>
<h2>数字の集め方</h2>
<p>国や自治体などの資料{len(st['fact_sources'])}件から、{st['facts_fac']}施設の{st['facts']}の数字を集めました。1つの数字ごとに、資料の言葉の短い抜き書きと出典をつけています。</p>
<p>そのうち{st['fact_text']}は、抜き書きが出典の本文にあることをプログラムで確かめました（<a href="https://github.com/ysh17-hub/whis-lod/blob/main/scripts/check_facts.py">check_facts.py</a>。だれでも同じ確かめ方ができます）。{st['fact_image']}は、文字が画像になっているなどの理由で、この方法では確かめられません。生成AI（Claude）が読み取ったあと、文字認識（OCR）などでもう一度確かめました。{st['fact_lost']}は、公開元から消えた資料の数字です。ほかの数字も、資料の読み取りと下書きには生成AIを使っています。</p>
<div class="wide"><table><tr><th>数字の種類</th><th>数字の数</th><th>施設の数</th><th>説明</th></tr>{kinds}</table></div>
<h2>データ</h2>
<p><a href="facts.csv">facts.csv</a>。RDF では、施設のURIから <code>whis:sourcedValue</code> でたどれます（<a href="whis_japan.ttl">Turtle</a>、<a href="ontology.html#valueKindScheme">語彙</a>）。単位は <a href="https://qudt.org/">QUDT</a> の URI です。<a href="sparql.html">SPARQL の画面</a>の例からも、工期の表を出せます。ライセンスは <a href="https://creativecommons.org/licenses/by/4.0/deed.ja">CC BY 4.0</a> です。</p>
<script>
{JS}
</script>
</body></html>
"""


def ontology_html():
    """語彙のページに入れる2つの表。"""
    out = ""
    for sid, title, lead, pre, items in [
            ("valueKindScheme", "数字の種類（SKOS）", '<a href="facts.html">資料に書かれた数字</a>の種類です。', "kind-", [(k, v[0], v[1], v[4]) for k, v in KINDS.items()]),
            ("valueTimeScheme", "いつの値か（SKOS）", "同じ用水でも、造ったころといまで値が違うので分けています。", "time-", [(k, *v) for k, v in WHENS.items()])]:
        trs = "".join(f'<tr id="{pre}{slug}"><th><code>whis:{pre}{slug}</code></th><td>{e(ja)}／{e(en)}</td><td>{e(d)}</td></tr>' for ja, slug, en, d in items)
        out += f'<h2 id="{sid}">{title}</h2>\n<p>{lead}</p>\n<table><tr><th>概念</th><td><b>名前</b></td><td><b>説明</b></td></tr>{trs}</table>\n'
    return out
