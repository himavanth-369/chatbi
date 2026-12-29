<h1 align="center">ChatBI</h1>

<p align="center"><b>Ask your spreadsheet questions in plain English, with a local LLM. Your data stays on your machine.</b></p>

<p align="center">
  <a href="https://github.com/himavanth-369/chatbi/actions/workflows/tests.yml"><img src="https://github.com/himavanth-369/chatbi/actions/workflows/tests.yml/badge.svg" alt="Tests"></a>
  <img src="https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white" alt="Python 3.10+">
  <img src="https://img.shields.io/badge/Flask-3-000000?logo=flask&logoColor=white" alt="Flask 3">
  <img src="https://img.shields.io/badge/inference-llama.cpp%20%2F%20GGUF-6f42c1" alt="llama.cpp / GGUF">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="MIT license"></a>
</p>

<p align="center">
  <a href="#installation">Install</a> ·
  <a href="#features">Features</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="CODE_GUIDE.md">Code guide</a> ·
  <a href="#security-limitations">Security</a>
</p>

---

## Try it in a minute

No model download needed. A built-in rule-based engine handles common questions.

```bash
git clone https://github.com/himavanth-369/chatbi.git
cd chatbi
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Open <http://127.0.0.1:5000>, click **Use sample data**, and ask *"What were our top 5 products by revenue?"*

## Screenshots

**Chat:** a question, the computed answer and its chart.

![ChatBI chat view showing top 5 products by revenue](docs/screenshots/chat.png)

**Graph tab:** charts built directly, without a model.

![ChatBI graph tab showing revenue by region](docs/screenshots/graph.png)

<sub>Captured with the bundled sample data and the built-in demo engine.</sub>

## Why it is built this way

LLMs are unreliable at arithmetic, so ChatBI never asks one to do any. The model only **plans** the analysis as a few lines of pandas. That code is **validated** with Python's AST, **executed** in a separate process with a timeout, and the model then phrases an answer around the computed result.

Load a CSV or XLSX file, point ChatBI at a local GGUF model (or don't —
it works without one, using a built-in fallback), and ask questions about
your data in plain English. Every answer is grounded in a real pandas
computation against your real DataFrame — the model never calculates a
number itself, it only picks the operation and phrases the sentence
around a result ChatBI already computed.

```
"What were our top 5 products by revenue?"
"Show monthly revenue trend"
"Which region has the highest average order value?"
```

**For the internal architecture — LLM runtime, prompt design, the
generated-code pipeline, and exactly how to swap in a different model
runtime — see [CODE_GUIDE.md](CODE_GUIDE.md).** This README only covers
installing and running ChatBI.

## What ChatBI does

1. Loads a CSV or XLSX dataset and profiles its schema (types, missing
   values, ranges, categories) without ever sending raw rows to a model.
2. Lets you select a local GGUF model by typing its path — no source
   code editing, no config file hunting.
3. Turns a natural-language question into a small pandas analysis plan,
   validates that plan, and executes it against the actual data.
4. Returns an answer with the real computed numbers, a chart when one is
   useful, and an expandable "Analysis details" panel showing exactly
   what was computed and the generated Python behind it.
5. With a GGUF model loaded, passes the last few turns to it, so a follow-up question
   like "which one performed best?" resolves against the previous answer.
6. If a question can't actually be answered from the data (most often a
   causal "why did X happen" question), says so plainly instead of
   inventing a plausible-sounding cause.

## Features

- Local CSV/XLSX loading with automatic schema profiling and date
  detection
- Model-agnostic local inference through `llama-cpp-python` — works with
  any compatible GGUF model, selected by path, no code changes
- A dependency-free rule-based fallback engine, so the full pipeline
  works out of the box with zero model setup
- Generated-code analysis pipeline with AST-based validation and
  sandboxed, timeout-enforced execution — see [Security](#security-limitations)
- Automatic chart generation (bar/line/pie) from the real computed result
- Multi-turn conversation memory scoped to the current dataset
- Explicit honesty about causal questions the data can't answer
- A dedicated **Graph tab** for direct, deterministic charts (pick a
  group-by column, a metric, an aggregation, and bar/line/pie) without
  going through the model at all
- A native OS file-picker for choosing a local model file, alongside
  manual path entry (which always works, even where a picker cannot)
- Settings persisted to a local YAML file; no accounts, no cloud calls
- One-click installer/launcher scripts for Windows, macOS, and Linux
- A **Check local runtime** diagnostic that verifies Python, llama-cpp-python,
  and the configured model step by step
- Honest model status at every stage (`Ready` / `Not loaded` / `Local
  runtime unavailable` / `Model load failed`) — a failed load is always
  shown as a failure, never silently swapped for the demo engine

## Architecture

```mermaid
flowchart LR
    Q[Question] --> P[Planner<br/>local LLM or demo engine]
    S[Schema profile<br/>no raw rows] --> P
    P --> V{AST validator}
    V -->|rejected| X[Error shown]
    V -->|safe| E[Sandboxed executor<br/>with timeout]
    D[(Your CSV / XLSX)] --> E
    E --> R[Computed result]
    R --> C[Chart]
    R --> A[Plain-English answer]
