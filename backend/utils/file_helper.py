import io

from docx import Document


ALLOWED_EXTENSIONS = {"txt", "docx"}


def get_file_extension(filename):
    if not filename or "." not in filename:
        return ""

    return filename.rsplit(".", 1)[-1].lower()


def is_allowed_file(filename):
    return get_file_extension(filename) in ALLOWED_EXTENSIONS


def extract_text_from_file(file_content, filename):
    extension = get_file_extension(filename)

    if not is_allowed_file(filename):
        raise ValueError("Unsupported file format")

    if extension == "txt":
        return file_content.decode("utf-8")

    if extension == "docx":
        document = Document(io.BytesIO(file_content))

        paragraphs = [
            paragraph.text
            for paragraph in document.paragraphs
        ]

        return "\n".join(paragraphs)

    raise ValueError("Unable to extract text from file")


def split_text_by_bytes(text, max_bytes):
    if max_bytes <= 0:
        raise ValueError("max_bytes must be greater than 0")

    chunks = []
    current_chunk = ""

    for character in text:
        char_bytes = len(character.encode("utf-8"))

        if char_bytes > max_bytes:
            raise ValueError("A character exceeds the byte limit")

        if len(current_chunk.encode("utf-8")) + char_bytes > max_bytes:
            chunks.append(current_chunk)
            current_chunk = character
        else:
            current_chunk += character

    if current_chunk:
        chunks.append(current_chunk)

    return chunks


def process_file(file_content, filename, max_bytes):
    text = extract_text_from_file(file_content, filename)

    if not text.strip():
        raise ValueError("File contains no readable text")

    chunks = split_text_by_bytes(text, max_bytes)

    return {
        "text": text,
        "chunks": chunks
    }
