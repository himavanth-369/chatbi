"""ChatBI - local, model-agnostic conversational BI.

Run with:  python app.py
Then open: http://127.0.0.1:5000

See CODE_GUIDE.md for the full architecture write-up. In short: this file
only wires HTTP routes to the modules under core/, data/, and models/. It
deliberately contains no analysis logic, no prompt logic, and no model
logic itself - that separation is what lets each of those modules be
tested and reasoned about on their own.
"""
from __future__ import annotations

import logging
import os
import secrets
import uuid
from pathlib import Path

from flask import Flask, jsonify, render_template, request, session

from core.agent import BIAgent
from core.config import load_config, resolve_path, save_config
from core.conversation import ConversationStore
from core.manual_chart import GraphBuildError, build_manual_series
from core.native_picker import PickerUnavailableError, pick_gguf_file
from data.dataframe_manager import DataFrameManager
from data.loader import DatasetLoadError, UnsupportedFileError, load_dataset
from data.profiler import profile_dataframe
from models.manager import ModelManager
from visualization.chart_generator import generate_chart


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
log = logging.getLogger("chatbi")


BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(exist_ok=True)


app = Flask(__name__, template_folder="ui/templates", static_folder="ui/static")

# Generated fresh on every process start rather than hardcoded. ChatBI is a
# single-user local tool with no accounts, so the only thing this key
# protects is the session cookie holding a random per-browser-tab id - but
# a hardcoded secret is still bad practice worth avoiding for free.
app.secret_key = secrets.token_hex(32)

conversation_store = ConversationStore()
df_manager = DataFrameManager()
model_manager = ModelManager()

# Intentionally NOT calling ensure_loaded_from_config() here. ModelManager
# loads lazily on first use - see ModelManager.get_provider() for why that
# matters with the multiprocessing executor.


# --------------------------------------------------------------- utilities

def _session_id() -> str:

    if "sid" not in session:
        session["sid"] = str(uuid.uuid4())

    return session["sid"]


@app.errorhandler(Exception)
def handle_unexpected_error(err):
    """Last-resort safety net so an unhandled exception in any route
    returns a plain JSON message instead of an HTML traceback page or a
    broken response the frontend can't parse. The full exception still
    goes to the server log for debugging - it just never reaches the
    browser. See CODE_GUIDE.md -> "Error Handling" for the reasoning."""

    log.exception("Unhandled error in %s %s", request.method, request.path)

    return jsonify({
        "ok": False,
        "error": "Something went wrong on the server. Check the terminal/log for details.",
    }), 500


# ------------------------------------------------------------------ pages --

@app.route("/")
def index():
    return render_template("index.html")


# ---------------------------------------------------------------- dataset --

@app.route("/api/dataset/upload", methods=["POST"])
def upload_dataset():
    cfg = load_config()

    file = request.files.get("file")
    if file is None or file.filename == "":
        return jsonify({"ok": False, "error": "No file was provided."}), 400

    dest = UPLOAD_DIR / file.filename
    file.save(dest)

    log.info("Dataset uploaded: %s", file.filename)

    return _load_and_profile(dest, cfg)


@app.route("/api/dataset/sample", methods=["POST"])
def load_sample_dataset():
    cfg = load_config()
    sample_path = BASE_DIR / "sample_data" / "sales.csv"

    return _load_and_profile(sample_path, cfg)


def _load_and_profile(path: Path, cfg: dict):

    try:
        df = load_dataset(
            path,
            auto_detect_dates=cfg["data"]["auto_detect_dates"],
            max_file_size_mb=cfg["data"]["max_file_size_mb"],
        )
    except (DatasetLoadError, UnsupportedFileError) as e:
        log.warning("Dataset load rejected: %s", e)
        return jsonify({"ok": False, "error": str(e)}), 400

    profile = profile_dataframe(df, preview_rows=cfg["data"]["preview_rows"])

    sid = _session_id()
    df_manager.set_dataset(sid, df, path.name, profile, source_path=str(path))
    conversation_store.clear(sid)

    log.info("Dataset loaded: %s (%d rows, %d columns)", path.name, profile["row_count"], profile["column_count"])

    return jsonify({
        "ok": True,
        "filename": path.name,
        "row_count": profile["row_count"],
        "column_count": profile["column_count"],
        "columns": [c["name"] for c in profile["columns"]],
        "column_types": [{"name": c["name"], "type": c["type"]} for c in profile["columns"]],
        "preview": profile["preview"][:5],
    })


