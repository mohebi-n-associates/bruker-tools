#!/bin/bash
set -eu
cd "$(dirname "$0")"
export PYTHONPATH="$PWD/src"
for python in .venv/bin/python "$HOME/anaconda3/envs/suite2p/bin/python" python3; do
    if command -v "$python" >/dev/null && "$python" -c 'import PyQt6, matplotlib, scipy, tifffile, cv2' 2>/dev/null; then
        exec "$python" -m plane_finder "$@"
    fi
done
echo "Install Plane Finder as described in README.md."
exit 1
