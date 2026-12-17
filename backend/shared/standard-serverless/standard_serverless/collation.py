"""Explicit libc collation without mutating the process-global Python locale.
The source locale must be part of the verified runtime contract; no silent fallback.
"""
import ctypes
import locale
import os
from functools import lru_cache
from .store import StorageNotActive


class Collator:
    def __init__(self, name):
        self.lib = ctypes.CDLL(None, use_errno=True)
        self.lib.newlocale.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_void_p]
        self.lib.newlocale.restype = ctypes.c_void_p
        self.lib.strxfrm_l.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_void_p]
        self.lib.strxfrm_l.restype = ctypes.c_size_t
        self.lib.freelocale.argtypes = [ctypes.c_void_p]
        self.handle = self.lib.newlocale(1 << locale.LC_COLLATE, name.encode('ascii'), None)
        if not self.handle:
            raise ValueError('Configured source collation unavailable; do not activate binding')

    def key(self, text):
        if not isinstance(text, str) or '\x00' in text:
            raise ValueError('Invalid collation text')
        source = text.encode('utf-8')
        length = self.lib.strxfrm_l(None, source, 0, self.handle)
        output = ctypes.create_string_buffer(length + 1)
        written = self.lib.strxfrm_l(output, source, len(output), self.handle)
        if written != length:
            raise ValueError('Collation result changed')
        return output.raw[:length]

    def close(self):
        if self.handle:
            self.lib.freelocale(self.handle)
            self.handle = None


@lru_cache(maxsize=4)
def _configured(name):
    try:
        return Collator(name)
    except (ValueError, UnicodeError):
        raise StorageNotActive('Source collation unavailable in this runtime') from None


def configured_sort_key():
    name = os.environ.get('STANDARD_SOURCE_COLLATION')
    if not isinstance(name, str) or not name or len(name) > 100:
        raise StorageNotActive('Verified source collation is required')
    return _configured(name).key