@app.route("/api/dataset/reload", methods=["POST"])
def reload_dataset():
    sid = _session_id()
    entry = df_manager.get(sid)

    if not entry or not entry.get("source_path"):
        return jsonify({"ok": False, "error": "There is no dataset to reload yet."}), 400

    cfg = load_config()
    log.info("Reloading dataset from disk: %s", entry["source_path"])

    return _load_and_profile(Path(entry["source_path"]), cfg)


@app.route("/api/dataset/status", methods=["GET"])
def dataset_status():
    sid = _session_id()
    entry = df_manager.get(sid)

    if not entry:
        return jsonify({"loaded": False})

    profile = entry["profile"]
    return jsonify({
        "loaded": True,
        "filename": entry["filename"],
        "row_count": profile["row_count"],
        "column_count": profile["column_count"],
        "column_types": [{"name": c["name"], "type": c["type"]} for c in profile["columns"]],
    })


@app.route("/api/dataset/profile", methods=["GET"])
def dataset_profile():
    sid = _session_id()
    entry = df_manager.get(sid)

    if not entry:
        return jsonify({"ok": False, "error": "No dataset loaded."}), 400

    return jsonify({"ok": True, "profile": entry["profile"]})


# ------------------------------------------------------------------ models --

@app.route("/api/models/list", methods=["GET"])
def models_list():
    return jsonify({
        "models": model_manager.list_models(),
        "status": model_manager.status(),
        "current": model_manager.current_model_details(),
    })


@app.route("/api/models/select", methods=["POST"])
def models_select():
    data = request.get_json(force=True) or {}
    path = data.get("path")

    if not path:
        return jsonify({"ok": False, "error": "No model path was provided."}), 400

    result = model_manager.select_model(path)

    if result.get("status") == "error":
        return jsonify({"ok": False, "error": result.get("message"), "result": result}), 400

    log.info("Model selection result: %s", result.get("status"))

    return jsonify({
        "ok": True,
        "result": result,
        "current": model_manager.current_model_details(),
    })


@app.route("/api/models/unload", methods=["POST"])
def models_unload():
    result = model_manager.unload_model()
    return jsonify({"ok": True, "result": result})


@app.route("/api/models/add_path", methods=["POST"])
def models_add_path():
    data = request.get_json(force=True) or {}
    path = data.get("path")

    if not path:
        return jsonify({"ok": False, "error": "No folder path was provided."}), 400

    model_manager.add_search_path(path)

    return jsonify({"ok": True, "models": model_manager.list_models()})


@app.route("/api/models/pick_file", methods=["POST"])
def models_pick_file():
    """Opens a native OS file-selection dialog on the machine running the
    server (which, for ChatBI, is the same machine viewing the browser
    tab). See core/native_picker.py for why this replaces a custom
    in-browser folder browser. Manual path entry always remains available
    regardless of whether this succeeds."""

    try:
        path = pick_gguf_file()
    except PickerUnavailableError as e:
        log.warning("Native file picker unavailable: %s", e)
        return jsonify({"ok": False, "error": str(e)}), 400

    return jsonify({"ok": True, "path": path})


@app.route("/api/models/self_check", methods=["GET"])
def models_self_check():
    """Backs the "Check local runtime" diagnostic - walks through Python
    environment, llama-cpp-python import, configured model path, and
    actual model initialization, stopping at the first failing layer."""

    return jsonify(model_manager.run_self_check())


# -------------------------------------------------------------------- chat --

