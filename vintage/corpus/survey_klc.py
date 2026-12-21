"""OKHC `klc`(한국문집총간) 조사: 문집마다 분량 · 저자가 죽은 해(추정) · 뒤에 붙은 권 · 다른 자료와 겹치는 비율.

klc는 고전번역원 DB(db.itkc.or.kr)를 OKHC가 긁은 것이다. 쓸지 정하기 전이라 한자를 뽑지 않고 조사만 한다. 쓸지는 PT 뒤에 정한다 (2026-12-21 사용자, DESIGN §8.1)
(PLAN 결정 대기 「추가 코퍼스」).

입력 (읽기만 한다)
- `data/vintage/raw/okhc/klc_part_*.jsonl`: 65.2만 건, 문집 1,259종 (`download_hf_datasets.py`)
- `data/vintage/interim/kanripo_13gram_sample.npy` (`survey_daizhige.py`), `daizhige_13gram_sample.npy` (`survey_openguji.py`)
- `data/vintage/interim/{sillok,joseon,okhc,openguji}_hanja.jsonl`: 우리가 뽑은 조선 자료. 표본을 만들 때만
  (`okhc_13gram_sample.npy`는 klc까지 넣어 만든 것이라 쓰지 않는다)

출력
- `data/vintage/interim/joseon_13gram_sample.npy`: 위 조선 추출본(`country`가 joseon인 줄)의 13글자 조각 표본. 없을 때만 만든다
- `data/vintage/klc_authors_wikidata.csv`: 저자 한자 이름으로 위키데이터에서 찾은 사람과 생몰년. 없을 때만 받는다
- `data/vintage/klc_books.csv`: 문집 하나가 한 줄
  - `책번호`(ITKC_MO_0001A의 0001) · `편`(정편 1–663 · 속편 664–1259) · `집`(총간 권차) · `서명` · `저자` · `간행년`(ITKC가 쓴 판본의 간행년)
  - `위키데이터` · `생년_위키` · `몰년_위키` · `맞춤`: 이름 맞추기 결과. `순서어긋남`은 앞뒤 책과 생년이 40년 넘게 달라 버린 것
  - `생년_추정`: 맞춘 저자의 생년을 책번호로 이어 그린 값. `몰년_추정`: 위키데이터 몰년, 없으면 생년_추정 + 생애 중앙값
  - `건수` · `한자` · `부록권_한자`(권 이름에 附錄 · 年譜 · 世系 · 目錄 · 序 · 跋 · 凡例가 든 권) · `한글`
  - `표본수` · `Kanripo겹침` · `殆知阁겹침` · `조선겹침`(위 조선 추출본) · `klc안겹침`(klc의 다른 문집에도 있는 조각): 표본 조각 가운데 비율

저자 연대를 이렇게 잡는 까닭
- klc에는 레코드 연도가 없고, `book_pub_year`는 ITKC가 영인한 판본의 간행년이다. 작품이 완성된 해가 아니다 (DESIGN §8.1)
- 총간은 정편 · 속편 안에서 저자의 생년 순으로 책번호가 붙어 있어, 위키데이터로 맞춘 저자 사이를 이어 그리면 생년을 잡을 수 있다

겹침 재는 법은 `survey_daizhige.py`와 같다 (간체로 맞춘 한자 13글자 조각, 해시를 64로 나눈 나머지가 0인 것만 표본).

실행 (레포 루트에서):
    python vintage/corpus/survey_klc.py
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from survey_daizhige import sampled, shingle_hashes, to_simplified_han

HANGUL = re.compile(r"[\uac00-\ud7a3\u3131-\u318e]")
ADDED_VOL = re.compile(r"附錄|附録|年譜|世系|目錄|目録|序$|跋$|引$|凡例")
AUTHOR = re.compile(r"(?P<ko>.+?)\((?P<han>.+?)\)")
JOSEON_FILES = ("sillok_hanja.jsonl", "joseon_hanja.jsonl", "okhc_hanja.jsonl", "openguji_hanja.jsonl")
SERIES_SPLIT = 664  # 속편 첫 책번호
ORDER_TOLERANCE = 40  # 앞뒤 8명 생년 중앙값과 이만큼 넘게 다르면 잘못 맞춘 것으로 본다
WIKIDATA = "https://query.wikidata.org/sparql"
USER_AGENT = "vintage-corpus-survey/0.1"
CUTOFFS = (1661, 1690, 1720)


# ---------- 13글자 조각 ----------

def _joseon_one(path: str) -> np.ndarray:
    """조선 추출본 하나의 표본 조각."""
    parts: list[np.ndarray] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r.get("country", "joseon") != "joseon":
                continue
            parts.append(sampled(shingle_hashes(to_simplified_han(r.get("text") or ""))))
    return np.unique(np.concatenate(parts)) if parts else np.empty(0, np.uint64)


def build_joseon_sample(interim: Path, out: Path, workers: int) -> int:
    """우리 조선 추출본의 표본 조각을 모아 저장한다."""
    paths = [str(interim / n) for n in JOSEON_FILES if (interim / n).exists()]
    with ProcessPoolExecutor(workers) as ex:
        parts = list(ex.map(_joseon_one, paths))
    uniq = np.unique(np.concatenate(parts))
    np.save(out, uniq)
    return len(uniq)


_REFS: dict[str, np.ndarray] = {}


def _init(paths: dict[str, str]) -> None:
    """작업자마다 참조 표본을 읽는다."""
    for k, p in paths.items():
        _REFS[k] = np.load(p)


def member(h: np.ndarray, ref: np.ndarray) -> int:
    """h 가운데 정렬된 ref에 있는 개수."""
    if len(h) == 0 or len(ref) == 0:
        return 0
    i = np.searchsorted(ref, h)
    i[i >= len(ref)] = 0
    return int((ref[i] == h).sum())


def survey_file(path: str) -> tuple[dict[int, dict], dict[int, np.ndarray]]:
    """klc 파일 하나: 책마다 집계와 표본 조각."""
    books: dict[int, dict] = {}
    hashes: dict[int, list[np.ndarray]] = defaultdict(list)
    with open(path, encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            m, c = r["metadata"], r["content"]
            num = int(m["book_id"][8:12])
            body = c.get("body") or ""
            text = to_simplified_han(body)
            h = np.unique(sampled(shingle_hashes(text)))
            vol = (c.get("title") or "").split(" / ")[0]
            b = books.setdefault(num, {
                "size": m.get("book_size") or "", "name": m.get("book_name") or "",
                "author": m.get("book_author") or "", "pub": m.get("book_pub_year") or "",
                "records": 0, "han": 0, "han_added": 0, "hangul": 0,
                "n": 0, "kanripo": 0, "daizhige": 0, "joseon": 0,
            })
            b["records"] += 1
            b["han"] += len(text)
            b["hangul"] += len(HANGUL.findall(body))
            if ADDED_VOL.search(vol):
                b["han_added"] += len(text)
            b["n"] += len(h)
            for k in ("kanripo", "daizhige", "joseon"):
                b[k] += member(h, _REFS[k])
            hashes[num].append(h)
    return books, {k: np.unique(np.concatenate(v)) for k, v in hashes.items()}


# ---------- 위키데이터 ----------

def fetch_wikidata(names: list[str], out: Path) -> None:
    """한자 이름(여러 언어 라벨)으로 사람을 찾아 생몰년과 한국어 라벨을 받는다."""
    values = " ".join(f'"{n}"@{lang}' for n in names for lang in ("zh", "zh-hant", "lzh", "ko", "ja", "en"))
    query = (
        "SELECT ?p ?lab ?ko ?birth ?death WHERE { VALUES ?lab { " + values + " } "
        "?p rdfs:label ?lab ; wdt:P31 wd:Q5 . OPTIONAL { ?p wdt:P569 ?birth } OPTIONAL { ?p wdt:P570 ?death } "
        'OPTIONAL { ?p rdfs:label ?ko FILTER(LANG(?ko)="ko") } }'
    )
    req = urllib.request.Request(
        WIKIDATA, data=urllib.parse.urlencode({"query": query}).encode(),
        headers={"Accept": "text/csv", "User-Agent": USER_AGENT},
    )
    with urllib.request.urlopen(req, timeout=300) as resp:
        out.write_bytes(resp.read())


def year_of(value: str) -> int | None:
    """위키데이터 날짜에서 서기 연도."""
    m = re.match(r"(-?)(\d+)-", value or "")
    if not m:
        return None
    return -int(m.group(2)) if m.group(1) else int(m.group(2))


def match_authors(books: dict[int, dict], wd_csv: Path) -> None:
    """저자를 위키데이터 사람과 맞추고, 책번호 순서로 생년을 이어 그려 몰년을 추정한다."""
    people: dict[str, dict[str, dict]] = defaultdict(dict)
    with wd_csv.open(encoding="utf-8") as f:
        for r in csv.DictReader(f):
            q = r["p"].rsplit("/", 1)[1]
            e = people[r["lab"]].setdefault(q, {"ko": set(), "b": set(), "d": set()})
            if r["ko"]:
                e["ko"].add(r["ko"])
            if (y := year_of(r["birth"])) is not None:
                e["b"].add(y)
            if (y := year_of(r["death"])) is not None:
                e["d"].add(y)
    for b in books.values():
        m = AUTHOR.fullmatch(b["author"].strip())
        b.update(qid="", wd_birth=None, wd_death=None, how="none")
        if not m:
            continue
        cands = people.get(m.group("han"), {})
        both = {q: e for q, e in cands.items() if any(k.startswith(m.group("ko")) for k in e["ko"])}
        pick, how = (both, "한자+한글") if both else (cands, "한자만")
        if len(pick) > 1:
            b["how"] = "여럿"
        elif len(pick) == 1:
            q, e = next(iter(pick.items()))
            b.update(qid=q, how=how, wd_birth=min(e["b"]) if e["b"] else None,
                     wd_death=min(e["d"]) if e["d"] else None)
    for series in (lambda n: n < SERIES_SPLIT, lambda n: n >= SERIES_SPLIT):
        nums = sorted(n for n in books if series(n))
        anchors = [n for n in nums if books[n]["wd_birth"] and books[n]["wd_birth"] > 500]
        births = np.array([books[n]["wd_birth"] for n in anchors], float)
        good: list[int] = []
        for i, n in enumerate(anchors):
            lo, hi = max(0, i - 8), min(len(anchors), i + 9)
            med = float(np.median(np.delete(births[lo:hi], i - lo)))
            if abs(births[i] - med) <= ORDER_TOLERANCE:
                good.append(n)
            else:
                books[n]["how"] = "순서어긋남"
        gx = np.array(good, float)
        gy = np.array([books[n]["wd_birth"] for n in good], float)
        lives = [books[n]["wd_death"] - books[n]["wd_birth"] for n in good if books[n]["wd_death"]]
        life = float(np.median(lives))
        for n in nums:
            b = books[n]
            b["est_birth"] = round(float(np.interp(n, gx, gy)))
            known = b["wd_death"] if n in good and b["wd_death"] else None
            b["est_death"] = known if known else round(b["est_birth"] + life)
            b["death_basis"] = "위키데이터" if known else f"생년+{life:.0f}"
        print(f"{'정편' if nums[0] < SERIES_SPLIT else '속편'}: 책 {len(nums)} · 맞춘 저자 {len(anchors)} · "
              f"순서로 버림 {len(anchors) - len(good)} · 생애 중앙값 {life:.0f}년")


# ---------- 실행 ----------

def main() -> None:
    """klc를 훑어 책 목록을 쓴다."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--raw-root", type=Path, default=Path("data/vintage/raw/okhc"))
    p.add_argument("--interim", type=Path, default=Path("data/vintage/interim"))
    p.add_argument("--wikidata", type=Path, default=Path("data/vintage/klc_authors_wikidata.csv"))
    p.add_argument("--out", type=Path, default=Path("data/vintage/klc_books.csv"))
    p.add_argument("--workers", type=int, default=4)
    args = p.parse_args()

    joseon_sample = args.interim / "joseon_13gram_sample.npy"
    if not joseon_sample.exists():
        print("조선 표본 조각", build_joseon_sample(args.interim, joseon_sample, args.workers))
    refs = {"kanripo": str(args.interim / "kanripo_13gram_sample.npy"),
            "daizhige": str(args.interim / "daizhige_13gram_sample.npy"),
            "joseon": str(joseon_sample)}
    files = sorted(str(f) for f in args.raw_root.glob("klc_part_*.jsonl"))
    with ProcessPoolExecutor(args.workers, initializer=_init, initargs=(refs,)) as ex:
        results = list(ex.map(survey_file, files))

    books: dict[int, dict] = {}
    hashes: dict[int, list[np.ndarray]] = defaultdict(list)
    for part, hs in results:
        for num, b in part.items():
            if num in books:
                for k in ("records", "han", "han_added", "hangul", "n", "kanripo", "daizhige", "joseon"):
                    books[num][k] += b[k]
            else:
                books[num] = b
        for num, h in hs.items():
            hashes[num].append(h)
    per_book = {num: np.unique(np.concatenate(v)) for num, v in hashes.items()}
    allh = np.concatenate(list(per_book.values()))
    uh, cnt = np.unique(allh, return_counts=True)
    multi = uh[cnt > 1]
    for num, h in per_book.items():
        books[num]["other_klc"] = member(h, multi)

    if not args.wikidata.exists():
        names = sorted({m.group("han") for b in books.values() if (m := AUTHOR.fullmatch(b["author"].strip()))})
        fetch_wikidata(names, args.wikidata)
    match_authors(books, args.wikidata)

    cols = ["책번호", "편", "집", "서명", "저자", "간행년", "위키데이터", "생년_위키", "몰년_위키", "맞춤",
            "생년_추정", "몰년_추정", "몰년_근거", "건수", "한자", "부록권_한자", "한글",
            "표본수", "Kanripo겹침", "殆知阁겹침", "조선겹침", "klc안겹침"]
    with args.out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(cols)
        for num in sorted(books):
            b = books[num]
            n = max(b["n"], 1)
            w.writerow([
                f"{num:04d}", "정편" if num < SERIES_SPLIT else "속편", b["size"], b["name"], b["author"], b["pub"],
                b["qid"], b["wd_birth"] or "", b["wd_death"] or "", b["how"],
                b["est_birth"], b["est_death"], b["death_basis"], b["records"], b["han"], b["han_added"], b["hangul"],
                b["n"], f"{b['kanripo'] / n:.4f}", f"{b['daizhige'] / n:.4f}", f"{b['joseon'] / n:.4f}",
                f"{b['other_klc'] / n:.4f}",
            ])

    total = sum(b["han"] for b in books.values())
    print(f"문집 {len(books)} · 건 {sum(b['records'] for b in books.values())} · 한자 {total / 1e4:.0f}만")
    for c in CUTOFFS:
        sel = [b for b in books.values() if b["est_death"] <= c]
        han = sum(b["han"] for b in sel)
        added = sum(b["han_added"] for b in sel)
        n = sum(b["n"] for b in sel)
        print(f"~{c}: {len(sel)}종 {han / 1e4:.0f}만 (부록권 {added / 1e4:.0f}만) · 겹침 "
              + " · ".join(f"{k} {sum(b[k] for b in sel) / n:.1%}" for k in ("kanripo", "daizhige", "joseon", "other_klc")))


if __name__ == "__main__":
    main()
