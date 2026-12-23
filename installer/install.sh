#!/usr/bin/env bash
# =============================================================================
#  MLIP Active Learning Studio - Linux / macOS installer (CPU)
#  Usage:  bash installer/install.sh
#          bash installer/install.sh --cli-only   (cluster / server: only the Active Learning command line,
#                                                  no window, no Tkinter, no model packages; about 200 MB)
#  Safe to re-run: up-to-date environments are skipped, missing ones are completed.
#
#  Creates isolated Python 3.12 virtual environments (gui, mace, orb, sevenn,
#  chgnet, [mattersim]) under ~/.local/share/mlip_studio_next/envs and installs the
#  pinned packages from installer/requirements/*.txt. Nothing outside that folder
#  (and an optional application-menu entry on Linux) is touched.
#
#  Environment variables:
#    PYTHON=/path/to/python3.12   use this interpreter
#    MLIP_STUDIO_ENVS=/folder     where the environments go
#    MLIP_WITH_MATTERSIM=1|0      install MatterSim too (needs a C/C++ compiler)
#    MLIP_WITH_ICET=1|0           install the optional icet environment (cluster expansion; needs a C++ compiler)
#    MLIP_LOOSE=1                 if pinned install fails, retry without version pins
#    MLIP_ASSUME_YES=1            do not ask questions (non-interactive)
#    MLIP_ALLOW_OTHER_PYTHON=1    allow a Python other than 3.12 (pins may not fit)
#    MLIP_CLI_ONLY=1              same as --cli-only
# =============================================================================
set -u

CLI_ONLY="${MLIP_CLI_ONLY:-0}"
for arg in "$@"; do
  case "$arg" in
    --cli-only) CLI_ONLY=1 ;;
    -h|--help) sed -n '2,22p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $arg (see: bash installer/install.sh --help)"; exit 1 ;;
  esac
done

APP="MLIP Active Learning Studio"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT="$(dirname "$HERE")"
REQ="$HERE/requirements"
OS="$(uname -s)"
ENV_ROOT="${MLIP_STUDIO_ENVS:-$HOME/.local/share/mlip_studio_next/envs}"
LOG="$PROJECT/install_log.txt"
ASSUME_YES="${MLIP_ASSUME_YES:-0}"
[ -t 0 ] || ASSUME_YES=1

TORCH_VERSION="$(sed -n "s/^\\\$TorchVersion *= *'\\([0-9][0-9.]*\\)'.*/\\1/p" "$HERE/install.ps1" 2>/dev/null | head -1)"
TORCH_VERSION="${TORCH_VERSION:-2.15.0}"
TORCH_INDEX="https://download.pytorch.org/whl/cpu"

export PIP_DISABLE_PIP_VERSION_CHECK=1
export PYTHONUTF8=1

mkdir -p "$ENV_ROOT"
echo "$APP install log - $(date '+%Y-%m-%d %H:%M:%S')" > "$LOG"

say()  { printf '%s\n' "$*" | tee -a "$LOG"; }
warn() { printf '\033[33m%s\033[0m\n' "$*" | tee -a "$LOG"; }
bad()  { printf '\033[31m%s\033[0m\n' "$*" | tee -a "$LOG"; }
good() { printf '\033[32m%s\033[0m\n' "$*" | tee -a "$LOG"; }
section() { say ""; printf '\033[36m=== %s ===\033[0m\n' "$*" | tee -a "$LOG"; }
run() { echo "> $*" >> "$LOG"; "$@" 2>&1 | tee -a "$LOG"; return "${PIPESTATUS[0]}"; }
ask() {  # ask "question" default(y/n)
  local q="$1" def="${2:-n}" ans
  if [ "$ASSUME_YES" = 1 ]; then [ "$def" = y ]; return; fi
  read -r -p "$q " ans
  case "${ans:-$def}" in [YyEe]*) return 0 ;; *) return 1 ;; esac
}
sha() { if command -v sha256sum >/dev/null 2>&1; then sha256sum "$1" | cut -d' ' -f1; else shasum -a 256 "$1" | cut -d' ' -f1; fi; }

