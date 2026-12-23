# ChatBI — Developer Guide

This document explains how ChatBI works internally: the full data flow, what
each module is responsible for, how the local model is loaded and can be
replaced, the prompts used and why, the generated-code safety layer, and
the honest limitations of all of it. It exists so that if you (or anyone
else) come back to this code later, you can understand and change it
without reverse-engineering every file first.

If you only read one section, read [How to Replace the Model](#how-to-replace-the-model)
and [Prompt Engineering](#prompt-engineering) — those are the two places
most likely to need a change.

## Contents

1. [Architecture](#architecture)
2. [Directory Structure](#directory-structure)
3. [Model Runtime](#model-runtime)
4. [How to Replace the Model](#how-to-replace-the-model)
5. [Prompt Engineering](#prompt-engineering)
6. [Generated Code Pipeline](#generated-code-pipeline)
7. [Security](#security)
8. [Data Profiling](#data-profiling)
9. [Visualization](#visualization)
10. [Conversation Memory](#conversation-memory)
11. [Error Handling](#error-handling)
12. [Settings Persistence](#settings-persistence)
13. [Graph Tab](#graph-tab)
14. [Model Path Selection](#model-path-selection)
15. [Model Loading Failure States](#model-loading-failure-states)
16. [Model Runtime Diagnostics](#model-runtime-diagnostics)
17. [Windows Installation Strategy](#windows-installation-strategy)
18. [start.bat and stop.bat](#startbat-and-stopbat)
19. [Ollama Helper Scripts](#ollama-helper-scripts)

---

## Architecture

Every question follows the same path:

```
User
 -> UI (ui/static/js/app.js)
 -> Flask route (app.py: POST /api/chat)
 -> Dataset Loader (data/loader.py)         [only on upload/reload]
 -> Data Profiler (data/profiler.py)        [only on upload/reload]
 -> Conversation Manager (core/conversation.py)
 -> LLM Provider (models/runtime.py, chosen by models/manager.py)
 -> Prompt / Planner (core/planner.py)
 -> Generated Analysis (plain pandas code, as text)
 -> Validator (core/validator.py)
 -> Executor (core/executor.py)
 -> Result (a real pandas Series/DataFrame/scalar)
 -> Visualization (visualization/chart_generator.py)
 -> Response (core/agent.py assembles all of the above, app.py returns JSON)
```

`core/agent.py` is the single place that runs this whole sequence
(`BIAgent.answer_question`). Every other module below it does exactly one
job and nothing else. That separation is deliberate: it's what makes each
piece independently testable (see `tests/`) and what makes "replace the
model" or "change the chart style" a one-file change instead of a
scavenger hunt.

**Why each stage exists:**

- **Dataset Loader** — turns a file on disk into a DataFrame. Nothing else
  in the app touches a file path directly.
- **Data Profiler** — the LLM never sees raw rows. It sees a compact
  schema + statistics summary instead (see [Data Profiling](#data-profiling)).
  This is both cheaper (fewer tokens) and safer (no risk of the model
  "eyeballing" a wrong number from a data sample and reporting it back).
- **Conversation Manager** — keeps just enough of the last few
  question/answer pairs to resolve a follow-up like "which one performed
  best?" without re-sending the whole conversation transcript.
- **LLM Provider** — the *only* place that knows how to talk to a model.
  Everything upstream of it just calls `.generate(prompt)` and gets text
  back.
- **Planner** — builds the prompt, and parses the model's reply into a
  structured plan (columns used, chart type, explanation, code). This is
  the boundary between "free text a model produced" and "structured data
  the rest of the app can trust the shape of."
- **Validator** — the model's plan contains Python. This never runs
  untrusted code without checking it first.
- **Executor** — actually runs the validated code, against the real
  DataFrame, in a separate process with a timeout.
- **Visualization** — turns the real computed result into a chart. The
  model picks a chart *type* (bar/line/pie/none); it never draws anything
  or invents data points itself.
- **Response assembly** — `core/agent.py` calls the model a second time,
  after execution, just to phrase the final sentence around the real
  number. This second call is what makes the difference between "the
  model calculated 99980" (never true) and "the model was told the answer
  is 99980, and asked to say so in a sentence" (always true).

---

## Directory Structure

```
chatbi/
├── app.py                     Flask routes. No analysis/model/prompt logic lives here.
├── install.bat / close.bat    Windows one-click setup/start and stop.
├── install.sh / close.sh      Same, for macOS/Linux.
│
├── core/
│   ├── config.py              Load/save config/config.yaml.
│   ├── agent.py                Orchestrates the full pipeline for one question.
│   ├── planner.py              Builds the LLM prompt; parses the reply.
│   ├── validator.py            AST-based safety checks on generated code.
│   ├── executor.py              Runs validated code in a sandboxed subprocess.
│   └── conversation.py          Short per-session follow-up memory.
│
├── data/
│   ├── loader.py                CSV/XLSX/TSV loading, date auto-detection.
│   ├── profiler.py              Builds the schema/stats summary sent to the LLM.
│   └── dataframe_manager.py     Holds loaded DataFrames in memory per session.
│
├── models/
│   ├── scanner.py                Finds *.gguf files under configured folders.
│   ├── metadata.py               Reads a GGUF file's header (context length, etc).
│   ├── runtime.py                LLMProvider interface + two implementations.
│   └── manager.py                Path validation, load/unload, status, for the app.
│
├── visualization/
│   └── chart_generator.py       Turns a computed result into a chart image.
│
├── ui/
│   ├── templates/index.html      Single-page shell.
│   └── static/{css,js}/          Styling and all frontend logic.
│
├── sample_data/sales.csv         Bundled demo dataset.
├── local_models/README.md        Where to put a .gguf file.
└── tests/                        unittest suite (also runnable under pytest).
```

### `core/agent.py`

**What it does:** Runs the full plan → validate → execute → chart →
explain sequence for a single question.
**Why it exists:** So `app.py` doesn't need to know how analysis works,
and so the sequence can be tested end-to-end without a Flask server.
**What calls it:** `app.py`'s `/api/chat` route.
**What it calls:** `models/manager.py` (for a provider), `core/planner.py`,
`core/validator.py`, `core/executor.py`, `visualization/chart_generator.py`,
`core/conversation.py`.
**Input:** a session id, the question string, the loaded DataFrame, its
profile dict.
**Output:** an `AgentResponse` dataclass (ok flag, answer text, chart data
URI or None, explanation, generated code, error message, result table).

### `core/planner.py`

**What it does:** Builds the exact prompt text sent to whichever
`LLMProvider` is active, and parses the `<analysis>` block back out of
its response into an `AnalysisPlan`.
**Why it exists:** This is the only file that knows the prompt's exact
wording and the response format's exact grammar. If either changes, only
this file (and, for the demo provider, `models/runtime.py`) needs to change.
**What calls it:** `core/agent.py`.
**What it calls:** nothing (pure string building/parsing, no I/O).

### `core/validator.py`

**What it does:** Parses generated code into an AST and rejects anything
that imports, touches the filesystem/network, defines functions/classes,
accesses dunder attributes, or references a column that doesn't exist.
**Why it exists:** The plan's `code` field is free text a model produced.
This is the first of two checks before it is ever executed.
**What calls it:** `core/agent.py`, before every execution.
**What it calls:** nothing (uses only the stdlib `ast` module).

### `core/executor.py`

**What it does:** Runs already-validated code in a separate subprocess,
with a restricted set of builtins and a hard wall-clock timeout.
**Why it exists:** Second layer of defense, and the only way to actually
*stop* code that runs too long (a validator can't do that — it doesn't
run the code, it just reads it).
**What calls it:** `core/agent.py`.
**What it calls:** `multiprocessing`, `pandas`, `numpy` (inside the
sandboxed subprocess).

### `core/conversation.py`

**What it does:** Stores the last 6 question/answer turns per session id,
and renders the last 3 as plain text to prepend to the next prompt.
**Why it exists:** So "which one performed best?" has the previous
question's explanation and columns to refer to.
**What calls it:** `core/agent.py`.

### `data/loader.py`

**What it does:** Reads a CSV/TSV/XLSX file into a DataFrame, validates
size/extension, cleans column names, and auto-detects date-like text
columns.
**Why it exists:** Single place that knows how to turn a file into a
DataFrame, so nothing else needs to know about `pd.read_csv` vs
`pd.read_excel`.
**What calls it:** `app.py`'s dataset routes.

### `data/profiler.py`

**What it does:** Builds a compact per-column summary (type, missing %,
range/mean for numeric, top values for categorical, min/max for dates) and
renders it as a fixed-width text table.
**Why it exists:** See [Data Profiling](#data-profiling).
**What calls it:** `app.py` (to build the stored profile), `core/agent.py`
(to build the prompt's schema section via `profile_to_prompt_text`).

**Important coupling to know about:** `profile_to_prompt_text` left-justifies
each column name in a fixed 24-character field. `models/runtime.py`'s demo
provider parses that exact layout back into a column list, because it has
no real language understanding of its own. If you change that width, the
demo provider's `_parse_columns` needs to change with it. A real LLM
provider doesn't care about this — it just reads the table as text.

### `models/manager.py`

**What it does:** The single object the rest of the app talks to for
anything model-related: scanning for `.gguf` files, validating a
user-typed path, loading/unloading, and reporting status.
**Why it exists:** So `app.py` never touches `LocalGGUFProvider` or
`llama_cpp` directly — see [How to Replace the Model](#how-to-replace-the-model).
**What calls it:** `app.py`'s model routes, `core/agent.py` (via
`get_provider()`).
**What it calls:** `models/scanner.py`, `models/metadata.py`,
`models/runtime.py`, `core/config.py`.

### `models/runtime.py`

**What it does:** Defines the `LLMProvider` abstract interface, and two
concrete providers: `LocalGGUFProvider` (real inference via
`llama-cpp-python`) and `RuleBasedDemoProvider` (a dependency-free
fallback used when no real model is loaded).
**Why it exists:** This is the model-agnostic boundary. See below.

### `core/native_picker.py`

**What it does:** Opens a native OS "open file" dialog (via `tkinter`)
filtered to `.gguf` files, running on the same local machine as the
server. **Why it exists:** replaces an earlier custom in-browser
directory-listing UI that felt (and was) a dated imitation of a real file
explorer. Since ChatBI's Flask server and the browser viewing it are on
the same machine for every real deployment of this tool, popping a real
native dialog from the server process is both simpler and more
appropriate than building a web page that pretends to be Explorer/Finder.
**What calls it:** `app.py`'s `POST /api/models/pick_file` route.
**What it calls:** `tkinter.filedialog.askopenfilename`, wrapped so any
failure (no `tkinter`, no display) becomes a plain `PickerUnavailableError`
rather than an unhandled exception — manual path entry is unaffected
either way and remains the primary, always-available method.

### `core/manual_chart.py`

**What it does:** Backs the Graph tab: given a group-by column, a numeric
metric, an aggregation, and a chart type (all chosen from dropdowns, never
free text), runs one fixed `groupby(...).agg(...)` and hands the result to
`visualization/chart_generator.py`. **Why it exists:** to offer direct,
deterministic charting without going through the LLM at all — there is no
generated code here, so there is nothing for `core/validator.py` to check.
**What calls it:** `app.py`'s `POST /api/graph` route.

---

## Model Runtime

ChatBI does not hardcode any specific model. The abstraction is:

```
BIAgent
   |
   v
LLMProvider  (abstract: generate(prompt) -> text)
   |
   +-- LocalGGUFProvider   (real inference, via llama-cpp-python)
   |
   +-- RuleBasedDemoProvider   (no model needed, pattern-matches questions)
```

`ModelManager.get_provider()` is the only place that decides which
concrete provider `core/agent.py` gets. It always returns *something*
usable: the real model if one is loaded and ready, otherwise the demo
provider. `core/agent.py` never checks which one it got — it just calls
`.generate(...)`.

**Model path configuration:** stored in `config/config.yaml` under
`models.selected` (an absolute path to a `.gguf` file), plus runtime
settings (`context_length`, `temperature`, `max_tokens`, `n_threads`,
`n_gpu_layers`).

**GGUF discovery/validation:** `models/scanner.py` recursively walks the
folders listed in `models.search_paths` looking for `*.gguf` files, and
`models/metadata.py` does a best-effort binary parse of each file's GGUF
header to pull out context length, architecture, and name without loading
the whole (potentially multi-GB) file. `models/manager.py`'s
`validate_model_path()` is the actual gatekeeper for both scanned and
manually-typed paths: it checks the path exists, is a file (not a
directory), has a `.gguf` extension, and is readable — before anything
ever tries to load it.

**llama.cpp integration:** `LocalGGUFProvider.__init__` lazily imports
`llama_cpp.Llama` (so the package is optional — the app runs without it,
just without real inference) and constructs it with the configured
`n_ctx`, `n_threads`, `n_gpu_layers`. `generate()` calls the loaded model
with `max_tokens`/`temperature` and a stop sequence of `</analysis>` (so
the model doesn't keep rambling after it's answered) or three newlines.

**Lazy loading, and why:** `ModelManager` does not load a model at import
time. It loads on first real use, inside `get_provider()`. This matters
specifically because `core/executor.py` runs generated code in a
subprocess using Python's `multiprocessing` `spawn` method (required for
Windows compatibility). `spawn` re-imports the parent script in the child
process to reconstruct its globals. If model loading happened eagerly at
import time, every single analysis call would silently reload the entire
multi-gigabyte GGUF model in a throwaway child process that never even
uses it. Lazy loading avoids this because the child process never calls
`get_provider()` — it only calls `core.executor._worker`.

---

## How to Replace the Model

1. **Where the current provider is implemented:** `models/runtime.py`,
   class `LocalGGUFProvider`.
2. **Where model configuration is stored:** `config/config.yaml`, under
   the `models` section (path plus runtime settings). Read/written via
   `core/config.py`.
3. **How the UI passes the selected model:** the sidebar's "Model path"
   field posts to `POST /api/models/select`, which calls
   `ModelManager.select_model(path)`. That validates the path, saves it to
   config, and attempts to load it.
4. **How inference is called:** `core/agent.py` calls
   `self.model_manager.get_provider()` to get whichever `LLMProvider` is
   active, then calls `provider.generate(prompt, max_tokens=..., temperature=...)`.
   It never imports `llama_cpp` or any runtime-specific module itself.
5. **What interface a replacement provider must implement:** subclass
   `LLMProvider` (in `models/runtime.py`) and implement:
   - `generate(self, prompt: str, max_tokens: int, temperature: float) -> str`
   - `is_ready(self) -> bool` (optional override; default `True`)
6. **Which parts of ChatBI should NOT need modification:** `core/agent.py`,
   `core/planner.py`, `core/validator.py`, `core/executor.py`,
   `visualization/chart_generator.py`, and the entire UI. None of them
   know or care which provider is active.
7. **Example: migrating from one GGUF model to another.** No code
   changes at all — type the new file's path into the sidebar and click
   "Load model" (or select it from "Detected models" if it's in a scanned
   folder). This is exactly the workflow item 32 of the project brief
   describes: normal usage never requires editing source code.
8. **Moving from llama.cpp to another runtime (e.g. Ollama):** write a new
   class in `models/runtime.py` (e.g. `OllamaProvider(LLMProvider)`) that
   implements `generate()` by calling Ollama's HTTP API instead of
   `llama_cpp.Llama`. Then update `ModelManager._load_selected` (in
   `models/manager.py`) to construct that provider instead of
   `LocalGGUFProvider` — that is the *only* other file that references a
   concrete provider class by name. Everything from `core/agent.py`
   upward is unaffected, because it only ever depends on the
   `LLMProvider` interface.

---

## Prompt Engineering

There is exactly one prompt template in the whole project:
`core/planner.py`'s `SYSTEM_INSTRUCTIONS`, combined with the question and
schema in `build_prompt()`. It is worth reading in full before changing
it. What follows is the reasoning behind each part.

**Why it asks for a single `<analysis>` block with fixed fields:**
structured output is what makes the rest of the pipeline possible. If the
model just answered in free text, there would be no reliable way to
extract "the code to run" from "the model's commentary about the code."
The four fields (`columns_used`, `chart`, `explanation`, `code`) map
directly onto what the UI needs to render: the collapsible "Analysis
details" section shows `explanation` and `code`; `chart` picks which
matplotlib chart type to draw around the *actual* result; `columns_used`
is stored in conversation memory so a follow-up question has a hint about
what the previous answer was about.

**Why "only use column names that appear in the schema, do not invent
columns":** the validator will reject a hallucinated column name anyway
(see [Security](#security)), but telling the model up front means fewer
wasted round trips through validation failures.

**Why the causal-question instruction exists:** this is the most
important part of the prompt, and the one most likely to need attention
if you swap in a different model. Business questions are frequently
phrased causally ("why did revenue drop?") even though almost no
dataset ChatBI will ever see contains the fields that could actually
explain a cause (marketing spend, pricing changes, competitor activity,
headcount, weather, etc.). Without an explicit instruction, an LLM will
readily generate a plausible-sounding explanation anyway — picking, say,
the month with the lowest number and asserting it as "the cause" — which
is a hallucination dressed up as an insight. The instruction tells the
model to recognize this pattern, compute the closest available
*descriptive* view instead (a trend, a breakdown by whatever dimensions
exist), and say plainly in `explanation` that the dataset cannot establish
causation. `core/agent.py` then forwards that `explanation` into the
follow-up "phrase the final answer" prompt specifically so a real model
sees it and can repeat the caveat rather than contradicting it. This
exact behavior is unit-tested in `tests/test_runtime.py` and exercised
end-to-end in `tests/test_app_integration.py`.

**What could break if the prompt changes:** the regex in
`parse_response()` (`core/planner.py`) expects the four fields in the
exact order `columns_used`, `chart`, `explanation`, `code`, each on its
own line, with `code:` followed by a newline before the code itself. If
you reorder or rename fields in the prompt, update `_FIELD_RE` to match,
or parsing will raise `PlanParseError` for every response.

**Two prompts, not one:** `core/agent.py` calls the provider twice per
question. The first call produces the `<analysis>` plan (above). The
second call — built inline in `answer_question`, not in `planner.py`,
since it's much simpler — asks the model to phrase one or two sentences
around the *already-computed, already-real* result. This second prompt
exists specifically so the final sentence the user reads is grounded in
a number ChatBI computed, not a number the model is asked to produce from
memory.

---

## Generated Code Pipeline

```
User question
   -> LLM interpretation           (core/planner.py builds the prompt)
   -> Analysis plan                (parsed <analysis> block: chart/explanation/code)
   -> Validation                   (core/validator.py: AST checks)
   -> Execution                    (core/executor.py: sandboxed subprocess)
   -> Result extraction            (core/agent.py: Series/DataFrame -> text + table)
   -> Response generation          (second LLM call, grounded in the real result)
```

**Why generated code is used instead of asking the LLM to calculate
everything itself:** language models are not reliable calculators,
especially over data they've never actually seen (recall: the model only
ever sees a *profile* of the dataset, never the rows themselves — see
[Data Profiling](#data-profiling)). If asked "what's the sum of this
column," a model can only guess, plausibly, and sometimes wrongly. By
having the model describe *what operation to run* and letting pandas
actually run it against the real DataFrame, every number in the final
answer is one pandas actually computed — the model's only job is picking
the right operation and phrasing a sentence around a number it's handed
after the fact. This is the core mechanism that reduces hallucinated
numerical answers; it does not eliminate the model picking the *wrong*
operation (a valid but irrelevant computation), which is why the
"Analysis details" disclosure exists — so a user can check what was
actually computed.

---

## Security

Generated code passes through two independent layers before it ever
touches your data:

1. **Static validation** (`core/validator.py`) — parses the code into an
   AST and rejects it outright if it contains imports, filesystem/network
   calls, function/class/lambda definitions, dunder attribute access, or
   a reference to a column that doesn't exist in the dataset.
2. **Sandboxed execution** (`core/executor.py`) — even validated code runs
   in a separate subprocess with a restricted set of builtins (no `open`,
   `eval`, `exec`, `import`, `getattr`, etc. — see `_SAFE_BUILTINS`) and a
   hard wall-clock timeout enforced by actually terminating the subprocess
   if it runs too long.

Specifically prohibited: imports of any kind; the names `os`, `sys`,
`subprocess`, `socket`, `requests`, `pickle`, and similar; filesystem
writes via `.to_csv`/`.to_excel`/etc.; any dunder attribute access;
function, class, or lambda definitions; references to columns not present
in the loaded dataset.

**Honest limitation, stated plainly:** this validation layer reduces
obvious unsafe operations but should not be considered a security
boundary for hostile code. It was designed against a well-behaved model
occasionally producing an odd column reference or an accidental infinite
loop — not against a deliberate, sophisticated attempt to exploit the
Python interpreter from inside a sandboxed subprocess. `multiprocessing`
subprocess isolation and an AST allowlist are meaningfully better than
`exec()` with no checks at all, but they are not equivalent to a real
sandboxing technology like a container, VM, or `seccomp` profile. Do not
expose ChatBI to untrusted input over a network without adding a real
sandbox in front of `core/executor.py`.

---

## Data Profiling

**CSV/XLSX loading:** `data/loader.py` reads the file with pandas
(`read_csv` for CSV/TSV, `read_excel` for XLSX/XLS), strips whitespace
from column headers, and rejects empty datasets or unsupported extensions
before anything downstream sees the file.

**Datatype detection:** `data/profiler.py`'s `_column_kind` classifies
each column as `datetime`, `boolean`, `integer`, `float`, `categorical`
(low-cardinality text — at most 20 or 5% of row count, whichever is
larger, unique values), or `string` (everything else).

**Missing-value detection:** `missing_pct` per column, computed once and
included regardless of type.

**Numerical statistics:** min/max/mean (rounded to 4 decimal places) and
a count of negative values, for `integer`/`float` columns.

**Categorical information:** the top 8 most frequent values and a total
unique count.

**Date detection:** handled in `data/loader.py`, not `profiler.py` — a
text column whose name contains `date`/`time`/`month`/`year`/`day` is
tried through `pd.to_datetime`, and the conversion is only kept if it
succeeds for more than 80% of values (so a column merely *named*
`update_notes` doesn't get silently mangled because a few values happen
to parse as dates).

**Schema generation and how the profile reaches the LLM:**
`profile_to_prompt_text` renders the profile dict as a fixed-width plain
text table (see the important coupling note in the `data/profiler.py`
section above) and that text — not the DataFrame — is what gets embedded
in the prompt via `core/planner.py`'s `build_prompt`.

**Why the entire dataframe should not blindly go into every prompt:**
three reasons. First, cost and speed — a dataset with tens of thousands of
rows would consume most or all of a small local model's context window on
data alone, leaving no room for the question or the instructions. Second,
most local models cannot reliably answer numerical questions by reading
rows out of a prompt anyway — that's exactly the hallucination risk the
generated-code pipeline exists to avoid (see
[Generated Code Pipeline](#generated-code-pipeline)). Third, a compact
profile is *sufficient* for the model's actual job, which is choosing
which pandas operation to run — it needs to know what columns exist and
roughly what's in them, not the literal data.

---

## Visualization

**How the system decides a visualization is useful:** it doesn't, on its
own — the model's `<analysis>` plan includes a `chart` field
(`bar`/`line`/`pie`/`none`), which is a judgment call the prompt asks the
model to make based on the question and the shape of the operation it
chose. `core/agent.py` only calls the chart generator if
`chart != "none"` and the "allow chart generation" setting is on.

**How chart type is selected:** by the model, as above — it's a
`chart:` field in the same structured block as the code, not a separate
decision point.

**How chart data is generated:** `visualization/chart_generator.py`
receives the *already-computed* result (a pandas `Series`/`DataFrame`),
never the model's description of it. `_coerce_to_series` normalizes a
`DataFrame` result down to a plottable `Series` where possible. The chart
is capped at 15 categories (`_MAX_CATEGORIES`) to stay readable.

**How matplotlib is used:** headless (`matplotlib.use("Agg")`, no display
required), styled via a scoped `plt.rc_context` (not global `rcParams`, so
this function's styling never leaks into anything else that might use
matplotlib in the same process) to match the app's dark theme — one
accent color, muted gridlines, no default white background.

**Where chart files are stored:** nowhere on disk. `generate_chart`
renders directly to an in-memory `BytesIO` buffer, base64-encodes it, and
returns a `data:image/png;base64,...` URI. The chart exists only as long
as the chat message holding it does.

**How charts are returned to the UI:** as that data URI, in the `chart`
field of the `/api/chat` JSON response. `ui/static/js/app.js` sets it
directly as an `<img>` tag's `src`.

**Supported chart types:** `bar` (default for categorical breakdowns),
`line` (for time trends, with a light fill under the line), `pie`, and
`none` (no chart — most single-number or already-textual answers).

---

## Conversation Memory

`core/conversation.py`'s `ConversationStore` keeps up to 6 turns per
session id, each a `Turn(question, explanation, columns_used,
result_preview)`. `context_text()` renders the last 3 as plain
`Q:`/`A:` lines, which `core/planner.py`'s `build_prompt` prepends to the
next prompt under a `CONVERSATION SO FAR:` heading.

**Worked example:**

```
User:  "Show revenue by region."
ChatBI: [bar chart, North/South/East/West totals]
         (stored: explanation="Grouped 'Revenue' by 'Region' and summed
          within each group.", columns_used=["Revenue", "Region"])

User:  "Which one performed best?"
```

For the second question, `build_prompt` includes:

```
CONVERSATION SO FAR:
Q: Show revenue by region.
A: Grouped 'Revenue' by 'Region' and summed within each group.
   (used columns: Revenue, Region)
```

This gives the model (real or demo) enough context to interpret "which
one" as referring to the regions from the previous answer, without
ChatBI needing any explicit pronoun-resolution logic of its own — the
model does that reasoning, ChatBI just supplies the material for it.

**What is intentionally not remembered:** the actual computed rows
(`result_preview` is truncated to 300 characters — enough to jog context,
not enough to substitute for re-running a real computation), and nothing
persists across a browser session ending (`ConversationStore` is
in-memory only).

---

## Error Handling

The UI never receives a raw stack trace. Every layer that can fail
translates its own failure into a plain-language message before it
crosses a boundary the user can see:

| Failure | Where it's caught | What the user sees |
|---|---|---|
| Missing/wrong-extension/unreadable model path | `models/manager.py` (`validate_model_path`) | "Model file was not found at the specified path: ..." |
| Model fails to load (bad file, missing `llama-cpp-python`) | `models/manager.py` | "llama-cpp-python is not installed..." / "Model could not be loaded: ..." |
| Unsupported/empty/oversized dataset file | `data/loader.py` | "Unsupported file type '.json'. ChatBI currently supports: ..." |
| Model produces unparseable output | `core/planner.py` (`PlanParseError`) | "Could not parse a valid analysis plan from the model's response." |
| Generated code fails validation | `core/validator.py` | "Generated code references column 'X', which does not exist..." |
| Generated code raises at runtime, or times out | `core/executor.py` | "The generated analysis failed to run..." / "...took longer than Ns and was stopped." (full traceback is logged server-side only, via `log.warning`, never returned to the caller) |
| Anything else unexpected, anywhere | `app.py`'s `@app.errorhandler(Exception)` | "Something went wrong on the server. Check the terminal/log for details." (full exception logged via `log.exception`) |

Developer-facing detail (tracebacks, exception types) always goes to the
server log via Python's `logging` module, configured in `app.py`. Logs
record *what happened* (dataset filename and shape, model path, question
text, validation/execution failures) — never the dataset's actual cell
values, to avoid writing potentially sensitive business data to disk in
plain text.

---

## Settings Persistence

**Where it's stored:** `config/config.yaml`, next to `app.py`. Read and
written exclusively through `core/config.py` — no other module opens this
file directly.

**What it contains:** four sections — `models` (selected path, search
folders, and runtime parameters), `data` (upload limits, preview size,
date auto-detection toggle), `analysis` (execution timeout, max generated
code size, chart toggle), `appearance` (theme), and `server` (host/port/debug,
not exposed in the UI).

**How to reset it:** delete `config/config.yaml` and restart the app. It
is regenerated from defaults on next launch (`core/config.py`'s
`load_config()` writes a fresh file if none exists — this exact path used
to deadlock; see the regression test in `tests/test_config.py` if you're
curious what that bug looked like).

**What happens when the configured model disappears** (the file was
moved, renamed, or deleted since it was last selected): `ModelManager`
re-validates the stored path every time it attempts to load, via the same
`validate_model_path` function the manual-entry UI uses. If validation
fails, the manager logs a warning, leaves no provider loaded, and
`get_provider()` falls back to the demo engine — the app does not crash
on startup because a model file went missing.

No secrets are stored in this file. The Flask session secret key
(`app.secret_key` in `app.py`) is generated fresh in memory on every
process start via `secrets.token_hex(32)` and never written to disk —
there's nothing in this single-user local tool that needs a persistent
signing key.

---

## Graph Tab

A direct, deterministic chart builder living entirely outside the LLM
pipeline. The user picks a group-by column, a numeric metric, an
aggregation (sum/mean/count/max/min), and a chart type from four
dropdowns; `core/manual_chart.py`'s `build_manual_series` runs exactly one
`groupby(...).agg(...)` call and sorts it descending, capped to the top 15
groups. The result goes through the same `visualization/chart_generator.py`
the chat pipeline uses, so both surfaces render visually identically.
There is no prompt, no `core/planner.py`, and no `core/validator.py` step
here — every operation was chosen from a closed set of UI options rather
than produced as free text by a model, so there is no generated code to
validate in the first place.

---

## Model Path Selection

Two ways to point ChatBI at a model file, both funneling through the same
`models/manager.py`'s `validate_model_path()`:

1. **Manual entry** (primary, always available): a text field in the
   Model panel. Accepts paths with or without surrounding quotes (common
   when copying a path from Windows Explorer's address bar) and leading/
   trailing whitespace — both are stripped before validation.
2. **Choose file** (secondary convenience): triggers `core/native_picker.py`,
   which opens a real native OS file-selection dialog on the machine
   running the server and fills the chosen path into the same text field.
   If no native dialog can be shown (missing `tkinter`, no display), this
   fails with a plain message and the text field remains fully functional
   regardless.

`validate_model_path()` checks, in order: the path isn't empty, the file
exists, it's a file and not a directory, its extension is `.gguf`, and
it's actually readable. Any failure raises `ModelValidationError` with a
plain-language message — this is the single gate every path (typed,
picked, or re-validated on startup) passes through before ChatBI ever
tries to load it.

---

## Model Loading Failure States

`models/runtime.py`'s `ModelErrorCode` enum gives the rest of the app a
structured reason instead of an arbitrary exception string:

| Code | Meaning | Detected by |
|---|---|---|
| `RUNTIME_MISSING` | `llama-cpp-python` isn't installed | `ImportError` on `from llama_cpp import Llama` |
| `FILE_INVALID` | The path failed validation | `models/manager.py`'s `validate_model_path` |
| `INCOMPATIBLE` | llama.cpp loaded the file but rejected its format/architecture | heuristic keyword match on llama.cpp's own error text (`"architecture"`, `"unknown model"`, `"magic"`, etc.) |
| `LOAD_FAILED` | Any other failure while initializing | generic exception from `Llama(...)` |
| `NONE` | No error — loaded successfully, or nothing attempted yet | — |

**This never silently downgrades.** If a user explicitly selects a model
and it fails for any reason, `ModelManager.select_model()` returns
`{"status": "error", ...}` — there is no longer a third "fallback_demo"
status that reports `ok: true` while quietly leaving the demo engine in
charge. `app.py`'s `/api/models/select` route returns `ok: False` in this
case, and the UI shows the failure inline under the model path field *and*
keeps the sidebar's status line on `Local runtime unavailable` or `Model
load failed` (never a vague "Using demo engine" as if that were the
deliberate, successful outcome). Chat still works via the demo engine in
this state — the point is that the user is told clearly which engine is
actually answering.

`ModelManager.status()` maps internal state to exactly four values the UI
switches on directly (see `ui/static/js/app.js`'s `STATUS_LABELS`):
`ready`, `not_loaded`, `runtime_unavailable`, `load_failed`.

---

## Model Runtime Diagnostics

`ModelManager.run_self_check()` (exposed as `GET /api/models/self_check`,
and the "Check local runtime" button under the Model panel's Advanced
section) walks through the same layers a real load would, stopping at the
first failure so the report points at exactly one layer rather than one
opaque pass/fail:

1. Python version and executable path (`sys.version`, `sys.executable`).
2. Whether `llama_cpp` imports at all, and its version if so.
3. Whether a model path is configured in `config.yaml`.
4. Whether that path still passes `validate_model_path()`.
5. Whether a real `LocalGGUFProvider` actually initializes against it.

This exists because "the model doesn't work" can mean five different
things, and a user (or a developer debugging months later) shouldn't have
to guess which one from a single vague error message.

---

## Windows Installation Strategy

`install.bat` is setup-only — see [start.bat and stop.bat](#startbat-and-stopbat)
for the normal day-to-day launcher. Its local-model-support step
specifically avoids the naive `pip install llama-cpp-python` as a first
attempt, because that package can fall back to compiling from source on
Windows, which requires a C++ toolchain most non-developer machines don't
have and can hang for many minutes before failing unhelpfully.

The actual sequence, every step logged to `logs/install.log`:

1. **Check first.** If `llama_cpp` already imports in the venv, skip
   straight to reporting success — nothing is reinstalled.
2. **Prebuilt CPU wheel first.** Attempts
   `pip install llama-cpp-python --prefer-binary --no-cache-dir --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu`.
   This index hosts prebuilt wheels only, so it either succeeds with no
   compiler involved, or fails cleanly and quickly (no compile attempt) if
   no matching wheel exists for the Python/platform combination.
3. **Standard fallback.** Only if that fails: a plain
   `pip install llama-cpp-python` against normal PyPI, which may find a
   different prebuilt wheel there, or attempt a source build (which may
   or may not succeed depending on whether a compiler is present).
4. **Verify by importing, always.** After either attempt, the installer
   runs `venv\Scripts\python.exe -c "import llama_cpp; ..."` and only
   reports success if that actually works — pip returning exit code 0
   is never treated as sufficient proof on its own. See the
   `:verify_llama_cpp` subroutine in `install.bat`.

**Python version handling:** the installer prefers Python 3.10–3.12 (the
versions most likely to have prebuilt wheels available) by trying
`py -3.12`, `py -3.11`, `py -3.10` in turn via the Windows `py` launcher,
if it's present, before falling back to whatever `python` resolves to on
PATH. It never downloads a new Python version and never touches the
system's default Python — it only chooses which already-installed
interpreter to build ChatBI's own private `venv` from. If the interpreter
it ends up using is outside 3.10–3.12, it says so plainly and explains
that local-model support specifically (not ChatBI itself) may be affected.

**GPU support:** the default installation is CPU-only and makes no claim
about GPU acceleration. `n_gpu_layers` (Settings → Model runtime) is
wired through to `llama-cpp-python` regardless — if a machine already has
a CUDA-, ROCm-, or Metal-enabled build of `llama-cpp-python` installed
(by the user, deliberately, outside this installer), increasing
`n_gpu_layers` above 0 will use it. Installing a GPU-enabled build is out
of scope for the base installer by design; it's a much larger,
platform-specific dependency that most users evaluating a portfolio
project don't need.

**Installer safety:** `install.bat` never deletes user files, never kills
unrelated processes, never touches system Python, never overwrites an
existing model file, and never downloads a model. The only things it
writes outside its own `venv/` folder are `logs/install.log` and a
`chatbi_configured.flag` marker (used solely to detect "is this a fresh
install" so it knows whether to auto-start ChatBI at the end).

---

## start.bat and stop.bat

**`start.bat`** is the normal way to launch ChatBI after the one-time
`install.bat` setup. It: confirms `venv` exists and Flask/pandas import
(a cheap sanity check, not a reinstall); checks `chatbi.pid` and, if that
PID is still alive, just opens the browser and exits rather than starting
a second server; otherwise starts `app.py` in a minimized window with
output redirected to `chatbi_server.log`; then polls the real HTTP
endpoint (`http://127.0.0.1:5000/`, via PowerShell's `Invoke-WebRequest`)
once a second for up to 30 seconds instead of trusting a fixed sleep
duration, and only opens the browser once that actually returns a 200.
If it never does, it says so and points at `chatbi_server.log` rather than
opening a browser tab to a blank/erroring page.

**`stop.bat`** reads `chatbi.pid`, checks the process is actually still
running (via `tasklist`), and if so `taskkill /PID <pid> /T /F`s that
specific process tree — never anything else. It verifies the process is
actually gone afterward, cleans up stale PID files (e.g. left over from a
crash), and prints "ChatBI is not currently running." with no error at
all if there was nothing to stop.

This mirrors the PID-file mechanism `app.py` already uses (see
[Error Handling](#error-handling) and the note about `multiprocessing`
`spawn` in [Model Runtime](#model-runtime)): `app.py` writes its own PID
to `chatbi.pid` on startup and removes it on clean exit, so `stop.bat`
never has to guess a process by window title or name.

---

## Ollama Helper Scripts

**These are optional conveniences for a user's local environment. They
are not a ChatBI model backend, and none of this codebase's
`LLMProvider` implementations talk to Ollama.** ChatBI's own local
inference is llama.cpp/GGUF, described throughout this document. Some
people separately have [Ollama](https://ollama.com) installed for other
tools, and these scripts exist purely to make starting/stopping it
convenient alongside ChatBI — nothing about running them changes what
"Load model" loads or how a chat question gets answered.

- **`ollama-start.bat`**: checks `where ollama` first and says plainly if
  it isn't installed. If it is, checks a real health endpoint
  (`http://127.0.0.1:11434/`, via PowerShell) rather than assuming
  "the executable exists" means "the service is running." If already
  reachable, does nothing (never restarts a running instance). If not,
  starts `ollama serve` via PowerShell's `Start-Process` (which — unlike
  batch's `start` — returns a real, trackable PID), records that PID to
  `ollama.pid`, and polls the health endpoint for up to 15 seconds before
  reporting success or failure.
- **`ollama-stop.bat`**: only ever stops the process it (via
  `ollama-start.bat`) recorded in `ollama.pid`. If that file doesn't
  exist, it concludes Ollama — if running at all — was started some other
  way, and deliberately leaves it alone rather than guessing and killing
  every `ollama.exe` on the machine.
- **`start-with-ollama.bat`**: calls `ollama-start.bat nopause` then
  `start.bat`. The `nopause` argument suppresses the standalone scripts'
  own "press any key" prompt so chaining them doesn't require an extra
  keypress in the middle.
