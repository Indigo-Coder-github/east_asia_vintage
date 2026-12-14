"""殆知阁 明實錄(간체)을 번체로 바꿨을 때 얼마나 틀리는지, 위키문헌 明實錄(번체)과 맞춰 잰다.

방법
1. 위키문헌 쪽: 쪽마다 위키 틀과 교감기 `【…】`를 빼고 한자만 남긴다.
2. 殆知阁 쪽: OpenCC `s2t`로 문장 단위(구두점이 남은 상태)로 바꾼 뒤 한자만 남긴다.
3. 위키문헌 쪽마다 13글자 조각이 처음 맞는 곳을 殆知阁 쪽에서 찾고, 그 근처를 difflib로 맞춘다.
4. 1:1로 어긋난 글자 쌍을 둘로 나눈다.
   - 변환 오류: 두 글자를 간체로 바꾸면 같다 (예: 雲/云). 간 → 번 변환이 글자를 잘못 고른 것
   - 판본 차이: 간체로 바꿔도 다르다. 두 본의 글이 원래 다른 것

위키문헌 본도 사람이 입력하거나 자동 변환한 것이라 정답은 아니다. 그래서 결과는 오류율의 어림이다.

실행 (레포 루트에서):
    python vintage/corpus/check_s2t_mingshilu.py
"""

from __future__ import annotations

import argparse
import difflib
import json
import re
from collections import Counter
from pathlib import Path

import opencc

HAN = re.compile(r"[〇㐀-䶿一-鿿豈-﫿\U00020000-\U000323af]")
WIKI_NOTE = re.compile(r"【[^【】]*】")
WIKI_TEMPLATE = re.compile(r"\{\{[^{}]*\}\}")
K = 13

s2t = opencc.OpenCC("s2t")
t2s = opencc.OpenCC("t2s")


def han_only(text: str) -> str:
    """한자만 남긴다."""
    return "".join(HAN.findall(text))


def load_wiki(path: Path) -> list[tuple[str, str]]:
    """위키문헌 쪽마다 (제목, 한자 본문). 목차 쪽은 뺀다."""
    pages = []
    for line in path.open(encoding="utf-8"):
        d = json.loads(line)
        if "/" not in d["title"]:
            continue
        text = WIKI_TEMPLATE.sub("", WIKI_NOTE.sub("", d["wikitext"]))
        text = re.sub(r"\[\[[^\]|]*\|?([^\]]*)\]\]", r"\1", text)
        h = han_only(text)
        if len(h) > 500:
            pages.append((d["title"], h))
    return pages


def main() -> None:
    """위키문헌 쪽마다 殆知阁 쪽과 맞춰 어긋난 글자를 센다."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--wiki", type=Path, default=Path("data/vintage/raw/wikisource/ming_shilu.jsonl"))
    p.add_argument("--daizhige", type=Path, nargs="+", required=True, help="殆知阁 明實錄 txt 파일들")
    p.add_argument("--window", type=int, default=3000, help="한 번에 맞출 글자 수")
    p.add_argument("--dump", type=Path, help="어긋난 글자 쌍 전체를 저장할 json")
    a = p.parse_args()

    dz = "".join(han_only(s2t.convert(f.read_text(encoding="utf-8-sig", errors="replace"))) for f in a.daizhige)
    index: dict[str, int] = {}
    for i in range(0, len(dz) - K, 7):
        index.setdefault(dz[i : i + K], i)
    print(f"殆知阁 쪽 {len(dz):,}자, 위키문헌 쪽 불러오는 중")

    pages = load_wiki(a.wiki)
    conv = Counter(); variant = Counter()
    n_equal = n_conv = n_var = n_unaligned = 0
    matched_pages = 0
    for title, w in pages:
        for start in range(0, len(w) - a.window, a.window):
            seg = w[start : start + a.window]
            # 위키문헌 구간의 앞 400자 안에서 殆知阁 색인에 있는 조각을 찾아 시작 위치를 어림한다
            pos = next((index[seg[j : j + K]] - j for j in range(0, 400) if seg[j : j + K] in index), None)
            if pos is None:
                n_unaligned += len(seg)
                continue
            ref = dz[max(0, pos - 500) : pos + a.window + 500]
            sm = difflib.SequenceMatcher(None, seg, ref, autojunk=False)
            blocks = sm.get_opcodes()
            first = next((b for b in blocks if b[0] == "equal"), None)
            if first is None:
                n_unaligned += len(seg)
                continue
            for tag, i1, i2, j1, j2 in blocks:
                if tag == "equal":
                    n_equal += i2 - i1
                elif tag == "replace" and i2 - i1 == j2 - j1:
                    for x, y in zip(seg[i1:i2], ref[j1:j2]):
                        if t2s.convert(x) == t2s.convert(y):
                            n_conv += 1; conv[f"{x}(위키)/{y}(변환)"] += 1
                        else:
                            n_var += 1; variant[f"{x}/{y}"] += 1
            matched_pages += 1
    total = n_equal + n_conv + n_var
    print(f"맞춘 구간 {matched_pages:,}개, 비교한 글자 {total:,} (못 맞춘 글자 {n_unaligned:,})")
    print(f"같음 {n_equal/total*100:.2f}% · 변환 오류 {n_conv/total*1000:.2f}‰ · 판본 차이 {n_var/total*1000:.2f}‰")
    print("변환 오류 상위:", ", ".join(f"{k} {v}" for k, v in conv.most_common(30)))
    print("판본 차이 상위:", ", ".join(f"{k} {v}" for k, v in variant.most_common(15)))
    if a.dump:
        a.dump.write_text(
            json.dumps({"compared": total, "conv": conv.most_common(), "variant": variant.most_common()}, ensure_ascii=False),
            encoding="utf-8",
        )


if __name__ == "__main__":
    main()
