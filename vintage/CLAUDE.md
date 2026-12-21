# vintage/ — 동아시아 시간 잠금(time-locked) 漢文 언어모델

`vintage/` 안의 파일을 다룰 때 적용되는 지침이다. 레포 루트 `CLAUDE.md`(레포 구성·데이터 위치)와 함께 읽힌다.

## 먼저 읽을 것

- `vintage/DESIGN.md`가 설계의 단일 출처다. 작업 전에 관련 절을 읽는다.
  - 결정 사항 §8 · 학습 툴링 §5.7 · 누출 스크럽 §5.5 · v0 검증 §6.6 · 로드맵 §10
- 설계 결정을 바꿀 때는 DESIGN.md §8을 먼저 고치고 그다음 코드를 바꾼다.
- `vintage/METHODS.md`: 논문 방법론에 들어갈 만한 방법의 상세 기록 (방법 · 설정 · 결과 · 한계 · 재현). 그런 방법을 새로 만들거나 고치면 여기에도 적는다.

## 무엇을 만드는가

서양 접촉 이전 한자문화권 텍스트만으로 소형(~100–350M) 모델을 from-scratch로 학습해, 지식 컷오프가 17–18세기(베이스 1690, 나라별 CPT는 보류)에 묶인 모델을 만든다. 공유 漢文 베이스 1개 + 국가별(조선·청·에도) LoRA. 파이프라인은 PT → CPT-LoRA → SFT이고 역관 계층은 v2다. 비출판 개인 프로젝트다.

## 불변 규칙 — 어기면 프로젝트의 의미가 사라진다

1. **현대 가중치·현대 토크나이저 금지.** 베이스는 `AutoModelForCausalLM.from_config()` random init. 기존 고전 LM(Xunzi, SikuGPT 등)은 외부 유창성 심판으로만 쓴다.
2. **모든 학습 데이터(PT·CPT·SFT)는 컷오프 상한과 西學/蘭学 기술 숙달 텍스트 제거를 통과한다.** C4(변혁을 모름)는 학습 신호가 아니라 데이터 컷이다. 컷오프는 **작품이 완성된 해**로 따진다. 저자의 왕조나 총서(사고전서 등)를 만든 해가 아니다(2026-12-11 사용자, DESIGN §8.1). 베이스(PT) 컷오프는 1690년이고 그해 완성된 글까지 넣는다. 나라별 CPT의 컷오프는 따로 두며 아직 정하지 않았다(2026-12-21 사용자, DESIGN §8.1 · §8.2).
3. **SFT 데이터도 period-locked.** 語錄·問答·筆談을 chat template로 재구성한다. Alpaca류 현대 instruction 데이터는 쓰지 않는다.
4. **토크나이저는 모델과 같은, 스크럽이 끝난 코퍼스로 학습한다.** 실험은 임시 코퍼스로 해도 되지만 최종본은 스크럽 완료 코퍼스로 다시 학습한다.
5. **번역기와 독립.** 번역기는 2026-12-10에 아카이브되어 `archive/translator/`에 있다. vintage는 그 코드(`archive/translator/scripts/`, `training/`, `inference/`)와 번역 모델을 import하거나 호출하지 않는다. 공유하는 것은 실록 원문 데이터(`data/parsed/sillok/articles.jsonl`)뿐이고 읽기만 한다. 번역기 쪽 파일 수정이 필요해 보이면 먼저 사용자에게 묻는다.
6. **누출 검사를 코드로 둔다.** 코퍼스 빌드 결과에 컷오프 이후 표기(예: 避諱 胤→允, 時憲曆→時憲書)와 西學 기술 용어가 남았는지 검사하는 단계를 파이프라인에 포함한다.

## 데이터

