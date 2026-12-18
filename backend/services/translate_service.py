"""
TranslateService gọi Azure AI Translator (REST, chỉ dùng thư viện chuẩn của Python).
  - translate_text(text, source_language, target_language) -> str
  - translate_many(texts, source_language, target_language) -> list[str]
  - translate_document(data, file_type, source_language, target_language) -> bytes

Quy ước: không nhận tham số khi khởi tạo, cấu hình đọc từ utils/aws_config.py.
Lỗi không bị nuốt: ValueError (dữ liệu sai) hoặc TranslateServiceError (Azure lỗi / chưa cấu hình)
nổi lên cho OrchestrationService xử lý.

Ghi chú:
  - Azure giới hạn mỗi request 50.000 ký tự và tối đa 1.000 phần tử; ở đây chia nhỏ hơn cho an toàn.
  - Gói miễn phí F0 có hạn mức theo giờ, nếu bị 429 thì tự chờ rồi thử lại.
  - Tài liệu được dịch ĐỒNG BỘ trong Lambda (không dùng Document Translation của Azure vì nó cần Blob Storage).
    .txt: dịch cả nội dung. .docx: dịch chữ trong từng đoạn văn, giữ nguyên định dạng của đoạn.
"""
import html
import io
import json
import logging
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from xml.sax.saxutils import escape as xml_escape

from utils import aws_config

logger = logging.getLogger(__name__)

AUTO_DETECT = "auto"
API_VERSION = "3.0"

# Mã ngôn ngữ của dự án -> mã của Azure (chỉ tiếng Trung khác nhau)
AZURE_LANGUAGE_CODES = {"zh": "zh-Hans"}

_SENTENCE_PATTERN = re.compile(r".*?[.!?。！？…]+[\"')\]]*\s*|.+$", re.S)

# Các phần của file .docx có chứa chữ cần dịch
_DOCX_TEXT_PARTS = re.compile(r"^word/(document|footnotes|endnotes|header\d*|footer\d*)\.xml$")
_PARAGRAPH_RE = re.compile(r"<w:p[ >].*?</w:p>", re.S)

_TOKEN_RE = re.compile(r"(<w:t(?:\s[^>]*)?>)(.*?)(</w:t>)|<w:(?:tab|br|cr)\b[^>]*/>", re.S)


class TranslateServiceError(Exception):
    """Lỗi khi gọi Azure Translator (sai key, hết hạn mức, mạng...)."""


