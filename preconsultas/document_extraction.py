"""Local, bounded PDF extraction and Portuguese OCR for the fictitious pilot."""
from pathlib import Path
import os
import re
from shutil import which
import subprocess
from tempfile import TemporaryDirectory
from time import monotonic

from .pilot_contracts.specifications import MAX_FILE_BYTES, MAX_PAGES
from .pilot_contracts.validation import fingerprint

EXTRACTOR = {"extractor_id": "poppler-tesseract", "version": "e7-1"}
MAX_PIXELS = 16_000_000
DEADLINE_SECONDS = 180


class DocumentError(ValueError):
    def __init__(self, code, message, *, transient=False):
        self.code = code
        self.transient = transient
        super().__init__(message)


def media_type(data):
    if not data:
        raise DocumentError("malformed_document", "Arquivo vazio.")
    if len(data) > MAX_FILE_BYTES:
        raise DocumentError("size_limit", "Arquivo acima do limite de 10 MiB.")
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if len(data) >= 12 and data.startswith(b"RIFF") and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    raise DocumentError("unsupported_media", "Formato fora do piloto.")


def _run(folder, deadline, *args):
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise DocumentError("transient_failure", "Tempo limite do extrator atingido.", transient=True)
    if which(args[0]) is None:
        raise DocumentError("provider_unavailable", "Extrator local indisponível.", transient=True)
    try:
        with TemporaryDirectory(dir=folder) as job:
            output = Path(job) / "stdout"
            errors = Path(job) / "stderr"
            with output.open("wb") as stdout, errors.open("wb") as stderr:
                process = subprocess.run(
                    ["prlimit", "--fsize=16777216:16777216", "--as=1073741824:1073741824", "--", *args],
                    stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr, timeout=remaining, check=False,
                    env={**os.environ, "LC_ALL": "C.UTF-8", "OMP_THREAD_LIMIT": "1"},
                )
            if process.returncode:
                with errors.open("rb") as stream:
                    if b"incorrect password" in stream.read(8192).lower():
                        raise DocumentError("malformed_document", "PDF protegido por senha.")
                raise DocumentError("malformed_document", "O extrator não conseguiu ler o arquivo.")
            with output.open("rb") as stream:
                data = stream.read(65_537)
            if len(data) > 65_536:
                raise DocumentError("size_limit", "A saída da página excede o limite.")
            return data.decode("utf-8", errors="replace")
    except subprocess.TimeoutExpired as error:
        raise DocumentError("transient_failure", "Tempo limite do extrator atingido.", transient=True) from error
    except OSError as error:
        raise DocumentError("provider_unavailable", "Extrator local indisponível.", transient=True) from error


def _image_to_png(path, output, mime):
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        expected = {"image/jpeg": "JPEG", "image/png": "PNG", "image/webp": "WEBP"}[mime]
        with Image.open(path, formats=[expected]) as image:
            if image.width * image.height > MAX_PIXELS:
                raise DocumentError("size_limit", "Imagem acima do limite de pixels.")
            if getattr(image, "n_frames", 1) != 1:
                raise DocumentError("unsupported_media", "Imagens com múltiplos quadros ficam fora do piloto.")
            image.verify()
        with Image.open(path, formats=[expected]) as image:
            image = ImageOps.exif_transpose(image)
            image.thumbnail((3000, 3000))
            canvas = Image.new("RGBA", image.size, "white")
            canvas.alpha_composite(image.convert("RGBA"))
            canvas.convert("RGB").save(output, "PNG")
    except Image.DecompressionBombError as error:
        raise DocumentError("size_limit", "Imagem acima do limite de pixels.") from error
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError) as error:
        if isinstance(error, DocumentError):
            raise
        raise DocumentError("malformed_document", "Imagem inválida ou ilegível.") from error


def _ocr(folder, deadline, file):
    return _run(folder, deadline, "tesseract", str(file), "stdout", "-l", "por", "--psm", "3")


def _page(number, text, version):
    text = "".join(c for c in text.strip() if c in "\n\r\t" or ord(c) >= 32 and not 127 <= ord(c) <= 159)
    if len(text) > 8000:
        raise DocumentError("size_limit", f"Texto da página {number} acima do limite de 8000 caracteres.")
    if not any(c.isalnum() for c in text):
        raise DocumentError("processing_failed", f"Página {number} sem texto legível.")
    return {"number": number, "text": text,
            "version": fingerprint({"document_version": version, "number": number, "text": text})}


def _pdf(folder, deadline, original, version):
    info = _run(folder, deadline, "pdfinfo", str(original))
    if re.search(r"^Encrypted:\s+yes\b", info, re.MULTILINE):
        raise DocumentError("malformed_document", "PDF protegido por senha ou criptografia.")
    match = re.search(r"^Pages:\s+(\d+)\s*$", info, re.MULTILINE)
    if not match or int(match[1]) < 1:
        raise DocumentError("malformed_document", "PDF sem contagem válida de páginas.")
    count = int(match[1])
    if count > MAX_PAGES:
        raise DocumentError("size_limit", "PDF acima do limite de 50 páginas.")
    pages, ocr_pages = [], []
    image_name = folder / "scan"
    for number in range(1, count + 1):
        page_number = str(number)
        text = _run(folder, deadline, "pdftotext", "-f", page_number, "-l", page_number,
                    "-enc", "UTF-8", "-nopgbrk", str(original), "-")
        if not any(c.isalnum() for c in text):
            _run(folder, deadline, "pdftoppm", "-f", page_number, "-l", page_number, "-scale-to", "2200",
                 "-singlefile", "-png", str(original), str(image_name))
            text = _ocr(folder, deadline, image_name.with_suffix(".png"))
            ocr_pages.append(number)
        pages.append(_page(number, text, version))
    return pages, ocr_pages


def extract_pages(data, mime, version):
    if media_type(data) != mime:
        raise DocumentError("unsupported_media", "Tipo declarado difere do arquivo recebido.")
    deadline = monotonic() + DEADLINE_SECONDS
    with TemporaryDirectory() as temp:
        folder = Path(temp)
        original = folder / "original"
        original.write_bytes(data)
        if mime == "application/pdf":
            return _pdf(folder, deadline, original, version)
        raster = folder / "raster.png"
        _image_to_png(original, raster, mime)
        return [_page(1, _ocr(folder, deadline, raster), version)], [1]
