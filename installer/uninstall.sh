#!/usr/bin/env bash
# MLIP Active Learning Studio - Linux / macOS uninstall: removes the Python environments and the
# application-menu entry. The program folder, your projects and ~/.mlip_studio
# (settings, licence acceptances) are NOT touched.
ENV_ROOT="${MLIP_STUDIO_ENVS:-$HOME/.local/share/mlip_studio_next/envs}"
BASE="$(dirname "$ENV_ROOT")"
DESK="${XDG_DATA_HOME:-$HOME/.local/share}/applications/mlip-studio-next.desktop"
DESK2="${XDG_DATA_HOME:-$HOME/.local/share}/applications/mlip-start.desktop"
echo "=== MLIP Active Learning Studio uninstall ==="
echo "Will delete:"; echo "  $ENV_ROOT  (Python environments)"; [ -f "$DESK" ] && echo "  $DESK"; [ -f "$DESK2" ] && echo "  $DESK2"
read -r -p "Type y and press Enter to continue: " a
case "$a" in [YyEe]*) ;; *) echo "Cancelled; nothing deleted."; exit 0 ;; esac
rm -rf "$ENV_ROOT" && echo "Deleted: $ENV_ROOT"
[ -f "$DESK" ] && rm -f "$DESK" && echo "Deleted: $DESK"
[ -f "$DESK2" ] && rm -f "$DESK2" && echo "Deleted: $DESK2"
rmdir "$BASE" 2>/dev/null
echo "Done. Projects and ~/.mlip_studio were left in place."
