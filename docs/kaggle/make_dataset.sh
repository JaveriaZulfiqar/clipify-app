#!/usr/bin/env bash
# Builds clipify-eval.zip — the small, secret-free bundle the Kaggle notebook needs.
# Run from the repository root:  bash docs/kaggle/make_dataset.sh
set -euo pipefail
OUT=docs/kaggle/clipify-eval.zip
rm -f "$OUT"
zip -q "$OUT" \
  backend/app/__init__.py \
  backend/app/services/__init__.py \
  backend/app/services/scene_plan.py \
  backend/app/services/stock_footage.py \
  backend/scripts/footage_relevance_eval.py \
  backend/scripts/data/footage_eval_scripts.json
unzip -l "$OUT"
echo "Upload $OUT as a Kaggle dataset named 'clipify-eval' (kaggle.com/datasets → New dataset). It contains no API keys."