class TranslateService:
    CHUNK_CHARS = 4500             # độ dài tối đa của 1 đoạn gửi đi
    MAX_REQUEST_CHARS = 20000      # tổng ký tự tối đa trong 1 request (Azure cho phép 50.000)
    MAX_REQUEST_ELEMENTS = 100     # số phần tử tối đa trong 1 request (Azure cho phép 1.000)
    MAX_DOCUMENT_CHARS = 100000    # giới hạn chữ của 1 tài liệu, tránh đốt hết 2 triệu ký tự miễn phí/tháng
    MAX_RETRIES = 6
    REQUEST_TIMEOUT = 30

    def __init__(self):
        self._key = aws_config.AZURE_TRANSLATOR_KEY
        self._region = aws_config.AZURE_TRANSLATOR_REGION
        self._endpoint = aws_config.AZURE_TRANSLATOR_ENDPOINT.rstrip("/")
        self._char_budget = None    


    # Nhận diện ngôn ngữ thực tế của nội dung

    def detect_text_languages(self, text):
        """Trả về (các mã ngôn ngữ được nhận diện, chắc_chắn_chỉ_một_ngôn_ngữ).

        Chỉ kết luận là đơn ngữ khi mọi đoạn có đủ nội dung đều được Azure nhận diện
        với độ tin cậy >= 0.80 và cùng một mã ngôn ngữ. Mọi trường hợp không chắc
        chắn đều fail-open để không chặn nhầm yêu cầu dịch.
        """
        if not isinstance(text, str) or not text.strip():
            return [], False

        segments = [part.strip() for part in re.split(r"(?<=[.!?。！？])\s+|\n+", text) if part.strip()]
        return self._detect_languages(segments)

    def detect_document_languages(self, data, file_type):
        """Nhận diện ngôn ngữ trong TXT/DOCX; lỗi nhận diện không ngăn dịch."""
        file_type = (file_type or "").lower()
        try:
            if file_type == "txt":
                text = data.decode("utf-8-sig")
                return self.detect_text_languages(text)

            if file_type == "docx":
                with zipfile.ZipFile(io.BytesIO(data)) as archive:
                    paragraphs = []
                    for name in archive.namelist():
                        if not _DOCX_TEXT_PARTS.match(name):
                            continue
                        xml = archive.read(name).decode("utf-8")
                        for paragraph in _PARAGRAPH_RE.findall(xml):
                            value = "".join(
                                html.unescape(token.group(2)) if token.group(2) is not None else " "
                                for token in _TOKEN_RE.finditer(paragraph)
                            ).strip()
                            if value:
                                paragraphs.append(value)

                segments = []
                for paragraph in paragraphs:
                    segments.extend(
                        part.strip() for part in re.split(r"(?<=[.!?。！？])\s+", paragraph)
                        if part.strip()
                    )
                return self._detect_languages(segments)

        except Exception:
            logger.warning("Không thể nhận diện ngôn ngữ tài liệu; tiếp tục dịch", exc_info=True)

        return [], False

    def _detect_languages(self, segments):
        """Kiểm tra tất cả đoạn văn; chỉ trả confident=True nếu tất cả cùng một ngôn ngữ."""
        if not segments:
            return [], False

        # Chia đoạn dài để không bỏ sót phần cuối tài liệu khi gọi Azure Detect.
        expanded_segments = []
        for segment in segments:
            if len(segment) > self.CHUNK_CHARS:
                expanded_segments.extend(self._split_text(segment, self.CHUNK_CHARS))
            else:
                expanded_segments.append(segment)

        # Đoạn quá ngắn thường không đủ tin cậy để kết luận ngôn ngữ toàn tài liệu.
        if any(len(segment.strip()) < 20 for segment in expanded_segments):
            return [], False

        detected = []
        try:
            batches = []
            current_batch = []
            current_chars = 0
            for segment in expanded_segments:
                segment_size = len(segment)
                if current_batch and (
                    len(current_batch) >= self.MAX_REQUEST_ELEMENTS
                    or current_chars + segment_size > self.MAX_REQUEST_CHARS
                ):
                    batches.append(current_batch)
                    current_batch = []
                    current_chars = 0
                current_batch.append(segment)
                current_chars += segment_size
            if current_batch:
                batches.append(current_batch)

            for batch in batches:
                params = {"api-version": API_VERSION}
                url = "{}/detect?{}".format(self._endpoint, urllib.parse.urlencode(params))
                body = json.dumps([{"Text": text[:5000]} for text in batch]).encode("utf-8")
                headers = {
                    "Ocp-Apim-Subscription-Key": self._key,
                    "Content-Type": "application/json; charset=UTF-8",
                }
                if self._region:
                    headers["Ocp-Apim-Subscription-Region"] = self._region

                last_error = None
                payload = None
                for attempt in range(self.MAX_RETRIES):
                    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
                    try:
                        with urllib.request.urlopen(request, timeout=self.REQUEST_TIMEOUT) as response:
                            payload = json.loads(response.read().decode("utf-8"))
                        break
                    except urllib.error.HTTPError as exc:
                        detail = exc.read().decode("utf-8", "replace")[:300]
                        last_error = "Azure Detect trả về HTTP {}: {}".format(exc.code, detail)
                        if exc.code not in (429, 500, 502, 503, 504):
                            break
                        wait = self._retry_after(exc, attempt)
                    except (urllib.error.URLError, TimeoutError) as exc:
                        last_error = "Không kết nối được Azure Detect: {}".format(exc)
                        wait = min(2 ** attempt, 30)

                    if attempt < self.MAX_RETRIES - 1:
                        time.sleep(wait)

                if payload is None:
                    raise TranslateServiceError(last_error or "Không nhận được kết quả nhận diện ngôn ngữ.")
                if not isinstance(payload, list) or len(payload) != len(batch):
                    raise TranslateServiceError("Phản hồi nhận diện ngôn ngữ không đúng định dạng.")

                for item in payload:
                    language = item.get("language")
                    score = float(item.get("score", 0))
                    if not language or score < 0.80:
                        return sorted(set(detected)), False
                    # Azure có thể trả mã vùng như zh-Hans hoặc pt-BR;
                    # chuẩn hóa về mã ngôn ngữ mà giao diện/backend đang sử dụng.
                    if language.lower().startswith("zh-"):
                        language = "zh"
                    else:
                        language = language.split("-")[0]
                    detected.append(language)

            languages = sorted(set(detected))
            return languages, len(languages) == 1 and len(detected) == len(expanded_segments)

        except Exception:
            logger.warning("Không thể nhận diện đầy đủ ngôn ngữ; tiếp tục dịch", exc_info=True)
            return sorted(set(detected)), False

    # Dịch văn bản

    def translate_text(self, text, source_language, target_language) -> str:
        """Dịch văn bản, tự chia đoạn nếu dài. Trả về chuỗi đã dịch."""
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Văn bản cần dịch đang rỗng.")
        if not target_language or target_language == AUTO_DETECT:
            raise ValueError("target_language không hợp lệ: '{}'.".format(target_language))
        source = source_language or AUTO_DETECT
        logger.info("translate_text: %d ký tự, %s -> %s", len(text), source, target_language)
        return self.translate_many([text], source, target_language)[0]

    def translate_many(self, texts, source_language, target_language):
        """Dịch một danh sách chuỗi, trả về danh sách kết quả cùng thứ tự.
        Gộp nhiều chuỗi vào ít request nhất có thể; giữ nguyên khoảng trắng đầu/cuối."""
        if not texts:
            return []
        if self._char_budget is not None:
            self._char_budget -= sum(len(t.strip()) for t in texts)
            if self._char_budget < 0:
                raise ValueError("Tài liệu quá dài (tối đa {} ký tự chữ).".format(
                    self.MAX_DOCUMENT_CHARS))

        target = self._azure_code(target_language)
        source = None if (not source_language or source_language == AUTO_DETECT) \
            else self._azure_code(source_language)

        pieces = []                         
        for index, text in enumerate(texts):
            for chunk in self._split_text(text, self.CHUNK_CHARS):
                pieces.append((index, chunk))

        translated = [None] * len(pieces)
        batch, batch_chars = [], 0

        def flush():
            nonlocal batch, batch_chars
            if not batch:
                return
            outputs = self._call_azure([pieces[p][1].strip() for p in batch], source, target)
            for position, output in zip(batch, outputs):
                chunk = pieces[position][1]
                lead = chunk[:len(chunk) - len(chunk.lstrip())]
                trail = chunk[len(chunk.rstrip()):]
                translated[position] = lead + output + trail
            batch, batch_chars = [], 0

        for position, (_, chunk) in enumerate(pieces):
            if not chunk.strip():            
                translated[position] = chunk
                continue
            size = len(chunk.strip())
            if batch and (len(batch) >= self.MAX_REQUEST_ELEMENTS
                          or batch_chars + size > self.MAX_REQUEST_CHARS):
                flush()
            batch.append(position)
            batch_chars += size
        flush()

        results = [[] for _ in texts]
        for (index, _), part in zip(pieces, translated):
            results[index].append(part)
        return ["".join(parts) for parts in results]

    # Dịch tài liệu (đồng bộ)

    def translate_document(self, data, file_type, source_language, target_language) -> bytes:
        """Dịch nội dung tệp .txt hoặc .docx, trả về bytes của tệp đã dịch."""
        file_type = (file_type or "").lower()
        self._char_budget = self.MAX_DOCUMENT_CHARS
        try:
            if file_type == "txt":
                try:
                    text = data.decode("utf-8-sig")
                except UnicodeDecodeError:
                    raise ValueError("Tệp .txt phải được lưu bằng mã hóa UTF-8.")
                if not text.strip():
                    raise ValueError("Tệp rỗng, không có gì để dịch.")
                result = self.translate_many([text], source_language, target_language)[0]
                return result.encode("utf-8")
            if file_type == "docx":
                return self._translate_docx(data, source_language, target_language)
            raise ValueError("Định dạng '{}' chưa được hỗ trợ.".format(file_type))
        finally:
            self._char_budget = None

    def _translate_docx(self, data, source, target) -> bytes:
        try:
            zin = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise ValueError("Tệp .docx không hợp lệ hoặc bị hỏng.")
        out = io.BytesIO()
        with zin, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zout:
            for info in zin.infolist():
                content = zin.read(info.filename)
                if _DOCX_TEXT_PARTS.match(info.filename):
                    content = self._translate_docx_xml(content, source, target)
                zout.writestr(info, content)
        return out.getvalue()

    def _translate_docx_xml(self, xml_bytes, source, target) -> bytes:
        """Dịch từng đoạn văn <w:p>: gộp chữ của các <w:t> (Tab/xuống dòng tính là 1 khoảng trắng),
        dịch cả đoạn rồi đặt vào <w:t> đầu tiên, các <w:t> còn lại để trống."""
        xml = xml_bytes.decode("utf-8")
        paragraphs = []
        for match in _PARAGRAPH_RE.finditer(xml):
            original = "".join(
                html.unescape(t.group(2)) if t.group(2) is not None else " "
                for t in _TOKEN_RE.finditer(match.group(0)))
            if original.strip():
                paragraphs.append((match, original))
        if not paragraphs:
            return xml_bytes

        translated = self.translate_many([p[1] for p in paragraphs], source, target)

        pieces, last = [], 0
        for (match, _), new_text in zip(paragraphs, translated):
            state = {"first": True}

            def replace(node, new_text=new_text, state=state):
                if node.group(2) is None:                  # Tab / xuống dòng: giữ nguyên
                    return node.group(0)
                if state["first"]:
                    state["first"] = False
                    open_tag = node.group(1)
                    if "xml:space" not in open_tag:
                        open_tag = open_tag[:-1] + ' xml:space="preserve">'
                    return open_tag + xml_escape(new_text) + node.group(3)
                return node.group(1) + node.group(3)   # các <w:t> còn lại để trống

            pieces.append(xml[last:match.start()])
            pieces.append(_TOKEN_RE.sub(replace, match.group(0)))
            last = match.end()
        pieces.append(xml[last:])
        return "".join(pieces).encode("utf-8")


    # Gọi Azure

    def _call_azure(self, texts, source, target):
        """Gửi 1 request /translate, trả về danh sách bản dịch cùng thứ tự với `texts`."""
        if not self._key:
            raise TranslateServiceError(
                "Chưa cấu hình AZURE_TRANSLATOR_KEY trong biến môi trường của Lambda.")

        params = {"api-version": API_VERSION, "to": target}
        if source:
            params["from"] = source
        url = "{}/translate?{}".format(self._endpoint, urllib.parse.urlencode(params))
        body = json.dumps([{"Text": t} for t in texts]).encode("utf-8")
        headers = {
            "Ocp-Apim-Subscription-Key": self._key,
            "Content-Type": "application/json; charset=UTF-8",
        }
        if self._region:
            headers["Ocp-Apim-Subscription-Region"] = self._region

        last_error = None
        for attempt in range(self.MAX_RETRIES):
            request = urllib.request.Request(url, data=body, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(request, timeout=self.REQUEST_TIMEOUT) as response:
                    payload = json.loads(response.read().decode("utf-8"))
                return self._parse_response(payload, len(texts))
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", "replace")[:300]
                last_error = "Azure Translator trả về HTTP {}: {}".format(exc.code, detail)
                if exc.code not in (429, 500, 502, 503, 504):
                    break                                   # 400/401/403...: thử lại cũng vô ích
                wait = self._retry_after(exc, attempt)
            except (urllib.error.URLError, TimeoutError) as exc:
                last_error = "Không kết nối được Azure Translator: {}".format(exc)
                wait = min(2 ** attempt, 30)
            logger.warning("Azure lỗi (lần %d/%d), chờ %ss: %s",
                           attempt + 1, self.MAX_RETRIES, wait, last_error)
            if attempt < self.MAX_RETRIES - 1:
                time.sleep(wait)
        raise TranslateServiceError(last_error)

    @staticmethod
    def _parse_response(payload, expected):
        try:
            outputs = [item["translations"][0]["text"] for item in payload]
        except (KeyError, IndexError, TypeError):
            raise TranslateServiceError("Phản hồi của Azure Translator không đúng định dạng.")
        if len(outputs) != expected:
            raise TranslateServiceError("Azure trả về {} kết quả, cần {}.".format(len(outputs), expected))
        return outputs

    @staticmethod
    def _retry_after(exc, attempt) -> int:
        header = exc.headers.get("Retry-After") if exc.headers else None
        if header and header.isdigit():
            return min(int(header), 60)
        return min(5 * 2 ** attempt, 60)

    @staticmethod
    def _azure_code(code) -> str:
        return AZURE_LANGUAGE_CODES.get(code, code) or ""


    # Chia văn bản

    @staticmethod
    def _split_text(text, max_chars):
        """Cắt text thành các đoạn <= max_chars ký tự, giữ nguyên thứ tự và ký tự xuống dòng."""
        units = []
        for line in text.splitlines(keepends=True):
            if len(line) <= max_chars:
                units.append(line)
                continue
            for sentence in _SENTENCE_PATTERN.findall(line):
                if len(sentence) <= max_chars:
                    units.append(sentence)
                else:
                    units.extend(sentence[i:i + max_chars] for i in range(0, len(sentence), max_chars))

        chunks, current, size = [], [], 0
        for unit in units:
            if current and size + len(unit) > max_chars:
                chunks.append("".join(current))
                current, size = [], 0
            current.append(unit)
            size += len(unit)
        if current:
            chunks.append("".join(current))
        return chunks or [""]
