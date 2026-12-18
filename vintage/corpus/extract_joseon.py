"""조선 사료 19종(`download_joseon.py`로 받은 zip)에서 본문 한자를 뽑는다.

입력 `data/vintage/raw/joseon/<책>/*.zip`은 풀지 않고 zip 안의 XML을 바로 읽는다.
결과 `text`에는 한자와 작은 주의 괄호 `(` `)`만 남긴다 (Kanripo · 위키문헌 추출본과 같다).

XML은 세 갈래다.
- 국사편찬위원회 `history.dtd` 꼴의 사서: 삼국사기 · 삼국유사 · 고려사 · 고려사절요 (기사마다 `level*`)
- 같은 꼴의 등록 · 일기: 비변사등록(책 > 년 > 월 > 기사) · 승정원일기(왕 > 년 > 월 > 날 > 기사)
- 한국고전번역원 한국고전총간 꼴(태그 이름이 한글): 신증동국여지승람과 12종

승정원일기 일부 파일은 확장 한자를 UTF-16 대리쌍 문자 참조 두 개로 적어 XML 파서가 거부한다.
읽기 전에 한 글자로 합친다 (`read_xml`).

남기는 것
- 본문 단락(`paragraph` · `단락` · `단락제목`)과 표 안의 글자
- 원래 책의 작은 주는 `( )`로: `annotation type=원주 · 소자쌍행`, `<원주>`, 승정원일기의 `explanation`(근무현황 · 부연설명),
  표점본이 작은 글자를 적은 `【…】`, 삼국유사의 `|…|`, 고려사절요의 `[…]`(`李[太祖舊諱]`, 고려사는 `【 】`로 적음),
  그리고 본문의 맨 `(…)` (고려사 밖). 작게 쓴 `【臣】`은 주가 아니라 본문 `臣`으로 둔다
- 비변사등록의 `도말`(원본에서 지운 글자)은 본문으로 둔다 (실록 광해군일기 중초본의 `( )`를 남긴 것과 같다)
- 고전총간의 `<주석 type=교감주>`는 교감한 뒤의 본문 글자를 감싼 표시라 안의 글자를 남긴다. `〔新增〕` 같은 `〔 〕`는 괄호만 뗀다

빼는 것 (현대에 붙인 것)
- 교감 · 해설 주석: `annotation type=교감주 · DB주석 · 각주 · 간주 · 탈초자주`, 고전총간의 `주석정보`(교감기 목록)
- 편집자가 고치거나 채운 글자: `연문` · `탈자`, 승정원일기 · 비변사등록의 `교감주` 제목(`[單子]` 꼴),
  국편 본문의 `[…]` · `〈…〉` · `〔…〕`(`金琿[金惲]` · `楊川〔陽川〕`), 고려사 본문의 맨 `(…)` (편집자가 넣은 간지 · 달),
  승정원일기의 `missing`(缺)과 본문에 글자로 들어간 `<缺>` · `<?>`
- 해제 · 범례 · 참고문헌 · 구축 사업 정보: 고전총간 `해설정보`, 비변사등록 `description`, 각 단위의 `front`(제목 · 날짜 · 사업 정보)
- 현대 참조 링크(`reference` · `link`), 그림(`illustration` · `삽화`의 지도 글자)
- 승정원일기 개수본의 전거와 개수자 표기(`reference type=개수전거` · `name role=개수자` · `pTitle type=개수전거`)
- 글자가 없어 그림이나 부품으로 적은 한자(`newChar` · `imghj` · `▼(言+(溫-氵))` · `▼{繭-糸*虫}` · `(日+幸)` 꼴).
  괄호 짝을 맞춰 통째로 빼서 부품 글자가 본문에 새지 않게 한다
- 한글이나 깨진 글자(사용자 정의 영역)가 섞인 구절 (승정원일기 1894년 뒤의 국한문 등).
  구절(。 등으로 끊은 것) 안에서 쉼표로 다시 나눠 한글이 든 마디만 뺀다 (`事涉간慢` 같은 입력 오류로 문장을 통째로 잃지 않게)

제목(`mainTitle` · `제목`)은 본문이 아니라 `title` · `section` · `volume` 필드에 둔다.

연대 (`year`는 컷오프로 거를 때 쓰는 해, `year_basis`는 그 근거)
- 비변사등록 · 승정원일기: 기사 날짜. 승정원일기 1721년 이전분은 1746–47년 개수본이라 `rebuilt: true`
- 나머지 17종: 책이 완성된 해 (`BOOKS`). 확인하지 못한 것은 `year_basis`에 「미확인」
- `date`는 XML이 적은 기사 날짜(음력, `L1`은 윤달)다. 날짜가 있는 책에서는 정보로만 둔다

이두는 빼지 않고 `idu`(이두 표지 수)만 레코드마다 센다 (`IDU`).

출력
- `data/vintage/interim/joseon_hanja.jsonl`: 단위 하나가 한 줄
  - 단위: 국편 책은 `text`를 가진 level 요소(기사 · 편), 비변사등록은 기사, 승정원일기는 날짜, 고전총간은 `본문정보`를 가진 레벨(편)
  - 필드: `id` · `source`(책 키) · `via` · `country`(joseon) · `book` · `book_ko` · `volume` · `section` · `title`
    · `year` · `year_basis` · `date` · `leap_month` · (`kind` 비변사등록) · (`rebuilt` · `articles` 승정원일기) · `idu` · `text`
- `data/vintage/joseon_books.csv`: 책 하나가 한 줄. 남긴 글자, 뺀 것의 종류별 한자 수, 연대, 메모

실행 (레포 루트에서):
    python vintage/corpus/extract_joseon.py
    python vintage/corpus/extract_joseon.py --books samguk_sagi goryeosa --output data/vintage/interim/joseon_test.jsonl
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import time
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

HAN = re.compile(r"[〇㐀-䶿一-鿿豈-﫿\U00020000-\U000323af]")
NOTE_OPEN, NOTE_CLOSE = "\x01", "\x02"
NOTE_TOKEN = re.compile(r"[\x01\x02]")
ENTITY = re.compile(r"&#[xX]([0-9A-Fa-f]+);")
# 한글 자모 · 음절과 사용자 정의 영역. 가운뎃점으로 쓰인 ㆍ(U+318D)는 뺀다 (extract_sillok.py와 같다)
HANGUL = re.compile(r"[\u1100-\u11ff\u302e\u302f\u3131-\u318c\u318e\ua960-\ua97f\uac00-\ud7ff\ue000-\uf8ff]")
# 구절 경계: 마침표류 · 권점 · 줄 · 주 경계
SEGMENT_SPLIT = re.compile(r"([。.?!;｡？！；○◎⊙\n\x01\x02])")
CLAUSE_SPLIT = re.compile(r"([,，、:：])")
SMALL_CHEN = re.compile(r"【\s*臣\s*】")
SMALL = re.compile(r"【([^【】]*)】")
EDITOR_SQUARE = re.compile(r"\[[^\[\]]*\]")
EDITOR_ANGLE = re.compile(r"〈[^〈〉]*〉")
PAREN = re.compile(r"[(（]([^()（）]*)[)）]")
TORTOISE = re.compile(r"〔([^〔〕]*)〕")
PIPE_NOTE = re.compile(r"\|([^|]*)\|")
# 부품으로 적은 글자: (日+幸) · 糸+彌 · (火+日/王)
COMPOSED = re.compile(
    r"[(（][^()（）\n]{1,8}[+＋/][^()（）\n]{1,8}[)）]|\{[^{}\n]{1,10}[-+＋/*][^{}\n]{1,10}\}|\S[+＋]\S"
)
# 승정원일기 본문에 글자로 들어간 `<缺>` · `<?>` (판독 못 한 자리)
ANGLE_MARK = re.compile(r"[<＜][^<>＜＞\n]{0,8}[>＞]")
NUMERAL = "〇一二三四五六七八九十百千萬"
ROUND_ZERO = re.compile(rf"(?<=[{NUMERAL}])◯|◯(?=[{NUMERAL}◯])")
# 이두 표지. 중국 글에 거의 나오지 않는 꼴만 골랐다 (爲遣 · 是遣 · 於是乎 · 爲齊 같은 꼴은 뺐다)
IDU = re.compile(
    r"旀|[爲是]白(?:齊|遣|乎|良|如|去|臥|在|置|只|齊)|乙良|良中|[爲是]去乙|[爲是]乎矣|[爲是]乎所|[爲是]在乙|[爲是]良結|[爲是]如乎"
)
# 남은 괄호 · 기호를 세어 보고할 것
LEFTOVER = re.compile(r"[\[\]〔〕〈〉()（）|【】{}<>]")

D_MODERN = "현대 주석"
D_EDITOR = "편집자 교정·보충"
D_FRONT = "해설·범례·참고문헌"
D_COLLATION = "교감기 목록"
D_REFERENCE = "현대 참조 링크"
D_MAP = "지도 글자"
D_REBUILD = "개수 기록"
D_MISSING = "缺 표시"
D_COMPOSED = "부품으로 적은 글자"
D_HANGUL = "한글·깨진 글자가 섞인 구절"
DROP_KEYS = [D_MODERN, D_EDITOR, D_FRONT, D_COLLATION, D_REFERENCE, D_MAP, D_REBUILD, D_MISSING, D_COMPOSED, D_HANGUL]
K_NOTE = "작은 주 요소(원주 등)"
K_NOTE_OUT = "작은 주로 남김"
NOTE_SPAN = re.compile(r"(?<=\()[^()]*(?=\))")
K_DOBAL = "도말(지운 글자) 남김"
K_TABLE = "표 안 글자 남김"
K_BARE = "본문의 맨 괄호를 주로"
K_TITLE = "제목(필드로만)"
GLYPH = "그림 글자(개)"
SURROGATE_FIXED = "대리쌍 참조를 한 글자로(개)"
SURROGATE_LONE = "짝 없는 대리 문자 참조 지움(개)"


@dataclass(frozen=True)
class Book:
    """책 하나의 설정. `family`: kuksa(국편 사서) · bb(비변사등록) · sjw(승정원일기) · itkc(고전총간)."""

    key: str
    book: str
    book_ko: str
    family: str
    year: int | None
    year_basis: str
    note: str = ""


BOOKS: list[Book] = [
    Book("samguk_sagi", "三國史記", "삼국사기", "kuksa", 1145, "완성 1145년 (김부식 등 진상)"),
    Book(
        "samguk_yusa", "三國遺事", "삼국유사", "kuksa", 1289,
        "저자 일연(1206–1289)이 죽은 해. 완성 연도 미상 (1281년 무렵으로 알려짐, 미확인)",
    ),
    Book("goryeosa", "高麗史", "고려사", "kuksa", 1451, "완성 1451년 (정인지 등 진상)"),
    Book("goryeosa_jeoryo", "高麗史節要", "고려사절요", "kuksa", 1452, "완성 1452년 (김종서 등 진상)"),
    Book(
        "yeoji_seungnam", "新增東國輿地勝覽", "신증동국여지승람", "itkc", 1530,
        "증보 1530년 (범례: 1531 초간, 저본은 1611 중간본)",
    ),
    Book("bibyeonsa_deungnok", "備邊司謄錄", "비변사등록", "bb", None, "기사 날짜 (1617–1892)"),
    Book(
        "seungjeongwon_ilgi", "承政院日記", "승정원일기", "sjw", None,
        "기사 날짜. 1721년 이전분은 1746–47년 개수본 (rebuilt)",
    ),
    Book(
        "yeolseong_jijang_tonggi", "列聖誌狀通紀", "열성지장통기", "itkc", 1865,
        "마지막 증수 1865년 (범례: 1681 초편 15권(穆祖–元宗) 뒤 1719 · 1758 · 1780 · 1805 · 1837 · 1850 · 1865 증수)",
    ),
    Book("seja_haengjeok", "世子行蹟", "세자행적", "itkc", 1735, "편찬 1735년 (범례)"),
    Book("jongban_haengjeok", "宗班行蹟", "종반행적", "itkc", 1735, "1681 초편 뒤 1735 증수 (범례)"),
    Book("gukjo_inmulgo", "國朝人物考", "국조인물고", "itkc", None, "미확인: 정조 때 편찬 · 서사로 추정 (범례)"),
    Book("inmulgo", "人物考", "인물고", "itkc", 1798, "편찬 1798년 (범례)"),
    Book("yeongnam_inmulgo", "嶺南人物考", "영남인물고", "itkc", 1798, "편찬 1798년 (범례)"),
    Book("donghyeon_juui", "東賢奏議", "동현주의", "itkc", 1719, "진상 1719년 (범례, 간행 1736)"),
    Book(
        "dongguk_yeojiji", "東國輿地志", "동국여지지", "itkc", 1656,
        "편찬 1656년 (범례). 저자가 죽은 뒤 더한 내용이 있다고 함, 범위 미확인",
    ),
    Book("yeoji_doseo", "輿地圖書", "여지도서", "itkc", 1760, "수합 1760년 무렵 (범례)"),
    Book("yeodo_biji", "輿圖備志", "여도비지", "itkc", 1853, "1853년 이후 편찬 (범례)"),
    Book("daedong_jiji", "大東地志", "대동지지", "itkc", 1866, "1866년 이후 편찬 (범례)"),
    Book("yeojae_chwaryo", "輿載撮要", "여재촬요", "itkc", 1894, "1894년 증수 (범례)"),
]

# 국편 annotation 종류
NOTE_TYPES = {"원주", "소자쌍행"}
BODY_TYPES = {"도말"}
DROP_TYPES = {"교감주", "DB주석", "각주", "간주", "탈초자주", "연문", "탈자"}
SKIP_TAGS = {"front", "illustration", "illustGroup", "image", "caption", "link"}
LINE_TAGS = {"paragraph", "td", "tr", "br", "li", "단락", "단락제목", "kh.td", "kh.tr"}
REBUILT_UNTIL = 1721


def count_han(text: str) -> int:
    """한자 수를 센다."""
    return len(HAN.findall(text))


CHAR_REF = re.compile(rb"&#(?:x([0-9A-Fa-f]+)|(\d+));")
SURROGATE_PAIR = re.compile(rb"&#(?:x([0-9A-Fa-f]+)|(\d+));&#(?:x([0-9A-Fa-f]+)|(\d+));")


def ref_value(hex_part: bytes | None, dec_part: bytes | None) -> int:
    """`&#…;` 참조의 코드 포인트."""
    return int(hex_part, 16) if hex_part else int(dec_part or b"0")


def read_xml(zf: zipfile.ZipFile, name: str | zipfile.ZipInfo, stats: Counter[str]) -> ET.Element:
    """zip 안의 XML을 읽는다.

    승정원일기는 확장 한자를 UTF-16 대리쌍 두 개의 문자 참조(`&#55360;&#57201;` = U+20071)로 적어
    XML 파서가 거부한다. 대리쌍은 한 글자로 합치고, 짝 없는 대리 문자 참조는 지운 뒤 개수만 센다.
    """
    data = zf.read(name)
    if b"&#" not in data:
        return ET.fromstring(data)

    def pair(m: re.Match[bytes]) -> bytes:
        hi, lo = ref_value(m.group(1), m.group(2)), ref_value(m.group(3), m.group(4))
        if 0xD800 <= hi <= 0xDBFF and 0xDC00 <= lo <= 0xDFFF:
            stats[SURROGATE_FIXED] += 1
            return b"&#x%X;" % (0x10000 + ((hi - 0xD800) << 10) + (lo - 0xDC00))
        return m.group(0)

    def lone(m: re.Match[bytes]) -> bytes:
        if 0xD800 <= ref_value(m.group(1), m.group(2)) <= 0xDFFF:
            stats[SURROGATE_LONE] += 1
            return b""
        return m.group(0)

    data = CHAR_REF.sub(lone, SURROGATE_PAIR.sub(pair, data))
    return ET.fromstring(data)


def all_text(e: ET.Element) -> str:
    """요소 안의 글자를 모두 잇는다."""
    return "".join(e.itertext())


def clean_title(e: ET.Element | None) -> str:
    """제목 요소의 글자를 빈칸 하나로 줄여 돌려준다."""
    return " ".join(all_text(e).split()) if e is not None else ""


class Walker:
    """XML 요소를 돌며 본문 글자를 모은다. 작은 주는 `NOTE_OPEN` · `NOTE_CLOSE`로 감싼다."""

    def __init__(self, family: str, stats: Counter[str], warned: set[str]) -> None:
        self.family = family
        self.stats = stats
        self.warned = warned
        self.out: list[str] = []
        self.table_depth = 0

    def drop(self, e: ET.Element, key: str) -> None:
        """요소를 통째로 빼고 그 안의 한자 수를 센다."""
        self.stats[key] += count_han(all_text(e))

    def warn(self, what: str) -> None:
        """처음 보는 태그 · 종류를 한 번만 알린다."""
        if what not in self.warned:
            self.warned.add(what)
            print(f"  경고: 처음 보는 {what} (안의 글자를 본문으로 둠)", file=sys.stderr)

    def note(self, e: ET.Element, body: bool = False) -> None:
        """요소를 작은 주(또는 본문)로 넣는다. 남기는 주의 `noteTitle`은 주의 본문이다 (고려사절요 소자쌍행)."""
        if not body:
            self.out.append(NOTE_OPEN)
        if e.text:
            self.out.append(e.text)
        for c in e:
            if c.tag == "noteTitle":
                self.children(c)
            else:
                self.visit(c)
            if c.tail:
                self.out.append(c.tail)
        if not body:
            self.out.append(NOTE_CLOSE)

    def children(self, e: ET.Element) -> None:
        """요소의 글자와 자식을 차례로 넣는다."""
        if e.text:
            self.out.append(e.text)
        for c in e:
            self.visit(c)
            if c.tail:
                self.out.append(c.tail)

    def visit(self, e: ET.Element) -> None:
        """요소 하나를 처리한다."""
        tag = e.tag
        if tag in SKIP_TAGS:
            return
        if tag in ("newChar", "imghj"):
            self.stats[GLYPH] += 1
            return
        if tag in ("매칭", "페이지"):
            return
        if tag == "reference":
            key = D_REBUILD if self.family == "sjw" else D_REFERENCE
            self.drop(e, key)
            return
        if tag == "annotation":
            kind = e.get("type", "")
            if kind in NOTE_TYPES:
                self.stats[K_NOTE] += count_han(all_text(e))
                self.note(e)
            elif kind in BODY_TYPES:
                self.stats[K_DOBAL] += count_han(all_text(e))
                self.note(e, body=True)
            else:
                if kind not in DROP_TYPES:
                    self.warn(f"annotation type={kind} (뺌)")
                content = e.find("noteContent")
                has_content = content is not None and all_text(content).strip()
                self.drop(e, D_MODERN if has_content else D_EDITOR)
            return
        if tag in ("noteTitle",):
            self.drop(e, D_EDITOR)
            return
        if tag == "explanation":  # 승정원일기: 근무현황(坐 · 坐直) · 부연설명(踏啓字 · 無批答)
            self.stats[K_NOTE] += count_han(all_text(e))
            self.note(e)
            return
        if tag == "missing":
            self.drop(e, D_MISSING)
            return
        if (tag == "name" and e.get("role") == "개수자") or (tag == "pTitle" and e.get("type") == "개수전거"):
            self.drop(e, D_REBUILD)  # pTitle은 보통 reference 안에 있다. 밖에 한 번 (2nd_B08 `此下燼餘`)
            return
        if tag == "원주":
            self.stats[K_NOTE] += count_han(all_text(e))
            self.note(e)
            return
        if tag == "삽화":
            self.drop(e, D_MAP)
            return
        if tag in ("주석정보",):
            self.drop(e, D_COLLATION)
            return
        if tag in ("tableGroup", "table", "표", "kh.table"):
            if self.table_depth == 0:
                self.stats[K_TABLE] += count_han(all_text(e))
            self.table_depth += 1
            self.children(e)
            self.table_depth -= 1
            self.out.append("\n")
            return
        known = {
            "text", "content", "paragraph", "index", "noteContent", "td", "tr", "br", "li", "ul", "item", "name",
            "내용", "단락", "단락제목", "원주", "주석", "문자효과", "고유명사", "문자", "kh.tr", "kh.td", "본문정보",
        }
        if tag not in known:
            self.warn(f"태그 <{tag}>")
        self.children(e)
        if tag in LINE_TAGS:
            self.out.append("\n")

    def text_of(self, e: ET.Element) -> str:
        """요소의 본문을 모아 돌려준다."""
        self.out = []
        self.children(e)
        return "".join(self.out)


def drop_marked_glyphs(text: str, stats: Counter[str]) -> str:
    """부품으로 적은 글자 `▼(言+(溫-氵))`(고전총간) · `▼{繭-糸*虫}`(승정원일기)를 괄호 짝을 맞춰 뺀다."""
    out: list[str] = []
    i = 0
    while True:
        hits = [p for p in (text.find("▼(", i), text.find("▼{", i)) if p >= 0]
        if not hits:
            out.append(text[i:])
            return "".join(out)
        j = min(hits)
        out.append(text[i:j])
        pair = {"(": 1, ")": -1} if text[j + 1] == "(" else {"{": 1, "}": -1}
        depth, k = 0, j + 1
        while k < len(text):
            depth += pair.get(text[k], 0)
            k += 1
            if depth == 0:
                break
        stats[D_COMPOSED] += count_han(text[j:k])
        i = k


def finish(raw: str, book: Book, stats: Counter[str], leftover: Counter[str]) -> str:
    """모은 본문을 다듬어 한자와 `( )`만 남긴다."""
    text = ENTITY.sub(lambda m: chr(int(m[1], 16)), raw)
    text = unicodedata.normalize("NFC", text)

    def drop(pattern: re.Pattern[str], key: str, s: str) -> str:
        stats[key] += sum(count_han(m[0]) for m in pattern.finditer(s))
        return pattern.sub("", s)

    text = drop_marked_glyphs(text, stats)
    text = drop(COMPOSED, D_COMPOSED, text)
    stats[D_MISSING] += sum(1 for m in ANGLE_MARK.finditer(text) if "缺" in m[0])
    text = ANGLE_MARK.sub("", text)
    text = SMALL_CHEN.sub("臣", text)
    while SMALL.search(text):  # 주 안의 주 `【…【…】…】`는 안쪽부터
        text = SMALL.sub(lambda m: NOTE_OPEN + m[1] + NOTE_CLOSE, text)
    if book.family == "itkc":
        text = TORTOISE.sub(r"\1", text)
    elif book.key == "goryeosa_jeoryo":  # `李[太祖舊諱]`: 고려사가 `【 】`로 적은 작은 주를 `[ ]`로 적었다
        text = EDITOR_SQUARE.sub(lambda m: NOTE_OPEN + m[0][1:-1] + NOTE_CLOSE, text)
    else:  # `金琿[金惲]` · `史報[史起]` · `楊川〔陽川〕`: 편집자가 고친 글자
        text = drop(EDITOR_SQUARE, D_EDITOR, text)
        text = drop(EDITOR_ANGLE, D_EDITOR, text)
        text = drop(TORTOISE, D_EDITOR, text)
    if book.key == "goryeosa":
        text = drop(PAREN, D_EDITOR, text)  # `(辛卯) 十四年` · `(二月) 庚寅` 꼴: 편집자가 넣은 간지 · 달
    if book.key == "samguk_yusa":
        text = PIPE_NOTE.sub(lambda m: NOTE_OPEN + m[1] + NOTE_CLOSE, text)
    stats[K_BARE] += sum(count_han(m[0]) for m in PAREN.finditer(text))
    text = PAREN.sub(lambda m: NOTE_OPEN + m[1] + NOTE_CLOSE, text)
    text = ROUND_ZERO.sub("〇", text)
    leftover.update(LEFTOVER.findall(text))

    parts = SEGMENT_SPLIT.split(text)
    kept: list[str] = []
    for i, part in enumerate(parts):
        if i % 2 == 0 and HANGUL.search(part):
            # 한글이 든 구절은 쉼표로 다시 나눠 한글이 든 마디만 뺀다 (`事涉간慢` 같은 입력 오류로 문장 전체를 잃지 않게)
            clauses = CLAUSE_SPLIT.split(part)
            for j, clause in enumerate(clauses):
                if j % 2 == 0 and HANGUL.search(clause):
                    stats[D_HANGUL] += count_han(clause)
                    continue
                kept.append(clause)
            continue
        kept.append(part)
    text = "".join(kept)

    out: list[str] = []
    depth = 0
    for ch in re.findall(rf"{HAN.pattern}|[\x01\x02]", text):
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


def zip_xml(book_dir: Path) -> tuple[Path, list[zipfile.ZipInfo]]:
    """책 폴더의 zip과 그 안의 XML 항목(이름순)을 돌려준다."""
    zips = sorted(book_dir.glob("*.zip"))
    if len(zips) != 1:
        raise SystemExit(f"{book_dir}: zip이 하나가 아닙니다 ({len(zips)}개)")
    with zipfile.ZipFile(zips[0]) as zf:
        infos = [i for i in zf.infolist() if i.filename.lower().endswith(".xml")]
    return zips[0], sorted(infos, key=lambda i: entry_name(i))


def entry_name(info: zipfile.ZipInfo) -> str:
    """zip 항목 이름. UTF-8 표시가 없으면 cp949로 읽는다."""
    if info.flag_bits & 0x800:
        return info.filename
    return info.filename.encode("cp437").decode("cp949", "replace")


def parse_date(raw: str | None) -> tuple[str | None, bool | None, int | None]:
    """`1617-01-00L0` 꼴을 (날짜, 윤달, 해)로 나눈다."""
    if not raw:
        return None, None, None
    date, _, leap = raw.partition("L")
    m = re.match(r"(-?\d{1,4})", date)
    return date, leap == "1", int(m[1]) if m else None


def idu_count(text: str) -> int:
    """이두 표지 수."""
    return len(IDU.findall(text))


def base_record(book: Book, provider: str, rid: str, text: str) -> dict[str, object]:
    """모든 출력에 공통인 필드."""
    return {
        "id": rid,
        "source": book.key,
        "via": provider,
        "country": "joseon",
        "book": book.book,
        "book_ko": book.book_ko,
        "volume": "",
        "section": "",
        "title": "",
        "year": book.year,
        "year_basis": book.year_basis,
        "date": None,
        "leap_month": None,
        "idu": idu_count(text),
        "text": text,
    }


def records_kuksa(
    book: Book, provider: str, root: ET.Element, stats: Counter[str], warned: set[str], leftover: Counter[str]
) -> Iterator[dict[str, object]]:
    """국편 사서(삼국사기 등): `text`를 가진 level 요소 하나가 한 줄."""
    walker = Walker(book.family, stats, warned)
    titles: dict[ET.Element, str] = {}
    parents = {c: p for p in root.iter() for c in p}
    for e in root.iter():
        if not e.tag.startswith("level"):
            continue
        titles[e] = clean_title(e.find("front/biblioData/title/mainTitle"))
        stats[K_TITLE] += count_han(titles[e])
        body = e.find("text")
        if body is None:
            continue
        chain: list[str] = []
        p = parents.get(e)
        while p is not None:
            if p in titles and titles[p]:
                chain.append(titles[p])
            p = parents.get(p)
        chain.reverse()
        text = finish(walker.text_of(body), book, stats, leftover)
        if not text:
            continue
        rec = base_record(book, provider, e.get("id", ""), text)
        rec["volume"] = chain[0] if chain else ""
        rec["section"] = " / ".join(chain[1:])
        rec["title"] = titles[e]
        dates = e.findall("front/biblioData/date/dateOccured")
        lunar = [d for d in dates if d.get("date") and d.get("type") in (None, "음", "원문")]
        if lunar:
            rec["date"], rec["leap_month"], _ = parse_date(lunar[0].get("date"))
        yield rec


def records_bb(
    book: Book, provider: str, root: ET.Element, stats: Counter[str], warned: set[str], leftover: Counter[str]
) -> Iterator[dict[str, object]]:
    """비변사등록: 기사(level4) 하나가 한 줄. 연대는 기사 날짜."""
    walker = Walker(book.family, stats, warned)
    for desc in root.iter("description"):
        walker.drop(desc, D_FRONT)
    for l1 in root.iter("level1"):
        volume = clean_title(l1.find("front/biblioData/title/mainTitle"))
        for l3 in l1.iter("level3"):
            section = clean_title(l3.find("front/biblioData/title/mainTitle"))
            for l4 in l3.iter("level4"):
                title = clean_title(l4.find("front/biblioData/title/mainTitle"))
                stats[K_TITLE] += count_han(title)
                body = l4.find("text")
                if body is None:
                    continue
                text = finish(walker.text_of(body), book, stats, leftover)
                if not text:
                    continue
                rec = base_record(book, provider, l4.get("id", ""), text)
                rec.update(volume=volume, section=section, title=title, kind=l4.get("type") or "기사")
                d = l4.find("front/biblioData/date/dateOccured")
                rec["date"], rec["leap_month"], rec["year"] = parse_date(d.get("date") if d is not None else None)
                rec["year_basis"] = "기사 날짜"
                yield rec


def records_sjw_file(args: tuple[Path, str, str]) -> tuple[list[dict[str, object]], Counter[str], Counter[str], set[str]]:
    """승정원일기 파일 하나를 처리한다 (작업 프로세스에서 돈다). 날짜(level4) 하나가 한 줄."""
    zip_path, name, provider = args
    book = next(b for b in BOOKS if b.key == "seungjeongwon_ilgi")
    stats: Counter[str] = Counter()
    leftover: Counter[str] = Counter()
    warned: set[str] = set()
    walker = Walker(book.family, stats, warned)
    with zipfile.ZipFile(zip_path) as zf:
        root = read_xml(zf, name, stats)
    out: list[dict[str, object]] = []
    for l1 in [root] if root.tag == "level1" else list(root.iter("level1")) or [root]:
        for l2 in [l1] if l1.tag == "level2" else list(l1.iter("level2")):
            volume = clean_title(l2.find("front/biblioData/title/mainTitle"))  # 승정원일기 인조01년
            king = re.sub(r"^승정원일기\s*|\s*\d+년$", "", volume)
            for l4 in l2.iter("level4"):
                title = clean_title(l4.find("front/biblioData/title/mainTitle"))
                pieces = []
                body = l4.find("text")
                if body is not None:
                    pieces.append(walker.text_of(body))
                articles = 0
                for l5 in l4.findall("level5"):
                    stats[K_TITLE] += count_han(clean_title(l5.find("front/biblioData/title/mainTitle")))
                    t5 = l5.find("text")
                    if t5 is None:
                        continue
                    pieces.append(walker.text_of(t5) + "\n")
                    articles += l5.get("type") == "기사"
                text = finish("".join(pieces), book, stats, leftover)
                if not text:
                    continue
                d = [x for x in l4.findall("front/biblioData/date/dateOccured") if x.get("type") == "서기"]
                date, leap, year = parse_date(d[0].get("date") if d else None)
                rec = base_record(book, provider, l4.get("id", ""), text)
                rec.update(
                    volume=volume, section=king, title=title, date=date, leap_month=leap, year=year,
                    year_basis="기사 날짜", rebuilt=year is not None and year <= REBUILT_UNTIL, articles=articles,
                )
                out.append(rec)
    return out, stats, leftover, warned


def records_itkc(
    book: Book, provider: str, root: ET.Element, stats: Counter[str], warned: set[str], leftover: Counter[str]
) -> Iterator[dict[str, object]]:
    """고전총간: `본문정보`를 가진 레벨(편) 하나가 한 줄. 해설정보(범례 · 참고문헌)는 뺀다."""
    walker = Walker(book.family, stats, warned)
    for h in root.iter("해설정보"):
        walker.drop(h, D_FRONT)
    titles: dict[ET.Element, str] = {}
    parents = {c: p for p in root.iter() for c in p}
    for e in root.iter():
        if not e.tag.startswith("레벨"):
            continue
        titles[e] = clean_title(e.find("메타정보/제목정보/제목"))
        body = e.find("본문정보")
        if body is None:
            continue
        stats[K_TITLE] += count_han(titles[e])
        for notes in e.findall("주석정보"):
            walker.drop(notes, D_COLLATION)
        chain: list[str] = []
        p = parents.get(e)
        while p is not None:
            if p in titles and titles[p] and p.tag != "레벨1":
                chain.append(titles[p])
            p = parents.get(p)
        chain.reverse()
        text = finish(walker.text_of(body), book, stats, leftover)
        if not text:
            continue
        rec = base_record(book, provider, e.get("id", ""), text)
        rec["volume"] = chain[0] if chain else ""
        rec["section"] = " / ".join(chain[1:])
        rec["title"] = titles[e]
        yield rec


def book_provider(book_dir: Path) -> str:
    """`source.json`의 제공 기관."""
    meta = json.loads((book_dir / "source.json").read_text(encoding="utf-8"))
    return f"{meta['provider']} (data.go.kr)"


def run_book(
    book: Book, raw_root: Path, fout, workers: int
) -> dict[str, object]:
    """책 하나를 처리해 레코드를 쓰고 요약을 돌려준다."""
    t0 = time.time()
    book_dir = raw_root / book.key
    provider = book_provider(book_dir)
    zip_path, infos = zip_xml(book_dir)
    stats: Counter[str] = Counter()
    leftover: Counter[str] = Counter()
    warned: set[str] = set()
    summary: dict[str, object] = {"records": 0, "han": 0, "years": Counter(), "idu": 0, "idu_records": 0, "rebuilt_han": 0}

    def emit(rec: dict[str, object]) -> None:
        text = str(rec["text"])
        n = count_han(text)
        stats[K_NOTE_OUT] += sum(len(m) for m in NOTE_SPAN.findall(text))
        summary["records"] = int(summary["records"]) + 1
        summary["han"] = int(summary["han"]) + n
        summary["idu"] = int(summary["idu"]) + int(rec["idu"])
        summary["idu_records"] = int(summary["idu_records"]) + (int(rec["idu"]) > 0)
        if rec.get("rebuilt"):
            summary["rebuilt_han"] = int(summary["rebuilt_han"]) + n
        if rec["year"] is not None:
            summary["years"][rec["year"]] += n  # type: ignore[index]
        fout.write(json.dumps(rec, ensure_ascii=False) + "\n")

    if book.family == "sjw":
        jobs = [(zip_path, i.filename, provider) for i in infos]
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for k, (recs, st, lo, wn) in enumerate(pool.map(records_sjw_file, jobs), 1):
                stats.update(st)
                leftover.update(lo)
                for w in wn - warned:
                    print(f"  경고: 처음 보는 {w}", file=sys.stderr)
                warned |= wn
                for rec in recs:
                    emit(rec)
                if k % 25 == 0:
                    print(f"  {book.book_ko} {k}/{len(jobs)} 파일, 한자 {summary['han']:,}자 ({time.time() - t0:.0f}초)")
    else:
        handler = {"kuksa": records_kuksa, "bb": records_bb, "itkc": records_itkc}[book.family]
        with zipfile.ZipFile(zip_path) as zf:
            for info in infos:
                root = read_xml(zf, info, stats)
                for rec in handler(book, provider, root, stats, warned, leftover):
                    emit(rec)
    summary.update(stats=stats, leftover=leftover, files=len(infos), seconds=time.time() - t0)
    return summary


def write_csv(path: Path, rows: list[tuple[Book, dict[str, object]]]) -> None:
    """책마다 요약을 CSV로 쓴다."""
    fields = [
        "key", "book", "book_ko", "via", "files", "records", "han_kept", "han_in_notes", "year", "year_basis",
        "year_min", "year_max", "rebuilt_han", "idu_per_10k", "idu_records_pct",
        *[f"drop_{k}" for k in DROP_KEYS], "kept_dobal", "kept_bare_paren", "han_in_tables", "han_in_titles",
        "glyph_images", "surrogate_refs_fixed", "surrogate_refs_lone",
        "leftover_brackets", "note",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()
        for book, s in rows:
            stats: Counter[str] = s["stats"]  # type: ignore[assignment]
            years: Counter[int] = s["years"]  # type: ignore[assignment]
            han = int(s["han"])
            w.writerow({
                "key": book.key, "book": book.book, "book_ko": book.book_ko, "via": s["via"], "files": s["files"],
                "records": s["records"], "han_kept": han, "han_in_notes": stats[K_NOTE_OUT],
                "year": book.year if book.year is not None else "", "year_basis": book.year_basis,
                "year_min": min(years) if years and book.year is None else "",
                "year_max": max(years) if years and book.year is None else "",
                "rebuilt_han": s["rebuilt_han"] if book.family == "sjw" else "",
                "idu_per_10k": f"{int(s['idu']) / han * 1e4:.2f}" if han else "",
                "idu_records_pct": f"{int(s['idu_records']) / int(s['records']) * 100:.1f}" if s["records"] else "",
                **{f"drop_{k}": stats[k] for k in DROP_KEYS},
                "kept_dobal": stats[K_DOBAL], "kept_bare_paren": stats[K_BARE],
                "han_in_tables": stats[K_TABLE], "han_in_titles": stats[K_TITLE],
                "glyph_images": stats[GLYPH],
                "surrogate_refs_fixed": stats[SURROGATE_FIXED], "surrogate_refs_lone": stats[SURROGATE_LONE],
                "leftover_brackets": " ".join(f"{k}{v}" for k, v in s["leftover"].most_common()),  # type: ignore[union-attr]
                "note": book.note,
            })


def main() -> int:
    """명령줄 진입점."""
    parser = argparse.ArgumentParser(description="조선 사료 19종에서 본문 한자 뽑기")
    parser.add_argument("--raw-root", type=Path, default=Path("data/vintage/raw/joseon"))
    parser.add_argument("--output", type=Path, default=Path("data/vintage/interim/joseon_hanja.jsonl"))
    parser.add_argument("--csv", type=Path, default=Path("data/vintage/joseon_books.csv"))
    parser.add_argument("--books", nargs="*", help="이 책들만 (키). 없으면 19종 모두")
    parser.add_argument("--workers", type=int, default=6, help="승정원일기를 나눠 읽을 프로세스 수")
    args = parser.parse_args()

    books = [b for b in BOOKS if not args.books or b.key in args.books]
    unknown = set(args.books or []) - {b.key for b in BOOKS}
    if unknown:
        raise SystemExit(f"모르는 책: {sorted(unknown)}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    part = args.output.with_suffix(".jsonl.part")
    rows: list[tuple[Book, dict[str, object]]] = []
    with part.open("w", encoding="utf-8", newline="\n") as fout:
        for book in books:
            s = run_book(book, args.raw_root, fout, args.workers)
            s["via"] = book_provider(args.raw_root / book.key)
            rows.append((book, s))
            stats: Counter[str] = s["stats"]  # type: ignore[assignment]
            drops = ", ".join(f"{k} {stats[k]:,}" for k in DROP_KEYS if stats[k])
            print(f"{book.book_ko}: {s['records']:,}줄, 한자 {s['han']:,}자 ({s['seconds']:.0f}초). 뺌: {drops or '없음'}")
    part.replace(args.output)
    write_csv(args.csv, rows)
    total = sum(int(s["han"]) for _, s in rows)
    print(f"합계 {sum(int(s['records']) for _, s in rows):,}줄, 한자 {total:,}자 → {args.output} "
          f"({args.output.stat().st_size / 1e6:.0f}MB), 요약 {args.csv}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
