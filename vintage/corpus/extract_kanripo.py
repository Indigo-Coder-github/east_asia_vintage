"""Kanripo 본문에서 한자만 뽑는다.

입력 `data/vintage/raw/kanripo/<번호>.git`(bare 저장소)의 `master` 브랜치는 읽기만 하고,
결과는 `data/vintage/interim/kanripo_hanja.jsonl`에 구역 하나를 한 줄로 쓴다.
구역은 본문 파일 안의 `#+PROPERTY: JUAN` 표시로 나뉜다 (卷一 · 提要 · 卷一考證 등).

결과의 `text`에는 한자와 작은 주의 괄호 `(` `)`만 남는다. 괄호는 본문과 주를 가르는
표시라서, 편찬관의 주(案)를 가려내는 일을 코퍼스 정리 단계로 미룰 수 있게 남겨 둔다.

처리 순서

1. 줄 단위로 본문이 아닌 줄을 뺀다.
   - `#`으로 시작하는 줄: 제목 · 판본 · 구역 표시. 구역과 판본은 읽어서 필드에 적는다.
   - 현대 편집 표시: org 속성(`:PERSID: …`) · 표(`| … |`) · `%` 주석
   - git 병합 충돌 표시(`<<<<<<<`)가 남은 파일은 앞쪽 판만 쓴다.
   - 가나가 섞인 줄(일본어 해설)
   - 사고전서가 권마다 붙인 머리줄 `欽定四庫全書`
2. 줄 안에서 본문이 아닌 것을 뺀다.
   - 쪽 표시 `<pb:…>` · 줄바꿈 표시 `¶` · 그림 자리 `【圖…】`
   - 글자가 없어 코드나 부품으로 적은 한자: `&KR0008;` · `[婺-矛+牙]` · `⿰忄棠`
     부품을 글자로 세지 않도록 통째로 뺀다.
3. 작은 주 `(앞줄/뒷줄)`은 `(앞줄뒷줄)`로 잇고, 줄을 넘어 이어지는 주는 하나로 합친다.
4. 남은 것에서 한자만 모은다. 구두점 · 빈칸 표시(□) · 권점(○)은 남기지 않는다.

구역의 종류(`section`)는 구역 이름으로 정한다: 提要 · 考證 · 御製 · 上諭 · 職名 · 本文.
여기서는 표시만 하고, 빼는 것은 코퍼스 정리 단계에서 한다.
提要는 구역 이름 없이 目録이나 첫 권에 섞여 있는 책이 많아, `臣等謹案`으로 시작해
`恭校上`으로 끝나는 글을 찾아 따로 提要 구역으로 뗀다.
考證도 권 끝에 구역 이름 없이 붙은 책이 있어, 제목 줄(`宋史巻一考證`)부터 같은 제목이
다시 나올 때까지를 考證 구역으로 뗀다.

실행 (레포 루트에서):
    python vintage/corpus/extract_kanripo.py
    python vintage/corpus/extract_kanripo.py --limit 20 --output data/vintage/interim/kanripo_test.jsonl
"""

from __future__ import annotations

import argparse
import io
import json
import re
import subprocess
import sys
import tarfile
import time
import unicodedata
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HAN = re.compile(r"[〇㐀-䶿一-鿿豈-﫿\U00020000-\U000323af]+")
GIT = ["git", "-c", "safe.directory=*"]
SKIP_BRANCHES = {"master", "_data"}

PROPERTY = re.compile(r"#+\+PROPERTY:?\s*(\S+)\s*(.*)")
TITLE = re.compile(r"#\+TITLE:\s*(.*)")
# org 속성(`:PERSID: QTW…`, `:END:`) · 표 · 주석 · 닫는 태그.
# org 제목(`** 授老人等官教`)은 원래 글의 제목이라 본문으로 둔다.
EDITORIAL = re.compile(r":[A-Za-z_-]+:|\||%|</")
KANA = re.compile(r"[ぁ-ヺー]")
SIKU_HEADER = re.compile(r"欽定四庫全書(薈要)?")
PAGE_BREAK = re.compile(r"<pb:[^>]*>")
# 그림 자리와 입력자가 남긴 말(`︵字位過密　無法显示︶`)
PLACEHOLDER = re.compile(r"【圖[^】]*】|︵[^︶]*無法[^︶]*︶")
# 글자 코드: &KR0008; · &ZX-1117e8; · &CH-0F055D;
ENTITY = re.compile(r"&[A-Za-z0-9-]{2,20};")
# 부품으로 적은 글자: [婺-矛+牙] · [門@里] · [:#AS-FBED:●]
COMPOSED = re.compile(r"\[[^\[\]]{1,60}\]")
IDS_OPERATORS = "⿰⿱⿲⿳⿴⿵⿶⿷⿸⿹⿺⿻"
IDS_ARITY = {op: 3 if op in "⿲⿳" else 2 for op in IDS_OPERATORS}
HAS_IDS = re.compile(f"[{IDS_OPERATORS}]")
# 사고전서 提要: `臣等謹案`으로 시작해 `…年…月恭校上`과 편찬관 이름으로 끝난다.
# `恭校上`이 두 줄에 걸쳐 끊긴 곳이 있어 편찬관 이름 줄도 끝으로 본다.
TIYAO_START = re.compile(r"臣等謹[案按]")
TIYAO_SIGNERS = re.compile(r"總纂官|總校官|恭校上")
TIYAO_MAX = 15_000  # 이만큼 가도 끝이 안 나오면 提要가 아니다
# 권 끝에 붙은 考證의 제목 줄. 예: `宋史巻一考證`. 같은 줄이 끝에 한 번 더 나온다.
KAOZHENG_HEAD = re.compile(r"(?=.{4,24}$).{1,14}[卷巻].{0,10}考[證証]")
NOTE_SPLIT =re.compile(r"([()（）])")
EMPTY_NOTE = re.compile(r"\(\)")

