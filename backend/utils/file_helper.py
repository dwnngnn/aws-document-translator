"""
file_helper.py - hàm tiện ích về tên file, S3 key và loại tệp.

Quy ước S3 key (xem CONTRACT.md):
    input/{user_id}/{request_id}/{file_name}   file người dùng upload (đúng 4 đoạn)
    output/{user_id}/{request_id}/             Amazon Translate ghi kết quả vào đây
"""
import re
import unicodedata

MAX_FILE_SIZE_BYTES = 10 * 1024 * 1024  # 10 MB

INPUT_PREFIX = "input"
OUTPUT_PREFIX = "output"

# Đuôi file hỗ trợ -> MIME type mà Amazon Translate chấp nhận cho ContentType
CONTENT_TYPES = {
    "txt": "text/plain",
    "html": "text/html",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9._-]+")
_MAX_NAME_LENGTH = 100


def safe_name(value, default="file") -> str:
    """Làm sạch tên để dùng trong S3 key: chỉ còn chữ, số, '.', '_', '-'.

    Bỏ dấu tiếng Việt ("báo cáo" -> "bao cao"), ký tự lạ thành '_',
    không cho '/' hay '..' lọt vào key. Rỗng thì trả về `default`.
    """
    text = str(value) if value is not None else ""
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("\\", "/").rsplit("/", 1)[-1]      # bỏ phần đường dẫn nếu có
    text = _UNSAFE_CHARS.sub("_", text.strip())
    text = text.lstrip("._-")                               # không bắt đầu bằng '.', tránh '..'
    if len(text) > _MAX_NAME_LENGTH:                        # cắt tên nhưng GIỮ đuôi file
        base, dot, ext = text.rpartition(".")
        text = (base[:_MAX_NAME_LENGTH - len(ext) - 1] + "." + ext) if dot else text[:_MAX_NAME_LENGTH]
    return text or default


def get_extension(file_name) -> str:
    """'Report.DOCX' -> 'docx'. Không có đuôi thì trả ''."""
    if not file_name or "." not in file_name:
        return ""
    return file_name.rsplit(".", 1)[-1].lower()


def get_content_type(file_name):
    """MIME type theo đuôi file; None nếu định dạng chưa được hỗ trợ."""
    return CONTENT_TYPES.get(get_extension(file_name))


def build_input_key(user_id, request_id, file_name) -> str:
    return f"{INPUT_PREFIX}/{user_id}/{request_id}/{file_name}"


def build_input_prefix(user_id, request_id) -> str:
    """Prefix kết thúc bằng '/' để đưa cho Translate làm input."""
    return f"{INPUT_PREFIX}/{user_id}/{request_id}/"


def build_output_prefix(user_id, request_id) -> str:
    return f"{OUTPUT_PREFIX}/{user_id}/{request_id}/"


def parse_input_key(key):
    """'input/{user}/{request}/{file}' -> (user_id, request_id); khác dạng đó -> None."""
    parts = (key or "").split("/")
    if len(parts) != 4 or parts[0] != INPUT_PREFIX or not all(parts[1:]):
        return None
    return parts[1], parts[2]


def count_words(text) -> int:
    return len(text.split()) if isinstance(text, str) else 0