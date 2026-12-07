"""Modelo de color de FilmCraft (F2, I1b-1a, Decisión B): el (ΔU, ΔV) FIRMADO de cada clip y con qué modelo casa.
Solo biblioteca estándar y funciones puras: criterio.py (medir_video) le da los mismos cuadros, etiquetas y centroides
de las fuentes que a tinte(), y solo en los casos con prerregistro (casos.MODELO_COLOR: R1 y R1n2).

Visto con condiciones de revision-videos (F2-e2-i1b-revision-videos.json: delta_uv_modelo_color_e2a; enclava con
e14_separabilidad_filmcraft C6): un DATO SIN PUERTA con regla de PARADA antes de B1, prerregistrado antes de correr
(en git, casos.py, y en el recibo provisional, E8):
- convenio: (ΔU, ΔV) = el centroide (U, V) de los fotogramas de la salida etiquetados con el clip menos el de su
  fuente (el desplazamientoMedio del verificador de E14: modelado − fuente);
- un modelo CASA si los 3 clips quedan a la tolerancia (2,5: distancia euclídea en U y V) o menos de SU predicción
  (regla conjuntiva: una transformada de color es uniforme). A 2,5 justos casa y por encima no: se compara en crudo,
  quitando solo el ruido de la coma flotante (RUIDO: math.dist da 2,5000000000000004 en un 2,5 justo);
- PARADA: pararAntesDeB1 si casa el modelo que para (paraCon: BT.601, «casa con BT.601») o si no casa ninguno («no
  casa con ninguno»); los dos BT.709 pueden casar a la vez, y eso no para.
Por clip: su (ΔU, ΔV), los fotogramas etiquetados (n) y la dispersión, el suelo de ruido que pidió revision-videos: el
rms y el máximo de la distancia de cada fotograma etiquetado al centroide de la SALIDA de ese clip. Un clip sin
fotogramas etiquetados da Δ None: ningún modelo casa y se para. El dato va redondeado (DECIMALES, como desvioCroma), y
el módulo de su Δ es el desvioCroma del clip. No cambia ningún veredicto ni ninguna puerta.
"""
import math

DECIMALES = 2  # el dato, como desvioCroma
RUIDO = 9  # decimales que se quedan de una distancia al compararla: solo quita el ruido de la coma flotante


def dentro(distancia, tolerancia):
    """¿A la tolerancia o menos? En crudo, nunca con el dato redondeado: a 2,5 justos casa (también si math.dist da
    2,5000000000000004) y a 2,504, no."""
    return distancia is not None and round(distancia, RUIDO) <= tolerancia


def clip(cuadros, etiquetas, k, fuente):
    """(Δ en crudo o None, el dato del clip k): Δ = el centroide de sus fotogramas etiquetados (la salida) menos fuente
    (el centroide de su fuente); el dato lleva Δ, n y la dispersión frente al centroide de la salida, redondeados."""
    puntos = [(c['UAVG'], c['VAVG']) for c, x in zip(cuadros, etiquetas) if x == k]
    if not puntos:
        return None, {'delta': None, 'n': 0, 'dispersion': None}
    salida = (sum(u for u, _ in puntos) / len(puntos), sum(v for _, v in puntos) / len(puntos))
    delta = (salida[0] - fuente[0], salida[1] - fuente[1])
    distancias = [math.dist(p, salida) for p in puntos]
    rms = math.sqrt(sum(d * d for d in distancias) / len(distancias))
    return delta, {'delta': [round(x, DECIMALES) for x in delta], 'n': len(puntos),
                   'dispersion': {'rms': round(rms, DECIMALES), 'max': round(max(distancias), DECIMALES)}}


def casar(deltas, prerregistro):
    """De los Δ en crudo de cada clip (en su orden; None si no tiene fotogramas etiquetados): por modelo, la distancia
    de cada clip a SU predicción (redondeada en el dato, en crudo al comparar) y si casa (los 3, a la tolerancia o
    menos); casan: los que casan; pararAntesDeB1 y su motivo («casa con BT.601», «no casa con ninguno» o '')."""
    tolerancia, modelos = prerregistro['tolerancia'], {}
    for nombre, predichos in prerregistro['modelos'].items():
        distancias = [None if d is None else math.dist(d, p) for d, p in zip(deltas, predichos)]
        modelos[nombre] = {'distancias': [None if x is None else round(x, DECIMALES) for x in distancias],
                           'casa': len(deltas) == len(predichos) and all(dentro(x, tolerancia) for x in distancias)}
    casan = [nombre for nombre, x in modelos.items() if x['casa']]
    para = prerregistro['paraCon']
    motivo = f'casa con {para}' if para in casan else '' if casan else 'no casa con ninguno'
    return {'modelos': modelos, 'casan': casan, 'pararAntesDeB1': bool(motivo), 'motivo': motivo}


def medir(cuadros, etiquetas, centroides, prerregistro):
    """(los Δ en crudo de cada clip, el dato): {'clips': [{'delta', 'n', 'dispersion'}], 'tolerancia', 'modelos',
    'casan', 'pararAntesDeB1', 'motivo'}, con los clips en el orden de centroides (el de las fuentes)."""
    crudos, clips = [], []
    for k, fuente in enumerate(centroides):
        delta, dato = clip(cuadros, etiquetas, k, fuente)
        crudos.append(delta)
        clips.append(dato)
    return crudos, {'clips': clips, 'tolerancia': prerregistro['tolerancia'], **casar(crudos, prerregistro)}


def texto(dato):
    """El dato a la vista (el resumen del caso y el informe de la autoprueba de E2): «**PARAR antes de B1** (motivo)»
    o «**sigue a B1**», los modelos que casan y, de cada clip, su (ΔU, ΔV) y su dispersión rms/máx, con n."""
    if not isinstance(dato, dict):
        return 'sin medir: **PARAR antes de B1** (sin el dato no se decide)'
    decision = f'**PARAR antes de B1** ({dato["motivo"]})' if dato['pararAntesDeB1'] else '**sigue a B1**'
    clips = [f'clip{k} sin fotogramas etiquetados' if c['delta'] is None else
             f'clip{k} ({c["delta"][0]:+.2f}, {c["delta"][1]:+.2f}) {c["dispersion"]["rms"]:.2f}/'
             f'{c["dispersion"]["max"]:.2f} (n {c["n"]})' for k, c in enumerate(dato['clips'], 1)]
    return (f'{decision}; casan: {", ".join(dato["casan"]) or "ninguno"}; (ΔU, ΔV) y dispersión rms/máx de cada '
            f'clip: {"; ".join(clips)}')
