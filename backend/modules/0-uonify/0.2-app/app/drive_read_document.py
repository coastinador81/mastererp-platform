"""Text of a Drive document for read_drive_document (11-12-2026).

The owner asked that files added with the chat's «+» (PDF, Excel, Word, CSV)
reach Uony. They are saved in the customer's Uonify folder in Drive and read
here, inside the scope that uony_drive_scope emitted, with the bounded
extractors of the materials pipeline (drive_extract: no macros, formulas or
code run). Plain text keeps its old path. Images are not read here: they reach
Uony as Estudio references.
"""
from .drive_extract import DOCX, TEXT_MIMES, XLSX, ExtractionError, extract

# Same ceiling as the chat attachments (10 MB each).
MAX_DOCUMENT_BYTES = 10 * 1024 * 1024
DOCUMENT_MIMES = frozenset({'application/pdf', XLSX, DOCX}) | TEXT_MIMES


def readable(mime):
    return mime in DOCUMENT_MIMES or mime.startswith('text/')


def document_text(content, mime, name):
    """(text, warning): the document as located lines; ExtractionError if unreadable."""
    if mime.startswith('text/') and mime not in TEXT_MIMES:
        return content.decode('utf-8', errors='ignore'), None
    try:
        result = extract(content, mime, name)
    except ExtractionError:
        raise
    except Exception as error:  # A damaged file is the customer's to fix, never a failed turn.
        raise ExtractionError('No pude abrir este documento: puede estar dañado o en un formato distinto '
                              'al de su extensión. Prueba a guardarlo de nuevo y súbelo otra vez.') from error
    text = '\n'.join(f"[{segment['locator']}] {segment['text']}" for segment in result['segments'])
    warning = ' '.join(result.get('warnings') or ()) or None
    return text, warning


__all__ = ['DOCUMENT_MIMES', 'ExtractionError', 'MAX_DOCUMENT_BYTES', 'document_text', 'readable']
