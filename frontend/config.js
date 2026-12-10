"use strict";

/**
 * Cấu hình tập trung cho frontend AWS Document Translator.
 *
 * Chỉ cần cập nhật API_BASE_URL theo URL API Gateway thực tế của môi trường triển khai
 * (không có dấu '/' ở cuối), ví dụ:
 *   "https://xxxxxxxxxx.execute-api.us-east-1.amazonaws.com/dev"
 *
 * Không lưu AWS credentials hoặc thông tin nhạy cảm tại đây.
 */
window.APP_CONFIG = Object.freeze({
  API_BASE_URL: "https://wmcmbs6clh.execute-api.us-east-1.amazonaws.com",
  REQUEST_TIMEOUT_MS: 30000,
  UPLOAD_TIMEOUT_MS: 120000,
  POLL_INTERVAL_MS: 3000,
  MAX_POLL_ATTEMPTS: 120,
  MAX_POLL_CONSECUTIVE_ERRORS: 5,
  MAX_TEXT_CHARS: 5000,
  MAX_FILE_SIZE_BYTES: 10 * 1024 * 1024, // 10 MB (khớp backend/utils/file_helper.py)
  ALLOWED_EXTENSIONS: Object.freeze(["txt", "docx"]),
});