# --------------------------------------------------------------------------- intro
say "=== $APP installer (CPU, $OS $(uname -m)) ==="
say "Program folder : $PROJECT"
say "Environments   : $ENV_ROOT"
say ""
if [ "$CLI_ONLY" = 1 ]; then
  say "Command-line only (--cli-only): one environment with ASE, NumPy and SciPy for"
  say "'python -m active_learning.cli' (HPC package, status, import). No window, no models."
  say "About 200 MB disk, a few minutes. No administrator rights needed."
else
say "This downloads from the internet: PyTorch (CPU), ASE, NumPy, Matplotlib and"
say "dependencies; MACE (MIT; some models ASL: academic, non-commercial only), ORB"
say "(Apache-2.0), SevenNet (MIT), CHGNet (BSD-3) and optionally MatterSim (MIT)."
say "See THIRD_PARTY_LICENSES.md. About 6-8 GB disk, 15-45 minutes."
fi
FREE_KB="$(df -Pk "$ENV_ROOT" 2>/dev/null | awk 'NR==2{print $4}')"
if [ -n "${FREE_KB:-}" ]; then
  FREE_GB=$(( FREE_KB / 1024 / 1024 )); say "Free disk space: ${FREE_GB} GB"
  [ "$CLI_ONLY" = 1 ] || { [ "$FREE_GB" -lt 8 ] && warn "WARNING: less than 8 GB free; the installation may fail."; }
fi
ask "Press Enter to continue (Ctrl+C to cancel)." y || exit 0

# --------------------------------------------------------------------------- python
section "Python 3.12"
PY=""
for cand in "${PYTHON:-}" python3.12 python3 python; do
  [ -n "$cand" ] || continue
  p="$(command -v "$cand" 2>/dev/null)" || continue
  v="$("$p" -c 'import sys; print("%d.%d" % sys.version_info[:2])' 2>/dev/null)" || continue
  if [ "$v" = "3.12" ] || { [ "${MLIP_ALLOW_OTHER_PYTHON:-0}" = 1 ] && [ -n "$v" ]; }; then PY="$p"; break; fi
done
if [ -z "$PY" ] && [ "$CLI_ONLY" = 1 ]; then   # the command line needs no pinned stack: any Python 3.10 or newer will do
  for cand in "${PYTHON:-}" python3 python; do
    [ -n "$cand" ] || continue
    p="$(command -v "$cand" 2>/dev/null)" || continue
    if "$p" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then PY="$p"; break; fi
  done
fi
if [ -z "$PY" ]; then
  bad "ERROR: Python 3.12 was not found."
  if [ "$OS" = Darwin ]; then
    say "  macOS : brew install python@3.12 python-tk@3.12   (or the python.org 3.12 installer)"
  else
    say "  Ubuntu/Debian : sudo apt install python3.12 python3.12-venv python3-tk"
    say "                  (Ubuntu 22.04: add the deadsnakes PPA first)"
    say "  Fedora        : sudo dnf install python3.12 python3-tkinter"
  fi
  say "Then run again, or point to it: PYTHON=/path/to/python3.12 bash installer/install.sh"
  exit 1
fi
good "Using Python: $PY ($("$PY" -V 2>&1))"
if ! "$PY" -c 'import venv, ensurepip' 2>/dev/null; then
  bad "ERROR: the venv module is missing (Ubuntu/Debian: sudo apt install python3.12-venv)."; exit 1
fi
if [ "$CLI_ONLY" = 0 ] && ! "$PY" -c 'import tkinter' 2>/dev/null; then
  bad "ERROR: this Python has no tkinter."
  if [ "$OS" = Darwin ]; then say "  brew install python-tk@3.12"; else say "  Ubuntu/Debian: sudo apt install python3-tk   Fedora: sudo dnf install python3-tkinter"; fi
  exit 1
fi

# --------------------------------------------------------------------------- command line only
if [ "$CLI_ONLY" = 1 ]; then
  section "cli environment ($ENV_ROOT/cli)"
  dir="$ENV_ROOT/cli"; py="$dir/bin/python"; req="$REQ/cli.txt"; ok=1
  [ -x "$py" ] || run "$PY" -m venv "$dir" || ok=0
  [ "$ok" = 1 ] && { run "$py" -m pip install --upgrade pip --no-color || ok=0; }
  if [ "$ok" = 1 ]; then
    if "$py" -c 'import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)'; then
      run "$py" -m pip install -r "$req" --no-color || { warn "Pinned install failed; retrying without version pins."; run "$py" -m pip install ase numpy scipy --no-color || ok=0; }
    else
      warn "Python is not 3.12: installing ase, numpy and scipy without the tested version pins."
      run "$py" -m pip install ase numpy scipy --no-color || ok=0
    fi
  fi
  [ "$ok" = 1 ] || { bad "Installation failed; see $LOG."; exit 1; }
  run "$py" "$HERE/check_env.py" cli "$PROJECT" || { bad "Import check failed; see $LOG."; exit 2; }
  wrapper="$dir/bin/mlip-al"
  cat > "$wrapper" <<WRAP
