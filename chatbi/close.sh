#!/usr/bin/env bash
# Cleanly stops the ChatBI server started by install.sh
cd "$(dirname "$0")"

echo "Stopping ChatBI..."

STOPPED=0

if [ -f chatbi.pid ]; then
    PID=$(cat chatbi.pid)
    if [ -n "$PID" ] && kill -0 "$PID" 2>/dev/null; then
        kill "$PID" 2>/dev/null
        sleep 1
        # force-kill if it's still hanging around
        kill -0 "$PID" 2>/dev/null && kill -9 "$PID" 2>/dev/null
        STOPPED=1
    fi
    rm -f chatbi.pid
fi

if [ "$STOPPED" = "1" ]; then
    echo "ChatBI has been stopped."
else
    echo "ChatBI does not appear to be running - nothing to stop."
fi
