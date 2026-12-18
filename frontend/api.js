"use strict";

/* ===== Cấu hình đồng bộ với backend ===== */
const CFG = window.APP_CONFIG || {};
const API = window.TranslatorAPI;

const MAX_TEXT_CHARS = CFG.MAX_TEXT_CHARS || 5000;
const MAX_SIZE = CFG.MAX_FILE_SIZE_BYTES || 10 * 1024 * 1024;
const ALLOWED = Array.isArray(CFG.ALLOWED_EXTENSIONS)
  ? CFG.ALLOWED_EXTENSIONS
  : ["txt", "docx"];

const POLL_INTERVAL_MS = CFG.POLL_INTERVAL_MS || 3000;
const MAX_POLL_ATTEMPTS = CFG.MAX_POLL_ATTEMPTS || 120;
const MAX_POLL_CONSECUTIVE_ERRORS =
  CFG.MAX_POLL_CONSECUTIVE_ERRORS || 5;

/* ===== Danh sách ngôn ngữ ===== */
const LANGS = {
  auto: "Tự động nhận diện",
  vi: "Tiếng Việt",
  en: "Tiếng Anh",
  ja: "Tiếng Nhật",
  ko: "Tiếng Hàn",
  zh: "Tiếng Trung",
  fr: "Tiếng Pháp",
  de: "Tiếng Đức",
  es: "Tiếng Tây Ban Nha",
  th: "Tiếng Thái",
  id: "Tiếng Indonesia",
  ru: "Tiếng Nga",
  it: "Tiếng Ý",
  pt: "Tiếng Bồ Đào Nha",
  ar: "Tiếng Ả Rập",
  hi: "Tiếng Hindi",
};

const SUPPORTED_LANG_CODES = Object.keys(LANGS).filter(
  (code) => code !== "auto"
);

/* ===== Trạng thái dịch ===== */
const STATUS_META = {
  UPLOADING: ["Đang tải lên", "run"],
  WAITING_UPLOAD: ["Chờ tải lên", "wait"],
  UPLOADED: ["Đã tải lên", "wait"],
  SUBMITTED: ["Đã gửi dịch", "run"],
  IN_PROGRESS: ["Đang dịch", "run"],
  COMPLETED: ["Hoàn tất", "done"],
  COMPLETED_WITH_ERROR: ["Hoàn tất (có lỗi nhỏ)", "done"],
  FAILED: ["Thất bại", "fail"],
  STOPPED: ["Đã dừng", "fail"],
};

const DONE_STATUSES = new Set([
  "COMPLETED",
  "COMPLETED_WITH_ERROR",
]);

const TERMINAL_STATUSES = new Set([
  "COMPLETED",
  "COMPLETED_WITH_ERROR",
  "FAILED",
  "STOPPED",
]);

const ACTIVE_STATUSES = new Set([
  "WAITING_UPLOAD",
  "UPLOADED",
  "SUBMITTED",
  "IN_PROGRESS",
]);

/* ===== Trạng thái ứng dụng ===== */
let historyItems = [];
let historyLoading = false;
let historyError = "";
let isTranslatingText = false;
let isUploadingDocument = false;
let selectedFile = null;

const queue = [];
const pollTimers = new Map();

/* ===== Hàm tiện ích ===== */
const $ = (selector) => document.querySelector(selector);
const $$ = (selector) => document.querySelectorAll(selector);

const fmtNum = (number) =>
  Number(number || 0).toLocaleString("vi-VN");

const fmtSize = (bytes) =>
  bytes < 1024
    ? bytes + " B"
    : bytes < 1048576
      ? (bytes / 1024).toFixed(1) + " KB"
      : (bytes / 1048576).toFixed(2) + " MB";

const esc = (value) =>
  String(value == null ? "" : value).replace(
    /[&<>"]/g,
    (char) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
    }[char])
  );

function langLabel(code) {
  return LANGS[code] || code || "—";
}

function statusInfo(status) {
  return STATUS_META[status] || [
    status || "Không rõ",
    "wait",
  ];
}

