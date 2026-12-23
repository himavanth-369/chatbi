# ChatBI

Offline-first conversational BI for structured datasets, running entirely
against locally-hosted LLMs.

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
5. Remembers the last few turns of conversation, so a follow-up question
   like "which one performed best?" resolves against the previous answer.
6. If a question can't actually be answered from the data (most often a
   causal "why did X happen" question), says so plainly instead of
   inventing a plausible-sounding cause.

## Screenshots

_Add a screenshot of the chat view with a chart, and one of the model/
dataset sidebar, before publishing — `ui/static/css/style.css` uses a
dark, minimal theme that photographs well for a README or LinkedIn post._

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
- Settings persisted to a local YAML file; no accounts, no cloud calls
- One-click installer/launcher scripts for Windows, macOS, and Linux

## Architecture

```
User
 -> UI
 -> Dataset Loader -> Data Profiler
 -> Conversation Manager
 -> LLM Provider -> Prompt / Planner -> Generated Analysis
 -> Validator -> Executor -> Result
 -> Visualization
 -> Response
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

If you don't have a model yet, ChatBI runs immediately without one, using
a small built-in rule-based engine (see `models/runtime.py`'s
`RuleBasedDemoProvider`) so the whole pipeline is demoable with zero setup.

## Installation

**Requirements:** Python 3.10+.

### Windows — no command line needed

1. Unzip the project folder anywhere.
2. Double-click **`install.bat`**. First run sets up a private Python
   environment and installs dependencies (a few minutes); it then starts
   ChatBI and opens it in your browser at `http://127.0.0.1:5000`.
3. Double-click **`close.bat`** to stop it. Run `install.bat` again any
   time to start back up.

### macOS / Linux

```bash
cd chatbi
./install.sh
```

Stop it with `./close.sh`.

### Manual setup (any OS)

```bash
cd chatbi
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python app.py
```

Then open `http://127.0.0.1:5000`.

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

After installation (see above), open `http://127.0.0.1:5000`, click
**Use sample data** (or upload your own file), optionally enter a local
model path under **Model** and click **Load model**, and start asking
questions.

## Example questions

```
What were our top 5 products by revenue?
Show monthly revenue trend
Which region has the highest average order value?
What's the average order value by category?
Now only for the North region
Why did revenue decrease in Q2?
```

The last one is intentional: ChatBI will tell you it cannot establish
causation from this dataset rather than guessing at a reason.

## Project structure

```
chatbi/
├── app.py                     Flask routes only - no business logic
├── install.bat / close.bat    Windows setup/start and stop
├── install.sh / close.sh      macOS/Linux equivalents
├── requirements.txt
├── CODE_GUIDE.md              Full internal architecture documentation
├── LICENSE
│
├── core/                      The BI engine: agent, planner, validator,
│                               executor, conversation memory
├── data/                      Dataset loading and profiling
├── models/                    Model discovery, validation, runtime
├── visualization/             Chart generation
├── ui/                        Templates, CSS, and frontend JS
├── sample_data/                Bundled demo dataset
├── local_models/README.md      Where to put a .gguf file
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
