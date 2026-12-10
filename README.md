# east_asia_vintage

한자문화권 漢文 텍스트를 다루는 두 프로젝트를 담은 저장소입니다.

| 프로젝트 | 경로 | 내용 | 상태 |
|---|---|---|---|
| **East Asian Vintage LM** | [`vintage/`](vintage/) | 서양 접촉 이전 漢文만으로 처음부터 학습하는 시간 잠금(time-locked) 언어모델 | 설계 확정, 구현 착수 전 |
| **한문 번역기** (Hanja Translator) | 저장소 루트 | 조선시대 한문 → 현대 한국어 번역. TranslateGemma LoRA 파인튜닝 | 데이터 파이프라인 완료, 파인튜닝 대기 |

두 프로젝트는 코드로 서로 의존하지 않습니다. vintage는 번역기 데이터 파이프라인이 만든 실록 원문(`data/parsed/sillok/articles.jsonl`)만 읽습니다.

---

## East Asian Vintage LM

지식 컷오프가 학습 시점이 아니라 역사 속 한 시점(17–18세기, 후보 ~1650–1720)에 묶인 漢文 언어모델입니다. 기존 고전 중국어 모델은 현대 사전학습 가중치 위에 고전 코퍼스를 더 학습한 것이라 현대 세계를 압니다. 이 모델은 서양 접촉 이전 텍스트만으로 소형(~100–350M) 모델을 처음부터 학습합니다. 비출판 개인 프로젝트입니다.

- **구조:** 공유 漢文 베이스 1개 + 국가별(조선·청·에도) LoRA
- **학습 단계:** PT(베이스, from-scratch) → CPT-LoRA(국가별) → SFT(語錄·問答·筆談 등 시대 대화체)
- **코퍼스:** Kanripo·ect-krp(공유 정전) + 조선왕조실록. 西學·蘭学 기술 텍스트와 컷오프 이후 자료를 걸러냅니다.
- **현재 단계:** v0 최소 코퍼스와 토크나이저

자세한 설계는 [`vintage/DESIGN.md`](vintage/DESIGN.md), 작업 규칙은 [`vintage/CLAUDE.md`](vintage/CLAUDE.md)에 있습니다. vintage 데이터는 `data/vintage/`에 두며 git으로 추적하지 않습니다.

---

## 한문 번역기 (Hanja Translator)

조선왕조실록을 시작으로 조선시대 한문 사료의 병렬 데이터를 활용해 Google TranslateGemma를 고전 한문 번역에 특화시킵니다.

### 설치

```bash
pip install -r requirements.txt
```

### 데이터

[공공데이터포털](https://www.data.go.kr/data/15053647/fileData.do)의 조선왕조실록 XML 원문과 국사편찬위원회 조선왕조실록 사이트의 국역을 사용합니다.

> `data/` 디렉토리는 git 추적에서 제외됩니다. 아래 절차에 따라 직접 준비하세요.

```bash
# 1. 공공데이터포털에서 XML 다운로드 후 data/raw/sillok/에 배치
mkdir -p data/raw/sillok data/parsed data/processed data/splits

# 2. XML 파싱
python scripts/parsers/parse_sillok.py

# 3. 국역 수집 (sillok.history.go.kr API, 수일 소요)
python scripts/scrape_sillok_korean.py --delay-min 1 --delay-max 5

# 4. 필터링 + 역자 주석 제거 + variant 생성
python scripts/prepare_pairs.py

# 5. 문장 정렬 + 청킹
python scripts/align_and_chunk.py

# 6. 분할 + instruction 포맷 + HF Dataset
python scripts/build_dataset.py --save-hf
```

데이터 스키마 상세는 [`data/README.md`](data/README.md) 참조.

### 모델

| 모델 | 용도 | HuggingFace |
|---|---|---|
| TranslateGemma 4B | 로컬 테스트 | `google/translategemma-4b-it` |
| TranslateGemma 12B | 파인튜닝 1순위 | `google/translategemma-12b-it` |
| TranslateGemma 27B | 대형 실험 | `google/translategemma-27b-it` |

### 학습

```bash
# LoRA 파인튜닝
python training/finetune_lora.py --config training/configs/default.yaml

# Multi-GPU (FSDP2)
accelerate launch training/finetune_lora.py --config training/configs/default.yaml
```

### 데모 (미구현)

```bash
python demo/app.py
```

---

## 환경

- Python 3.10+
- GPU: L40s × 2 (학습), RTX 3060Ti (로컬 테스트)
- 번역기 주요 의존성: transformers, peft, accelerate, datasets, gradio
- vintage 주요 의존성: transformers, tokenizers, datasets, accelerate, flash-attn, unsloth (CPT·SFT 단계)

## 라이선스

- 코드: MIT
- 번역기 모델: [Gemma License](https://ai.google.dev/gemma/terms)
- 실록 원문: 공공데이터포털 이용허락 제한 없음
- 실록 국역: 국사편찬위원회, 학술·연구 목적 이용 가능, 상업적 이용 불가
- Kanripo·ect-krp: CC-BY-SA 4.0 (vintage 학습에만 사용하며 저장소에는 포함하지 않음)
