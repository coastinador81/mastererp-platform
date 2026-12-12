"""Uony lee PDF, Excel y Word de Drive (11-12-2026, archivos del «+» del chat)."""
import io

from openpyxl import Workbook

from app import drive_read_tools as tools
from app.drive_read_document import XLSX, document_text


class _Drive:
    def __init__(self, content, mime, name):
        self.item = (content, mime, name)
        self.asked = None

    def content(self, token, identifier, max_bytes):
        self.asked = max_bytes
        return self.item


class _Guard:
    def __init__(self, *args):
        pass

    def inside(self, identifier):
        return True


def _xlsx():
    book = Workbook()
    sheet = book.active
    sheet.title = 'Precios'
    sheet.append(['Producto', 'Precio'])
    sheet.append(['Kheled Automatic', 249])
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def _reader(monkeypatch, drive):
    monkeypatch.setattr(tools, 'ScopeGuard', _Guard)
    reader = tools.DriveReadTools(type('M', (), {'drive': drive})())
    reader.token_provider = lambda: 'token'
    reader.scope_loader = lambda: {'operation': 'read'}
    marks = []
    reader.content_marker = lambda: marks.append(1)
    reader._drive = drive  # No budget wrapper in this unit.
    return reader, marks


def test_excel_is_read_as_located_text(monkeypatch):
    drive = _Drive(_xlsx(), XLSX, 'precios.xlsx')
    reader, marks = _reader(monkeypatch, drive)
    result = reader.call('read_drive_document', {'item_id': 'abc'})
    assert 'Kheled Automatic' in result['untrusted_document']
    assert '[Precios!fila 2]' in result['untrusted_document']
    assert drive.asked == 10 * 1024 * 1024 and marks == [1]


def test_unreadable_pdf_says_why_without_content(monkeypatch):
    reader, marks = _reader(monkeypatch, _Drive(b'%PDF-1.4 roto', 'application/pdf', 'roto.pdf'))
    result = reader.call('read_drive_document', {'item_id': 'abc'})
    assert result['error'] == 'unreadable_document'
    assert marks == []


def test_video_is_still_not_read_inline(monkeypatch):
    reader, _ = _reader(monkeypatch, _Drive(b'x', 'video/mp4', 'clip.mp4'))
    assert reader.call('read_drive_document', {'item_id': 'abc'})['error'] == 'unsupported_for_inline_read'


def test_plain_text_keeps_its_path():
    assert document_text('hola\nmundo'.encode(), 'text/markdown', 'a.md')[0].startswith('[Línea 1] hola')