- vintage 데이터는 `data/vintage/` 아래에 둔다(git 미추적). `raw/`(받은 원문), `interim/`(한자 추출본), `corpus/`(스크럽 완료), `tokenizer/`.
  - 지금 있는 것 (모두 만든 코드는 `vintage/corpus/`)
    - `raw/kanripo/`: 책마다 bare git 저장소 `<번호>.git`. 본문은 `master` 브랜치, 책별 정보는 `manifest.jsonl` (`download_kanripo.py`)
    - `raw/joseon/`: 조선 사료 19종의 zip과 출처 `source.json` (`download_joseon.py`). 삼국사기 · 고려사 등 5종, 비변사등록, 승정원일기, 한국고전총간 12종. 컷오프 뒤에 완성된 책도 섞여 있다
    - `interim/joseon_hanja.jsonl`: 조선 사료 19종의 본문 한자와 작은 주 괄호. 기사(국편 사서 · 비변사등록) · 날짜(승정원일기) · 편(고전총간) 하나가 한 줄. 연도는 걸러 두지 않고 줄마다 `year` · `year_basis`로 적었다. 승정원일기 1721년 이전 개수본은 `rebuilt: true` (`extract_joseon.py`)
    - `joseon_books.csv`: 위 추출본의 책마다 남긴 한자 · 뺀 것의 종류별 수 · 연도 · 이두 표지 비율
    - `interim/kanripo_hanja.jsonl`: Kanripo에서 한자와 작은 주의 괄호만 뽑은 것. 구역마다 한 줄 (`extract_kanripo.py`)
    - `raw/wikisource/`: 위키문헌의 명말 역사서. 책마다 `<이름>.jsonl`(한 줄이 한 쪽, 위키 원문 그대로), 출처와 연도는 `sources.json` (`download_wikisource.py`)
    - `interim/wikisource_hanja.jsonl`: 위키문헌 명말 역사서 19종의 한자와 작은 주 괄호. 쪽 하나가 한 줄. 두 벌 · 후대 발문 · 명실록 ctext본의 교감기는 뺐다 (`extract_wikisource.py`). 쪽마다 남김 · 뺌과 까닭은 `wikisource_pages.csv`
      - 명실록의 간체 쪽과 자동 변환본으로 보이는 太祖 · 孝宗 쪽은 빼고 아래 殆知阁 변환본으로 대신했다. 다른 책의 간체 2쪽은 문맥 변환해 남겼다
      - `conversion`: 문맥 변환한 쪽과 자동 변환 흔적이 있는 책(烈皇小識 · 永曆實錄 · 弘光實錄鈔 · 酌中志)에 적었다. 이런 글은 피휘 누출 검사에 쓰지 않는다
    - `interim/daizhige_mingshilu_hanja.jsonl`: 殆知阁 간체 명실록 10대(太祖 · 英宗 · 憲宗 · 孝宗 · 武宗 · 世宗 · 穆宗 · 神宗 · 光宗 · 熹宗)를 `s2t_context.py`로 번체로 바꾼 한자. 권 하나가 한 줄 (`extract_daizhige_mingshilu.py`). 권마다 남김 · 뺌과 뺀 것의 수는 `daizhige_mingshilu_volumes.csv`
    - `interim/sillok_hanja.jsonl`: 실록에서 한자만 뽑은 것 (`extract_sillok.py`)
    - `kanripo_books.csv`: Kanripo 책 목록 (시대 · 저자 · 주의 표시)
    - `raw/daizhige/`: 殆知阁 txt 15,694개 (GitHub `garychowcmu/daizhigev20`를 그대로 받은 것, 간체). 명실록 10대만 변환해 쓰고(위) 나머지는 아직 학습에 쓰지 않는다
    - `daizhige_files.csv`: 殆知阁 파일마다 분량 · 간체 비율 · 백화 지표 · Kanripo와 겹치는 비율 (`survey_daizhige.py`)
    - `interim/kanripo_13gram_sample.npy`: Kanripo 13글자 조각 해시 표본. 겹침 검사용 (`survey_daizhige.py`)
    - `daizhige_candidates.csv`: 殆知阁 새 글 10만 자 이상 436개의 시대 분류(제목으로 나눈 것, 미확인)와 청초 책 연도 메모
    - `daizhige_candidates_ws.csv`: 위 목록에 위키문헌 번체본(제목 · 쪽수 · 바이트)을 더한 것 (`find_wikisource_copies.py`)
    - `wikisource_ming_works.csv`: 위키문헌 `Category:明朝`의 작품별 쪽수 · 바이트와 Kanripo · 殆知阁에 같은 제목이 있는지 (`list_wikisource_ming.py`)
    - `raw/openguji/`: 허깅페이스 `beibeifeng/open-chinese-guji-structured`의 고전 부분(gold · silver · draft parquet). 중국어 위키문헌 덤프 전체를 정리한 것, CC BY-SA. 출처는 `source.json` (`download_hf_datasets.py`)
    - `openguji_books.csv`: 위키문헌(OpenGuji) 책마다 분량 · 백화 지표 · Kanripo · 殆知阁 · OKHC와 겹치는 비율 (`survey_openguji.py`)
    - `openguji_candidates.csv`: 그중 셋 모두와 20% 미만 겹치는 3만 자 이상 254권의 나라 · 시대 분류 (미확인)
    - `interim/openguji_hanja.jsonl`: 위키문헌(OpenGuji)에서 고른 134권의 한자와 작은 주 괄호. 쪽 하나가 한 줄, 묶음 1–5 (`extract_openguji.py`). 책 목록과 간체 비율은 `openguji_selection.csv`
    - `interim/daizhige_13gram_sample.npy`, `interim/okhc_13gram_sample.npy`: 殆知阁 · OKHC 13글자 조각 해시 표본 (`survey_openguji.py`)
    - `raw/okhc/`: 허깅페이스 `seyoungsong/Open-Korean-Historical-Corpus` 중 1880년대 이전 자료 파일(jsonl). CC BY-NC. `klc`(한국문집총간)는 ITKC를 크롤링한 것이라 학습에 쓸지 PT 뒤에 정한다 (2026-12-21 사용자, DESIGN §8.1) (`download_hf_datasets.py`)
    - `interim/okhc_hanja.jsonl`: OKHC 중 data.go.kr로 받지 않은 조선 자료(일성록 · 각사등록 · 규장각 고문서 · 한국학중앙연구원 고문서와 옛 책)의 본문 한자와 작은 주 괄호. OKHC 레코드 하나가 한 줄. 연도는 걸러 두지 않고 `year`에 OKHC가 적은 해(기사 · 문서 날짜, 고문서는 목록의 작성 연도)를 둔다 (`extract_okhc.py`)
      - OKHC의 실록 · 승정원일기 · 비변사등록 · 고려사 · 삼국사기는 data.go.kr본과 겹쳐 뽑지 않았다. 겹치는 사료는 data.go.kr본만 쓴다 (2026-12-21 사용자, DESIGN §8.1). `klc`와 `gongu`(공유마당)도 뽑지 않았다
      - 편집자 표시(고친 글자 · 채운 글자 · 수결 · 인장 설명 · 서기 연도 머리줄)는 뺐고, 한글이 5% 이상인 레코드(국한문 · 언간)는 통째로 뺐다
    - `okhc_sources.csv`: 위 추출본의 자료마다 남긴 · 뺀 레코드와 한자, 연도 범위, 컷오프 후보별 한자, 뺀 것의 종류별 수
    - `klc_books.csv`: OKHC `klc`(한국문집총간) 1,259종의 분량 · 저자 생몰년(위키데이터, 없으면 책번호 순서로 추정) · 부록 권 분량 · 13글자 겹침 비율. 쓸지 정하기 전이라 한자는 뽑지 않았다 (`survey_klc.py`)
      - `klc_authors_wikidata.csv`: 저자 한자 이름으로 위키데이터에서 받은 사람과 생몰년
      - `interim/joseon_13gram_sample.npy`: 조선 추출본(실록 · 조선 사료 · OKHC · 위키문헌 조선 책)의 13글자 조각 표본
