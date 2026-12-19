#!/usr/bin/env bash
# MLIP Start - start screen for MLIP Workbench and MLIP Active Learning Studio (Linux). Debug: run this in a terminal to see messages.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENVS="${MLIP_STUDIO_ENVS:-$HOME/.local/share/mlip_studio_next/envs}"
PY="${MLIP_GUI_PYTHON:-$ENVS/gui/bin/python}"
if [ ! -x "$PY" ]; then
  echo "MLIP Active Learning Studio is not installed yet. Run:  bash \"$HERE/installer/install.sh\""
  exit 1
fi
cd "$HERE" || exit 1
exec "$PY" "$HERE/launch_workbench.py" --start "$@"
