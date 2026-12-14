"""중국어 위키문헌의 「Category:明朝」에 든 작품을 모두 모아, Kanripo에 없는 것을 추린다.

`Category:明朝`에는 작품의 하위 쪽(`제목/卷一`)도 함께 들어 있다. 쪽마다 바이트를 받아
작품(첫 `/` 앞의 제목)별로 더한다.

출력: `data/vintage/wikisource_ming_works.csv`
- `작품` · `쪽수` · `바이트` · `Kanripo번호`(제목이 같은 책) · `殆知阁`(제목이 같은 파일)

실행 (레포 루트에서):
    python vintage/corpus/list_wikisource_ming.py
"""

from __future__ import annotations

import argparse
import csv
import re
from collections import defaultdict
from pathlib import Path

import opencc

from find_wikisource_copies import api

t2s = opencc.OpenCC("t2s")


def norm(title: str) -> str:
    """제목 비교용: 간체로 바꾸고 괄호 · 공백을 뗀다."""
    return re.sub(r"\s*[（(].*?[）)]\s*|\s+", "", t2s.convert(title))


def main() -> None:
    """작품 목록을 만든다."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--category", default="Category:明朝")
    p.add_argument("--books", type=Path, default=Path("data/vintage/kanripo_books.csv"))
    p.add_argument("--daizhige", type=Path, default=Path("data/vintage/daizhige_files.csv"))
    p.add_argument("--out", type=Path, default=Path("data/vintage/wikisource_ming_works.csv"))
    a = p.parse_args()

    works: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    cont: dict[str, str] = {}
    while True:
        res = api({"action": "query", "generator": "categorymembers", "gcmtitle": a.category,
                   "gcmnamespace": "0", "gcmlimit": "500", "prop": "info", **cont})
        for pg in res.get("query", {}).get("pages", []):
            root = pg["title"].split("/")[0]
            works[root][0] += 1
            works[root][1] += pg.get("length", 0)
        if "continue" not in res:
            break
        cont = dict(res["continue"])
    print(f"쪽 {sum(w[0] for w in works.values()):,}, 작품 {len(works):,}")

    kr: dict[str, str] = {}
    for r in csv.DictReader(a.books.open(encoding="utf-8-sig")):
        kr.setdefault(norm(r["제목"]), r["번호"])
    dz: dict[str, str] = {}
    for r in csv.DictReader(a.daizhige.open(encoding="utf-8-sig")):
        dz.setdefault(norm(r["제목"]), r["path"])
    rows = []
    for title, (n, size) in sorted(works.items(), key=lambda x: -x[1][1]):
        key = norm(title)
        rows.append({"작품": title, "쪽수": n, "바이트": size, "Kanripo번호": kr.get(key, ""), "殆知阁": dz.get(key, "")})
    with a.out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    print(f"→ {a.out}")


if __name__ == "__main__":
    main()
