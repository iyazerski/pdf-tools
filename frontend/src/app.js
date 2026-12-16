(() => {
  const MAX_FILES = 10;
  const MAX_FILE_BYTES = 30 * 1024 * 1024;
  // Matches the server, which copies pages as-is at this quality, without recompression.
  const LOSSLESS_QUALITY = 100;
  const THEME_STORAGE_KEY = "pdf-tools-theme";
  const DOC_LABELS = "ABCDEFGHIJ";

  const docSheet = document.getElementById("docSheet");
  const dropzone = document.getElementById("dropzone");
  const fileInput = document.getElementById("fileInput");
  const fileList = document.getElementById("fileList");
  const mergeBtn = document.getElementById("mergeBtn");
  const mergeBtnLabel = document.getElementById("mergeBtnLabel");
  const mergeBtnIcon = mergeBtn ? mergeBtn.querySelector(".btn-icon") : null;
  const mergeBtnSpinner = mergeBtn ? mergeBtn.querySelector(".btn-spinner") : null;
  const mergeHint = document.getElementById("mergeHint");
  const mobileMergeBtn = document.getElementById("mobileMergeBtn");
  const mobileMergeLabel = document.getElementById("mobileMergeLabel");
  const mobileMergeSpinner = mobileMergeBtn ? mobileMergeBtn.querySelector(".btn-spinner") : null;
  const mobileBarPages = document.getElementById("mobileBarPages");
  const mobileBarSize = document.getElementById("mobileBarSize");
  const clearBtn = document.getElementById("clearBtn");
  const count = document.getElementById("count");
  const quality = document.getElementById("quality");
  const qualityValue = document.getElementById("qualityValue");
  const qualityNote = document.getElementById("qualityNote");
  const presetButtons = Array.from(document.querySelectorAll(".preset[data-quality]"));
  const outputPages = document.getElementById("outputPages");
  const inputSize = document.getElementById("inputSize");
  const estimatedSize = document.getElementById("estimatedSize");
  const savingsBadge = document.getElementById("savingsBadge");
  const toast = document.getElementById("toast");
  const themeToggle = document.getElementById("themeToggle");
  const themeColorMeta = document.getElementById("themeColorMeta");
  const openAuthBtn = document.getElementById("openAuthBtn");
  const authModal = document.getElementById("authModal");
  const authCloseBtn = document.getElementById("authCloseBtn");
  const authError = document.getElementById("authError");
  const authUsername = document.getElementById("authUsername");
  const requestAccessLink = document.getElementById("requestAccessLink");
  const previewModal = document.getElementById("previewModal");
  const previewCloseBtn = document.getElementById("previewCloseBtn");
  const previewPrevBtn = document.getElementById("previewPrevBtn");
  const previewNextBtn = document.getElementById("previewNextBtn");
  const previewRemoveBtn = document.getElementById("previewRemoveBtn");
  const previewTitle = document.getElementById("previewTitle");
  const previewMeta = document.getElementById("previewMeta");
  const previewLoading = document.getElementById("previewLoading");
  const previewImg = document.getElementById("previewImg");

  const ACCESS_EMAIL = "ihar.yazerski@gmail.com";

  const isAuthed = document.body && document.body.dataset
    ? document.body.dataset.authed === "1"
    : false;

  // Theme switcher: defaults to OS preference, toggles explicitly when clicked.
  function currentTheme() {
    const explicit = document.documentElement.dataset.theme;
    if (explicit === "light" || explicit === "dark") return explicit;
    return window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
      ? "dark"
      : "light";
  }

  function syncThemeMeta(theme) {
    if (themeColorMeta) themeColorMeta.content = theme === "dark" ? "#111110" : "#f7f7f5";
    if (themeToggle) {
      const next = theme === "dark" ? "light" : "dark";
      themeToggle.setAttribute("aria-label", `Switch to ${next} mode`);
      themeToggle.title = `Switch to ${next} mode`;
    }
  }

  function applyTheme(theme) {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {}
    syncThemeMeta(theme);
  }

  syncThemeMeta(currentTheme());
  if (themeToggle) {
    themeToggle.addEventListener("click", () => {
      applyTheme(currentTheme() === "dark" ? "light" : "dark");
    });
  }

  function buildAccessRequestMailto() {
    const origin = window.location && window.location.origin ? window.location.origin : "";
    const subject = encodeURIComponent("Access request: PDF Tools");
    const body = encodeURIComponent(
      `Hi,\n\nPlease grant me access to PDF Tools (${origin}).\n\nThanks,\n`,
    );
    return `mailto:${ACCESS_EMAIL}?subject=${subject}&body=${body}`;
  }

  function setAuthError(message) {
    if (!authError) return;
    if (!message) {
      authError.hidden = true;
      authError.textContent = "";
      return;
    }
    authError.textContent = message;
    authError.hidden = false;
  }

  function refreshModalOpenClass() {
    const anyOpen = (authModal && !authModal.hidden) || (previewModal && !previewModal.hidden);
    document.body.classList.toggle("modal-open", Boolean(anyOpen));
  }

  function getFocusable(container) {
    return Array.from(
      container.querySelectorAll(
        'button:not([disabled]):not([hidden]), a[href], input:not([disabled]):not([hidden]), [tabindex]:not([tabindex="-1"])',
      ),
    ).filter((el) => el.offsetParent !== null);
  }

  function trapFocus(e, container) {
    if (e.key !== "Tab") return;
    const focusable = getFocusable(container);
    if (focusable.length === 0) return;
    const first = focusable[0];
    const last = focusable[focusable.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  }

  // A failed login redirects to /?login_error=1. Show the error once, and drop the query so
  // a refresh doesn't show it again.
  function showLoginErrorFromUrl() {
    const hasLoginError = document.body && document.body.dataset
      ? document.body.dataset.loginError === "1"
      : false;
    if (!hasLoginError || isAuthed) return;
    if (window.history && window.history.replaceState) window.history.replaceState({}, "", "/");
    openAuthModal("Invalid username or password.");
  }

  let authReturnFocus = null;

  function openAuthModal(errorMessage = "") {
    if (!authModal) return;
    closePreviewModal();
    authReturnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : openAuthBtn;
    authModal.hidden = false;
    refreshModalOpenClass();
    if (requestAccessLink) requestAccessLink.href = buildAccessRequestMailto();
    setAuthError(errorMessage);
    if (authUsername) authUsername.focus();
  }

  function closeAuthModal() {
    if (!authModal) return;
    if (authModal.hidden) return;
    authModal.hidden = true;
    refreshModalOpenClass();
    if (authReturnFocus && authReturnFocus.isConnected) authReturnFocus.focus();
    else if (openAuthBtn) openAuthBtn.focus();
    authReturnFocus = null;
  }

  let previewObjectUrl = "";
  // Aborted when the preview closes or another one opens, so stale responses are ignored.
  let previewAbort = null;
  let previewNodeId = null;
  let previewReturnFocus = null;

  function previewablePageNodes() {
    return nodes.filter((n) => {
      if (n.type !== "page") return false;
      const d = docs.get(n.docId);
      return Boolean(d && d.status === "ready");
    });
  }

  function syncPreviewControls() {
    if (!previewNodeId) return;
    const list = previewablePageNodes();
    const idx = list.findIndex((n) => n.id === previewNodeId);
    if (previewPrevBtn) previewPrevBtn.disabled = idx <= 0;
    if (previewNextBtn) previewNextBtn.disabled = idx < 0 || idx >= list.length - 1;
    if (previewRemoveBtn) previewRemoveBtn.disabled = idx < 0 || merging;
  }

  function closePreviewModal() {
    if (previewAbort) {
      previewAbort.abort();
      previewAbort = null;
    }
    if (!previewModal) return;
    const wasOpen = !previewModal.hidden;
    previewModal.hidden = true;
    previewNodeId = null;
    refreshModalOpenClass();
    if (previewObjectUrl) {
      URL.revokeObjectURL(previewObjectUrl);
      previewObjectUrl = "";
    }
    if (previewImg) {
      previewImg.src = "";
      previewImg.hidden = true;
    }
    if (previewLoading) previewLoading.hidden = false;
    if (wasOpen) {
      if (previewReturnFocus && previewReturnFocus.isConnected) previewReturnFocus.focus();
      else if (dropzone) dropzone.focus();
    }
    previewReturnFocus = null;
  }

  async function openPreview(nodeId, triggerEl = null) {
    if (!isAuthed) {
      openAuthModal();
      return;
    }

    const node = nodes.find((n) => n.id === nodeId && n.type === "page");
    if (!node) return;
    const d = docs.get(node.docId);
    if (!d || d.status !== "ready") {
      showToast("Preview is not available yet.");
      return;
    }
    const uploadId = d.uploadId;

    if (!previewModal || !previewTitle || !previewMeta || !previewImg || !previewLoading) return;
    const wasHidden = previewModal.hidden;
    if (wasHidden) {
      closeAuthModal();
      previewReturnFocus = triggerEl || (document.activeElement instanceof HTMLElement ? document.activeElement : null);
    }

    previewNodeId = nodeId;
    const outPos = outputPositionOf(nodeId);
    previewTitle.textContent = outPos ? `Page ${node.page} · Output #${outPos}` : `Page ${node.page}`;
    previewMeta.textContent = `[${d.label}] ${d.name}`;
    previewImg.hidden = true;
    previewLoading.hidden = false;

    previewModal.hidden = false;
    refreshModalOpenClass();
    syncPreviewControls();
    if (wasHidden && previewCloseBtn) previewCloseBtn.focus();

    if (previewAbort) previewAbort.abort();
    const abort = new AbortController();
    previewAbort = abort;
    try {
      const url = `/api/page/${encodeURIComponent(uploadId)}/${node.page}?kind=full`;
      const res = await fetch(url, { credentials: "same-origin", signal: abort.signal });
      if (abort.signal.aborted) return;
      if (res.status === 401) {
        closePreviewModal();
        openAuthModal();
        return;
      }
      if (res.status === 404 && await reuploadExpired(d, uploadId)) {
        if (!abort.signal.aborted) openPreview(nodeId);
        return;
      }
      if (!res.ok) {
        const text = await res.text().catch(() => "");
        throw new Error(text || `Preview failed (${res.status})`);
      }
      const blob = await res.blob();
      if (abort.signal.aborted) return;
      const objectUrl = URL.createObjectURL(blob);
      if (previewObjectUrl) URL.revokeObjectURL(previewObjectUrl);
      previewObjectUrl = objectUrl;
      previewImg.src = objectUrl;
      previewImg.hidden = false;
      previewLoading.hidden = true;
    } catch (err) {
      if (abort.signal.aborted) return;
      showToast(err && err.message ? err.message : "Preview failed.", { tone: "error" });
      closePreviewModal();
    }
  }

  function stepPreview(delta) {
    if (!previewNodeId) return;
    const list = previewablePageNodes();
    const idx = list.findIndex((n) => n.id === previewNodeId);
    const next = list[idx + delta];
    if (next) void openPreview(next.id);
  }

  function removeCurrentPreviewPage() {
    if (!previewNodeId || merging) return;
    const list = previewablePageNodes();
    const idx = list.findIndex((n) => n.id === previewNodeId);
    const node = list[idx];
    if (!node) return;
    const nextNode = list[idx + 1] || list[idx - 1] || null;
    removePage(node.id, node.docId);
    if (nextNode && nodes.some((n) => n.id === nextNode.id)) {
      void openPreview(nextNode.id);
    } else {
      closePreviewModal();
    }
  }

  function requireAuthForUpload() {
    if (isAuthed) return true;
    openAuthModal();
    return false;
  }

  if (openAuthBtn) openAuthBtn.addEventListener("click", () => openAuthModal());
  if (authCloseBtn) authCloseBtn.addEventListener("click", closeAuthModal);
  if (requestAccessLink) requestAccessLink.href = buildAccessRequestMailto();
  if (authModal) {
    authModal.addEventListener("click", (e) => {
      if (e.target === authModal) closeAuthModal();
    });
  }
  if (previewModal) {
    previewModal.addEventListener("click", (e) => {
      if (e.target === previewModal) closePreviewModal();
    });
  }
  if (previewCloseBtn) previewCloseBtn.addEventListener("click", closePreviewModal);
  if (previewPrevBtn) previewPrevBtn.addEventListener("click", () => stepPreview(-1));
  if (previewNextBtn) previewNextBtn.addEventListener("click", () => stepPreview(1));
  if (previewRemoveBtn) previewRemoveBtn.addEventListener("click", removeCurrentPreviewPage);

  document.addEventListener("keydown", (e) => {
    if (previewModal && !previewModal.hidden) {
      if (e.key === "Escape") closePreviewModal();
      else if (e.key === "ArrowLeft") {
        e.preventDefault();
        stepPreview(-1);
      } else if (e.key === "ArrowRight") {
        e.preventDefault();
        stepPreview(1);
      } else {
        trapFocus(e, previewModal);
      }
      return;
    }
    if (authModal && !authModal.hidden) {
      if (e.key === "Escape") closeAuthModal();
      else trapFocus(e, authModal);
    }
  });

  if (!isAuthed) {
    // Prevent the native file picker from being reachable in any browser.
    fileInput.disabled = true;
  }

  showLoginErrorFromUrl();

  /**
   * A doc is "uploading", then "ready" or "failed". A ready doc goes back to "uploading"
   * when the server drops its upload, and a failed one when the user retries. pages is
   * known from the first successful upload on, and uploadId only while ready.
   *
   * @typedef {{
   *   id: string, label: string, colorIdx: number, file: File, name: string, size: number,
   *   status: "uploading" | "ready" | "failed", pages: number | null, uploadId: string | null,
   *   error: string, uploadedAt: number, upload: Promise<void> | null, probedUploadId: string | null,
   * }} Doc
   * @typedef {{ id: string, type: "doc" | "header" | "page", docId: string, page?: number }} Node
   */

  /** @type {Map<string, Doc>} */
  const docs = new Map();
  /** @type {Node[]} */
  let nodes = [];
  let nextColorIdx = 0;

  // The list item being dragged. While set, the list's DOM order is only a preview: a drop
  // commits it to nodes, and dragend renders from nodes again.
  let draggingEl = null;
  let merging = false;
  let clearConfirmTimer = 0;

  function uid() {
    if (globalThis.crypto && crypto.randomUUID) return crypto.randomUUID();
    return `id_${Math.random().toString(16).slice(2)}`;
  }

  function nextDocLabel() {
    const used = new Set(Array.from(docs.values(), (d) => d.label));
    for (const ch of DOC_LABELS) {
      if (!used.has(ch)) return ch;
    }
    return String(docs.size + 1);
  }

  function showToast(message, { tone = "info" } = {}) {
    toast.textContent = message;
    toast.classList.toggle("is-error", tone === "error");
    toast.classList.add("show");
    window.clearTimeout(showToast._t);
    const ms = tone === "error" ? 5500 : 2600;
    showToast._t = window.setTimeout(() => toast.classList.remove("show"), ms);
  }

  toast.addEventListener("click", () => {
    window.clearTimeout(showToast._t);
    toast.classList.remove("show");
  });

  function formatBytes(bytes) {
    const units = ["B", "KB", "MB", "GB"];
    let i = 0;
    let v = bytes;
    while (v >= 1024 && i < units.length - 1) {
      v /= 1024;
      i += 1;
    }
    return `${v.toFixed(i === 0 ? 0 : 1)} ${units[i]}`;
  }

  function totalInputBytes() {
    let sum = 0;
    for (const d of docs.values()) sum += d.size;
    return sum;
  }

  function totalOutputPages() {
    let total = 0;
    let unknown = false;
    for (const n of nodes) {
      const d = docs.get(n.docId);
      if (!d) continue;
      if (n.type === "doc") {
        if (d.pages == null) unknown = true;
        else total += d.pages;
      } else if (n.type === "page") {
        total += 1;
      }
    }
    return { total, unknown };
  }

  // Returns the 1-based output page position (or range string like "1–3") for every node.
  function computeOutputPositions() {
    const map = new Map();
    let cursor = 1;
    let uncertain = false;
    for (const n of nodes) {
      if (n.type === "header") continue;
      const d = docs.get(n.docId);
      if (!d) continue;
      if (n.type === "doc") {
        if (d.pages == null) {
          map.set(n.id, "…");
          uncertain = true;
        } else if (uncertain) {
          map.set(n.id, "…");
        } else if (d.pages === 1) {
          map.set(n.id, String(cursor));
          cursor += 1;
        } else {
          map.set(n.id, `${cursor}–${cursor + d.pages - 1}`);
          cursor += d.pages;
        }
      } else if (n.type === "page") {
        if (uncertain) {
          map.set(n.id, "…");
        } else {
          map.set(n.id, String(cursor));
          cursor += 1;
        }
      }
    }
    return map;
  }

  function outputPositionOf(nodeId) {
    const pos = computeOutputPositions().get(nodeId);
    return pos && pos !== "…" ? pos : "";
  }

  // Approximate the bytes that end up in the output: a share of each doc by pages kept.
  function usedInputBytes() {
    const pagesUsed = new Map();
    for (const n of nodes) {
      const d = docs.get(n.docId);
      if (!d) continue;
      const add = n.type === "doc" ? (d.pages || 1) : n.type === "page" ? 1 : 0;
      pagesUsed.set(n.docId, (pagesUsed.get(n.docId) || 0) + add);
    }
    let sum = 0;
    for (const [docId, used] of pagesUsed) {
      const d = docs.get(docId);
      sum += d.pages ? d.size * Math.min(1, used / d.pages) : d.size;
    }
    return sum;
  }

  function estimateOutputBytes() {
    const used = usedInputBytes();
    if (used === 0) return 0;
    const q = Number(quality.value);
    if (q >= LOSSLESS_QUALITY) return Math.round(used);
    const t = (q - 10) / 90; // 0..1
    const factor = 0.18 + 0.88 * t; // conservative; output may be > input for already-compressed PDFs
    return Math.round(used * factor + 24 * 1024);
  }

  function renderQualityLabel() {
    const q = Number(quality.value);
    const min = Number(quality.min);
    const max = Number(quality.max);
    const pct = ((q - min) / (max - min)) * 100;
    quality.style.setProperty("--range-pct", `${pct.toFixed(2)}%`);
    const label = q >= LOSSLESS_QUALITY ? "Original" : `${q}%`;
    qualityValue.textContent = label;
    quality.setAttribute("aria-valuetext", q >= LOSSLESS_QUALITY ? "Original (lossless)" : `${q}%`);
    if (qualityNote) {
      qualityNote.textContent = q >= LOSSLESS_QUALITY
        ? "Copies pages as-is with no recompression."
        : "Re-encodes embedded images to reduce file size. Text-only PDFs may not shrink.";
    }
    for (const btn of presetButtons) {
      const active = Number(btn.dataset.quality) === q;
      btn.classList.toggle("is-active", active);
      btn.setAttribute("aria-pressed", String(active));
    }
  }

  function allDocsReady() {
    for (const d of docs.values()) {
      if (d.status !== "ready") return false;
    }
    return true;
  }

  function resetClearConfirm() {
    window.clearTimeout(clearConfirmTimer);
    clearConfirmTimer = 0;
    if (clearBtn) {
      clearBtn.classList.remove("is-confirm");
      clearBtn.textContent = "Clear all";
    }
  }

  function setUiState() {
    const hasAny = docs.size > 0;
    if (docSheet) docSheet.classList.toggle("is-empty", !hasAny);
    document.body.classList.toggle("has-files", hasAny);

    const disableDownload = merging || !hasAny || !allDocsReady();
    const compressing = Number(quality.value) < LOSSLESS_QUALITY;
    const busyText = compressing ? "Compressing…" : "Preparing PDF…";

    mergeBtn.disabled = disableDownload;
    if (mergeBtnLabel) mergeBtnLabel.textContent = merging ? busyText : "Download PDF";
    if (mergeBtnSpinner) mergeBtnSpinner.hidden = !merging;
    if (mergeBtnIcon) mergeBtnIcon.hidden = merging;
    if (mergeHint) mergeHint.hidden = !(merging && compressing);

    if (mobileMergeBtn) mobileMergeBtn.disabled = disableDownload;
    if (mobileMergeLabel) mobileMergeLabel.textContent = merging ? busyText : "Download PDF";
    if (mobileMergeSpinner) mobileMergeSpinner.hidden = !merging;

    if (clearBtn) {
      clearBtn.hidden = !hasAny;
      clearBtn.disabled = merging || !hasAny;
      if (!hasAny) resetClearConfirm();
    }

    // The merge request holds the uploads it names, so they must not be removed meanwhile.
    fileList.inert = merging;
    count.textContent = String(docs.size);

    const { total, unknown } = totalOutputPages();
    const pagesText = hasAny && unknown ? "…" : String(total);
    if (outputPages) outputPages.textContent = pagesText;

    const inBytes = totalInputBytes();
    const usedBytes = usedInputBytes();
    const estBytes = estimateOutputBytes();
    inputSize.textContent = formatBytes(inBytes);
    const estText = hasAny ? `≈ ${formatBytes(estBytes)}` : "0 B";
    estimatedSize.textContent = estText;

    if (mobileBarPages) {
      mobileBarPages.textContent = pagesText === "…"
        ? "Counting pages…"
        : `${total} page${total === 1 ? "" : "s"}`;
    }
    if (mobileBarSize) mobileBarSize.textContent = estText;

    if (savingsBadge) {
      if (hasAny && usedBytes > 0 && estBytes < usedBytes && Number(quality.value) < LOSSLESS_QUALITY) {
        const pct = Math.round(((usedBytes - estBytes) / usedBytes) * 100);
        if (pct >= 5) {
          savingsBadge.textContent = `−${pct}%`;
          savingsBadge.hidden = false;
        } else {
          savingsBadge.hidden = true;
        }
      } else {
        savingsBadge.hidden = true;
      }
    }

    syncPreviewControls();
  }

  async function deleteUpload(uploadId) {
    if (!uploadId) return;
    try {
      await fetch(`/api/upload/${encodeURIComponent(uploadId)}`, {
        method: "DELETE",
        credentials: "same-origin",
      });
    } catch {
      // Best-effort cleanup only.
    }
  }

  /**
   * Uploads d's file and marks it ready or failed. Concurrent calls share one upload.
   * @param {Doc} d
   */
  function uploadDoc(d) {
    if (!d.upload) {
      d.status = "uploading";
      d.uploadId = null;
      d.error = "";
      d.upload = sendUpload(d).finally(() => {
        d.upload = null;
      });
      renderList();
    }
    return d.upload;
  }

  /** @param {Doc} d */
  async function sendUpload(d) {
    const fd = new FormData();
    fd.append("file", d.file, d.name);
    let uploadId = "";
    let pages = 0;
    let error = "";
    let needsAuth = false;
    try {
      const res = await fetch("/api/npages", {
        method: "POST",
        body: fd,
        credentials: "same-origin",
      });
      if (res.status === 401) {
        needsAuth = true;
        error = "Sign in to upload files.";
      } else if (!res.ok) {
        error = (await res.text().catch(() => "")).trim() || `Upload failed (${res.status})`;
      } else {
        const data = await res.json();
        pages = Number(data.pages);
        uploadId = typeof data.upload_id === "string" ? data.upload_id : "";
        if (!Number.isInteger(pages) || pages <= 0 || !uploadId) error = "Invalid upload response";
      }
    } catch (err) {
      error = err && err.message ? err.message : "Upload failed.";
    }

    if (docs.get(d.id) !== d) {
      // The doc was removed while uploading; free the server copy right away.
      if (uploadId) void deleteUpload(uploadId);
      return;
    }
    if (error) {
      d.status = "failed";
      d.error = error;
      if (needsAuth) openAuthModal();
    } else {
      d.status = "ready";
      d.pages = pages;
      d.uploadId = uploadId;
      d.uploadedAt = Date.now();
    }
    renderList();
  }

  // Uploads expire after idling on the server, so an older one can go missing for good
  // reason. A younger one means uploads are being evicted under load, where uploading
  // again would only evict other uploads.
  const MIN_UPLOAD_AGE_TO_RETRY_MS = 30_000;

  /**
   * Uploads d again after the server reported uploadId as missing, and reports whether d
   * is ready afterwards.
   * @param {Doc} d
   * @param {string} uploadId
   */
  async function reuploadExpired(d, uploadId) {
    if (d.status === "ready" && d.uploadId === uploadId) {
      if (Date.now() - d.uploadedAt < MIN_UPLOAD_AGE_TO_RETRY_MS) {
        d.status = "failed";
        d.uploadId = null;
        d.error = "The server dropped this file, please try again shortly.";
        renderList();
        return false;
      }
      uploadDoc(d);
    }
    if (d.upload) await d.upload;
    return docs.get(d.id) === d && d.status === "ready";
  }

  /**
   * Checks why a thumbnail of uploadId failed to load, and uploads d again if the upload is
   * gone. Images don't expose their status, so this fetches the thumbnail once more.
   * @param {Doc} d
   * @param {string} uploadId
   * @param {string} url
   */
  async function checkThumbError(d, uploadId, url) {
    // Many thumbnails of one upload fail together, so check only the first.
    if (d.status !== "ready" || d.uploadId !== uploadId || d.probedUploadId === uploadId) return;
    d.probedUploadId = uploadId;
    try {
      const res = await fetch(url, { credentials: "same-origin" });
      if (res.status === 404) await reuploadExpired(d, uploadId);
    } catch {
      // The thumbnail stays broken, and a preview or merge reports the problem.
    }
  }

  function removeDocEverywhere(docId) {
    const d = docs.get(docId);
    if (d && d.uploadId) void deleteUpload(d.uploadId);
    docs.delete(docId);
    nodes = nodes.filter((n) => n.docId !== docId);
    renderList();
  }

  function removePage(nodeId, docId) {
    nodes = nodes.filter((n) => n.id !== nodeId);
    // A header alone adds no pages to the output, so the doc is gone with its last page.
    const hasPages = nodes.some((n) => n.docId === docId && n.type !== "header");
    if (hasPages) renderList();
    else removeDocEverywhere(docId);
  }

  function canCollapse(docId) {
    const d = docs.get(docId);
    if (!d || d.pages == null) return false;
    const pageNodes = nodes.filter((n) => n.type === "page" && n.docId === docId);
    if (pageNodes.length !== d.pages) return false;
    // Only allow collapse if pages are contiguous right after the header and in 1..N order.
    const headerIdx = nodes.findIndex((n) => n.type === "header" && n.docId === docId);
    if (headerIdx < 0) return false;
    for (let i = 0; i < d.pages; i += 1) {
      const n = nodes[headerIdx + 1 + i];
      if (!n || n.type !== "page" || n.docId !== docId || n.page !== i + 1) return false;
    }
    return true;
  }

  function expandDoc(docId) {
    const d = docs.get(docId);
    if (!d || d.pages == null) {
      showToast("Pages are still being calculated…");
      return;
    }
    if (d.pages <= 1) return;
    const idx = nodes.findIndex((n) => n.type === "doc" && n.docId === docId);
    if (idx < 0) return;

    const header = { id: `h_${docId}`, type: "header", docId };
    const pages = [];
    for (let p = 1; p <= d.pages; p += 1) {
      pages.push({ id: `p_${docId}_${p}`, type: "page", docId, page: p });
    }
    const copy = nodes.slice();
    copy.splice(idx, 1, header, ...pages);
    nodes = copy;
    renderList();
  }

  function collapseDoc(docId) {
    if (!canCollapse(docId)) return;
    const headerIdx = nodes.findIndex((n) => n.type === "header" && n.docId === docId);
    if (headerIdx < 0) return;
    const d = docs.get(docId);
    if (!d || d.pages == null) return;
    const copy = nodes.slice();
    copy.splice(headerIdx, d.pages + 1, { id: `d_${docId}`, type: "doc", docId });
    nodes = copy;
    renderList();
  }

  function findMoveTarget(idx, delta) {
    for (let i = idx + delta; i >= 0 && i < nodes.length; i += delta) {
      if (nodes[i].type !== "header") return i;
    }
    return -1;
  }

  function moveNode(nodeId, delta, focusSelector = null) {
    const idx = nodes.findIndex((n) => n.id === nodeId);
    if (idx < 0 || nodes[idx].type === "header") return;
    const target = findMoveTarget(idx, delta);
    if (target < 0) return;

    const copy = nodes.slice();
    const [item] = copy.splice(idx, 1);
    copy.splice(target, 0, item);
    nodes = copy;
    renderList();

    const row = fileList.querySelector(`.file[data-id="${CSS.escape(nodeId)}"]`);
    if (!row) return;
    if (focusSelector) {
      const btn = row.querySelector(focusSelector);
      if (btn && !btn.disabled) {
        btn.focus();
        return;
      }
    }
    row.focus();
  }

  const ICONS = {
    grip:
      '<svg viewBox="0 0 16 16" fill="currentColor" aria-hidden="true"><circle cx="5.5" cy="4" r="1.15"/><circle cx="10.5" cy="4" r="1.15"/><circle cx="5.5" cy="8" r="1.15"/><circle cx="10.5" cy="8" r="1.15"/><circle cx="5.5" cy="12" r="1.15"/><circle cx="10.5" cy="12" r="1.15"/></svg>',
    arrowUp:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m18 15-6-6-6 6"/></svg>',
    arrowDown:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>',
    trash:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>',
    chevronDown:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>',
    chevronUp:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m18 15-6-6-6 6"/></svg>',
    retry:
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/></svg>',
  };

  function makeDocChip(d, small = false) {
    const chip = document.createElement("span");
    chip.className = `doc-chip doc-chip-${d.colorIdx % 8}${small ? " doc-chip-sm" : ""}`;
    chip.textContent = d.label;
    chip.setAttribute("aria-hidden", "true");
    return chip;
  }

  function renderList() {
    // Replacing the dragged element would break the drag, and dragend renders anyway.
    if (draggingEl) return;
    fileList.innerHTML = "";

    const positions = computeOutputPositions();

    function iconBtn({ kind, label, onClick, disabled = false, extraClass = "" }) {
      const b = document.createElement("button");
      b.className = `btn icon-btn ghost${kind === "danger" ? " danger" : ""}${extraClass ? ` ${extraClass}` : ""}`;
      b.type = "button";
      b.innerHTML = kind === "danger" ? ICONS.trash : ICONS[kind];
      b.setAttribute("aria-label", label);
      b.title = label;
      b.disabled = disabled;
      b.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        onClick();
      });
      return b;
    }

    function textActionBtn({ text, icon, label, onClick, disabled = false }) {
      const b = document.createElement("button");
      b.className = "btn btn-text-action";
      b.type = "button";
      b.innerHTML = `<span>${text}</span>${ICONS[icon]}`;
      b.setAttribute("aria-label", label);
      b.title = label;
      b.disabled = disabled;
      b.addEventListener("click", (e) => {
        e.preventDefault();
        e.stopPropagation();
        onClick();
      });
      return b;
    }

    nodes.forEach((n, idx) => {
      const d = docs.get(n.docId);
      if (!d) return;

      const li = document.createElement("li");
      li.className = `file${n.type === "page" ? " page" : ""}${n.type === "header" ? " header" : ""}${d.status === "failed" ? " failed" : ""}`;
      li.dataset.id = n.id;
      li.draggable = n.type !== "header";
      if (n.type !== "header") li.tabIndex = 0;

      const order = document.createElement("span");
      order.className = "row-order";
      order.textContent = n.type === "header" ? "" : (positions.get(n.id) || "");
      order.title = n.type === "header" ? "" : "Position in merged PDF";
      li.appendChild(order);

      const grip = document.createElement("span");
      grip.className = "drag-grip";
      grip.innerHTML = ICONS.grip;
      grip.setAttribute("aria-hidden", "true");
      li.appendChild(grip);

      if (n.type === "doc") {
        if (d.status === "uploading") {
          const slot = document.createElement("span");
          slot.className = "doc-status-slot";
          slot.innerHTML = '<span class="spinner" aria-hidden="true"></span>';
          li.appendChild(slot);
        } else {
          li.appendChild(makeDocChip(d));
        }
      } else if (n.type === "header") {
        li.appendChild(makeDocChip(d));
      } else if (n.type === "page") {
        const thumb = document.createElement("button");
        thumb.type = "button";
        thumb.className = "thumb-btn";
        const canPreview = d.status === "ready";
        thumb.disabled = !canPreview;
        thumb.setAttribute("aria-label", `Preview ${d.name}, page ${n.page}`);
        thumb.title = canPreview ? "Preview page" : "Preview not available yet";
        thumb.addEventListener("click", (e) => {
          e.preventDefault();
          e.stopPropagation();
          if (!canPreview) {
            showToast("Preview is not available yet.");
            return;
          }
          void openPreview(n.id, thumb);
        });

        if (canPreview) {
          const img = document.createElement("img");
          img.className = "thumb-img";
          img.loading = "lazy";
          img.decoding = "async";
          img.alt = "";
          const uploadId = d.uploadId;
          img.src = `/api/page/${encodeURIComponent(uploadId)}/${n.page}?kind=thumb`;
          img.addEventListener("error", () => checkThumbError(d, uploadId, img.src));
          thumb.appendChild(img);
        } else {
          const ph = document.createElement("div");
          ph.className = "thumb-ph";
          ph.textContent = "PDF";
          thumb.appendChild(ph);
        }

        li.appendChild(thumb);
      }

      const meta = document.createElement("div");
      meta.className = "meta";
      const name = document.createElement("div");
      name.className = "name";
      const sub = document.createElement("div");
      sub.className = "sub";

      if (n.type === "doc") {
        name.textContent = d.name;
        const parts = [formatBytes(d.size)];
        if (d.pages != null) parts.push(`${d.pages} page${d.pages === 1 ? "" : "s"}`);
        if (d.status === "uploading") parts.push("uploading…");
        if (d.status === "failed") parts.push(d.error);
        sub.textContent = parts.join(" · ");
        if (d.status === "failed") sub.title = d.error;
      } else if (n.type === "header") {
        name.textContent = d.name;
        sub.textContent = d.status === "failed"
          ? d.error
          : `${formatBytes(d.size)} · ${d.pages} pages`;
        if (d.status === "failed") sub.title = d.error;
      } else {
        name.textContent = `Page ${n.page}`;
        sub.appendChild(makeDocChip(d, true));
        const subName = document.createElement("span");
        subName.className = "sub-name";
        subName.textContent = d.name;
        sub.appendChild(subName);
      }

      meta.appendChild(name);
      meta.appendChild(sub);

      const tools = document.createElement("div");
      tools.className = "tools";

      if (n.type !== "page" && d.status === "failed") {
        tools.appendChild(
          iconBtn({
            kind: "retry",
            label: "Upload again",
            onClick: () => uploadDoc(d),
          }),
        );
      }

      if (n.type !== "header") {
        const moveGroup = document.createElement("div");
        moveGroup.className = "move-group";
        const canUp = findMoveTarget(idx, -1) >= 0;
        const canDown = findMoveTarget(idx, 1) >= 0;
        moveGroup.appendChild(
          iconBtn({
            kind: "arrowUp",
            label: "Move up (Alt+↑)",
            onClick: () => moveNode(n.id, -1, ".move-up"),
            disabled: !canUp,
            extraClass: "move-btn move-up",
          }),
        );
        moveGroup.appendChild(
          iconBtn({
            kind: "arrowDown",
            label: "Move down (Alt+↓)",
            onClick: () => moveNode(n.id, 1, ".move-down"),
            disabled: !canDown,
            extraClass: "move-btn move-down",
          }),
        );
        tools.appendChild(moveGroup);
      }

      if (n.type === "doc") {
        const canExpand = d.pages != null && d.pages > 1;
        if (canExpand) {
          tools.appendChild(
            textActionBtn({
              text: "Pages",
              icon: "chevronDown",
              label: "Show pages",
              onClick: () => expandDoc(n.docId),
            }),
          );
        }
        tools.appendChild(
          iconBtn({
            kind: "danger",
            label: "Remove document",
            onClick: () => removeDocEverywhere(n.docId),
          }),
        );
      } else if (n.type === "header") {
        const collapsible = canCollapse(n.docId);
        tools.appendChild(
          textActionBtn({
            text: "Collapse",
            icon: "chevronUp",
            label: collapsible ? "Hide pages" : "Restore original page order to collapse",
            onClick: () => collapseDoc(n.docId),
            disabled: !collapsible,
          }),
        );
        tools.appendChild(
          iconBtn({
            kind: "danger",
            label: "Remove document",
            onClick: () => removeDocEverywhere(n.docId),
          }),
        );
      } else {
        tools.appendChild(
          iconBtn({
            kind: "danger",
            label: "Remove page",
            onClick: () => removePage(n.id, n.docId),
          }),
        );
      }

      li.appendChild(meta);
      li.appendChild(tools);
      fileList.appendChild(li);
    });
    setUiState();
  }

  function addFiles(fileListObj) {
    // A merge that retries after re-uploading builds its layout again from the list, so
    // files added meanwhile would change what it downloads.
    if (merging) {
      showToast("Wait for the download to finish.");
      return;
    }
    const files = Array.from(fileListObj);
    const accepted = files.filter((f) => {
      const nameOk = f.name.toLowerCase().endsWith(".pdf");
      const typeOk = !f.type || f.type === "application/pdf";
      return nameOk && typeOk;
    });
    if (accepted.length !== files.length) {
      showToast("Some files were skipped (only PDFs are allowed).", { tone: "error" });
    }
    if (accepted.length === 0) return;

    const space = MAX_FILES - docs.size;
    if (space <= 0) {
      showToast(`Max ${MAX_FILES} files.`, { tone: "error" });
      return;
    }

    const sized = accepted.filter((f) => f.size <= MAX_FILE_BYTES);
    if (sized.length !== accepted.length) {
      showToast("Some files were skipped (max 30 MB per file).", { tone: "error" });
    }
    const slice = sized.slice(0, space);
    for (const f of slice) {
      const docId = uid();
      /** @type {Doc} */
      const d = {
        id: docId, label: nextDocLabel(), colorIdx: nextColorIdx++,
        file: f, name: f.name, size: f.size,
        status: "uploading", pages: null, uploadId: null,
        error: "", uploadedAt: 0, upload: null, probedUploadId: null,
      };
      docs.set(docId, d);
      nodes.push({ id: `d_${docId}`, type: "doc", docId });
      void uploadDoc(d);
    }
    if (slice.length < sized.length) {
      showToast(`Only the first ${slice.length} files were added (max ${MAX_FILES}).`);
    }
    renderList();
  }

  fileInput.addEventListener("change", () => {
    if (fileInput.files) addFiles(fileInput.files);
    fileInput.value = "";
  });

  // Prevent dropping a PDF anywhere on the page from navigating the tab away.
  function hasFilesTransfer(e) {
    const dt = e.dataTransfer;
    if (!dt || !dt.types) return false;
    return Array.from(dt.types).includes("Files");
  }

  window.addEventListener("dragover", (e) => {
    if (!draggingEl && hasFilesTransfer(e)) e.preventDefault();
  });
  window.addEventListener("drop", (e) => {
    if (!draggingEl && hasFilesTransfer(e)) e.preventDefault();
  });

  // Accept file drops anywhere on the documents sheet (empty dropzone or loaded list).
  let fileDragDepth = 0;
  if (docSheet) {
    docSheet.addEventListener("dragenter", (e) => {
      if (draggingEl || !hasFilesTransfer(e)) return;
      e.preventDefault();
      fileDragDepth += 1;
      if (isAuthed) docSheet.classList.add("is-file-dragover");
    });
    docSheet.addEventListener("dragover", (e) => {
      if (draggingEl || !hasFilesTransfer(e)) return;
      e.preventDefault();
      if (e.dataTransfer) e.dataTransfer.dropEffect = isAuthed ? "copy" : "none";
      if (isAuthed) docSheet.classList.add("is-file-dragover");
    });
    docSheet.addEventListener("dragleave", (e) => {
      if (draggingEl || !hasFilesTransfer(e)) return;
      fileDragDepth = Math.max(0, fileDragDepth - 1);
      if (fileDragDepth === 0) docSheet.classList.remove("is-file-dragover");
    });
    docSheet.addEventListener("drop", (e) => {
      if (draggingEl || !hasFilesTransfer(e)) return;
      e.preventDefault();
      fileDragDepth = 0;
      docSheet.classList.remove("is-file-dragover");
      if (!isAuthed) {
        openAuthModal();
        return;
      }
      if (e.dataTransfer && e.dataTransfer.files) addFiles(e.dataTransfer.files);
    });
  }

  quality.addEventListener("input", () => {
    renderQualityLabel();
    setUiState();
  });

  for (const btn of presetButtons) {
    btn.addEventListener("click", () => {
      quality.value = btn.dataset.quality;
      renderQualityLabel();
      setUiState();
    });
  }

  if (clearBtn) {
    clearBtn.addEventListener("click", () => {
      if (docs.size === 0 || merging) return;
      if (!clearBtn.classList.contains("is-confirm")) {
        clearBtn.classList.add("is-confirm");
        clearBtn.textContent = "Confirm clear?";
        clearConfirmTimer = window.setTimeout(resetClearConfirm, 3500);
        return;
      }
      resetClearConfirm();
      for (const d of docs.values()) {
        if (d.uploadId) void deleteUpload(d.uploadId);
      }
      nodes = [];
      docs.clear();
      nextColorIdx = 0;
      renderList();
      showToast("Cleared all files.");
    });
  }

  // Keyboard reordering: Alt+ArrowUp / Alt+ArrowDown on a focused row.
  fileList.addEventListener("keydown", (e) => {
    if (!e.altKey || (e.key !== "ArrowUp" && e.key !== "ArrowDown")) return;
    const li = e.target.closest(".file");
    if (!li || li.classList.contains("header")) return;
    e.preventDefault();
    moveNode(li.dataset.id, e.key === "ArrowUp" ? -1 : 1);
  });

  // Drag-to-reorder within the output list (docs + pages).
  fileList.addEventListener("dragstart", (e) => {
    const li = e.target.closest(".file");
    if (!li || li.draggable === false) return;
    draggingEl = li;
    li.classList.add("dragging");
    e.dataTransfer.effectAllowed = "move";
  });

  // Renders from nodes, which also drops the preview order of a canceled drag.
  fileList.addEventListener("dragend", () => {
    draggingEl = null;
    renderList();
  });

  fileList.addEventListener("dragover", (e) => {
    if (!draggingEl) return;
    e.preventDefault();
    const over = e.target.closest(".file");
    if (!over || over === draggingEl) return;
    if (over.classList.contains("header")) return;
    const rect = over.getBoundingClientRect();
    const before = e.clientY < rect.top + rect.height / 2;
    if (before) {
      fileList.insertBefore(draggingEl, over);
    } else {
      fileList.insertBefore(draggingEl, over.nextSibling);
    }
  });

  fileList.addEventListener("drop", (e) => {
    if (!draggingEl) return;
    e.preventDefault();
    commitOrderFromDom();
  });

  function commitOrderFromDom() {
    const order = new Map(Array.from(fileList.children, (li, i) => [li.dataset.id, i]));
    const position = (n) => order.get(n.id) ?? order.size;
    nodes = nodes.slice().sort((a, b) => position(a) - position(b));
  }

  function buildLayout() {
    /** @type {{upload: string, page: number}[]} */
    const layout = [];
    for (const n of nodes) {
      const d = docs.get(n.docId);
      if (n.type === "doc") {
        for (let p = 1; p <= d.pages; p += 1) layout.push({ upload: d.uploadId, page: p });
      } else if (n.type === "page") {
        layout.push({ upload: d.uploadId, page: n.page });
      }
    }
    return layout;
  }

  async function doMerge() {
    if (merging || docs.size === 0) return;
    if (!isAuthed) {
      openAuthModal();
      return;
    }
    if (!allDocsReady()) {
      showToast("Some files are not uploaded yet.");
      return;
    }

    merging = true;
    setUiState();
    try {
      const res = await requestMerge(Number(quality.value));
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "merged.pdf";
      document.body.appendChild(a);
      a.click();
      a.remove();
      // Revoking synchronously can cancel the download in Firefox and Safari.
      window.setTimeout(() => URL.revokeObjectURL(url), 60_000);
      showToast("Downloaded merged.pdf.");
    } catch (err) {
      showToast(err && err.message ? err.message : "Merge failed.", { tone: "error" });
    } finally {
      merging = false;
      setUiState();
    }
  }

  // Sends the merge request, uploading files again when the server has dropped them.
  // reuploadExpired fails for uploads that go missing again soon, so the loop ends.
  async function requestMerge(q) {
    for (;;) {
      const res = await fetch("/api/merge", {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ quality: q, layout: buildLayout() }),
        credentials: "same-origin",
      });
      if (res.status === 401) {
        openAuthModal();
        throw new Error("Sign in to download.");
      }
      if (res.status === 404) {
        const missing = res.headers.get("Missing-Upload");
        const d = Array.from(docs.values()).find((x) => x.uploadId === missing);
        if (d && await reuploadExpired(d, missing)) continue;
      }
      if (!res.ok) {
        const text = await res.text().catch(() => "");
        throw new Error(text || `Merge failed (${res.status})`);
      }
      return res;
    }
  }

  mergeBtn.addEventListener("click", doMerge);
  if (mobileMergeBtn) mobileMergeBtn.addEventListener("click", doMerge);
  renderQualityLabel();
  renderList();

  // Gate upload interactions last so earlier listeners remain simple.
  dropzone.addEventListener("click", (e) => {
    if (!requireAuthForUpload()) {
      e.preventDefault();
      e.stopPropagation();
      return;
    }
    fileInput.click();
  });
  dropzone.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    if (!requireAuthForUpload()) {
      e.preventDefault();
      e.stopPropagation();
      return;
    }
    fileInput.click();
  });
  fileInput.addEventListener("click", (e) => {
    if (!requireAuthForUpload()) {
      e.preventDefault();
      e.stopPropagation();
    }
  });
})();
