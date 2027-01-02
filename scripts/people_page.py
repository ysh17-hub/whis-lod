"""造った人（data/people.csv・data/builders.csv）のページと、施設ページに入れる節を作る。

  people.html        「水をひいた人びと」。人物の URI（…/people#WHIS-P-001）を開くと、その人の所が表示される
  people.ttl         人物と、施設との関わりだけを取り出した Turtle
  施設ページの節     「造った人」「学校の授業で使う」「いまの農地」
"""
import html
import json
from urllib.parse import urlsplit

import csv_to_rdf as conv

e = html.escape

PEOPLE_CSS = """body{max-width:960px}p{max-width:44em}
h1,.cen h2,.who h3{font-family:"Hiragino Mincho ProN","Yu Mincho","Noto Serif CJK JP","Noto Serif JP",serif;font-weight:600}
h1{font-size:clamp(26px,4vw,38px);line-height:1.4;margin:.7em 0 .5em}.lead{font-size:16px;line-height:1.9}
.find{display:flex;flex-wrap:wrap;gap:8px 18px;align-items:center;margin:22px 0 4px;padding:12px 14px;background:#edf2f1}
.find select,.find input{font-size:15px;padding:5px 7px;max-width:100%}
#psay{min-height:1.6em;margin:6px 0 0;color:#50626a;font-size:14px}
.cen{display:grid;grid-template-columns:8.5em minmax(0,1fr);border-top:1px solid #cfd9d8;padding-top:22px;margin-top:26px}
.cen>h2{margin:0;font-size:17px;color:#0e5273;position:sticky;top:12px;align-self:start}.cen>h2 b{font-size:40px;line-height:1;font-weight:600;margin-right:2px}
.who{padding:0 0 22px;scroll-margin-top:14px}.who:target{background:#fdf6dc;box-shadow:0 0 0 10px #fdf6dc}
.who h3{font-size:21px;margin:0;line-height:1.4}.who .pos{margin:2px 0 8px;color:#50626a;font-size:14px}
.did{margin:0 0 10px;line-height:1.8}.did .at{font-weight:600}.did .meta{display:block;font-size:13px;color:#50626a;line-height:1.6}
.den{border:1px solid #b4531f;color:#8f3f14;padding:0 5px;font-size:12px;margin-right:6px;white-space:nowrap}
.none li{margin-bottom:10px;line-height:1.75}.hide{display:none!important}
@media (max-width:600px){.cen{grid-template-columns:minmax(0,1fr)}.cen>h2{position:static;margin-bottom:12px}.cen>h2 b{font-size:32px}.find label{width:100%}}"""

PEOPLE_JS = """(function () {
  var pref = document.getElementById('pref'), q = document.getElementById('pq'), say = document.getElementById('psay');
  var who = Array.prototype.slice.call(document.querySelectorAll('.who'));
  function show() {
    var p = pref.value, t = q.value.trim().toLowerCase(), n = 0;
    who.forEach(function (w) {
      var ok = (!p || w.dataset.pref.split(' ').indexOf(p) >= 0) && (!t || w.dataset.text.toLowerCase().indexOf(t) >= 0);
      w.classList.toggle('hide', !ok); if (ok) n++;
    });
    document.querySelectorAll('.cen').forEach(function (c) { c.classList.toggle('hide', !c.querySelector('.who:not(.hide)')); });
    say.textContent = (p || t) ? (n ? n + '件が見つかりました。' : '見つかりませんでした。ことばを短くするか、都道府県を「すべて」にしてください。') : '';
  }
  pref.addEventListener('change', show); q.addEventListener('input', show);
  var want = new URLSearchParams(location.search).get('pref');
  if (want && Array.prototype.some.call(pref.options, function (o) { return o.value === want; })) pref.value = want;
  show();
  // リンク（#WHIS-P-001）で開いた人が、しぼり込みで隠れないようにする
  window.addEventListener('hashchange', function () {
    var x = document.getElementById(location.hash.slice(1));
    if (x && x.classList.contains('hide')) { pref.value = ''; q.value = ''; show(); x.scrollIntoView(); }
  });
})();"""


def life(p):
    """生没年。資料に書かれているものだけ（書かれていなければ空）。"""
    b, d = p["birth_year"], p["death_year"]
    return f"{b}〜{d}年" if b and d else (f"{b}年生まれ" if b else (f"{d}年没" if d else ""))


def roles_ja(b):
    return "、".join(conv.BUILDER_ROLES[r][0] for r in b["role"].split(";"))


def source_link(url):
    return f'<a href="{e(url)}">出典（{e(urlsplit(url).netloc)}）</a>'


