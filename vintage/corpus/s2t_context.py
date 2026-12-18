"""간체 명실록을 번체로 바꿀 때, 위키문헌 명실록 번체 쪽에서 글자 고르는 법을 배워 문맥에 맞게 고른다.

간체 한 글자가 번체 여러 글자에 대응하면(于 → 于/於, 后 → 后/後, 升 → 升/陞 등) OpenCC `s2t`는 사전과 구절로 고른다.
명실록에서는 이것이 약 0.9% 틀린다 (LOG 2026-12-14). 여기서는 같은 책의 번체 쪽을 OpenCC `t2s`로 간체로 바꿔
(간체, 번체) 글자 쌍을 만들고, 간체 글자마다 나이브 베이즈로 번체 글자를 고른다.
특징은 앞뒤 한두 글자(간체)와 OpenCC가 고른 글자다.

비교하는 셋
- OpenCC: `s2t` 그대로
- 다수결: 배운 쌍에서 그 간체 글자가 가장 많이 된 번체 글자 (책의 표기 습관만 배운 것)
- 문맥: 나이브 베이즈

평가 (`wikisource_hanja.jsonl`의 명실록 쪽, 한자만)
- 왕복: 번체 → `t2s` → 다시 번체. 원래 글자와 다른 비율. 대(왕)마다 하나씩 빼고 나머지로 배운다
- 殆知阁 (`--daizhige`): 殆知阁 간체 명실록을 바꿔 같은 대의 위키문헌 번체 쪽과 맞춘다. 그 대는 빼고 배운다
  - 13글자 조각으로 시작점을 찾고 difflib로 맞춘다 (`check_s2t_mingshilu.py`와 같은 방식)
  - 어긋난 1:1 글자 쌍 가운데 간체로 바꾸면 같은 것만 변환 오류로 센다. 나머지는 두 본의 글이 다른 것

어긋난 글자는 네 가지로 나눈다 (`classify`)
- 정답잡음: 정답 쪽이 간체 꼴 (위키문헌 번체 쪽에 섞인 国 · 数 등. 무엇을 골라도 틀린다)
- 통용: 이 본도 섞어 쓰는, 뜻이 같은 짝 (于/於 · 并/並 · 粮/糧 등, `INTERCHANGEABLE`)
- 뜻바뀜: 간체에서 하나로 합쳐졌지만 뜻이 다른 글자를 잘못 고른 것 (后/後 · 云/雲 · 里/裏 등, `DISTINCT`)
- 다른꼴: 나머지. 같은 글자의 다른 꼴 (爲/為 · 属/屬 · 决/決 등)

`--extra KR2a,KR2b`로 Kanripo 사부를 함께 배울 수 있다. 1,000만 자를 무게 0.3으로 더해도
왕복의 뜻바뀜이 만 자당 19.8 → 18.0으로 조금 줄고 다른꼴이 늘어 기본으로는 쓰지 않는다 (LOG 2026-12-18).

위키문헌 번체 쪽도 정답이 아니다. 사람이 입력했거나 자동 변환한 쪽이 섞여 있어 오류율은 어림이다.

방법 · 설정 · 결과 · 한계의 상세는 `vintage/METHODS.md` §1.

실행 (레포 루트에서):
    python vintage/corpus/s2t_context.py
    python vintage/corpus/s2t_context.py --daizhige
"""

from __future__ import annotations

import argparse
import copy
import difflib
import json
import math
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

import opencc

from survey_daizhige import HAN, CharMap

S2T = opencc.OpenCC("s2t")
T2S = opencc.OpenCC("t2s")
T2S_CHAR = CharMap(T2S)
S2T_CHAR = CharMap(S2T)
REIGN = re.compile(r"太祖|太宗|成祖|仁宗|宣宗|英宗|憲宗|孝宗|武宗|世宗|穆宗|神宗|光宗|熹宗")
SMALL_GROUP = "기타"
FEATURES = ("L1", "R1", "L2", "R2", "O")
DAIZHIGE = {
    "成祖": "data/vintage/raw/daizhige/史藏/别史/明实录太宗实录.txt",
    "宣宗": "data/vintage/raw/daizhige/史藏/别史/明实录宣宗实录.txt",
    "仁宗": "data/vintage/raw/daizhige/史藏/别史/明实录仁宗实录.txt",
}
K = 13


def han_only(text: str) -> str:
    """한자만 남긴다."""
    return "".join(c for c in text if HAN.fullmatch(c))


