#!/bin/zsh
# Lance OpenTKeeper. S'il est déjà ouvert, ramène sa fenêtre au premier plan.

export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
BIN="$HOME/.venvs/opentkeeper/bin"
LOG="$HOME/Library/Logs/OpenTKeeper.log"

echec() {
  echo
  echo "════════════════════════════════════════"
  echo "ÉCHEC : $1"
  echo "════════════════════════════════════════"
  exit 1
}

# La version installée avec pipx prend le relais sur un Mac sans le dossier de développement.
APPLI="$BIN/opentkeeper"
[[ -x "$APPLI" ]] || APPLI="$(command -v opentkeeper)" || echec "OpenTKeeper n'est pas installé sur ce Mac."

if PID="$(pgrep -U $UID -f '/bin/opentkeeper$' | head -1)" && [[ -n "$PID" ]]; then
  echo "▶ OpenTKeeper est déjà ouvert"
  PYTHON="$(head -1 "$APPLI")"
  "${PYTHON#\#!}" -c "
import AppKit, sys
app = AppKit.NSRunningApplication.runningApplicationWithProcessIdentifier_(int(sys.argv[1]))
app and app.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps)" "$PID"
else
  echo "▶ Lancement d'OpenTKeeper"
  mkdir -p "${LOG:h}"
  nohup "$APPLI" >"$LOG" 2>&1 </dev/null &!
  PID=$!
  sleep 3
  kill -0 $PID 2>/dev/null || { cat "$LOG"; echec "OpenTKeeper s'est arrêté au démarrage (détail ci-dessus)."; }
fi

# Tout s'est bien passé : cette fenêtre du Terminal ne sert plus, on la ferme.
if [[ "$TERM_PROGRAM" == "Apple_Terminal" ]]; then
  FENETRE="$(tty)"
  ( sleep 1
    osascript >/dev/null 2>&1 <<FIN
tell application "Terminal"
  close (every window whose tty of selected tab is "$FENETRE") saving no
  if (count of windows) is 0 then quit
end tell
FIN
  ) &!
fi
exit 0
