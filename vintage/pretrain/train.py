"""Qwen3 구조를 무작위로 초기화해 글자 단위 토큰 배열로 사전학습한다.

설정 파일 하나에 공통값(`defaults`)과 실행별 값(`runs`)을 두고, `--run`으로 하나를 고른다.
GPU 종류와 장수는 코드에 적지 않는다. 여러 장이면 `torchrun`으로 띄우고, 전체 배치가
같아지도록 grad accumulation을 맞춘다. 체크포인트가 있으면 이어서 돈다.

실행 (레포 루트에서):
    python vintage/pretrain/train.py --config vintage/configs/pt_ladder.yaml --run s15_e1
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np
import torch
import transformers
import yaml
from torch.utils.data import Dataset
from transformers import AutoModelForCausalLM, Qwen3Config, Trainer, TrainingArguments

PAD, UNK, BOS, EOS = 0, 1, 2, 3


class BlockDataset(Dataset):
    """토큰 배열을 고정 길이 토막으로 잘라 낸다. 문서 경계는 `<eos>` 토큰으로만 표시된다."""

    def __init__(self, path: Path, block: int, limit: int | None = None) -> None:
        self.path, self.block = path, block
        self.count = (path.stat().st_size // 2) // block
        if limit:
            self.count = min(self.count, limit)
        self.data: np.memmap | None = None

    def __len__(self) -> int:
        return self.count

    def __getitem__(self, i: int) -> dict[str, torch.Tensor]:
        if self.data is None:  # 작업 프로세스마다 따로 연다
            self.data = np.memmap(self.path, dtype=np.uint16, mode="r")
        ids = torch.from_numpy(self.data[i * self.block:(i + 1) * self.block].astype(np.int64))
        return {"input_ids": ids, "labels": ids}


def load_run(config_path: Path, run: str) -> dict[str, Any]:
    """공통값 위에 실행별 값을 덮어쓴 설정을 돌려준다."""
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if run not in raw["runs"]:
        raise SystemExit(f"없는 실행 이름: {run}. 있는 것: {', '.join(raw['runs'])}")
    return {**raw["defaults"], **raw["runs"][run], "run": run}


def build_model(cfg: dict[str, Any], vocab_size: int) -> torch.nn.Module:
    """설정대로 Qwen3 구조를 만들고 무작위로 초기화한다."""
    config = Qwen3Config(
        vocab_size=vocab_size, hidden_size=cfg["hidden"], intermediate_size=cfg["ffn"],
        num_hidden_layers=cfg["layers"], num_attention_heads=cfg["heads"], num_key_value_heads=cfg["heads"],
        head_dim=cfg["hidden"] // cfg["heads"], max_position_embeddings=cfg["block"],
        tie_word_embeddings=cfg["tie_embeddings"], pad_token_id=PAD, bos_token_id=BOS, eos_token_id=EOS,
    )
    return AutoModelForCausalLM.from_config(config, attn_implementation=cfg["attention"])


def sample(model: torch.nn.Module, vocab: dict[str, int], prompts: list[str], length: int) -> list[dict[str, str]]:
    """학습이 끝난 모델로 짧은 글을 이어 쓰게 한다. 눈으로 보는 용도다."""
    inverse = {i: t for t, i in vocab.items()}
    device = next(model.parameters()).device
    model.eval()
    out = []
    for prompt in prompts:
        ids = torch.tensor([[vocab.get(c, UNK) for c in prompt]], device=device)
        with torch.no_grad():
            gen = model.generate(ids, max_new_tokens=length, do_sample=True, temperature=0.8, top_p=0.95,
                                 pad_token_id=PAD, eos_token_id=EOS)
        out.append({"prompt": prompt, "text": "".join(inverse[i] for i in gen[0].tolist())})
    return out


def main() -> int:
    """명령줄 진입점."""
    parser = argparse.ArgumentParser(description="Qwen3 구조 사전학습")
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--data", type=Path, default=None, help="설정의 data 값을 바꿀 때")
    parser.add_argument("--out", type=Path, default=None, help="설정의 out 값을 바꿀 때")
    args = parser.parse_args()

    cfg = load_run(args.config, args.run)
    data_dir = args.data or Path(cfg["data"])
    out_dir = (args.out or Path(cfg["out"])) / args.run
    meta = json.loads((data_dir / "meta.json").read_text(encoding="utf-8"))
    vocab = json.loads((data_dir / "vocab.json").read_text(encoding="utf-8"))

    train_set = BlockDataset(data_dir / "train.bin", cfg["block"], cfg.get("train_blocks"))
    val_set = BlockDataset(data_dir / "val.bin", cfg["block"], cfg["eval_blocks"])
    world = int(os.environ.get("WORLD_SIZE", "1"))
    accum, rest = divmod(cfg["global_batch"], cfg["device_batch"] * world)
    if rest or accum < 1:
        raise SystemExit(f"global_batch {cfg['global_batch']}를 device_batch {cfg['device_batch']} × GPU {world}로 나눌 수 없음")
    steps = max(1, int(cfg["epochs"] * len(train_set) / cfg["global_batch"]))
    eval_every = max(1, steps // cfg["evals"])

    model = build_model(cfg, meta["vocab_size"])
    params = sum(p.numel() for p in model.parameters())
    cuda = torch.cuda.is_available()
    main_process = int(os.environ.get("RANK", "0")) == 0
    if main_process:
        print(f"{args.run}: 파라미터 {params / 1e6:.1f}M · 토막 {len(train_set):,} × {cfg['block']} · "
              f"스텝 {steps:,} · 학습 토큰 {steps * cfg['global_batch'] * cfg['block'] / 1e6:.0f}M · "
              f"파라미터당 토큰 {len(train_set) * cfg['block'] / params:.1f}", flush=True)

    training = TrainingArguments(
        output_dir=str(out_dir), max_steps=steps,
        per_device_train_batch_size=cfg["device_batch"], per_device_eval_batch_size=cfg["device_batch"],
        gradient_accumulation_steps=accum, learning_rate=float(cfg["lr"]), weight_decay=cfg["weight_decay"],
        lr_scheduler_type="cosine", warmup_steps=int(steps * cfg["warmup"]), max_grad_norm=1.0,
        bf16=cuda and cfg["bf16"], torch_compile=cuda and cfg["compile"],
        eval_strategy="steps", eval_steps=eval_every, save_strategy="steps", save_steps=eval_every,
        save_total_limit=2, logging_steps=max(1, eval_every // 5), report_to="none",
        dataloader_num_workers=cfg["workers"] if cuda else 0, seed=cfg["seed"], ddp_find_unused_parameters=False,
    )
    trainer = Trainer(model=model, args=training, train_dataset=train_set, eval_dataset=val_set)
    resume = any(out_dir.glob("checkpoint-*"))
    started = time.time()
    trainer.train(resume_from_checkpoint=resume)
    elapsed = time.time() - started
    final = trainer.evaluate()

    if main_process:
        with (out_dir / "log.jsonl").open("w", encoding="utf-8") as f:
            for row in trainer.state.log_history:
                f.write(json.dumps(row) + "\n")
        result = {
            "run": args.run, "params": params, "config": cfg, "steps": steps,
            "train_tokens_seen": steps * cfg["global_batch"] * cfg["block"],
            "val_loss": final["eval_loss"], "val_ppl": float(np.exp(final["eval_loss"])),
            "seconds": round(elapsed), "resumed": resume, "gpus": world,
            "gpu": torch.cuda.get_device_name(0) if cuda else "cpu", "host": platform.node(),
            "torch": torch.__version__, "transformers": transformers.__version__, "data": meta,
            "samples": sample(trainer.model, vocab, cfg["prompts"], cfg["sample_length"]),
        }
        (out_dir / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"{args.run}: val loss {final['eval_loss']:.4f} · ppl {result['val_ppl']:.1f} · {elapsed / 60:.1f}분", flush=True)
        for s in result["samples"]:
            print("  ", s["text"][:120], flush=True)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
