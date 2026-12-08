"use strict";

/**
 * API module cho AWS Document Translator.
 * Quản lý toàn bộ giao tiếp HTTP với API Gateway (Lambda) và Amazon S3 (presigned URL).
 */
window.TranslatorAPI = (function () {
  const USER_ID_STORAGE_KEY = "aws_doc_translator_user_id";
  const API_URL_OVERRIDE_KEY = "aws_doc_translator_api_base_url";

  class ApiError extends Error {
    constructor(message, status = 0, payload = null, code = "API_ERROR") {
      super(message);
      this.name = "ApiError";
      this.status = status;
      this.payload = payload;
      this.code = code;
    }
  }

  function getConfig() {
    return window.APP_CONFIG || {};
  }

  /**
   * Lấy API Base URL tập trung (ưu tiên biến cấu hình trong config.js,
   * có hỗ trợ override trong localStorage khi kiểm thử cục bộ).
   */
  function getApiBaseUrl() {
    const cfgUrl = (getConfig().API_BASE_URL || "").trim();
    let overrideUrl = "";
    try {
      overrideUrl = (window.localStorage.getItem(API_URL_OVERRIDE_KEY) || "").trim();
    } catch {
      overrideUrl = "";
    }
    const raw = overrideUrl || cfgUrl;
    return raw.replace(/\/+$/, "");
  }

  /**
   * Tạo hoặc đọc user_id ổn định trên trình duyệt để gửi qua header X-User-Id.
   * Định dạng chỉ gồm chữ, số, '-' để tương thích với file_helper.safe_name() ở backend.
   */
  function getUserId() {
    try {
      let id = window.localStorage.getItem(USER_ID_STORAGE_KEY);
      if (id && /^[A-Za-z0-9._-]+$/.test(id)) {
        return id;
      }
      if (window.crypto && typeof window.crypto.randomUUID === "function") {
        id = "web-" + window.crypto.randomUUID().replace(/-/g, "").slice(0, 16);
      } else {
        id = "web-" + Date.now().toString(36) + Math.random().toString(36).slice(2, 10);
      }
      window.localStorage.setItem(USER_ID_STORAGE_KEY, id);
      return id;
    } catch {
      return "anonymous";
    }
  }

  function requireBaseUrl() {
    const baseUrl = getApiBaseUrl();
    if (!baseUrl) {
      throw new ApiError(
        "Chưa cấu hình API_BASE_URL trong frontend/config.js. Vui lòng cập nhật URL API Gateway của backend.",
        0,
        null,
        "CONFIG_ERROR"
      );
    }
    return baseUrl;
  }

  function mapHttpErrorMessage(status) {
    if (status === 400) return "Dữ liệu gửi lên không hợp lệ.";
    if (status === 401 || status === 403) return "Không có quyền truy cập API.";
    if (status === 404) return "Không tìm thấy tài nguyên hoặc API tương ứng.";
    if (status === 409) return "Bản dịch chưa hoàn tất.";
    if (status >= 500) return "Lỗi hệ thống từ máy chủ, vui lòng thử lại sau.";
    return `Yêu cầu thất bại (HTTP ${status}).`;
  }

  async function requestJson(path, { method = "GET", body = undefined, timeoutMs } = {}) {
    const baseUrl = requireBaseUrl();
    const url = `${baseUrl}${path.startsWith("/") ? path : "/" + path}`;
    const timeout = timeoutMs || getConfig().REQUEST_TIMEOUT_MS || 30000;

    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeout);

    const headers = {
      Accept: "application/json",
      "X-User-Id": getUserId(),
    };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
    }

    let response;
    try {
      response = await fetch(url, {
        method,
        headers,
        body: body !== undefined ? JSON.stringify(body) : undefined,
        signal: controller.signal,
      });
    } catch (err) {
      if (err && err.name === "AbortError") {
        throw new ApiError(
          "Yêu cầu quá thời gian chờ. Vui lòng kiểm tra kết nối và thử lại.",
          0,
          null,
          "TIMEOUT"
        );
      }
      throw new ApiError(
        "Không thể kết nối tới máy chủ API. Vui lòng kiểm tra mạng, API_BASE_URL và cấu hình CORS.",
        0,
        null,
        "NETWORK_ERROR"
      );
    } finally {
      clearTimeout(timer);
    }

    const contentType = response.headers.get("content-type") || "";
    let payload = null;
    if (contentType.includes("application/json")) {
      try {
        payload = await response.json();
      } catch {
        payload = null;
      }
    } else {
      const rawText = await response.text().catch(() => "");
      if (rawText) {
        try {
          payload = JSON.parse(rawText);
        } catch {
          payload = { message: rawText };
        }
      }
    }

    // Backend response_helper.py trả về { success: bool, message: str, data: ... }
    if (!response.ok || (payload && payload.success === false)) {
      const msg =
        (payload && (payload.message || payload.error)) ||
        mapHttpErrorMessage(response.status);
      throw new ApiError(msg, response.status, payload, "HTTP_ERROR");
    }

    if (payload && typeof payload === "object" && Object.prototype.hasOwnProperty.call(payload, "data")) {
      return payload.data;
    }
    return payload;
  }

  /**
   * POST /translate-text
   */
  function translateText({ text, sourceLanguage, targetLanguage }) {
    return requestJson("/translate-text", {
      method: "POST",
      body: {
        text,
        source_language: sourceLanguage,
        target_language: targetLanguage,
      },
    });
  }

  /**
   * POST /documents/upload-url
   */
  function createDocumentUploadUrl({ fileName, fileSizeBytes, sourceLanguage, targetLanguage }) {
    return requestJson("/documents/upload-url", {
      method: "POST",
      body: {
        file_name: fileName,
        file_size_bytes: fileSizeBytes,
        source_language: sourceLanguage,
        target_language: targetLanguage,
      },
    });
  }

  /**
   * Upload trực tiếp tệp lên S3 bằng presigned URL (PUT + đúng header Content-Type).
   * Dùng XMLHttpRequest để theo dõi tiến trình tải lên thực tế.
   */
  function uploadFileToS3({ uploadUrl, uploadMethod = "PUT", uploadHeaders = {}, file, onProgress }) {
    const timeout = getConfig().UPLOAD_TIMEOUT_MS || 120000;

    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest();
      xhr.open(uploadMethod, uploadUrl, true);
      xhr.timeout = timeout;

      Object.entries(uploadHeaders || {}).forEach(([key, value]) => {
        if (value !== undefined && value !== null) {
          xhr.setRequestHeader(key, value);
        }
      });

      if (typeof onProgress === "function") {
        xhr.upload.addEventListener("progress", (e) => {
          if (e.lengthComputable && e.total > 0) {
            onProgress(Math.round((e.loaded / e.total) * 100));
          }
        });
      }

      xhr.addEventListener("load", () => {
        if (xhr.status >= 200 && xhr.status < 300) {
          if (typeof onProgress === "function") onProgress(100);
          resolve();
        } else {
          reject(
            new ApiError(
              `Tải tệp lên S3 thất bại (HTTP ${xhr.status}).`,
              xhr.status,
              xhr.responseText || null,
              "S3_UPLOAD_ERROR"
            )
          );
        }
      });

      xhr.addEventListener("timeout", () => {
        reject(
          new ApiError(
            "Quá thời gian tải tệp lên S3. Vui lòng thử lại.",
            0,
            null,
            "UPLOAD_TIMEOUT"
          )
        );
      });

      xhr.addEventListener("error", () => {
        reject(
          new ApiError(
            "Không thể tải tệp lên S3. Vui lòng kiểm tra kết nối mạng và cấu hình S3 CORS.",
            0,
            null,
            "S3_NETWORK_ERROR"
          )
        );
      });

      xhr.addEventListener("abort", () => {
        reject(new ApiError("Quá trình tải tệp đã bị hủy.", 0, null, "UPLOAD_ABORTED"));
      });

      xhr.send(file);
    });
  }

  /**
   * GET /requests/{requestId}/status
   */
  function getTranslationStatus(requestId) {
    return requestJson(`/requests/${encodeURIComponent(requestId)}/status`, {
      method: "GET",
    });
  }

  /**
   * GET /requests/{requestId}/download-url
   */
  function getDownloadUrl(requestId) {
    return requestJson(`/requests/${encodeURIComponent(requestId)}/download-url`, {
      method: "GET",
    });
  }

  /**
   * GET /history
   */
  function getHistory() {
    return requestJson("/history", { method: "GET" });
  }

  /**
   * Tải tệp thực tế từ presigned GET URL của S3.
   * Ưu tiên fetch -> Blob để giữ đúng tên file khi tải xuống; fallback mở trực tiếp URL.
   */
  async function downloadFromUrl(url, fileName) {
    try {
      const response = await fetch(url, { method: "GET" });
      if (!response.ok) {
        throw new Error(`HTTP ${response.status}`);
      }
      const blob = await response.blob();
      const objectUrl = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = objectUrl;
      a.download = fileName || "translated-document";
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(objectUrl), 1000);
    } catch {
      const a = document.createElement("a");
      a.href = url;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      if (fileName) a.download = fileName;
      document.body.appendChild(a);
      a.click();
      a.remove();
    }
  }

  return Object.freeze({
    ApiError,
    getApiBaseUrl,
    getUserId,
    translateText,
    createDocumentUploadUrl,
    uploadFileToS3,
    getTranslationStatus,
    getDownloadUrl,
    getHistory,
    downloadFromUrl,
  });
})();