#!/usr/bin/env bash
# MLIP Active Learning Studio - command line (written by install.sh --cli-only)
PYTHONPATH="$PROJECT\${PYTHONPATH:+:\$PYTHONPATH}" exec "$py" -m active_learning.cli "\$@"
WRAP
  chmod +x "$wrapper"
  good "Done. Command line: $wrapper --help"
  say "  $wrapper pack   <project folder>"
  say "  $wrapper status <project folder>"
  say "  $wrapper import <project folder> <results.zip | folder>"
  say "Install log: $LOG"
  exit 0
fi

# --------------------------------------------------------------------------- mattersim?
WANT_MS=0
if [ "${MLIP_WITH_MATTERSIM:-}" = 1 ]; then WANT_MS=1
elif [ -z "${MLIP_WITH_MATTERSIM:-}" ]; then
  if command -v cc >/dev/null 2>&1 || command -v gcc >/dev/null 2>&1 || command -v clang >/dev/null 2>&1; then
    say ""
    say "MatterSim has no prebuilt package for every platform and may need to compile."
    ask "Install MatterSim as well? [y/N]" n && WANT_MS=1
  else
    say "No C compiler found; MatterSim is skipped (MACE, ORB, SevenNet and CHGNet are unaffected)."
  fi
fi

# --------------------------------------------------------------------------- icet? (cluster expansion, optional)
WANT_ICET=0
if [ "${MLIP_WITH_ICET:-}" = 1 ]; then WANT_ICET=1
elif [ -z "${MLIP_WITH_ICET:-}" ]; then
  if command -v c++ >/dev/null 2>&1 || command -v g++ >/dev/null 2>&1 || command -v clang++ >/dev/null 2>&1; then
    say ""
    say "icet (cluster expansion + fast Monte Carlo for alloy, dopant and vacancy ordering) is optional and is compiled (C++)."
    ask "Install icet as well? [y/N]" n && WANT_ICET=1
  else
    say "No C++ compiler found; icet (cluster expansion, optional) is skipped."
  fi
fi

# --------------------------------------------------------------------------- environments
ENVS=(gui mace orb sevenn chgnet)
[ "$WANT_MS" = 1 ] && ENVS+=(mattersim)
[ "$WANT_ICET" = 1 ] && ENVS+=(icet)
declare -a SUMMARY=()
CHECK_FAIL=0

filtered_req() {  # drop Windows-only pins
  local out="$1"
  grep -viE '^(colorama|win32-setctime|pywin32|pywinpty)==' "$2" > "$out"
}
loose_req() {     # package names without version pins (drops torch itself)
  local out="$1"
  sed -n 's/^\([A-Za-z0-9_.-][A-Za-z0-9_.-]*\)==.*/\1/p' "$2" | grep -viE '^(torch|colorama|win32-setctime|pywin32|pywinpty)$' > "$out"
}