def tradition(b):
    return '<span class="den" title="資料が「といわれる」「とされる」などと書いていること">言い伝え</span>' if b["certainty"] == "伝承" else ""


def stats(people, builders, unknown):
    """ページの文や README に使う数。"""
    n = {}
    for b in builders:
        n.setdefault(b["person_id"], set()).add(b["id"])
    top = max(people, key=lambda p: (len(n[p["person_id"]]), p["person_id"]))
    return {"persons": sum(1 for p in people if p["kind"] == "人"), "orgs": sum(1 for p in people if p["kind"] == "組織"),
            "links": len(builders), "named": len({b["id"] for b in builders}), "unknown": len(unknown),
            "wikidata": sum(1 for p in people if p["wikidata_qid"]),
            "tradition": sum(1 for b in builders if b["certainty"] == "伝承"),
            "sources": {b["source_url"] for b in builders} | {u["source_url"] for u in unknown},
            "top": top, "top_n": len(n[top["person_id"]])}


def people_page(rows, base, people, builders, unknown, curriculum, page_css):
    """「水をひいた人びと」。関わった時代（世紀）の順に、全員を1ページに並べる。"""
    fac = {r["id"]: r for r in rows}
    order = {r["id"]: i for i, r in enumerate(rows)}
    st = stats(people, builders, unknown)
    did = {}
    for b in builders:
        did.setdefault(b["person_id"], []).append(b)
    cens, graph = {}, []
    for p in people:
        bs = sorted(did[p["person_id"]], key=lambda b: (int(b["century"]), order[b["id"]]))
        prefs = list(dict.fromkeys(x for b in bs for x in fac[b["id"]]["prefecture"].split("・")))
        items = []
        for b in bs:
            r = fac[b["id"]]
            meta = "　".join(x for x in [roles_ja(b), e(b["period"]), source_link(b["source_url"])] if x)
            items.append(f'<p class="did"><a class="at" href="resource/{e(b["id"])}.html">{e(r["name_ja"])}</a>（{e(r["prefecture"])}）　'
                         f'{tradition(b)}{e(b["what_ja"])}<span class="meta">{meta}</span></p>')
        pos = "、".join(x for x in [e(p["position"]), life(p)] if x)
        wd = (f'<a href="https://www.wikidata.org/wiki/{e(p["wikidata_qid"])}">Wikidata</a>' if p["wikidata_qid"] else "")
        text = " ".join([p["name_ja"], p["name_alt"], p["position"]] + [fac[b["id"]][k] for b in bs for k in ("name_ja", "prefecture", "municipality")])
        cens.setdefault(int(bs[0]["century"]), []).append(
            f'<div class="who" id="{e(p["person_id"])}" data-pref="{e(" ".join(prefs))}" data-text="{e(text)}"><h3>{e(p["name_ja"])}</h3>'
            f'<p class="pos">{"　".join(x for x in [pos, wd] if x)}</p>{"".join(items)}</div>')
        d = {"@type": "Organization" if p["kind"] == "組織" else "Person", "@id": base + "people#" + p["person_id"],
             "identifier": p["person_id"], "name": p["name_ja"]}
        for k, c in [("description", "position"), ("birthDate", "birth_year"), ("deathDate", "death_year")]:
            if p[c]:
                d[k] = p[c]
        if p["wikidata_qid"]:
            d["sameAs"] = "http://www.wikidata.org/entity/" + p["wikidata_qid"]
        d["subjectOf"] = [base + "resource/" + b["id"] for b in bs]
        graph.append(d)
    body = "".join(f'<section class="cen"><h2><b>{c}</b>世紀</h2><div>{"".join(cens[c])}</div></section>' for c in sorted(cens))
    prefs = {}
    for b in builders:
        for x in fac[b["id"]]["prefecture"].split("・"):
            prefs.setdefault(x, set()).add(b["person_id"])
    order_p = list(dict.fromkeys(list(PREF_ORDER) + sorted(prefs)))
    opts = "".join(f'<option value="{e(x)}">{e(x)}（{len(prefs[x])}）</option>' for x in order_p if x in prefs)
    none = "".join(f'<li><a href="resource/{e(u["id"])}.html">{e(fac[u["id"]]["name_ja"])}</a>（{e(fac[u["id"]]["prefecture"])}）：'
                   f'{e(u["note_ja"])}{source_link(u["source_url"])}</li>' for u in unknown)
    school = "".join(f'<li>{e(c["school"])}{e(c["grade"])}年 {e(c["subject"])}：「{e(c["label_ja"])}」'
                     f'（<a href="{e(c["uri"])}">学習指導要領LOD</a>）</li>' for c in curriculum)
    ld = json.dumps({"@context": "https://schema.org", "@graph": graph}, ensure_ascii=False, indent=1).replace("</", "<\\/")
    top = st["top"]
    orgs = f"と{st['orgs']}つの藩" if st["orgs"] else ""
    return f"""<!DOCTYPE html>
<html lang="ja"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>水をひいた人びと｜世界かんがい施設遺産（日本）LOD</title>
<meta name="description" content="日本の世界かんがい施設遺産を、だれが計画し、造り、直したか。{st['persons']}人{orgs}を、出典つきで時代の順に並べたページです。">
<link rel="alternate" type="text/turtle" href="people.ttl">
<style>{page_css}
{PEOPLE_CSS}</style>
<script type="application/ld+json">
{ld}
</script></head><body>
<nav><a href="index.html">地図</a><a href="origins.html">始めた人と守る人</a><a href="facts.html">工期と数字</a><a href="watersystems.html">水系</a><a href="sparql.html">SPARQL</a><a href="quality.html">検証</a><a href="ontology.html">語彙</a><a href="en.html">English</a></nav>
<h1>水をひいた人びと</h1>
<p class="lead">{len(rows)}の遺産を、だれが造ったのか。1施設ずつ資料を読むと、{st['named']}施設で名前が見つかりました。藩主や武士だけでなく、村の名主、商人、農民、僧、外国の技術者もいます。計画した人、工事をした人、あとから直した人の{st['persons']}人{orgs}を、時代の順に並べました。</p>
<p>いちばん多くの遺産に名前が出てくるのは<a href="#{e(top['person_id'])}">{e(top['name_ja'])}</a>（{e(top['position'])}）で、{st['top_n']}施設に関わっています。藩や幕府が始めた用水を、いまは地元の人たちが守っています。<a href="origins.html">始めた人と守る人をくらべる</a></p>
<div class="find"><label>都道府県 <select id="pref"><option value="">すべて</option>{opts}</select></label>
<label>さがす <input id="pq" type="search" placeholder="名前・施設・市町村"></label></div>
<p id="psay" aria-live="polite"></p>
{body}
<h2 id="unknown">名前が見つからなかった{st['unknown']}施設</h2>
<p>名前が残っていないことも、調べた結果として記録しています。</p>
<ul class="none">{none}</ul>
<h2 id="school">学校の授業で使う</h2>
<p>造った人の名前がわかる施設は、学習指導要領の次の項目につないでいます。つなぐ判断は、このデータの作成者によるものです。</p>
<ul>{school}</ul>
<p>上の「都道府県」で地元を選ぶと、その都道府県の先人だけが残ります。このページのURLの最後に <code>?pref=熊本県</code> のように付けると、選んだ状態で開けます。</p>
<h2 id="how">調べ方とデータ</h2>
<p>農林水産省の施設概要と、国・県・市町村などの資料を読み、造ることに関わったと書かれている人だけを載せました。「したこと」は、資料の文を写さず、短くまとめ直した文です。読み取りと下書きには生成AI（Claude）を使い、人名・年・数字が資料の本文にあることをプログラムで照合しました。資料が「といわれる」などと書いていることには「言い伝え」と付けました（{st['tradition']}件）。生没年は、資料に書かれているときだけ載せています。Wikidata とは、名前に加えて、立場や生没年、関わった施設が合う{st['wikidata']}人だけをつなぎました。</p>
<p>データ：<a href="people.ttl">Turtle</a>、<a href="people.csv">people.csv</a>（人物）、<a href="builders.csv">builders.csv</a>（施設との関わり、{st['links']}件）、<a href="builders_unknown.csv">builders_unknown.csv</a>（名前が見つからなかった施設）。ライセンスは <a href="https://creativecommons.org/licenses/by/4.0/deed.ja">CC BY 4.0</a> です。</p>
<script>
{PEOPLE_JS}
</script>
</body></html>
"""


