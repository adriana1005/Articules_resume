const $ = (id) => document.getElementById(id);
let documentId = null;

$("form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = new FormData($("form"));

  $("error").hidden = true;
  $("result").hidden = true;
  $("loading").hidden = false;
  $("submit").disabled = true;

  try {
    const response = await fetch("/api/summarize", { method: "POST", body: data });
    const json = await response.json();
    if (!response.ok) throw new Error(json.error || "Erro ao gerar o resumo.");

    documentId = json.document_id;
    $("summary").textContent = json.summary;
    $("stats").textContent =
      `Palavras originais: ${json.original_words} · Resumo: ${json.summary_words} · ` +
      `Compressão: ${json.compression_rate}% · Tempo: ${json.processing_time}s`;
    $("result").hidden = false;
  } catch (err) {
    $("error").textContent = err.message;
    $("error").hidden = false;
  } finally {
    $("loading").hidden = true;
    $("submit").disabled = false;
  }
});

$("download").addEventListener("click", () => {
  if (documentId) window.location.href = `/api/download/${documentId}`;
});