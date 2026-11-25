"""MP4 sintético para las pruebas, sin ffmpeg: la estructura que exporta FilmCraft 0.9.0 en Linux.

ftyp, free, mdat y moov al final, con mvhd, una trak de vídeo avc1 (timescale = fps y delta 1) y otra de audio
mp4a a 48 kHz, como art02-validation-20261018/linux-probe/…/montage.mp4. El mdat lleva de verdad los bytes de
las muestras (primero el vídeo, luego el audio) y cada pista los encuentra con stsc (trozos de 24 o 32 muestras)
y stco o co64. Lo usan test_mp4.py y, metido en su código, el filmcraft-cli simulado (filmcraft_falso.py) al
exportar. Solo biblioteca estándar.
"""
import struct

POR_TROZO_VIDEO, POR_TROZO_AUDIO, BYTES_AUDIO = 24, 32, 10


def caja(tipo, contenido):
    return struct.pack('>I4s', 8 + len(contenido), tipo) + contenido


def completa(tipo, contenido, version=0, banderas=0):
    return caja(tipo, struct.pack('>I', (version << 24) | banderas) + contenido)


def avc1(codec, ancho, alto):
    return caja(codec, bytes(6) + struct.pack('>H', 1) + bytes(16) + struct.pack('>HHII', ancho, alto, 0x480000,
                0x480000) + bytes(4) + struct.pack('>H', 1) + bytes(32) + struct.pack('>Hh', 0x18, -1)
                + caja(b'avcC', b'\x01\x64\x00\x29\xff\xe1'))


def mp4a(canales=2, hz=48000):
    return caja(b'mp4a', bytes(6) + struct.pack('>H', 1) + bytes(8) + struct.pack('>HHHHI', canales, 16, 0, 0,
                hz << 16) + caja(b'esds', bytes(4)))


def tablas(muestras, tam, por_trozo, inicio, tabla):
    """stsz, stsc y stco o co64 (o nada si tabla es None) de muestras de tam bytes seguidas desde inicio."""
    llenos, resto = divmod(muestras, por_trozo)
    entradas = ([(1, por_trozo, 1)] if llenos else []) + ([(llenos + 1, resto, 1)] if resto else [])
    posiciones = [inicio + i * por_trozo * tam for i in range(llenos + bool(resto))]
    stsz = completa(b'stsz', struct.pack('>II', 0, muestras) + struct.pack(f'>{muestras}I', *[tam] * muestras))
    stsc = completa(b'stsc', struct.pack('>I', len(entradas)) + b''.join(struct.pack('>3I', *x) for x in entradas))
    formato = 'I' if tabla == b'stco' else 'Q'
    trozos = completa(tabla, struct.pack(f'>I{len(posiciones)}{formato}', len(posiciones), *posiciones)) if tabla else b''
    return stsz + stsc + trozos


def trak(numero, tipo, escala, muestras, delta, entrada, tablas_muestras, ancho=0, alto=0, version=0):
    duracion = muestras * delta
    tkhd = completa(b'tkhd', struct.pack('>5I', 0, 0, numero, 0, duracion) + bytes(16)
                    + struct.pack('>9I', 0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)
                    + struct.pack('>II', ancho << 16, alto << 16), banderas=3)
    tiempos = struct.pack('>QQIQ', 0, 0, escala, duracion) if version else struct.pack('>4I', 0, 0, escala, duracion)
    mdhd = completa(b'mdhd', tiempos + struct.pack('>HH', 0x55C4, 0), version=version)
    hdlr = completa(b'hdlr', struct.pack('>I4s', 0, tipo) + bytes(12) + b'Handler\x00')
    stbl = caja(b'stbl', completa(b'stsd', struct.pack('>I', 1) + entrada)
                + completa(b'stts', struct.pack('>3I', 1, muestras, delta)) + tablas_muestras)
    return caja(b'trak', tkhd + caja(b'mdia', mdhd + hdlr + caja(b'minf', stbl)))


def construir(ancho=1280, alto=720, fps=24, muestras=96, codec=b'avc1', audio=True, fragmentado=False, version=0,
              tam=100, tabla=b'stco', mdat=None):
    """Bytes de un MP4 con un vídeo de esas características (muestras de tam bytes) y, si audio, el AAC a 48 kHz que
    dura el vídeo. fps: un entero (timescale = fps y delta 1) o (num, den), como 30000/1001 (timescale num y delta
    den). tabla: b'stco', b'co64' o None (sin tabla de trozos); mdat: otro contenido para el mdat (las tablas
    siguen apuntando donde irían las muestras)."""
    escala, delta = fps if isinstance(fps, tuple) else (fps, 1)
    ftyp = caja(b'ftyp', b'isom' + struct.pack('>I', 0x200) + b'isomiso2avc1mp41mp42')
    inicio = len(ftyp) + 8 + 8  # tras ftyp, free (vacía) y la cabecera del mdat
    pistas = trak(1, b'vide', escala, muestras, delta, avc1(codec, ancho, alto),
                  tablas(muestras, tam, POR_TROZO_VIDEO, inicio, tabla), ancho, alto, version)
    sonido = muestras * delta * 48000 // escala // 1024 + 1 if audio else 0
    if audio:
        pistas += trak(2, b'soun', 48000, sonido, 1024, mp4a(),
                       tablas(sonido, BYTES_AUDIO, POR_TROZO_AUDIO, inicio + muestras * tam, b'stco'))
    contenido = bytes([0x65]) * (muestras * tam) + bytes([0x21]) * (sonido * BYTES_AUDIO) if mdat is None else mdat
    mvhd = completa(b'mvhd', struct.pack('>4I', 0, 0, 1000, muestras * delta * 1000 // escala) + bytes(80))
    moov = caja(b'moov', mvhd + pistas + (caja(b'mvex', b'') if fragmentado else b''))
    fragmento = caja(b'moof', caja(b'mfhd', bytes(8))) + caja(b'mdat', bytes(16)) if fragmentado else b''
    return ftyp + caja(b'free', b'') + caja(b'mdat', contenido) + moov + fragmento
