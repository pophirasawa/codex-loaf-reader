from __future__ import annotations

import json
import re
import zipfile
from html import unescape
from pathlib import Path
from xml.etree import ElementTree

from .chapters import Chapter, decode_bytes, split_chapters


SUPPORTED_EXTENSIONS = {".txt", ".md", ".jsonl", ".epub", ".mobi"}


def load_book_file(path: Path, encoding: str | None = None) -> list[Chapter]:
    suffix = path.suffix.lower()
    if suffix not in SUPPORTED_EXTENSIONS:
        raise ValueError(f"Unsupported book format: {suffix}")
    if suffix == ".jsonl":
        return _load_jsonl(path, encoding)
    if suffix == ".epub":
        return _load_epub(path)
    if suffix == ".mobi":
        return _load_mobi(path)
    raw = path.read_bytes()
    return split_chapters(decode_bytes(raw, encoding))


def _load_jsonl(path: Path, encoding: str | None) -> list[Chapter]:
    text = decode_bytes(path.read_bytes(), encoding)
    chapters: list[Chapter] = []
    for line in text.splitlines():
        if not line.strip():
            continue
        payload = json.loads(line)
        title = str(payload.get("title") or f"片段 {len(chapters) + 1}")
        body = str(payload.get("text") or payload.get("content") or "")
        chapters.append(Chapter(title=title, text=body, index=len(chapters)))
    return chapters or [Chapter(title="片段 1", text="", index=0)]


def _load_epub(path: Path) -> list[Chapter]:
    with zipfile.ZipFile(path) as archive:
        names = _epub_spine_names(archive)
        if not names:
            names = sorted(name for name in archive.namelist() if name.lower().endswith((".xhtml", ".html", ".htm")))
        parts = []
        for name in names:
            try:
                html = decode_bytes(archive.read(name))
            except KeyError:
                continue
            text = _html_to_text(html)
            if text.strip():
                parts.append(text)
    return split_chapters("\n".join(parts))


def _load_mobi(path: Path) -> list[Chapter]:
    data = path.read_bytes()
    records = _mobi_records(data)
    if len(records) < 2:
        raise ValueError("Invalid MOBI file: missing text records")
    header = records[0]
    if len(header) < 16:
        raise ValueError("Invalid MOBI file: missing PalmDOC header")

    compression = int.from_bytes(header[0:2], "big")
    text_length = int.from_bytes(header[4:8], "big")
    record_count = int.from_bytes(header[8:10], "big")
    encryption = int.from_bytes(header[12:14], "big")
    if encryption:
        raise ValueError("Encrypted MOBI files are not supported")
    encoding = _mobi_encoding(header)

    chunks = []
    for record in records[1:1 + record_count]:
        chunks.append(_decode_palmdoc_record(record, compression))
    raw_text = b"".join(chunks)[:text_length]
    html = raw_text.decode(encoding, errors="replace")
    return split_chapters(_html_to_text(html))


def _mobi_records(data: bytes) -> list[bytes]:
    if len(data) < 78:
        raise ValueError("Invalid MOBI file: missing PDB header")
    record_count = int.from_bytes(data[76:78], "big")
    table_end = 78 + (record_count * 8)
    if record_count == 0 or len(data) < table_end:
        raise ValueError("Invalid MOBI file: missing record table")

    offsets = []
    for index in range(record_count):
        offset = int.from_bytes(data[78 + index * 8:82 + index * 8], "big")
        if offset < table_end or offset > len(data):
            raise ValueError("Invalid MOBI file: bad record offset")
        offsets.append(offset)
    offsets.append(len(data))
    return [data[offsets[index]:offsets[index + 1]] for index in range(record_count)]


def _mobi_encoding(header: bytes) -> str:
    if len(header) >= 32 and header[16:20] == b"MOBI":
        code = int.from_bytes(header[28:32], "big")
        if code == 65001:
            return "utf-8"
        if code in {1252, 0}:
            return "cp1252"
    return "utf-8"


def _decode_palmdoc_record(record: bytes, compression: int) -> bytes:
    if compression == 1:
        return record
    if compression != 2:
        raise ValueError("Unsupported MOBI compression")

    output = bytearray()
    index = 0
    while index < len(record):
        value = record[index]
        index += 1
        if value == 0:
            output.append(0)
        elif value <= 8:
            output.extend(record[index:index + value])
            index += value
        elif value <= 0x7F:
            output.append(value)
        elif value <= 0xBF:
            if index >= len(record):
                break
            pair = (value << 8) | record[index]
            index += 1
            distance = (pair >> 3) & 0x07FF
            length = (pair & 0x0007) + 3
            for _ in range(length):
                output.append(output[-distance] if distance <= len(output) else 0)
        else:
            output.append(0x20)
            output.append(value ^ 0x80)
    return bytes(output)


def _epub_spine_names(archive: zipfile.ZipFile) -> list[str]:
    try:
        container = ElementTree.fromstring(archive.read("META-INF/container.xml"))
        rootfile = container.find(".//{*}rootfile")
        if rootfile is None:
            return []
        package_path = rootfile.attrib.get("full-path")
        if not package_path:
            return []
        package = ElementTree.fromstring(archive.read(package_path))
    except (KeyError, ElementTree.ParseError):
        return []

    base = str(Path(package_path).parent).replace("\\", "/")
    if base == ".":
        base = ""
    manifest = {}
    for item in package.findall(".//{*}manifest/{*}item"):
        item_id = item.attrib.get("id")
        href = item.attrib.get("href")
        if item_id and href:
            manifest[item_id] = "/".join(part for part in (base, href) if part)
    names = []
    for itemref in package.findall(".//{*}spine/{*}itemref"):
        href = manifest.get(itemref.attrib.get("idref", ""))
        if href:
            names.append(href)
    return names


def _html_to_text(html: str) -> str:
    html = re.sub(r"(?is)<(script|style).*?>.*?</\1>", "", html)
    html = re.sub(r"(?i)<br\s*/?>", "\n", html)
    html = re.sub(r"(?i)<(p|div|h[1-6]|section|article)(\s[^>]*)?>", "\n", html)
    html = re.sub(r"(?i)</(p|div|h[1-6]|section|article)>", "\n", html)
    text = re.sub(r"<[^>]+>", "", html)
    lines = [line.strip() for line in unescape(text).splitlines()]
    return "\n".join(line for line in lines if line)
