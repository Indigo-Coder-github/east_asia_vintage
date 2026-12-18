"""PT 크기 비교 실험의 손실 곡선과 파라미터–손실 그래프를 그린다.

실행 폴더마다 `log.jsonl`과 `result.json`을 읽는다. 아직 도는 실행은
`trainer_state_partial.json`(체크포인트의 `trainer_state.json` 사본)이 있으면 곡선만 그린다.

실행 (레포 루트에서):
    python vintage/pretrain/plot_ladder.py --runs runs/pt_ladder
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

SIZES = {"s15": "17M", "m40": "43M", "b93": "98M", "l337": "345M"}


def load_run(run_dir: Path) -> dict | None:
    """실행 하나의 검증 손실 기록과 결과를 읽는다."""
    result = run_dir / "result.json"
    partial = run_dir / "trainer_state_partial.json"
    if result.exists():
        history = [json.loads(line) for line in (run_dir / "log.jsonl").open(encoding="utf-8")]
        info = json.loads(result.read_text(encoding="utf-8"))
    elif partial.exists():
        history = json.loads(partial.read_text(encoding="utf-8"))["log_history"]
        info = None
    else:
        return None
    return {"val": [(h["step"], h["eval_loss"]) for h in history if "eval_loss" in h],
            "train": [(h["step"], h["loss"]) for h in history if "loss" in h], "result": info}


def main() -> int:
    """명령줄 진입점."""
    parser = argparse.ArgumentParser(description="PT 크기 비교 그래프")
    parser.add_argument("--runs", type=Path, default=Path("runs/pt_ladder"))
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--step-tokens", type=int, default=64 * 1024, help="한 스텝의 토큰 수")
    args = parser.parse_args()
    out = args.out or args.runs / "pt_ladder_loss.png"

    curves, points, repeats = [], [], []
    for run_dir in sorted(args.runs.iterdir()):
        size, _, epochs = run_dir.name.partition("_e")
        run = load_run(run_dir) if size in SIZES else None
        if not run:
            continue
        label = f"{SIZES[size]} · {epochs}회" + ("" if run["result"] else " (도는 중)")
        curves += [{"실행": label, "크기": SIZES[size], "반복": f"{epochs}회",
                    "토큰": step * args.step_tokens / 1e6, "검증 손실": loss} for step, loss in run["val"]]
        if run["result"]:
            points.append({"파라미터": run["result"]["params"] / 1e6, "검증 손실": run["result"]["val_loss"],
                           "반복": f"{epochs}회"})
        if epochs != "1":
            for kind in ("train", "val"):
                repeats += [{"크기": SIZES[size], "종류": "학습" if kind == "train" else "검증",
                             "토큰": step * args.step_tokens / 1e6, "손실": loss} for step, loss in run[kind]]
    curve_df, point_df, repeat_df = pd.DataFrame(curves), pd.DataFrame(points), pd.DataFrame(repeats)

    sns.set_theme(style="whitegrid", context="talk", font="Malgun Gothic")
    plt.rcParams["axes.unicode_minus"] = False
    palette = dict(zip(SIZES.values(), sns.color_palette("viridis_r", len(SIZES))))
    fig, (left, right, third) = plt.subplots(1, 3, figsize=(27, 7.5))

    sns.lineplot(data=curve_df, x="토큰", y="검증 손실", hue="크기", style="반복", palette=palette,
                 hue_order=list(SIZES.values()), linewidth=2.4, ax=left)
    left.set(ylim=(3.2, 5.2), xlabel="학습한 토큰 (백만)", title="학습 곡선")
    sns.move_legend(left, "lower left", ncol=2, fontsize=13, title_fontsize=13)
    one_pass = 486_625 * 1024 / 1e6
    for k in (1, 2, 3):
        left.axvline(one_pass * k, color="gray", linestyle=":", linewidth=1.2)
        left.text(one_pass * k - 8, 5.15, f"{k}회 끝", ha="right", va="top", color="gray", fontsize=12)

    sns.lineplot(data=point_df, x="파라미터", y="검증 손실", hue="반복", style="반복", markers=True,
                 dashes=False, markersize=14, linewidth=1.8, ax=right)
    for _, p in point_df.iterrows():
        right.annotate(f"{p['검증 손실']:.3f}", (p["파라미터"], p["검증 손실"]), textcoords="offset points",
                       xytext=(10, 8), fontsize=13)
    right.set(xscale="log", xlim=(10, 600), ylim=(3.2, 4.7), xlabel="파라미터 (백만, 로그 눈금)",
              ylabel="최종 검증 손실", title="파라미터–손실 (끝난 실행)")
    right.set_xticks([10, 20, 50, 100, 200, 500], labels=["10", "20", "50", "100", "200", "500"])

    # 반복 실행의 학습 손실 · 검증 손실. 같은 토막을 다시 보는 회차 경계에서 학습 손실만 계단처럼 떨어진다.
    if not repeat_df.empty:
        sizes = [s for s in SIZES.values() if s in set(repeat_df["크기"])]
        sns.lineplot(data=repeat_df, x="토큰", y="손실", hue="크기", style="종류", palette=palette,
                     hue_order=sizes, style_order=["검증", "학습"], linewidth=2.2, ax=third)
        third.set(ylim=(2.7, 5.2), xlabel="학습한 토큰 (백만)", ylabel="손실", title="반복 실행의 학습 · 검증 손실")
        window = 500 * args.step_tokens / 1e6  # 경계 앞뒤 500스텝
        for k in (1, 2, 3):
            third.axvline(one_pass * k, color="gray", linestyle=":", linewidth=1.2)
        for size in sizes:
            train = repeat_df[(repeat_df["크기"] == size) & (repeat_df["종류"] == "학습")]
            for k in (1, 2):
                edge = one_pass * k
                before = train[(train["토큰"] > edge - window) & (train["토큰"] <= edge)]["손실"].mean()
                after = train[(train["토큰"] > edge) & (train["토큰"] <= edge + window)]["손실"].mean()
                third.annotate(f"{after - before:+.2f}", (edge, after), textcoords="offset points",
                               xytext=(8, -22), fontsize=13, color=palette[size])
        sns.move_legend(third, "upper right", ncol=2, fontsize=13, title_fontsize=13)
    fig.suptitle("PT 크기 비교 — 임시 코퍼스 4.98억 토큰", fontsize=20)
    fig.tight_layout()
    fig.savefig(out, dpi=110, bbox_inches="tight", pad_inches=0.3)
    print(f"→ {out}")
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
