(() => {
  const $ = (sel) => document.querySelector(sel);

  const el = {
    fileInput: $("#file-input"),
    btnUpload: $("#btn-upload"),
    btnSample: $("#btn-sample"),
    btnChangeDataset: $("#btn-change-dataset"),
    btnReloadDataset: $("#btn-reload-dataset"),
    datasetEmpty: $("#dataset-empty"),
    datasetLoaded: $("#dataset-loaded"),
    datasetFilename: $("#dataset-filename"),
    datasetStats: $("#dataset-stats"),
    datasetColumns: $("#dataset-columns"),

    modelStatusText: $("#model-status-text"),
    modelStatusDot: document.querySelector("#model-status .status-dot"),
    currentModelCard: $("#current-model-card"),
    currentModelFilename: $("#current-model-filename"),
    currentModelPath: $("#current-model-path"),
    currentModelMeta: $("#current-model-meta"),
    btnUnloadModel: $("#btn-unload-model"),
    loadModelForm: $("#load-model-form"),
    modelPathInput: $("#model-path-input"),
    modelLoadError: $("#model-load-error"),
    btnScanModels: $("#btn-scan-models"),
    modelList: $("#model-list"),
    addPathForm: $("#add-path-form"),
    addPathInput: $("#add-path-input"),

    chatLog: $("#chat-log"),
    chatForm: $("#chat-form"),
    chatInput: $("#chat-input"),
    btnSend: $("#btn-send"),
    btnClearConvo: $("#btn-clear-convo"),

    btnSettings: $("#btn-settings"),
    settingsModal: $("#settings-modal"),
    btnCloseSettings: $("#btn-close-settings"),
    settingsBody: $("#settings-body"),
    btnSaveSettings: $("#btn-save-settings"),
  };

  let datasetLoaded = false;

  // ------------------------------------------------------- small DOM helpers
  // Every element below is built with createElement/textContent rather than
  // innerHTML string interpolation.
  function make(tag, opts = {}) {
    const node = document.createElement(tag);
    if (opts.className) node.className = opts.className;
    if (opts.text !== undefined) node.textContent = opts.text;
    if (opts.attrs) {
      for (const [k, v] of Object.entries(opts.attrs)) node.setAttribute(k, v);
    }
    if (opts.children) {
      opts.children.forEach((c) => c && node.appendChild(c));
    }
    return node;
  }

  function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
  }

  // ------------------------------------------------------------ utilities
  async function api(path, options = {}) {
    const res = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      ...options,
    });
    return res.json();
  }

  function setInputEnabled(enabled) {
    datasetLoaded = enabled;
    el.chatInput.disabled = !enabled;
    el.btnSend.disabled = !enabled;
    el.chatInput.placeholder = enabled
      ? "Ask a question about your data…"
      : "Load a dataset to start asking questions…";
  }

  // ------------------------------------------------------------- dataset
  el.btnUpload.addEventListener("click", () => el.fileInput.click());
  el.btnChangeDataset.addEventListener("click", () => el.fileInput.click());

  el.fileInput.addEventListener("change", async () => {
    const file = el.fileInput.files[0];
    if (!file) return;
    const form = new FormData();
    form.append("file", file);
    const res = await fetch("/api/dataset/upload", { method: "POST", body: form });
    const data = await res.json();
    handleDatasetResponse(data);
  });

  el.btnSample.addEventListener("click", async () => {
    const data = await api("/api/dataset/sample", { method: "POST" });
    handleDatasetResponse(data);
  });

  el.btnReloadDataset.addEventListener("click", async () => {
    const data = await api("/api/dataset/reload", { method: "POST" });
    handleDatasetResponse(data);
  });

  function handleDatasetResponse(data) {
    if (!data.ok) {
      alert(data.error || "The dataset could not be loaded.");
      return;
    }
    el.datasetEmpty.classList.add("hidden");
    el.datasetLoaded.classList.remove("hidden");
    el.datasetFilename.textContent = data.filename;
    el.datasetStats.textContent = `${data.row_count.toLocaleString()} rows, ${data.column_count} columns`;

    clear(el.datasetColumns);
    (data.column_types || []).forEach((c) => {
      const row = make("div", {
        className: "column-type-row",
        children: [
          make("span", { text: c.name }),
          make("span", { className: "c-type", text: c.type }),
        ],
      });
      el.datasetColumns.appendChild(row);
    });

    setInputEnabled(true);
    clearChatLog();
  }

  // --------------------------------------------------------------- models
  async function loadModels() {
    const data = await api("/api/models/list");
    renderModelStatus(data.status);
    renderModelList(data.models);
    renderCurrentModel(data.current);
  }

  function renderModelStatus(status) {
    if (status.state === "loaded") {
      el.modelStatusDot.className = "status-dot status-dot--loaded";
      el.modelStatusText.textContent = "Model loaded";
    } else if (status.state === "unavailable") {
      el.modelStatusDot.className = "status-dot status-dot--error";
      el.modelStatusText.textContent = "Model unavailable — using demo engine";
    } else {
      el.modelStatusDot.className = "status-dot status-dot--demo";
      el.modelStatusText.textContent = "Using built-in demo engine";
    }
  }

  function renderCurrentModel(current) {
    if (!current) {
      el.currentModelCard.classList.add("hidden");
      return;
    }
    el.currentModelCard.classList.remove("hidden");
    el.currentModelFilename.textContent = current.filename;
    el.currentModelPath.textContent = current.path;

    const metaParts = [
      current.format,
      current.parameter_count,
      current.quantization,
      current.size_gb ? `${current.size_gb} GB` : null,
      current.context_length ? `ctx ${current.context_length}` : null,
    ].filter(Boolean);
    el.currentModelMeta.textContent = metaParts.join(" · ");

    el.modelPathInput.value = current.path;
  }

  function renderModelList(models) {
    clear(el.modelList);
    if (!models.length) {
      el.modelList.appendChild(
        make("p", {
          className: "model-empty",
          text: "No .gguf files found in the configured folders.",
        })
      );
      return;
    }
    models.forEach((m) => {
      const metaParts = [
        m.parameter_count,
        m.quantization,
        `${m.size_gb} GB`,
        m.context_length ? `ctx ${m.context_length}` : null,
      ].filter(Boolean);

      const item = make("div", {
        className: "model-item" + (m.selected ? " selected" : ""),
        children: [
          make("span", { className: "m-name", text: m.name }),
          make("span", { className: "m-meta", text: metaParts.join(" · ") }),
        ],
      });
      item.addEventListener("click", () => loadModel(m.path));
      el.modelList.appendChild(item);
    });
  }

  el.btnScanModels.addEventListener("click", loadModels);

  el.addPathForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const path = el.addPathInput.value.trim();
    if (!path) return;
    await api("/api/models/add_path", {
      method: "POST",
      body: JSON.stringify({ path }),
    });
    el.addPathInput.value = "";
    loadModels();
  });

  el.loadModelForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const path = el.modelPathInput.value.trim();
    if (!path) {
      showModelError("Enter a path to a .gguf model file.");
      return;
    }
    await loadModel(path);
  });

  async function loadModel(path) {
    hideModelError();
    const data = await api("/api/models/select", {
      method: "POST",
      body: JSON.stringify({ path }),
    });
    if (!data.ok) {
      showModelError(data.error || "The model could not be loaded.");
      return;
    }
    if (data.result && data.result.status === "fallback_demo") {
      showModelError(data.result.message || "The model could not be loaded; using the demo engine instead.");
    }
    loadModels();
  }

  el.btnUnloadModel.addEventListener("click", async () => {
    await api("/api/models/unload", { method: "POST" });
    el.modelPathInput.value = "";
    loadModels();
  });

  function showModelError(message) {
    el.modelLoadError.textContent = message;
    el.modelLoadError.classList.remove("hidden");
  }

  function hideModelError() {
    el.modelLoadError.classList.add("hidden");
  }

  // ----------------------------------------------------------------- chat
  el.chatInput.addEventListener("input", () => {
    el.chatInput.style.height = "auto";
    el.chatInput.style.height = Math.min(el.chatInput.scrollHeight, 140) + "px";
  });

  el.chatInput.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      el.chatForm.requestSubmit();
    }
  });

  el.chatForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const question = el.chatInput.value.trim();
    if (!question || !datasetLoaded) return;

    appendUserMessage(question);
    el.chatInput.value = "";
    el.chatInput.style.height = "auto";
    const typingEl = appendTyping();

    let data;
    try {
      data = await api("/api/chat", {
        method: "POST",
        body: JSON.stringify({ question }),
      });
    } catch (err) {
      data = { ok: false, error: "Could not reach ChatBI. Check that the server is still running." };
    }
    typingEl.remove();

    if (!data.ok) {
      appendAssistantMessage({ error: data.error, code: data.code });
    } else {
      appendAssistantMessage(data);
    }
  });

  el.btnClearConvo.addEventListener("click", async () => {
    await api("/api/conversation/clear", { method: "POST" });
    clearChatLog();
  });

  function clearChatLog() {
    clear(el.chatLog);
    const p = make("p", {
      text: datasetLoaded
        ? "Dataset ready. Ask a question below to get started."
        : "Load a dataset and select a model to begin.",
    });
    el.chatLog.appendChild(make("div", { className: "chat-welcome", children: [p] }));
  }

  function appendUserMessage(text) {
    const bubble = make("div", { className: "bubble", text });
    const div = make("div", { className: "msg user", children: [bubble] });
    el.chatLog.appendChild(div);
    scrollToBottom();
  }

  function appendTyping() {
    const bubble = make("div", { className: "bubble typing", text: "Working…" });
    const div = make("div", { className: "msg assistant", children: [bubble] });
    el.chatLog.appendChild(div);
    scrollToBottom();
    return div;
  }

  function appendAssistantMessage(data) {
    if (data.error) {
      const children = [make("div", { className: "bubble", text: data.error })];
      if (data.code) children.push(codeDisclosure(data.code));
      const div = make("div", { className: "msg assistant error", children });
      el.chatLog.appendChild(div);
      scrollToBottom();
      return;
    }

    const children = [make("div", { className: "bubble", text: data.answer || "" })];

    if (data.chart) {
      const img = make("img", { attrs: { src: data.chart, alt: "chart" } });
      children.push(make("div", { className: "msg-chart", children: [img] }));
    }

    if (data.explanation || data.code) {
      const summary = make("summary", { text: "Analysis details" });
      const bodyChildren = [make("div", { text: data.explanation || "" })];
      if (data.code) bodyChildren.push(codeDisclosure(data.code));
      const body = make("div", { className: "disclosure-body", children: bodyChildren });
      const details = make("details", { className: "disclosure", children: [summary, body] });
      children.push(details);
    }

    const div = make("div", { className: "msg assistant", children });
    el.chatLog.appendChild(div);
    scrollToBottom();
  }

  function codeDisclosure(code) {
    const summary = make("summary", { text: "Generated Python" });
    const pre = make("pre", { text: code });
    const body = make("div", { className: "disclosure-body", children: [pre] });
    return make("details", { className: "disclosure", children: [summary, body] });
  }

  function scrollToBottom() {
    el.chatLog.scrollTop = el.chatLog.scrollHeight;
  }

  // ------------------------------------------------------------- settings
  el.btnSettings.addEventListener("click", async () => {
    const cfg = await api("/api/settings");
    renderSettings(cfg);
    el.settingsModal.classList.remove("hidden");
  });
  el.btnCloseSettings.addEventListener("click", () => el.settingsModal.classList.add("hidden"));
  el.settingsModal.addEventListener("click", (e) => {
    if (e.target === el.settingsModal) el.settingsModal.classList.add("hidden");
  });

  function numRow(key, label, value, step) {
    const input = make("input", {
      attrs: { type: "number", id: `setting-${key}`, value: String(value) },
    });
    if (step) input.setAttribute("step", step);
    return make("div", {
      className: "settings-row",
      children: [make("label", { text: label }), input],
    });
  }

  function boolRow(key, label, value) {
    const input = make("input", { attrs: { type: "checkbox", id: `setting-${key}` } });
    input.checked = !!value;
    return make("div", {
      className: "settings-row",
      children: [make("label", { text: label }), input],
    });
  }

  function selectRow(key, label, value, options) {
    const select = make("select", { attrs: { id: `setting-${key}` } });
    options.forEach(([optValue, optLabel]) => {
      const opt = make("option", { attrs: { value: optValue }, text: optLabel });
      if (optValue === value) opt.selected = true;
      select.appendChild(opt);
    });
    return make("div", {
      className: "settings-row",
      children: [make("label", { text: label }), select],
    });
  }

  function settingsGroup(title, rows) {
    return make("div", {
      className: "settings-group",
      children: [make("h3", { text: title }), ...rows],
    });
  }

  function renderSettings(cfg) {
    clear(el.settingsBody);
    el.settingsBody.appendChild(
      settingsGroup("Model runtime", [
        numRow("models.context_length", "Context length", cfg.models.context_length),
        numRow("models.temperature", "Temperature", cfg.models.temperature, "0.1"),
        numRow("models.max_tokens", "Max tokens", cfg.models.max_tokens),
        numRow("models.n_threads", "CPU threads", cfg.models.n_threads),
        numRow("models.n_gpu_layers", "GPU layers", cfg.models.n_gpu_layers),
      ])
    );
    el.settingsBody.appendChild(
      settingsGroup("Data", [
        numRow("data.max_file_size_mb", "Max file size (MB)", cfg.data.max_file_size_mb),
        numRow("data.preview_rows", "Preview rows", cfg.data.preview_rows),
        boolRow("data.auto_detect_dates", "Auto-detect date columns", cfg.data.auto_detect_dates),
      ])
    );
    el.settingsBody.appendChild(
      settingsGroup("Analysis", [
        numRow("analysis.max_execution_seconds", "Max execution time (s)", cfg.analysis.max_execution_seconds),
        numRow("analysis.max_generated_code_chars", "Max generated code size", cfg.analysis.max_generated_code_chars),
        boolRow("analysis.allow_charts", "Allow chart generation", cfg.analysis.allow_charts),
      ])
    );
    el.settingsBody.appendChild(
      settingsGroup("Appearance", [
        selectRow("appearance.theme", "Theme", cfg.appearance.theme, [
          ["light", "Light"],
          ["dark", "Dark"],
        ]),
      ])
    );
  }

  el.btnSaveSettings.addEventListener("click", async () => {
    const inputs = el.settingsBody.querySelectorAll("[id^='setting-']");
    const patch = {};
    inputs.forEach((input) => {
      const key = input.id.replace("setting-", "");
      const [section, field] = key.split(".");
      patch[section] = patch[section] || {};
      if (input.type === "checkbox") {
        patch[section][field] = input.checked;
      } else if (input.type === "number") {
        patch[section][field] = parseFloat(input.value);
      } else {
        patch[section][field] = input.value;
      }
    });
    await api("/api/settings", { method: "POST", body: JSON.stringify(patch) });
    el.settingsModal.classList.add("hidden");
    loadModels();
  });

  // -------------------------------------------------------------- bootstrap
  async function bootstrap() {
    const status = await api("/api/dataset/status");
    if (status.loaded) {
      el.datasetEmpty.classList.add("hidden");
      el.datasetLoaded.classList.remove("hidden");
      el.datasetFilename.textContent = status.filename;
      el.datasetStats.textContent = `${status.row_count.toLocaleString()} rows, ${status.column_count} columns`;
      clear(el.datasetColumns);
      (status.column_types || []).forEach((c) => {
        el.datasetColumns.appendChild(
          make("div", {
            className: "column-type-row",
            children: [
              make("span", { text: c.name }),
              make("span", { className: "c-type", text: c.type }),
            ],
          })
        );
      });
      setInputEnabled(true);
    }
    clearChatLog();
    loadModels();
  }
  bootstrap();
})();
