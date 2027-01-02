"""だれが始め、いまだれが守っているか（data/origins.csv・data/caretakers.csv）の検査・RDF・ページ。

  origins.html       「殿さまが始めた用水を、いまは地元が守る」。60施設を、始めた人の側ごとに並べた図と一覧
  施設ページの節     「始めた人と、いま守っている人」（…/resource/WHIS-JP-001#origin と #care が開く）

分け方：
  始めた側   治める側＝天皇・国司・大名・領主とその家臣や役人、幕府、政府。地元＝藩や幕府の役目としてではなく、自分たちで計画した
             農民、村の代表（名主・庄屋・惣庄屋）、商人、地主、浪人など。藩の許可や手伝いを受けていても、言い出した側で分ける。
  守る側     資料に「管理している」などと書いてあれば「記載」。問い合わせ先になっているだけなら「問い合わせ先」と分けて数える。
"""
import html
import re
from urllib.parse import urlsplit

e = html.escape

ORIGINS = {
    # 表の値: (URI の末尾, 日本語, 英語, 説明)
    "治める側": ("ruler", "治める側", "rulers or government",
                 "天皇、国司、大名、領主とその家臣や役人、幕府、政府が始めた。"),
    "地元": ("local", "地元の人", "local people",
             "藩や幕府の役目としてではなく、農民、村の代表、商人、地主、浪人などが自分たちで計画した。"),
    "僧": ("monk", "僧", "Buddhist monk", "僧が地域の人たちと始めた。"),
    "不明": ("unknown", "不明", "not known", "調べた資料では、だれが始めたかわからない。"),
}
CARETAKERS = {
    "農家の団体": ("farmers", "農家の団体", "farmers' organization", "土地改良区や水利組合など、農家の団体が守っている。"),
    "農家の団体と行政・住民": ("shared", "農家の団体と行政・住民", "farmers together with public bodies or residents",
                               "農家の団体が、国・市・水資源機構や、農家でない住民などといっしょに守っている。"),
    "地元の住民": ("residents", "地元の住民", "local residents", "地元の住民や、住民の団体が守っている。"),
    "県": ("prefecture", "県", "prefectural government", "県が管理している。"),
    "不明": ("unknown", "不明", "not known", "調べた資料では、いま守っている人や団体がわからない。"),
}
LOCAL_CARE = {"農家の団体", "農家の団体と行政・住民", "地元の住民"}
EVIDENCE = {"記載", "問い合わせ先", ""}


def validate(rows, people, origins, caretakers):
    """2つの表の穴と矛盾を一覧にする。"""
    problems, ids, pids = [], [r["id"] for r in rows], {p["person_id"] for p in people}
    for name, table in [("origins.csv", origins), ("caretakers.csv", caretakers)]:
        if sorted(x["id"] for x in table) != sorted(ids):
            problems.append(f"{name}: 施設が足りないか、重なっています（{len(table)}行）")
    for o in origins:
        k = f"origins.csv {o['id']}"
        if o["origin"] not in ORIGINS:
            problems.append(f"{k}: origin『{o['origin']}』は決めた分け方にありません")
        if (o["certainty"] in ("記載", "伝承")) == (o["origin"] == "不明"):
            problems.append(f"{k}: certainty は、不明なら空、それ以外は「記載」か「伝承」で（{o['certainty']}）")
        if not o["basis_ja"] or not o["source_url"].startswith("http"):
            problems.append(f"{k}: 根拠（basis_ja）か出典（source_url）が空です")
        for p in filter(None, o["person_id"].split(";")):
            if p not in pids:
                problems.append(f"{k}: people.csv にない人物です（{p}）")
    for c in caretakers:
        k = f"caretakers.csv {c['id']}"
        if c["caretaker_type"] not in CARETAKERS or c["evidence"] not in EVIDENCE:
            problems.append(f"{k}: caretaker_type か evidence が決めた値ではありません")
        if (c["caretaker_type"] == "不明") != (not c["caretaker_ja"]) or (c["caretaker_type"] == "不明") != (not c["evidence"]):
            problems.append(f"{k}: 不明なら名前と根拠の種類は空、それ以外は両方を書きます")
        if not c["source_url"].startswith("http"):
            problems.append(f"{k}: 出典（source_url）が空です")
    return problems


