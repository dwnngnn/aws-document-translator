from dataclasses import dataclass
from enum import Enum
from typing import Optional

AUTO_DETECT = "auto"
SUPPORTED_LANGUAGES = ("vi", "en", "ja", "ko", "zh", "fr", "de", "es")
REQUEST_TYPES = ("TEXT", "DOCUMENT")
MAX_TEXT_CHARS = 5000


class TranslationStatus(str, Enum):
    WAITING_UPLOAD = "WAITING_UPLOAD"
    UPLOADED = "UPLOADED"
    SUBMITTED = "SUBMITTED"
    IN_PROGRESS = "IN_PROGRESS"
    COMPLETED = "COMPLETED"
    COMPLETED_WITH_ERROR = "COMPLETED_WITH_ERROR"
    FAILED = "FAILED"
    STOPPED = "STOPPED"

    def __str__(self):
        return self.value


@dataclass
class TranslationRequest:
    request_id: str
    user_id: str
    request_type: str
    source_language: str
    target_language: str
    status: TranslationStatus = TranslationStatus.WAITING_UPLOAD
    input_text: str = ""
    document_id: Optional[str] = None
    error_message: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

    def validate_request(self) -> bool:
        """Kiểm tra yêu cầu. Sai -> gán self.error_message và trả False."""
        if self.request_type not in REQUEST_TYPES:
            return self._fail("Loại yêu cầu không hợp lệ (chỉ chấp nhận TEXT hoặc DOCUMENT).")

        if self.request_type == "TEXT":
            if not isinstance(self.input_text, str) or not self.input_text.strip():
                return self._fail("Văn bản cần dịch không được để trống.")
            if len(self.input_text) > MAX_TEXT_CHARS:
                return self._fail("Văn bản vượt quá {} ký tự (hiện có {} ký tự).".format(
                    MAX_TEXT_CHARS, len(self.input_text)))
        else:  
            if not self.document_id:
                return self._fail("Thiếu document_id cho yêu cầu dịch tài liệu.")

        if self.target_language not in SUPPORTED_LANGUAGES:
            return self._fail("Ngôn ngữ đích '{}' chưa được hỗ trợ (hỗ trợ: {}).".format(
                self.target_language, ", ".join(SUPPORTED_LANGUAGES)))
        if self.source_language == AUTO_DETECT:
            if self.request_type == "DOCUMENT":
                return self._fail("Dịch tài liệu cần chọn ngôn ngữ nguồn cụ thể, không dùng 'auto'.")
        elif self.source_language not in SUPPORTED_LANGUAGES:
            return self._fail("Ngôn ngữ nguồn '{}' chưa được hỗ trợ.".format(self.source_language))
        if self.source_language == self.target_language:
            return self._fail("Ngôn ngữ nguồn và ngôn ngữ đích không được trùng nhau.")

        return True

    def _fail(self, message: str) -> bool:
        self.error_message = message
        return False