PREF_ORDER = ("北海道 青森県 岩手県 宮城県 秋田県 山形県 福島県 茨城県 栃木県 群馬県 埼玉県 千葉県 東京都 神奈川県 新潟県 富山県 石川県 福井県 "
              "山梨県 長野県 岐阜県 静岡県 愛知県 三重県 滋賀県 京都府 大阪府 兵庫県 奈良県 和歌山県 鳥取県 島根県 岡山県 広島県 山口県 徳島県 "
              "香川県 愛媛県 高知県 福岡県 佐賀県 長崎県 熊本県 大分県 宮崎県 鹿児島県 沖縄県").split()


def builders_html(r, builders, unknown, people, curriculum):
    """施設ページの「造った人」。名前が見つからない施設では、調べた結果を書く。"""
    who = {p["person_id"]: p for p in people}
    mine = [b for b in builders if b["id"] == r["id"]]
    if not mine:
        u = next((u for u in unknown if u["id"] == r["id"]), None)
        return (f'<h2>造った人</h2><p>{e(u["note_ja"])}{source_link(u["source_url"])}</p>' if u else "")
    items = []
    for n, b in enumerate(mine, 1):
        p = who[b["person_id"]]
        sub = "、".join(x for x in [e(p["position"]), life(p)] if x)
        meta = "　".join(x for x in [roles_ja(b), e(b["period"]), source_link(b["source_url"])] if x)
        items.append(f'<div class="who" id="who-{n}"><h3><a href="../people.html#{e(p["person_id"])}">{e(p["name_ja"])}</a>'
                     f'{f" <small>{sub}</small>" if sub else ""}</h3><p>{tradition(b)}{e(b["what_ja"])}<br><small>{meta}</small></p></div>')
    school = "".join(
        f'<p><small>授業で使うとき：{e(c["school"])}{e(c["grade"])}年の{e(c["subject"])}で学ぶ「地域の発展に尽くした先人」'
        f'（<a href="{e(c["uri"])}">学習指導要領LODの項目</a>）の例になります。つなぐ判断は作成者によるものです。</small></p>' for c in curriculum)
    return f'<h2>造った人</h2>{"".join(items)}{school}'