def load_groups(path: Path, min_size: int = 20_000) -> dict[str, list[str]]:
    """명실록 쪽을 대(왕)별로 모은다. 成祖와 太宗은 같은 대다. 작은 대는 `기타`로 묶는다."""
    groups: dict[str, list[str]] = defaultdict(list)
    for line in path.open(encoding="utf-8"):
        r = json.loads(line)
        if r["book"] != "明實錄" or r.get("conversion"):  # 변환했거나 자동 변환 흔적이 있는 쪽은 정답이 아니다
            continue
        m = REIGN.search(r["title"])
        key = m.group(0) if m else SMALL_GROUP
        groups["成祖" if key == "太宗" else key].append(han_only(r["text"]))
    out: dict[str, list[str]] = defaultdict(list)
    for key, pages in groups.items():
        out[key if sum(map(len, pages)) >= min_size else SMALL_GROUP].extend(pages)
    return dict(out)


def features(s: str, o: str, i: int) -> tuple[str, ...]:
    """i번째 글자의 특징: 앞 1 · 뒤 1 · 앞 2 · 뒤 2글자(간체)와 OpenCC가 고른 글자."""
    return (s[i - 1] if i else "^", s[i + 1] if i + 1 < len(s) else "$", s[max(0, i - 2) : i], s[i + 1 : i + 3], o[i])


class ContextS2T:
    """(간체, 번체) 글자 쌍에서 배워 간체 글자마다 번체 글자를 고르는 나이브 베이즈.

    - 후보: 배운 쌍에서 그 간체 글자가 된 번체 글자 + OpenCC가 고른 글자
      - 위키문헌 번체 쪽에도 간체(国 · 马 등)가 섞여 있으므로, 번체 말뭉치(`ref_freq`)에서 드문 간체 꼴은 후보에서 뺀다
    - 특징의 확률은 그 간체 글자의 모든 후보에서 본 분포로 메운다(Dirichlet). 어느 후보와도 본 적 없는 특징값은 쓰지 않는다
    """

    def __init__(self, ref_freq: Counter, mu: float = 5.0, alpha: float = 0.5) -> None:
        self.ref_freq = ref_freq
        self.mu = mu
        self.alpha = alpha
        self.cand: dict[str, Counter] = defaultdict(Counter)
        self.feat: dict[tuple[str, str], list[Counter]] = {}
        self.feat_all: dict[str, list[Counter]] = {}
        self.n_all: Counter = Counter()
        self._allowed: dict[str, bool] = {}
        # 번체 말뭉치에서 5번 이상 쓰인 글자를 간체로 모아, 번체 둘 이상이 한 간체로 합쳐지는 간체 글자
        groups: dict[str, set] = defaultdict(set)
        for c, n in ref_freq.items():
            if n >= 5 and self.allowed(c):
                groups[c.translate(T2S_CHAR)].add(c)
        self.ambig = {k for k, v in groups.items() if len(v) > 1}

    def allowed(self, t: str) -> bool:
        """번체 글에 쓰이는 글자인가. 간체 꼴(国)이면서 번체 말뭉치에서 대응 번체(國)의 1%도 안 쓰이면 아니다."""
        ok = self._allowed.get(t)
        if ok is None:
            tt = t.translate(S2T_CHAR)
            ok = tt == t or self.ref_freq[t] >= 0.01 * self.ref_freq[tt]
            self._allowed[t] = ok
        return ok

    def add(self, trad_texts: list[str], weight: float = 1.0) -> "ContextS2T":
        """번체 글을 t2s로 간체로 바꿔 (간체, 번체) 쌍을 `weight`만큼 센다."""
        pairs = []
        for t in trad_texts:
            s = T2S.convert(t)
            if len(s) != len(t):
                continue
            pairs.append((s, t, S2T.convert(s)))
            for (x, y), n in Counter(zip(s, t)).items():
                if self.allowed(y):
                    self.cand[x][y] += n * weight
        # 후보가 둘 이상인 글자는 모든 자리의 특징을 센다 (한 자리라도 빠지면 그 후보 쪽으로 기운다)
        multi = self.ambig | {x for x, c in self.cand.items() if len(c) > 1}
        for s, t, o in pairs:
            for i in [i for i, x in enumerate(s) if x in multi or o[i] != t[i]]:
                x, y = s[i], t[i]
                if not self.allowed(y):
                    continue
                key = (x, y)
                if key not in self.feat:
                    self.feat[key] = [Counter() for _ in FEATURES]
                if x not in self.feat_all:
                    self.feat_all[x] = [Counter() for _ in FEATURES]
                self.n_all[x] += weight
                for k, v in enumerate(features(s, o, i)):
                    self.feat[key][k][v] += weight
                    self.feat_all[x][k][v] += weight
        return self

    def choose(self, s: str, o: str, i: int) -> str:
        """i번째 간체 글자의 번체 글자."""
        a = s[i]
        cands = set(self.cand.get(a, ())) | {o[i]}
        if len(cands) == 1:
            return o[i]
        f = features(s, o, i)
        fa = self.feat_all.get(a)
        best, best_score = o[i], -math.inf
        for t in cands:
            n = self.cand[a][t] if a in self.cand else 0
            score = math.log(n + self.alpha)
            counts = self.feat.get((a, t))
            if fa:
                for k, v in enumerate(f):
                    seen = fa[k][v]
                    if not seen:
                        continue  # 어느 후보와도 본 적 없는 값은 아무것도 말해 주지 않는다
                    c = counts[k][v] if counts else 0
                    score += math.log((c + self.mu * seen / self.n_all[a]) / (n + self.mu))
            if score > best_score:
                best, best_score = t, score
        return best

    def convert(self, s: str, o: str | None = None) -> str:
        """간체 글(한자만)을 번체로. `o`는 같은 글의 OpenCC 결과 (없으면 여기서 만든다)."""
        o = S2T.convert(s) if o is None else o
        if len(o) != len(s):  # OpenCC가 글자 수를 바꾸면 글자 단위 결과를 쓴다
            o = s.translate(S2T_CHAR)
        return "".join(self.choose(s, o, i) for i in range(len(s)))

    def majority(self, s: str, o: str) -> str:
        """다수결: 배운 쌍에서 가장 많은 번체 글자, 처음 보는 글자는 OpenCC."""
        return "".join(self.cand[a].most_common(1)[0][0] if self.cand.get(a) else o[i] for i, a in enumerate(s))


