"""위키문헌(OpenGuji)에서 고른 책의 한자를 뽑는다.

고르는 책 (`survey_openguji.py` · `find_wikisource_copies.py` 결과에서, 2026-12-14 사용자 요청)
- 묶음 1: 殆知阁 후보 중 위키문헌에 분량이 맞는 번체본이 있는 71권 (`daizhige_candidates_ws.csv`,
  위키문헌 바이트/3 ÷ 殆知阁 한자 수가 0.6–2.5). 시대 · 연도 · 꼬리표는 그 표의 것을 쓴다
- 묶음 2–5: `openguji_candidates.csv`에서
  - 2: 일본, 명 이전 시기 (六國史 · 延喜式 · 古事記 · 吾妻鏡 등)
  - 3: 중국, 명
  - 4: 조선 · 고려, 컷오프 전 (명 이전 · 명 · 청초)
  - 5: 중국, 청초 (완성 연도 확인 전)
- 시대 · 연도는 모두 제목으로 나눈 추정이다. 컷오프는 코퍼스 정리 단계에서 다시 거른다

출력
- `data/vintage/interim/openguji_hanja.jsonl`: 위키문헌 쪽 하나가 한 줄
  - `id`(`og_<pageid>`) · `source`(wikisource) · `via`(OpenGuji 저장소@버전) · `country`(shared/edo/joseon)
  - `book` · `title`(쪽 제목) · `group` · `era` · `year` · `section`(提要 · 考證 · 本文) · `quality_tier` · `revid` · `text`
- `data/vintage/openguji_selection.csv`: 책 하나가 한 줄. 쪽수 · 글자 수 · 간체 비율 · 提要 글자 수 · 남긴 주와 뺀 주의 수
  - `간체비율`: 간체 글자 / (간체 + 번체 글자). 위키문헌에 간체로 입력된 책은 1에 가깝다. 번체 책도 于 · 后 · 里 같은
    글자 때문에 0.05–0.1쯤 나오고, 일본 신자체(国 · 学 등)로 입력된 일본 책은 0.1–0.3쯤 나온다

`text`에는 한자와 작은 주의 괄호 `(` `)`만 남긴다 (Kanripo 추출본과 같다).
- 작은 주: OpenGuji가 떼어 둔 `inline_note`를 제자리에 `( )`로 다시 끼운다. 본문 안의 `（ ）`도 작은 주로 본다
  - 현대 편집자의 교감 주는 뺀다: `據…補` · `據…改` 꼴, `原本…`(原本闕 · 原本「…」 등) · `原作「…」` 꼴 (`EDITORIAL`)
  - 괄호가 겹치면 바깥 것만 남기고, 짝이 없는 `)`는 버리고, 닫히지 않은 `(`는 블록 끝에서 닫는다
- `footnote`(교감기) · `variant_char`(글자 고침 기록)는 현대 편집자의 것이라 뺀다. 본문은 고친 글자를 따른다
- 사고전서본의 권 머리줄 `欽定四庫全書`는 뺀다
- 사고전서본(책 이름에 `四庫全書本`)의 提要(`臣等謹案`…`恭校上`)는 청 편찬관이 1770–80년대에 쓴 글이라
  따로 떼어 `section`을 提要로 적는다 (id 끝에 `_提要`). 빼는 것은 코퍼스 정리 단계에서 한다
- 간체는 바꾸지 않는다. 책마다 `간체비율`을 재어 두고, 높은 책은 코퍼스 정리 단계에서 다룬다

실행 (레포 루트에서):
    python vintage/corpus/extract_openguji.py
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from survey_daizhige import HAN, S2T, T2S

EDITORIAL = re.compile(r"^(據[^（）()]{1,20}[補改刪增]|原本|原作[「『]|原文[「『])")
TIYAO = re.compile(r"臣等謹案.*?恭校上")
SIKU_HEAD = "欽定四庫全書"
OPEN, CLOSE = "（(", "）)"
COUNTRY = {"C": "shared", "J": "edo", "K": "joseon"}


@dataclass(frozen=True)
class Pick:
    """고른 책 하나."""

    book: str
    group: str
    country: str
    era: str
    year: str
    tags: str


def select(ws_csv: Path, cand_csv: Path) -> dict[str, Pick]:
    """묶음 1–5의 책을 고른다. 책 이름(OpenGuji `book_title`) → Pick."""
    picks: dict[str, Pick] = {}
    with ws_csv.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            t = r["위키문헌"]
            if not t or t.startswith("?") or not r["바이트"] or not r["한자"]:
                continue
            if 0.6 <= int(r["바이트"]) / 3 / int(r["한자"]) <= 2.5:
                country = "joseon" if "K" in r["꼬리표"] else "shared"
                picks[t] = Pick(t, "1", country, r["시대"], r["연도"], r["꼬리표"])
    rules = {("J", "S"): "2", ("C", "M"): "3", ("K", "S"): "4", ("K", "M"): "4", ("K", "E"): "4", ("C", "E"): "5"}
    with cand_csv.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            g = rules.get((r["나라"], r["시대"]))
            if g and r["책"] not in picks:
                picks[r["책"]] = Pick(r["책"], g, COUNTRY[r["나라"]], r["시대"], r["연도"], r["꼬리표"])
    return picks


def block_text(blk: dict, stats: Counter) -> str:
    """블록 하나를 한자와 `( )`만 남긴 글로 바꾼다."""
    text = (blk.get("text") or "").replace(SIKU_HEAD, "")
    notes = sorted((a for a in blk.get("annotations") or [] if a.get("ann_type") == "inline_note"),
                   key=lambda a: a.get("offset", 0))
    for a in blk.get("annotations") or []:
        if a.get("ann_type") != "inline_note":
            stats[a.get("ann_type", "?")] += 1
    pieces: list[str] = []
    prev = 0
    for a in notes:
        off = min(max(a.get("offset", 0), prev), len(text))
        pieces.append(text[prev:off])
        pieces.append("（" + (a.get("text") or "") + "）")
        prev = off
    pieces.append(text[prev:])
    raw = "".join(pieces)

    # 괄호 한 무리(바깥 괄호 기준)씩 모아, 교감 주면 통째로 버린다.
    out: list[str] = []
    group: list[str] = []
    depth = 0

    def close_group() -> None:
        content = "".join(group).lstrip("（(")
        han = "".join(c for c in content if HAN.fullmatch(c))
        if EDITORIAL.search(content):
            stats["교감주"] += 1
        elif han:
            stats["작은주"] += 1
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
        elif HAN.fullmatch(ch):
            out.append(ch)
    if depth:
        close_group()
    return "".join(out)


def section_of(title: str) -> str:
    """쪽 제목으로 구역 종류를 정한다."""
    last = title.rsplit("/", 1)[-1]
    if "提要" in last:
        return "提要"
    if "考證" in last or "考证" in last:
        return "考證"
    return "本文"


def extract_file(args: tuple[str, list[str]]) -> tuple[list[dict], dict[str, Counter]]:
    """parquet 파일 하나에서 고른 책의 쪽을 뽑는다."""
    path, names = args
    cols = ["pageid", "revid", "title", "book_title", "quality_tier", "blocks_json"]
    t = pq.read_table(path, columns=cols)
    t = t.filter(pc.is_in(t["book_title"], value_set=pa.array(names)))
    rows: list[dict] = []
    stats: dict[str, Counter] = {}
    for r in t.to_pylist():
        st = stats.setdefault(r["book_title"], Counter())
        texts = [block_text(b, st) for b in json.loads(r["blocks_json"])]
        text = "".join(texts)
        if not text:
            continue
        base = {"pageid": r["pageid"], "revid": r["revid"], "title": r["title"], "book": r["book_title"],
                "quality_tier": r["quality_tier"]}
        if "四庫全書本" in r["book_title"]:
            tiyao = TIYAO.findall(text)
            if tiyao:
                text = TIYAO.sub("", text)
                rows.append({**base, "id_suffix": "_提要", "section": "提要", "text": "".join(tiyao)})
                st["提要"] += sum(len(t) for t in tiyao)
        if text:
            rows.append({**base, "id_suffix": "", "section": section_of(r["title"]), "text": text})
    return rows, stats


def main() -> None:
    """고른 책을 뽑아 쓴다."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--parquet", type=Path, default=Path("data/vintage/raw/openguji/parquet"))
    p.add_argument("--source-json", type=Path, default=Path("data/vintage/raw/openguji/source.json"))
    p.add_argument("--ws-csv", type=Path, default=Path("data/vintage/daizhige_candidates_ws.csv"))
    p.add_argument("--cand-csv", type=Path, default=Path("data/vintage/openguji_candidates.csv"))
    p.add_argument("--out", type=Path, default=Path("data/vintage/interim/openguji_hanja.jsonl"))
    p.add_argument("--summary", type=Path, default=Path("data/vintage/openguji_selection.csv"))
    p.add_argument("--workers", type=int, default=6)
    a = p.parse_args()

    picks = select(a.ws_csv, a.cand_csv)
    src = json.loads(a.source_json.read_text(encoding="utf-8"))
    via = f"{src['repo_id']}@{src['revision'][:12]}"
    names = sorted(picks)
    files = sorted(str(f) for f in a.parquet.glob("guji_*.parquet"))

    pages: list[dict] = []
    stats: dict[str, Counter] = {}
    with ProcessPoolExecutor(a.workers) as ex:
        for rows, st in ex.map(extract_file, [(f, names) for f in files]):
            pages.extend(rows)
            for k, c in st.items():
                stats.setdefault(k, Counter()).update(c)
    pages.sort(key=lambda r: (picks[r["book"]].group, r["book"], r["title"]))

    a.out.parent.mkdir(parents=True, exist_ok=True)
    per_book: dict[str, Counter] = {}
    with a.out.open("w", encoding="utf-8") as f:
        for r in pages:
            pk = picks[r["book"]]
            rec = {"id": f"og_{r['pageid']}{r['id_suffix']}", "source": "wikisource", "via": via, "country": pk.country,
                   "book": r["book"], "title": r["title"], "group": pk.group, "era": pk.era, "year": pk.year,
                   "section": r["section"], "quality_tier": r["quality_tier"], "revid": r["revid"],
                   "text": r["text"]}
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            c = per_book.setdefault(r["book"], Counter())
            han = r["text"].replace("(", "").replace(")", "")
            c["쪽"] += 1
            c["한자"] += len(han)
            c["간체"] += sum(1 for ch in han if S2T[ord(ch)] != ch)
            c["번체"] += sum(1 for ch in han if T2S[ord(ch)] != ch)

    out_rows = []
    for name in names:
        pk, c, st = picks[name], per_book.get(name, Counter()), stats.get(name, Counter())
        sd = c["간체"] + c["번체"]
        out_rows.append({"책": name, "묶음": pk.group, "country": pk.country, "시대": pk.era, "연도": pk.year,
                         "꼬리표": pk.tags, "쪽": c["쪽"], "한자": c["한자"],
                         "간체비율": round(c["간체"] / sd, 4) if sd else "",
                         "提要": st["提要"], "작은주": st["작은주"], "뺀_교감주": st["교감주"], "뺀_footnote": st["footnote"],
                         "뺀_variant_char": st["variant_char"]})
    out_rows.sort(key=lambda r: (r["묶음"], -r["한자"]))
    with a.summary.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(out_rows[0]))
        w.writeheader()
        w.writerows(out_rows)

    missing = [r["책"] for r in out_rows if not r["쪽"]]
    by_group = Counter()
    for r in out_rows:
        by_group[r["묶음"]] += r["한자"]
    print(f"쪽 {len(pages):,}, 책 {len(out_rows) - len(missing)}/{len(out_rows)}, 한자 {sum(by_group.values()) / 1e4:,.0f}만 → {a.out}")
    print("묶음별 한자(만):", {g: round(n / 1e4) for g, n in sorted(by_group.items())})
    if missing:
        print("쪽을 못 찾은 책:", missing)


if __name__ == "__main__":
    main()
