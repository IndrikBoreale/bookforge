#!/usr/bin/env bash
# Sets up style model training in WSL2 (Ubuntu). Run once:
#   cd /mnt/f/GitHub/bookforge/finetune && bash setup_wsl.sh
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "Error: nvidia-smi not found. Install the current NVIDIA driver on Windows"
  echo "(it includes CUDA support for WSL2) and restart WSL: wsl --shutdown"
  exit 1
fi
nvidia-smi --query-gpu=name,memory.total --format=csv

if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

uv python install 3.11
uv sync --python 3.11
uv run python -c "import torch; assert torch.cuda.is_available(), 'CUDA not available'; print('GPU:', torch.cuda.get_device_name(0))"
echo "Done. Continue with docs/style-model.md, step 3 (Train)."
