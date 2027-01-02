#!/usr/bin/env python3
"""
data/facts.csv の引用が、出典のページや PDF に本当にあるかを機械で確かめる。

  python scripts/check_facts.py

- checked が「本文」の行だけを調べる。出典を1つずつ取ってきて、引用（quote_ja）が本文にあるかを見る。
- 空白・全角半角・「,」「、」・漢字の部首だけの文字（⻑ など）の違いは、そろえてから比べる。
- checked が「画像」の行（文字を取り出せない画像の資料と、プログラムでは取れないページを、生成AIが読み取ったもの）と、
  「消失」の行（公開元から消えた資料）は調べず、数だけを出す。
- PDF を読むには pypdf がいる（pip install pypdf）。ほかは標準ライブラリだけで動く。
"""
import csv
import html
import io
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
UA = "Mozilla/5.0 (compatible; whis-lod fact checker; +https://github.com/ysh17-hub/whis-lod)"
RADICALS = str.maketrans("⻑⾧⻄⻘⻩⻲⺠", "長長西青黄亀民")


def normalize(s):
    """くらべるために、書き方の違いをそろえる。"""
    s = unicodedata.normalize("NFKC", s.translate(RADICALS)).translate(RADICALS).replace("戶", "戸").replace("㎞", "km")
    return re.sub(r"[\s,、，]+", "", s).lower()


def text_of(data, url):
    """ページや PDF の中身から、文字だけを取り出す。画像に付いた説明文（alt）は最後に足す。"""
    if data[:5] == b"%PDF-":
        from pypdf import PdfReader
        return "".join(p.extract_text() or "" for p in PdfReader(io.BytesIO(data)).pages)
    head = data[:3000].decode("ascii", "ignore").lower()
    enc = (re.search(r"charset=[\"']?([\w-]+)", head) or [None, "utf-8"])[1]
    t = data.decode({"shift_jis": "cp932", "x-sjis": "cp932"}.get(enc, enc), "ignore")
    t = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", t)
    alts = re.findall(r"(?is)<img\b[^>]*?\balt=\"([^\"]*)\"", t)
    return html.unescape(re.sub(r"<[^>]+>", "", t) + "\n" + "\n".join(alts))


def fetch(url):
    """1つの出典を取ってくる。通信の失敗は、少し待って2回まで取り直す。"""
    for wait in (2, 5, None):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=25) as r:
                return url, text_of(r.read(), url)
        except Exception as x:   # 開けないページも1件として数える
            if wait is None or isinstance(x, urllib.error.HTTPError):
                return url, x
            time.sleep(wait)


def main():
    with open(ROOT / "data" / "facts.csv", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    target = [r for r in rows if r["checked"] == "本文"]
    with ThreadPoolExecutor(8) as pool:
        pages = dict(pool.map(fetch, sorted({r["source_url"] for r in target})))
    texts = {u: normalize(t) for u, t in pages.items() if isinstance(t, str)}
    ok, missing, closed = 0, [], []
    for r in target:
        if r["source_url"] not in texts:
            closed.append(r)
        elif normalize(r["quote_ja"]) in texts[r["source_url"]]:
            ok += 1
        else:
            missing.append(r)
    print(f"調べた行 {len(target)}：引用が本文にあった {ok}、見つからない {len(missing)}、出典を開けない {len(closed)}")
    print("画像などから読み取った行", sum(r["checked"] == "画像" for r in rows), "／消えた資料の行", sum(r["checked"] == "消失" for r in rows))
    for r in missing:
        print("  見つからない:", r["id"], r["kind"], r["quote_ja"], r["source_url"])
    for u in sorted({r["source_url"] for r in closed}):
        print("  開けない:", u, repr(pages[u])[:90])
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
