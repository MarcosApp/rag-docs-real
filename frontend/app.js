const apiBaseInput = document.getElementById("apiBase");
const pingBtn = document.getElementById("pingBtn");
const pingStatus = document.getElementById("pingStatus");
const resetBtn = document.getElementById("resetBtn");

const tabs = document.querySelectorAll(".tab");
const panels = document.querySelectorAll(".panel");

const fileInput = document.getElementById("fileInput");
const uploadBtn = document.getElementById("uploadBtn");
const uploadResult = document.getElementById("uploadResult");

const docIdInput = document.getElementById("docIdInput");
const indexBtn = document.getElementById("indexBtn");
const indexResult = document.getElementById("indexResult");

const questionInput = document.getElementById("questionInput");
const topKInput = document.getElementById("topKInput");
const maxContextInput = document.getElementById("maxContextInput");
const askBtn = document.getElementById("askBtn");
const answerText = document.getElementById("answerText");
const confidenceText = document.getElementById("confidenceText");
const sourcesEl = document.getElementById("sources");
const mindmapDocId = document.getElementById("mindmapDocId");
const mindmapTopK = document.getElementById("mindmapTopK");
const mindmapMaxContext = document.getElementById("mindmapMaxContext");
const mindmapBtn = document.getElementById("mindmapBtn");
const mindmapOutput = document.getElementById("mindmapOutput");
const mindmapRender = document.getElementById("mindmapRender");
const mindmapSources = document.getElementById("mindmapSources");
const exportPngBtn = document.getElementById("exportPngBtn");
const exportSvgBtn = document.getElementById("exportSvgBtn");
const exportStatus = document.getElementById("exportStatus");

const storedDocId = localStorage.getItem("lastDocId");
if (storedDocId) docIdInput.value = storedDocId;
if (storedDocId) mindmapDocId.value = storedDocId;

window.addEventListener("load", async () => {
  const demo = "flowchart LR\nA[Example] --> B[Rendered]";
  await renderMermaid(demo);
});

function apiBase() {
  return apiBaseInput.value.replace(/\/$/, "");
}

function setStatus(text) {
  pingStatus.textContent = text;
}

pingBtn.addEventListener("click", async () => {
  setStatus("checking...");
  try {
    const res = await fetch(`${apiBase()}/docs`);
    setStatus(res.ok ? "ok" : `error ${res.status}`);
  } catch {
    setStatus("offline");
  }
});

if (resetBtn) resetBtn.addEventListener("click", async () => {
  const ok = confirm("Reset the index? This will clear all indexed documents.");
  if (!ok) return;
  setStatus("resetting...");
  try {
    const res = await fetch(`${apiBase()}/reset`, { method: "POST" });
    const data = await res.json();
    setStatus(res.ok ? "reset ok" : `error ${res.status}`);
    alert(data.message || "Index reset.");
  } catch {
    setStatus("reset failed");
  }
});

for (const tab of tabs) {
  tab.addEventListener("click", () => {
    tabs.forEach(t => t.classList.remove("active"));
    panels.forEach(p => p.classList.remove("active"));
    tab.classList.add("active");
    const key = tab.dataset.tab;
    document.getElementById(`panel-${key}`).classList.add("active");
  });
}

uploadBtn.addEventListener("click", async () => {
  if (!fileInput.files.length) {
    uploadResult.textContent = "Choose a file first.";
    return;
  }
  uploadResult.textContent = "Uploading...";
  const form = new FormData();
  form.append("file", fileInput.files[0]);

  try {
    const res = await fetch(`${apiBase()}/upload`, { method: "POST", body: form });
    const data = await res.json();
    uploadResult.textContent = JSON.stringify(data, null, 2);
    if (res.ok && data.doc_id) {
      localStorage.setItem("lastDocId", data.doc_id);
      docIdInput.value = data.doc_id;
    }
  } catch (err) {
    uploadResult.textContent = `Error: ${err}`;
  }
});

