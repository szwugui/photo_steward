const fileInput = document.getElementById("file-input");
const dropZone = document.getElementById("drop-zone");
const dropPrompt = document.getElementById("drop-prompt");
const previewImg = document.getElementById("preview-img");
const analyzeBtn = document.getElementById("analyze-btn");
const resetBtn = document.getElementById("reset-btn");
const statusBar = document.getElementById("status-bar");
const emptyState = document.getElementById("empty-state");
const resultContent = document.getElementById("result-content");
const categoryTag = document.getElementById("category-tag");
const rawJsonWrap = document.getElementById("raw-json-wrap");
const rawJson = document.getElementById("raw-json");

let selectedFile = null;

const CATEGORY_LABELS = {
  receipt: "消费小票",
  whiteboard: "上线检查白板",
  badge: "活动嘉宾胸牌",
  unknown: "未识别类别",
};

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function setFile(file) {
  if (!file) return;
  selectedFile = file;
  const reader = new FileReader();
  reader.onload = (e) => {
    previewImg.src = e.target.result;
    previewImg.classList.remove("hidden");
    dropPrompt.classList.add("hidden");
  };
  reader.readAsDataURL(file);
  analyzeBtn.disabled = false;
  resetBtn.classList.remove("hidden");
  statusBar.classList.add("hidden");
}

function resetAll() {
  selectedFile = null;
  fileInput.value = "";
  previewImg.src = "";
  previewImg.classList.add("hidden");
  dropPrompt.classList.remove("hidden");
  analyzeBtn.disabled = true;
  resetBtn.classList.add("hidden");
  statusBar.classList.add("hidden");
  emptyState.classList.remove("hidden");
  resultContent.classList.add("hidden");
  resultContent.innerHTML = "";
  categoryTag.classList.add("hidden");
  rawJsonWrap.classList.add("hidden");
}

fileInput.addEventListener("change", (e) => {
  if (e.target.files && e.target.files[0]) {
    setFile(e.target.files[0]);
  }
});

dropZone.addEventListener("dragover", (e) => {
  e.preventDefault();
  dropZone.classList.add("dragover");
});

dropZone.addEventListener("dragleave", () => {
  dropZone.classList.remove("dragover");
});

dropZone.addEventListener("drop", (e) => {
  e.preventDefault();
  dropZone.classList.remove("dragover");
  if (e.dataTransfer.files && e.dataTransfer.files[0]) {
    setFile(e.dataTransfer.files[0]);
  }
});

resetBtn.addEventListener("click", resetAll);

function renderReceipt(data) {
  const r = data.receipt || {};
  const v = data.verification || {};
  const currency = escapeHtml(r.currency || "");
  const bannerClass = v.is_match ? "ok" : "err";

  const itemsRows = (r.items || [])
    .map(
      (item) => `
      <tr>
        <td>${escapeHtml(item.name)}</td>
        <td>${escapeHtml(item.quantity ?? 1)}</td>
        <td>${item.line_total != null ? `${escapeHtml(item.line_total)} ${currency}` : "-"}</td>
      </tr>`
    )
    .join("");

  return `
    <div class="banner ${bannerClass}">${escapeHtml(v.message)}</div>
    <div class="meta-grid">
      <div class="meta-item"><div class="meta-label">商户</div><div class="meta-value">${escapeHtml(r.merchant || "未标注")}</div></div>
      <div class="meta-item"><div class="meta-label">日期</div><div class="meta-value">${escapeHtml(r.date || "未标注")}</div></div>
      <div class="meta-item"><div class="meta-label">计算应付</div><div class="meta-value">${v.expected_total != null ? `${v.expected_total.toFixed(2)} ${currency}` : "-"}</div></div>
      <div class="meta-item"><div class="meta-label">小票总计</div><div class="meta-value">${v.reported_total != null ? `${v.reported_total.toFixed(2)} ${currency}` : "-"}</div></div>
    </div>
    <table>
      <thead><tr><th>消费项目</th><th>数量</th><th>小计</th></tr></thead>
      <tbody>${itemsRows || '<tr><td colspan="3">未提取到明细</td></tr>'}</tbody>
    </table>
  `;
}

