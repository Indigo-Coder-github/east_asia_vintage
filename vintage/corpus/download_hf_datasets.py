"""허깅페이스에 올라온 한문 데이터셋을 받는다.

받는 것 (`--only`로 골라 받을 수 있다)
- `openguji`: `beibeifeng/open-chinese-guji-structured` (CC BY-SA 4.0)
  - 중국어 위키문헌 덤프 전체를 정리한 것. 고전 부분 `guji_gold` · `guji_silver` · `guji_draft`만 받는다
  - 현대 문서 `modern_public`(신보 · 법령 등 1.60GB)은 받지 않는다
- `okhc`: `seyoungsong/Open-Korean-Historical-Corpus` (CC BY-NC 4.0, arXiv 2510.24541)
  - 한국 19개 기관 자료. 1880년대 이전 자료가 든 파일만 받는다
  - 받지 않는 것: 근현대 신문(`newslibrary` · `news_archive`) · 잡지 · 각사등록 근대편 · 주한일본공사관기록 · 북한 자료 (합계 약 19GB)
  - `klc`(한국문집총간)는 이 코퍼스 저자들이 한국고전종합DB(ITKC)를 크롤링해 만든 것이다. 학습에 쓸지는 따로 정한다

출력: `data/vintage/raw/<이름>/`에 저장소의 폴더 구조 그대로 받고, 출처를 `source.json`에 적는다.
이미 받은 파일은 건너뛴다(huggingface_hub이 크기와 해시로 확인).

실행 (레포 루트에서):
    python vintage/corpus/download_hf_datasets.py
    python vintage/corpus/download_hf_datasets.py --only okhc
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
from dataclasses import dataclass
from pathlib import Path

from huggingface_hub import HfApi, snapshot_download


@dataclass(frozen=True)
class Dataset:
    """받을 데이터셋 하나."""

    repo_id: str
    license: str
    allow: tuple[str, ...]
    note: str


DATASETS: dict[str, Dataset] = {
    "openguji": Dataset(
        repo_id="beibeifeng/open-chinese-guji-structured",
        license="CC BY-SA 4.0",
        allow=("parquet/guji_*", "README.md", "full_stats.json", "release_manifest.json", "AUDIT_50_SAMPLES.md"),
        note="중국어 위키문헌 덤프(zhwikisource-latest-pages-articles, 12.75GB)를 정리한 것. modern_public은 받지 않음",
    ),
    "okhc": Dataset(
        repo_id="seyoungsong/Open-Korean-Historical-Corpus",
        license="CC BY-NC 4.0",
        allow=("README.md", "sjw_*", "klc_*", "sillok_*", "ilseongnok_*", "aks_kyu_nhm.jsonl", "gongu.jsonl",
               "gaksa.jsonl", "bibyeonsa.jsonl", "goryeosa.jsonl", "sagi.jsonl"),
        note="1880년대 이전 자료가 든 파일만 받음. klc(한국문집총간)는 ITKC를 크롤링한 것",
    ),
}


def download(name: str, ds: Dataset, root: Path) -> None:
    """데이터셋 하나를 받고 source.json을 쓴다."""
    api = HfApi()
    info = api.dataset_info(ds.repo_id, files_metadata=True)
    out = root / name
    out.mkdir(parents=True, exist_ok=True)
    print(f"[{name}] {ds.repo_id}@{info.sha[:12]} → {out}", flush=True)
    snapshot_download(ds.repo_id, repo_type="dataset", revision=info.sha, local_dir=out,
                      allow_patterns=list(ds.allow), max_workers=4)
    files = sorted(p for p in out.rglob("*") if p.is_file() and ".cache" not in p.parts)
    source = {
        "repo_id": ds.repo_id,
        "url": f"https://huggingface.co/datasets/{ds.repo_id}",
        "revision": info.sha,
        "license": ds.license,
        "downloaded": dt.date.today().isoformat(),
        "allow_patterns": list(ds.allow),
        "note": ds.note,
        "files": {str(p.relative_to(out)).replace("\\", "/"): p.stat().st_size for p in files if p.name != "source.json"},
    }
    (out / "source.json").write_text(json.dumps(source, ensure_ascii=False, indent=2), encoding="utf-8")
    total = sum(source["files"].values())
    print(f"[{name}] 파일 {len(source['files'])}개 {total / 1e9:.2f}GB", flush=True)


def main() -> None:
    """골라 받는다."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--only", nargs="+", choices=list(DATASETS), default=list(DATASETS))
    p.add_argument("--root", type=Path, default=Path("data/vintage/raw"))
    a = p.parse_args()
    for name in a.only:
        download(name, DATASETS[name], a.root)


if __name__ == "__main__":
    main()