def kanripo_freq(path: Path, limit: int) -> Counter:
    """번체 말뭉치(Kanripo 한자 추출본) 앞 `limit`자의 글자 빈도."""
    freq: Counter = Counter()
    n = 0
    with path.open(encoding="utf-8") as f:
        for line in f:
            t = json.loads(line)["text"]
            freq.update(t)
            n += len(t)
            if n >= limit:
                break
    return freq


def kanripo_texts(path: Path, prefixes: list[str], limit: int) -> list[str]:
    """Kanripo에서 책 번호가 `prefixes`로 시작하는 본문 구역을 앞에서부터 모두 합쳐 `limit`자까지 (한자만)."""
    per = limit // max(1, len(prefixes))
    got: Counter = Counter()
    out: list[str] = []
    with path.open(encoding="utf-8") as f:
        for line in f:
            r = json.loads(line)
            pre = next((x for x in prefixes if r["book"].startswith(x)), None)
            if pre is None or got[pre] >= per or r.get("section") != "本文":
                continue
            t = han_only(r["text"])
            out.append(t)
            got[pre] += len(t)
            if all(got[x] >= per for x in prefixes):
                break
    return out


# 이 본(위키문헌 명실록)이 섞어 쓰는, 뜻이 같은 짝. 어느 쪽을 골라도 뜻은 그대로다
INTERCHANGEABLE = [set(x) for x in ("于於", "并並", "粮糧", "盖蓋", "綵彩", "脩修", "欵款", "迹跡蹟", "疋匹", "烟煙", "升昇陞", "奸姦")]
# 간체에서 하나로 합쳐졌지만 뜻이 다른 번체 글자들 (잘 알려진 一簡對多繁). 이 안에서 잘못 고르면 뜻이 바뀐다
DISTINCT = [set(x) for x in (
    "后後", "云雲", "里裏裡", "余餘", "台臺檯颱", "干乾幹榦", "發髮", "面麵", "歷曆", "斗鬥", "谷穀", "范範", "松鬆",
    "丑醜", "制製", "沖衝", "只隻祇", "准準", "系係繫", "胡鬍", "蘇甦囌", "征徵", "咸鹹", "占佔", "復複覆", "獲穫",
    "卷捲", "借藉", "吁籲", "盡儘", "了瞭", "几幾", "表錶", "布佈", "才纔", "丰豐", "匯彙", "伙夥", "姜薑", "蒙濛懞矇",
    "彌瀰", "辟闢", "朴樸", "千韆", "簽籤", "曲麴", "舍捨", "沈瀋", "术術", "壇罈", "涂塗", "團糰", "向嚮", "須鬚",
    "郁鬱", "御禦", "願愿", "岳嶽", "鐘鍾", "周週", "朱硃", "築筑", "嘗嚐", "黨党", "當噹", "克剋", "簾帘", "麼么",
    "霉黴", "栗慄", "鹵滷", "蔑衊", "注註", "游遊",
)]


