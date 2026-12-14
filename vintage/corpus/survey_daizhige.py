"""殆知阁(Daizhige) 전수 조사: 파일마다 분량 · 간체 비율 · 백화 지표 · 시대 표기 · Kanripo와 겹치는 비율을 잰다.

입력 (읽기만 한다)
- `data/vintage/raw/daizhige/`: GitHub `garychowcmu/daizhigev20`를 받은 것. 부문/분류/제목.txt
- `data/vintage/interim/kanripo_hanja.jsonl`, `data/vintage/kanripo_books.csv`

출력
- `data/vintage/daizhige_files.csv`: 파일 하나가 한 줄

겹침은 이렇게 잰다.
1. 양쪽 글자를 모두 간체로 맞춘다 (OpenCC t2s를 글자 단위로). 번체 → 간체는 거의 한 방향이라
   간체 → 번체보다 오류가 적다.
2. 한자만 남기고 13글자 조각(13-gram)의 해시를 만든다.
3. 해시를 64로 나눈 나머지가 0인 조각만 표본으로 쓴다. Kanripo 쪽 표본 집합에 Daizhige 쪽
   표본이 들어 있는 비율이 그 파일의 겹침 비율이다.

실행 (레포 루트에서):
    python vintage/corpus/survey_daizhige.py

필요한 패키지: numpy, opencc (`pip install opencc`)
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import opencc

HAN = re.compile(r"[〇㐀-䶿一-鿿豈-﫿\U00020000-\U000323af]")
K = 13
SAMPLE_MOD = 64
BAIHUA = "的了这這们們吗嗎呢么麼哪"
# 첫머리의 저자 줄: `明 某某 撰`. 사고전서본은 청대 저자를 `国朝`로 적는다.
DYNASTY = (
    r"上古|先秦|周|秦|西汉|东汉|後汉|后汉|汉|漢|三国|魏|蜀|吴|西晋|东晋|晋|晉|南朝|北朝|刘宋|"
    r"南齐|北齐|齐|梁|陈|陳|北魏|北周|隋|唐|五代|後唐|后唐|南唐|後周|后周|北宋|南宋|宋|辽|遼|金|元|明|清|淸|国朝|國朝"
)
AUTHOR_LINE = re.compile(
    rf"(?:^|\n)\s*[\[［(（【]?\s*({DYNASTY})\s*[\]］)）】]?\s*[一-鿿·]{{1,10}}\s*"
    r"(撰|著|着|编|編|辑|輯|注|註|集注|集解|述|纂|录|錄|选|選|校|订|訂|传|傳|笺|箋|疏)"
)
SIKU = re.compile(r"钦定四库全书|欽定四庫全書")

_t2s = opencc.OpenCC("t2s")
_s2t = opencc.OpenCC("s2t")


class CharMap(dict):
    """글자 하나씩 OpenCC로 바꾸고 결과를 기억하는 `str.translate`용 표."""

    def __init__(self, conv: opencc.OpenCC) -> None:
        super().__init__()
        self.conv = conv

    def __missing__(self, code: int) -> str:
        ch = chr(code)
        out = self.conv.convert(ch)
        value = out if len(out) == 1 else ch
        self[code] = value
        return value


T2S = CharMap(_t2s)
S2T = CharMap(_s2t)


def shingle_hashes(text: str) -> np.ndarray:
    """한자만 남은 글에서 13글자 조각의 64비트 해시를 만든다."""
    arr = np.frombuffer(text.encode("utf-32-le"), dtype=np.uint32).astype(np.uint64)
    n = len(arr) - K + 1
    if n <= 0:
        return np.empty(0, dtype=np.uint64)
    h = np.zeros(n, dtype=np.uint64)
    base = np.uint64(1_000_003)
    with np.errstate(over="ignore"):
        for k in range(K):
            h = h * base + arr[k : k + n]
        h ^= h >> np.uint64(31)
        h *= np.uint64(0xBF58476D1CE4E5B9)
        h ^= h >> np.uint64(27)
    return h


def sampled(h: np.ndarray) -> np.ndarray:
    """해시를 64로 나눈 나머지가 0인 조각만 고른다."""
    return h[h % np.uint64(SAMPLE_MOD) == 0]


def to_simplified_han(text: str) -> str:
    """한자만 남기고 간체로 맞춘다."""
    return "".join(HAN.findall(text)).translate(T2S)


def build_kanripo_sample(path: Path, out: Path) -> int:
    """Kanripo 전체(KR1–KR5, 모든 구역)의 조각 표본 집합을 만들어 저장한다."""
    parts: list[np.ndarray] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            text = json.loads(line)["text"].replace("(", "").replace(")", "")
            parts.append(sampled(shingle_hashes(text.translate(T2S))))
    uniq = np.unique(np.concatenate(parts))
    np.save(out, uniq)
    return len(uniq)


def kanripo_titles(path: Path) -> dict[str, tuple[str, str]]:
    """간체로 바꾼 Kanripo 제목 → (번호, 시대)."""
    titles: dict[str, tuple[str, str]] = {}
    with path.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            key = r["제목"].translate(T2S)
            titles.setdefault(key, (r["번호"], r["시대"]))
    return titles


_KSET: np.ndarray | None = None
_TITLES: dict[str, tuple[str, str]] = {}


def _init(sample_path: str, titles: dict[str, tuple[str, str]]) -> None:
    global _KSET, _TITLES
    _KSET = np.load(sample_path, mmap_mode="r")
    _TITLES = titles


def survey_file(args: tuple[str, str]) -> dict[str, object]:
    """파일 하나를 잰다."""
    root, rel = args
    raw = (Path(root) / rel).read_bytes()
    text = raw.decode("utf-8-sig", errors="replace")
    parts = Path(rel).parts
    han_chars = HAN.findall(text)
    n_han = len(han_chars)
    counts = Counter(han_chars)
    trad = sum(n for c, n in counts.items() if T2S[ord(c)] != c)
    simp = sum(n for c, n in counts.items() if S2T[ord(c)] != c)
    baihua = sum(text.count(c) for c in BAIHUA)
    head = text[:600]
    m = AUTHOR_LINE.search(SIKU.sub("", head))
    era = m.group(1) if m else ""
    if era in ("国朝", "國朝"):
        era = "国朝(청)"
    h = sampled(shingle_hashes("".join(han_chars).translate(T2S)))
    if len(h) >= 5 and _KSET is not None:
        idx = np.searchsorted(_KSET, h)
        idx[idx >= len(_KSET)] = 0
        overlap = float(np.mean(_KSET[idx] == h))
    else:
        overlap = float("nan")
    title = Path(rel).stem
    kr = _TITLES.get(title.translate(T2S), ("", ""))
    return {
        "path": rel.replace("\\", "/"),
        "部": parts[0] if len(parts) > 1 else "",
        "분류": "/".join(parts[1:-1]),
        "제목": title,
        "bytes": len(raw),
        "한자": n_han,
        "간체비율": round(simp / (simp + trad), 4) if simp + trad else "",
        "백화_천자당": round(baihua / n_han * 1000, 2) if n_han else "",
        "사고전서머리": int(bool(SIKU.search(head))),
        "로마자숫자": len(re.findall(r"[A-Za-z0-9]", text)),
        "저자줄_시대": era,
        "Kanripo겹침": round(overlap, 4) if overlap == overlap else "",
        "표본수": len(h),
        "Kanripo제목_번호": kr[0],
        "Kanripo제목_시대": kr[1],
    }


def main() -> None:
    """Kanripo 표본을 만들고 Daizhige 파일을 모두 잰다."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--daizhige", type=Path, default=Path("data/vintage/raw/daizhige"))
    p.add_argument("--kanripo", type=Path, default=Path("data/vintage/interim/kanripo_hanja.jsonl"))
    p.add_argument("--books", type=Path, default=Path("data/vintage/kanripo_books.csv"))
    p.add_argument("--sample", type=Path, default=Path("data/vintage/interim/kanripo_13gram_sample.npy"))
    p.add_argument("--out", type=Path, default=Path("data/vintage/daizhige_files.csv"))
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()

    if not a.sample.exists():
        n = build_kanripo_sample(a.kanripo, a.sample)
        print(f"Kanripo 조각 표본 {n:,}개 → {a.sample}")
    titles = kanripo_titles(a.books)
    files = sorted(str(f.relative_to(a.daizhige)) for f in a.daizhige.rglob("*.txt"))
    print(f"Daizhige txt {len(files):,}개")
    rows: list[dict[str, object]] = []
    with ProcessPoolExecutor(a.workers, initializer=_init, initargs=(str(a.sample), titles)) as ex:
        for i, row in enumerate(ex.map(survey_file, [(str(a.daizhige), f) for f in files], chunksize=16)):
            rows.append(row)
            if (i + 1) % 2000 == 0:
                print(f"  {i + 1:,}")
    with a.out.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(f"→ {a.out}")


if __name__ == "__main__":
    main()
