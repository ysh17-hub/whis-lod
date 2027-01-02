"""代表地点がある市区町村を、農地取引価格LOD（https://lod.furrow.land/ 、Furrow、CC BY 4.0）の項目につなぐ。

data/address_links.csv の標準地域コード（5桁）から、農地取引価格LOD の市区町村の IRI を作り、
その SPARQL の窓口に1回だけ問い合わせて、項目があるか・農地の取引価格と米の値があるかを確かめ、
data/farmland_links.csv に書く（毎月のリンク確認のときに実行。つながらなければ前のファイルをそのまま使う）。

注意：値は「代表地点がある市区町村」全体のもので、その施設が水を送る農地の値ではない。

使い方：python scripts/farmland_links.py
"""
import csv
import datetime as dt
import json
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "farmland_links.csv"
ENDPOINT = "https://lod.furrow.land/sparql"
AREA = "https://lod.furrow.land/id/area/"
UA = "whis-lod/1.0 (https://github.com/ysh17-hub/whis-lod; monthly check of links)"
PERIOD = "2021-2026Q2"      # 農地の取引価格の期間（農地取引価格LOD の期間の名前）
FIELDS = ["id", "area_uri", "area_name", "median_price_yen_per_10a", "transactions", "price_period",
          "rice_people_ratio", "rice_year", "retrieved"]


def codes():
    """施設ごとの市区町村コード（5桁）。"""
    with open(ROOT / "data" / "address_links.csv", encoding="utf-8-sig", newline="") as f:
        return {r["id"]: r["municipality_code"] for r in csv.DictReader(f) if r.get("municipality_code")}


def query(cs):
    vals = " ".join(f"<{AREA}{c}>" for c in sorted(set(cs)))
    return f"""PREFIX n: <https://lod.furrow.land/ns#>
PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>
PREFIX dim: <http://purl.org/linked-data/sdmx/2009/dimension#>
SELECT ?area ?name ?price ?count ?ratio ?year WHERE {{
  VALUES ?area {{ {vals} }}
  ?area rdfs:label ?name . FILTER(LANG(?name) = "ja")
  OPTIONAL {{ ?p a n:PriceObservation ; n:area ?area ; dim:refPeriod <https://lod.furrow.land/code#p{PERIOD}> ;
                 n:medianPrice ?price ; n:transactionCount ?count . }}
  OPTIONAL {{ ?s a n:SupplyObservation ; n:area ?area ; n:supplyRatio ?ratio ; dim:refPeriod ?year . }}
}}"""


def parse(result, by_id, retrieved):
    """SPARQL の結果（JSON）を、施設ごとの行にする。相手に項目がない市区町村の施設は、行を作らない。"""
    area = {}
    for b in result["results"]["bindings"]:
        v = {k: x["value"] for k, x in b.items()}
        area[v["area"].rsplit("/", 1)[1]] = v
    out = []
    for fid, c in sorted(by_id.items()):
        v = area.get(c)
        if not v:
            continue
        out.append({"id": fid, "area_uri": v["area"], "area_name": v["name"],
                    "median_price_yen_per_10a": v.get("price", ""), "transactions": v.get("count", ""),
                    "price_period": PERIOD if v.get("price") else "",
                    "rice_people_ratio": v.get("ratio", ""),
                    "rice_year": v["year"].rsplit("#p", 1)[1] if v.get("year") else "", "retrieved": retrieved})
    return out


def main(opener=urllib.request.urlopen):
    by_id = codes()
    req = urllib.request.Request(ENDPOINT + "?" + urllib.parse.urlencode({"query": query(by_id.values())}),
                                 headers={"User-Agent": UA, "Accept": "application/sparql-results+json"})
    with opener(req, timeout=60) as r:
        rows = parse(json.loads(r.read().decode("utf-8")), by_id, dt.date.today().isoformat())
    if not rows:
        raise RuntimeError("結果が空でした（前のファイルをそのまま残します）")
    with open(OUT, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(f"農地取引価格LOD：{len(rows)} 施設（農地の価格あり {sum(1 for r in rows if r['median_price_yen_per_10a'])}、"
          f"米の値あり {sum(1 for r in rows if r['rice_people_ratio'])}） → {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