def stats(origins, caretakers):
    """ページ・README・検証レポートに使う数。"""
    care = {c["id"]: c for c in caretakers}
    told = lambda i: care[i]["caretaker_type"] in LOCAL_CARE and care[i]["evidence"] == "記載"
    by = {k: [o["id"] for o in origins if o["origin"] == k] for k in ORIGINS}
    known = len(origins) - len(by["不明"])
    return {"ruler": len(by["治める側"]), "local": len(by["地元"]), "monk": len(by["僧"]), "origin_unknown": len(by["不明"]),
            "origin_known": known, "ruler_kept": sum(told(i) for i in by["治める側"]), "local_kept": sum(told(i) for i in by["地元"]),
            "ruler_contact": sum(care[i]["evidence"] == "問い合わせ先" for i in by["治める側"]),
            "ruler_pref": sum(care[i]["caretaker_type"] == "県" for i in by["治める側"]),
            "ruler_care_unknown": sum(care[i]["caretaker_type"] == "不明" for i in by["治める側"]),
            "kept": sum(told(c["id"]) for c in caretakers), "contact": sum(c["evidence"] == "問い合わせ先" for c in caretakers),
            "care_unknown": sum(c["caretaker_type"] == "不明" for c in caretakers),
            "origin_sources": {o["source_url"] for o in origins} | {c["source_url"] for c in caretakers}}


