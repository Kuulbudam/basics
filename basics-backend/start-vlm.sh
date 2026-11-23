#!/bin/bash
# Start the local vision / language model server (Apple Silicon Macs). Leave it running in its own terminal tab.
cd "$(dirname "$0")"
source .vlm-venv/bin/activate
python -m mlx_vlm.server --model mlx-community/Qwen3-VL-2B-Instruct-4bit --host 127.0.0.1 --port 8080