def classify(x: str, y: str, model: ContextS2T) -> str:
    """정답 x와 결과 y가 다를 때의 종류.

    - 정답잡음: 정답 쪽이 간체 꼴 (위키문헌 번체 쪽에 섞인 간체. 무엇을 골라도 틀린다)
    - 통용: `INTERCHANGEABLE`의 짝 (于/於). 이 본도 섞어 쓴다
    - 뜻바뀜: `DISTINCT` 안에서 잘못 고른 것 (后/後 · 云/雲 · 里/裏 등)
    - 다른꼴: 나머지. 같은 글자의 다른 꼴 (爲/為 · 属/屬 · 决/決 등)
    """
    if not model.allowed(x):
        return "정답잡음"
    if any(x in g and y in g for g in INTERCHANGEABLE):
        return "통용"
    if any(x in g and y in g for g in DISTINCT):
        return "뜻바뀜"
    return "다른꼴"


KINDS = ("정답잡음", "다른꼴", "통용", "뜻바뀜")


def count_errors(truth: str, out: str, model: ContextS2T, row: Counter, name: str, errs: Counter) -> None:
    """어긋난 글자를 종류별로 `row[name, 종류]`에 세고, 뜻이 바뀐 쌍을 `errs`에 센다."""
    for x, y in zip(truth, out):
        if x != y:
            kind = classify(x, y, model)
            row[name, kind] += 1
            if kind == "뜻바뀜":
                errs[f"{x}→{y}"] += 1


def base_model(freq: Counter, extra: list[str], weight: float) -> ContextS2T:
    """명실록 밖의 번체 글(`extra`)을 `weight`만큼 먼저 배운 모델."""
    model = ContextS2T(freq)
    if extra:
        model.add(extra, weight)
    return model


def round_trip(groups: dict[str, list[str]], freq: Counter, extra: list[str], weight: float) -> None:
    """대마다 하나씩 빼고 배워 왕복 변환 오류를 잰다."""
    base = base_model(freq, extra, weight)
    total = Counter()
    names = ("OpenCC", "다수결", "문맥")
    errs = {m: Counter() for m in names}

    def fmt(row: Counter, m: str) -> str:
        n = row["n"]
        wrong = sum(row[m, k] for k in KINDS)
        return f"{wrong / n * 100:5.2f}% / {row[m, '뜻바뀜'] / n * 1e4:5.1f}"

    print(f"{'뺀 대':<6}{'글자':>10}  " + "  ".join(f"{m:>15}" for m in names))
    for held in sorted(groups, key=lambda k: -sum(map(len, groups[k]))):
        model = copy.deepcopy(base).add([t for k, pages in groups.items() if k != held for t in pages])
        row = Counter()
        for t in groups[held]:
            s = T2S.convert(t)
            if len(s) != len(t):
                continue
            o = S2T.convert(s)
            row["n"] += len(t)
            for name, out in (("OpenCC", o), ("다수결", model.majority(s, o)), ("문맥", model.convert(s, o))):
                count_errors(t, out, model, row, name, errs[name])
        total.update(row)
        print(f"{held:<6}{row['n']:>10,}  " + "  ".join(f"{fmt(row, m):>15}" for m in names))
    print(f"{'합':<6}{total['n']:>10,}  " + "  ".join(f"{fmt(total, m):>15}" for m in names))
    print("(칸마다 틀린 글자 비율 / 그중 뜻이 바뀐 것, 만 자당)")
    for m in names:
        print(f"{m} 종류별 (만 자당):", ", ".join(f"{k} {total[m, k] / total['n'] * 1e4:.1f}" for k in KINDS))
    for name, c in errs.items():
        print(f"{name} 뜻바뀜 상위 (정답→결과):", ", ".join(f"{k} {v}" for k, v in c.most_common(15)))


