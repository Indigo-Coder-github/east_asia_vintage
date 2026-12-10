"""조선왕조실록 원문에서 한자만 뽑는다.

입력 `data/parsed/sillok/articles.jsonl`은 읽기만 하고, 결과는
`data/vintage/interim/sillok_hanja.jsonl`에 기사 한 건을 한 줄로 쓴다.

한자가 아닌 글자를 그냥 지우면 안 되는 곳이 있어 아래 순서로 처리한다.

1. `&#x2567F;` 꼴로 적힌 희귀 한자를 글자로 바꾸고, 호환용 한자를 표준 글자로 통일한다.
2. 기사 앞의 날짜 머리표(`○丙申/`)를 뺀다. 날짜는 `date` 필드에 남는다.
3. 교정 표시 `(틀린 글자) 〔고친 글자〕`는 고친 글자만 남긴다.
4. 혼자 있는 `( )`는 잘못 들어간 글자이므로 뺀다.
   단, 광해군일기 중초본(`oa`)의 `( )`는 초고에서 지우려던 원문이라 남긴다.
5. 한글이나 깨진 글자(사용자 정의 영역)가 섞인 구절을 통째로 뺀다.
   현대 편집자의 설명(`이 기사는 정초본에 …`)과 국한문 혼용문이 여기서 걸러진다.
6. 남은 것에서 한자만 모은다. 구두점은 현대에 붙인 것이라 남기지 않는다.

실행 (레포 루트에서):
    python vintage/corpus/extract_sillok.py
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import Counter
from pathlib import Path

HAN = re.compile(r"[〇㐀-䶿一-鿿豈-﫿\U00020000-\U000323af]+")
ENTITY = re.compile(r"&#x([0-9A-Fa-f]+);")
# ▲(毛/乙): 글자가 없어 부품으로 적은 한자. 부품을 글자로 세지 않도록 표시만 남긴다.
COMPOSED = re.compile(r"▲\([^()]*\)")
# 날짜 머리표: 간지(또는 판독 불가 □)가 든 짧은 앞부분. 예: `○丙申/`, `○朔壬子/`, `○丙(居) 〔辰〕 /`
HEADER = re.compile(r"^(?=[^/]*[甲乙丙丁戊己庚辛壬癸子丑寅卯辰巳午未申酉戌亥□])[^/]{0,14}/")
# 본문 중간에 낀 날짜 머리표. 예: `己酉/`
INNER_HEADER = re.compile(r"[甲乙丙丁戊己庚辛壬癸][子丑寅卯辰巳午未申酉戌亥]/")
CORRECTION = re.compile(r"\(([^()]*)\)\s*[〔\[［]([^〔〕\[\]［］]*)[〕\]］]")
PAREN = re.compile(r"\([^()]*\)")
SEGMENT = re.compile(r"[^。.?!;○◎⊙【】\"\n]+")
# 한글 자모·음절과 사용자 정의 영역. 가운뎃점으로 쓰인 ㆍ(U+318D)는 뺀다.
NOT_HANJA_TEXT = re.compile(r"[ᄀ-ᇿ〮〯ㄱ-ㆌㆎꥠ-꥿가-퟿-]")
DRAFT_KING = "oa"  # 광해군일기 중초본


def count_han(text: str) -> int:
    """한자 수를 센다."""
    return sum(len(m) for m in HAN.findall(text))


def is_correction(wrong: str, right: str) -> bool:
    """`(wrong) 〔right〕`가 교정 표시인지, 우연히 붙어 있는 두 괄호인지 가린다."""
    n_wrong, n_right = count_han(wrong), count_han(right)
    return n_right > 0 and n_wrong <= 2 * n_right + 2


def extract_hanja(raw: str, king_code: str) -> tuple[str, Counter[str]]:
    """원문에서 한자만 뽑는다. (본문, 단계마다 빠진 한자 수)를 돌려준다."""
    dropped: Counter[str] = Counter()
    text = ENTITY.sub(lambda m: chr(int(m[1], 16)), raw)
    text = unicodedata.normalize("NFC", text)
    total = remaining = count_han(text)
    dropped["입력"] = total

    def step(name: str, new_text: str) -> str:
        nonlocal remaining
        now = count_han(new_text)
        dropped[name] += remaining - now
        remaining = now
        return new_text

    text = step("부품으로 적은 글자", COMPOSED.sub("", text))
    text = step("날짜 머리표", INNER_HEADER.sub("", HEADER.sub("", text)))
    text = step(
        "교정 전 글자",
        CORRECTION.sub(lambda m: m[2] if is_correction(m[1], m[2]) else m[0], text),
    )
    if king_code != DRAFT_KING:
        while PAREN.search(text):
            text = PAREN.sub("", text)
        text = step("잘못 들어간 글자", text)
    segments = [s for s in SEGMENT.findall(text) if not NOT_HANJA_TEXT.search(s)]
    text = step("한글·깨진 글자가 섞인 구절", "○".join(segments))
    return "".join(HAN.findall(text)), dropped


def make_record(article: dict[str, object], text: str) -> dict[str, object]:
    """출력 레코드를 만든다. 날짜는 음력이고 `year`만 서력이다."""
    raw_date = str(article["date_western"])  # 예: 1392-12-04L1 (L1 = 윤달)
    date, _, leap = raw_date.partition("L")
    return {
        "id": article["article_id"],
        "source": "sillok",
        "country": "joseon",
        "king_code": article["king_code"],
        "subset": article["subset"],
        "year": int(date[:4]) if date else None,
        "date": date,
        "leap_month": leap == "1",
        "historian": "史臣曰" in str(article["original"]),
        "text": text,
    }


def main() -> int:
    """명령줄 진입점."""
    parser = argparse.ArgumentParser(description="조선왕조실록 원문에서 한자만 뽑기")
    parser.add_argument("--input", type=Path, default=Path("data/parsed/sillok/articles.jsonl"))
    parser.add_argument("--output", type=Path, default=Path("data/vintage/interim/sillok_hanja.jsonl"))
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    part = args.output.with_suffix(".jsonl.part")
    dropped: Counter[str] = Counter()
    chars: Counter[str] = Counter()
    n_in = n_out = 0
    with args.input.open(encoding="utf-8") as fin, part.open("w", encoding="utf-8", newline="\n") as fout:
        for line in fin:
            article = json.loads(line)
            n_in += 1
            text, stats = extract_hanja(article["original"], article["king_code"])
            dropped.update(stats)
            if not text:
                continue
            n_out += 1
            chars.update(text)
            fout.write(json.dumps(make_record(article, text), ensure_ascii=False) + "\n")
    part.replace(args.output)

    total_in, total_out = dropped.pop("입력"), sum(chars.values())
    print(f"기사 {n_in:,} → {n_out:,}건 (한자가 안 남은 기사 {n_in - n_out:,}건 제외)")
    print(f"한자 {total_in:,} → {total_out:,}자, 글자 종류 {len(chars):,}")
    for name, n in dropped.items():
        print(f"  뺌 · {name}: {n:,}자")
    print(f"→ {args.output} ({args.output.stat().st_size / 1e6:.0f}MB)")
    if total_in - sum(dropped.values()) != total_out:
        print("오류: 뺀 글자 수의 합이 맞지 않습니다.")
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
