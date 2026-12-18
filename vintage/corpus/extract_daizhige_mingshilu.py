"""殆知阁 간체 명실록을 문맥 변환기로 번체로 바꿔 한자만 뽑는다.

번체 원문은 中研院 「明實錄資料庫」뿐인데 대량으로 받는 조건을 확인하지 못했다 (LOG 2026-12-18).
그래서 위키문헌에 진짜 번체본이 없는 대는 殆知阁 간체본(`raw/daizhige/史藏/别史/明实录*.txt`)을
`s2t_context.py`의 문맥 변환기로 바꿔 쓴다 (DESIGN §8.1: 원문을 먼저 찾고, 못 찾으면 변환).

쓰는 대: 太祖 · 英宗(郕戾王 附錄 포함) · 憲宗 · 孝宗 · 武宗 · 世宗 · 穆宗 · 神宗 · 光宗 · 熹宗
쓰지 않는 파일 (`SKIP_FILES`)
- 太宗(成祖) · 宣宗 · 仁宗: 위키문헌 번체본을 쓴다
- 崇祯实录: 청나라 초에 따로 엮은 것으로 알려짐 (명 조정의 실록이 아님, 미확인)
- 闽海关系史料: 현대에 엮은 발췌 자료
위키문헌에 번체 쪽이 있는 권과 앞부분(序 · 進實錄表 등)은 위키문헌 쪽이 殆知阁 권의 절반 이상이면 뺀다 (世宗 卷1–4 등).
위키문헌의 太祖 · 孝宗 번체 쪽은 자동 변환본으로 보여 `extract_wikisource.py`에서 빼고 여기 것으로 대신한다.

殆知阁 본문은 中研院 校印本(紅格鈔本)과 같은 글이고, 구두점이 없다. 표시는 이렇게 다룬다.
- `(틀린 글자)[바른 글자]`: 바른 글자를 쓴다. 따로 쓴 `[글자]`는 채운 글자라 글자만 남긴다
- `(…)`: 빼라는 글자(衍文) · 주 · 부품 설명. 뺀다
- `（…）`: 교감 주(`（妃下疑脱公字）`) · 판본 표시(`（梁本）`). 뺀다
- `＜…＞`: 사전에 없는 글자를 부품으로 적은 것. 뺀다 (Kanripo 추출과 같다)
- 사용자 정의 영역 글자(U+E000–F8FF), `□` · `■`(빠진 글자): 뺀다
- `○` · `△`: 기사 구분. 뺀다
- 교감기 줄(`据广本补用嘉本…校`, `卷八十至八十三钫本缺`)과 본문에 끼운 교감 주(`广本作桢`, `嘉本无于字`, `以上六字据嘉本补`): 뺀다.
  주 앞에 표제 글자를 되풀이한 것(`鋐鋐抱本作鈜`)은 하나만 남긴다
- 권 머리 줄(`大明世宗肃皇帝实录卷之一`, `…卷之二终`)과 앞부분 구역 이름(序 · 进实录表 · 修纂凡例 · 修纂官): 레코드를 나누는 데만 쓰고 뺀다
- 권 번호 없는 제목 줄(`大明穆宗庄皇帝实录`, `敕修`)도 뺀다
- 한 대 안에서 똑같은 기사(한자 15자 이상)가 다시 나오거나 바로 앞 기사와 같으면 뺀다. 짧은 기사는 두 번 들어간 덩어리 안에 있을 때만 뺀다 (`entries_of`).
  殆知阁 파일에는 같은 권들이 두 번씩 들어간 곳이 있다 (世宗 卷212–225 · 501 · 530 근처, 光宗 전체, 英宗 卷343–350, 神宗 卷304–313, 孝宗 卷1 · 224)

변환기는 위키문헌 명실록 번체 쪽(`wikisource_hanja.jsonl`, `conversion`이 빈 것)으로 배운다.
자동 변환본으로 보이는 太祖 · 孝宗 쪽을 빼고 배우면 殆知阁 세 대에서 뜻바뀜이 만 자당 1.5–2.0 준다 (LOG 2026-12-18).

출력
- `data/vintage/interim/daizhige_mingshilu_hanja.jsonl`: 권(또는 앞부분 구역) 하나가 한 줄. `text`는 한자만
  - `id`(`dzg_mingshilu_<대>_<권>`) · `source`(daizhige) · `via` · `file` · `country`(shared) · `book`(明實錄) · `book_key`
  - `reign` · `title`(`世宗實錄/卷005`) · `year`(그 실록이 완성된 해) · `year_basis` · `section`(本文 · 卷首) · `conversion` · `text`
- `data/vintage/daizhige_mingshilu_volumes.csv`: 권 하나가 한 줄. 남겼는지, 뺀 까닭, 글자 수, 뺀 것의 수, OpenCC와 다르게 고른 글자 수

실행 (레포 루트에서, `extract_wikisource.py`를 먼저 돌린다):
    python vintage/corpus/extract_daizhige_mingshilu.py
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from s2t_context import REIGN, S2T, T2S, ContextS2T, han_only, kanripo_freq

# 殆知阁 파일의 대 이름 → (번체 이름, 그 실록이 완성된 해, 근거)
REIGNS: dict[str, tuple[str, int, str]] = {
    "太祖": ("太祖", 1418, "進實錄表 永樂十六年 (殆知阁 파일)"),
    "英宗": ("英宗", 1467, "成化三年 완성으로 알려짐 (미확인)"),
    "宪宗": ("憲宗", 1491, "弘治四年 완성으로 알려짐 (미확인)"),
    "孝宗": ("孝宗", 1509, "正德四年 완성으로 알려짐 (미확인)"),
    "武宗": ("武宗", 1525, "進實錄表 嘉靖四年 (殆知阁 파일)"),
    "世宗": ("世宗", 1577, "進實錄表 萬曆五年 (殆知阁 파일)"),
    "穆宗": ("穆宗", 1574, "進實錄表 萬曆二年 (殆知阁 파일)"),
    "神宗": ("神宗", 1630, "崇禎三年 완성으로 알려짐 (미확인)"),
    "光宗": ("光宗", 1623, "進實錄表 天啓三年 (殆知阁 파일)"),
    "熹宗": ("熹宗", 1644, "명나라 때 편찬, 崇禎 연간으로 알려짐 (해는 미확인)"),
}
SKIP_FILES = {
    "太宗": "위키문헌 번체본(成祖)을 쓴다",
    "宣宗": "위키문헌 번체본을 쓴다",
    "仁宗": "위키문헌 번체본을 쓴다",
    "崇祯": "청나라 초에 따로 엮은 것으로 알려짐 (미확인)",
    "闽海关系史料": "현대에 엮은 발췌 자료",
}
CONVERSION = "간→번 문맥 변환 (s2t_context.py, 위키문헌 명실록 번체 쪽으로 배움)"
VIA = "github.com/garychowcmu/daizhigev20 (커밋 4a6d6f2)"

CORRECTION = re.compile(r"\(([^()\[\]\n]*)\)\[([^\[\]\n]*)\]")
RARE = re.compile(r"＜[^＜＞\n]*＞")
FW_NOTE = re.compile(r"（[^（）\n]*）")
HW_PAREN = re.compile(r"\([^()\n]*\)")
SUPPLIED = re.compile(r"\[([^\[\]\n]*)\]")
LACUNA = re.compile(r"[□■]")
PUA = re.compile(r"[\ue000-\uf8ff]")

EDITION = "广|抱|阁|嘉|礼|梁|钫|晨|库|红"  # 校勘記의 판본 약칭 (各本 · 三本 · 中本은 본문에도 흔해 넣지 않는다)
NOTE_LINE = re.compile(
    r"^(?:自[^○△]{1,24}?)?据[^○△]{0,40}?(?:本|条|集|录|注)[^○△]{0,24}[补校改]$"  # 据广本补用嘉本…校
    r"|^[^○△]{0,40}(?:本缺|未校)$"  # 卷八十至八十三钫本缺 · 自本卷起…未校
    r"|^此卷[^○△]{0,60}[补校]$"  # 此卷馆本及抱本俱误钞…之文兹据广本补钞据天一阁本校
    r"|^卷终$"
)
NUM = "〇零一二三四五六七八九十百佰千廿卅"
ED = rf"(?:(?:{EDITION})本|天一阁本|解集)"
INLINE_NOTE = re.compile(
    rf"(?:以上[{NUM}]+字|[^○△\s]{{1,2}}[{NUM}]+字|[^○△\s]字|本页|[^○△\s]下[{NUM}]+字)据{ED}+(?:补|增入)"  # 以上六字据嘉本补 · 读字据广本补
    rf"|{ED}+(?:作|无|有|脱|误)[^○△\s]{{1,6}}?字(?:是也)?"  # 嘉本无于字 · 解集无以上四十七字
    rf"|{ED}+作[^○△\s](?:是也)?"  # 广本作桢 · 广本抱本作律
    r"|据[^○△\s]{1,24}?条补$"  # 据进实录表及实录嘉靖四年六月丙午条补
)
NOTE_HEADWORD = re.compile(rf"([^○△\s])\1(?=(?:(?:{EDITION})本)+(?:作|无|有|脱|误))")  # 표제 글자를 되풀이한 주 (鋐鋐抱本作鈜)
HEADWORD_SUPPLY = re.compile(rf"([^○△\s]{{1,4}})\1据{ED}+补")  # 표제어를 되풀이하고 채운 판본을 적은 주 (郡主郡主据广本抱本补)
TITLE_LINE = re.compile(r"^(?:敕修|[^○△]{0,24}(?:宗|皇帝)[^○△]{0,8}(?:实|寔)录)$")  # 권 번호 없는 제목 줄
VOL_HEAD = re.compile(rf"^[^○△]{{0,40}}?卷(?:之|第)?([{NUM}]+)(终|終)?$")
FRONT_HEAD = re.compile(r"^(?:[一二三四五六七八九十]+、\s*)?(?:[^○△]{0,16}实录)?(序|进实录表|修纂凡例|纂修凡例|修纂官|附[^○△]{1,16}进实录表)$")
DIGITS = {c: i for i, c in enumerate("〇一二三四五六七八九")} | {"零": 0}
UNITS = {"十": 10, "百": 100, "佰": 100, "千": 1000, "廿": 20, "卅": 30}
DUP_MIN = 15  # 이 길이 이상인 기사는 한 대 안에서 다시 나오면 뺀다


def cn_number(s: str) -> int:
    """한자 숫자(一百十二 · 二佰二 · 卅六)를 정수로."""
    total, cur = 0, 0
    for c in s:
        if c in DIGITS:
            cur = DIGITS[c]
        elif c in ("廿", "卅"):
            total += UNITS[c]
            cur = 0
        else:
            total += (cur or 1) * UNITS[c]
            cur = 0
    return total + cur


@dataclass
class Segment:
    """레코드 하나가 될 구역 (권 하나 또는 앞부분의 序 · 表 등)."""

    key: str  # 권 번호를 세 자리로(`005`) 또는 앞부분 이름(`序`)
    front: bool
    lines: list[str] = field(default_factory=list)
    repeat: int = 0  # 같은 key가 앞에 이미 있었으면 1, 2, …


@dataclass
class Stats:
    """대 하나에서 바꾸거나 뺀 것의 수."""

    corrections: int = 0
    supplied: int = 0
    paren_dropped: int = 0
    rare_dropped: int = 0
    lacunae: int = 0
    note_lines: int = 0
    inline_notes: int = 0
    heads: int = 0


def clean_markup(raw: str, st: Stats) -> str:
    """교정 · 채움 · 주 · 희귀자 표시를 정리한다."""
    def fix(m: re.Match) -> str:
        st.corrections += 1
        return m.group(2).replace("（", "").replace("）", "")

    def supply(m: re.Match) -> str:
        st.supplied += 1
        return m.group(1)

    t = CORRECTION.sub(fix, raw)
    t, n = RARE.subn("", t)
    st.rare_dropped += n
    t, n = FW_NOTE.subn("", t)
    st.paren_dropped += n
    t, n = HW_PAREN.subn("", t)
    st.paren_dropped += n
    t = SUPPLIED.sub(supply, t)
    st.rare_dropped += len(PUA.findall(t))
    st.lacunae += len(LACUNA.findall(t))
    return PUA.sub("", LACUNA.sub("", t))


def split_segments(text: str, st: Stats) -> list[Segment]:
    """줄을 권 · 앞부분 구역으로 나눈다. 권 머리 · 구역 이름 · 교감기 줄은 버린다."""
    segs = [Segment("卷首", True)]
    seen: Counter = Counter({"卷首": 1})
    cur_vol: int | None = None

    def start(key: str, front: bool) -> None:
        segs.append(Segment(key, front, repeat=seen[key]))
        seen[key] += 1

    for raw_line in text.split("\n"):
        line = re.sub(r"[\s\u3000]+", "", raw_line)
        if not line:
            continue
        if NOTE_LINE.match(line):
            st.note_lines += 1
            continue
        if len(line) <= 50 and not line.startswith(("○", "△")):
            if TITLE_LINE.match(line):
                st.heads += 1
                continue
            m = FRONT_HEAD.match(line)
            if m:
                name = "修纂凡例" if m.group(1) == "纂修凡例" else m.group(1)
                start(name, True)
                st.heads += 1
                continue
            m = VOL_HEAD.match(line)
            if m and (line.startswith("卷") or re.search(r"实|寔|录|皇帝|宗", line)):
                st.heads += 1
                if "附" in line or m.group(2):  # 郕戾王 附錄의 권 머리와 권 끝 표시는 나누지 않는다
                    continue
                n = cn_number(m.group(1))
                if n and n != cur_vol:
                    cur_vol = n
                    start(f"{n:03d}", False)
                continue
        line, n1 = HEADWORD_SUPPLY.subn(r"\1", line)
        line, n = INLINE_NOTE.subn("", NOTE_HEADWORD.sub(r"\1", line))
        st.inline_notes += n + n1
        segs[-1].lines.append(line)
    return [s for s in segs if s.lines]


def entries_of(lines: list[str], seen: set[str], st_dup: Counter) -> list[str]:
    """기사로 나눠 한자만 남기고, 한 대 안에서 겹친 기사를 뺀다.

    - 긴 기사(`DUP_MIN`자 이상): 앞에 나온 적이 있으면 뺀다
    - 짧은 기사(날짜 · 간지 등): 앞에 나온 적이 있고, 앞뒤로 가장 가까운 긴 기사가 모두 빠졌으면 뺀다.
      두 번 들어간 덩어리 속의 짧은 기사만 빼고, 원래 글에서 되풀이되는 짧은 기사(`上視朝` 등)는 남긴다
    - 바로 앞에 남긴 기사와 같으면 뺀다
    """
    pieces = [h for h in (han_only(p) for p in re.split(r"[○△]|\n", "\n".join(lines))) if h]
    before = []
    for h in pieces:
        before.append(h in seen)
        seen.add(h)
    n = len(pieces)
    dup = [len(h) >= DUP_MIN and b for h, b in zip(pieces, before)]
    prev_long: list[bool | None] = [None] * n
    next_long: list[bool | None] = [None] * n
    last: bool | None = None
    for i in range(n):
        prev_long[i] = last
        if len(pieces[i]) >= DUP_MIN:
            last = dup[i]
    last = None
    for i in range(n - 1, -1, -1):
        next_long[i] = last
        if len(pieces[i]) >= DUP_MIN:
            last = dup[i]
    out: list[str] = []
    for i, h in enumerate(pieces):
        if len(h) < DUP_MIN and before[i] and prev_long[i] is not False and next_long[i] is not False \
                and (prev_long[i] or next_long[i]):
            dup[i] = True
        if dup[i] or (out and h == out[-1]):
            st_dup["dup"] += len(h)
            continue
        out.append(h)
    return out


def wiki_coverage(path: Path) -> dict[tuple[str, str], int]:
    """위키문헌 명실록 번체 쪽이 덮는 (대, 권 또는 앞부분 이름)과 그 한자 수."""
    cov: Counter = Counter()
    for line in path.open(encoding="utf-8"):
        r = json.loads(line)
        if r["book"] != "明實錄" or r.get("conversion"):
            continue
        m = REIGN.search(r["title"])
        if not m:
            continue
        last = r["title"].rsplit("/", 1)[-1]
        v = re.search(rf"卷(?:之)?(\d+|[{NUM}]+)", last)
        if v:
            key = f"{int(v.group(1)) if v.group(1).isdigit() else cn_number(v.group(1)):03d}"
        else:
            key = T2S.convert(last).replace("纂修凡例", "修纂凡例")
        cov[(m.group(0), key)] += len(han_only(r["text"]))
    return dict(cov)



def main() -> None:
    """대마다 읽어 정리하고 변환한다."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--daizhige", type=Path, default=Path("data/vintage/raw/daizhige/史藏/别史"))
    p.add_argument("--hanja", type=Path, default=Path("data/vintage/interim/wikisource_hanja.jsonl"), help="변환기를 배울 위키문헌 추출본")
    p.add_argument("--kanripo", type=Path, default=Path("data/vintage/interim/kanripo_hanja.jsonl"), help="번체 글자 빈도")
    p.add_argument("--kanripo-chars", type=int, default=30_000_000)
    p.add_argument("--out", type=Path, default=Path("data/vintage/interim/daizhige_mingshilu_hanja.jsonl"))
    p.add_argument("--volumes-csv", type=Path, default=Path("data/vintage/daizhige_mingshilu_volumes.csv"))
    p.add_argument("--min-han", type=int, default=50, help="한자가 이보다 적은 구역은 뺀다")
    a = p.parse_args()

    train = []
    for line in a.hanja.open(encoding="utf-8"):
        r = json.loads(line)
        if r["book"] == "明實錄" and not r.get("conversion"):
            if re.search(r"^大明太祖高皇帝實錄/|^明實錄/大明孝宗敬皇帝實錄/卷", r["title"]):
                sys.exit("위키문헌 추출본에 太祖 · 孝宗 자동 변환본이 남아 있다. extract_wikisource.py를 먼저 다시 돌린다")
            train.append(han_only(r["text"]))
    print(f"변환기 학습: 위키문헌 명실록 번체 {len(train)}쪽 {sum(map(len, train)):,}자")
    model = ContextS2T(kanripo_freq(a.kanripo, a.kanripo_chars)).add(train)
    cov = wiki_coverage(a.hanja)

    rows: list[dict] = []
    a.out.parent.mkdir(parents=True, exist_ok=True)
    totals: Counter = Counter()
    with a.out.open("w", encoding="utf-8") as f:
        for path in sorted(a.daizhige.glob("明实录*.txt")):
            name = path.stem.removeprefix("明实录").removesuffix("实录")
            if name in SKIP_FILES:
                rows.append({"대": name, "구역": "(파일 전체)", "상태": "뺌", "이유": SKIP_FILES[name],
                             "원문한자": len(han_only(path.read_text(encoding="utf-8-sig")))})
                continue
            reign, year, basis = REIGNS[name]
            st = Stats()
            text = clean_markup(path.read_text(encoding="utf-8-sig", errors="replace"), st)
            segs = split_segments(text, st)
            seen: set[str] = set()
            kept_chars = 0
            for seg in segs:
                dup: Counter = Counter()
                raw_han = sum(len(han_only(x)) for x in seg.lines)
                ents = entries_of(seg.lines, seen, dup)
                s = "".join(ents)
                key_label = seg.key + (f"_{seg.repeat + 1}" if seg.repeat else "")
                wiki_n = cov.get((reign, seg.key), 0)
                row = {"대": reign, "구역": key_label, "원문한자": raw_han, "한자": len(s), "뺀_겹친기사": dup["dup"],
                       "위키문헌_번체": wiki_n}
                if wiki_n and wiki_n >= 0.5 * max(len(s), 1):
                    row.update(상태="뺌", 이유="위키문헌 번체본이 있음")
                elif len(s) < a.min_han:
                    row.update(상태="뺌", 이유=f"한자 {a.min_han}자 미만")
                else:
                    o = S2T.convert(s)
                    out = model.convert(s, o)
                    row.update(상태="남김", 이유="", OpenCC와_다름=sum(1 for x, y in zip(o, out) if x != y))
                    title = f"{reign}實錄/" + (f"卷{seg.key}" if not seg.front else S2T.convert(seg.key))
                    rec = {"id": f"dzg_mingshilu_{reign}_{key_label}", "source": "daizhige", "via": VIA,
                           "file": f"史藏/别史/{path.name}", "country": "shared", "book": "明實錄", "book_key": "ming_shilu",
                           "reign": reign, "title": title, "year": year, "year_basis": basis,
                           "section": "卷首" if seg.front else "本文", "conversion": CONVERSION, "text": out}
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                    kept_chars += len(out)
                    totals["OpenCC와_다름"] += row["OpenCC와_다름"]
                rows.append(row)
            totals["한자"] += kept_chars
            print(f"{reign}: 구역 {len(segs)} · 남긴 한자 {kept_chars:,} · 교정 {st.corrections} · 채움 {st.supplied} · "
                  f"괄호 주 {st.paren_dropped} · 희귀자 {st.rare_dropped} · 빠진 글자 {st.lacunae} · "
                  f"교감기 줄 {st.note_lines} · 본문 속 교감 주 {st.inline_notes} · 머리 줄 {st.heads}")

    fields = ["대", "구역", "상태", "이유", "원문한자", "한자", "뺀_겹친기사", "위키문헌_번체", "OpenCC와_다름"]
    with a.volumes_csv.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        w.writerows(rows)
    print(f"합계: 한자 {totals['한자']:,} → {a.out} · OpenCC와 다르게 고른 글자 {totals['OpenCC와_다름']:,}")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
