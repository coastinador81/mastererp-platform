"""Medidas mínimas de una pieza del Estudio para montarla (11-12-2026): duración y tamaño, sin ffmpeg.

PURO y solo biblioteca estándar. Lo usa el montaje (creative_estudio_montage_runner) para colocar cada pieza en la
línea de tiempo: MP4 (mvhd/tkhd), MP3 (suma de tramas MPEG) y PNG/JPEG (ancho y alto). Fail-closed: si no se puede
medir, MediaProbeError y no se monta.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass


class MediaProbeError(ValueError):
    """No se pudo medir la pieza."""


@dataclass(frozen=True)
class MediaProbe:
    seconds: float | None
    width: int | None = None
    height: int | None = None


def _boxes(data: bytes, start: int, end: int):
    pos = start
    while pos + 8 <= end:
        size, kind = struct.unpack('>I4s', data[pos:pos + 8])
        header = 8
        if size == 1:
            if pos + 16 > end:
                return
            size = struct.unpack('>Q', data[pos + 8:pos + 16])[0]
            header = 16
        elif size == 0:
            size = end - pos
        if size < header or pos + size > end:
            return
        yield kind, pos + header, pos + size
        pos += size


def probe_mp4(data: bytes) -> MediaProbe:
    moov = next(((s, e) for kind, s, e in _boxes(data, 0, len(data)) if kind == b'moov'), None)
    if moov is None:
        raise MediaProbeError('El MP4 no tiene moov.')
    seconds, width, height = None, None, None
    for kind, s, e in _boxes(data, *moov):
        if kind == b'mvhd':
            version = data[s]
            if version == 1:
                timescale, duration = struct.unpack('>IQ', data[s + 20:s + 32])
            else:
                timescale, duration = struct.unpack('>II', data[s + 12:s + 20])
            if timescale:
                seconds = duration / timescale
        elif kind == b'trak':
            for sub, ss, se in _boxes(data, s, e):
                if sub == b'tkhd':
                    w, h = struct.unpack('>II', data[se - 8:se])
                    w, h = w >> 16, h >> 16
                    if w and h and width is None:
                        width, height = w, h
    if not seconds or seconds <= 0:
        raise MediaProbeError('El MP4 no declara su duración.')
    return MediaProbe(round(seconds, 6), width, height)


_BITRATES = {  # (versión MPEG, capa) → kbps por índice
    (1, 3): (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
    (2, 3): (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
}
_RATES = {1: (44100, 48000, 32000), 2: (22050, 24000, 16000), 25: (11025, 12000, 8000)}


def probe_mp3(data: bytes) -> MediaProbe:
    pos = 0
    if data[:3] == b'ID3' and len(data) >= 10:
        size = data[6] << 21 | data[7] << 14 | data[8] << 7 | data[9]
        pos = 10 + size
    samples_total, rate_seen, frames = 0, None, 0
    while pos + 4 <= len(data):
        b1, b2 = data[pos + 1], data[pos + 2]
        if data[pos] != 0xFF or (b1 & 0xE0) != 0xE0:
            pos += 1
            continue
        version_bits, layer_bits = (b1 >> 3) & 3, (b1 >> 1) & 3
        version = {3: 1, 2: 2, 0: 25}.get(version_bits)
        bitrate_index, rate_index, padding = b2 >> 4, (b2 >> 2) & 3, (b2 >> 1) & 1
        if version is None or layer_bits != 1 or bitrate_index in (0, 15) or rate_index == 3:
            pos += 1
            continue
        kbps = _BITRATES[(1 if version == 1 else 2, 3)][bitrate_index]
        rate = _RATES[version][rate_index]
        per_frame = 1152 if version == 1 else 576
        length = (144 if version == 1 else 72) * kbps * 1000 // rate + padding
        if length <= 4:
            pos += 1
            continue
        samples_total += per_frame
        rate_seen = rate
        frames += 1
        pos += length
    if not frames or not rate_seen:
        raise MediaProbeError('El MP3 no tiene tramas válidas.')
    return MediaProbe(round(samples_total / rate_seen, 6))


def probe_image(data: bytes) -> MediaProbe:
    if data[:8] == b'\x89PNG\r\n\x1a\n' and data[12:16] == b'IHDR':
        width, height = struct.unpack('>II', data[16:24])
        return MediaProbe(None, width, height)
    if data[:2] == b'\xff\xd8':
        pos = 2
        while pos + 9 < len(data):
            if data[pos] != 0xFF:
                pos += 1
                continue
            marker = data[pos + 1]
            if marker in (0xC0, 0xC1, 0xC2):
                height, width = struct.unpack('>HH', data[pos + 5:pos + 9])
                return MediaProbe(None, width, height)
            if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                pos += 2
                continue
            pos += 2 + struct.unpack('>H', data[pos + 2:pos + 4])[0]
    raise MediaProbeError('La imagen no es PNG ni JPEG.')


def probe(mime_type: str, data: bytes) -> MediaProbe:
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise MediaProbeError('La pieza está vacía.')
    if mime_type == 'video/mp4':
        return probe_mp4(bytes(data))
    if mime_type == 'audio/mpeg':
        return probe_mp3(bytes(data))
    if mime_type in ('image/png', 'image/jpeg'):
        return probe_image(bytes(data))
    raise MediaProbeError('Ese tipo de pieza no se puede montar.')
