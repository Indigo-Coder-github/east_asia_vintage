"""殆知阁 후보 책마다 중국어 위키문헌에 번체본이 있는지 찾는다.

입력: `data/vintage/daizhige_candidates.csv` (후보 목록, `제목` · `시대` 열)
출력: 위키문헌 열(`위키문헌` · `위키문헌_후보` · `하위쪽` · `바이트`)을 더한 `data/vintage/daizhige_candidates_ws.csv`
      `--eras`에 든 시대(기본 S · M · E · ?)의 책만 찾는다. API가 끝내 답하지 않은 책은 `위키문헌`이 `?오류`다.

찾는 법
1. 제목을 OpenCC `s2t`로 바꾸고 괄호 안의 저자 표시를 뗀다. 예: `文忠集（宋周必大）` → `文忠集`, 저자 `周必大`
2. 위키문헌 검색 API로 `intitle:` 검색을 하고, 제목이 그 이름으로 시작하는 쪽을 고른다
   (`文忠集 (周必大)`처럼 저자를 붙인 제목도 잡힌다)
3. 고른 쪽의 하위 쪽(`제목/卷一` 등) 수와 바이트 합을 센다. 한자는 대체로 3바이트다

위키문헌의 쪽 크기는 위키 문법과 주석을 포함하므로 글자 수는 어림이다.
제목 꼴이 다른 책은 놓친다. 예: 殆知阁 `明实录宣宗实录` ↔ 위키문헌 `明宣宗實錄`

실행 (레포 루트에서):
    python vintage/corpus/find_wikisource_copies.py
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import opencc

API = "https://zh.wikisource.org/w/api.php"
USER_AGENT = "corpus-fetcher/1.0"
s2t = opencc.OpenCC("s2t")


class ApiError(RuntimeError):
    """API를 여러 번 불러도 답을 받지 못했다."""


def api(params: dict[str, str], delay: float = 2.0) -> dict:
    """위키문헌 API를 한 번 부른다.

    429(요청 과다)를 받으면 `Retry-After`만큼(없으면 60초) 쉬고 다시 한다. 여섯 번 실패하면
    `ApiError`를 낸다. 빈 결과와 실패를 섞지 않기 위해서다.
    """
    query = {"format": "json", "formatversion": "2", "maxlag": "5", **params}
    url = f"{API}?{urllib.parse.urlencode(query)}"
    for attempt in range(6):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.load(r)
            time.sleep(delay)
            if "error" in data and data["error"].get("code") == "maxlag":
                time.sleep(10)
                continue
            return data
        except urllib.error.HTTPError as e:
            wait = int(e.headers.get("Retry-After") or 60) if e.code == 429 else 10 * (attempt + 1)
            print(f"  API 오류 {e.code}, {wait}초 쉼 ({attempt + 1}/6)", file=sys.stderr)
            time.sleep(wait)
        except Exception as e:  # noqa: BLE001 — 네트워크 오류는 다시 시도한다
            print(f"  API 오류 {e!r} ({attempt + 1}/6)", file=sys.stderr)
            time.sleep(10 * (attempt + 1))
    raise ApiError(url)


def split_title(title: str) -> tuple[str, str]:
    """`文忠集（宋周必大）` → (`文忠集`, `周必大`)."""
    m = re.match(r"^(.*?)[（(]([^）)]*)[）)]$", title)
    if not m:
        return title, ""
    who = re.sub(r"^[宋元明清唐金辽]", "", m.group(2))
    return m.group(1), who


def find(title: str) -> dict[str, object]:
    """제목 하나를 찾는다."""
    base, who = split_title(title)
    trad = s2t.convert(base)
    trad_who = s2t.convert(who)
    hits: list[dict] = []
    for q in dict.fromkeys([trad, base]):
        if hits:
            break
        res = api({"action": "query", "list": "search", "srsearch": f'intitle:"{q}"',
                   "srnamespace": "0", "srlimit": "20", "srprop": "size"})
        hits += res.get("query", {}).get("search", [])
    roots: dict[str, int] = {}
    for h in hits:
        root = h["title"].split("/")[0]
        if root.startswith(trad) or root.startswith(base):
            if trad_who and trad_who not in root and root != trad:
                continue
            roots[root] = roots.get(root, 0) + 1
    if not roots:
        return {"위키문헌": "", "위키문헌_후보": "", "하위쪽": 0, "바이트": 0}
    # 저자를 붙인 제목이 있으면 그것을, 아니면 가장 짧은(= 정확히 같은) 제목을 고른다
    pick = sorted(roots, key=lambda r: (trad_who not in r if trad_who else False, len(r)))[0]
    pages = 0; size = 0
    cont: dict[str, str] = {}
    while True:
        res = api({"action": "query", "generator": "allpages", "gapprefix": f"{pick}/", "gapnamespace": "0",
                   "gaplimit": "500", "prop": "info", **cont})
        for p in res.get("query", {}).get("pages", []):
            pages += 1; size += p.get("length", 0)
        if "continue" not in res:
            break
        cont = {k: v for k, v in res["continue"].items()}
    if pages == 0:
        res = api({"action": "query", "titles": pick, "prop": "info", "redirects": "1"})
        for p in res.get("query", {}).get("pages", []):
            size = p.get("length", 0)
    return {"위키문헌": pick, "위키문헌_후보": " / ".join(sorted(roots)[:5]), "하위쪽": pages, "바이트": size}


def main() -> None:
    """후보 목록의 책마다 위키문헌을 찾는다."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--inp", type=Path, default=Path("data/vintage/daizhige_candidates.csv"))
    p.add_argument("--out", type=Path, default=Path("data/vintage/daizhige_candidates_ws.csv"))
    p.add_argument("--eras", default="S,M,E,?", help="찾을 시대 코드")
    a = p.parse_args()
    rows = list(csv.DictReader(a.inp.open(encoding="utf-8-sig")))
    eras = set(a.eras.split(","))
    for i, r in enumerate(rows):
        if r["시대"] in eras:
            try:
                r.update(find(r["제목"]))
            except ApiError:
                r.update({"위키문헌": "?오류", "위키문헌_후보": "", "하위쪽": "", "바이트": ""})
            print(f"{i}\t{r['제목']}\t{r.get('위키문헌', '')}\t{r.get('하위쪽', 0)}\t{r.get('바이트', 0)}", flush=True)
        else:
            r.update({"위키문헌": "", "위키문헌_후보": "", "하위쪽": "", "바이트": ""})
    with a.out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    print(f"→ {a.out}")


if __name__ == "__main__":
    main()
