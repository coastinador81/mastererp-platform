"""El criterio desde el runner (F2, I1a): caso.py lo usa tras bajar el MP4 en el job medida. Solo biblioteca
estándar; corre con el python del venv y nunca entra en la imagen del motor.

- criterio(caso, carpeta): bash medida/herramienta.sh criterio en un subproceso con el entorno mínimo (PATH, HOME,
  LANG, TMPDIR y DOCKER_*; ninguna credencial AWS_*). La herramienta ya está cargada (el paso de las entradas la
  construyó o la sacó de la caché) y corre sin red sobre <carpeta>/final.mp4. Devuelve el veredicto o
  {'error': texto}.
- compacto(v): lo que va al recibo: veredicto, si es puerta, las que fallan, el aviso de entrega (los tags con el
  motor o su versión: D-PROTECCIÓN, para F5/F6; no cambia el veredicto), cada puerta con su estado y lo que midió,
  y los datos sin puerta (en los casos de E2, con su frontera: datos.frontera). De un tag, solo su clave y la regla
  que salta: nunca su valor.
- pistas(texto, nombres, fps): dónde cae cada clip en el .fcproj de FilmCraft (formato filmcraft.project): por
  cada secuencia, sus pistas de vídeo y de audio, y en cada una sus clips (nombre del catálogo, inicio y
  duración en fotogramas y enlace). Es un dato: en A2 dice en qué pista cae el audio enlazado del place en V1.
  Nunca lanza.
- lineas(recibo): las líneas del criterio y de las pistas para GITHUB_STEP_SUMMARY; la frontera de un caso de E2,
  en una línea propia («Frontera») bajo la del veredicto, que no cambia; y debajo, en los casos con el modelo de
  color (Decisión B: R1 y R1n2), la suya: «PARAR antes de B1 (motivo)» o «sigue a B1», los modelos que casan y el
  (ΔU, ΔV) y la dispersión de cada clip (modelo_color.texto). Un dato sin puerta: tampoco cambia el veredicto.
  Desde I1b-2a, en los casos con SEP-1 (casos.SEPARABILIDAD: R2c), la línea «Separabilidad tras FilmCraft» (su
  margen, r, el peor fotograma, el de las fuentes del plan, malEtiquetados, los cortes y la holgura de CI-8:
  separabilidad.texto), y en los que llevan la línea base de AU-8 (B1 y R2, I1b-2b), la suya (texto_au8). SEP-1 es
  una puerta: su estado sale además en su línea, como las demás.
"""
import json
import os
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
if AQUI not in sys.path:  # con -I, medida/ no está en sys.path
    sys.path.insert(0, AQUI)

import modelo_color  # noqa: E402
import separabilidad  # noqa: E402

HERRAMIENTA = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'herramienta.sh')
TICKS = 254_016_000_000
PLAZO = 1800


def entorno():
    return {k: v for k, v in os.environ.items() if k in ('PATH', 'HOME', 'LANG', 'TMPDIR') or k.startswith('DOCKER_')}


def criterio(caso, carpeta, correr=subprocess.run):
    try:
        hecho = correr(['bash', HERRAMIENTA, 'criterio', caso, carpeta], capture_output=True, text=True,
                       timeout=PLAZO, env=entorno())
    except (OSError, subprocess.SubprocessError) as error:
        return {'error': f'{type(error).__name__}: {error}'[:500]}
    try:
        datos = json.loads(hecho.stdout)
    except ValueError:
        datos = None
    if not isinstance(datos, dict) or 'veredicto' not in datos:
        return {'error': f'la herramienta salió con {hecho.returncode}: {(hecho.stderr or "")[-500:]}'}
    return datos


def compacto(v):
    if 'veredicto' not in v:
        return v
    return {'veredicto': v['veredicto'], 'puerta': v.get('puerta'), 'fallan': v.get('fallan'),
            'avisoEntrega': v.get('avisoEntrega') or [], 'herramienta': v.get('herramienta'), 'datos': v.get('datos'),
            'ci': {x['id']: {'estado': x['estado'], 'medido': x.get('medido'),
                             **({'motivo': x['motivo']} if x.get('motivo') else {})} for x in v.get('ci') or []}}


def fotograma(ticks, fps):
    return round(ticks * fps / TICKS) if isinstance(ticks, int) else None