function renderWhiteboard(data) {
  const w = data.whiteboard || {};
  const v = data.verification || {};
  const bannerClass = v.has_items ? "ok" : "warn";

  const todoRows = (w.todos || [])
    .map((t) => {
      const status = t.status === "done" ? "done" : t.status === "pending" ? "pending" : "unclear";
      const statusLabel = status === "done" ? "已完成" : status === "pending" ? "待处理" : "不明确";
      return `
      <tr>
        <td>${escapeHtml(t.index ?? "-")}</td>
        <td>${escapeHtml(t.text)}</td>
        <td><span class="pill ${status}">${statusLabel}</span></td>
        <td>${escapeHtml(t.clarity_note || "-")}</td>
      </tr>`;
    })
    .join("");

  const notes = (w.completeness_notes || []).map((n) => `<li>${escapeHtml(n)}</li>`).join("");

  return `
    <div class="banner ${bannerClass}">${escapeHtml(v.message)}</div>
    <div class="meta-grid">
      <div class="meta-item"><div class="meta-label">白板标题</div><div class="meta-value">${escapeHtml(w.title || "未标注")}</div></div>
      <div class="meta-item"><div class="meta-label">总待办数</div><div class="meta-value">${v.total_count ?? 0}</div></div>
      <div class="meta-item"><div class="meta-label">已完成 / 待处理</div><div class="meta-value">${v.done_count ?? 0} / ${v.pending_count ?? 0}</div></div>
    </div>
    <table>
      <thead><tr><th>#</th><th>待办事项</th><th>状态</th><th>核对备注</th></tr></thead>
      <tbody>${todoRows || '<tr><td colspan="4">未提取到待办事项</td></tr>'}</tbody>
    </table>
    ${notes ? `<div class="meta-item"><div class="meta-label">归纳完整性说明</div><ul>${notes}</ul></div>` : ""}
  `;
}

function renderBadge(data) {
  const b = data.badge || {};
  const v = data.verification || {};
  const bannerClass = v.all_ok ? "ok" : "err";

  return `
    <div class="banner ${bannerClass}">${escapeHtml(v.message)}</div>
    <div class="meta-grid">
      <div class="meta-item">
        <div class="meta-label">活动名称 ${v.event_ok ? "✅" : "❌"}</div>
        <div class="meta-value">${escapeHtml(b.event_name || "未提取到")}</div>
      </div>
      <div class="meta-item">
        <div class="meta-label">嘉宾姓名 ${v.speaker_ok ? "✅" : "❌"}</div>
        <div class="meta-value">${escapeHtml(b.speaker_name || "未提取到")}</div>
      </div>
      <div class="meta-item">
        <div class="meta-label">分享主题 ${v.topic_ok ? "✅" : "❌"}</div>
        <div class="meta-value">${escapeHtml(b.topic || "未提取到")}</div>
      </div>
      <div class="meta-item">
        <div class="meta-label">补充信息</div>
        <div class="meta-value">${escapeHtml(b.extra_info || "无")}</div>
      </div>
    </div>
  `;
}

function renderResult(data) {
  emptyState.classList.add("hidden");
  resultContent.classList.remove("hidden");

  const label = CATEGORY_LABELS[data.category] || CATEGORY_LABELS.unknown;
  const confPct = data.confidence != null ? ` · 置信度 ${Math.round(data.confidence * 100)}%` : "";
  categoryTag.textContent = `${label}${confPct}`;
  categoryTag.classList.remove("hidden");

  let html = "";
  if (data.category === "receipt") {
    html = renderReceipt(data);
  } else if (data.category === "whiteboard") {
    html = renderWhiteboard(data);
  } else if (data.category === "badge") {
    html = renderBadge(data);
  } else {
    html = `<div class="banner warn">${escapeHtml(data.verification?.message || "无法识别该图片类型")}</div>`;
  }

  resultContent.innerHTML = html;
  rawJson.textContent = JSON.stringify(data, null, 2);
  rawJsonWrap.classList.remove("hidden");
}

analyzeBtn.addEventListener("click", async () => {
  if (!selectedFile) return;

  analyzeBtn.disabled = true;
  statusBar.textContent = "正在调用 AI Builders Space 视觉模型识别并核对，请稍候...";
  statusBar.className = "status-bar loading";
  statusBar.classList.remove("hidden");

  const formData = new FormData();
  formData.append("file", selectedFile);

  try {
    const resp = await fetch("/api/analyze", {
      method: "POST",
      body: formData,
    });
    const payload = await resp.json();
    if (!resp.ok) {
      throw new Error(payload.detail || "请求失败");
    }
    statusBar.classList.add("hidden");
    renderResult(payload);
  } catch (err) {
    statusBar.textContent = `分析失败：${err.message}`;
    statusBar.className = "status-bar error";
    statusBar.classList.remove("hidden");
  } finally {
    analyzeBtn.disabled = false;
  }
});