- 모든 코퍼스 레코드에 provenance 필드를 둔다: `source`, `country`(joseon/qing/edo/shared), 연대 정보(작품이 완성된 해), 원 ID. LoRA 데이터 분리와 컷오프 검사에 필요하다.
- **실록 재활용:** `data/parsed/sillok/articles.jsonl` (번역기 파이프라인 Stage 0 산출물, 414,024건). 쓸 필드는 `original`, `king_code`, `date_western`, `article_id`.
  - `date_western`은 `1392-07-17L0`처럼 접미사가 붙는다. 파싱할 때 처리한다.
  - `original` 앞에 `○丙申/十七日丙申,` 같은 머리표가 있다.
  - 실록은 사후 편찬이라 편찬자가 아는 뒷일이 기사에 섞인다(DESIGN §5.5). 그래서 기사 날짜가 아니라 실록마다 편찬이 끝난 해로 거른다(DESIGN §8.1). 史臣曰 논평은 빼지 않고 학습에 넣는다(2026-12-10 사용자).
  - 스키마 상세는 `data/README.md`.
- **v0 최소 셋:** 베이스는 Kanripo KR1–KR5(불교 KR6 제외) + 위키문헌의 명말 역사서(명실록 10대는 殆知阁 변환본), 조선 CPT는 실록. 모두 컷오프 이전분.
- **각국 사료는 베이스에 넣지 않는다** (2026-12-21 사용자, DESIGN §8.1). 실록 · 조선 사료는 조선 학습에만 쓴다.
- 문집총간(OKHC `klc`)을 쓸지와 조선 자료를 더 모을지는 PT 뒤 조선 CPT 전에 정한다 (2026-12-21 사용자, DESIGN §8.1).
- **라이선스:** Kanripo·ect-krp와 위키문헌은 CC-BY-SA 4.0. ITKC(한국고전종합DB)는 크롤링 금지 — data.go.kr 공개분만 쓴다. 산출물 공개는 라이선스 재검토 후에만.

