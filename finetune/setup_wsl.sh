#!/usr/bin/env bash
# Einrichtung des Stilmodell-Trainings in WSL2 (Ubuntu). Einmalig ausführen:
#   cd /mnt/f/GitHub/bookforge/finetune && bash setup_wsl.sh
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v nvidia-smi >/dev/null 2>&1; then
  echo "Fehler: nvidia-smi nicht gefunden. Installiere unter Windows den aktuellen NVIDIA-Treiber"
  echo "(er bringt die CUDA-Unterstützung für WSL2 mit) und starte WSL neu: wsl --shutdown"
  exit 1
fi
nvidia-smi --query-gpu=name,memory.total --format=csv

if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
  export PATH="$HOME/.local/bin:$PATH"
fi

uv python install 3.11
uv sync --python 3.11
uv run python -c "import torch; assert torch.cuda.is_available(), 'CUDA nicht verfügbar'; print('GPU:', torch.cuda.get_device_name(0))"
echo "Fertig. Weiter mit docs/stilmodell.md, Schritt Training."