def ratio_ja(v):
    """人口に対する倍率を読みやすくする（1未満は％）。"""
    return f"約{v:.1f}倍" if v >= 1 else (f"約{v * 100:.0f}%" if v >= 0.01 else f"約{v * 100:.1f}%")


def farmland_html(links):
    """施設ページの「いまの農地」。値は代表地点がある市区町村全体のもの（農地取引価格LOD から）。"""
    x = (links or [{}])[0]
    if not (x.get("median_price_yen_per_10a") or x.get("rice_people_ratio")):
        return ""
    trs = ""
    if x["median_price_yen_per_10a"]:
        trs += (f'<tr><th>農地の取引価格</th><td>10アールあたり {int(x["median_price_yen_per_10a"]):,}円'
                f'（{e(period_ja(x["price_period"]))}の取引{int(x["transactions"]):,}件の中央値）</td></tr>')
    if x["rice_people_ratio"]:
        trs += (f'<tr><th>{e(x["rice_year"])}年にとれた米</th><td>人口の{ratio_ja(float(x["rice_people_ratio"]))}の人が1年に食べる量</td></tr>')
    return (f'<h2>いまの農地（{e(x["area_name"])}）</h2><table>{trs}</table>'
            '<p><small>代表地点がある市区町村全体の値で、この施設が水を送る農地だけの値ではありません。'
            f'出典：<a href="{e(x["area_uri"])}">農地取引価格LOD（Furrow）</a>、CC BY 4.0、{e(x["retrieved"])}取得。'
            'もとの資料は国土交通省「不動産取引価格情報」、農林水産省「作物統計調査」「食料需給表」、総務省統計局「令和7年国勢調査」で、Furrow が集計・加工したものです。</small></p>')


def period_ja(p):
    """2021-2026Q2 → 2021年〜2026年6月"""
    a, _, b = p.partition("-")
    y, _, q = b.partition("Q")
    return f"{a}年〜{y}年{int(q) * 3}月" if q else f"{a}年〜{b}年"


def people_graph(g, base):
    """全体のグラフから、人物と施設との関わり（役割の概念を含む）だけを取り出す。"""
    from rdflib import Graph, Namespace, RDF
    from rdflib.namespace import RDFS
    W, PROV = Namespace(base + "ontology#"), Namespace("http://www.w3.org/ns/prov#")
    sub = Graph()
    for pfx, ns in g.namespaces():
        sub.bind(pfx, ns)
    for s, p, o in g.triples((None, W.contributor, None)):
        sub.add((s, p, o))
        for lab in g.objects(s, RDFS.label):
            sub.add((s, RDFS.label, lab))
        for a in g.objects(s, PROV.qualifiedAttribution):
            sub.add((s, PROV.qualifiedAttribution, a))
            for t in g.triples((a, None, None)):
                sub.add(t)
        for t in g.triples((o, None, None)):
            sub.add(t)
    for c in g.subjects(RDF.type, PROV.Role):
        for t in g.triples((c, None, None)):
            sub.add(t)
    return sub
