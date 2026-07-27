import tempfile
import unittest
from pathlib import Path

from scripts.loaf_reader.chapters import decode_bytes, split_chapters
from scripts.loaf_reader.formats import load_book_file


class ChapterTests(unittest.TestCase):
    def test_split_chinese_chapters(self):
        chapters = split_chapters("第1章 开始\n内容一\n第2章 继续\n内容二")
        self.assertEqual([c.title for c in chapters], ["第1章 开始", "第2章 继续"])
        self.assertIn("内容二", chapters[1].text)

    def test_fallback_chunking(self):
        chapters = split_chapters("a" * 12050, chunk_size=6000)
        self.assertEqual(len(chapters), 3)
        self.assertEqual(chapters[0].title, "片段 1")

    def test_decode_gbk(self):
        raw = "第1章 中文".encode("gbk")
        self.assertEqual(decode_bytes(raw), "第1章 中文")

    def test_load_jsonl(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "book.jsonl"
            path.write_text('{"title":"A","text":"Alpha"}\n{"title":"B","text":"Beta"}\n', encoding="utf-8")
            chapters = load_book_file(path)
            self.assertEqual([c.title for c in chapters], ["A", "B"])

    def test_load_epub_keeps_heading_and_body_separate(self):
        import zipfile

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "book.epub"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr(
                    "META-INF/container.xml",
                    '<?xml version="1.0"?><container xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf"/></rootfiles></container>',
                )
                archive.writestr(
                    "OEBPS/content.opf",
                    '<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf"><manifest><item id="c1" href="c1.xhtml"/></manifest><spine><itemref idref="c1"/></spine></package>',
                )
                archive.writestr("OEBPS/c1.xhtml", "<html><body><h1>Chapter 1</h1><p>Body text.</p></body></html>")
            chapters = load_book_file(path)
            self.assertEqual(chapters[0].title, "Chapter 1")
            self.assertIn("Body text.", chapters[0].text)

    def test_load_mobi_reads_unencrypted_palmdoc_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "book.mobi"
            path.write_bytes(_make_mobi(b"<html><body><h1>Chapter 1</h1><p>Mobi body.</p></body></html>"))

            chapters = load_book_file(path)

            self.assertEqual(chapters[0].title, "Chapter 1")
            self.assertIn("Mobi body.", chapters[0].text)


def _make_mobi(text: bytes) -> bytes:
    palm_doc = (
        (1).to_bytes(2, "big")
        + (0).to_bytes(2, "big")
        + len(text).to_bytes(4, "big")
        + (1).to_bytes(2, "big")
        + (4096).to_bytes(2, "big")
        + (0).to_bytes(2, "big")
        + (0).to_bytes(2, "big")
    )
    mobi_header = b"MOBI" + (232).to_bytes(4, "big") + (2).to_bytes(4, "big") + (65001).to_bytes(4, "big") + bytes(216)
    record_zero = palm_doc + mobi_header
    record_count = 2
    header = bytearray(78)
    header[:9] = b"Test MOBI"
    header[60:64] = b"BOOK"
    header[64:68] = b"MOBI"
    header[76:78] = record_count.to_bytes(2, "big")
    first_offset = 78 + (record_count * 8)
    second_offset = first_offset + len(record_zero)
    records = first_offset.to_bytes(4, "big") + bytes(4) + second_offset.to_bytes(4, "big") + bytes(4)
    return bytes(header) + records + record_zero + text


if __name__ == "__main__":
    unittest.main()