def add_to_graph(g, base, rows, origins, caretakers):
    """RDF。施設 → #origin（始まり）・#care（いまの管理）。どちらも prov:Activity で、種類は SKOS の概念。"""
    from rdflib import Literal, Namespace, RDF, RDFS, URIRef
    from rdflib.namespace import DCTERMS, SKOS
    W, PROV = Namespace(base + "ontology#"), Namespace("http://www.w3.org/ns/prov#")
    for prop, ja, en in [
        (W.origin, "始まり（だれが始めたか。種類・根拠・出典は、つないだ先に書く）", "how the structure was initiated (type, basis and source)"),
        (W.originType, "始めた側（SKOS の概念）", "who initiated the structure (SKOS concept)"),
        (W.originBasis, "そう判断した根拠（資料をもとにまとめ直した文）", "basis for the classification, summarized from the source"),
        (W.caretaking, "いまの管理（だれが守っているか。名前・種類・根拠・出典は、つないだ先に書く）", "present-day upkeep (who, type, evidence and source)"),
        (W.caretakerType, "いま守っている側（SKOS の概念）", "who maintains the structure today (SKOS concept)"),
        (W.caretakerName, "いま守っている人や団体の名前（資料の表記をもとにした）", "name of the person or body maintaining the structure"),
        (W.caretakerEvidence, "根拠の種類（記載＝資料に管理していると書いてある、問い合わせ先＝資料の問い合わせ先になっている）",
         "kind of evidence: stated as the manager, or only listed as the contact"),
    ]:
        g.add((prop, RDF.type, RDF.Property))
        g.add((prop, RDFS.label, Literal(ja, lang="ja")))
        g.add((prop, RDFS.label, Literal(en, lang="en")))
    for scheme, title, title_en, pre, table in [
            (W.originTypeScheme, "始めた側", "Who initiated the structures", "origin-", ORIGINS),
            (W.caretakerTypeScheme, "いま守っている側", "Who maintains the structures today", "care-", CARETAKERS)]:
        g.add((scheme, RDF.type, SKOS.ConceptScheme))
        g.add((scheme, SKOS.prefLabel, Literal(title, lang="ja")))
        g.add((scheme, SKOS.prefLabel, Literal(title_en, lang="en")))
        for slug, ja, en, d in table.values():
            c = W[pre + slug]
            for t in [(RDF.type, SKOS.Concept), (SKOS.inScheme, scheme), (SKOS.topConceptOf, scheme),
                      (SKOS.prefLabel, Literal(ja, lang="ja")), (SKOS.prefLabel, Literal(en, lang="en")),
                      (SKOS.definition, Literal(d, lang="ja"))]:
                g.add((c, *t))
            g.add((scheme, SKOS.hasTopConcept, c))
    name = {r["id"]: r["name_ja"] for r in rows}
    for o in origins:
        s = URIRef(base + "resource/" + o["id"])
        n = URIRef(f"{s}#origin")
        g.add((s, W.origin, n))
        g.add((n, RDF.type, PROV.Activity))
        g.add((n, RDFS.label, Literal(name[o["id"]] + "の始まり", lang="ja")))
        g.add((n, W.originType, W["origin-" + ORIGINS[o["origin"]][0]]))
        g.add((n, W.originBasis, Literal(o["basis_ja"], lang="ja")))
        if o["certainty"]:
            g.add((n, W.certainty, Literal(o["certainty"], lang="ja")))
        for p in filter(None, o["person_id"].split(";")):
            g.add((n, PROV.wasAssociatedWith, URIRef(base + "people#" + p)))
        g.add((n, DCTERMS.source, URIRef(o["source_url"])))
    for c in caretakers:
        s = URIRef(base + "resource/" + c["id"])
        n = URIRef(f"{s}#care")
        g.add((s, W.caretaking, n))
        g.add((n, RDF.type, PROV.Activity))
        g.add((n, RDFS.label, Literal(name[c["id"]] + "のいまの管理", lang="ja")))
        g.add((n, W.caretakerType, W["care-" + CARETAKERS[c["caretaker_type"]][0]]))
        if c["caretaker_ja"]:
            g.add((n, W.caretakerName, Literal(c["caretaker_ja"], lang="ja")))
            g.add((n, W.caretakerEvidence, Literal(c["evidence"], lang="ja")))
        if c["note_ja"]:
            g.add((n, RDFS.comment, Literal(c["note_ja"], lang="ja")))
        g.add((n, DCTERMS.source, URIRef(c["source_url"])))


def src(url):
    return f'<a href="{e(url)}">出典（{e(urlsplit(url).netloc)}）</a>'


def care_text(c):
    """いま守っている人の文。"""
    if c["caretaker_type"] == "不明":
        return c["note_ja"]
    head = c["caretaker_ja"] + ("が問い合わせ先。" if c["evidence"] == "問い合わせ先" else "。")
    return head + c["note_ja"]


def facility_html(r, origins, caretakers):
    """施設ページの節。"""
    o = next((x for x in origins if x["id"] == r["id"]), None)
    c = next((x for x in caretakers if x["id"] == r["id"]), None)
    if not (o and c):
        return ""
    den = "（言い伝え）" if o["certainty"] == "伝承" else ""
    return ('<h2>始めた人と、いま守っている人</h2><table>'
            f'<tr id="origin"><th>始めた側</th><td><b>{e(ORIGINS[o["origin"]][1])}</b>{den}　{e(o["basis_ja"])}<br><small>{src(o["source_url"])}</small></td></tr>'
            f'<tr id="care"><th>いま守る側</th><td><b>{e(CARETAKERS[c["caretaker_type"]][1])}</b>　{e(care_text(c))}<br><small>{src(c["source_url"])}</small></td></tr>'
            '</table><p><small><a href="../origins.html">60施設をくらべる</a>。どちらの側かは、資料をもとにこのデータの作成者が分けました。</small></p>')


