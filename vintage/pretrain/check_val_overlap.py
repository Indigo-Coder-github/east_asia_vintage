"""PT 실험용 임시 코퍼스에서 검증용 문서가 학습용과 얼마나 겹치는지 잰다.

검증용 토큰 배열의 13토큰 조각(글자 단위라 13글자)이 학습용 배열 어딘가에 그대로 있는지를
모든 조각에 대해 확인한다. 표본을 뽑지 않는다. `<eos>`를 걸치는 조각은 세지 않는다.

문서마다 「학습용에 있는 13글자 조각에 덮인 글자의 비율」을 낸다. 검증용 문서 목록은
`prepare_data.py`와 같은 방식으로 다시 만들어 토큰 배열과 길이를 맞춰 본다.
`train.py`가 val loss에 쓰는 앞쪽 `eval_blocks` × `block` 토큰 범위도 따로 센다.
덮인 글자가 이어진 구간의 길이로 짧은 인용과 통째로 다시 실은 글을 나눠 본다.

만드는 것:
    <data>/val_overlap.csv  검증용 문서 하나가 한 줄
    <data>/val_covered.npy  검증용 토큰마다 덮였는지 (bool, val.bin과 같은 길이)

실행 (레포 루트에서):
    python vintage/pretrain/check_val_overlap.py
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from prepare_data import EOS, allowed_kanripo_books, documents, is_val  # noqa: E402

K = 13
BASE = np.uint64(1_000_003)


def shingle_hashes(tokens: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """13토큰 조각의 64비트 해시와, 조각이 `<eos>`를 걸치지 않는지를 돌려준다.

    해시는 `vintage/corpus/survey_daizhige.py`와 같은 다항식 + 섞기 방식이고, 글자 대신 토큰 번호에 쓴다.
    """
    arr = tokens.astype(np.uint64)
    n = len(arr) - K + 1
    if n <= 0:
        return np.empty(0, dtype=np.uint64), np.empty(0, dtype=bool)
    h = np.zeros(n, dtype=np.uint64)
    with np.errstate(over="ignore"):
        for k in range(K):
            h = h * BASE + arr[k : k + n]
        h ^= h >> np.uint64(31)
        h *= np.uint64(0xBF58476D1CE4E5B9)
        h ^= h >> np.uint64(27)
    eos_before = np.concatenate([[0], np.cumsum(tokens == EOS)])
    clean = (eos_before[K : K + n] - eos_before[:n]) == 0
    return h, clean


def val_documents(args: argparse.Namespace) -> list[dict[str, object]]:
    """검증용 문서의 (출처, id, 책, 시작 위치, 길이)를 토큰 배열 순서대로 다시 만든다."""
    allowed = allowed_kanripo_books(args.books)
    docs: list[dict[str, object]] = []
    start = 0
    for source, doc_id, text in documents(args.kanripo, args.sillok, allowed):
        if not is_val(doc_id, args.val_ratio):
            continue
        book = doc_id.split("_")[0] if source == "kanripo" else ""
        docs.append({"source": source, "id": doc_id, "book": book, "start": start, "length": len(text)})
        start += len(text) + 1  # 문서 끝의 <eos>
    return docs


def run_lengths(val: np.ndarray, covered: np.ndarray, source_of: np.ndarray, args: argparse.Namespace) -> None:
    """덮인 글자가 이어진 구간의 길이로 나눠 본다. 짧으면 인용, 길면 글을 통째로 다시 실은 것에 가깝다.

    구간마다 보기 몇 개를 찍는다. `<eos>`는 덮이지 않으므로 구간은 문서를 넘지 않는다.
    """
    edges = np.diff(np.concatenate([[0], covered.astype(np.int8), [0]]))
    starts, ends = np.flatnonzero(edges == 1), np.flatnonzero(edges == -1)
    lengths = ends - starts
    vocab = json.loads((args.data / "vocab.json").read_text(encoding="utf-8"))
    inverse = {i: t for t, i in vocab.items()}
    rng = np.random.default_rng(0)
    total = lengths.sum()
    print("덮인 구간의 길이별 (구간 수 · 덮인 글자 몫 · 그중 실록 몫)")
    for lo, hi in [(13, 20), (20, 50), (50, 200), (200, 1000), (1000, 10**9)]:
        m = (lengths >= lo) & (lengths < hi)
        sillok = lengths[m & (source_of[starts] == "sillok")].sum()
        label = f"{lo}–{hi - 1}" if hi < 10**9 else f"{lo}+"
        print(f"  {label:>8}자: {int(m.sum()):>7,}개 · {lengths[m].sum() / total:5.1%} · 실록 {sillok / total:5.1%}")
        for i in rng.choice(np.flatnonzero(m), size=min(4, int(m.sum())), replace=False):
            s = int(starts[i])
            piece = "".join(inverse[int(t)] for t in val[s : s + min(int(lengths[i]), 40)])
            print(f"      [{int(lengths[i])}자] {piece}")


def main() -> int:
    """명령줄 진입점."""
    parser = argparse.ArgumentParser(description="임시 코퍼스의 검증용 ↔ 학습용 13글자 겹침")
    parser.add_argument("--data", type=Path, default=Path("data/vintage/interim/pt_test"))
    parser.add_argument("--kanripo", type=Path, default=Path("data/vintage/interim/kanripo_hanja.jsonl"))
    parser.add_argument("--sillok", type=Path, default=Path("data/vintage/interim/sillok_hanja.jsonl"))
    parser.add_argument("--books", type=Path, default=Path("data/vintage/kanripo_books.csv"))
    parser.add_argument("--val-ratio", type=float, default=0.005)
    parser.add_argument("--eval-tokens", type=int, default=2000 * 1024,
                        help="train.py가 val loss에 쓰는 앞쪽 토큰 수 (eval_blocks × block)")
    parser.add_argument("--chunk", type=int, default=16_000_000)
    args = parser.parse_args()

    started = time.time()
    val = np.fromfile(args.data / "val.bin", dtype=np.uint16)
    train = np.memmap(args.data / "train.bin", dtype=np.uint16, mode="r")
    docs = val_documents(args)
    expected = sum(int(d["length"]) + 1 for d in docs)
    if expected != len(val):
        raise SystemExit(f"검증용 문서 길이 합 {expected:,} ≠ val.bin {len(val):,}")
    print(f"검증용 문서 {len(docs):,}개 · {len(val):,} 토큰 (목록 일치) · {time.time() - started:.0f}초", flush=True)

    val_h, val_clean = shingle_hashes(val)
    uniq, inverse = np.unique(val_h[val_clean], return_inverse=True)
    found = np.zeros(len(uniq), dtype=bool)
    # 해시 아래 27비트로 거르는 표. 검증용 조각이 없는 칸이면 이진 탐색을 건너뛴다
    mask = np.uint64((1 << 27) - 1)
    bitmap = np.zeros(1 << 27, dtype=bool)
    bitmap[(uniq & mask).astype(np.intp)] = True
    for begin in range(0, len(train), args.chunk):
        part = np.asarray(train[begin : min(len(train), begin + args.chunk + K - 1)])
        h, clean = shingle_hashes(part)
        h = h[clean]
        h = h[bitmap[(h & mask).astype(np.intp)]]
        idx = np.searchsorted(uniq, h)
        idx[idx == len(uniq)] = 0
        hit = uniq[idx] == h
        found[idx[hit]] = True
    print(f"학습용 {len(train):,} 토큰 훑음 · {time.time() - started:.0f}초", flush=True)

    # 학습용에 있는 조각이 덮는 글자를 표시한다
    starts = np.flatnonzero(val_clean)[found[inverse]]
    diff = np.bincount(starts, minlength=len(val) + K) - np.bincount(starts + K, minlength=len(val) + K)
    covered = np.cumsum(diff[: len(val)]) > 0
    np.save(args.data / "val_covered.npy", covered)
    text = val != EOS

    rows = []
    for d in docs:
        s, n = int(d["start"]), int(d["length"])
        cov = int(covered[s : s + n].sum())
        in_eval = max(0, min(s + n, args.eval_tokens) - s)
        rows.append({**d, "covered": cov, "ratio": round(cov / n, 4) if n else 0.0, "in_eval": in_eval})
    out = args.data / "val_overlap.csv"
    with out.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

    def share(mask: np.ndarray) -> str:
        m = mask & text
        return f"{int((covered & m).sum()):,} / {int(m.sum()):,} 글자 ({(covered & m).sum() / max(1, m.sum()):.1%})"

    pos = np.arange(len(val))
    source_of = np.empty(len(val), dtype=object)
    for d in docs:
        source_of[int(d["start"]) : int(d["start"]) + int(d["length"]) + 1] = d["source"]
    print("학습용 13글자 조각에 덮인 검증용 글자")
    print(f"  전체          {share(np.ones(len(val), dtype=bool))}")
    for source in ("kanripo", "sillok"):
        print(f"  {source:<13} {share(source_of == source)}")
    print(f"  val loss 범위 {share(pos < args.eval_tokens)} (앞쪽 {args.eval_tokens:,} 토큰)")
    for source in ("kanripo", "sillok"):
        print(f"    그중 {source:<8} {share((pos < args.eval_tokens) & (source_of == source))}")

    print("문서별 덮인 비율 (문서 수 · 글자 수)")
    ratios = np.array([r["ratio"] for r in rows])
    lengths = np.array([r["length"] for r in rows])
    for lo, hi in [(0, 0.1), (0.1, 0.5), (0.5, 0.9), (0.9, 1.01)]:
        m = (ratios >= lo) & (ratios < hi)
        print(f"  {lo:.0%}–{min(hi, 1):.0%}: {int(m.sum()):,}개 · {int(lengths[m].sum()):,} 글자 ({lengths[m].sum() / lengths.sum():.1%})")
    run_lengths(val, covered, source_of, args)
    print(f"→ {out}, {args.data / 'val_covered.npy'} · {time.time() - started:.0f}초")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
