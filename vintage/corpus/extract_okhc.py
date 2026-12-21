"""OKHC(`seyoungsong/Open-Korean-Historical-Corpus`)에서 data.go.kr로 받지 않은 조선 자료의 한자를 뽑는다.

입력 `data/vintage/raw/okhc/*.jsonl` (`download_hf_datasets.py`로 받은 것) 중
- `ilseongnok_part_*.jsonl`: 日省錄 (규장각, 1760–1910)
- `gaksa.jsonl`: 各司謄錄 (국사편찬위원회. 각 관청 · 감영 · 병영의 등록, 1630년대–1910)
- `aks_kyu_nhm.jsonl`: 고문서와 옛 책. 규장각 고문서 · 한국학중앙연구원 수집고문서 · 장서각 왕실고문서 ·
  옛한글 원문정보 · 조선시대 한글편지 · 국립한글박물관. 한글 문서는 아래 「한글 문서」에서 빠진다

뽑지 않는 것
- 실록 · 승정원일기 · 비변사등록 · 고려사 · 삼국사기: data.go.kr XML본만 쓴다 (2026-12-21 사용자, DESIGN §8.1).
  `extract_sillok.py` · `extract_joseon.py`에서 이미 뽑았다. 컷오프 앞에서 OKHC 쪽이 더 많은 구간이 없고,
  XML에는 작은 주와 편집자 표시가 태그로 있다
- `klc`(한국문집총간): ITKC를 긁은 것이라 쓸지 정한 뒤에 뽑는다. PT 뒤에 정한다 (2026-12-21 사용자, DESIGN §8.1). 조사는 `survey_klc.py`
- `gongu`(공유마당): 20세기 작가의 글이 대부분이고, 한시에는 한글 독음이 섞여 있고 연도가 거의 없다

결과 `text`에는 한자와 작은 주의 괄호 `(` `)`만 남긴다 (다른 추출본과 같다).

자료마다 편집자 표시가 다르다
- 일성록: 레코드 `text`가 綱(제목줄)과 目(본문)이다. 綱은 당대에 쓴 것이라 본문으로 둔다
  - `[…]`(고친 글자 `割糜[廩]`)는 뺀다. `(刀削)`(원본에서 칼로 긁어낸 자리 표시)는 괄호가 없는 것까지 뺀다.
    남은 `( )`는 작은 주로 둔다
- 각사등록
  - 편집자가 단 날짜 머리줄 `仁祖 15年(1637) 丁丑六月二十日`은 줄째 뺀다. 묘호가 들어 있어 뒷일이 샌다
  - 현대 한국어 교감 주(`校勘` · `註 )` 줄과 그 뒤의 한국어 줄)를 뺀다
  - 줄 하나가 통째로 `[倭船入歸]` · `〔曹回〕`인 것은 원본의 머리 주(두주)로 보고 작은 주로 둔다 (미확인)
  - 글 안의 `[…]` · `〔…〕`(고친 글자 `厘[釐]` · 채운 이름 `尹[尹榮信]`)와 `〈…〉`(편집자가 채운 글자 `具〈具然昌〉`)는 뺀다
  - `(…)`는 작은 주로 둔다 (`(以上該曹措備)`). 단 `(缺)` · `(以下缺)`와 한자가 없는 것(`(1640)`)은 뺀다
- 고문서 · 옛 책: 괄호는 모두 편집자의 설명이나 교정이라 안의 글자째 뺀다
  - `(手決)` · `(官印 三個處)` · `〔着名〕` · `[施命之寶]` · `【題辭】` · `〈1b〉`(쪽) · `放買[賣]`(고친 글자) · `正祖〔租〕`
  - 규장각 고문서의 `{三}[五]`는 원문 글자 `{三}`와 편집자가 읽은 `[五]`다. `{ }` 안 글자는 남기고 `[ ]`는 뺀다
  - 레코드 `text`에 붙은 목록 제목(`1513년 김석필(金錫弼) 고신(告身)` 등)은 `title`에만 둔다 (`content.body`를 쓴다)
- 모두: 부품으로 적은 글자(`★(土+甲)` · `▼{王+永}` · `{去/乙}` · `(火+奕)`, 앞에 붙은 한글 독음 `혁(火+奕)` 포함)는 뺀다.
  `▣` · `■` · `□` · `◆` · `?`(못 읽은 글자)는 한자가 아니라서 저절로 빠진다
- 한글 문서: 편집자 표시를 뺀 뒤 한글이 한자 + 한글의 5% 이상인 레코드는 통째로 뺀다 (국한문 · 언간 · 범례).
  그보다 적으면 한글이 든 마디만 뺀다 (`extract_joseon.py`와 같은 방식). `language`가 Japanese · English인 레코드도 뺀다

연대 (`year`는 OKHC가 적은 해)
- 일성록 · 각사등록: 기사 · 문서 날짜. `date`는 일성록은 메타데이터, 각사등록은 발송 · 접수일 표기에서 뽑은 것
- 고문서: 목록의 작성 연도. 干支만 적힌 문서는 목록 작성자가 해를 추정한 것이라 60년 틀릴 수 있다 (미확인)
- 연도 없는 레코드도 남긴다 (`year: null`)

출력
- `data/vintage/interim/okhc_hanja.jsonl`: OKHC 레코드 하나가 한 줄
  - `id`(OKHC id) · `source`(아래 `SOURCES`의 키) · `via` · `url` · `country`(joseon) · `book` · `book_ko` · `volume` · `section`
    · `title` · `kind` · `year` · `year_basis` · `date` · `leap_month` · `idu`(이두 표지 수) · `text`
- `data/vintage/okhc_sources.csv`: 자료 하나가 한 줄. 남긴 · 뺀 레코드와 한자, 연도 범위, 컷오프 후보별 한자, 뺀 것의 종류별 한자

실행 (레포 루트에서):
    python vintage/corpus/extract_okhc.py
    python vintage/corpus/extract_okhc.py --sources gaksa --output data/vintage/interim/okhc_test.jsonl --csv data/vintage/okhc_test.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import unicodedata
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from extract_joseon import (
    CLAUSE_SPLIT,
    HAN,
    HANGUL,
    IDU,
    NOTE_CLOSE,
    NOTE_OPEN,
    ROUND_ZERO,
    SEGMENT_SPLIT,
    count_han,
)


@dataclass(frozen=True)
class Source:
    """OKHC 안의 자료 하나. `family`: ilseongnok · gaksa · old_doc(고문서 · 옛 책)."""

    key: str
    book: str
    book_ko: str
    family: str
    org: str
    year_basis: str


SOURCES: dict[str, Source] = {
    s.key: s
    for s in [
        Source("ilseongnok", "日省錄", "일성록", "ilseongnok", "서울대 규장각한국학연구원", "기사 날짜"),
        Source("gaksa", "各司謄錄", "각사등록", "gaksa", "국사편찬위원회", "문서 날짜 (발송 · 접수일)"),
        Source("kyu_old", "古文書", "규장각 고문서", "old_doc", "서울대 규장각한국학연구원",
               "목록의 작성 연도 (干支 추정 포함, 미확인)"),
        Source("aks_collection", "古文書", "한국고문서자료관 수집고문서", "old_doc", "한국학중앙연구원",
               "목록의 작성 연도 (干支 추정 포함, 미확인)"),
        Source("aks_royal", "古文書", "장서각 왕실고문서", "old_doc", "한국학중앙연구원 장서각",
               "목록의 작성 연도 (干支 추정 포함, 미확인)"),
        Source("aks_book", "", "옛한글 원문정보", "old_doc", "한국학중앙연구원", "연도 없음"),
        Source("aks_letter", "", "조선시대 한글편지", "old_doc", "한국학중앙연구원", "목록의 작성 연도"),
        Source("nhm_archive", "", "국립한글박물관 한글 문헌", "old_doc", "국립한글박물관", "목록의 작성 연도"),
    ]
}
FILES = ["ilseongnok_part_*.jsonl", "gaksa.jsonl", "aks_kyu_nhm.jsonl"]
CUTOFFS = (1661, 1690, 1720)
HANGUL_DOC_RATIO = 0.05
DROP_LANGUAGES = {"Japanese", "English"}

D_EDITOR = "편집자 표시 · 교정"
D_HEADER = "편집자 날짜 머리줄"
D_MODERN = "현대 교감 주"
D_MISSING = "缺 표시"
D_COMPOSED = "부품으로 적은 글자"
D_HANGUL = "한글이 섞인 마디"
D_HANGUL_DOC = "한글 문서(레코드째)"
D_LANG = "일본어 · 영어 레코드"
D_EMPTY = "한자 없는 레코드"
DROP_KEYS = [D_EDITOR, D_HEADER, D_MODERN, D_MISSING, D_COMPOSED, D_HANGUL, D_HANGUL_DOC, D_LANG, D_EMPTY]
K_NOTE = "작은 주로 남김"
K_HEADNOTE = "머리 주(두주로 보임)"
K_CURLY = "{ } 안 원문 글자"
K_ILLEGIBLE = "못 읽은 글자 표시(개)"
K_LONG_HEADER = "서기 연도가 든 긴 줄(남김, 줄)"
K_HANGUL_CHARS = "긴 조각에서 지운 한글(개)"

ENTITY = re.compile(r"&#(?:[xX]([0-9A-Fa-f]+)|(\d+));")
U_PLUS = re.compile(r"U\+([0-9A-Fa-f]{4,5})")
# 부품으로 적은 글자: (土+甲) · {去/乙} · {戶+攵/山} · (周/巪-巨) · 土+甲. 앞의 ★ · ▼와 한글 독음 한 글자도 함께 뺀다
COMPOSED = re.compile(
    r"[\uac00-\ud7a3]?[★▼]?\s?[(（{][^(){}（）\n]{1,10}[+＋/][^(){}（）\n]{1,10}[)）}]|\S[+＋]\S"
)
MARKED_OPEN = re.compile(r"[\uac00-\ud7a3]?[★▼][(（{]")
ILLEGIBLE = re.compile(r"[▣■□◆]")
CURLY = re.compile(r"\{([^{}]*)\}")
PAREN = re.compile(r"[(（]([^()（）]*)[)）]")
SQUARE = re.compile(r"\[[^\[\]]*\]")
TORTOISE = re.compile(r"〔[^〔〕]*〕")
ANGLE = re.compile(r"〈[^〈〉]*〉")
SMALL = re.compile(r"【([^【】]*)】")
# 고문서: 종류를 가리지 않고 가장 안쪽 괄호부터 뺀다
ANY_BRACKET = re.compile(r"[(（\[〔〈【][^()（）\[\]〔〕〈〉【】]*[)）\]〕〉】]")
# 일성록의 `(刀削)`: 원본에서 칼로 긁어낸 자리. 괄호 없이 `刀削 刀削`으로 적힌 곳도 있다
SCRAPED = re.compile(r"[(（]\s*刀削\s*[)）]|刀削")
HEADNOTE_LINE = re.compile(r"^\s*[\[〔]([^\[\]〔〕]+)[\]〕]\s*$")
# 편집자 날짜 머리줄 `仁祖 15年(1637) 丁丑` · `英祖 33年 丁丑 [1757]`. 한자가 이보다 많은 줄은 본문으로 보고 남긴다
REIGN_HEADER = re.compile(r"[年년]\s*[(（]\s*\d{3,4}\s*[)）]|\[\d{4}\]")
REIGN_HEADER_MAX_HAN = 30
COLLATION_LINE = re.compile(r"^\s*(?:校勘|註\s*\))\s*$")
GAKSA_DATE = re.compile(r"\((\d{3,4})년(?:\s*(윤)?\s*(\d{1,2})월)?(?:\s*(\d{1,2})일)?")
LEFTOVER = re.compile(r"[\[\]〔〕〈〉()（）{}【】]")
# 한글이 든 마디는 빈칸으로 다시 나눠 한글이 든 조각만 뺀다. 한자가 이보다 많은 조각은 한글 글자만 지운다
WHITESPACE_SPLIT = re.compile(r"(\s+)")
LONG_CHUNK = 30


def decode(text: str) -> str:
    """문자 참조(`&#x273EE;`) · `U+3DFA` 표기를 글자로 바꾸고 NFC로 맞춘다."""
    text = ENTITY.sub(lambda m: chr(int(m[1], 16) if m[1] else int(m[2])), text)
    text = U_PLUS.sub(lambda m: chr(int(m[1], 16)), text)
    return unicodedata.normalize("NFC", text)


def drop(pattern: re.Pattern[str], key: str, text: str, stats: Counter[str]) -> str:
    """패턴에 걸린 곳을 지우고 그 안의 한자 수를 센다."""
    stats[key] += sum(count_han(m[0]) for m in pattern.finditer(text))
    return pattern.sub("", text)


def drop_composed(text: str, stats: Counter[str]) -> str:
    """부품으로 적은 글자를 뺀다. `▼(言+(溫-氵))`처럼 겹친 것은 괄호 짝을 맞춰 통째로 뺀다."""
    out: list[str] = []
    i = 0
    for m in MARKED_OPEN.finditer(text):
        if m.start() < i:
            continue
        out.append(text[i:m.start()])
        opener = text[m.end() - 1]
        closer = {"(": ")", "（": "）", "{": "}"}[opener]
        depth, k = 0, m.end() - 1
        while k < len(text) and text[k] != "\n":
            depth += (text[k] == opener) - (text[k] == closer)
            k += 1
            if depth == 0:
                break
        stats[D_COMPOSED] += count_han(text[m.start():k])
        i = k
    out.append(text[i:])
    return drop(COMPOSED, D_COMPOSED, "".join(out), stats)


def as_note(pattern: re.Pattern[str], key: str, text: str, stats: Counter[str]) -> str:
    """괄호 안 글자를 작은 주 표시로 감싼다."""
    stats[key] += sum(count_han(m[1]) for m in pattern.finditer(text))
    return pattern.sub(lambda m: NOTE_OPEN + m[1] + NOTE_CLOSE, text)


def clean_ilseongnok(text: str, stats: Counter[str]) -> str:
    """일성록: 綱 · 目을 모두 남기고 편집자 표시를 뺀다."""
    text = drop_composed(text, stats)
    text = drop(SCRAPED, D_EDITOR, text, stats)
    text = drop(SQUARE, D_EDITOR, text, stats)
    text = drop(TORTOISE, D_EDITOR, text, stats)
    text = drop(ANGLE, D_EDITOR, text, stats)
    text = as_note(SMALL, K_NOTE, text, stats)
    return as_note(PAREN, K_NOTE, text, stats)


def gaksa_paren(m: re.Match[str], stats: Counter[str]) -> str:
    """각사등록의 `( )`: 缺 표시와 한자 없는 것(서기 연도)은 빼고 나머지는 작은 주로."""
    inner = m[1]
    if "缺" in inner:
        stats[D_MISSING] += count_han(inner)
        return ""
    if not count_han(inner):
        return ""
    stats[K_NOTE] += count_han(inner)
    return NOTE_OPEN + inner + NOTE_CLOSE


def clean_gaksa(text: str, stats: Counter[str]) -> str:
    """각사등록: 편집자 머리줄 · 교감 주 · 교정 표시를 빼고 원래 주와 두주를 작은 주로 남긴다."""
    lines: list[str] = []
    in_note = False
    for line in text.split("\n"):
        if COLLATION_LINE.match(line):  # `校勘` · `註 )` 뒤의 한국어 줄까지 교감 주다
            stats[D_MODERN] += count_han(line)
            in_note = True
            continue
        if in_note and HANGUL.search(line):
            stats[D_MODERN] += count_han(line)
            continue
        in_note = False
        if REIGN_HEADER.search(line):
            if count_han(line) <= REIGN_HEADER_MAX_HAN:
                stats[D_HEADER] += count_han(line)
                continue
            stats[K_LONG_HEADER] += 1
        lines.append(line)
    text = drop_composed("\n".join(lines), stats)
    out: list[str] = []
    for line in text.split("\n"):
        m = HEADNOTE_LINE.match(line)
        if m:
            stats[K_HEADNOTE] += count_han(m[1])
            line = NOTE_OPEN + m[1] + NOTE_CLOSE
        out.append(line)
    text = "\n".join(out)
    text = drop(SQUARE, D_EDITOR, text, stats)
    text = drop(TORTOISE, D_EDITOR, text, stats)
    text = drop(ANGLE, D_EDITOR, text, stats)
    text = as_note(SMALL, K_NOTE, text, stats)
    text = PAREN.sub(lambda m: gaksa_paren(m, stats), text)
    stats[K_CURLY] += sum(count_han(m[1]) for m in CURLY.finditer(text))
    return CURLY.sub(r"\1", text)


def clean_old_doc(text: str, stats: Counter[str]) -> str:
    """고문서 · 옛 책: 괄호는 모두 편집자의 것이라 뺀다. `{ }` 안의 원문 글자는 남긴다."""
    text = drop_composed(text, stats)
    stats[K_CURLY] += sum(count_han(m[1]) for m in CURLY.finditer(text))
    text = CURLY.sub(r"\1", text)
    while ANY_BRACKET.search(text):
        text = drop(ANY_BRACKET, D_EDITOR, text, stats)
    return text


CLEANERS = {"ilseongnok": clean_ilseongnok, "gaksa": clean_gaksa, "old_doc": clean_old_doc}


def hangul_ratio(text: str) -> float:
    """한글 / (한자 + 한글)."""
    g = len(HANGUL.findall(text))
    h = count_han(text)
    return g / (g + h) if g + h else 0.0


def finish(text: str, stats: Counter[str], leftover: Counter[str]) -> str:
    """한글이 든 마디를 빼고 한자와 작은 주 괄호만 남긴다."""
    text = ROUND_ZERO.sub("〇", text)
    stats[K_ILLEGIBLE] += len(ILLEGIBLE.findall(text))
    leftover.update(LEFTOVER.findall(text))
    parts = SEGMENT_SPLIT.split(text)
    kept: list[str] = []
    for i, part in enumerate(parts):
        if i % 2 == 0 and HANGUL.search(part):
            for j, clause in enumerate(CLAUSE_SPLIT.split(part)):
                if j % 2 == 1 or not HANGUL.search(clause):
                    kept.append(clause)
                    continue
                for chunk in WHITESPACE_SPLIT.split(clause):
                    if not HANGUL.search(chunk):
                        kept.append(chunk)
                    elif count_han(chunk) <= LONG_CHUNK:
                        stats[D_HANGUL] += count_han(chunk)
                    else:  # 구두점 없는 긴 글(간찰 등)에 섞인 한글 몇 자: 그 글자만 지운다
                        stats[K_HANGUL_CHARS] += len(HANGUL.findall(chunk))
                        kept.append(HANGUL.sub("", chunk))
            continue
        kept.append(part)
    out: list[str] = []
    depth = 0
    for ch in re.findall(rf"{HAN.pattern}|[\x01\x02]", "".join(kept)):
        if ch == NOTE_OPEN:
            depth += 1
            if depth == 1:
                out.append("(")
        elif ch == NOTE_CLOSE:
            if depth > 0:
                depth -= 1
                if depth == 0:
                    out.append(")")
        else:
            out.append(ch)
    if depth > 0:
        out.append(")")
    return re.sub(r"\(\)", "", "".join(out))


def parse_gaksa_date(meta: dict[str, object]) -> tuple[str | None, bool | None]:
    """각사등록 `date_sent` 등의 `(1871년 03월 21일 (음))`에서 날짜를 뽑는다."""
    for key in ("date_sent", "date_received", "date_occurred"):
        raw = meta.get(key)
        if not isinstance(raw, str):
            continue
        m = GAKSA_DATE.search(raw)
        if m:
            parts = [m[1].zfill(4)] + [p.zfill(2) for p in (m[3], m[4]) if p]
            return "-".join(parts), bool(m[2])
    return None, None


def describe(src: Source, r: dict[str, object]) -> dict[str, object]:
    """출력 레코드의 메타데이터 부분."""
    meta: dict[str, object] = r.get("metadata") or {}  # type: ignore[assignment]
    content: dict[str, object] = r.get("content") or {}  # type: ignore[assignment]
    rec: dict[str, object] = {
        "id": r["id"], "source": src.key, "via": "", "url": r.get("url"), "country": "joseon",
        "book": src.book, "book_ko": src.book_ko, "volume": "", "section": "", "title": "", "kind": "",
        "year": r.get("year"), "year_basis": src.year_basis, "date": None, "leap_month": None,
    }
    if src.family == "ilseongnok":
        y, mo, d = meta.get("py_year"), meta.get("py_month"), meta.get("py_day")
        if isinstance(y, int) and isinstance(mo, int) and isinstance(d, int):
            rec["date"] = f"{y:04d}-{mo:02d}-{d:02d}"
            rec["leap_month"] = bool(meta.get("py_yun"))
        rec["volume"] = str(meta.get("py_king_year") or "")
        rec["section"] = str(meta.get("py_king_nm") or "")
    elif src.family == "gaksa":
        parts = str(meta.get("page_path") or "").split(" > ")
        rec["volume"] = parts[1] if len(parts) > 1 else ""
        rec["section"] = parts[2] if len(parts) > 2 else ""
        rec["title"] = " > ".join(parts[3:])
        rec["kind"] = str(meta.get("doc_class") or "")
        rec["date"], rec["leap_month"] = parse_gaksa_date(meta)
    else:
        rec["title"] = str(content.get("title") or "")
        rec["kind"] = str(meta.get("document_category") or "")
        if src.key == "aks_book":
            rec["volume"] = str(meta.get("book_id") or "")
    return rec


def body_of(src: Source, r: dict[str, object]) -> str:
    """뽑을 글. 고문서 · 옛 책은 목록 제목이 붙지 않은 `content.body`를 쓴다."""
    content: dict[str, object] = r.get("content") or {}  # type: ignore[assignment]
    if src.family == "old_doc" and isinstance(content.get("body"), str):
        return str(content["body"])
    return str(r.get("text") or "")


def process_file(args: tuple[str, str, str, list[str]]) -> tuple[str, dict[str, dict[str, object]]]:
    """jsonl 파일 하나를 처리해 `<출력>.<번호>.part`에 쓴다 (작업 프로세스에서 돈다)."""
    path, part_path, via_base, only = args
    summary: dict[str, dict[str, object]] = {}
    with open(path, encoding="utf-8") as fin, open(part_path, "w", encoding="utf-8", newline="\n") as fout:
        for line in fin:
            r = json.loads(line)
            key = str(r["id"]).split(":", 1)[0]
            src = SOURCES.get(key)
            if src is None:
                raise SystemExit(f"{path}: 모르는 자료 {key}")
            if only and key not in only:
                continue
            s = summary.setdefault(key, {
                "stats": Counter(), "leftover": Counter(), "years": Counter(), "in": 0, "out": 0, "han": 0,
                "no_year_han": 0, "no_year_records": 0, "idu": 0, "dropped_records": Counter(), "raw_han": 0,
            })
            stats: Counter[str] = s["stats"]  # type: ignore[assignment]
            s["in"] = int(s["in"]) + 1
            raw = decode(body_of(src, r))
            s["raw_han"] = int(s["raw_han"]) + count_han(raw)
            if r.get("language") in DROP_LANGUAGES:
                stats[D_LANG] += count_han(raw)
                s["dropped_records"][D_LANG] += 1  # type: ignore[index]
                continue
            cleaned = CLEANERS[src.family](raw, stats)
            if hangul_ratio(cleaned) >= HANGUL_DOC_RATIO:
                stats[D_HANGUL_DOC] += count_han(cleaned)
                s["dropped_records"][D_HANGUL_DOC] += 1  # type: ignore[index]
                continue
            text = finish(cleaned, stats, s["leftover"])  # type: ignore[arg-type]
            n = count_han(text)
            if not n:
                s["dropped_records"][D_EMPTY] += 1  # type: ignore[index]
                continue
            rec = describe(src, r)
            rec["via"] = f"{via_base} ← {src.org}"
            idu = len(IDU.findall(text))
            rec["idu"] = idu
            rec["text"] = text
            fout.write(json.dumps(rec, ensure_ascii=False) + "\n")
            s["out"] = int(s["out"]) + 1
            s["han"] = int(s["han"]) + n
            s["idu"] = int(s["idu"]) + idu
            stats[K_NOTE + "(남은 글자)"] += sum(len(m) for m in re.findall(r"\(([^()]*)\)", text))
            year = rec["year"]
            if isinstance(year, int):
                s["years"][year] += n  # type: ignore[index]
            else:
                s["no_year_han"] = int(s["no_year_han"]) + n
                s["no_year_records"] = int(s["no_year_records"]) + 1
    return part_path, summary


def merge(into: dict[str, dict[str, object]], add: dict[str, dict[str, object]]) -> None:
    """파일별 요약을 합친다."""
    for key, s in add.items():
        t = into.setdefault(key, {k: (Counter() if isinstance(v, Counter) else 0) for k, v in s.items()})
        for k, v in s.items():
            if isinstance(v, Counter):
                t[k].update(v)  # type: ignore[union-attr]
            else:
                t[k] = int(t[k]) + int(v)  # type: ignore[call-overload]


def write_csv(path: Path, summary: dict[str, dict[str, object]]) -> None:
    """자료마다 요약을 CSV로 쓴다."""
    fields = [
        "source", "book_ko", "org", "records_in", "records_out", "han_raw", "han_kept", "han_in_notes",
        "year_basis", "year_min", "year_max", "records_no_year", "han_no_year",
        *[f"han_to_{c}" for c in CUTOFFS], "idu_per_10k",
        *[f"drop_{k}" for k in DROP_KEYS], *[f"records_drop_{k}" for k in (D_HANGUL_DOC, D_LANG, D_EMPTY)],
        "kept_headnote", "kept_curly", "illegible_marks", "long_lines_with_year", "hangul_chars_removed", "leftover_brackets",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for key in SOURCES:
            if key not in summary:
                continue
            s, src = summary[key], SOURCES[key]
            stats: Counter[str] = s["stats"]  # type: ignore[assignment]
            years: Counter[int] = s["years"]  # type: ignore[assignment]
            dropped: Counter[str] = s["dropped_records"]  # type: ignore[assignment]
            han = int(s["han"])
            w.writerow({
                "source": key, "book_ko": src.book_ko, "org": src.org, "records_in": s["in"], "records_out": s["out"],
                "han_raw": s["raw_han"], "han_kept": han, "han_in_notes": stats[K_NOTE + "(남은 글자)"],
                "year_basis": src.year_basis, "year_min": min(years) if years else "",
                "year_max": max(years) if years else "", "records_no_year": s["no_year_records"],
                "han_no_year": s["no_year_han"],
                **{f"han_to_{c}": sum(v for y, v in years.items() if y <= c) for c in CUTOFFS},
                "idu_per_10k": f"{int(s['idu']) / han * 1e4:.2f}" if han else "",
                **{f"drop_{k}": stats[k] for k in DROP_KEYS},
                **{f"records_drop_{k}": dropped[k] for k in (D_HANGUL_DOC, D_LANG, D_EMPTY)},
                "kept_headnote": stats[K_HEADNOTE], "kept_curly": stats[K_CURLY], "illegible_marks": stats[K_ILLEGIBLE],
                "long_lines_with_year": stats[K_LONG_HEADER], "hangul_chars_removed": stats[K_HANGUL_CHARS],
                "leftover_brackets": " ".join(f"{k}{v}" for k, v in s["leftover"].most_common()),  # type: ignore[union-attr]
            })


def main() -> int:
    """명령줄 진입점."""
    parser = argparse.ArgumentParser(description="OKHC에서 data.go.kr에 없는 조선 자료의 한자 뽑기")
    parser.add_argument("--raw-root", type=Path, default=Path("data/vintage/raw/okhc"))
    parser.add_argument("--output", type=Path, default=Path("data/vintage/interim/okhc_hanja.jsonl"))
    parser.add_argument("--csv", type=Path, default=Path("data/vintage/okhc_sources.csv"))
    parser.add_argument("--sources", nargs="*", default=[], help=f"이 자료만 ({', '.join(SOURCES)}). 없으면 모두")
    parser.add_argument("--workers", type=int, default=5)
    args = parser.parse_args()

    unknown = set(args.sources) - set(SOURCES)
    if unknown:
        raise SystemExit(f"모르는 자료: {sorted(unknown)}")
    meta = json.loads((args.raw_root / "source.json").read_text(encoding="utf-8"))
    via_base = f"OKHC {meta['repo_id']}@{meta['revision'][:12]}"
    files = [p for pattern in FILES for p in sorted(args.raw_root.glob(pattern))]
    if args.sources:
        wanted = {"ilseongnok": "ilseongnok", "gaksa": "gaksa"}
        files = [p for p in files if any(p.name.startswith(wanted.get(s, "aks_kyu_nhm")) for s in args.sources)]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    jobs = [(str(p), str(args.output.with_suffix(f".{i:02d}.part")), via_base, args.sources) for i, p in enumerate(files)]

    t0 = time.time()
    summary: dict[str, dict[str, object]] = {}
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        parts = []
        for (part, s), path in zip(pool.map(process_file, jobs), files):
            merge(summary, s)
            parts.append(Path(part))
            print(f"  {path.name} 끝 ({time.time() - t0:.0f}초)", flush=True)
    tmp = args.output.with_suffix(".jsonl.tmp")
    with tmp.open("wb") as fout:
        for part in parts:
            with part.open("rb") as fin:
                while chunk := fin.read(1 << 24):
                    fout.write(chunk)
            part.unlink()
    tmp.replace(args.output)
    write_csv(args.csv, summary)

    for key, s in summary.items():
        stats: Counter[str] = s["stats"]  # type: ignore[assignment]
        drops = ", ".join(f"{k} {stats[k]:,}" for k in DROP_KEYS if stats[k])
        print(f"{SOURCES[key].book_ko}: {s['out']:,}/{s['in']:,}줄, 한자 {s['han']:,}자. 뺌: {drops or '없음'}")
    total = sum(int(s["han"]) for s in summary.values())
    print(f"합계 {sum(int(s['out']) for s in summary.values()):,}줄, 한자 {total:,}자 → {args.output} "
          f"({args.output.stat().st_size / 1e6:.0f}MB), 요약 {args.csv} ({time.time() - t0:.0f}초)")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