SECTION_RULES: list[tuple[str, re.Pattern[str]]] = [
    ("提要", re.compile(r"\[?提要\]?")),
    ("考證", re.compile(r".*考[證証].*")),
    ("職名", re.compile(r".*(職名|銜名)\]?")),
    ("上諭", re.compile(r".*(上諭|諭旨|聖諭).*")),
    ("御製", re.compile(r"(?![宋明元唐]).*御[製題].*")),
]


def count_han(text: str) -> int:
    """한자 수를 센다."""
    return sum(len(m) for m in HAN.findall(text))


def classify_section(juan: str) -> str:
    """구역 이름으로 구역의 종류를 정한다."""
    for name, pattern in SECTION_RULES:
        if pattern.fullmatch(juan):
            return name
    return "本文"


def strip_ids(line: str) -> str:
    """한자 모양 설명(`⿰忄棠`)을 통째로 뺀다. 연산자 뒤에 오는 부품 수만큼 건너뛴다."""
    out: list[str] = []
    i, n = 0, len(line)
    while i < n:
        if line[i] not in IDS_ARITY:
            out.append(line[i])
            i += 1
            continue
        need = 1
        while i < n and need > 0:
            need += IDS_ARITY.get(line[i], 0) - 1
            i += 1
    return "".join(out)


def extract_line(line: str, dropped: Counter[str]) -> str:
    """본문 한 줄에서 한자와 주 괄호만 남긴다."""
    before = count_han(line)
    line = PLACEHOLDER.sub("", PAGE_BREAK.sub("", line))
    dropped["그림 자리 · 입력자 메모"] += before - count_han(line)
    before = count_han(line)
    line = COMPOSED.sub("", ENTITY.sub("", line))
    if HAS_IDS.search(line):
        line = strip_ids(line)
    dropped["부품으로 적은 글자"] += before - count_han(line)

    out: list[str] = []
    depth = 0
    for part in NOTE_SPLIT.split(line):
        if part in ("(", "（"):
            if depth == 0:
                out.append("(")
            depth += 1
        elif part in (")", "）"):
            if depth > 0:
                depth -= 1
                if depth == 0:
                    out.append(")")
        else:
            out.extend(HAN.findall(part))
    if depth > 0:
        out.append(")")
    return "".join(out)


class Section:
    """구역 하나. 줄을 모아 두었다가 레코드로 만든다."""

    def __init__(self, juan: str) -> None:
        self.juan = juan
        self.lines: list[str] = []

    def text(self) -> str:
        """줄을 잇고, 줄을 넘어 이어지는 주를 하나로 합친다."""
        text = "".join(self.lines).replace(")(", "")
        return EMPTY_NOTE.sub("", text)


def open_tiyao(parent: Section) -> Section:
    """구역 이름 없이 본문에 섞인 提要를 따로 떼기 시작한다. 바로 앞의 `提要` 제목 줄도 옮긴다."""
    tiyao = Section("提要")
    for k in (1, 2, 3, 4):
        if len(parent.lines) >= k and parent.lines[-k] == "提要":
            tiyao.lines = parent.lines[-k:]
            del parent.lines[-k:]
            break
    return tiyao


def close_tiyao(sections: list[Section], tiyao: Section, confirmed: bool) -> None:
    """提要가 `恭校上`으로 끝났으면 구역으로 떼고, 아니면 원래 구역에 돌려놓는다."""
    if not confirmed:
        sections[-1].lines.extend(tiyao.lines)
        return
    parent = sections[-1]
    sections.append(tiyao)
    sections.append(Section(parent.juan))


