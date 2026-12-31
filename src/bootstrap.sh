#!/bin/bash
# Invoked by the experiment controller over SSH. This host receives no account tokens.
set -euo pipefail
umask 077
cd "$HOME/experiment"
exec 9>setup.lock
flock -n 9 || exit 0
export PATH="$HOME/.local/bin:$PATH"
if [ ! -f setup.ok ]; then
    nvidia-smi
    test "$(nvidia-smi --query-gpu=name --format=csv,noheader | grep -c H100)" = 1
    python3 -u fetch.py >fetch.log 2>&1 &
    download=$!
    if ! command -v uv; then
        python3 -m pip install --break-system-packages --user uv
    fi
    uv venv --python 3.12 --allow-existing .venv
    export UV_HTTP_TIMEOUT=240
    uv pip install --python .venv/bin/python 'vllm==0.36.0' 'torch==2.14.0+cu132' 'transformers==5.27.1' 'tiktoken' --torch-backend=cu132
    uv pip freeze --python .venv/bin/python >packages.txt
    .venv/bin/python -c 'import torch; torch.cuda.init(); assert torch.cuda.device_count() == 1 and torch.cuda.is_bf16_supported(); print(torch.ones(1,device="cuda").item())'
    wait "$download"
    touch setup.ok
fi
