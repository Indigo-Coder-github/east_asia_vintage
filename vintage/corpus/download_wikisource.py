"""중국어 위키문헌(zh.wikisource.org)에서 명말 역사서를 받는다.

Kanripo에 거의 없는 명청교체기를 보충하는 자료다(DESIGN §8.1). 위키문헌에는 근대 문헌이
섞여 있으므로 아래 `BOOKS`에 적은 책만 받는다. 책마다 파일 하나(`<이름>.jsonl`, 한 줄이
한 쪽)로 위키 원문을 그대로 저장하고, 출처는 `sources.json`에 모은다. 이미 받은 책은 건너뛴다.

실행 (레포 루트에서):
    python vintage/corpus/download_wikisource.py
    python vintage/corpus/download_wikisource.py --only guoque
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path

API = "https://zh.wikisource.org/w/api.php"
LICENSE = "CC BY-SA 4.0 (본문은 퍼블릭 도메인)"
USER_AGENT = "corpus-fetcher/1.0"


@dataclass(frozen=True)
class Book:
    """받을 책 한 종.

    `completed`는 늦어도 이 해에는 완성됐다고 보는 연도, `basis`는 그 근거다.
    근거는 모두 확인 전이며, 컷오프를 적용하기 전에 확인해야 한다.
    """

    title: str
    author: str
    completed: int | None
    basis: str
    pages: tuple[str, ...] = ()  # 쪽 제목이 정확히 같은 것
    prefixes: tuple[str, ...] = ()  # 이 글자로 시작하는 쪽 전부


def simple(title: str, author: str, completed: int | None, basis: str) -> Book:
    """본문이 `제목` 쪽과 `제목/…` 쪽에 있는 책."""
    return Book(title, author, completed, basis, (title,), (title + "/",))


MING_SHILU_KINGS = ("太祖高", "太宗文", "仁宗昭", "宣宗章", "英宗睿", "憲宗純", "孝宗敬", "武宗毅",
                    "世宗肅", "穆宗莊", "神宗顯", "光宗貞", "熹宗悊")
BOOKS: dict[str, Book] = {
    # 명나라의 멸망과 남명
    # 行朝錄 · 崇禎實錄 · 揚州十日記는 위키문헌에 목차나 앞부분만 있어 뺐다
    "guoque": simple("國榷", "談遷", 1657, "저자 사망"),
    "zhuozhongzhi": simple("酌中志", "劉若愚", 1641, "저술 시기로 알려짐"),
    "sanchao_liaoshi": simple("三朝遼事實錄", "王在晉", 1643, "저자 사망"),
    "xingcunlu": simple("幸存錄", "夏允彝", 1645, "저자 사망"),
    "xu_xingcunlu": simple("續幸存錄", "夏完淳", 1647, "저자 사망"),
    "xianbo_zhishi": simple("先撥志始", "文秉", 1669, "저자 사망"),
    "liehuang_xiaozhi": simple("烈皇小識", "文秉", 1669, "저자 사망"),
    "mingji_beilue": simple("明季北略", "計六奇", 1671, "서문 연도로 알려짐"),
    "mingji_nanlue": simple("明季南略", "計六奇", 1671, "서문 연도로 알려짐"),
    "luqiao_jiwen": simple("鹿樵紀聞", "吳偉業 (이견 있음)", None, "저자가 확실하지 않음"),
    "yongli_shilu": simple("永曆實錄", "王夫之", 1692, "저자 사망"),
    "hongguang_shilu": simple("弘光實錄鈔", "黃宗羲", 1695, "저자 사망"),
    "shigui_houji": simple("石匱書後集", "張岱", None, "저자 사망 연도에 이견이 있음"),
    "chongzhen_yilu": simple("崇禎遺錄", "王世德", None, "연도 모름"),
    "chongzhen_changbian": simple("崇禎長編", "汪楫", None, "연도 모름"),
    "jiading_tucheng": simple("嘉定屠城紀略", "朱子素", None, "연도 모름"),
    "dongnan_jishi": simple("東南紀事", "邵廷采", 1711, "저자 사망"),
    "sanfan_jishi": simple("三藩紀事本末", "楊陸榮", 1717, "서문 연도로 알려짐"),
    # 명실록은 위키문헌에 일부만 있다 (명말 부분은 거의 없음)
    "ming_shilu": Book(
        "明實錄", "", 1644, "명나라 때 편찬", (),
        ("明實錄/", *(f"大明{king}皇帝實錄" for king in MING_SHILU_KINGS)),
    ),
}


class WikiApi:
    """요청 사이를 띄우고, 거절당하면 기다렸다가 다시 시도하는 API 접속기."""

    def __init__(self, delay: float, retries: int) -> None:
        self.delay = delay
        self.retries = retries

    def get(self, params: dict[str, str]) -> dict:
        """요청 한 번의 결과를 돌려준다. 끝내 실패하면 RuntimeError를 낸다."""
        query = {"format": "json", "formatversion": "2", "maxlag": "5", **params}
        request = urllib.request.Request(
            f"{API}?{urllib.parse.urlencode(query)}", headers={"User-Agent": USER_AGENT},
        )
        error = ""
        for attempt in range(self.retries + 1):
            time.sleep(self.delay)
            wait = 5 * 2**attempt
            try:
                with urllib.request.urlopen(request, timeout=60) as response:
                    result = json.load(response)
                if "error" not in result:
                    return result
                error = result["error"].get("code", "알 수 없는 오류")
                if error != "maxlag":
                    break
            except urllib.error.HTTPError as e:
                error = f"HTTP {e.code}"
                if e.code not in (429, 500, 502, 503, 504):
                    break
                retry_after = e.headers.get("Retry-After", "")
                wait = max(wait, int(retry_after) if retry_after.isdigit() else 0)
            except (OSError, ValueError) as e:
                error = repr(e)[:200]
            if attempt < self.retries:
                time.sleep(wait)
        raise RuntimeError(error)

    def fetch_pages(self, selector: dict[str, str]) -> dict[int, dict[str, object]]:
        """고른 쪽의 원문을 모두 읽는다. 넘겨주기(redirect) 쪽은 뺀다."""
        base = {
            "action": "query", "prop": "revisions",
            "rvprop": "ids|timestamp|content", "rvslots": "main", **selector,
        }
        pages: dict[int, dict[str, object]] = {}
        cont: dict[str, str] = {}
        while True:
            result = self.get({**base, **cont})
            for page in result.get("query", {}).get("pages", []):
                if page.get("missing") or not page.get("revisions"):
                    continue
                revision = page["revisions"][0]
                pages[page["pageid"]] = {
                    "pageid": page["pageid"], "revid": revision["revid"],
                    "timestamp": revision["timestamp"], "title": page["title"],
                    "wikitext": revision["slots"]["main"]["content"],
                }
            if "continue" not in result:
                return pages
            cont = result["continue"]


def fetch_book(api: WikiApi, book: Book) -> list[dict[str, object]]:
    """책 한 종의 쪽을 모두 읽어 제목 순으로 돌려준다."""
    pages: dict[int, dict[str, object]] = {}
    if book.pages:
        pages |= api.fetch_pages({"titles": "|".join(book.pages), "redirects": "1"})
    for prefix in book.prefixes:
        pages |= api.fetch_pages({
            "generator": "allpages", "gapprefix": prefix,
            "gapfilterredir": "nonredirects", "gaplimit": "25",
        })
    return sorted(pages.values(), key=lambda p: str(p["title"]))


def main() -> int:
    """명령줄 진입점."""
    parser = argparse.ArgumentParser(description="위키문헌에서 명말 역사서 받기")
    parser.add_argument("--out", type=Path, default=Path("data/vintage/raw/wikisource"))
    parser.add_argument("--only", nargs="*", choices=sorted(BOOKS), help="이 책만 받는다")
    parser.add_argument("--delay", type=float, default=2.0, help="요청 사이의 간격(초)")
    parser.add_argument("--retries", type=int, default=4)
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    index_path = args.out / "sources.json"
    index: dict[str, dict] = json.loads(index_path.read_text(encoding="utf-8")) if index_path.exists() else {}
    api = WikiApi(args.delay, args.retries)
    failed = 0
    for key in args.only or BOOKS:
        book = BOOKS[key]
        target = args.out / f"{key}.jsonl"
        if target.exists() and key in index:
            print(f"건너뜀 {book.title}")
            continue
        try:
            pages = fetch_book(api, book)
        except RuntimeError as e:
            failed += 1
            print(f"실패 {book.title}: {e}", flush=True)
            continue
        if not pages:
            failed += 1
            print(f"실패 {book.title}: 쪽을 찾지 못함", flush=True)
            continue
        part = target.with_suffix(".jsonl.part")
        with part.open("w", encoding="utf-8") as f:
            for page in pages:
                f.write(json.dumps(page, ensure_ascii=False) + "\n")
        part.replace(target)
        index[key] = {
            "title": book.title, "author": book.author,
            "completed": book.completed, "completed_basis": book.basis, "completed_verified": False,
            "license": LICENSE, "url": f"https://zh.wikisource.org/wiki/{urllib.parse.quote(book.title)}",
            "downloaded": date.today().isoformat(), "pages": len(pages),
        }
        index_path.write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
        size = sum(len(str(p["wikitext"])) for p in pages)
        print(f"받음 {book.title}: {len(pages)}쪽, 원문 {size:,}자", flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
