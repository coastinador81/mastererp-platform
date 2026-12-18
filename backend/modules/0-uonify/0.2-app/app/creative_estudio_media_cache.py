"""Copia en el disco del servidor de las piezas del Estudio ya vistas (pruebas de ai-dev, 17-12-2026).

Medido: cada vídeo pasaba entero por nuestro servidor desde el Google Cloud del cliente a ~4,5 Mbit/s (un clip de
3 MB, 5-6 s) y cada salto del reproductor (Range) volvía a ir a Google. La pieza no cambia nunca (su sha256 está
verificado en la adopción), así que la primera vez que se sirve entera se guarda una copia a la vez y las siguientes se
sirven desde el disco, con Range, sin ir a Google.

Seguridad: la copia se nombra por el sha256 verificado y SOLO se sirve después de que la ruta compruebe la sesión
y que la pieza es del usuario (clips_only_resolve_adopted_clip). Si algo falla, se sigue leyendo de Google como
antes. Tope de disco: MAX_BYTES; al pasarlo se borran las menos usadas.
"""
from __future__ import annotations

import hashlib
import logging
import os
import re
import tempfile
import threading
from pathlib import Path

_LOG = logging.getLogger(__name__)
_SHA = re.compile(r'[0-9a-f]{64}\Z')
MAX_BYTES = int(os.environ.get('ESTUDIO_MEDIA_CACHE_MAX_BYTES', str(2 * 1024 ** 3)))
MAX_ITEM_BYTES = 300 * 1024 ** 2


class MediaDiskCache:
    def __init__(self, root: str | None = None, max_bytes: int = MAX_BYTES):
        self.root = Path(root or os.environ.get('ESTUDIO_MEDIA_CACHE_DIR') or
                         os.path.join(tempfile.gettempdir(), 'uonify-estudio-media'))
        self.max_bytes = max_bytes
        self._lock = threading.Lock()
        self._filling: set[str] = set()

    def _path(self, receipt) -> Path | None:
        sha = str(getattr(receipt, 'sha256', '') or '').lower()
        return self.root / sha if _SHA.fullmatch(sha) else None

    def hit(self, receipt) -> Path | None:
        """La copia de la pieza si ya está entera (tamaño del recibo); si no, None."""
        path = self._path(receipt)
        try:
            if path and path.stat().st_size == int(receipt.byte_size):
                os.utime(path)  # la más usada queda la última en borrarse
                return path
        except (OSError, TypeError, ValueError):
            return None
        return None

    def writer(self, receipt) -> 'MediaWriter | None':
        """Copia mientras la pieza ENTERA se sirve al navegador (sin volver a pedirla a Google); None si no toca."""
        path = self._path(receipt)
        try:
            size = int(receipt.byte_size)
        except (TypeError, ValueError):
            return None
        if not path or size <= 0 or size > MAX_ITEM_BYTES:
            return None
        with self._lock:
            if path.name in self._filling or path.exists():
                return None
            self._filling.add(path.name)
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(dir=self.root, prefix='.part-')
        except OSError:
            self._release(path.name)
            return None
        return MediaWriter(self, path, size, os.fdopen(fd, 'wb'), tmp)

    def _release(self, name: str) -> None:
        with self._lock:
            self._filling.discard(name)

    def _trim(self) -> None:
        try:
            files = [(p.stat().st_mtime, p.stat().st_size, p) for p in self.root.iterdir()
                     if p.is_file() and not p.name.startswith('.')]
        except OSError:
            return
        total = sum(size for _, size, _ in files)
        for _, size, p in sorted(files):
            if total <= self.max_bytes:
                break
            try:
                p.unlink()
                total -= size
            except OSError:
                pass


class MediaWriter:
    """Va guardando los trozos; solo publica la copia si llegó entera y su sha256 es el verificado."""

    def __init__(self, cache: MediaDiskCache, path: Path, size: int, out, tmp: str):
        self.cache, self.path, self.size, self.out, self.tmp = cache, path, size, out, tmp
        self.digest = hashlib.sha256()
        self.written = 0
        self.failed = False

    def write(self, chunk: bytes) -> None:
        if self.failed:
            return
        try:
            self.out.write(chunk)
            self.digest.update(chunk)
            self.written += len(chunk)
        except OSError:
            self.failed = True

    def close(self) -> None:
        try:
            self.out.close()
            if (not self.failed and self.written == self.size
                    and self.digest.hexdigest() == self.path.name):
                os.replace(self.tmp, self.path)
                self.tmp = None
                self.cache._trim()
        except Exception as error:  # noqa: BLE001 — la copia es un extra: nunca tumba la vista.
            _LOG.warning('estudio_media_cache_write_failed reason=%s', type(error).__name__)
        finally:
            if self.tmp:
                try:
                    os.remove(self.tmp)
                except OSError:
                    pass
            self.cache._release(self.path.name)