function fmtDate(iso) {
  if (!iso) return "—";

  const date = new Date(iso);

  if (Number.isNaN(date.getTime())) {
    return String(iso);
  }

  return date.toLocaleString("vi-VN", {
    hour12: false,
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function getErrorMessage(
  err,
  fallback = "Đã xảy ra lỗi. Vui lòng thử lại."
) {
  if (
    err &&
    typeof err.message === "string" &&
    err.message.trim()
  ) {
    return err.message.trim();
  }

  return fallback;
}

let toastTimer;

function toast(message) {
  const element = $("#toast");

  element.textContent = message;
  element.classList.add("show");

  clearTimeout(toastTimer);

  toastTimer = setTimeout(
    () => element.classList.remove("show"),
    2600
  );
}

function downloadTextFile(filename, content) {
  const link = document.createElement("a");

  link.href = URL.createObjectURL(
    new Blob([content], {
      type: "text/plain;charset=utf-8",
    })
  );

  link.download = filename;

  document.body.appendChild(link);
  link.click();
  link.remove();

  setTimeout(() => URL.revokeObjectURL(link.href), 1000);
}

/* ===== Thống kê ===== */
function renderStats() {
  const completed = historyItems.filter(
    (item) => DONE_STATUSES.has(item.status)
  );

  const totalWords = completed.reduce(
    (sum, item) => sum + (Number(item.word_count) || 0),
    0
  );

  const totalDocs = completed.filter(
    (item) => item.request_type === "DOCUMENT"
  ).length;

  $("#statWords").textContent = fmtNum(totalWords);
  $("#statDocs").textContent = fmtNum(totalDocs);
}

/* ===== Tabs ===== */
$$(".tab").forEach((button) => {
  button.addEventListener("click", () => {
    const name = button.dataset.tab;

    $$(".tab").forEach((tab) => {
      tab.classList.toggle("active", tab === button);
    });

    $$(".panel").forEach((panel) => {
      panel.classList.toggle(
        "active",
        panel.dataset.panel === name
      );
    });

    if (name === "history") {
      loadHistory();
    }
  });
});

/* ===== Khởi tạo danh sách ngôn ngữ ===== */
function fillLang(select, withAuto, value) {
  select.innerHTML = Object.entries(LANGS)
    .filter(([code]) => withAuto || code !== "auto")
    .map(
      ([code, name]) =>
        `<option value="${code}">${name}</option>`
    )
    .join("");

  select.value = value;
}

fillLang($("#textSrc"), true, "auto");
fillLang($("#textTgt"), false, "en");

fillLang($("#docSrc"), true, "auto");
fillLang($("#docTgt"), false, "en");

$("#swapLang").addEventListener("click", () => {
  const source = $("#textSrc");
  const target = $("#textTgt");

  if (source.value === "auto") {
    return toast(
      "Chọn ngôn ngữ nguồn cụ thể để đổi chiều"
    );
  }

  [source.value, target.value] = [
    target.value,
    source.value,
  ];
});



const src = $("#srcText");
const result = $("#result");
const textStatusEl = $("#textStatus");
const translateTextBtn = $("#translateTextBtn");

function setTextStatus(message, isError = false) {
  textStatusEl.textContent = message;

  textStatusEl.classList.toggle(
    "status-err",
    Boolean(isError)
  );
}

src.addEventListener("input", () => {
  $("#charCount").textContent =
    `${src.value.length} / ${MAX_TEXT_CHARS} ký tự`;
});

/* Xóa văn bản */
$("#clearBtn").addEventListener("click", () => {
  if (isTranslatingText) return;

  src.value = "";
  src.dispatchEvent(new Event("input"));

  result.textContent = "Bản dịch sẽ hiển thị ở đây.";
  result.classList.add("placeholder");

  $("#copyBtn").disabled = true;

  setTextStatus("");
  src.focus();
});

/* Dán văn bản */
$("#pasteBtn").addEventListener("click", async () => {
  if (isTranslatingText) return;

  try {
    const text = await navigator.clipboard.readText();

    src.value = (src.value + text).slice(
      0,
      MAX_TEXT_CHARS
    );

    src.dispatchEvent(new Event("input"));
  } catch {
    toast(
      "Không thể đọc bộ nhớ tạm. Hãy dán bằng Ctrl+V."
    );
  }
});

/* Sao chép bản dịch */
$("#copyBtn").addEventListener("click", async () => {
  if (
    result.classList.contains("placeholder") ||
    !result.textContent
  ) {
    return;
  }

  try {
    await navigator.clipboard.writeText(
      result.textContent
    );

    toast("Đã sao chép bản dịch");
  } catch {
    toast(
      "Không thể sao chép. Hãy bôi đen và sao chép thủ công."
    );
  }
});

/* Xử lý dịch văn bản */
translateTextBtn.addEventListener("click", async () => {
  if (isTranslatingText) return;

  const text = src.value.trim();
  const sl = $("#textSrc").value;
  const tl = $("#textTgt").value;

  if (!text) {
    return toast("Hãy nhập văn bản cần dịch");
  }

  if (text.length > MAX_TEXT_CHARS) {
    return toast(
      `Văn bản vượt quá ${MAX_TEXT_CHARS} ký tự`
    );
  }

  if (!SUPPORTED_LANG_CODES.includes(tl)) {
    return toast("Ngôn ngữ đích không hợp lệ");
  }

  if (
    sl !== "auto" &&
    !SUPPORTED_LANG_CODES.includes(sl)
  ) {
    return toast("Ngôn ngữ nguồn không hợp lệ");
  }

  // Chỉ kiểm tra trùng trực tiếp khi người dùng chọn nguồn thủ công.
  if (sl !== "auto" && sl === tl) {
    return toast(
      "Ngôn ngữ nguồn và đích đang trùng nhau"
    );
  }

  isTranslatingText = true;

  translateTextBtn.disabled = true;
  translateTextBtn.textContent = "Đang dịch...";

  setTextStatus("Đang gửi yêu cầu dịch...");

  try {
    const data = await API.translateText({
      text,
      sourceLanguage: sl,
      targetLanguage: tl,
    });

    const translatedText =
      data && typeof data.translated_text === "string"
        ? data.translated_text
        : "";

    result.textContent = translatedText;
    result.classList.remove("placeholder");

    $("#copyBtn").disabled = !translatedText;

    const wordInfo =
      data && data.word_count
        ? ` · ${fmtNum(data.word_count)} từ`
        : "";

    const detectedCodes =
      Array.isArray(data && data.detected_languages)
        ? [...new Set(data.detected_languages)]
        : [];

    let detectedInfo = "";

    if (sl === "auto") {
      detectedInfo = detectedCodes.length
        ? ` · Auto Detect nhận diện: ${detectedCodes
            .map(langLabel)
            .join(", ")}`
        : " · Auto Detect chưa xác định rõ ngôn ngữ đầu vào";
    }

    setTextStatus(
      `Dịch xong${wordInfo}${detectedInfo}`
    );

    toast("Dịch văn bản thành công");

    loadHistory({ silent: true });

  } catch (err) {
    const message = getErrorMessage(
      err,
      "Không thể dịch văn bản. Vui lòng thử lại."
    );

    setTextStatus(message, true);
    toast(message);

  } finally {
    isTranslatingText = false;

    translateTextBtn.disabled = false;
    translateTextBtn.textContent = "Dịch văn bản";
  }
});

/* ==============================================================
   DỊCH TÀI LIỆU

const drop = $("#dropZone");
const input = $("#fileInput");
const uploadBtn = $("#uploadBtn");

/* Click chọn file */
drop.addEventListener("click", () => {
  input.click();
});

drop.addEventListener("keydown", (event) => {
  if (
    event.key === "Enter" ||
    event.key === " "
  ) {
    event.preventDefault();
    input.click();
  }
});

/* Kéo thả file */
["dragenter", "dragover"].forEach((eventName) => {
  drop.addEventListener(eventName, (event) => {
    event.preventDefault();
    drop.classList.add("over");
  });
});

["dragleave", "drop"].forEach((eventName) => {
  drop.addEventListener(eventName, (event) => {
    event.preventDefault();
    drop.classList.remove("over");
  });
});

drop.addEventListener("drop", (event) => {
  const file =
    event.dataTransfer && event.dataTransfer.files
      ? event.dataTransfer.files[0]
      : null;

  pick(file);
});

input.addEventListener("change", () => {
  pick(input.files[0]);
});

$("#removeFile").addEventListener("click", resetFile);

/* Lấy phần mở rộng */
function getFileExtension(fileName) {
  if (!fileName || !fileName.includes(".")) {
    return "";
  }

  return fileName.split(".").pop().toLowerCase();
}

/* Chọn file */
function pick(file) {
  if (!file) return;

  const ext = getFileExtension(file.name);

  if (!ext || !ALLOWED.includes(ext)) {
    return reject(
      `Định dạng ${
        ext ? "." + ext : "không xác định"
      } chưa được hỗ trợ. Hãy chọn ${
        ALLOWED.map((e) => "." + e).join(", ")
      }.`
    );
  }

  if (file.size === 0) {
    return reject("Tệp rỗng. Hãy chọn tệp có nội dung.");
  }

  if (file.size > MAX_SIZE) {
    return reject(
      `Tệp nặng ${fmtSize(file.size)}, vượt giới hạn 10 MB.`
    );
  }

  selectedFile = file;

  $("#fileError").textContent = "";
  $("#fileName").textContent = file.name;
  $("#fileSize").textContent = fmtSize(file.size);
  $("#fileInfo").hidden = false;

  uploadBtn.disabled = isUploadingDocument;
}

/* Từ chối file */
function reject(message) {
  resetFile();
  $("#fileError").textContent = message;
}

/* Xóa file đã chọn */
function resetFile() {
  selectedFile = null;
  input.value = "";

  $("#fileInfo").hidden = true;
  uploadBtn.disabled = true;
  $("#fileError").textContent = "";
}


uploadBtn.addEventListener("click", async () => {
  if (isUploadingDocument) return;

  if (!selectedFile) {
    $("#fileError").textContent =
      "Vui lòng chọn tệp cần dịch.";
    return;
  }

  const sl = $("#docSrc").value;
  const tl = $("#docTgt").value;

  if (
    sl !== "auto" &&
    !SUPPORTED_LANG_CODES.includes(sl)
  ) {
    $("#fileError").textContent =
      "Ngôn ngữ nguồn không hợp lệ.";
    return;
  }

  if (!SUPPORTED_LANG_CODES.includes(tl)) {
    $("#fileError").textContent =
      "Ngôn ngữ đích không hợp lệ.";
    return;
  }

  if (sl !== "auto" && sl === tl) {
    $("#fileError").textContent =
      "Ngôn ngữ nguồn và đích đang trùng nhau.";
    return;
  }

  const fileToUpload = selectedFile;

  $("#fileError").textContent = "";

  const job = {
    localId:
      "job-" +
      Date.now() +
      "-" +
      Math.random().toString(36).slice(2, 7),

    requestId: null,
    name: fileToUpload.name,
    size: fileToUpload.size,
    src: sl,
    tgt: tl,

    status: "WAITING_UPLOAD",
    uploadProgress: 0,
    downloadReady: false,
    errorMessage: "",

    // Lưu ngôn ngữ Auto Detect trả về.
    detectedLanguages: [],

    pollAttempts: 0,
    pollErrors: 0,
  };

  isUploadingDocument = true;

  uploadBtn.disabled = true;
  uploadBtn.textContent = "Đang tải lên...";

  queue.unshift(job);
  renderQueue();

  try {
    // Bước 1: Tạo yêu cầu upload.
    const uploadMeta =
      await API.createDocumentUploadUrl({
        fileName: fileToUpload.name,
        fileSizeBytes: fileToUpload.size,
        sourceLanguage: sl,
        targetLanguage: tl,
      });

    if (
      !uploadMeta ||
      !uploadMeta.request_id ||
      !uploadMeta.upload_url
    ) {
      throw new Error(
        "Phản hồi tạo đường dẫn tải lên từ backend không hợp lệ."
      );
    }

    job.requestId = uploadMeta.request_id;
    job.status = "UPLOADING";

    renderQueue();

    // Bước 2: Upload trực tiếp lên S3.
    await API.uploadFileToS3({
      uploadUrl: uploadMeta.upload_url,
      uploadMethod: uploadMeta.upload_method || "PUT",
      uploadHeaders: uploadMeta.upload_headers || {},
      file: fileToUpload,

      onProgress: (percent) => {
        job.uploadProgress = percent;
        renderQueue();
      },
    });

    // Upload thành công.
    job.status = "UPLOADED";
    job.uploadProgress = 100;

    resetFile();
    renderQueue();

    toast(
      `Đã tải lên ${job.name}. Đang chờ hệ thống dịch...`
    );

    loadHistory({ silent: true });

    // Bước 3: Theo dõi trạng thái.
    schedulePoll(job, 1500);

  } catch (err) {
    const message = getErrorMessage(
      err,
      "Tải tài liệu lên thất bại."
    );

    job.status = "FAILED";
    job.errorMessage = message;

    renderQueue();

    $("#fileError").textContent = message;
    toast(message);

  } finally {
    isUploadingDocument = false;

    uploadBtn.textContent = "Tải lên và dịch";
    uploadBtn.disabled = !selectedFile;
  }
});

/* ==============================================================
   THEO DÕI TRẠNG THÁI DỊCH TÀI LIỆU
   ============================================================== */

function stopPolling(localId) {
  const timer = pollTimers.get(localId);

  if (timer) {
    clearTimeout(timer);
    pollTimers.delete(localId);
  }
}

function schedulePoll(
  job,
  delayMs = POLL_INTERVAL_MS
) {
  stopPolling(job.localId);

  const timer = setTimeout(
    () => pollJobStatus(job),
    delayMs
  );

  pollTimers.set(job.localId, timer);
}

async function pollJobStatus(job) {
  if (!job.requestId) return;

  job.pollAttempts += 1;

  try {
    const data = await API.getTranslationStatus(
      job.requestId
    );

    job.pollErrors = 0;

    if (data && data.status) {
      job.status = data.status;
    }

    job.downloadReady = Boolean(
      data && data.download_ready
    );

    job.errorMessage =
      (data && data.error_message) || "";

    // Nhận danh sách ngôn ngữ từ backend.
    job.detectedLanguages =
      Array.isArray(data && data.detected_languages)
        ? [...new Set(data.detected_languages)]
        : [];

    renderQueue();

    if (TERMINAL_STATUSES.has(job.status)) {
      stopPolling(job.localId);

      loadHistory({ silent: true });

      if (DONE_STATUSES.has(job.status)) {
        const detectedInfo =
          job.src === "auto"
            ? (
                job.detectedLanguages.length
                  ? ` · Auto Detect nhận diện: ${
                      job.detectedLanguages
                        .map(langLabel)
                        .join(", ")
                    }`
                  : " · Auto Detect chưa xác định rõ ngôn ngữ đầu vào"
              )
            : "";

        toast(
          `Đã dịch xong ${job.name}${detectedInfo}`
        );

      } else {
        toast(
          job.errorMessage ||
          `Dịch tài liệu ${job.name} không thành công.`
        );
      }

      return;
    }

    if (job.pollAttempts >= MAX_POLL_ATTEMPTS) {
      stopPolling(job.localId);

      job.errorMessage =
        "Quá thời gian theo dõi tự động. Bạn có thể kiểm tra lại trạng thái trong tab Lịch sử dịch.";

      renderQueue();

      toast(
        "Hết thời gian chờ tự động cập nhật trạng thái."
      );

      return;
    }

    schedulePoll(job, POLL_INTERVAL_MS);

  } catch (err) {
    job.pollErrors += 1;

    if (
      job.pollErrors >= MAX_POLL_CONSECUTIVE_ERRORS
    ) {
      stopPolling(job.localId);

      job.errorMessage = getErrorMessage(
        err,
        "Mất kết nối khi theo dõi trạng thái dịch. Vui lòng kiểm tra trong tab Lịch sử."
      );

      renderQueue();
      toast(job.errorMessage);

      return;
    }

    schedulePoll(job, POLL_INTERVAL_MS * 2);
  }
}


function renderQueue() {
  const ul = $("#queue");

  if (!queue.length) {
    ul.innerHTML = `
      <li class="empty">
        Chưa có tài liệu nào. Chọn tệp để bắt đầu dịch.
      </li>
    `;
    return;
  }

  ul.innerHTML = queue
    .map((job) => {
      const [label, cls] = statusInfo(job.status);

      const badgeText =
        job.status === "UPLOADING"
          ? `${label} ${job.uploadProgress}%`
          : label;

      const canDownload =
        job.requestId &&
        (
          job.downloadReady ||
          DONE_STATUSES.has(job.status)
        );

      const action = canDownload
        ? `
          <button
            class="dl"
            data-dl-request="${esc(job.requestId)}"
          >
            Tải bản dịch
          </button>
        `
        : "";

      const bar =
        job.status === "UPLOADING"
          ? `
            <div class="bar">
              <i style="width:${job.uploadProgress}%"></i>
            </div>
          `
          : "";

      const errHtml = job.errorMessage
        ? `
          <span class="q-err">
            ${esc(job.errorMessage)}
          </span>
        `
        : "";

      // Thông báo ngôn ngữ Auto Detect nhận diện.
      const detectedHtml =
        job.src === "auto"
          ? (
              job.detectedLanguages &&
              job.detectedLanguages.length
                ? `
                  <span class="q-meta">
                    Auto Detect nhận diện:
                    ${esc(
                      job.detectedLanguages
                        .map(langLabel)
                        .join(", ")
                    )}
                  </span>
                `
                : (
                    TERMINAL_STATUSES.has(job.status)
                      ? `
                        <span class="q-meta">
                          Auto Detect chưa xác định rõ ngôn ngữ đầu vào
                        </span>
                      `
                      : ""
                  )
            )
          : "";

      return `
        <li>
          <span class="q-name">
            ${esc(job.name)}
          </span>

          <div class="q-side">
            <span class="badge ${cls}">
              ${esc(badgeText)}
            </span>
            ${action}
          </div>

          <span class="q-meta">
            ${fmtSize(job.size)}
            · ${esc(langLabel(job.src))}
            → ${esc(langLabel(job.tgt))}
          </span>

          ${bar}
          ${detectedHtml}
          ${errHtml}
        </li>
      `;
    })
    .join("");
}


async function handleDocumentDownload(
  requestId,
  btn
) {
  if (!requestId) return;

  const originalText = btn ? btn.textContent : "";

  if (btn) {
    btn.disabled = true;
    btn.textContent = "Đang lấy tệp...";
  }

  try {
    const data = await API.getDownloadUrl(requestId);

    if (!data || !data.download_url) {
      throw new Error(
        "Không nhận được đường dẫn tải xuống từ máy chủ."
      );
    }

    await API.downloadFromUrl(
      data.download_url,
      data.file_name || "translated-document"
    );

    toast(
      `Đang tải xuống ${
        data.file_name || "bản dịch"
      }`
    );

  } catch (err) {
    toast(
      getErrorMessage(
        err,
        "Không thể tải tài liệu đã dịch."
      )
    );

  } finally {
    if (btn) {
      btn.disabled = false;
      btn.textContent = originalText;
    }
  }
}

$("#queue").addEventListener("click", (event) => {
  const btn = event.target.closest(
    "button[data-dl-request]"
  );

  if (!btn) return;

  handleDocumentDownload(
    btn.dataset.dlRequest,
    btn
  );
});


async function loadHistory({ silent = false } = {}) {
  if (historyLoading) return;

  historyLoading = true;

  if (!silent) {
    historyError = "";
    renderHistory();
  }

  try {
    const data = await API.getHistory();

    historyItems =
      data && Array.isArray(data.items)
        ? data.items
        : [];

    historyError = "";

  } catch (err) {
    historyError = getErrorMessage(
      err,
      "Không thể tải lịch sử dịch từ máy chủ."
    );

    if (!silent) {
      toast(historyError);
    }

  } finally {
    historyLoading = false;

    renderStats();
    renderHistory();
  }
}

function getHistoryDisplayName(item) {
  if (item.request_type === "DOCUMENT") {
    return (
      item.file_name ||
      item.document_id ||
      item.request_id ||
      "Tài liệu"
    );
  }

  const text = item.input_text || "";

  if (!text) return "Văn bản";

  return text.length > 60
    ? text.slice(0, 60) + "..."
    : text;
}

function renderHistory() {
  const tbody = $("#historyBody");

  if (historyLoading && !historyItems.length) {
    tbody.innerHTML = `
      <tr>
        <td colspan="6" class="table-msg">
          Đang tải lịch sử dịch...
        </td>
      </tr>
    `;
    return;
  }

  if (historyError && !historyItems.length) {
    tbody.innerHTML = `
      <tr>
        <td colspan="6" class="table-msg is-error">
          ${esc(historyError)}
          <button class="link-btn" id="retryHistoryBtn">
            Thử lại
          </button>
        </td>
      </tr>
    `;
    return;
  }

  if (!historyItems.length) {
    tbody.innerHTML = `
      <tr>
        <td colspan="6" class="table-msg">
          Chưa có lịch sử dịch nào.
        </td>
      </tr>
    `;
    return;
  }

  tbody.innerHTML = historyItems
    .map((item, index) => {
      const [label, cls] = statusInfo(item.status);

      const typeLabel =
        item.request_type === "DOCUMENT"
          ? "Tài liệu"
          : "Văn bản";

      const displayName =
        getHistoryDisplayName(item);

      const errTitle = item.error_message
        ? ` title="${esc(item.error_message)}"`
        : "";

      let action = "";

      if (item.request_type === "DOCUMENT") {
        if (DONE_STATUSES.has(item.status)) {
          action = `
            <button
              class="dl"
              data-h-doc="${esc(item.request_id)}"
            >
              Tải xuống
            </button>
          `;
        } else if (ACTIVE_STATUSES.has(item.status)) {
          action = `
            <button
              class="dl"
              data-h-check="${esc(item.request_id)}"
            >
              Kiểm tra
            </button>
          `;
        }

      } else if (
        DONE_STATUSES.has(item.status) &&
        item.translated_text
      ) {
        action = `
          <button
            class="dl"
            data-h-text="${index}"
          >
            Tải xuống
          </button>
        `;
      }

      return `
        <tr>
          <td>${esc(fmtDate(item.created_at))}</td>
          <td>${typeLabel}</td>
          <td>${esc(displayName)}</td>
          <td>
            ${esc(langLabel(item.source_language))}
            →
            ${esc(langLabel(item.target_language))}
          </td>
          <td>
            <span class="badge ${cls}"${errTitle}>
              ${esc(label)}
            </span>
          </td>
          <td>${action}</td>
        </tr>
      `;
    })
    .join("");
}

/* Xử lý các nút trong lịch sử */
$("#historyBody").addEventListener(
  "click",
  async (event) => {

    if (event.target.id === "retryHistoryBtn") {
      loadHistory();
      return;
    }

    const docBtn = event.target.closest(
      "button[data-h-doc]"
    );

    if (docBtn) {
      handleDocumentDownload(
        docBtn.dataset.hDoc,
        docBtn
      );
      return;
    }

    const checkBtn = event.target.closest(
      "button[data-h-check]"
    );

    if (checkBtn) {
      const requestId = checkBtn.dataset.hCheck;
      const originalText = checkBtn.textContent;

      checkBtn.disabled = true;
      checkBtn.textContent = "Đang kiểm tra...";

      try {
        const statusData =
          await API.getTranslationStatus(requestId);

        const [label] = statusInfo(
          statusData && statusData.status
        );

        toast(`Trạng thái: ${label}`);

        await loadHistory({ silent: true });

      } catch (err) {
        toast(
          getErrorMessage(
            err,
            "Không thể kiểm tra trạng thái yêu cầu."
          )
        );

        checkBtn.disabled = false;
        checkBtn.textContent = originalText;
      }

      return;
    }

    const textBtn = event.target.closest(
      "button[data-h-text]"
    );

    if (textBtn) {
      const item =
        historyItems[Number(textBtn.dataset.hText)];

      if (!item || !item.translated_text) return;

      const fileId = (
        item.request_id || "van-ban"
      ).slice(0, 8);

      downloadTextFile(
        `translated-${fileId}.txt`,
        item.translated_text
      );

      toast("Đã tải xuống bản dịch văn bản");
    }
  }
);



renderStats();
renderHistory();
loadHistory({ silent: true });
