"""Comprobación de un MP4 sin ffprobe (F2, paso 8): lee sus cajas con Python, solo biblioteca estándar.

La imagen del motor no lleva ffmpeg ni ffprobe (FilmCraft no los usa), así que el humo mira su MP4 así:
- las cajas de primer nivel se leen por su cabecera, con seek: solo moov pasa a memoria (hasta 64 MB);
- la primera pista de vídeo (hdlr «vide»): el códec de su stsd (avc1), el ancho y el alto de esa entrada,
  las muestras (stsz, cotejadas con stts), la duración (mdhd) y los fotogramas por segundo (stts);
- que esas muestras existen: la pista de vídeo tiene stco o co64, sus muestras suman más de 0 bytes (stsz),
  cada trozo (stco o co64, con stsc y stsz) cae dentro de un mdat de primer nivel y el total no pasa de los
  bytes de los mdat;
- la primera de audio (hdlr «soun»), solo como dato: códec, hercios, canales y duración.
No decodifica nada: que las muestras se decodifiquen lo mira el criterio del paso 9 en el runner. Un MP4
fragmentado (moof) no se cuenta y se dice como fallo. Así escribe FilmCraft 0.9.0 en Linux (ART-02,
linux-probe/…/montage.mp4): ftyp, mdat y moov al final; vídeo avc1 con timescale = fps y delta 1, en trozos de
stco con varias entradas de stsc e intercalados con los del audio mp4a.
Uso, también en el runner: python3 -I mp4_check.py <fichero.mp4> [ancho alto fps muestras]
Imprime un JSON y sale con 0 si todo casa, 1 si no y 2 si los argumentos no valen.
"""
import json
import os
import struct
import sys

CONTENEDORES = (b'mdia', b'minf', b'stbl')
MOOV_MAXIMO = 64 << 20
MUESTRAS_MAXIMAS = 1 << 22  # un stsz roto no puede pedir una lista enorme


def cajas(leer, inicio, fin):
    """[(tipo, inicio del contenido, fin)] de las cajas entre inicio y fin; leer(posición, bytes)."""
    lista, pos = [], inicio
    while pos < fin:
        cabecera = leer(pos, min(16, fin - pos))
        if len(cabecera) < 8:
            raise ValueError(f'{fin - pos} bytes sueltos al final de una caja')
        tam, tipo = struct.unpack('>I4s', cabecera[:8])
        largo = 8
        if tam == 1:
            if len(cabecera) < 16:
                raise ValueError(f'la caja {tipo!r} no tiene su tamaño de 64 bits')
            tam, largo = struct.unpack('>Q', cabecera[8:16])[0], 16
        elif tam == 0:
            tam = fin - pos
        if tam < largo or pos + tam > fin:
            raise ValueError(f'la caja {tipo!r} de {tam} bytes se sale de su sitio')
        lista.append((tipo, pos + largo, pos + tam))
        pos += tam
    return lista


def contenido(datos, inicio, fin, ruta):
    """Bytes de la primera caja que sigue la ruta (tipos anidados) dentro de datos[inicio:fin], o None."""
    for tipo, a, b in cajas(lambda pos, n: datos[pos:pos + n], inicio, fin):
        if tipo == ruta[0]:
            return datos[a:b] if len(ruta) == 1 else contenido(datos, a, b, ruta[1:])
    return None


def tamanos(stsz):
    """Bytes de cada muestra según stsz (un tamaño fijo para todas o uno por muestra)."""
    fijo, n = struct.unpack_from('>II', stsz, 4)
    if n > MUESTRAS_MAXIMAS:
        raise ValueError(f'stsz dice {n} muestras (más de {MUESTRAS_MAXIMAS})')
    return [fijo] * n if fijo else list(struct.unpack_from(f'>{n}I', stsz, 12))


