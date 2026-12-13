(() => {
  const $ = (id) => document.getElementById(id);

  const MAX_FILE = 30 * 1024 * 1024;     // por ficheiro
  const MAX_TOTAL = 500 * 1024 * 1024;   // pasta inteira (igual ao servidor)
  const OPTION_FIELDS = ["format", "length", "level", "lang", "strategy"];
  const STATE_LABEL = {
    pending: "Em espera",
    running: "A resumir…",
    done: "Concluído",
    failed: "Falhou",
    ignored: "Ignorado",
  };

  let mode = "single";
  let pollTimer = null;
  let currentDocId = null;
  let currentJobId = null;

  // ------------------------------------------------------------ utilitários

  function showError(msg) {
    $("error").textContent = msg;
    $("error").hidden = false;
  }

  function clearError() {
    $("error").hidden = true;
    $("error").textContent = "";
  }

  function setBusy(busy, message) {
    $("submit").disabled = busy;
    $("loading").hidden = !busy;
    if (busy && message) $("loading").textContent = message;
  }

  function resetResults() {
    stopPolling();
    clearError();
    $("result").hidden = true;
    $("batch").hidden = true;
    $("batch-viewer").hidden = true;
    $("batch-download").hidden = true;
  }

  function appendOptions(fd) {
    for (const name of OPTION_FIELDS) {
      const el = $(name);
      if (!el.disabled) fd.append(name, el.value);
    }
  }

  async function readJson(res) {
    const data = await res.json().catch(() => ({}));
    if (!res.ok || data.error) {
      throw new Error(data.error || `Erro do servidor (${res.status}).`);
    }
    return data;
  }

  // ------------------------------------------------------------- interface

  function setMode(newMode) {
    mode = newMode;
    $("panel-single").hidden = mode !== "single";
    $("panel-folder").hidden = mode !== "folder";
    $("submit").textContent = mode === "single" ? "Gerar resumo" : "Resumir pasta";
    resetResults();
  }

  function updateStrategy() {
    const isPt = $("lang").value === "pt";
    $("strategy").disabled = !isPt;
    $("strategy-hint").textContent = isPt
      ? ""
      : "Só se aplica quando o resumo é em português.";
  }

  function validFolderFiles() {
    return Array.from($("folder").files).filter(
      (f) => /\.(pdf|txt)$/i.test(f.name) && f.size <= MAX_FILE
    );
  }

  function updateFolderInfo() {
    const all = $("folder").files.length;
    if (!all) {
      $("folder-info").textContent = "Nenhuma pasta selecionada.";
      return;
    }
    const ok = validFolderFiles().length;
    const skipped = all - ok;
    $("folder-info").textContent =
      `${ok} ficheiro(s) para resumir` +
      (skipped ? `, ${skipped} ignorado(s) (formato ou tamanho).` : ".");
  }

  // ----------------------------------------------------------- artigo único

  async function runSingle() {
    const file = $("file").files[0];
    if (!file) return showError("Seleciona um ficheiro.");
    if (!/\.(pdf|txt)$/i.test(file.name)) {
      return showError("Formato não suportado. Utiliza PDF ou TXT.");
    }
    if (file.size > MAX_FILE) {
      return showError("O ficheiro excede o limite de 30 MB.");
    }

    const fd = new FormData();
    fd.append("file", file);
    fd.append("method", "auto");
    appendOptions(fd);

    setBusy(true, "A analisar o artigo... pode demorar alguns minutos.");
    try {
      const data = await readJson(
        await fetch("/api/summarize", { method: "POST", body: fd })
      );
      currentDocId = data.document_id;
      $("summary").textContent = data.summary;
      $("stats").textContent =
        `${data.filename} · ${data.original_words} → ${data.summary_words} palavras` +
        ` · compressão ${data.compression_rate}% · ${data.processing_time}s`;
      $("result").hidden = false;
    } catch (e) {
      showError(e.message);
    } finally {
      setBusy(false);
    }
  }

  // ------------------------------------------------------------------ pasta

  async function runFolder() {
    const files = validFolderFiles();
    if (!files.length) {
      return showError("A pasta não tem PDFs ou TXTs válidos (até 30 MB cada).");
    }
    const total = files.reduce((sum, f) => sum + f.size, 0);
    if (total > MAX_TOTAL) {
      return showError("A pasta excede 500 MB. Divide-a em partes mais pequenas.");
    }

    const fd = new FormData();
    for (const f of files) fd.append("files", f);
    appendOptions(fd);

    setBusy(true, "A enviar os ficheiros...");
    try {
      const data = await readJson(
        await fetch("/api/batch", { method: "POST", body: fd })
      );
      currentJobId = data.job_id;
      $("batch").hidden = false;
      $("batch-status").textContent = "A iniciar...";
      $("loading").textContent =
        "A resumir a pasta, um ficheiro de cada vez. Podes deixar esta página aberta.";
      startPolling();
    } catch (e) {
      showError(e.message);
      setBusy(false);
    }
  }

  function startPolling() {
    stopPolling();
    pollOnce();
    pollTimer = setInterval(pollOnce, 2000);
  }

  function stopPolling() {
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = null;
  }

  async function pollOnce() {
    try {
      const s = await readJson(await fetch(`/api/batch/${currentJobId}`));
      renderBatch(s);
      if (s.status === "done") {
        stopPolling();
        setBusy(false);
      }
    } catch (e) {
      stopPolling();
      setBusy(false);
      showError(e.message);
    }
  }

  function renderBatch(s) {
    const pct = s.total ? Math.round((s.finished / s.total) * 100) : 0;
    $("batch-bar").style.width = pct + "%";
    $("batch-status").textContent =
      s.status === "done"
        ? `Concluído: ${s.finished}/${s.total} ficheiro(s) processado(s).`
        : `${s.finished}/${s.total} ficheiro(s) processado(s)...`;

    const list = $("batch-list");
    list.replaceChildren();
    let doneCount = 0;

    for (const it of s.items) {
      if (it.status === "done") doneCount++;

      const li = document.createElement("li");

      const left = document.createElement("div");
      const name = document.createElement("span");
      name.className = "name";
      name.textContent = it.name;
      left.appendChild(name);
      if (it.error && (it.status === "failed" || it.status === "ignored")) {
        const err = document.createElement("span");
        err.className = "err";
        err.textContent = it.error;
        left.appendChild(err);
      }

      const right = document.createElement("div");
      const state = document.createElement("span");
      state.className = "state " + it.status;
      state.textContent = STATE_LABEL[it.status] || it.status;
      right.appendChild(state);

      if (it.status === "done") {
        const view = document.createElement("button");
        view.type = "button";
        view.textContent = "Ver";
        view.style.marginLeft = "10px";
        view.addEventListener("click", () => viewItem(it));
        right.appendChild(view);
      }

      li.append(left, right);
      list.appendChild(li);
    }

    $("batch-download").hidden = doneCount === 0;
  }

  async function viewItem(it) {
    try {
      const data = await readJson(
        await fetch(`/api/batch/${currentJobId}/item/${it.id}`)
      );
      $("batch-viewer-title").textContent = it.name;
      $("batch-viewer-text").textContent = data.summary;
      $("batch-viewer").hidden = false;
      $("batch-viewer").scrollIntoView({ behavior: "smooth", block: "nearest" });
    } catch (e) {
      showError(e.message);
    }
  }

  // ----------------------------------------------------------------- eventos

  document.querySelectorAll('input[name="mode"]').forEach((r) =>
    r.addEventListener("change", () => r.checked && setMode(r.value))
  );
  $("lang").addEventListener("change", updateStrategy);
  $("folder").addEventListener("change", updateFolderInfo);

  $("form").addEventListener("submit", (e) => {
    e.preventDefault();
    resetResults();
    if (mode === "single") runSingle();
    else runFolder();
  });

  $("download").addEventListener("click", () => {
    if (currentDocId) window.location.href = `/api/download/${currentDocId}`;
  });

  $("batch-download").addEventListener("click", () => {
    if (currentJobId) window.location.href = `/api/batch/${currentJobId}/download`;
  });

  updateStrategy();
})();