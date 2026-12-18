"""위키문헌에서 받은 명말 역사서(`download_wikisource.py`)의 한자를 뽑는다.

`text`에는 한자와 작은 주의 괄호 `(` `)`만 남긴다 (Kanripo · OpenGuji 추출본과 같다).

쪽을 통째로 빼는 것 (`DROP_PAGES` · `REPLACED_PAGES`와 간체 판정)
- 간체로 입력된 명실록 쪽: 쪽 글자의 간체 비율(간체 / (간체 + 번체))이 `--simplified` 이상. 번체 쪽은 0.01–0.09다.
  이 대들은 殆知阁 간체본을 통째로 변환해 쓴다 (`extract_daizhige_mingshilu.py`)
- 번체로 올라왔지만 자동 변환본으로 보이는 명실록 쪽: 太祖 · 孝宗 (于가 거의 없고 皇後 · 太後가 있음, LOG 2026-12-18).
  같은 이유로 殆知阁 변환본으로 대신한다
- 후대에 붙은 발문: 續幸存錄/附記 (吳三桂가 죽은 뒤의 일)
- 두 벌 올라온 글: 明實錄의 仁宗實錄(세 벌 중 `大明仁宗昭皇帝實錄/卷001–010`만 쓴다), 先撥志始/卷上(`/01`과 같은 글)
- 목차 · 틀뿐인 쪽: 남은 한자가 `--min-han`(50)자 미만

쪽 안에서 빼는 것
- 위키 틀: 머리말 · 이동 단추 · 목차 · 분류 · 품질 표시 (`header` · `Novel` · `footer` 등)
- 목차 줄: 하위 쪽으로 가는 링크가 든 목록 줄. 하위 쪽을 거느린 책 머리 쪽에서는 목록 줄을 모두 뺀다
- 후대에 붙은 발문 구역 (`DROP_SECTIONS`): 鹿樵紀聞 · 崇禎遺錄의 跋, 東南紀事의 현대 편집자 序와 광서 연간 徐榦 跋
- 현대 편집자의 것
  - 각주 `<ref>`, 교감기 `【…：…】`, ctext본 명실록의 본문에 끼운 교감기 (`率由茲道率由茲道:廣本茲作斯。` 꼴)
    - 구두점 없는 ctext본(成祖 · 宣宗)은 `:` 없이 끼운 주(`陳璉陳璉事迹見…。`)와 쪽수 참조(`按本卷第二頁後六行`)도 지운다
  - 작은 주 중 `按`으로 시작하는 것, `據…補` · `原本…` · `疑衍` · `某字衍` · `…闕` 꼴. 명실록에서는 판본 이름(廣本 · 抱本 등)이 든 것도
  - `〔…〕` · `［…］` 중 闕 · 缺 · 佚이 든 것 (`〔傳闕〕` 등). 나머지 `〔字〕`(편집자가 채운 글자)는 괄호만 뗀다
  - `{{參|원문|설명}}` · `{{另|원문|다른 본}}`은 원문만, `{{校|원문|고친 글자}}`는 고친 글자만 남긴다
  - `{{!|글자|부품 설명}}`은 글자만 남기고, 글자 없이 부품으로만 적은 `{{?|…}}`와 본문의 부품 설명(⿰金粤 등)은 뺀다
- 외부 주소, ctext본의 쪽 머리 (`史／編年／…(P.1263)`)

간체로 올라온 명실록 밖의 쪽(崇禎長編 · 續幸存錄 각 1쪽)은 번체 원문을 구하지 못해 문맥 변환기(`s2t_context.py`)로 바꿔 넣는다.
변환기는 이 실행에서 남긴 명실록 번체 쪽으로 배운다 (DESIGN §8.1: 원문을 먼저 찾고, 못 찾으면 변환).

작은 주: `{{*|…}}` · `<small>` · `<sub>` · 본문의 `（…）`를 모두 `( )`로 맞춘다. `原注：`라는 머리는 뗀다.
작게 쓴 `臣`(`{{*|臣}}` · `<small>臣</small>`)은 주가 아니라 본문으로 둔다.
쪽 안에서 똑같은 줄(20자 이상)이 다시 나오면 뺀다.
ctext본 명실록은 날짜마다 기사를 다시 싣고 쪽이 바뀌는 곳에서 기사 중간에 줄을 바꾸므로, 줄을 이은 뒤 `○` · `△` 기사 단위로 겹친 것을 뺀다.

출력
- `data/vintage/interim/wikisource_hanja.jsonl`: 쪽 하나가 한 줄
  - `id`(`ws_<pageid>`) · `source`(wikisource) · `via` · `country`(shared) · `book` · `book_key` · `title`(쪽 제목) · `author`
  - `year`(`sources.json`의 완성 연도, 확인 전) · `year_basis` · `section`(本文) · `revid` · `timestamp` · `text`
  - `conversion`: 빈 값이면 올라온 글 그대로. 문맥 변환한 쪽과, 책 전체가 자동 변환된 흔적이 있는 책(`AUTO_CONVERTED_BOOKS`)에 적는다.
    이런 글에서는 曆/歷 같은 글자를 원문이 아니라 변환기가 골랐으므로 피휘로 찾는 누출 검사에서 뺀다
- `data/vintage/wikisource_pages.csv`: 받은 쪽 하나가 한 줄. 남겼는지와 뺀 이유, 글자 수, 간체 비율, 뺀 주의 수

실행 (레포 루트에서):
    python vintage/corpus/extract_wikisource.py
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from s2t_context import ContextS2T, han_only, kanripo_freq
from survey_daizhige import HAN, S2T, T2S

DROP_PAGES: dict[str, str] = {
    "續幸存錄/附記": "후대 발문",
    "明實錄/大明昭皇帝實錄/卷001": "두 벌 (仁宗實錄, 교감기가 표시 없이 섞인 본)",
    "明實錄/仁宗昭皇帝實錄/卷一上": "두 벌 (仁宗實錄)",
    "先撥志始/卷上": "두 벌 (先撥志始/01과 같은 글)",
}
REPLACED_PAGES = re.compile(r"^大明太祖高皇帝實錄/|^明實錄/大明孝宗敬皇帝實錄/卷")
REPLACED_REASON = "자동 변환본으로 보임 (殆知阁 문맥 변환본으로 대신)"
SIMPLIFIED_MING_REASON = "간체 (殆知阁 문맥 변환본으로 대신)"
CONVERTED = "간→번 문맥 변환 (s2t_context.py)"
AUTO_CONVERTED_BOOKS = {"烈皇小識", "永曆實錄", "弘光實錄鈔", "酌中志"}  # 面/麵 · 范/範 · 歷/曆 비율 (LOG 2026-12-18)
AUTO_CONVERTED = "자동 변환 흔적 (번체 원문 못 구함)"
DROP_SECTIONS: dict[str, set[str]] = {
    "鹿樵紀聞": {"跋"},
    "崇禎遺錄": {"跋"},
    "東南紀事": {"序", "跋（徐榦）"},
}

KEEP_FIRST = {"yl", "ul", "red", "quote", "box", "propernoun", "wavybookmark", "sub", "!", "參", "另", "另2", "~", "pua"}
KEEP_SECOND = {"校"}
NOTE_TEMPLATES = {"*"}

EDITIONS = r"廣本|抱本|館本|舊校|閣本|中本|嘉本|晨本|三本|各本|禮本|天本|庫本|紅本|影印本"
EDITORIAL = re.compile(
    r"^(按|據[^（）()]{1,20}[補改刪增]|原本|原作[「『]|原文[「『]|(此字)?疑[衍闕脫誤]|[^（）()]{1,3}字[衍誤]|[^（）()]{0,4}闕$)"
)
EDITION_NOTE = re.compile(EDITIONS)  # 명실록의 작은 주에만 쓴다 (酌中志의 `三本、四百二十八頁`는 원저자의 주)
ORIGINAL_NOTE = re.compile(r"^原注[：:]")
LACUNA_NOTE = re.compile(r"闕|缺|佚")
CTEXT_PAGE = re.compile(rf":(?=(?:{EDITIONS}|寶訓|詔制|皇明詔制|北大本))")  # 이런 주가 5곳 이상이면 ctext본으로 본다
DIGIT = "〇一二三四五六七八九０○"  # 쪽수에는 전각 ０과 ○도 0으로 쓴다
# 교감기 첫 문장 뒤에 이어지는 문장 (`太宗實錄二二五二面有郭義本傳。`, `珏官刑部郎中，見…。`, `作元，蓋避康熙諱。`)
NOTE_START = re.compile(
    rf"(?:{EDITIONS}|寶訓|詔制|皇明詔制|北大本|聖政|明史|是也|疑|(?:[太仁宣英憲孝武世穆神光熹]宗)?實錄[{DIGIT}]{{2,}}"
    rf"|.{{1,4}}官[^，。:\n]{{1,15}}，見|作.，蓋避)[^。:\n]{{0,60}}。"
)
# 구두점이 없는 ctext본(成祖 · 宣宗)에서 `:` 없이 끼운 교감기의 첫머리. 본문에는 。가 없으므로 이것부터 。까지를 지운다
BARE_NOTE = re.compile(
    rf"按(?=[卷上下此明大土]|[太宣仁英]宗|.{{1,4}}係)|事[迹蹟]|官[^，。]{{1,15}}，見|見(?:館本)?.{{2}}實錄|參.{{2}}實錄"
    rf"|.疑[應當]?作|{EDITIONS}|明史|是科|檢康熙|卷[〇一二三四五六七八九十百]+第|(.)\1作.(?=。)"
)
# 。도 없이 끼운 쪽수 참조 (`按本卷第二頁後六行`, `太宗實錄二二五二面`). 참조 부분만 지운다 (뒤따르는 `作源` 같은 꼬리는 남는다)
PAGE_REF = re.compile(
    r"按?(?:本卷|卷[〇一二三四五六七八九十百]+)?第[〇一二三四五六七八九十百]+頁[前後]?[〇一二三四五六七八九十]*行?"
    rf"|(?:按|參|見)?(?:[太仁宣英憲孝武世穆神光熹]宗)?(?:實錄)?[{DIGIT}]{{2,}}(?:及[{DIGIT}]{{2,}})?面"
    # 컷오프 뒤의 책 · 휘를 말하는 주 (`康熙字典無此二字`, `作元蓋避康熙諱`, 19세기 `大南一統志`)
    r"|康熙字典[^。]{0,6}字|作.，?蓋避康熙諱。?"
    # 권 끝의 보충 표시 (`以上四十六字據廣本補據抱本校`, `卷尾館本無據廣本抱本補`)
    r"|(?:以上[一二三四五六七八九十百千]+字|此頁|卷尾|[舘館]本無|抱本無|據|補|校)*(?:廣本|抱本|[舘館]本無)"
    r"(?:以上[一二三四五六七八九十百千]+字|此頁|卷尾|[舘館]本無|抱本無|據|廣本|抱本|補|校)*"
    r"|(?:又|考|今)?大南[一統]{2}志(?:卷[〇一二三四五六七八九十]+)?(?:引(?:天下郡國)?利病書)?(?:亦?作.)?"
)
LABELED_NOTE = ("事", "官")  # 이 첫머리 앞에는 표제어(인명)가 되풀이되어 있다 (`陳璉陳璉事迹見…`, `門泰門泰官…，見…`)
VOLUME_HEAD = "實錄卷"
CTEXT_HEADING = re.compile(r"史／編年|\(P\.\d+\)")
HEADING = re.compile(r"^(=+)\s*(.*?)\s*\1\s*$")
LINK = re.compile(r"\[\[([^\[\]|]*)(?:\|([^\[\]]*))?\]\]")
IDC2 = set("⿰⿱⿴⿵⿶⿷⿸⿹⿺⿻")
IDC3 = set("⿲⿳")
OPEN, CLOSE = "（(", "）)"


@dataclass
class PageStats:
    """쪽 하나에서 센 것."""

    notes: int = 0
    editorial: int = 0
    collation: int = 0
    refs: int = 0
    dup_lines: int = 0
    label_missing: int = 0
    note_suspect: int = 0
    dot_left: int = 0
    page_refs: int = 0
    templates: Counter = field(default_factory=Counter)


def find_close(s: str, i: int) -> int | None:
    """`s[i:]`가 `{{`로 시작할 때 짝이 되는 `}}` 다음 위치. 짝이 없으면 None."""
    depth = 0
    j = i
    while j < len(s) - 1:
        two = s[j : j + 2]
        if two == "{{":
            depth += 1
            j += 2
        elif two == "}}":
            depth -= 1
            j += 2
            if depth == 0:
                return j
        else:
            j += 1
    return None


def split_args(inner: str) -> list[str]:
    """틀 안을 맨 바깥 `|`로 나눈다 (안쪽 틀과 링크의 `|`는 나누지 않는다)."""
    parts, buf, depth = [], [], 0
    i = 0
    while i < len(inner):
        two = inner[i : i + 2]
        if two in ("{{", "[["):
            depth += 1
            buf.append(two)
            i += 2
        elif two in ("}}", "]]"):
            depth -= 1
            buf.append(two)
            i += 2
        elif inner[i] == "|" and depth == 0:
            parts.append("".join(buf))
            buf = []
            i += 1
        else:
            buf.append(inner[i])
            i += 1
    parts.append("".join(buf))
    return parts


def expand_templates(s: str, st: PageStats) -> str:
    """위키 틀을 규칙에 따라 글로 바꾸거나 지운다. 안쪽 틀부터 바꾼다."""
    out: list[str] = []
    i = 0
    while i < len(s):
        if s.startswith("{{", i):
            j = find_close(s, i)
            if j is None:
                out.append(s[i:])
                break
            parts = split_args(s[i + 2 : j - 2])
            name = parts[0].strip()
            key = name.lower()
            args = [expand_templates(a, st) for a in parts[1:]]
            st.templates[name if len(name) < 20 else name[:20]] += 1
            if key in KEEP_FIRST:
                out.append(args[0] if args else "")
            elif key in KEEP_SECOND:
                out.append(args[1] if len(args) > 1 else (args[0] if args else ""))
            elif key in NOTE_TEMPLATES:
                out.append("（" + "".join(args) + "）")
            # 나머지(머리말 · 이동 단추 · 품질 표시 · `{{?|부품}}` · 다른 쪽 끼워 넣기)는 지운다
            i = j
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def drop_sections(text: str, heads: set[str]) -> str:
    """제목이 `heads`에 든 구역을 같은 수준 이상의 다음 제목 전까지 지운다."""
    out: list[str] = []
    skip_level = 0
    for line in text.split("\n"):
        m = HEADING.match(line.strip())
        if m:
            level = len(m.group(1))
            if skip_level and level <= skip_level:
                skip_level = 0
            if not skip_level and m.group(2) in heads:
                skip_level = level
        if not skip_level:
            out.append(line)
    return "\n".join(out)


def link_text(m: re.Match) -> str:
    """`[[대상|글]]`은 글, `[[대상]]`은 대상. 분류 · 그림은 지운다."""
    target, label = m.group(1).strip(), m.group(2)
    if re.match(r"(?i)(category|file|image|分類|檔案|文件|圖像):", target):
        return ""
    if label is not None:
        return label
    return re.sub(r"^(w|wikipedia|:)+:", "", target).rsplit("/", 1)[-1]


def mismatches(a: str, b: str) -> int:
    """같은 자리의 글자가 다른 수 (길이 차이도 더한다). 간체로 바꿔 같으면 같은 글자로 본다 (衛/衞 · 塩/鹽)."""
    return sum(x != y and T2S[ord(x)] != T2S[ord(y)] for x, y in zip(a, b)) + abs(len(a) - len(b))


def label_length(t: str) -> int:
    """ctext본 교감기 `본문표제어:주`에서 `:` 바로 앞의 표제어(본문을 되풀이한 것)의 길이.

    표제어를 찾지 못하면 0을 돌려준다 (표제어가 본문에 남는다).
    """
    core = t.rstrip()
    run = len(t) - len(core)
    k = len(core)
    while k > 0 and HAN.fullmatch(core[k - 1]):
        k -= 1
    han_run = core[k:]
    if not han_run:
        return 0
    if k > 0 and core[k - 1] == " ":  # 띄어 쓴 표제어 (`王岳范亨 范亨:抱本…`)
        before = core[:k].rstrip()
        if mismatches(before[-len(han_run) :], han_run) <= len(han_run) // 4:
            return len(t) - k
    for n in range(min(60, len(han_run) // 2), 0, -1):  # 본문과 똑같이 되풀이 (이체자는 같은 글자로 본다)
        if mismatches(han_run[-2 * n : -n], han_run[-n:]) == 0:
            return run + n
    for n in range(min(60, len(han_run)), 1, -1):  # 조금 다르게 되풀이 (본문에 〔〕 · ，가 있거나 글자가 다름)
        label = han_run[-n:]
        prev = re.sub(r"[〔〕，,\s　]", "", core[:-n])[-n:]
        if mismatches(prev, label) <= (0 if n < 3 else max(1, n // 4)):
            return run + n
    return 0


def strip_bare_notes(line: str, st: PageStats) -> str:
    """구두점 없는 ctext본에서 `:` 없이 끼운 교감기(`馮添祺按卷五十三…各本作添。`)를 지운다.

    。 앞 60자 안에서 교감기 첫머리(`BARE_NOTE`)가 처음 나오는 곳부터 。까지를 지운다.
    첫머리를 못 찾은 。는 그대로 두고 센다.
    """
    out: list[str] = []
    pos = 0
    while (end := line.find("。", pos)) >= 0:
        start = max(pos, end - 60)
        m = BARE_NOTE.search(line, start, end)
        if m:
            cut = m.start() + (1 if m.group(1) else 0)  # `陳陳作陣。`는 앞의 陳을 남긴다
            t = line[pos:cut]
            out.append(t[: len(t) - label_length(t)] if m.group(0).startswith(LABELED_NOTE) else t)
            st.collation += 1
        else:
            out.append(line[pos : end + 1])
            st.dot_left += 1
        pos = end + 1
    out.append(line[pos:])
    return "".join(out)


def strip_ctext_collation(line: str, st: PageStats, unpunctuated: bool) -> str:
    """ctext본 명실록이 본문에 끼운 교감기(`표제어:주。`)와 `漢籍按：…。`를 지운다.

    ctext본에서 반각 `:`는 교감기에만 쓰인다 (줄 머리의 들여쓰기 `:`는 미리 뗀다).
    구두점이 없는 본이면 `:` 없이 끼운 교감기도 지운다 (`strip_bare_notes`).
    """
    line, n = re.subn(r"漢籍按：[^。\n]*。", "", line)
    st.collation += n
    out = ""
    pos = 0
    while True:
        colon = line.find(":", pos)
        if colon < 0:
            out += line[pos:]
            return strip_bare_notes(out, st) if unpunctuated else out
        t = out + line[pos:colon]
        n = label_length(t)
        if n == 0:
            st.label_missing += 1
        out = t[: len(t) - n]
        j = line.find("。", colon + 1)
        j = len(line) if j < 0 else j + 1
        if ":" in line[colon + 1 : j] or j - colon > 100:
            st.note_suspect += 1  # 주의 끝(。)을 못 찾아 본문까지 지웠을 수 있다
        while (nxt := NOTE_START.match(line, j)) is not None:
            j = nxt.end()
        st.collation += 1
        pos = j


def remove_ids(s: str) -> str:
    """한자 부품 설명(⿰金粤 등)을 부품까지 지운다."""
    out: list[str] = []
    i = 0

    def skip(i: int) -> int:
        need = 3 if s[i] in IDC3 else 2
        i += 1
        for _ in range(need):
            if i >= len(s):
                return i
            i = skip(i) if (s[i] in IDC2 or s[i] in IDC3) else i + 1
        return i

    while i < len(s):
        if s[i] in IDC2 or s[i] in IDC3:
            i = skip(i)
        else:
            out.append(s[i])
            i += 1
    return "".join(out)


def finalize(raw: str, st: PageStats, editions: bool) -> str:
    """괄호를 정리하고 한자 · `( )` · 줄바꿈만 남긴다. `editions`면 판본 이름이 든 작은 주도 뺀다 (명실록)."""
    def bracket(m: re.Match) -> str:
        body = m.group(2)
        if m.group(1) == "【":
            if "：" in body or ":" in body:
                st.collation += 1
                return ""
            return body
        if LACUNA_NOTE.search(body):
            st.editorial += 1
            return ""
        return body

    raw = re.sub(r"(【)([^【】]*)】", bracket, raw)
    raw = re.sub(r"([〔［])([^〔〕［］]*)[〕］]", bracket, raw)

    out: list[str] = []
    group: list[str] = []
    depth = 0

    def close_group() -> None:
        content = "".join(group).lstrip("（(").strip()
        content = ORIGINAL_NOTE.sub("", content)
        han = "".join(c for c in content if HAN.fullmatch(c))
        if EDITORIAL.search(content) or (editions and EDITION_NOTE.search(content)):
            st.editorial += 1
        elif han == "臣":
            out.append(han)
        elif han:
            st.notes += 1
            out.append("(" + han + ")")
        group.clear()

    for ch in raw:
        if ch in OPEN:
            depth += 1
            if depth > 1:
                group.append(ch)
        elif ch in CLOSE:
            if depth == 0:
                continue
            depth -= 1
            if depth == 0:
                close_group()
            else:
                group.append(ch)
        elif depth:
            group.append(ch)
        elif ch == "\n" or HAN.fullmatch(ch):
            out.append(ch)
        if ch == "\n" and depth:
            close_group()
            depth = 0
            out.append("\n")
    if depth:
        close_group()
    return "".join(out)


def ctext_entries(lines: list[str], wikitext: str, st: PageStats) -> list[str]:
    """ctext본 명실록을 기사(`○` · `△`) 단위로 다시 나누고, 교감기를 지운 뒤 겹친 기사를 뺀다.

    ctext본은 원본 쪽이 바뀌는 곳에서 기사 중간에 줄을 바꾸고, 달 경계의 기사를 두 번 싣는다.
    권 머리줄(`大明太宗文皇帝實錄卷二百三`)은 따로 떼어 처음 것만 남긴다.
    """
    unpunctuated = wikitext.count("。") < 2 * wikitext.count(":")
    pieces: list[str] = []
    heads: set[str] = set()
    for line in lines:
        han = "".join(c for c in line if HAN.fullmatch(c))
        if VOLUME_HEAD in han and len(han) < 30:
            if han not in heads:
                heads.add(han)
                pieces.append("\n" + line + "\n")
            else:
                st.dup_lines += 1
        else:
            pieces.append(line)
    text = strip_ctext_collation("".join(pieces), st, unpunctuated)
    if unpunctuated:
        text, n = PAGE_REF.subn("", text)
        st.page_refs += n
    seen: set[str] = set()
    out: list[str] = []
    last = ""
    for entry in re.split(r"(?=[○△])|\n", text):
        han = "".join(c for c in entry if HAN.fullmatch(c))
        if not han:
            continue
        if han == last or (len(han) >= 15 and han in seen):  # 짧은 기사는 바로 앞 기사와 같을 때만 뺀다
            st.dup_lines += 1
            continue
        seen.add(han)
        last = han
        out.append(entry)
    return out


def clean_page(title: str, wikitext: str, ctext: bool, editions: bool = False) -> tuple[str, PageStats]:
    """위키 원문 한 쪽을 한자와 `( )`만 남긴 글로 바꾼다."""
    st = PageStats()
    s = drop_sections(wikitext, DROP_SECTIONS.get(title, set()))
    s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    st.refs = len(re.findall(r"<ref[^>/]*>", s))
    s = re.sub(r"<ref[^>/]*>.*?</ref>|<ref[^>]*/>|<references\s*/?>|<pages[^>]*/?>", "", s, flags=re.S)
    s = expand_templates(s, st)

    index = bool(re.search(r"\[\[(?:/|" + re.escape(title) + "/)", s))  # 하위 쪽을 거느린 책 머리 쪽
    lines: list[str] = []
    for line in s.split("\n"):
        stripped = line.strip()
        if stripped[:1] in ("*", "#") and (index or any("/" in m.group(1) for m in LINK.finditer(stripped))):
            continue  # 목차 줄 (링크 없이 `* 卷二　隆慶六年六月`처럼 적은 것도 있다)
        m = HEADING.match(stripped)
        if m:
            if CTEXT_HEADING.search(m.group(2)):
                lines.append("\n")  # 제목은 지우되 기사 경계로 남긴다
                continue
            line = m.group(2)
        line = LINK.sub(link_text, line)
        line = re.sub(r"\[https?://[^\]]*\]|https?://\S+", "", line)
        line = re.sub(r"<(small|sub)>", "（", line)
        line = re.sub(r"</(small|sub)>", "）", line)
        line = re.sub(r"<[^>]*>", "", line)
        line = html.unescape(line.replace("'''", "").replace("''", "").replace("__TOC__", ""))
        line = re.sub(r"^[:;]+", "", line.strip())  # 위키 들여쓰기
        lines.append(line)

    if ctext:
        lines = ctext_entries(lines, wikitext, st)
    text = finalize("\n".join(remove_ids(x) for x in lines), st, editions)
    seen: set[str] = set()
    kept: list[str] = []
    for line in text.split("\n"):
        if len(line) >= 20 or VOLUME_HEAD in line:
            if line in seen:
                st.dup_lines += 1
                continue
            seen.add(line)
        kept.append(line)
    return "".join(kept), st


def simplified_ratio(text: str) -> tuple[float | None, int, int]:
    """간체 비율 (간체 / (간체 + 번체)), 간체 글자 수, 번체 글자 수."""
    s = sum(1 for c in text if S2T[ord(c)] != c)
    t = sum(1 for c in text if T2S[ord(c)] != c)
    return (s / (s + t) if s + t else None), s, t


def convert_han(model: ContextS2T, text: str) -> str:
    """글의 한자만 문맥 변환기로 번체로 바꾸고 괄호 등은 그 자리에 둔다."""
    pos = [i for i, c in enumerate(text) if HAN.fullmatch(c)]
    out = list(text)
    for i, c in zip(pos, model.convert("".join(text[i] for i in pos))):
        out[i] = c
    return "".join(out)


def main() -> None:
    """책마다 쪽을 읽어 뽑는다."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--raw", type=Path, default=Path("data/vintage/raw/wikisource"))
    p.add_argument("--out", type=Path, default=Path("data/vintage/interim/wikisource_hanja.jsonl"))
    p.add_argument("--pages-csv", type=Path, default=Path("data/vintage/wikisource_pages.csv"))
    p.add_argument("--simplified", type=float, default=0.2, help="이 간체 비율 이상인 쪽은 뺀다")
    p.add_argument("--min-han", type=int, default=50, help="한자가 이보다 적은 쪽은 목차로 보고 뺀다")
    p.add_argument("--kanripo", type=Path, default=Path("data/vintage/interim/kanripo_hanja.jsonl"), help="변환기의 번체 글자 빈도")
    p.add_argument("--kanripo-chars", type=int, default=30_000_000)
    a = p.parse_args()

    sources = json.loads((a.raw / "sources.json").read_text(encoding="utf-8"))
    rows: list[dict] = []
    recs: list[dict] = []
    total_templates: Counter = Counter()
    for key, meta in sources.items():
        for line in (a.raw / f"{key}.jsonl").open(encoding="utf-8"):
            pg = json.loads(line)
            w = pg["wikitext"]
            ctext = len(CTEXT_PAGE.findall(re.sub(r"<ref.*?</ref>", "", w, flags=re.S))) >= 5
            text, st = clean_page(pg["title"], w, ctext, editions=key == "ming_shilu")
            total_templates.update(st.templates)
            han = text.replace("(", "").replace(")", "")
            ratio, n_s, n_t = simplified_ratio(han)
            reason = DROP_PAGES.get(pg["title"], "")
            if not reason and REPLACED_PAGES.search(pg["title"]):
                reason = REPLACED_REASON
            convert = False
            if not reason and ratio is not None and ratio >= a.simplified and len(han) >= 50:
                if key == "ming_shilu":
                    reason = SIMPLIFIED_MING_REASON
                else:
                    convert = True
            if not reason and len(han) < a.min_han:
                reason = "본문 없음 (목차 · 틀뿐, 한자 50자 미만)"
            conversion = CONVERTED if convert else AUTO_CONVERTED if meta["title"] in AUTO_CONVERTED_BOOKS else ""
            rows.append({
                "book_key": key, "책": meta["title"], "쪽": pg["title"], "pageid": pg["pageid"],
                "원문한자": sum(1 for c in w if HAN.fullmatch(c)), "한자": len(han),
                "상태": "뺌" if reason else "남김", "이유": reason, "변환": "" if reason else conversion,
                "간체비율": round(ratio, 3) if ratio is not None else "",
                "작은주": st.notes, "뺀_편집자주": st.editorial, "뺀_교감기": st.collation, "뺀_각주": st.refs,
                "뺀_겹친줄": st.dup_lines, "ctext본": int(ctext),
                "표제어_못찾음": st.label_missing, "주끝_의심": st.note_suspect, "남은_마침표": st.dot_left, "뺀_쪽수참조": st.page_refs,
            })
            if reason:
                continue
            recs.append({"id": f"ws_{pg['pageid']}", "source": "wikisource", "via": "zh.wikisource.org API",
                         "country": "shared", "book": meta["title"], "book_key": key, "title": pg["title"],
                         "author": meta["author"], "year": meta["completed"], "year_basis": meta["completed_basis"],
                         "section": "本文", "revid": pg["revid"], "timestamp": pg["timestamp"],
                         "conversion": conversion, "text": text})

    # 간체 쪽은 남긴 명실록 번체 쪽으로 배운 문맥 변환기로 바꾼다
    if any(r["conversion"] == CONVERTED for r in recs):
        model = ContextS2T(kanripo_freq(a.kanripo, a.kanripo_chars))
        model.add([han_only(r["text"]) for r in recs if r["book_key"] == "ming_shilu" and not r["conversion"]])
        for r in recs:
            if r["conversion"] == CONVERTED:
                r["text"] = convert_han(model, r["text"])
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("w", encoding="utf-8") as f:
        for r in recs:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")

    with a.pages_csv.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    kept = [r for r in rows if r["상태"] == "남김"]
    print(f"쪽 {len(kept)}/{len(rows)} 남김, 한자 {sum(r['한자'] for r in kept):,} → {a.out}")
    by_reason = Counter()
    for r in rows:
        if r["상태"] == "뺌":
            by_reason[r["이유"]] += r["한자"]
    print("뺀 쪽의 한자:", dict(by_reason))
    by_book = Counter()
    for r in kept:
        by_book[r["책"]] += r["한자"]
    print("책별 한자:", ", ".join(f"{k} {v:,}" for k, v in by_book.most_common()))
    print("틀:", ", ".join(f"{k} {v}" for k, v in total_templates.most_common(40)))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