def trozos(stsc, tabla, ancho, medidas):
    """[(posición, bytes)] de cada trozo: posiciones de stco (ancho 4) o co64 (8), muestras por trozo de stsc y
    sus bytes según medidas (stsz). ValueError si no reparten justo las muestras de stsz."""
    n = struct.unpack_from('>I', tabla, 4)[0]
    posiciones = struct.unpack_from(f'>{n}{"I" if ancho == 4 else "Q"}', tabla, 8)
    entradas = [struct.unpack_from('>II', stsc, 8 + 12 * i) for i in range(struct.unpack_from('>I', stsc, 4)[0])]
    lista, muestra, actual = [], 0, -1
    for numero, posicion in enumerate(posiciones, 1):
        while actual + 1 < len(entradas) and entradas[actual + 1][0] <= numero:
            actual += 1
        por_trozo = entradas[actual][1] if actual >= 0 else 0
        lista.append((posicion, sum(medidas[muestra:muestra + por_trozo])))
        muestra += por_trozo
    if muestra != len(medidas):
        raise ValueError(f'stsc y stco reparten {muestra} muestras y stsz tiene {len(medidas)}')
    return lista


def pista(moov, a, b):
    """(datos, trozos) de una caja trak: tipo (hdlr), códec, tamaño o audio, muestras, timescale, segundos, fps
    y bytes de las muestras; trozos [(posición, bytes)] o None si no tiene stco ni co64."""
    mdia = [b'mdia']
    hdlr, mdhd = contenido(moov, a, b, mdia + [b'hdlr']), contenido(moov, a, b, mdia + [b'mdhd'])
    stbl = [*CONTENEDORES]
    stsd, stts = contenido(moov, a, b, stbl + [b'stsd']), contenido(moov, a, b, stbl + [b'stts'])
    stsz, stsc = contenido(moov, a, b, stbl + [b'stsz']), contenido(moov, a, b, stbl + [b'stsc'])
    stco, co64 = contenido(moov, a, b, stbl + [b'stco']), contenido(moov, a, b, stbl + [b'co64'])
    if hdlr is None or mdhd is None or stsd is None or stts is None:
        raise ValueError('una pista sin hdlr, mdhd, stsd o stts')
    escala, duracion = struct.unpack_from('>IQ' if mdhd[0] == 1 else '>II', mdhd, 20 if mdhd[0] == 1 else 12)
    tam, codec = struct.unpack_from('>I4s', stsd, 8)
    entrada = stsd[16:8 + tam]
    pares = [struct.unpack_from('>II', stts, 8 + 8 * i) for i in range(struct.unpack_from('>I', stts, 4)[0])]
    muestras = sum(n for n, _ in pares)
    medidas = tamanos(stsz) if stsz is not None else None
    datos = {'tipo': hdlr[8:12].decode('latin-1'), 'codec': codec.decode('latin-1'), 'timescale': escala,
             'segundos': round(duracion / escala, 6) if escala else None, 'muestras': muestras,
             'bytesMuestras': sum(medidas) if medidas is not None else None}
    if medidas is not None and len(medidas) != muestras:
        raise ValueError(f'stsz y stts no cuentan las mismas muestras en la pista {datos["tipo"]}')
    lista = None
    if stco is not None or co64 is not None:
        if stsc is None or medidas is None:
            raise ValueError(f'la pista {datos["tipo"]} tiene stco o co64 sin stsc o sin stsz')
        lista = trozos(stsc, stco if stco is not None else co64, 4 if stco is not None else 8, medidas)
    datos['trozos'] = None if lista is None else len(lista)
    if datos['tipo'] == 'vide':
        datos['ancho'], datos['alto'] = struct.unpack_from('>HH', entrada, 24)
        if len(pares) == 1 and pares[0][1]:
            datos['fps'] = round(escala / pares[0][1], 6)
        elif muestras and duracion:
            datos['fps'] = round(muestras * escala / duracion, 6)
    elif datos['tipo'] == 'soun':
        datos['canales'] = struct.unpack_from('>H', entrada, 16)[0]
        datos['hz'] = struct.unpack_from('>I', entrada, 24)[0] >> 16
    return datos, lista


