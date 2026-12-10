# east_asia_vintage

서양 접촉 이전 漢文만으로 처음부터 학습하는 시간 잠금(time-locked) 언어모델 저장소입니다. 같은 저장소에서 진행하던 한문 번역기는 아카이브했습니다.

| 프로젝트 | 경로 | 내용 | 상태 |
|---|---|---|---|
| **East Asian Vintage LM** | [`vintage/`](vintage/) | 서양 접촉 이전 漢文만으로 처음부터 학습하는 시간 잠금 언어모델 | 데이터 수집 중 |
| **한문 번역기** (Hanja Translator) | [`archive/translator/`](archive/translator/) | 조선시대 한문 → 현대 한국어 번역. TranslateGemma LoRA 파인튜닝 | **아카이브됨 (2026-12-10)** |

vintage는 번역기 코드에 의존하지 않습니다. 번역기 데이터 파이프라인이 만든 실록 원문(`data/parsed/sillok/articles.jsonl`)만 읽으며, 수집된 데이터는 `data/`에 그대로 둡니다.

---

## East Asian Vintage LM

지식 컷오프가 학습 시점이 아니라 역사 속 한 시점(17–18세기, 후보 ~1650–1720)에 묶인 漢文 언어모델입니다. 기존 고전 중국어 모델은 현대 사전학습 가중치 위에 고전 코퍼스를 더 학습한 것이라 현대 세계를 압니다. 이 모델은 서양 접촉 이전 텍스트만으로 소형(~100–350M) 모델을 처음부터 학습합니다. 비출판 개인 프로젝트입니다.

- **구조:** 공유 漢文 베이스 1개 + 국가별(조선·청·에도) LoRA
- **학습 단계:** PT(베이스, from-scratch) → CPT-LoRA(국가별) → SFT(語錄·問答·筆談 등 시대 대화체)
- **코퍼스:** Kanripo(공유 정전) + 조선왕조실록 + 삼국사기·고려사 등 조선 사료. 西學·蘭学 기술 텍스트와 컷오프 이후 자료를 걸러냅니다.
- **현재 단계:** v0 최소 코퍼스와 토크나이저 — 원문 수집을 마치고 한자 추출과 정리를 하는 중. 자세한 진행 상황은 [`PLAN.md`](PLAN.md)

자세한 설계는 [`vintage/DESIGN.md`](vintage/DESIGN.md), 작업 규칙은 [`vintage/CLAUDE.md`](vintage/CLAUDE.md)에 있습니다. vintage 데이터는 `data/vintage/`에 두며 git으로 추적하지 않습니다.

---

## 한문 번역기 (아카이브됨)

조선왕조실록 병렬 데이터로 Google TranslateGemma를 고전 한문 번역에 특화시키려던 프로젝트입니다. 2026-12-10에 개발을 멈추고 [`archive/translator/`](archive/translator/)로 옮겼습니다.

- **아카이브 시점 상태:** 데이터 파이프라인(XML 파싱 → 국역 수집 → 정제 → 청킹 → 분할)까지 완료했고, LoRA 파인튜닝은 실행하지 않았습니다. 데모는 구현하지 않았습니다.
- **코드:** `archive/translator/` 아래 `scripts/`(데이터 파이프라인·평가), `training/`(LoRA 파인튜닝), `inference/`(추론).
- **기록:** 데이터 소스, 수집 API, 파이프라인 설계와 실행 결과는 [`archive/translator/CLAUDE.md`](archive/translator/CLAUDE.md)에 있습니다.

### 데이터

[공공데이터포털](https://www.data.go.kr/data/15053647/fileData.do)의 조선왕조실록 XML 원문과 국사편찬위원회 조선왕조실록 사이트의 국역입니다. `data/` 디렉토리는 git으로 추적하지 않으며(`data/samples/`와 `data/README.md`만 추적), 스키마는 [`data/README.md`](data/README.md)에 있습니다.

vintage가 읽는 실록 원문을 다시 만들려면 XML을 `data/raw/sillok/`에 두고 저장소 루트에서 실행합니다.

```bash
pip install -r archive/translator/requirements.txt
python archive/translator/scripts/parsers/parse_sillok.py
```

스크립트의 데이터 경로는 저장소 루트 기준이므로, 나머지 파이프라인 스크립트도 루트에서 `python archive/translator/scripts/...`로 실행합니다.

---

## 환경

- Python 3.10+
- GPU: L40S × 2 (학습 기본), B200 (학습 가속, 선택), RTX 3060 12GB (로컬 테스트)
- vintage 주요 의존성: transformers, tokenizers, datasets, accelerate, flash-attn, unsloth (CPT·SFT 단계)

## 라이선스

- 코드: MIT
- 번역기 모델(아카이브): [Gemma License](https://ai.google.dev/gemma/terms)
- 실록 원문: 공공데이터포털 이용허락 제한 없음
- 실록 국역: 국사편찬위원회, 학술·연구 목적 이용 가능, 상업적 이용 불가
- Kanripo·ect-krp: CC-BY-SA 4.0 (vintage 학습에만 사용하며 저장소에는 포함하지 않음)
- 삼국사기·삼국유사·고려사·고려사절요 원문: 국사편찬위원회, 공공누리 1유형(출처표시) (저장소에는 포함하지 않음)
- 신증동국여지승람 원문: 한국고전번역원, 공공데이터포털 이용허락 제한 없음 (저장소에는 포함하지 않음)
