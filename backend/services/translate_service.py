"""
TranslateService gọi Amazon Translate bằng boto3.
  - translate_text(text, source_language, target_language) -> str
  - start_document_job(input_uri, output_uri, source_language, target_language,
                       content_type, data_access_role_arn) -> job_id
  - describe_document_job(job_id) -> {"status": ..., "message": ...}
  - stop_document_job(job_id) -> None

Quy ước: không nhận tham số khi khởi tạo, cấu hình đọc từ utils/aws_config.py,
KHÔNG nuốt lỗi (ClientError của boto3 nổi lên cho OrchestrationService xử lý).

Giả định:
  - translate_text vẫn tự chia đoạn: văn bản <= 5000 KÝ TỰ có thể vượt 10.000 BYTES
    (tiếng Việt/CJK 2-3 bytes/ký tự), mà TranslateText giới hạn 10.000 bytes/request.
  - Đầu vào rỗng hoặc target không hợp lệ -> ValueError 
  - source_language="auto" của translate_text cần quyền comprehend:DetectDominantLanguage.
"""
import logging
import re
import uuid

import boto3
from botocore.config import Config

from utils import aws_config

logger = logging.getLogger(__name__)

AUTO_DETECT = "auto"
_SENTENCE_PATTERN = re.compile(r".*?[.!?。！？…]+[\"')\]]*\s*|.+$", re.S)


def _utf8_len(s):
    return len(s.encode("utf-8"))


class TranslateService:
    MAX_BYTES_PER_REQUEST = 10000  
    CHUNK_BYTES = 9000            

    def __init__(self):
        cfg = Config(retries={"max_attempts": 5, "mode": "standard"},
                     connect_timeout=5, read_timeout=30)
        self._translate_client = boto3.client(
            "translate", region_name=aws_config.AWS_REGION, config=cfg)

    def translate_text(self, text, source_language, target_language) -> str:
        """Dịch văn bản, tự chia đoạn nếu vượt 10.000 bytes. Trả về chuỗi đã dịch."""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Văn bản cần dịch đang rỗng.")
        if not target_language or target_language == AUTO_DETECT:
            raise ValueError("target_language không hợp lệ: '{}'.".format(target_language))
        source = source_language or AUTO_DETECT

        chunks = self._split_text(text, self.CHUNK_BYTES)
        logger.info("translate_text: %d ký tự, %d đoạn, %s -> %s",
                    len(text), len(chunks), source, target_language)

        parts = []
        for chunk in chunks:
            if not chunk.strip():           
                parts.append(chunk)
                continue
            core = chunk.strip()
            lead = chunk[:len(chunk) - len(chunk.lstrip())]
            trail = chunk[len(chunk.rstrip()):]
            resp = self._translate_client.translate_text(
                Text=core,
                SourceLanguageCode=source,
                TargetLanguageCode=target_language)
            
            if source == AUTO_DETECT and resp.get("SourceLanguageCode"):
                source = resp["SourceLanguageCode"]
            parts.append(lead + resp["TranslatedText"] + trail)  
        return "".join(parts)

    def start_document_job(self, input_uri, output_uri, source_language, target_language,
                           content_type, data_access_role_arn) -> str:
        """Bắt đầu job dịch tài liệu. input_uri/output_uri là PREFIX kết thúc bằng '/'.
        Trả về job_id."""
        resp = self._translate_client.start_text_translation_job(
            JobName="doc-translate-" + uuid.uuid4().hex[:16],
            InputDataConfig={"S3Uri": input_uri, "ContentType": content_type},
            OutputDataConfig={"S3Uri": output_uri},
            DataAccessRoleArn=data_access_role_arn,
            SourceLanguageCode=source_language,
            TargetLanguageCodes=[target_language],    
            ClientToken=uuid.uuid4().hex)
        job_id = resp["JobId"]
        logger.info("Đã tạo job dịch tài liệu %s (%s -> %s)",
                    job_id, source_language, target_language)
        return job_id

    def describe_document_job(self, job_id) -> dict:
        """Trả {"status": <JobStatus nguyên bản>, "message": <Message hoặc None>}."""
        resp = self._translate_client.describe_text_translation_job(JobId=job_id)
        props = resp["TextTranslationJobProperties"]
        return {"status": props["JobStatus"], "message": props.get("Message")}

    def stop_document_job(self, job_id) -> None:
        """Yêu cầu dừng job."""
        self._translate_client.stop_text_translation_job(JobId=job_id)
        logger.info("Đã yêu cầu dừng job %s", job_id)

    def _split_text(self, text, max_bytes):
        """Cắt text thành các đoạn <= max_bytes (UTF-8), giữ nguyên thứ tự và ký tự xuống dòng."""
        units = []
        for line in text.splitlines(keepends=True):
            if _utf8_len(line) <= max_bytes:
                units.append(line)
                continue
            for sentence in _SENTENCE_PATTERN.findall(line):
                if _utf8_len(sentence) <= max_bytes:
                    units.append(sentence)
                else:
                    units.extend(self._hard_split(sentence, max_bytes))

        chunks, current, current_bytes = [], [], 0
        for unit in units:
            size = _utf8_len(unit)
            if current and current_bytes + size > max_bytes:
                chunks.append("".join(current))
                current, current_bytes = [], 0
            current.append(unit)
            current_bytes += size
        if current:
            chunks.append("".join(current))
        return chunks or [""]

    @staticmethod
    def _hard_split(s, max_bytes):
        """Cắt cứng theo byte, lùi về ranh giới ký tự UTF-8."""
        data = s.encode("utf-8")
        out, i = [], 0
        while i < len(data):
            j = min(i + max_bytes, len(data))
            while j < len(data) and (data[j] & 0xC0) == 0x80:
                j -= 1
            out.append(data[i:j].decode("utf-8"))
            i = j
        return out