def leer_mp4(ruta):
    """(tipos de primer nivel, [(datos, trozos)] de cada pista, [(inicio, fin)] del contenido de cada mdat de primer
    nivel) del fichero; ValueError o struct.error si su estructura no vale."""
    with open(ruta, 'rb') as fichero:
        total = os.fstat(fichero.fileno()).st_size

        def leer(pos, n):
            fichero.seek(pos)
            return fichero.read(n)
        nivel = cajas(leer, 0, total)
        tipos = [tipo.decode('latin-1') for tipo, _, _ in nivel]
        mdat = [(a, b) for tipo, a, b in nivel if tipo == b'mdat']
        moov = next(((a, b) for tipo, a, b in nivel if tipo == b'moov'), None)
        if moov is None or moov[1] - moov[0] > MOOV_MAXIMO:
            return tipos, [], mdat
        datos = leer(moov[0], moov[1] - moov[0])
    trak = [(a, b) for tipo, a, b in cajas(lambda pos, n: datos[pos:pos + n], 0, len(datos)) if tipo == b'trak']
    return tipos, [pista(datos, a, b) for a, b in trak], mdat


def comprobar(ruta, ancho=1280, alto=720, fps=24, muestras=96, tolerancia=1):
    """Recibo de mp4_check: ok, fallos, bytes, cajas de primer nivel, bytes de los mdat y los datos de vídeo y de
    audio."""
    recibo = {'ok': False, 'fallos': [], 'bytes': None, 'cajas': [], 'mdatBytes': None, 'video': None, 'audio': None}
    try:
        recibo['bytes'] = os.path.getsize(ruta)
        recibo['cajas'], pistas, mdat = leer_mp4(ruta)
    except (OSError, ValueError, struct.error) as error:
        recibo['fallos'].append(f'no se puede leer el MP4: {type(error).__name__}: {error}'[:300])
        return recibo
    recibo['mdatBytes'] = sum(b - a for a, b in mdat)
    recibo['video'], lista = next(((p, t) for p, t in pistas if p['tipo'] == 'vide'), (None, None))
    recibo['audio'] = next((p for p, _ in pistas if p['tipo'] == 'soun'), None)
    v, segundos = recibo['video'] or {}, muestras / fps
    fuera = [x for x in lista or [] if not any(a <= x[0] and x[0] + x[1] <= b for a, b in mdat)]
    faltan = [x for x in ('ftyp', 'moov', 'mdat') if x not in recibo['cajas']]
    fallos = [texto for texto, mal in (
        ('faltan las cajas ' + ', '.join(faltan), faltan),
        ('MP4 fragmentado (moof): sus muestras no se cuentan', 'moof' in recibo['cajas']),
        ('no tiene pista de vídeo', not v),
        ('la pista de vídeo no tiene stco ni co64: no se sabe dónde están sus muestras', v and lista is None),
        (f'las muestras de vídeo suman {v.get("bytesMuestras")} bytes (stsz)', v and not v.get('bytesMuestras')),
        (f'{len(fuera)} de {len(lista or [])} trozos de vídeo caen fuera de los mdat de primer nivel', v and fuera),
        (f'las muestras de vídeo suman {v.get("bytesMuestras")} bytes y los mdat solo {recibo["mdatBytes"]}',
         v and (v.get('bytesMuestras') or 0) > recibo['mdatBytes']),
        (f'el vídeo es {v.get("codec")} y se espera avc1', v and v.get('codec') != 'avc1'),
        (f'el vídeo es de {v.get("ancho")}×{v.get("alto")} y se espera {ancho}×{alto}',
         v and (v.get('ancho'), v.get('alto')) != (ancho, alto)),
        (f'el vídeo tiene {v.get("muestras")} muestras y se esperan {muestras}±{tolerancia}',
         v and abs(v.get('muestras', 0) - muestras) > tolerancia),
        (f'el vídeo dura {v.get("segundos")} s y se esperan {segundos:g} s ±{tolerancia} fotograma',
         v and abs((v.get('segundos') or 0) - segundos) > tolerancia / fps + 1e-6),
        (f'el vídeo va a {v.get("fps")} fps y se esperan {fps}', v and abs((v.get('fps') or 0) - fps) > 0.01),
    ) if mal]
    recibo['fallos'], recibo['ok'] = fallos, not fallos
    return recibo


def main(argv):
    if len(argv) not in (2, 6) or (len(argv) == 6 and not all(x.isdigit() for x in argv[2:])):
        print('uso: python3 -I mp4_check.py <fichero.mp4> [ancho alto fps muestras]', file=sys.stderr)
        return 2
    recibo = comprobar(argv[1], *map(int, argv[2:]))
    print(json.dumps(recibo, ensure_ascii=False, indent=2))
    return 0 if recibo['ok'] else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv))
