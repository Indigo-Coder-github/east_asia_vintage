"""위키문헌 전체 조사: OpenGuji(위키문헌 덤프를 정리한 것)의 쪽을 책으로 묶고, 책마다 분량과
Kanripo · 殆知阁 · OKHC(조선 사료)와 겹치는 비율을 잰다.

입력 (읽기만 한다)
- `data/vintage/raw/openguji/parquet/guji_*.parquet`: gold · silver · draft 33.6만 쪽 (`download_hf_datasets.py`)
- `data/vintage/interim/kanripo_13gram_sample.npy`: Kanripo 13글자 조각 표본 (`survey_daizhige.py`)
- `data/vintage/raw/daizhige/`, `data/vintage/daizhige_files.csv`: 殆知阁 표본을 만들 때만
- `data/vintage/raw/okhc/*.jsonl`: OKHC 표본을 만들 때만 (`download_hf_datasets.py`)
- `data/vintage/kanripo_books.csv`: 제목 맞추기용

출력
- `data/vintage/interim/daizhige_13gram_sample.npy`: 殆知阁 전체(불교 포함)의 13글자 조각 표본. 없을 때만 만든다
- `data/vintage/interim/okhc_13gram_sample.npy`: OKHC에서 받은 파일 전체의 표본. 없을 때만 만든다
- `data/vintage/openguji_books.csv`: 책 하나가 한 줄
  - `책` · `쪽수` · `본문자` · `주자`(작은 주) · `백화_천자당`(`survey_daizhige.py`와 같은 표지 글자) · `등급`(gold/silver/draft 쪽수) · `왕조` · `저자` · `분류`(많이 붙은 위키문헌 분류 5개)
  - `Kanripo겹침` · `殆知阁겹침` · `OKHC겹침`: 그 책의 표본 조각 가운데 상대 표본에 있는 비율
  - `중국겹침`: Kanripo나 殆知阁 어느 한쪽에 있는 비율. `전체겹침`: 셋 중 어디든 있는 비율
  - `표본수` · `Kanripo제목` · `殆知阁제목`

겹침 재는 법은 `survey_daizhige.py`와 같다 (간체로 맞춘 한자 13글자 조각, 해시를 64로 나눈 나머지가 0인 것만 표본).
위키문헌의 작은 주는 OpenGuji가 본문에서 떼어 `inline_note`로 두었으므로, 제자리에 다시 끼워 넣고 잰다
(Kanripo 표본도 작은 주를 본문 안에 둔 채 만들었다).

실행 (레포 루트에서):
    python vintage/corpus/survey_openguji.py
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pyarrow.parquet as pq

from survey_daizhige import BAIHUA, HAN, T2S, sampled, shingle_hashes, to_simplified_han

PAREN = re.compile(r"\s*[（(][^（）()]*[）)]\s*$")


def norm_title(title: str) -> str:
    """제목 비교용: 끝의 판본 표시 `(四庫全書本)` 등을 떼고 간체로 맞춘다."""
    while PAREN.search(title):
        title = PAREN.sub("", title)
    return re.sub(r"\s+", "", title).translate(T2S)


# ---------- 殆知阁 표본 ----------

def _daizhige_one(path: str) -> np.ndarray:
    text = Path(path).read_text(encoding="utf-8-sig", errors="replace")
    return np.unique(sampled(shingle_hashes(to_simplified_han(text))))


def build_daizhige_sample(root: Path, files_csv: Path, out: Path, workers: int) -> int:
    """殆知阁 모든 파일의 표본 조각을 모아 저장한다."""
    with files_csv.open(encoding="utf-8-sig") as f:
        paths = [str(root / r["path"]) for r in csv.DictReader(f)]
    with ProcessPoolExecutor(workers) as ex:
        parts = list(ex.map(_daizhige_one, paths, chunksize=16))
    uniq = np.unique(np.concatenate(parts))
    np.save(out, uniq)
    return len(uniq)


def _okhc_one(path: str) -> np.ndarray:
    parts: list[np.ndarray] = []
    with open(path, encoding="utf-8") as f:
        for line in f:
            text = json.loads(line).get("text") or ""
            parts.append(sampled(shingle_hashes(to_simplified_han(text))))
    return np.unique(np.concatenate(parts)) if parts else np.empty(0, np.uint64)


def build_okhc_sample(root: Path, out: Path, workers: int) -> int:
    """OKHC jsonl 전체(받은 것)의 표본 조각을 모아 저장한다."""
    paths = sorted(str(f) for f in root.glob("*.jsonl"))
    with ProcessPoolExecutor(workers) as ex:
        parts = list(ex.map(_okhc_one, paths))
    uniq = np.unique(np.concatenate(parts))
    np.save(out, uniq)
    return len(uniq)


# ---------- 위키문헌 쪽 ----------

def page_text(blocks: list[dict]) -> tuple[str, int, int, int]:
    """작은 주를 제자리에 끼운 한자열과 본문 · 주 글자 수, 백화 표지 글자 수."""
    pieces: list[str] = []
    main_n = note_n = baihua = 0
    for blk in blocks:
        text = blk.get("text") or ""
        baihua += sum(text.count(c) for c in BAIHUA)
        notes = sorted((a for a in blk.get("annotations") or [] if a.get("ann_type") == "inline_note"),
                       key=lambda a: a.get("offset", 0))
        prev = 0
        for a in notes:
            off = min(max(a.get("offset", 0), prev), len(text))
            seg = "".join(HAN.findall(text[prev:off])); main_n += len(seg); pieces.append(seg)
            note = "".join(HAN.findall(a.get("text") or "")); note_n += len(note); pieces.append(note)
            prev = off
        seg = "".join(HAN.findall(text[prev:])); main_n += len(seg); pieces.append(seg)
    return "".join(pieces).translate(T2S), main_n, note_n, baihua


_KSET: np.ndarray | None = None
_DSET: np.ndarray | None = None
_OSET: np.ndarray | None = None


def _init(kpath: str, dpath: str, opath: str) -> None:
    global _KSET, _DSET, _OSET
    _KSET = np.load(kpath, mmap_mode="r")
    _DSET = np.load(dpath, mmap_mode="r")
    _OSET = np.load(opath, mmap_mode="r")


def _member(h: np.ndarray, ref: np.ndarray) -> np.ndarray:
    idx = np.searchsorted(ref, h)
    idx[idx >= len(ref)] = 0
    return ref[idx] == h


def survey_parquet(path: str) -> dict[str, dict]:
    """parquet 파일 하나의 쪽을 책별로 모은다."""
    cols = ["title", "book_title", "author", "dynasty", "quality_tier", "categories_json", "blocks_json"]
    books: dict[str, dict] = {}
    for batch in pq.ParquetFile(path).iter_batches(batch_size=500, columns=cols):
        for r in batch.to_pylist():
            key = r["book_title"] or r["title"].split("/")[0]
            b = books.setdefault(key, {"쪽수": 0, "본문자": 0, "주자": 0, "백화": 0, "표본수": 0, "k": 0, "d": 0, "o": 0, "kd": 0, "all": 0,
                                       "등급": Counter(), "왕조": Counter(), "저자": Counter(), "분류": Counter()})
            text, main_n, note_n, baihua = page_text(json.loads(r["blocks_json"]))
            h = np.unique(sampled(shingle_hashes(text)))
            ink, ind, ino = _member(h, _KSET), _member(h, _DSET), _member(h, _OSET)
            b["쪽수"] += 1; b["본문자"] += main_n; b["주자"] += note_n; b["백화"] += baihua; b["표본수"] += len(h)
            b["k"] += int(ink.sum()); b["d"] += int(ind.sum()); b["o"] += int(ino.sum())
            b["kd"] += int((ink | ind).sum()); b["all"] += int((ink | ind | ino).sum())
            b["등급"][r["quality_tier"]] += 1
            if r["dynasty"]:
                b["왕조"][r["dynasty"]] += 1
            if r["author"]:
                b["저자"][r["author"][:30]] += 1
            for c in json.loads(r["categories_json"] or "[]"):
                b["분류"][c] += 1
    return books


def merge(dst: dict[str, dict], src: dict[str, dict]) -> None:
    """책별 집계를 더한다."""
    for k, b in src.items():
        if k not in dst:
            dst[k] = b
            continue
        d = dst[k]
        for f in ("쪽수", "본문자", "주자", "백화", "표본수", "k", "d", "o", "kd", "all"):
            d[f] += b[f]
        for f in ("등급", "왕조", "저자", "분류"):
            d[f].update(b[f])


def main() -> None:
    """조사를 돌린다."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--parquet", type=Path, default=Path("data/vintage/raw/openguji/parquet"))
    p.add_argument("--kanripo-sample", type=Path, default=Path("data/vintage/interim/kanripo_13gram_sample.npy"))
    p.add_argument("--daizhige-sample", type=Path, default=Path("data/vintage/interim/daizhige_13gram_sample.npy"))
    p.add_argument("--daizhige-root", type=Path, default=Path("data/vintage/raw/daizhige"))
    p.add_argument("--daizhige-files", type=Path, default=Path("data/vintage/daizhige_files.csv"))
    p.add_argument("--okhc-sample", type=Path, default=Path("data/vintage/interim/okhc_13gram_sample.npy"))
    p.add_argument("--okhc-root", type=Path, default=Path("data/vintage/raw/okhc"))
    p.add_argument("--books", type=Path, default=Path("data/vintage/kanripo_books.csv"))
    p.add_argument("--out", type=Path, default=Path("data/vintage/openguji_books.csv"))
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()

    if not a.daizhige_sample.exists():
        n = build_daizhige_sample(a.daizhige_root, a.daizhige_files, a.daizhige_sample, a.workers)
        print(f"殆知阁 표본 {n:,}개 → {a.daizhige_sample}", flush=True)
    if not a.okhc_sample.exists():
        n = build_okhc_sample(a.okhc_root, a.okhc_sample, a.workers)
        print(f"OKHC 표본 {n:,}개 → {a.okhc_sample}", flush=True)

    files = sorted(str(f) for f in a.parquet.glob("guji_*.parquet"))
    books: dict[str, dict] = {}
    with ProcessPoolExecutor(a.workers, initializer=_init,
                             initargs=(str(a.kanripo_sample), str(a.daizhige_sample), str(a.okhc_sample))) as ex:
        for path, res in zip(files, ex.map(survey_parquet, files)):
            merge(books, res)
            print(f"{Path(path).name}: 누적 책 {len(books):,}", flush=True)

    with a.books.open(encoding="utf-8-sig") as f:
        kr = {}
        for r in csv.DictReader(f):
            kr.setdefault(norm_title(r["제목"]), r["번호"])
    with a.daizhige_files.open(encoding="utf-8-sig") as f:
        dz = {}
        for r in csv.DictReader(f):
            dz.setdefault(norm_title(r["제목"]), r["path"])

    rows = []
    for k, b in books.items():
        n = max(b["표본수"], 1)
        key = norm_title(k)
        rows.append({
            "책": k, "쪽수": b["쪽수"], "본문자": b["본문자"], "주자": b["주자"],
            "백화_천자당": round(b["백화"] / max(b["본문자"], 1) * 1000, 2),
            "등급": " ".join(f"{t}:{c}" for t, c in b["등급"].most_common()),
            "왕조": " ".join(f"{t}:{c}" for t, c in b["왕조"].most_common(3)),
            "저자": " / ".join(t for t, _ in b["저자"].most_common(3)),
            "분류": " / ".join(t for t, _ in b["분류"].most_common(5)),
            "Kanripo겹침": round(b["k"] / n, 3), "殆知阁겹침": round(b["d"] / n, 3), "OKHC겹침": round(b["o"] / n, 3),
            "중국겹침": round(b["kd"] / n, 3), "전체겹침": round(b["all"] / n, 3),
            "표본수": b["표본수"], "Kanripo제목": kr.get(key, ""), "殆知阁제목": dz.get(key, ""),
        })
    rows.sort(key=lambda r: -(r["본문자"] + r["주자"]))
    with a.out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader(); w.writerows(rows)
    tot = sum(r["본문자"] + r["주자"] for r in rows)
    new = sum((r["본문자"] + r["주자"]) for r in rows if r["전체겹침"] < 0.2)
    print(f"책 {len(rows):,}, {tot / 1e8:.2f}억 자. 셋 모두와 20% 미만 겹치는 책 {new / 1e8:.2f}억 자 → {a.out}")


if __name__ == "__main__":
    main()