def parse_file(name: str, raw: str, dropped: Counter[str]) -> tuple[list[Section], dict[str, str]]:
    """본문 파일 하나를 구역으로 나눈다. (구역들, 파일 정보)를 돌려준다."""
    info: dict[str, str] = {}
    sections = [Section("")]
    tiyao: Section | None = None
    tiyao_closing = False
    kaozheng = kaozheng_parent = ""  # 본문에 섞인 考證의 제목 줄과 원래 구역 이름
    in_conflict = skip_side = False
    for line in unicodedata.normalize("NFC", raw).split("\n"):
        s = line.strip(" \t\r")
        dropped["입력"] += count_han(s)
        if s.startswith("<<<<<<< ") or (in_conflict and s.startswith(("=======", ">>>>>>> "))):
            in_conflict = not s.startswith(">")
            skip_side = s.startswith("=")
            dropped["병합 충돌로 겹친 줄"] += count_han(s)
            continue
        if skip_side:
            dropped["병합 충돌로 겹친 줄"] += count_han(s)
            continue
        if s.startswith("#"):
            dropped["제목 · 구역 표시 줄"] += count_han(s)
            if m := PROPERTY.match(s):
                key, value = m[1], m[2].strip().rstrip("¶")
                if key == "JUAN":
                    if tiyao is not None:
                        close_tiyao(sections, tiyao, tiyao_closing)
                        tiyao = None
                    kaozheng = ""
                    sections.append(Section(value))
                elif key == "BASEEDITION":
                    info.setdefault("edition", value)
            elif m := TITLE.match(s):
                info.setdefault("title", m[1].strip())
            continue
        if EDITORIAL.match(s):
            dropped["현대 편집 표시 줄"] += count_han(s)
            continue
        if KANA.search(s):
            dropped["가나가 섞인 줄"] += count_han(s)
            continue
        han_only = "".join(HAN.findall(PAGE_BREAK.sub("", s)))
        if len(han_only) <= 14 and SIKU_HEADER.match(han_only):
            dropped["사고전서 머리줄"] += len(han_only)
            continue
        text = extract_line(s, dropped)
        plain = text.replace("(", "").replace(")", "")
        if tiyao is None:
            heading = plain.replace("巻", "卷") if KAOZHENG_HEAD.fullmatch(plain) else ""
            if kaozheng and heading == kaozheng:
                # 考證 끝의 제목 줄. 여기까지가 考證이고 뒤는 다시 본문이다.
                sections[-1].lines.append(text)
                sections.append(Section(kaozheng_parent))
                kaozheng = ""
            elif heading and classify_section(sections[-1].juan) == "本文":
                kaozheng, kaozheng_parent = heading, sections[-1].juan
                sections.append(Section(f"{kaozheng_parent}考證"))
                sections[-1].lines.append(text)
            elif TIYAO_START.match(plain) and classify_section(sections[-1].juan) == "本文":
                tiyao = open_tiyao(sections[-1])
                tiyao.lines.append(text)
                tiyao_closing = bool(TIYAO_SIGNERS.search(plain))
            else:
                sections[-1].lines.append(text)
            continue
        if not plain:
            continue
        if tiyao_closing and not TIYAO_SIGNERS.search(plain):
            close_tiyao(sections, tiyao, True)
            tiyao = None
            sections[-1].lines.append(text)
            continue
        tiyao.lines.append(text)
        tiyao_closing = tiyao_closing or bool(TIYAO_SIGNERS.search(plain))
        if not tiyao_closing and sum(map(len, tiyao.lines)) > TIYAO_MAX:
            close_tiyao(sections, tiyao, False)
            tiyao = None
    if tiyao is not None:
        close_tiyao(sections, tiyao, tiyao_closing)
    return sections, info


def read_branch(repo: Path, branch: str) -> dict[str, str] | None:
    """브랜치의 본문 파일을 모두 읽는다. 브랜치가 없으면 None."""
    result = subprocess.run(GIT + ["-C", str(repo), "archive", branch], capture_output=True)
    if result.returncode != 0:
        return None
    files: dict[str, str] = {}
    with tarfile.open(fileobj=io.BytesIO(result.stdout)) as tar:
        for member in tar:
            if member.isfile() and member.name.endswith(".txt"):
                files[member.name] = tar.extractfile(member).read().decode("utf-8", "replace")
    return files


def list_branches(repo: Path) -> list[str]:
    """master가 비었을 때 대신 볼 판본 브랜치."""
    result = subprocess.run(
        GIT + ["-C", str(repo), "for-each-ref", "--format=%(refname:short)", "refs/heads"],
        capture_output=True, encoding="utf-8",
    )
    return [b for b in result.stdout.split() if b not in SKIP_BRANCHES]


