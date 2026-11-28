"""Wikidata 側の記録を確かめて docs/wikidata_backlinks.csv に書く（毎月のリンク確認のときに実行）。

調べること（Wikidata Query Service）：
  1. 日本の世界かんがい施設遺産として記録されている項目（P1435「遺産保護指定」＝Q22127466、P17「国」＝日本）
  2. このデータの施設ページに「詳細情報URL」（P973）でリンクしている項目

lod.py build はネットにつながずにこのファイルを読み、検証レポートと README に件数を出す。
Wikidata の項目を「同じ施設」（owl:sameAs）としてつなぐかどうかは、これまでどおり data/whis_japan.csv で
作成者が決める（ここでは自動でつながない）。つないでいない項目は検証レポートに一覧で出す。

使い方：python scripts/wikidata_sync.py
"""
import csv
import datetime as dt
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "docs" / "wikidata_backlinks.csv"
WDQS = "https://query.wikidata.org/sparql"
UA = "whis-lod/1.0 (https://github.com/ysh17-hub/whis-lod; monthly check of Wikidata links)"
FIELDS = ["qid", "label_ja", "whis", "japan", "facility_id", "p973", "retrieved"]
WHIS = "Q22127466"   # かんがい施設遺産（World Heritage Irrigation Structure）


def page_prefixes():
    """施設ページの URL の頭（今の URI の土台と、GitHub Pages の URL）。"""
    cfg = json.loads((ROOT / "site_config.json").read_text(encoding="utf-8"))
    site = f"https://{cfg['github_user'].lower()}.github.io/{cfg['repo']}/"
    bases = [cfg.get("uri_base") or site, site]
    return list(dict.fromkeys(b.rstrip("/") + "/resource/" for b in bases))


def facility_ids():
    with open(ROOT / "data" / "whis_japan.csv", encoding="utf-8-sig", newline="") as f:
        return [r["id"] for r in csv.DictReader(f)]


def query(ids, prefixes):
    vals = " ".join(f"<{p}{i}>" for i in ids for p in prefixes)
    return f"""SELECT ?item ?label ?p973 ?whis ?japan WHERE {{
  {{ VALUES ?p973 {{ {vals} }} ?item wdt:P973 ?p973 . }}
  UNION
  {{ ?item wdt:P1435 wd:{WHIS} ; wdt:P17 wd:Q17 . }}
  BIND(EXISTS {{ ?item wdt:P1435 wd:{WHIS} }} AS ?whis)
  BIND(EXISTS {{ ?item wdt:P17 wd:Q17 }} AS ?japan)
  OPTIONAL {{ ?item rdfs:label ?label FILTER(LANG(?label) = "ja") }}
}}"""


def parse(result, prefixes, retrieved):
    """SPARQL の結果（JSON）を、項目ごとに1行にまとめる。"""
    items = {}
    for b in result["results"]["bindings"]:
        qid = b["item"]["value"].rsplit("/", 1)[-1]
        x = items.setdefault(qid, {"qid": qid, "label_ja": "", "whis": "0", "japan": "0", "p973": set()})
        x["label_ja"] = x["label_ja"] or b.get("label", {}).get("value", "")
        for k in ("whis", "japan"):
            if b.get(k, {}).get("value") in ("true", "1"):
                x[k] = "1"
        if "p973" in b:
            x["p973"].add(b["p973"]["value"])
    rows = []
    for x in items.values():
        fac = sorted({u[len(p):] for u in x["p973"] for p in prefixes if u.startswith(p)})
        rows.append({"qid": x["qid"], "label_ja": x["label_ja"], "whis": x["whis"], "japan": x["japan"],
                     "facility_id": ";".join(fac), "p973": " ".join(sorted(x["p973"])), "retrieved": retrieved})
    return sorted(rows, key=lambda r: (r["facility_id"] == "", r["facility_id"], int(r["qid"][1:])))


def fetch(q):
    data = urllib.parse.urlencode({"query": q}).encode()
    req = urllib.request.Request(WDQS, data=data, headers={
        "User-Agent": UA, "Accept": "application/sparql-results+json",
        "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.load(r)


def write(rows, out=OUT):
    out.parent.mkdir(exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(rows)


def main(argv=None):
    prefixes = page_prefixes()
    try:
        result = fetch(query(facility_ids(), prefixes))
    except Exception as e:   # Wikidata が混んでいるときなど。前の結果をそのまま残す
        print(f"Wikidata の確認はできませんでした（{e}）。前の結果を残します → {OUT}")
        return 0
    rows = parse(result, prefixes, dt.date.today().isoformat())
    write(rows)
    n_whis = sum(1 for r in rows if r["whis"] == "1" and r["japan"] == "1")
    n_back = len({f for r in rows for f in r["facility_id"].split(";") if f})
    print(f"Wikidata：日本の世界かんがい施設遺産 {n_whis} 件、このデータへリンクしている施設 {n_back} 件 → {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
