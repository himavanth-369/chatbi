# Local models go here

ChatBI scans this folder (and any other folders you add from **Settings →
AI Model → Add model folder**) for `*.gguf` model files.

## Getting a compatible model

ChatBI runs models through [llama.cpp](https://github.com/ggerganov/llama.cpp)
via the `llama-cpp-python` bindings, so any **GGUF-format** model works.

1. Install the optional dependency:
   ```
   pip install llama-cpp-python
   ```
2. Download a GGUF model file, for example from Hugging Face
   (search for a repo with "GGUF" in the name — many popular models are
   published in this format by the community, e.g. TheBloke's repos).
   Reasonable starting points for a laptop with no GPU:
   - A ~1-3B parameter model, `Q4_K_M` quantization, for fast responses.
   - A ~7B parameter model, `Q4_K_M` quantization, for better quality if you
     have 8GB+ RAM to spare.
3. Drop the `.gguf` file in this folder (or any folder you've added under
   Settings).
4. Click **Scan for Models** in the sidebar, then click the model to select it.

## Notes

- ChatBI does **not** download models for you and does **not** promise every
  model on the internet will work — only models in the GGUF format that
  llama.cpp supports.
- If no model is selected, or `llama-cpp-python` isn't installed, ChatBI
  automatically falls back to a small built-in rule-based engine so the app
  still works end-to-end for demos — you'll see "Using built-in demo engine"
  in the sidebar when this is active.
- Model files are typically hundreds of MB to several GB — don't commit them
  to git. This folder is already covered by `.gitignore`.
