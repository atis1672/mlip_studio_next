#!/usr/bin/env bash
# MLIP Start - start screen for MLIP Workbench and MLIP Active Learning Studio (macOS; double-click in Finder).
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENVS="${MLIP_STUDIO_ENVS:-$HOME/.local/share/mlip_studio_next/envs}"
PY="${MLIP_GUI_PYTHON:-$ENVS/gui/bin/python}"
if [ ! -x "$PY" ]; then
  echo "MLIP Active Learning Studio is not installed yet. Run in Terminal:  bash \"$HERE/installer/install.sh\""
  read -r -p "Press Enter to close." _; exit 1
fi
cd "$HERE" || exit 1
"$PY" "$HERE/launch_workbench.py" --start "$@" >/dev/null 2>&1 &
disown 2>/dev/null
exit 0