```

Full explanation of every stage, every module, the model runtime, the
prompts, and the safety layer: **[CODE_GUIDE.md](CODE_GUIDE.md)**. That
document is the one to read if you want to understand or modify how any
of this actually works — this README only covers running it.

## How it works

The model is never trusted to compute a number itself. It receives a
compact schema (not raw data), proposes a small pandas snippet, and
that snippet — after being checked for anything unsafe — is what
actually runs against your real dataset. The model gets called a second
time afterward, only to phrase a sentence around the number that
computation produced. See [CODE_GUIDE.md](CODE_GUIDE.md) for the full
reasoning.

## Supported input formats

CSV, TSV, and Excel (`.xlsx`, `.xls`). Deliberately not more than that —
see [Known limitations](#known-limitations).

## Model requirements

Any model in **GGUF format**, run through `llama-cpp-python` (llama.cpp's
Python bindings). "Model-agnostic" means exactly that — any compatible
GGUF file works by typing its path in, not that every model architecture
or file format from anywhere is supported.

`install.bat`/`install.sh` try to install `llama-cpp-python` automatically
on first run, preferring a prebuilt CPU wheel so most people never need a
C++ compiler at all (see [Installation](#installation) and
[CODE_GUIDE.md](CODE_GUIDE.md) for the exact strategy and why). It's an
optional dependency either way — a failure there doesn't stop ChatBI from
starting, it just means the sidebar will say "Local runtime unavailable"
until it's resolved, and chat keeps working through the built-in demo
engine in the meantime. Use **Advanced → Check local runtime** in the
Model panel to see exactly which step failed.

If you don't have a model yet, ChatBI runs immediately without one, using
a small built-in rule-based engine (see `models/runtime.py`'s
`RuleBasedDemoProvider`) so the whole pipeline is demoable with zero setup.

### A note on Ollama

ChatBI's own model runtime is **llama.cpp / GGUF**, described above. Some
people also have [Ollama](https://ollama.com) installed for other tools.
ChatBI ships optional convenience scripts (`ollama-start.bat`,
`ollama-stop.bat`, `start-with-ollama.bat`) purely to make it easy to have
Ollama running in the background if you use it for something else — they
do not make ChatBI use Ollama for inference. There is no Ollama
`LLMProvider` in this codebase. Starting Ollama alongside ChatBI does not
change what "Load model" loads or how chat answers questions. See
[CODE_GUIDE.md](CODE_GUIDE.md) for the full distinction.

## Installation

**Requirements:** Python 3.10+ (3.10–3.12 recommended — see below).

> **Important — read this before running `pip install -r requirements.txt`
> yourself:** that file deliberately does **not** include
> `llama-cpp-python` (the package that enables real local model
> inference). It's commented out there on purpose, because it needs a
> platform-specific prebuilt wheel or a compiler, which `pip install -r`
> alone can't negotiate reliably. `install.bat`/`install.sh` handle it as
> a **separate, second step** with a proper fallback strategy — see
> [CODE_GUIDE.md § Windows Installation Strategy](CODE_GUIDE.md#windows-installation-strategy).
> If you only run `pip install -r requirements.txt` by hand (skipping the
> installer scripts), ChatBI will run fine but will say **"Local runtime
> unavailable"** and use the built-in demo engine — that's expected, not
> a bug. Run the installer script, or `pip install llama-cpp-python`
> yourself, to get real model inference.

### Windows

1. Clone the repository, or download it as a ZIP and unzip it.
2. Double-click **`install.bat`** once. This detects Python, creates a
   private virtual environment, installs the packages in
   `requirements.txt`, and — as its own explicit second step — attempts
   to set up local model support (prebuilt CPU wheel first, with a
   fallback attempt and a real import-based verification — never a
   guess). Everything it does is logged to `logs/install.log`. On a
   fresh install, it finishes by starting ChatBI automatically.
3. From then on, double-click **`start.bat`** to launch ChatBI (it waits
   for the server to actually respond before opening your browser — no
   fixed delay), and **`stop.bat`** to shut it down cleanly. Re-running
   `install.bat` is only needed if you want to repair the environment; it
   won't reinstall everything or restart a session that's already
   configured.

Optional, and unrelated to ChatBI's own model runtime (see above):
**`ollama-start.bat`** / **`ollama-stop.bat`** to manage a background
Ollama process, or **`start-with-ollama.bat`** to start both at once.

### macOS / Linux

```bash
cd chatbi
./install.sh
```

Stop it with `./close.sh`. Same two-step dependency split as Windows
applies here too — `install.sh` installs `requirements.txt` and then
separately attempts `llama-cpp-python`.

### Manual setup (any OS)

```bash
cd chatbi
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Then open `http://127.0.0.1:5000`. This gets you the full app immediately
via the demo engine — see the callout above if you also want real local
model inference, which this manual path does **not** install by itself:

```bash
pip install llama-cpp-python
```