def against_daizhige(groups: dict[str, list[str]], freq: Counter, extra: list[str], weight: float) -> None:
    """殆知阁 간체 명실록을 바꿔 위키문헌 번체 쪽과 맞춘다. 그 대는 빼고 배운다."""
    base = base_model(freq, extra, weight)
    for reign, path in DAIZHIGE.items():
        if reign not in groups:
            continue
        raw = Path(path).read_text(encoding="utf-8-sig", errors="replace")
        o_full = S2T.convert(raw)
        if len(o_full) != len(raw):
            print(reign, "OpenCC 결과의 길이가 달라 건너뜀")
            continue
        keep = [i for i, c in enumerate(raw) if HAN.fullmatch(c)]
        s = "".join(raw[i] for i in keep)
        o = "".join(o_full[i] for i in keep)
        model = copy.deepcopy(base).add([t for k, pages in groups.items() if k != reign for t in pages])
        outs = {"OpenCC": o, "다수결": model.majority(s, o), "문맥": model.convert(s, o)}
        wiki = "".join(groups[reign])
        index: dict[str, int] = {}
        for i in range(0, len(s) - K, 5):  # 시작점은 간체끼리 찾는다
            index.setdefault(s[i : i + K], i)
        w_simple = T2S.convert(wiki)
        stats = {m: Counter() for m in outs}
        errs = {m: Counter() for m in outs}
        window = 3000
        for start in range(0, len(wiki) - window, window):
            seg_s = w_simple[start : start + window]
            pos = next((index[seg_s[j : j + K]] - j for j in range(0, 600) if seg_s[j : j + K] in index), None)
            if pos is None:
                continue
            lo = max(0, pos - 300)
            seg = wiki[start : start + window]
            for name, out in outs.items():
                ref = out[lo : pos + window + 300]
                sm = difflib.SequenceMatcher(None, seg, ref, autojunk=False)
                for tag, i1, i2, j1, j2 in sm.get_opcodes():
                    if tag == "equal":
                        stats[name]["same"] += i2 - i1
                    elif tag == "replace" and i2 - i1 == j2 - j1:
                        for x, y in zip(seg[i1:i2], ref[j1:j2]):
                            if x.translate(T2S_CHAR) == y.translate(T2S_CHAR):
                                kind = classify(x, y, model)
                                stats[name][kind] += 1
                                if kind == "뜻바뀜":
                                    errs[name][f"{x}→{y}"] += 1
                            else:
                                stats[name]["edition"] += 1
        print(f"\n{reign}: 殆知阁 {len(s):,}자 · 위키문헌 {len(wiki):,}자")
        for name, st in stats.items():
            conv = sum(st[k] for k in KINDS)
            n = st["same"] + conv + st["edition"]
            print(f"  {name:<6} 비교 {n:,}자 · 변환 오류 {conv / n * 100:.2f}% (만 자당 "
                  + ", ".join(f"{k} {st[k] / n * 1e4:.1f}" for k in KINDS) + f") · 판본 차이 {st['edition'] / n * 100:.2f}%")
            print("    뜻바뀜 상위 (위키→변환):", ", ".join(f"{k} {v}" for k, v in errs[name].most_common(12)))


def main() -> None:
    """명실록 번체 쪽으로 간 → 번 변환 정확도를 잰다."""
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--hanja", type=Path, default=Path("data/vintage/interim/wikisource_hanja.jsonl"))
    p.add_argument("--daizhige", action="store_true", help="殆知阁 간체본으로도 잰다")
    p.add_argument("--kanripo", type=Path, default=Path("data/vintage/interim/kanripo_hanja.jsonl"))
    p.add_argument("--kanripo-chars", type=int, default=30_000_000, help="글자 빈도를 셀 Kanripo 분량")
    p.add_argument("--extra", default="", help="함께 배울 Kanripo 부류 (쉼표로, 예: KR2a,KR2b). 비우면 명실록만")
    p.add_argument("--extra-chars", type=int, default=10_000_000, help="함께 배울 Kanripo 분량")
    p.add_argument("--extra-weight", type=float, default=0.3, help="Kanripo 쌍의 무게 (명실록은 1)")
    a = p.parse_args()
    groups = load_groups(a.hanja)
    print("대별 글자:", ", ".join(f"{k} {sum(map(len, v)):,}" for k, v in groups.items()))
    freq = kanripo_freq(a.kanripo, a.kanripo_chars)
    extra = kanripo_texts(a.kanripo, a.extra.split(","), a.extra_chars) if a.extra else []
    if extra:
        print(f"함께 배울 Kanripo {a.extra}: {sum(map(len, extra)):,}자, 무게 {a.extra_weight}")
    round_trip(groups, freq, extra, a.extra_weight)
    if a.daizhige:
        against_daizhige(groups, freq, extra, a.extra_weight)


if __name__ == "__main__":
    main()