CSS = """body{max-width:960px}p{max-width:44em}
h1,h2{font-family:"Hiragino Mincho ProN","Yu Mincho","Noto Serif CJK JP","Noto Serif JP",serif;font-weight:600}
h1{font-size:clamp(26px,4vw,38px);line-height:1.45;margin:.7em 0 .5em}h1 span{display:inline-block}
h2{font-size:22px;margin:2.2em 0 .6em}.lead{font-size:16px;line-height:1.95}
.fig{margin:30px 0 8px;padding:0}
.row{display:grid;grid-template-columns:13em minmax(0,1fr);gap:4px 22px;padding:16px 0;border-top:1px solid #cfd9d8;align-items:start}
.row:last-of-type{border-bottom:1px solid #cfd9d8}
.row .lab{line-height:1.5;font-size:15px}.row .lab b{display:block;font-size:30px;line-height:1.15;font-weight:600;color:#1c2b31}
.sq{display:flex;flex-wrap:wrap;gap:4px;margin:0 0 8px;padding:0;list-style:none}
.sq a{display:block;width:26px;height:26px;border-radius:3px;box-sizing:border-box}
.sq a:hover,.sq a:focus-visible{outline:3px solid #e0a100;outline-offset:1px}
.s-told{background:#075c8c}.s-contact{background:#4a9bd0}.s-pref{background:#c05a1f}.s-none{background:#fff;border:2px solid #7d8d94}
.row p{margin:0;font-size:15px;line-height:1.7}
.key{display:flex;flex-wrap:wrap;gap:6px 20px;margin:0 0 10px;padding:0;list-style:none;font-size:14px}
.key i{display:inline-block;width:15px;height:15px;border-radius:3px;box-sizing:border-box;vertical-align:-2px;margin-right:6px}
#osay{min-height:3.4em;margin:10px 0 0;font-size:14px;line-height:1.7;color:#37474f;max-width:none}
.can li{margin-bottom:10px;line-height:1.8;max-width:44em}
.wide{overflow-x:auto}.wide table{font-size:14px;min-width:680px}.wide td{line-height:1.65}.wide th{white-space:nowrap}.wide td:first-child{min-width:8em}
@media (max-width:600px){.row{grid-template-columns:minmax(0,1fr)}.row .lab b{display:inline;font-size:26px;margin-right:4px}.sq a{width:30px;height:30px}
.wide table{min-width:0;display:block}.wide tbody{display:block}.wide tr{display:block;padding:14px 0;border-bottom:1px solid #d5dde0}.wide tr:first-child{display:none}.wide td{display:block;border:0;padding:3px 0}.wide td[data-h]::before{content:attr(data-h);display:block;font-size:12.5px;color:#56656b;margin-top:6px}.can{padding-left:1.2em}}"""

JS = """(function () {
  var say = document.getElementById('osay'), first = say.textContent;
  document.querySelectorAll('.sq a').forEach(function (a) {
    function on() { say.textContent = a.dataset.say; }
    a.addEventListener('mouseenter', on); a.addEventListener('focus', on);
  });
  document.querySelector('.fig').addEventListener('mouseleave', function () { say.textContent = first; });
})();"""


def mark(c):
    """図の四角の種類。"""
    if c["caretaker_type"] in LOCAL_CARE:
        return "told" if c["evidence"] == "記載" else "contact"
    return "pref" if c["caretaker_type"] == "県" else "none"


BORDER = ["WHIS-JP-009", "WHIS-JP-011", "WHIS-JP-012", "WHIS-JP-055", "WHIS-JP-058"]   # 「地元」に入れるか意見が分かれそうな施設