@app.route("/api/chat", methods=["POST"])
def chat():
    sid = _session_id()
    entry = df_manager.get(sid)

    if not entry:
        return jsonify({"ok": False, "error": "Load a dataset before asking a question."}), 400

    data = request.get_json(force=True) or {}
    question = (data.get("question") or "").strip()

    if not question:
        return jsonify({"ok": False, "error": "The question is empty."}), 400

    cfg = load_config()
    agent = BIAgent(model_manager, conversation_store, cfg)

    log.info("Question received (dataset=%s): %s", entry["filename"], question)
    resp = agent.answer_question(sid, question, entry["df"], entry["profile"])

    if not resp.ok:
        log.warning("Question could not be answered: %s", resp.error)

    return jsonify({
        "ok": resp.ok,
        "answer": resp.answer,
        "chart": resp.chart,
        "explanation": resp.explanation,
        "code": resp.code,
        "error": resp.error,
        "result_table": resp.result_table,
    })


@app.route("/api/conversation/clear", methods=["POST"])
def clear_conversation():
    sid = _session_id()
    conversation_store.clear(sid)

    return jsonify({"ok": True})


# -------------------------------------------------------------------- graph --

@app.route("/api/graph", methods=["POST"])
def build_graph():
    """Backs the Graph tab. Deliberately separate from /api/chat: this
    never touches the LLM, the planner, or the validator/executor - the
    user picked the operation directly from a dropdown, so there is no
    generated code here that needs checking. See core/manual_chart.py."""

    sid = _session_id()
    entry = df_manager.get(sid)

    if not entry:
        return jsonify({"ok": False, "error": "Load a dataset before building a graph."}), 400

    data = request.get_json(force=True) or {}
    group_col = data.get("group_col")
    metric_col = data.get("metric_col")
    agg = data.get("agg", "sum")
    chart_type = data.get("chart_type", "bar")

    if not group_col or not metric_col:
        return jsonify({"ok": False, "error": "Choose a column to group by and a metric."}), 400

    try:
        series = build_manual_series(entry["df"], group_col, metric_col, agg=agg)
    except GraphBuildError as e:
        log.warning("Manual graph build rejected: %s", e)
        return jsonify({"ok": False, "error": str(e)}), 400

    chart_uri = generate_chart(series, chart_type)

    if not chart_uri:
        return jsonify({"ok": False, "error": "That combination didn't produce a chartable result."}), 400

    table = [{"label": str(idx), "value": float(val)} for idx, val in series.items()]

    return jsonify({"ok": True, "chart": chart_uri, "table": table})


# --------------------------------------------------------------- settings --

@app.route("/api/settings", methods=["GET"])
def get_settings():
    return jsonify(load_config())


@app.route("/api/settings", methods=["POST"])
def update_settings():
    new_cfg = request.get_json(force=True) or {}
    cfg = load_config()

    for section, values in new_cfg.items():
        if isinstance(values, dict):
            cfg.setdefault(section, {}).update(values)
        else:
            cfg[section] = values

    save_config(cfg)

    return jsonify({"ok": True, "config": cfg})


# ------------------------------------------------------------------- main --

if __name__ == "__main__":
    cfg = load_config()

    # Write our own PID to a file so close.bat / close.sh can shut this exact
    # process down cleanly, instead of guessing by window title or killing
    # every python.exe on the machine.
    pid_file = BASE_DIR / "chatbi.pid"
    try:
        pid_file.write_text(str(os.getpid()), encoding="utf-8")
    except OSError:
        pass

    log.info("ChatBI starting on http://%s:%s", cfg["server"]["host"], cfg["server"]["port"])

    try:
        # use_reloader=False even in debug mode: the reloader spawns a
        # second child process to actually serve requests, which would make
        # the PID we just wrote to chatbi.pid the wrong one to kill.
        app.run(
            host=cfg["server"]["host"],
            port=cfg["server"]["port"],
            debug=cfg["server"]["debug"],
            use_reloader=False,
        )
    finally:
        try:
            if pid_file.exists():
                pid_file.unlink()
        except OSError:
            pass
