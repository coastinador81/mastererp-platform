"""Lectura estricta de cajas MP4 (ISO BMFF): duración y geometría del vídeo, sin interpretar muestras.

Separado de creative_video_contracts (límite de 500 líneas, D3); allí se reexporta.
"""
from __future__ import annotations


def _boxes(data: bytes, start: int, end: int):
    """Lee cajas ISO BMFF con límites estrictos; no interpreta muestras del vídeo."""
    offset = start
    while offset < end:
        if end - offset < 8:
            raise ValueError('Caja MP4 incompleta.')
        size = int.from_bytes(data[offset:offset + 4], 'big')
        kind = data[offset + 4:offset + 8]
        header = 8
        if size == 1:
            if end - offset < 16:
                raise ValueError('Caja MP4 extendida incompleta.')
            size = int.from_bytes(data[offset + 8:offset + 16], 'big')
            header = 16
        elif size == 0:
            size = end - offset
        if size < header or size > end - offset:
            raise ValueError('Tamaño de caja MP4 no válido.')
        yield kind, offset + header, offset + size
        offset += size


def mp4_duration_seconds(data: bytes) -> float:
    """Mide duración del movie header; rechaza MP4 sin duración determinable."""
    if not isinstance(data, bytes) or len(data) < 24:
        raise ValueError('MP4 incompleto.')
    top = list(_boxes(data, 0, len(data)))
    if not top or top[0][0] != b'ftyp':
        raise ValueError('Falta la cabecera MP4.')
    moovs = [box for box in top if box[0] == b'moov']
    if len(moovs) != 1:
        raise ValueError('MP4 sin índice único de duración.')
    _, start, end = moovs[0]
    headers = [box for box in _boxes(data, start, end) if box[0] == b'mvhd']
    if len(headers) != 1:
        raise ValueError('MP4 sin cabecera de duración.')
    _, start, end = headers[0]
    version = data[start]
    if version == 0:
        timescale_at, duration_at, duration_bytes = start + 12, start + 16, 4
    elif version == 1:
        timescale_at, duration_at, duration_bytes = start + 20, start + 24, 8
    else:
        raise ValueError('Versión de duración MP4 no admitida.')
    if duration_at + duration_bytes > end:
        raise ValueError('Cabecera de duración MP4 incompleta.')
    timescale = int.from_bytes(data[timescale_at:timescale_at + 4], 'big')
    duration = int.from_bytes(data[duration_at:duration_at + duration_bytes], 'big')
    if timescale <= 0 or duration <= 0:
        raise ValueError('Duración MP4 indeterminada.')
    return duration / timescale


def mp4_video_geometry(data: bytes) -> tuple[int, int, float]:
    """Lee tamaño y cadencia de la pista de vídeo desde cajas ISO BMFF."""
    if not isinstance(data, bytes) or len(data) < 24:
        raise ValueError('MP4 incompleto.')
    top = list(_boxes(data, 0, len(data)))
    moovs = [box for box in top if box[0] == b'moov']
    if len(moovs) != 1:
        raise ValueError('MP4 sin índice único de vídeo.')
    _, moov_start, moov_end = moovs[0]
    video_tracks = []
    for kind, track_start, track_end in _boxes(data, moov_start, moov_end):
        if kind != b'trak':
            continue
        track_boxes = list(_boxes(data, track_start, track_end))
        tkhd = [box for box in track_boxes if box[0] == b'tkhd']
        mdia = [box for box in track_boxes if box[0] == b'mdia']
        if len(tkhd) != 1 or len(mdia) != 1:
            continue
        _, mdia_start, mdia_end = mdia[0]
        media_boxes = list(_boxes(data, mdia_start, mdia_end))
        handlers = [box for box in media_boxes if box[0] == b'hdlr']
        if len(handlers) != 1:
            continue
        _, handler_start, handler_end = handlers[0]
        if handler_start + 12 > handler_end or data[handler_start + 8:handler_start + 12] != b'vide':
            continue
        _, tkhd_start, tkhd_end = tkhd[0]
        if tkhd_end - tkhd_start < 8:
            raise ValueError('Cabecera de geometría MP4 incompleta.')
        width_fixed = int.from_bytes(data[tkhd_end - 8:tkhd_end - 4], 'big')
        height_fixed = int.from_bytes(data[tkhd_end - 4:tkhd_end], 'big')
        if width_fixed & 0xffff or height_fixed & 0xffff:
            raise ValueError('Geometría MP4 fraccionaria no admitida.')
        width, height = width_fixed >> 16, height_fixed >> 16
        if not 1 <= width <= 16384 or not 1 <= height <= 16384:
            raise ValueError('Geometría MP4 fuera de límites.')
        mdhd = [box for box in media_boxes if box[0] == b'mdhd']
        minf = [box for box in media_boxes if box[0] == b'minf']
        if len(mdhd) != 1 or len(minf) != 1:
            raise ValueError('Pista de vídeo MP4 incompleta.')
        _, mdhd_start, mdhd_end = mdhd[0]
        version = data[mdhd_start] if mdhd_start < mdhd_end else -1
        timescale_at = mdhd_start + (12 if version == 0 else 20 if version == 1 else -1)
        if timescale_at < mdhd_start or timescale_at + 4 > mdhd_end:
            raise ValueError('Escala temporal MP4 no admitida.')
        timescale = int.from_bytes(data[timescale_at:timescale_at + 4], 'big')
        _, minf_start, minf_end = minf[0]
        stbl = [box for box in _boxes(data, minf_start, minf_end) if box[0] == b'stbl']
        if len(stbl) != 1:
            raise ValueError('Tabla de muestras MP4 ausente.')
        _, stbl_start, stbl_end = stbl[0]
        stts = [box for box in _boxes(data, stbl_start, stbl_end) if box[0] == b'stts']
        if len(stts) != 1:
            raise ValueError('Cadencia MP4 ausente.')
        _, stts_start, stts_end = stts[0]
        if stts_start + 8 > stts_end:
            raise ValueError('Cadencia MP4 incompleta.')
        entry_count = int.from_bytes(data[stts_start + 4:stts_start + 8], 'big')
        if entry_count <= 0 or stts_start + 8 + entry_count * 8 > stts_end:
            raise ValueError('Cadencia MP4 no válida.')
        samples = ticks = 0
        for offset in range(stts_start + 8, stts_start + 8 + entry_count * 8, 8):
            count = int.from_bytes(data[offset:offset + 4], 'big')
            delta = int.from_bytes(data[offset + 4:offset + 8], 'big')
            if count <= 0 or delta <= 0:
                raise ValueError('Muestra temporal MP4 no válida.')
            samples += count
            ticks += count * delta
        if timescale <= 0 or samples <= 0 or ticks <= 0:
            raise ValueError('Cadencia MP4 indeterminada.')
        frame_rate = samples * timescale / ticks
        if not 0.1 <= frame_rate <= 240:
            raise ValueError('Cadencia MP4 fuera de límites.')
        video_tracks.append((width, height, frame_rate))
    if len(video_tracks) != 1:
        raise ValueError('MP4 sin una pista de vídeo única.')
    return video_tracks[0]