indexBtn.addEventListener("click", async () => {
  const docId = docIdInput.value.trim();
  if (!docId) {
    indexResult.textContent = "Provide a doc_id.";
    return;
  }
  indexResult.textContent = "Indexing...";
  try {
    const res = await fetch(`${apiBase()}/index/${docId}`, { method: "POST" });
    const data = await res.json();
    indexResult.textContent = JSON.stringify(data, null, 2);
  } catch (err) {
    indexResult.textContent = `Error: ${err}`;
  }
});

askBtn.addEventListener("click", async () => {
  const question = questionInput.value.trim();
  if (!question) {
    answerText.textContent = "Type a question first.";
    return;
  }

  answerText.textContent = "Thinking...";
  sourcesEl.innerHTML = "";

  const payload = {
    question,
    top_k: Number(topKInput.value || 5),
    max_context_chunks: Number(maxContextInput.value || 4)
  };

  try {
    const res = await fetch(`${apiBase()}/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    answerText.textContent = data.answer || "-";
    confidenceText.textContent = typeof data.confidence === "number" ? data.confidence.toFixed(3) : "-";

    if (Array.isArray(data.sources)) {
      for (const s of data.sources) {
        const div = document.createElement("div");
        div.className = "source";
        div.innerHTML = `
          <div><strong>${s.doc_id}:${s.chunk_id}</strong> <span class="muted">(score ${Number(s.score).toFixed(3)})</span></div>
          <div>${escapeHtml(s.text)}</div>
        `;
        sourcesEl.appendChild(div);
      }
    }
  } catch (err) {
    answerText.textContent = `Error: ${err}`;
  }
});

if (mindmapBtn) mindmapBtn.addEventListener("click", async () => {
  const docId = mindmapDocId.value.trim();
  if (!docId) {
    mindmapOutput.textContent = "Provide a doc_id first.";
    return;
  }

  mindmapOutput.textContent = "Generating...";
  const renderEl = document.getElementById("mindmapRender");
  if (renderEl) renderEl.innerHTML = "";
  if (mindmapSources) mindmapSources.innerHTML = "";

  const payload = {
    doc_id: docId,
    top_k: Number(mindmapTopK.value || 12),
    max_context_chunks: Number(mindmapMaxContext.value || 8)
  };

  try {
    const res = await fetch(`${apiBase()}/mindmap`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await res.json();
    const mermaidText = (data.mermaid || "-").trim();
    mindmapOutput.textContent = mermaidText;
    await renderMermaid(mermaidText);

    if (Array.isArray(data.sources)) {
      for (const s of data.sources) {
        if (!mindmapSources) break;
        const div = document.createElement("div");
        div.className = "source";
        div.innerHTML = `
          <div><strong>${s.doc_id}:${s.chunk_id}</strong> <span class="muted">(score ${Number(s.score).toFixed(3)})</span></div>
          <div>${escapeHtml(s.text)}</div>
        `;
        mindmapSources.appendChild(div);
      }
    }
  } catch (err) {
    mindmapOutput.textContent = `Error: ${err}`;
  }
});

if (exportPngBtn) exportPngBtn.addEventListener("click", async () => {
  exportStatus.textContent = "";
  const renderEl = document.getElementById("mindmapRender");
  if (!renderEl) return;
  const svgEl = renderEl.querySelector("svg");
  if (!svgEl) {
    exportStatus.textContent = "Nothing to export.";
    return;
  }

  try {
    const svgData = new XMLSerializer().serializeToString(svgEl);
    const svgBlob = new Blob([svgData], { type: "image/svg+xml;charset=utf-8" });
    const url = URL.createObjectURL(svgBlob);
    const img = new Image();
    img.onload = () => {
      const canvas = document.createElement("canvas");
      const scale = 2;
      canvas.width = img.width * scale;
      canvas.height = img.height * scale;
      const ctx = canvas.getContext("2d");
      if (!ctx) return;
      ctx.scale(scale, scale);
      ctx.drawImage(img, 0, 0);
      URL.revokeObjectURL(url);
      try {
        const pngUrl = canvas.toDataURL("image/png");
        // Open in new tab and also trigger download (some browsers block one or the other)
        window.open(pngUrl, "_blank");
        const a = document.createElement("a");
        a.href = pngUrl;
        a.download = "mindmap.png";
        a.click();
        exportStatus.textContent = "PNG opened in new tab and downloaded.";
      } catch (e) {
        exportStatus.textContent = "PNG blocked by browser security. Use Export SVG.";
      }
    };
    img.onerror = () => {
      exportStatus.textContent = "Failed to export PNG.";
      URL.revokeObjectURL(url);
    };
    img.src = url;
  } catch (err) {
    exportStatus.textContent = `Export error: ${err}`;
  }
});

if (exportSvgBtn) exportSvgBtn.addEventListener("click", () => {
  exportStatus.textContent = "";
  const renderEl = document.getElementById("mindmapRender");
  if (!renderEl) return;
  const svgEl = renderEl.querySelector("svg");
  if (!svgEl) {
    exportStatus.textContent = "Nothing to export.";
    return;
  }

  const svgData = new XMLSerializer().serializeToString(svgEl);
  const svgBlob = new Blob([svgData], { type: "image/svg+xml;charset=utf-8" });
  const url = URL.createObjectURL(svgBlob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "mindmap.svg";
  a.click();
  URL.revokeObjectURL(url);
  exportStatus.textContent = "SVG downloaded.";
});

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;");
}

async function renderMermaid(raw) {
  const renderEl = document.getElementById("mindmapRender");
  if (!renderEl) return;
  if (!window.__mermaid) {
    renderEl.textContent = "Mermaid not loaded.";
    return;
  }

  const code = extractMermaidCode(raw);
  if (!code) {
    renderEl.textContent = "No Mermaid code to render.";
    return;
  }

  try {
    const { svg } = await window.__mermaid.render("mindmapDiagram", code);
    renderEl.innerHTML = svg;
    const svgEl = renderEl.querySelector("svg");
    if (svgEl) {
      svgEl.setAttribute("width", "100%");
      svgEl.removeAttribute("height");
      svgEl.style.maxWidth = "100%";
    }
  } catch (err) {
    renderEl.textContent = String(err);
  }
}

function extractMermaidCode(text) {
  const raw = text.trim();
  const fenceMatch = raw.match(/```\\s*mermaid\\s*([\\s\\S]*?)```/i);
  if (fenceMatch) return fenceMatch[1].trim();
  if (raw.startsWith("```")) {
    return raw.replace(/^```\\s*mermaid\\s*/i, "").replace(/```\\s*$/i, "").trim();
  }
  return raw;
}

function sanitizeMermaid(raw) {
  let code = extractMermaidCode(raw);
  code = code.replace(/^\s*flowchart\s+LR\s*/i, "flowchart LR\n");
  code = code.replace(/([A-Za-z0-9_]+)\[([^\]]*)\]/g, (_m, id, label) => {
    const safe = String(label).replace(/"/g, "'");
    return `${id}["${safe}"]`;
  });
  code = code.replace(/([A-Za-z0-9_]+)\(([^)]*)\)/g, (_m, id, label) => {
    const safe = String(label).replace(/"/g, "'");
    return `${id}["${safe}"]`;
  });
  return code;
}

function buildFallbackFlowchart(raw) {
  const labels = [];
  const text = extractMermaidCode(raw);
  if (!text) return null;

  const re = /\[([^\]]+)\]/g;
  let match;
  while ((match = re.exec(text)) !== null) {
    const label = String(match[1]).trim();
    if (label) labels.push(label);
  }

  if (labels.length === 0) return null;

  const lines = ["flowchart LR"];
  for (let i = 0; i < labels.length; i++) {
    const id = `N${i + 1}`;
    const safe = labels[i].replace(/"/g, "'");
    lines.push(`${id}["${safe}"]`);
    if (i > 0) {
      lines.push(`N${i} --> ${id}`);
    }
  }
  return lines.join("\n");
}
