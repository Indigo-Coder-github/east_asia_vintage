"""한자 추출본을 글자 단위 토큰 배열로 바꾼다 (PT 실험용 임시 코퍼스).

아직 중복 제거 · 西學 스크럽 · 컷오프 트림을 하지 않은 추출본을 그대로 쓴다.
크기 비교 같은 실험에만 쓰고, 최종 모델은 정리된 코퍼스로 다시 만든다.

넣는 것:
    - Kanripo: 本文 구역만. 청대 · 일본 · 西學 · 시대가 잘못 붙은 책은 뺀다
    - 실록: 효종실록까지 (1661년까지 편찬이 끝난 것)
작은 주는 `(` `)` 토큰으로 남긴다. 문서(구역 · 기사) 끝에 `<eos>`를 붙인다.

만드는 것 (`--out` 폴더):
    train.bin, val.bin  uint16 토큰 배열
    vocab.json          글자 → 번호
    meta.json           수치 기록

실행 (레포 루트에서):
    python vintage/pretrain/prepare_data.py
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

import numpy as np

SPECIALS = ["<pad>", "<unk>", "<bos>", "<eos>", "(", ")"]
PAD, UNK, BOS, EOS = 0, 1, 2, 3
# 사고전서가 왕조를 잘못 붙인 책 (LOG 2026-12-11)
MISDATED = {"KR2k0009", "KR2d0009", "KR2d0010", "KR2o0020", "KR2o0021", "KR2o0022", "KR3a0046", "KR3a0108"}
SILLOK_LAST_KING = "qa"  # 효종실록


def allowed_kanripo_books(books_csv: Path) -> set[str]:
    """실험 코퍼스에 넣을 Kanripo 책 번호를 고른다."""
    allowed: set[str] = set()
    with books_csv.open(encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            if row["시대"] in ("청", "일본") or "서학" in row["주의"] or row["번호"] in MISDATED:
                continue
            allowed.add(row["번호"])
    return allowed


def documents(kanripo: Path, sillok: Path, allowed: set[str]) -> Iterator[tuple[str, str, str]]:
    """(출처, id, 본문)을 차례로 낸다."""
    with kanripo.open(encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["section"] == "本文" and r["book"] in allowed and r["text"]:
                yield "kanripo", r["id"], r["text"]
    with sillok.open(encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            if r["king_code"] <= SILLOK_LAST_KING and r["text"]:
                yield "sillok", r["id"], r["text"]


def is_val(doc_id: str, val_ratio: float) -> bool:
    """id의 해시로 검증용 문서를 고른다. 실행할 때마다 같은 결과가 나온다."""
    h = int.from_bytes(hashlib.md5(doc_id.encode()).digest()[:4], "little")
    return h < val_ratio * 2**32


def main() -> int:
    """명령줄 진입점."""
    parser = argparse.ArgumentParser(description="PT 실험용 글자 단위 토큰 배열 만들기")
    parser.add_argument("--kanripo", type=Path, default=Path("data/vintage/interim/kanripo_hanja.jsonl"))
    parser.add_argument("--sillok", type=Path, default=Path("data/vintage/interim/sillok_hanja.jsonl"))
    parser.add_argument("--books", type=Path, default=Path("data/vintage/kanripo_books.csv"))
    parser.add_argument("--out", type=Path, default=Path("data/vintage/interim/pt_test"))
    parser.add_argument("--min-count", type=int, default=20, help="이보다 적게 나온 글자는 <unk>")
    parser.add_argument("--val-ratio", type=float, default=0.005)
    args = parser.parse_args()

    allowed = allowed_kanripo_books(args.books)
    counts: Counter[str] = Counter()
    docs = 0
    for _, _, text in documents(args.kanripo, args.sillok, allowed):
        counts.update(text)
        docs += 1
    chars = [c for c, n in counts.most_common() if n >= args.min_count and c not in "()"]
    vocab = {tok: i for i, tok in enumerate(SPECIALS + chars)}
    if len(vocab) > 65535:
        raise RuntimeError("vocab이 uint16에 안 들어감")
    total = sum(counts.values())
    unk = sum(n for c, n in counts.items() if c not in vocab)
    print(f"문서 {docs:,} · 글자 {total:,} · 글자 종류 {len(counts):,} → vocab {len(vocab):,} · <unk> {unk:,} ({unk / total:.4%})")

    table = np.full(0x110000, UNK, dtype=np.uint16)
    for tok, i in vocab.items():
        if len(tok) == 1:
            table[ord(tok)] = i
    args.out.mkdir(parents=True, exist_ok=True)
    sizes = {"train": 0, "val": 0}
    by_source: Counter[str] = Counter()
    eos = np.array([EOS], dtype=np.uint16)
    with (args.out / "train.bin").open("wb") as train, (args.out / "val.bin").open("wb") as val:
        for source, doc_id, text in documents(args.kanripo, args.sillok, allowed):
            ids = table[np.frombuffer(text.encode("utf-32-le"), dtype=np.uint32)]
            split = "val" if is_val(doc_id, args.val_ratio) else "train"
            f = val if split == "val" else train
            f.write(ids.tobytes())
            f.write(eos.tobytes())
            sizes[split] += len(ids) + 1
            by_source[source] += len(ids)

    (args.out / "vocab.json").write_text(json.dumps(vocab, ensure_ascii=False), encoding="utf-8")
    meta = {
        "vocab_size": len(vocab), "specials": SPECIALS, "min_count": args.min_count,
        "documents": docs, "train_tokens": sizes["train"], "val_tokens": sizes["val"],
        "tokens_by_source": dict(by_source), "unk_ratio": unk / total,
        "kanripo_books": len(allowed), "sillok_last_king": SILLOK_LAST_KING,
        "note": "임시 코퍼스. 중복 제거 · 西學 스크럽 · 컷오프 트림 전",
    }
    (args.out / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"train {sizes['train']:,} · val {sizes['val']:,} 토큰 · 출처별 {dict(by_source)} → {args.out}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
