"""tapar(): «***» en lugar de lo que no puede llegar a un recibo ni al log (F2; sale de handler.py en I3b).

Qué tapa:
- siempre, las credenciales del entorno del handler: las AWS_* con alguna de las palabras de CREDENCIAL en el
  nombre y 8 caracteres o más (la clave de acceso, la secreta y la de sesión). Un hijo hostil podría copiarlas en
  su salida si la plataforma niega PR_SET_DUMPABLE, como Lambda, porque entonces lee el environ del padre;
- mientras dura un evento «montaje» (con evento(urls)), además sus URL firmadas: cada URL entera, sin su consulta y
  su consulta; y, de 8 caracteres o más, los valores firmados de FIRMADOS (la firma, la sesión y la credencial),
  tal cual y descodificados (%2F…), y la clave de acceso que lleva la credencial. El padre las tiene en memoria y
  un hijo hostil podría leerlas de ahí.
Primero las más largas. Solo reconoce el valor literal y entero, así que va antes de cualquier recorte: un valor
cortado ya no se reconoce. El hijo puede trocearlo o codificarlo de otra forma (límite aceptado en F2; la defensa
de fondo, que el hijo no pueda leerlas, es de F3). Solo biblioteca estándar.
"""
import contextlib
import os
import urllib.parse

CREDENCIAL, MINIMO, TAPADO = ('KEY', 'SECRET', 'TOKEN'), 8, '***'
FIRMADOS = ('X-Amz-Signature', 'X-Amz-Security-Token', 'X-Amz-Credential')
_DEL_EVENTO = set()


def de_url(url):
    """Lo que se tapa de una URL firmada (de 8 caracteres o más): entera, sin su consulta, su consulta y cada valor
    firmado, tal cual y descodificado, más la clave de acceso de X-Amz-Credential (lo que va antes de la primera /)."""
    base, _, consulta = url.partition('?')
    valores = {url, base, consulta}
    for parte in consulta.split('&'):
        clave, _, crudo = parte.partition('=')
        if urllib.parse.unquote(clave) in FIRMADOS:
            claro = urllib.parse.unquote(crudo)
            valores.update((crudo, claro, urllib.parse.unquote_plus(crudo), claro.partition('/')[0]))
    return {x for x in valores if len(x) >= MINIMO}


@contextlib.contextmanager
def evento(urls):
    """Mientras dura, tapar() tapa también lo de cada URL de urls (las de un evento «montaje»)."""
    nuevos = {x for url in urls if isinstance(url, str) for x in de_url(url)} - _DEL_EVENTO
    _DEL_EVENTO.update(nuevos)
    try:
        yield
    finally:
        _DEL_EVENTO.difference_update(nuevos)


def tapar(dato):
    """dato (un texto, o un dict, lista o tupla con textos, también en las claves) con «***» en lugar de cada valor
    que tapa este módulo, primero los más largos."""
    valores = sorted({v for k, v in os.environ.items() if k.startswith('AWS_') and len(v) >= MINIMO
                      and any(x in k for x in CREDENCIAL)} | _DEL_EVENTO, key=len, reverse=True)

    def cambiar(x):
        if isinstance(x, str):
            for valor in valores:
                x = x.replace(valor, TAPADO)
            return x
        if isinstance(x, dict):
            return {cambiar(k): cambiar(v) for k, v in x.items()}
        if isinstance(x, (list, tuple)):
            return type(x)(cambiar(y) for y in x)
        return x
    return cambiar(dato)