## Configuration

Settings are persisted in `config/config.yaml` and editable from the
Settings panel in the UI — model runtime parameters (context length,
temperature, max tokens, CPU threads, GPU layers), data limits (max file
size, preview rows, date auto-detection), analysis limits (execution
timeout, max generated code size, chart toggle), and appearance.

To reset everything to defaults, delete `config/config.yaml` and restart
— it's regenerated automatically. Full detail: [CODE_GUIDE.md § Settings
Persistence](CODE_GUIDE.md#settings-persistence).

## Running the application

After installation (see above), run `start.bat` (Windows) or `./install.sh`
(macOS/Linux) if you haven't already, then open `http://127.0.0.1:5000`.
Click **Use sample data** (or upload your own file), optionally enter a
local model path under **Model** — or click **Choose file** for a native
file-selection dialog instead of typing the path — and click **Load
model**, and start asking questions.

## Example questions

```
What were our top 5 products by revenue?
Show monthly revenue trend
Which region has the highest average order value?
What's the average order value by category?
Now only for the North region
Why did revenue decrease in Q2?
```

Follow-ups such as *"Now only for the North region"* need a loaded GGUF model: the built-in fallback engine treats each question on its own.

The last one is intentional: ChatBI will tell you it cannot establish
causation from this dataset rather than guessing at a reason.

## Project structure

```
chatbi/
├── app.py                     Flask routes only - no business logic
├── install.bat                Windows: one-time setup + local model support
├── start.bat / stop.bat       Windows: launch / stop (use these day to day)
├── ollama-start.bat / ollama-stop.bat   Optional - unrelated Ollama runtime
├── start-with-ollama.bat      Optional convenience: starts both
├── install.sh / close.sh      macOS/Linux equivalents
├── requirements.txt
├── CODE_GUIDE.md              Full internal architecture documentation
├── LICENSE
│
├── core/                      The BI engine: agent, planner, validator,
│                               executor, conversation memory, native
│                               file picker, manual chart builder
├── data/                      Dataset loading and profiling
├── models/                    Model discovery, validation, runtime
├── visualization/             Chart generation
├── ui/                        Templates, CSS, and frontend JS
├── sample_data/                Bundled demo dataset
├── local_models/README.md      Where to put a .gguf file
├── logs/install.log            Installer diagnostic output
└── tests/                      unittest suite
```

## Security limitations

Generated code is checked by an AST-based validator (no imports, no
filesystem/network access, no function/class definitions, no references
to nonexistent columns) and then run in a sandboxed subprocess with a
restricted builtin set and a hard timeout.

**This validation layer reduces obvious unsafe operations but should not
be considered a security boundary for hostile code.** It is designed
against a well-behaved model occasionally producing an odd column
reference, not against a deliberate attempt to escape the sandbox. Full
detail and reasoning: [CODE_GUIDE.md § Security](CODE_GUIDE.md#security).

## Troubleshooting

- **"Local runtime unavailable" won't go away.** Open **Advanced → Check
  local runtime** in the Model panel — it walks through Python, whether
  `llama-cpp-python` imports, its version, and the configured model path,
  and tells you exactly which step is the problem. Full detail from the
  install attempt itself is in `logs/install.log`.
- **`install.bat` didn't install local model support.** This is expected
  on some machines and isn't a bug — see [CODE_GUIDE.md § Windows
  Installation Strategy](CODE_GUIDE.md#windows-installation-strategy) for
  exactly what was tried and why. ChatBI works fully via the demo engine
  either way; re-run `install.bat` any time to try again.
- **ChatBI won't start / `start.bat` times out.** Check
  `chatbi_server.log` for the actual error near the end of the file.
- **A model was "loaded" before but isn't after restarting.** If the
  model file was moved, renamed, or deleted, ChatBI detects this on
  restart and reports it plainly (state: "Model load failed") rather than
  silently pretending nothing changed — see
  [CODE_GUIDE.md](CODE_GUIDE.md).

## Known limitations

- Supports CSV/TSV/XLSX only — no databases, PDFs, or API connectors.
- The rule-based fallback engine (used when no model is loaded) handles a
  fixed set of common question shapes; it is not a language model and
  will not understand arbitrary phrasing as well as a real GGUF model
  will.
- Causal questions ("why did X happen") are answered honestly, not
  cleverly — ChatBI does not attempt causal inference or attribute
  changes to factors not present in the dataset.
- No authentication, multi-user support, or cloud deployment story. This
  is a local, single-user tool by design.
- The sandbox around generated code is defense-in-depth, not a hardened
  security boundary (see above).

## Future possibilities

Ideas that fit the existing architecture without a rewrite, should this
project continue: a second `LLMProvider` implementation for a runtime
other than llama.cpp (Ollama, for instance — see [CODE_GUIDE.md § How to
Replace the Model](CODE_GUIDE.md#how-to-replace-the-model)); support for
reading multiple related sheets from one Excel file; a lightweight
export of a conversation's charts to a single report file.

## License

MIT. See [LICENSE](LICENSE).