for key in "${ENVS[@]}"; do
  dir="$ENV_ROOT/$key"; py="$dir/bin/python"; req="$REQ/$key.txt"; marker="$dir/.mlip_studio_done"
  section "$key environment ($dir)"
  hash="$(sha "$req")"
  status=""
  if [ -x "$py" ] && [ -f "$marker" ] && [ "$(cat "$marker")" = "$hash" ]; then
    good "Up to date; skipped."; status="UP TO DATE"
  else
    ok=1
    [ -x "$py" ] || run "$PY" -m venv "$dir" || ok=0
    [ "$ok" = 1 ] && { run "$py" -m pip install --upgrade pip --no-color || ok=0; }
    if [ "$ok" = 1 ] && [ "$key" != gui ] && [ "$key" != icet ]; then
      say "Installing PyTorch $TORCH_VERSION (CPU)..."
      if [ "$OS" = Darwin ]; then targs=(); else targs=(--index-url "$TORCH_INDEX"); fi
      if ! run "$py" -m pip install "torch==$TORCH_VERSION" "${targs[@]}" --no-color; then
        warn "Pinned PyTorch $TORCH_VERSION is not available here; trying the newest compatible release."
        if ! run "$py" -m pip install torch "${targs[@]}" --no-color; then
          if [ "$OS" = Darwin ]; then ok=0; else
            warn "download.pytorch.org cannot be reached; taking PyTorch from PyPI instead (a larger download on Linux; it runs on the CPU too)."
            run "$py" -m pip install "torch==$TORCH_VERSION" --no-color || ok=0
          fi
        fi
      fi
    fi
    if [ "$ok" = 1 ]; then
      tmp="$(mktemp)"; filtered_req "$tmp" "$req"
      say "Installing packages: $req"
      if ! run "$py" -m pip install -r "$tmp" --no-color; then
        if [ "${MLIP_LOOSE:-0}" = 1 ] || ask "Pinned install failed. Retry without version pins? [y/N]" n; then
          warn "Retrying without version pins (versions may differ from the tested ones)."
          loose_req "$tmp" "$req"; run "$py" -m pip install -r "$tmp" --no-color || ok=0
        else ok=0; fi
      fi
      rm -f "$tmp"
    fi
    if [ "$ok" = 1 ]; then echo "$hash" > "$marker"; status="INSTALLED"; else status="ERROR"; bad "This environment failed; see install_log.txt."; fi
  fi
  check="MISSING"
  if [ -x "$py" ]; then
    say "Import check..."
    if run "$py" "$HERE/check_env.py" "$key" "$PROJECT"; then check="WORKS"; else check="ERROR"; CHECK_FAIL=1; fi
  fi
  SUMMARY+=("$(printf '%-10s %-12s %s' "$key" "$status" "$check")")
done

# --------------------------------------------------------------------------- launchers / menu entry
section "Launchers"
chmod +x "$PROJECT/MLIP_Start.sh" "$PROJECT/MLIP_Start.command" "$PROJECT/MLIP_Studio_Next.sh" "$PROJECT/MLIP_Studio_Next.command" "$PROJECT/MLIP_Active_Learning.sh" "$PROJECT/Particle_Lab.sh" "$PROJECT/Optics_Lab.sh" "$HERE/uninstall.sh" 2>/dev/null
if [ "$OS" = Linux ] && [ -x "$ENV_ROOT/gui/bin/python" ]; then
  apps="${XDG_DATA_HOME:-$HOME/.local/share}/applications"; mkdir -p "$apps"
  cat > "$apps/mlip-studio-next.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=MLIP Workbench
Comment=Materials AI Workbench
Exec="$PROJECT/MLIP_Studio_Next.sh"
Path=$PROJECT
Terminal=false
Categories=Science;Education;Physics;
DESK
  good "Application-menu entry: $apps/mlip-studio-next.desktop"
  cat > "$apps/mlip-start.desktop" <<DESK
[Desktop Entry]
Type=Application
Name=MLIP Start
Comment=Start screen: MLIP Workbench and MLIP Active Learning Studio
Exec="$PROJECT/MLIP_Start.sh"
Path=$PROJECT
Terminal=false
Categories=Science;Education;Physics;
DESK
  good "Application-menu entry: $apps/mlip-start.desktop"
fi
good "Start the program with:  $PROJECT/MLIP_Start.$([ "$OS" = Darwin ] && echo command || echo sh)"

section "SUMMARY"
printf '%-10s %-12s %s\n' ENV INSTALL CHECK | tee -a "$LOG"
for line in "${SUMMARY[@]}"; do echo "$line" | tee -a "$LOG"; done
[ "$WANT_MS" = 1 ] || say "MatterSim was not installed (optional). Re-run with MLIP_WITH_MATTERSIM=1 to add it."
[ "$WANT_ICET" = 1 ] || say "icet (cluster expansion) was not installed (optional). Re-run with MLIP_WITH_ICET=1 to add it."
say "Model weights are downloaded from the internet on the first calculation."
say "Install log: $LOG"
[ "$CHECK_FAIL" = 0 ] || { warn "Some environments failed their import check; see the log and the FAQ in Help."; exit 2; }
exit 0