def extract_branch(book_id: str, branch: str, files: dict[str, str]) -> tuple[list[dict[str, object]], Counter[str]]:
    """브랜치 하나의 본문을 레코드로 만든다."""
    dropped: Counter[str] = Counter()
    records: list[dict[str, object]] = []
    for name in sorted(files):
        sections, info = parse_file(name, files[name], dropped)
        stem = Path(name).stem
        n = 0
        for section in sections:
            text = section.text()
            if not text:
                continue
            records.append({
                "id": stem if n == 0 else f"{stem}-{n}",
                "source": "kanripo",
                "country": "shared",
                "book": book_id,
                "title": info.get("title", ""),
                "edition": info.get("edition", ""),
                "branch": branch,
                "juan": section.juan,
                "section": classify_section(section.juan),
                "text": text,
            })
            n += 1
    return records, dropped


def extract_book(repo: Path) -> dict[str, object]:
    """책 한 권을 뽑는다. master에 본문이 없으면 다른 판본을 본다."""
    book_id = repo.name.removesuffix(".git")
    for branch in ["master", *list_branches(repo)]:
        files = read_branch(repo, branch)
        if not files:
            continue
        records, dropped = extract_branch(book_id, branch, files)
        if records:
            return {"book": book_id, "branch": branch, "records": records, "dropped": dict(dropped)}
    return {"book": book_id, "branch": "", "records": [], "dropped": {}}


def main() -> int:
    """명령줄 진입점."""
    parser = argparse.ArgumentParser(description="Kanripo 본문에서 한자만 뽑기")
    parser.add_argument("--input", type=Path, default=Path("data/vintage/raw/kanripo"))
    parser.add_argument("--output", type=Path, default=Path("data/vintage/interim/kanripo_hanja.jsonl"))
    parser.add_argument("--workers", type=int, default=6)
    parser.add_argument("--limit", type=int, default=0, help="앞에서부터 이만큼만 (0=전부)")
    parser.add_argument("--books", nargs="*", default=[], help="이 번호의 책만")
    args = parser.parse_args()

    repos = sorted(args.input.glob("KR*.git"))
    if args.books:
        repos = [r for r in repos if r.name.removesuffix(".git") in set(args.books)]
    if args.limit:
        repos = repos[: args.limit]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    part = args.output.with_suffix(".jsonl.part")

    dropped: Counter[str] = Counter()
    by_section: Counter[str] = Counter()
    chars: Counter[str] = Counter()
    empty: list[str] = []
    other_branch: list[str] = []
    n_records = note_chars = 0
    start = time.time()
    with ProcessPoolExecutor(args.workers) as pool, part.open("w", encoding="utf-8", newline="\n") as fout:
        for i, book in enumerate(pool.map(extract_book, repos, chunksize=4), 1):
            dropped.update(book["dropped"])
            if not book["records"]:
                empty.append(book["book"])
            elif book["branch"] != "master":
                other_branch.append(f"{book['book']}({book['branch']})")
            for record in book["records"]:
                text = record["text"]
                n_han = len(text) - text.count("(") - text.count(")")
                by_section[record["section"]] += n_han
                note_chars += sum(len(m) - 1 for m in re.findall(r"\([^)]*", text))
                chars.update(text)
                n_records += 1
                fout.write(json.dumps(record, ensure_ascii=False) + "\n")
            if i % 500 == 0 or i == len(repos):
                print(f"{i}/{len(repos)}종 {sum(by_section.values()):,}자 {time.time() - start:.0f}초", flush=True)
    part.replace(args.output)

    chars.pop("(", None), chars.pop(")", None)
    total_in, total_out = dropped.pop("입력", 0), sum(by_section.values())
    print(f"책 {len(repos):,}종 → 구역 {n_records:,}개 (본문이 없는 책 {len(empty)}종)")
    print(f"한자 {total_in:,} → {total_out:,}자, 글자 종류 {len(chars):,}")
    print(f"  그중 작은 주: {note_chars:,}자")
    for name, n in by_section.most_common():
        print(f"  구역 · {name}: {n:,}자")
    for name, n in dropped.most_common():
        print(f"  뺌 · {name}: {n:,}자")
    if empty:
        print("본문이 없는 책:", " ".join(empty))
    if other_branch:
        print("master 대신 다른 판본을 쓴 책:", " ".join(other_branch))
    print(f"→ {args.output} ({args.output.stat().st_size / 1e6:.0f}MB)")
    if total_in - sum(dropped.values()) != total_out:
        print("오류: 뺀 글자 수의 합이 맞지 않습니다.")
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