def page(rows, origins, caretakers, page_css):
    st, fac = stats(origins, caretakers), {r["id"]: r for r in rows}
    care = {c["id"]: c for c in caretakers}
    order = ["told", "contact", "pref", "none"]
    label = {"治める側": "藩や幕府、国の側が始めた", "地元": "地元の人が始めた", "僧": "僧が地域の人と始めた", "不明": "だれが始めたか不明"}
    figs = ""
    for k in ORIGINS:
        os = sorted((o for o in origins if o["origin"] == k), key=lambda o: (order.index(mark(care[o["id"]])), o["id"]))
        n = {m: sum(mark(care[o["id"]]) == m for o in os) for m in order}
        sq = "".join(
            f'<li><a class="s-{mark(care[o["id"]])}" href="resource/{e(o["id"])}.html" aria-label="{e(fac[o["id"]]["name_ja"])}" '
            f'data-say="{e(fac[o["id"]]["name_ja"] + "（" + fac[o["id"]]["prefecture"] + "）　始まり：" + o["basis_ja"] + "　いま：" + care_text(care[o["id"]]))}"></a></li>'
            for o in os)
        rest = "、".join(x for x in [f"{n['contact']}施設は問い合わせ先が農家の団体" if n["contact"] else "",
                                     f"{n['pref']}施設は県が管理" if n["pref"] else "", f"{n['none']}施設は不明" if n["none"] else ""] if x)
        text = (f"<b>{n['told']}施設は、いま農家や地元の団体が守っている。</b>" if n["told"] else "") + (rest + "。" if rest else "")
        figs += f'<div class="row"><div class="lab"><b>{len(os)}</b>{label[k]}</div><div><ul class="sq">{sq}</ul><p>{text}</p></div></div>'
    trs = ""
    for o in origins:
        r, c = fac[o["id"]], care[o["id"]]
        den = "（言い伝え）" if o["certainty"] == "伝承" else ""
        trs += (f'<tr><td><a href="resource/{e(o["id"])}.html">{e(r["name_ja"])}</a><br><small>{e(r["prefecture"])}</small></td>'
                f'<td data-h="始めた側"><b>{e(ORIGINS[o["origin"]][1])}</b>{den}<br>{e(o["basis_ja"])}<br><small>{src(o["source_url"])}</small></td>'
                f'<td data-h="いま守る側"><b>{e(CARETAKERS[c["caretaker_type"]][1])}</b><br>{e(care_text(c))}<br><small>{src(c["source_url"])}</small></td></tr>')
    border = "、".join(f'<a href="resource/{i}.html">{e(fac[i]["name_ja"])}</a>' for i in BORDER)
    strict, known, total = st["local"] - len(BORDER), st["origin_known"], len(rows)
    pct = lambda a, b: f"{round(a * 100 / b)}%"
    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>殿さまが始めた用水を、いまは地元が守る｜世界かんがい施設遺産（日本）LOD</title>
