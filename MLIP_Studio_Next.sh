#!/usr/bin/env bash
# MLIP Workbench - start the program (Linux). Debug: run this in a terminal to see messages.
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENVS="${MLIP_STUDIO_ENVS:-$HOME/.local/share/mlip_studio_next/envs}"
PY="${MLIP_GUI_PYTHON:-$ENVS/gui/bin/python}"
if [ ! -x "$PY" ]; then
  echo "MLIP Active Learning Studio is not installed yet. Run:  bash \"$HERE/installer/install.sh\""
  exit 1
fi
cd "$HERE" || exit 1
exec "$PY" "$HERE/launch_workbench.py" "$@"
