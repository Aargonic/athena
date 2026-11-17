#!/usr/bin/env bash
# Athena launcher for the NUC (Ubuntu). Installed as ~/.local/bin/athena by nuc-setup.sh.
#   athena            start chatting
#   athena brief      morning brief: weather, headlines, reminders (text)
#   athena library    update the searchable library of your files (library-folders.txt)
#   athena power      is power mode (the gaming PC's brain) in use right now?
#   athena local      local-only mode ON: nothing goes to Claude/Gemini/Groq/OpenRouter
#   athena cloud      local-only mode OFF
#   athena status     show whether local-only mode is on
#   athena check      test which AIs on the team are connected
#   athena services   show whether Athena's background services are running
#   athena repair     rebuild the add-ons (file library and PDF reader)
# Set ATHENA_CTX to change her short-term memory size (default 16384 tokens).

set -euo pipefail
OJ="${OPENJARVIS_HOME:-$HOME/.openjarvis}"
VENV="$OJ/.venv"
PY="$VENV/bin/python"
JARVIS="$VENV/bin/jarvis"
LOCK="$OJ/LOCAL_LOCK"
CTX="${ATHENA_CTX:-16384}"
KEYS="$HOME/.config/athena/keys.env"

# Free API keys (Gemini, Groq, OpenRouter) live here instead of Windows' setx.
if [[ -f "$KEYS" ]]; then set -a; source "$KEYS"; set +a; fi
export PATH="$HOME/.local/bin:$PATH"

show_mode() {
    if [[ -f "$LOCK" ]]; then
        if [[ "$(cat "$LOCK")" == "manual" ]]; then why="you turned it on"; else why="Athena turned it on"; fi
        echo -e "\e[33mLocal-only mode: ON ($why). Nothing is sent to the cloud. Turn off with: athena cloud\e[0m"
    else
        echo -e "\e[36mLocal-only mode: off. Athena can call Claude, Gemini, Groq and OpenRouter.\e[0m"
    fi
}

clear_session_lock() {
    # A lock Athena set herself lasts one session; a lock you set stays until `athena cloud`.
    if [[ -f "$LOCK" && "$(cat "$LOCK")" == "session" ]]; then rm -f "$LOCK"; fi
}

cmd="${1:-chat}"
case "$cmd" in
    local)   printf manual > "$LOCK"; show_mode ;;
    cloud)   rm -f "$LOCK"; show_mode ;;
    status)  show_mode ;;
    check)   uv run --script "$OJ/ai_team.py" --check ;;
    power)   "$PY" "$OJ/athena_router.py" --status ;;
    library) "$PY" "$OJ/athena_library.py" ;;
    brief)   "$PY" "$OJ/athena_brief.py" text ;;
    services)
        for s in ollama athena-router athena-preload; do
            printf '%-16s %s\n' "$s" "$(systemctl is-active "$s" 2>/dev/null || true)"
        done ;;
    repair)
        echo "Rebuilding the file-library add-on and PDF reader..."
        cd "$OJ/src"
        uv pip install --python "$PY" -e ./rust/crates/openjarvis-python pdfplumber
        echo "Done." ;;
    chat)
        clear_session_lock
        echo
        echo -e "  \e[36mATHENA  //  online\e[0m"
        show_mode
        "$PY" "$OJ/athena_router.py" --status || true
        echo -e "  \e[90mType your message. Ctrl+C to exit.\e[0m"
        echo
        exec "$JARVIS" chat --num-ctx "$CTX" ;;
    *)
        sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//' ;;
esac
