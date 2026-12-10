# east_asia_vintage

서양 접촉 이전 漢文만으로 처음부터 학습하는 동아시아 시간 잠금(time-locked) 언어모델 프로젝트.
비출판 개인(toy) 프로젝트다.

## 레포 구성

| 경로 | 내용 | 상태 |
|---|---|---|
| `vintage/` | 시간 잠금 漢文 LM (현행 프로젝트) | 데이터 수집 중 |
| `archive/translator/` | 한문 번역기 (TranslateGemma LoRA) | **아카이브됨 (2026-12-10)**, 개발 중단 |
| `data/` | 실록 데이터와 vintage 데이터 (git 미추적, `samples/`·`README.md`만 추적) | 유지 |

- 작업 전에 `vintage/CLAUDE.md`(작업 규칙)와 `vintage/DESIGN.md`(설계의 단일 출처)를 읽는다.

## 진행 기록

- `PLAN.md`: 지금 진행 중인 것과 앞으로 할 일. 작업을 시작할 때 먼저 읽는다.
- `LOG.md`: 지난 일의 상세 기록. 최신 날짜가 위에 온다.
- 일이 끝나면 PLAN에서 빼고 LOG에 자세히 옮긴다.
- 두 문서의 본문은 되도록 목록으로 쓴다.

## 아카이브된 번역기

- `archive/translator/`의 코드와 문서는 기록용이다. 사용자가 요청하지 않으면 고치거나 이어서 개발하지 않는다.
- vintage는 번역기 코드·모델을 import하거나 호출하지 않는다.
- 번역기의 상세 기록(데이터 소스, 수집 API, 파이프라인, 실행 결과)은 `archive/translator/CLAUDE.md`에 있다.

## 데이터

번역기 프로젝트가 수집·가공한 데이터는 `data/`에 그대로 두고 계속 쓴다. 지우거나 옮기지 않는다.

| 경로 | 내용 | vintage 사용 |
|---|---|---|
| `data/raw/sillok/` | 조선왕조실록 XML 원문 (data.go.kr) | 원본 보관 |
| `data/parsed/sillok/articles.jsonl` | XML 파싱 결과, 414,024건 (원문만) | **읽기 전용으로 사용** |
| `data/parsed/sillok/articles_with_korean.jsonl` | 원문 + 국역 (sillok.history.go.kr 수집) | 미사용 |
| `data/processed/`, `data/splits/`, `data/eval/` | 번역기 학습용 가공물·평가 결과 | 미사용 |
| `data/vintage/` | vintage 원문(Kanripo · 조선 사료)과 실록 한자 추출본. 자세한 구성은 `vintage/CLAUDE.md` | 여기에 만든다 |

- 스키마는 `data/README.md`에 있다.
- `articles.jsonl`을 다시 만들어야 하면 레포 루트에서 `python archive/translator/scripts/parsers/parse_sillok.py`를 실행한다.
- 국역 저작권: 국사편찬위원회, 학술·연구 목적 이용 가능, 상업적 이용 불가.

## 환경

- **노트북:** GPU 없음, Windows — 코드 작성, 데이터 처리, 토크나이저 학습
- **GPU PC:** RTX 3060 12GB, Windows — smoke test와 소형 config
- **연구용 서버:** L40S × 2 — 학습 기본
- **B200 클러스터:** Slurm — 학습 가속용 (선택)
- **Python:** 3.10+ (`python` 명령 사용)

## 코드 스타일

- Python 3.10+
- 타입 힌트 사용
- docstring 작성
- 경로: pathlib
- 설정: argparse 또는 yaml config
