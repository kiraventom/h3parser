#!/usr/bin/env bash
# Обёртка: ./run.sh analyze <архив|каталог> -o <каталог>
set -euo pipefail
cd "$(dirname "$0")"
exec python3 -m h3parser.cli "$@"