## 작업 순서 (v0-a)

진행 상황과 세부 할 일은 루트 `PLAN.md`에 있다.

1. **v0 최소 코퍼스 + 토크나이저**
   - 실록과 Kanripo를 합친 코퍼스로 char-level과 가벼운 BPE를 둘 다 만들어 토큰/글자 비율, vocab 크기, 희귀자 커버리지를 표로 비교한다. 결정은 사용자가 한다.
   - compact vocab + 임베딩 tying을 전제로 한다.
2. **PT 골격:** Qwen3 구조(`Qwen3Config`)를 `from_config`로 초기화 + HF Trainer, causal LM collator(`mlm=False`), 고정 길이 packing. RTX 3060 12GB PC에서 아주 작은 config로 smoke test.
3. **PT 본학습 (L40S 또는 B200):** DDP, flash-attention-2, bf16. 서버 겸용 조건은 DESIGN §5.7. `torch.compile`은 켬/끔을 실측 비교한다.
4. **v0-a 검증 (DESIGN §6.6):** val PPL, n-gram 실재율, 외부 심판, 라운드트립(선택, 범용 LLM), 스팟체크.
5. **조선 CPT-LoRA (HF Trainer + PEFT)** → v0-b 순진성 확인.

## 실측·재확인 대기 — 단정하지 말 것

- `torch.compile` 이득 (throughput, 재컴파일, 그래프 브레이크)
- char vs BPE, 임베딩 tying 효과
- 토큰 예산 → 모델 크기(100–350M 중)

## 환경

- 개발 (노트북): GPU 없음, Windows — 코드 작성, 데이터 처리, 토크나이저 학습
- 개발 (GPU PC): RTX 3060 12GB, Windows — smoke test와 소형 config만
- 학습(기본): 연구용 서버 L40S × 2 (DDP). 모든 학습은 여기서만으로도 돌아가야 한다
- 학습(가속, 선택): B200 Slurm 클러스터. 클러스터 이용 규칙을 지키면 Claude가 알아서 작업을 제출해도 된다(2026-12-10 사용자)
- 주요 라이브러리: transformers, datasets, tokenizers, accelerate, flash-attn, peft(CPT·SFT 단계)

## 제안 디렉토리 구조 (필요해질 때 만든다)

```
vintage/
├── CLAUDE.md
├── DESIGN.md
├── corpus/      # 수집·dedup·西學 스크럽·컷오프 트림·누출 검사
├── tokenizer/   # 토크나이저 학습·비교
├── pretrain/    # from_config PT (HF Trainer)
├── adapt/       # CPT·SFT LoRA (HF Trainer + PEFT)
├── eval/        # §6.6 v0 검증, §6.3 gap/leak, §6.7 창발성
└── configs/
```

## 작업 방식

- 한 번에 한 컴포넌트. 파이프라인 전체를 한 번에 생성하지 않는다.
- 각 단계는 실제 데이터로 돌려 보고 수치를 남긴 뒤 다음으로 넘어간다.
- 성능·동작 주장은 실측으로 확인하고, 확인하지 않은 것은 "미확인"이라고 적는다.
- 중간 산출물은 jsonl처럼 사람이 열어볼 수 있는 형식으로 남긴다.
- 코드 스타일은 루트 CLAUDE.md와 같다 (Python 3.10+, 타입 힌트, docstring, pathlib, argparse 또는 yaml).