def pistas(texto, nombres=None, fps=24.0):
    try:
        items = json.loads(texto)['project']['items']
        valores = list(items.values())
    except (ValueError, KeyError, TypeError, AttributeError):
        return {'error': 'no es un .fcproj de FilmCraft'}
    salida = []
    for item in valores:
        secuencia = ((item.get('kind') if isinstance(item, dict) else None) or {}).get('Sequence')
        if not isinstance(secuencia, dict):
            continue
        for clase in ('video_tracks', 'audio_tracks'):
            for pista in secuencia.get(clase) or []:
                if not isinstance(pista, dict):
                    continue
                clips = [{'id': c.get('id'), 'nombre': (nombres or {}).get(c.get('name'), c.get('name')),
                          'inicio': fotograma(c.get('start'), fps), 'duracion': fotograma(c.get('duration'), fps),
                          'enlace': c.get('link')} for c in pista.get('items') or [] if isinstance(c, dict)]
                salida.append({'pista': pista.get('name'), 'tipo': pista.get('kind'), 'clips': clips})
    return {'pistas': salida}


def lineas(recibo):
    salida = []
    v = recibo.get('criterio')
    if isinstance(v, dict) and 'veredicto' in v:
        salida.append(f'- Criterio CI-1…CI-13 y audio (herramienta, sin red; {"puerta" if v["puerta"] else "dato"}): '
                      f'**{v["veredicto"]}**' + (f' en {", ".join(v["fallan"])}' if v['fallan'] else ''))
        frontera = (v.get('datos') or {}).get('frontera')
        if frontera:
            salida.append(f'  - Frontera (dato sin puerta; no cambia el veredicto): {frontera}')
        if 'modeloColor' in (v.get('datos') or {}):
            salida.append('  - Modelo de color (Decisión B; dato sin puerta, no cambia el veredicto): '
                          + modelo_color.texto(v['datos']['modeloColor']))
        if 'separabilidad' in (v.get('datos') or {}):  # I1b-2a: SEP-1 y la holgura de CI-8
            salida.append('  - ' + separabilidad.texto(v['datos'], recibo.get('separabilidadFuente')))
        if (v.get('datos') or {}).get('lineaBaseAu8'):  # B1 y R2 (I1b-2b)
            salida.append('  - ' + separabilidad.texto_au8(v['datos']['lineaBaseAu8']))
        if v.get('avisoEntrega'):
            salida.append('  - Aviso de entrega (D-PROTECCIÓN, para F5/F6; no cambia el veredicto): ' + ', '.join(
                f'{x.get("tag")} ({", ".join(x.get("reglas") or [])})' for x in v['avisoEntrega']))
        for ident, x in v['ci'].items():
            medido = json.dumps(x.get('medido'), ensure_ascii=False)
            salida.append(f'  - {ident}: {x["estado"]}{" · " + x["motivo"] if x.get("motivo") else ""} · '
                          f'{medido if len(medido) <= 160 else medido[:157] + "…"}')
        d = v.get('datos') or {}
        salida.append(f'  - Datos sin puerta: perfil {d.get("perfil")}, level {d.get("level")}, GOP {d.get("gop")}, '
                      f'B-frames {d.get("bFrames")}, bitrate {d.get("bitrate")}, {d.get("pixFmt")}, color '
                      f'{d.get("color")}, SAR {d.get("sar")}, moov {d.get("moov")}, claves del udta {d.get("udta")}, '
                      f'cola del AAC {d.get("colaAac")} s, deriva A/V {d.get("derivaAV")}, orden del vídeo '
                      f'{d.get("ordenVideo")}')
    elif isinstance(v, dict):
        salida.append(f'- Criterio: no corrió ({v.get("error")})')
    p = recibo.get('pistas')
    if isinstance(p, dict):
        if p.get('pistas') is not None:
            texto = '; '.join(f'{x["pista"]}: ' + (', '.join(
                f'{c["nombre"]} ({c["inicio"]}+{c["duracion"]}{", enlace " + str(c["enlace"]) if c["enlace"] is not None else ""})'
                for c in x['clips']) or 'vacía') for x in p['pistas'])
            salida.append(f'- Pistas del .fcproj (dato): {texto or "ninguna"}')
        else:
            salida.append(f'- Pistas del .fcproj (dato): {p.get("error")}')
    return salida
