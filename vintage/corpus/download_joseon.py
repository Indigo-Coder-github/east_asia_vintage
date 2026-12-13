"""공공데이터포털(data.go.kr)에서 실록 외의 조선 사료 원문을 받는다.

로그인 없이 받을 수 있는 파일데이터만 다룬다. 책마다 폴더 하나를 만들고, 받은 파일과
출처(`source.json`)를 함께 둔다. 이미 받은 책은 건너뛴다.

실행 (레포 루트에서):
    python vintage/corpus/download_joseon.py
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date
from http.cookiejar import CookieJar
from pathlib import Path

PORTAL = "https://www.data.go.kr"
# 폴더 이름: (공공데이터포털 번호, 책 이름, 제공 기관, 이용 조건)
KOGL1 = "공공누리 1유형(출처표시), 인공지능 학습용"
FREE = "이용허락범위 제한 없음"
BOOKS: dict[str, tuple[str, str, str, str]] = {
    "samguk_sagi": ("15053635", "삼국사기", "국사편찬위원회", KOGL1),
    "samguk_yusa": ("15053634", "삼국유사", "국사편찬위원회", KOGL1),
    "goryeosa": ("15053637", "고려사", "국사편찬위원회", KOGL1),
    "goryeosa_jeoryo": ("15115521", "고려사절요", "국사편찬위원회", KOGL1),
    "yeoji_seungnam": ("15141472", "신증동국여지승람", "한국고전번역원", FREE),
    # 2026-12-13 추가. 컷오프 뒤에 완성된 책도 섞여 있다. 고르는 것은 코퍼스 정리 단계에서 한다.
    "bibyeonsa_deungnok": ("15053636", "비변사등록", "국사편찬위원회", KOGL1),
    "seungjeongwon_ilgi": ("15064218", "승정원일기", "국사편찬위원회", KOGL1),
    "yeolseong_jijang_tonggi": ("15141452", "열성지장통기", "한국고전번역원", FREE),
    "seja_haengjeok": ("15141458", "세자행적", "한국고전번역원", FREE),
    "jongban_haengjeok": ("15141460", "종반행적", "한국고전번역원", FREE),
    "gukjo_inmulgo": ("15141464", "국조인물고", "한국고전번역원", FREE),
    "inmulgo": ("15141467", "인물고", "한국고전번역원", FREE),
    "yeongnam_inmulgo": ("15141469", "영남인물고", "한국고전번역원", FREE),
    "donghyeon_juui": ("15141470", "동현주의", "한국고전번역원", FREE),
    "dongguk_yeojiji": ("15141473", "동국여지지", "한국고전번역원", FREE),
    "yeoji_doseo": ("15141474", "여지도서", "한국고전번역원", FREE),
    "yeodo_biji": ("15141476", "여도비지", "한국고전번역원", FREE),
    "daedong_jiji": ("15141477", "대동지지", "한국고전번역원", FREE),
    "yeojae_chwaryo": ("15141479", "여재촬요", "한국고전번역원", FREE),
}


def make_opener() -> urllib.request.OpenerDirector:
    """쿠키를 유지하는 접속기를 만든다."""
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar()))
    opener.addheaders = [("User-Agent", "Mozilla/5.0")]
    return opener


def download_book(opener: urllib.request.OpenerDirector, key: str, out_dir: Path) -> Path:
    """책 한 종을 받아 저장하고 파일 경로를 돌려준다."""
    number, title, provider, terms = BOOKS[key]
    page_url = f"{PORTAL}/data/{number}/fileData.do"
    page = opener.open(page_url, timeout=60).read().decode("utf-8")
    found = re.search(rf"fn_fileDataDown\('{number}', '([^']+)'", page)
    if not found:
        raise RuntimeError("내려받기 버튼을 찾지 못함")

    query = urllib.parse.urlencode({
        "publicDataPk": number, "publicDataDetailPk": found[1],
        "publicDataTyCode": "PR0051", "fileDetailSn": "1", "atchFileId": "",
    })
    info = json.load(opener.open(f"{PORTAL}/tcs/dss/selectFileDataDownload.do?{query}", timeout=60))
    if not info.get("status"):
        raise RuntimeError(f"포털이 거절함: {info.get('error')}")

    file_name = Path(info["fileDataRegistVO"]["orginlFileNm"]).name
    query = urllib.parse.urlencode({
        "atchFileId": info["atchFileId"], "fileDetailSn": info["fileDetailSn"], "insertDataPrcus": "N",
    })
    book_dir = out_dir / key
    book_dir.mkdir(parents=True, exist_ok=True)
    target = book_dir / file_name
    part = book_dir / (file_name + ".part")
    with opener.open(f"{PORTAL}/cmm/cmm/fileDownload.do?{query}", timeout=300) as response, part.open("wb") as f:
        if "text/html" in response.headers.get("Content-Type", ""):
            raise RuntimeError("파일 대신 웹페이지가 옴")
        while chunk := response.read(1 << 20):
            f.write(chunk)
    part.replace(target)
    source = {
        "title": title, "provider": provider, "terms": terms, "url": page_url,
        "version": info["dataSetFileDetailInfo"]["dataNm"], "downloaded": date.today().isoformat(),
        "file": file_name, "bytes": target.stat().st_size,
    }
    (book_dir / "source.json").write_text(json.dumps(source, ensure_ascii=False, indent=2), encoding="utf-8")
    return target


def main() -> int:
    """명령줄 진입점."""
    parser = argparse.ArgumentParser(description="공공데이터포털에서 조선 사료 원문 받기")
    parser.add_argument("--out", type=Path, default=Path("data/vintage/raw/joseon"))
    args = parser.parse_args()

    opener = make_opener()
    failed = 0
    for key, (_, title, _, _) in BOOKS.items():
        if (args.out / key / "source.json").exists():
            print(f"건너뜀 {title}")
            continue
        try:
            path = download_book(opener, key, args.out)
            print(f"받음 {title}: {path} ({path.stat().st_size / 1e6:.1f}MB)", flush=True)
        except (OSError, RuntimeError, KeyError, ValueError) as e:
            failed += 1
            print(f"실패 {title}: {e}", flush=True)
        time.sleep(2)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
