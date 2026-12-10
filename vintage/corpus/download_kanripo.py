"""Kanripo 본문 저장소를 받는다.

책 목록(`data/vintage/kanripo_books.csv`)에서 본문이 있고 불교(KR6)가 아닌 책을
GitHub `kanripo` 조직에서 bare clone으로 받는다. 판본이 브랜치(WYG, SBCK 등)로
나뉘어 있어 모든 브랜치를 받되, 이력은 최신 커밋만 받는다(depth 1).

- 이미 받은 책은 건너뛰므로, 중간에 멈추면 같은 명령을 다시 실행하면 된다.
- 다 받으면 책마다 판본·커밋·본문 크기를 `manifest.jsonl`에 적는다.

실행 (레포 루트에서):
    python vintage/corpus/download_kanripo.py
    python vintage/corpus/download_kanripo.py --limit 10      # 시험
    python vintage/corpus/download_kanripo.py --manifest-only # 목록만 다시 만들기
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

BASE_URL = "https://github.com/kanripo"
ID_PATTERN = re.compile(r"KR[1-5][a-z]\d{4}")
# 로그인 정보를 보내거나 묻지 않는다. exFAT에는 소유자 정보가 없어 safe.directory도 필요하다.
GIT = ["git", "-c", "credential.helper=", "-c", "safe.directory=*"]
GIT_ENV = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}


def load_book_ids(csv_path: Path) -> list[str]:
    """책 목록에서 본문이 있고 불교가 아닌 책의 번호를 읽는다."""
    with csv_path.open(encoding="utf-8-sig", newline="") as f:
        ids = [r["번호"] for r in csv.DictReader(f) if r["본문"] == "있음" and r["부"] != "佛"]
    bad = [i for i in ids if not ID_PATTERN.fullmatch(i)]
    if bad:
        raise ValueError(f"책 번호 형식이 다름: {bad[:5]}")
    return sorted(set(ids))


def run_git(args: list[str], timeout: int = 900) -> subprocess.CompletedProcess[str]:
    """git을 실행하고 결과를 돌려준다."""
    return subprocess.run(
        GIT + args, env=GIT_ENV, capture_output=True, stdin=subprocess.DEVNULL,
        encoding="utf-8", errors="replace", timeout=timeout,
    )


def remove_dir(path: Path) -> None:
    """읽기 전용 파일이 섞인 폴더를 지운다 (Windows의 git pack 파일)."""

    def make_writable(func, target, _exc) -> None:
        os.chmod(target, stat.S_IWRITE)
        func(target)

    if path.exists():
        shutil.rmtree(path, onerror=make_writable)


def clone_book(book_id: str, out_dir: Path, retries: int, stop: threading.Event) -> tuple[str, str]:
    """책 한 권을 받는다. (상태, 오류 내용)을 돌려준다."""
    dest = out_dir / f"{book_id}.git"
    if dest.exists():
        return "skip", ""
    part = out_dir / f"{book_id}.git.part"
    error = ""
    for attempt in range(retries + 1):
        if stop.is_set():
            return "stopped", ""
        try:
            remove_dir(part)
            result = run_git([
                "clone", "--quiet", "--bare", "--depth", "1", "--no-single-branch",
                "--template=", f"{BASE_URL}/{book_id}", str(part),
            ])
            if result.returncode == 0:
                part.rename(dest)
                return "ok", ""
            error = result.stderr.strip()[-300:]
            # 저장소가 없으면 로그인을 요구한다. 다시 시도해도 같다.
            if "could not read Username" in error or "not found" in error.lower():
                return "missing", error
        except (subprocess.TimeoutExpired, OSError) as e:
            error = repr(e)[:300]
        if attempt < retries:
            stop.wait(5 * 2**attempt)
    return "fail", error


def download(ids: list[str], out_dir: Path, workers: int, retries: int, max_fail: int) -> list[dict[str, str]]:
    """여러 권을 동시에 받는다. 실패가 연달아 max_fail번 나오면 멈춘다."""
    stop = threading.Event()
    counts: Counter[str] = Counter()
    problems: list[dict[str, str]] = []
    streak = 0
    start = time.time()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(clone_book, i, out_dir, retries, stop): i for i in ids}
        for n, future in enumerate(as_completed(futures), 1):
            book_id = futures[future]
            status, error = future.result()
            counts[status] += 1
            if status in ("fail", "missing"):
                problems.append({"id": book_id, "status": status, "error": error})
                print(f"[{status}] {book_id}: {error}", flush=True)
            if status == "fail":
                streak += 1
                if streak >= max_fail and not stop.is_set():
                    print(f"연달아 {streak}번 실패해서 멈춥니다.", flush=True)
                    stop.set()
            elif status == "ok":
                streak = 0
            if n % 200 == 0 or n == len(ids):
                print(f"{n}/{len(ids)} {dict(counts)} {time.time() - start:.0f}초", flush=True)
    return problems


def inspect_book(book_id: str, out_dir: Path) -> dict[str, object]:
    """받은 책의 판본(브랜치), 커밋, master 본문의 크기와 저본을 읽는다."""
    repo = str(out_dir / f"{book_id}.git")
    record: dict[str, object] = {"id": book_id}
    refs = run_git(["-C", repo, "for-each-ref", "--format=%(refname:short) %(objectname)", "refs/heads"])
    branches = dict(line.split() for line in refs.stdout.splitlines())
    record["branches"] = branches
    if refs.returncode != 0 or "master" not in branches:
        record["error"] = (refs.stderr.strip() or "master 브랜치 없음")[:300]
        return record
    tree = run_git(["-C", repo, "ls-tree", "-r", "-l", "master"])
    sizes = [
        int(line.split("\t")[0].split()[3])
        for line in tree.stdout.splitlines()
        if line.split("\t")[1].endswith(".txt")
    ]
    record["txt_files"] = len(sizes)
    record["txt_bytes"] = sum(sizes)
    grep = run_git(["-C", repo, "grep", "-h", "BASEEDITION", "master", "--", "*.txt"])
    editions = Counter(line.split()[-1] for line in grep.stdout.splitlines())
    record["base_edition"] = editions.most_common(1)[0][0] if editions else ""
    if tree.returncode != 0 or not sizes:
        record["error"] = (tree.stderr.strip() or "본문 txt 없음")[:300]
    return record


def build_manifest(ids: list[str], out_dir: Path, workers: int) -> list[dict[str, object]]:
    """받은 책의 목록을 `manifest.jsonl`로 저장한다."""
    have = [i for i in ids if (out_dir / f"{i}.git").exists()]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        records = list(pool.map(lambda i: inspect_book(i, out_dir), have))
    with (out_dir / "manifest.jsonl").open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    return records


def main() -> int:
    """명령줄 진입점."""
    parser = argparse.ArgumentParser(description="Kanripo 본문 저장소 받기 (KR1–KR5)")
    parser.add_argument("--books", type=Path, default=Path("data/vintage/kanripo_books.csv"))
    parser.add_argument("--out", type=Path, default=Path("data/vintage/raw/kanripo"))
    parser.add_argument("--workers", type=int, default=4, help="동시에 받는 수")
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--max-fail", type=int, default=20, help="연달아 이만큼 실패하면 멈춘다")
    parser.add_argument("--limit", type=int, default=0, help="앞에서부터 이만큼만 받는다 (0=전부)")
    parser.add_argument("--manifest-only", action="store_true", help="받지 않고 목록만 다시 만든다")
    args = parser.parse_args()

    ids = load_book_ids(args.books)
    if args.limit:
        ids = ids[: args.limit]
    args.out.mkdir(parents=True, exist_ok=True)
    print(f"대상 {len(ids)}종 → {args.out}", flush=True)

    problems = []
    if not args.manifest_only:
        problems = download(ids, args.out, args.workers, args.retries, args.max_fail)
        with (args.out / "problems.jsonl").open("w", encoding="utf-8") as f:
            for problem in problems:
                f.write(json.dumps(problem, ensure_ascii=False) + "\n")

    records = build_manifest(ids, args.out, args.workers)
    broken = [r for r in records if "error" in r]
    total = sum(int(r.get("txt_bytes", 0)) for r in records)
    print(f"받음 {len(records)}/{len(ids)}종 · 문제 {len(problems)} · 점검 실패 {len(broken)} · master 본문 {total / 1e9:.2f}GB")
    print("저본:", dict(Counter(str(r.get("base_edition", "")) for r in records).most_common(10)))
    for r in broken[:20]:
        print("  점검 실패:", r["id"], r["error"])
    return 0 if len(records) == len(ids) and not broken else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
