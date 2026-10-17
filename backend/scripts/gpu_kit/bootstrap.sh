#!/usr/bin/env bash
# Creates an isolated Python 3.11 environment for one experiment so model dependencies cannot clash with Kaggle's own (Python 3.13).
#   bash bootstrap.sh NAME pkg1 pkg2 ...      -> /kaggle/temp/venv_NAME   (temp disk is larger than /kaggle/working)
set -euo pipefail
NAME="$1"; shift
export HF_HOME=/kaggle/temp/hf
pip -q install uv
uv venv "/kaggle/temp/venv_${NAME}" --python 3.11 --allow-existing -q
uv pip install --python "/kaggle/temp/venv_${NAME}/bin/python" -q "$@"
"/kaggle/temp/venv_${NAME}/bin/python" -c "import sys; print('venv', '${NAME}', 'ready on python', sys.version.split()[0])"
