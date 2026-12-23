#!/usr/bin/env bash
# ChatBI - installer / launcher for macOS and Linux.
# Double-click won't run a shell script on most systems by default, so:
# open a terminal in this folder and run:  ./install.sh
set -e
cd "$(dirname "$0")"

echo "================================================"
echo "  ChatBI - Local Conversational BI"
echo "  Installer / Launcher"
echo "================================================"
echo

# ---------------------------------------------------------------------
# 0. Already running? Just open the browser.
# ---------------------------------------------------------------------
if [ -f chatbi.pid ]; then
    EXISTING_PID=$(cat chatbi.pid)
    if [ -n "$EXISTING_PID" ] && kill -0 "$EXISTING_PID" 2>/dev/null; then
        echo "ChatBI already appears to be running."
        echo "Opening it in your browser..."
        (command -v xdg-open >/dev/null && xdg-open http://127.0.0.1:5000) \
            || (command -v open >/dev/null && open http://127.0.0.1:5000) \
            || echo "Open this in your browser: http://127.0.0.1:5000"
        exit 0
    fi
fi

# ---------------------------------------------------------------------
# 1. Check Python is installed
# ---------------------------------------------------------------------
PYTHON_BIN=""
for candidate in python3 python; do
    if command -v "$candidate" >/dev/null 2>&1; then
        PYTHON_BIN="$candidate"
        break
    fi
done

if [ -z "$PYTHON_BIN" ]; then
    echo "[ERROR] Python 3 was not found on this computer."
    echo "Install it from https://www.python.org/downloads/ (or via your"
    echo "system's package manager), then run this script again."
    exit 1
fi

echo "Found $($PYTHON_BIN --version)"
echo

# ---------------------------------------------------------------------
# 2. Create virtual environment (first run only)
# ---------------------------------------------------------------------
if [ ! -d venv ]; then
    echo "Setting up ChatBI for the first time - this only happens once..."
    "$PYTHON_BIN" -m venv venv
fi

# ---------------------------------------------------------------------
# 3. Install / update required packages
# ---------------------------------------------------------------------
echo "Installing required packages (this can take a few minutes the first time)..."
venv/bin/python -m pip install --upgrade pip --quiet
venv/bin/python -m pip install -r requirements.txt --quiet
echo "Packages ready."
echo

# ---------------------------------------------------------------------
# 3.5. Attempt to install local-model support (optional, non-blocking)
# ---------------------------------------------------------------------
if venv/bin/python -c "import llama_cpp" >/dev/null 2>&1; then
    echo "Local model support is already installed."
else
    echo "Setting up local model support - lets ChatBI run a real GGUF model."
    echo "This step is optional: ChatBI works without it, using a built-in"
    echo "demo engine instead, so it is fine if this does not succeed."
    echo
    if venv/bin/python -m pip install llama-cpp-python --quiet; then
        echo "Local model support installed."
    else
        echo "Local model support could not be installed automatically. This is"
        echo "usually because it needs a C++ compiler on this machine to build"
        echo "from source. ChatBI will still run normally using its built-in"
        echo "demo engine. To try again later, run:"
        echo "    venv/bin/pip install llama-cpp-python"
    fi
fi
echo

# ---------------------------------------------------------------------
# 4. Start the server in the background
# ---------------------------------------------------------------------
rm -f chatbi.pid
nohup venv/bin/python app.py > chatbi_server.log 2>&1 &
DISOWN_PID=$!
disown 2>/dev/null || true

echo "Starting ChatBI..."
for i in $(seq 1 30); do
    if [ -f chatbi.pid ]; then
        break
    fi
    sleep 1
done

sleep 1
(command -v xdg-open >/dev/null && xdg-open http://127.0.0.1:5000) \
    || (command -v open >/dev/null && open http://127.0.0.1:5000) \
    || echo "Open this in your browser: http://127.0.0.1:5000"

echo
echo "================================================"
echo "  ChatBI is running at http://127.0.0.1:5000"
echo "  To stop it, run: ./close.sh"
echo "================================================"
