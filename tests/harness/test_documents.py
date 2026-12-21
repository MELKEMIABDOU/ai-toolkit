"""Lecture des documents. Les fichiers de test sont fabriqués ici, sans bibliothèque d'écriture."""

import zipfile
from pathlib import Path

import pytest
from openpyxl import Workbook  # type: ignore[import-untyped]

from ai_toolkit.harness.builtin import ReadFileArgs, make_read_file
from ai_toolkit.harness.documents import (
    DocumentError,
    ReadDocumentArgs,
    convert_document,
    make_read_document,
)

_DOCX_FILES = {
    "[Content_Types].xml": (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" '
        'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-'
        'officedocument.wordprocessingml.document.main+xml"/></Types>'
    ),
    "_rels/.rels": (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
        'relationships/officeDocument" Target="word/document.xml"/></Relationships>'
    ),
}


def write_docx(path: Path, paragraphs: list[str]) -> Path:
    body = "".join(f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>" for text in paragraphs)
    document = (
        '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.'
        f'openxmlformats.org/wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>'
    )
    with zipfile.ZipFile(path, "w") as archive:
        for name, content in _DOCX_FILES.items():
            archive.writestr(name, content)
        archive.writestr("word/document.xml", document)
    return path


def write_xlsx(path: Path, rows: list[list[str | int | float]]) -> Path:
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    for row in rows:
        sheet.append(row)
    book.save(path)
    return path


def write_pdf(path: Path, line: str) -> Path:
    """Un PDF d'une page avec une ligne de texte (ASCII), table des positions comprise."""
    stream = f"BT /F1 12 Tf 72 720 Td ({line}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream),
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n%s\nendobj\n" % (number, body)
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1)
    out += b"".join(b"%010d 00000 n \n" % offset for offset in offsets)
    out += b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (
        len(objects) + 1,
        xref,
    )
    path.write_bytes(bytes(out))
    return path


def read(root: Path, path: str, part: int = 1, **options: int) -> str:
    return str(make_read_document(root, **options).func(ReadDocumentArgs(path=path, part=part)))


def test_reads_word_excel_and_pdf(tmp_path: Path) -> None:
    write_docx(tmp_path / "devis.docx", ["Devis 42", "3 licences a 250 EUR HT"])
    write_xlsx(tmp_path / "ventes.xlsx", [["Produit", "Quantite"], ["Cartons", 12]])
    write_pdf(tmp_path / "facture.pdf", "Facture F-7 : total 99 EUR")

    assert "3 licences a 250 EUR HT" in read(tmp_path, "devis.docx")
    assert "Cartons" in read(tmp_path, "ventes.xlsx") and "12" in read(tmp_path, "ventes.xlsx")
    assert "Facture F-7" in read(tmp_path, "facture.pdf")


def test_long_document_is_read_by_parts(tmp_path: Path) -> None:
    write_docx(tmp_path / "long.docx", [f"Paragraphe {i:03d}" for i in range(100)])

    first = read(tmp_path, "long.docx", part_chars=500)
    last = read(tmp_path, "long.docx", part=4, part_chars=500)

    assert first.startswith("[long.docx : partie 1 sur 4] (pour la suite : part=2)")
    assert "Paragraphe 000" in first and "Paragraphe 099" not in first
    assert last.startswith("[long.docx : partie 4 sur 4]\n") and "Paragraphe 099" in last
    with pytest.raises(ValueError, match="4 partie"):
        read(tmp_path, "long.docx", part=5, part_chars=500)


def test_documents_outside_the_folder_or_unknown_formats_are_refused(tmp_path: Path) -> None:
    (tmp_path / "notes.txt").write_text("texte", encoding="utf-8")
    with pytest.raises(PermissionError):
        read(tmp_path, "../secret.pdf")
    with pytest.raises(ValueError, match="PDF, Word"):
        read(tmp_path, "notes.txt")


def test_a_broken_document_gives_a_clean_error(tmp_path: Path) -> None:
    (tmp_path / "abime.docx").write_bytes(b"PK\x03\x04\x00\x00 pas un vrai document")

    with pytest.raises(DocumentError, match="illisible"):
        read(tmp_path, "abime.docx")


def test_a_greedy_conversion_is_stopped_by_the_memory_limit(tmp_path: Path) -> None:
    pdf = write_pdf(tmp_path / "f.pdf", "Bonjour")

    with pytest.raises(DocumentError, match="illisible"):
        convert_document(pdf, memory_mb=20)  # trop peu pour démarrer : le processus meurt


def test_conversion_too_long_is_stopped(tmp_path: Path) -> None:
    pdf = write_pdf(tmp_path / "f.pdf", "Bonjour")

    with pytest.raises(DocumentError, match="trop longue"):
        convert_document(pdf, timeout=0.01)


def test_read_file_points_binary_documents_to_read_document(tmp_path: Path) -> None:
    write_docx(tmp_path / "devis.docx", ["Devis"])
    write_pdf(tmp_path / "facture.pdf", "Facture")
    read_file = make_read_file(tmp_path)

    for name in ("devis.docx", "facture.pdf"):
        with pytest.raises(ValueError, match="read_document"):
            read_file.func(ReadFileArgs(path=name))