<meta name="description" content="藩や幕府、国の側が始めた{st['ruler']}の遺産のうち、少なくとも{st['ruler_kept']}は、いま農家や地元の団体が守っています。60施設の始まりと今を、出典つきでくらべました。">
<style>{page_css}
{CSS}</style></head><body>
<nav><a href="index.html">地図</a><a href="people.html">造った人</a><a href="facts.html">工期と数字</a><a href="watersystems.html">水系</a><a href="sparql.html">SPARQL</a><a href="quality.html">検証</a><a href="ontology.html">語彙</a><a href="en.html">English</a></nav>
<h1><span>殿さまが始めた用水を、</span><span>いまは地元が守る</span></h1>
<p class="lead">藩や幕府、国の側が始めた遺産は{st['ruler']}施設あります。そのうち少なくとも{st['ruler_kept']}施設は、いま農家や地元の団体が守っていると資料に書いてありました。</p>
<p class="lead">水を引こうと最初に言い出したのが、地元の人だった遺産もあります。始めた人がわかる{known}施設のうち、{st['local']}施設です。</p>
<div class="fig">
<ul class="key"><li><i class="s-told"></i>農家や地元の団体が守っている（資料に記載）</li><li><i class="s-contact"></i>問い合わせ先が農家の団体</li><li><i class="s-pref"></i>県が管理</li><li><i class="s-none"></i>不明</li></ul>
{figs}
<p id="osay" aria-live="polite">四角1つが1施設です。さわると、その施設の始まりと今が出ます。押すと、施設のページが開きます。</p>
</div>
<h2>この数字で言えること、言えないこと</h2>
<ul class="can">
<li>世界かんがい施設遺産に登録された{total}施設の話です。日本の用水全体の割合ではありません。</li>
<li>「地元が守る」には、市や水資源機構、農家でない住民といっしょに守っている施設も入っています。大きな改修に国や県がかかわることもありますが、ここでは数えていません。</li>
<li>始めた人がわからない施設が{st['origin_unknown']}あります。その全部が治める側なら、地元が始めたのは{total}施設の{pct(st['local'], total)}、全部が地元なら{pct(st['local'] + st['origin_unknown'], total)}です。わかる{known}施設だけで計算すると{pct(st['local'], known)}になります。</li>
<li>「地元」に入れてよいか、意見が分かれそうな施設が{len(BORDER)}つあります（{border}）。浪人や、村々をまとめる役の人が進めた施設です。これを外しても、{strict}施設は地元の人が始めています。</li>
<li>いま守っている団体がわからない施設は{st['care_unknown']}あります。県の資料などに書いてあるのを見落としているだけかもしれません。見つけたら<a href="https://github.com/ysh17-hub/whis-lod/issues">GitHub</a>で知らせてください。</li>
</ul>
<h2>分け方</h2>
<p><b>始めた側</b>は、藩の許可や手伝いがあっても、最初に言い出した側で分けました。「治める側」は、天皇、国司、大名、領主とその家臣や役人、幕府、政府です。「地元」は、藩や幕府の役目としてではなく自分たちで計画した、農民、村の代表、商人、地主、浪人などです。</p>
<p><b>いま守る側</b>は、国・県・市町村などの資料に「管理している」と書いてあるかどうかで見ました。問い合わせ先になっているだけの施設は、分けて数えています。土地改良区は、農家で組織される団体です（<a href="https://www.maff.go.jp/j/nousin/kaigai/ICID/his/attach/pdf/abstruct-24.pdf">農林水産省の資料</a>）。</p>
<p>資料の読み取りと下書きには生成AI（Claude）を使いました。どちらの側かは、このデータの作成者の判断です。根拠は、次の表に1施設ずつ書いています。</p>
<h2 id="list">{total}施設の始まりと今</h2>
<div class="wide"><table><tr><th>施設</th><th>始めた側</th><th>いま守る側</th></tr>{trs}</table></div>
<h2>データ</h2>
<p><a href="origins.csv">origins.csv</a>（始まり）、<a href="caretakers.csv">caretakers.csv</a>（いまの管理）。RDF では、施設のURIから <code>whis:origin</code> と <code>whis:caretaking</code> でたどれます（<a href="whis_japan.ttl">Turtle</a>、<a href="ontology.html#originTypeScheme">語彙</a>）。<a href="sparql.html">SPARQL の画面</a>の例からも、同じ表を出せます。ライセンスは <a href="https://creativecommons.org/licenses/by/4.0/deed.ja">CC BY 4.0</a> です。</p>
<script>
{JS}
</script>
</body></html>
"""


def ontology_html():
    """語彙のページに入れる2つの表。"""
    out = ""
    for sid, title, lead, pre, table in [
            ("originTypeScheme", "始めた側（SKOS）", '<a href="origins.html">だれが始めたか</a>の分け方です。', "origin-", ORIGINS),
            ("caretakerTypeScheme", "いま守っている側（SKOS）", '<a href="origins.html">いまだれが守っているか</a>の分け方です。', "care-", CARETAKERS)]:
        trs = "".join(f'<tr id="{pre}{slug}"><th><code>whis:{pre}{slug}</code></th><td>{e(ja)}／{e(en)}</td><td>{e(d)}</td></tr>'
                      for slug, ja, en, d in table.values())
        out += f'<h2 id="{sid}">{title}</h2>\n<p>{lead}</p>\n<table><tr><th>概念</th><td><b>名前</b></td><td><b>説明</b></td></tr>{trs}</table>\n'
    return out
