#!/usr/bin/env bash
# Athena launcher for the NUC (Ubuntu). Installed as ~/.local/bin/athena by nuc-setup.sh.
#   athena            start chatting
#   athena brief      morning brief: weather, headlines, reminders (text)
#   athena library    update the searchable library of your files (library-folders.txt)
#   athena tutor      learn a task from a YouTube tutorial: tutor learn <link> | list | approve <file> | reject <file>
#   athena memory     what she remembers about you: memory show | status | update | undo (updates nightly at 03:30)
#   athena saves      your saved Instagram posts: saves digest (sort new ones, to-do note, interests) | status
#   athena power      is power mode (the gaming PC's brain) in use right now?
#   athena local      local-only mode ON: nothing goes to Claude/Gemini/Groq/OpenRouter
#   athena cloud      local-only mode OFF
#   athena status     show whether local-only mode is on
#   athena check      test which AIs on the team are connected
#   athena services   show whether Athena's background services are running
#   athena serve      start her server for the HUD (the PC's `athena hud` runs this for you)
#   athena repair     rebuild the add-ons (file library, PDF reader, voice)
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
    tutor)   shift; HF_HUB_OFFLINE=1 "$PY" -W ignore "$OJ/athena_tutor.py" "$@" ;;
    memory)  shift; python3 "$OJ/athena_memory.py" "$@" ;;
    saves)   shift; python3 "$OJ/athena_saves_digest.py" "$@" ;;
    brief)   "$PY" "$OJ/athena_brief.py" text ;;
    services)
        for s in ollama athena-router athena-preload; do
            printf '%-16s %s\n' "$s" "$(systemctl is-active "$s" 2>/dev/null || true)"
        done ;;
    serve-foreground)
        # For the athena-server system service (nuc-server-service.sh): run in the
        # foreground, so systemd restarts her server within seconds if it ever stops.
        clear_session_lock
        export VIRTUAL_ENV="$VENV"
        if [[ -f "$HOME/.config/athena/server.key" ]]; then
            OPENJARVIS_API_KEY="$(tr -d '\r\n' < "$HOME/.config/athena/server.key")"
            export OPENJARVIS_API_KEY
        fi
        exec "$JARVIS" serve --host 127.0.0.1 --port 8000 ;;
    serve)
        # Her server for the HUD (chat, tools, voice), on 127.0.0.1:8000 only; the PC
        # reaches it through an SSH tunnel (`athena hud` on the PC does this).
        if ss -ltn | grep -q '127.0.0.1:8000 '; then echo "Athena's server is already running."; exit 0; fi
        if systemctl is-enabled --quiet athena-server 2>/dev/null; then
            # The service brings it back by itself after a crash; just wait for it.
            for _ in $(seq 1 120); do ss -ltn | grep -q '127.0.0.1:8000 ' && break; sleep 1; done
            if ss -ltn | grep -q '127.0.0.1:8000 '; then echo "Athena's server is running."; exit 0; fi
            echo "Athena's server service isn't up; see: journalctl -u athena-server"; exit 1
        fi
        clear_session_lock
        export VIRTUAL_ENV="$VENV"
        # Every /v1 request must carry this key (Authorization: Bearer). The app hands it
        # to the HUD in memory, so nothing on the PC can fetch it over loopback.
        if [[ -f "$HOME/.config/athena/server.key" ]]; then
            OPENJARVIS_API_KEY="$(tr -d '\r\n' < "$HOME/.config/athena/server.key")"
            export OPENJARVIS_API_KEY
        fi
        mkdir -p "$OJ/logs"
        setsid nohup "$JARVIS" serve --host 127.0.0.1 --port 8000 >"$OJ/logs/serve.log" 2>&1 < /dev/null &
        for _ in $(seq 1 120); do ss -ltn | grep -q '127.0.0.1:8000 ' && break; sleep 1; done
        if ss -ltn | grep -q '127.0.0.1:8000 '; then echo "Athena's server is running."
        else echo "Athena's server didn't start; see $OJ/logs/serve.log"; exit 1; fi ;;
    repair)
        echo "Rebuilding the add-ons (file library, PDF reader, voice)..."
        cd "$OJ/src"
        uv pip install --python "$PY" -e ./rust/crates/openjarvis-python pdfplumber
        # Voice for the HUD; the CPU build of torch is a fraction of the size of the default.
        uv pip install --python "$PY" torch --index-url https://download.pytorch.org/whl/cpu
        uv pip install --python "$PY" -e ".[voice,speech,server]"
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
        sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//' ;;
esac
