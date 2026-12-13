#!/bin/bash
# PT 크기 비교 실험을 Slurm 배열 작업으로 낸다. 실행 하나가 GPU 한 장을 쓴다.
# 파티션 · 계정 · QOS는 클러스터마다 달라서 여기에 적지 않고 제출할 때 준다.
#
# 제출 (레포 루트에서):
#     mkdir -p runs/pt_ladder
#     sbatch --partition=<파티션> [--account=<계정>] [--qos=<QOS>] vintage/pretrain/slurm_ladder.sh
# 일부만 돌릴 때:  sbatch --array=0,2 ...
# 파이썬 환경을 켜는 명령이 필요하면 VINTAGE_ENV에 준다:
#     sbatch --export=ALL,VINTAGE_ENV="source ~/venvs/vintage/bin/activate" ...
#
#SBATCH --job-name=pt_ladder
#SBATCH --gres=gpu:1
#SBATCH --cpus-per-task=7
#SBATCH --mem=48G
#SBATCH --time=12:00:00
#SBATCH --array=0-5
#SBATCH --requeue
#SBATCH --output=runs/pt_ladder/slurm_%A_%a.out

set -euo pipefail
RUNS=(s15_e1 m40_e1 b93_e1 l337_e1 b93_e3 l337_e3)
RUN=${RUNS[$SLURM_ARRAY_TASK_ID]}

if [ -n "${VINTAGE_ENV:-}" ]; then eval "$VINTAGE_ENV"; fi
echo "$(date) $(hostname) $RUN"
nvidia-smi --query-gpu=name,memory.total --format=csv,noheader
# 선점되어 다시 뜨면 train.py가 마지막 체크포인트에서 이어 간다.
# 선점 신호가 학습 프로세스에 닿도록 srun 아래에서 돌린다
srun --mpi=none --gpu-bind=none --cpus-per-task="${SLURM_CPUS_PER_TASK:-7}" \
    python vintage/pretrain/train.py --config vintage/configs/pt_ladder.yaml --run "$RUN"
