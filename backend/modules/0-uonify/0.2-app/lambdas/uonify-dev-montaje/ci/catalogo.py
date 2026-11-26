"""Resumen del catálogo de FilmCraft que deja ci/catalogo.sh en la ficha (job imagen; F2, I1a). Solo biblioteca
estándar, con el python3 del runner (-I).

Lee <carpeta>/{comandos,formatos,presets,exportMedia,colaExport,mcp}.json con su .codigo y escribe catalogo.json:
cuántos comandos hay; los que parecen unir clips (concat, join, merge, append, stitch, splice) o copiar sin
recodificar (smart render, passthrough, remux, stream copy), buscados en el id, la etiqueta y los parámetros; los
formatos de exportación (id y si está disponible); los presets (nombre, categoría y formato); los parámetros de
file.exportMedia y de export.queue.add; y las herramientas MCP de tools/list. Imprime el resumen en Markdown para
GITHUB_STEP_SUMMARY. Es un dato: sale con 0 aunque falte algo (lo dice) y con 2 si los argumentos no valen.
Uso: python3 -I catalogo.py <carpeta>
"""
import json
import os
import re
import sys

UNION = re.compile(r'concat|join|merge|append|stitch|splice', re.I)
COPIA = re.compile(r'smart.?render|passthrough|pass-through|remux|stream.?copy|no.?re-?encod|without.?re-?encod'
                   r'|copy.?codec|direct.?copy', re.I)


def leer(carpeta, nombre):
    """(datos, código, error): el JSON de <nombre>.json (o None), su código y el principio de su .err."""
    def texto(extension):
        try:
            with open(os.path.join(carpeta, nombre + extension), encoding='utf-8', errors='replace') as fichero:
                return fichero.read()
        except OSError:
            return ''
    try:
        datos = json.loads(texto('.json'))
    except ValueError:
        datos = None
    codigo = texto('.codigo').strip()
    return datos, (int(codigo) if codigo.lstrip('-').isdigit() else None), texto('.err').strip()[:300]


def respuestas(texto):
    """{id: result} de las líneas JSON-RPC de la salida de filmcraft-cli mcp."""
    salida = {}
    for linea in texto.splitlines():
        try:
            mensaje = json.loads(linea)
        except ValueError:
            continue
        if isinstance(mensaje, dict) and 'id' in mensaje and isinstance(mensaje.get('result'), dict):
            salida[mensaje['id']] = mensaje['result']
    return salida


def resumir(carpeta):
    comandos, codigo, error = leer(carpeta, 'comandos')
    lista = comandos if isinstance(comandos, list) else (comandos or {}).get('commands') if isinstance(comandos, dict) \
        else None
    lista = [x for x in lista or [] if isinstance(x, dict)]

    def buscar(patron):
        return [{'id': x.get('id'), 'label': x.get('label'), 'params': x.get('params')} for x in lista
                if patron.search(' '.join(str(x.get(k) or '') for k in ('id', 'label', 'params')))]
    formatos, codigo_f, error_f = leer(carpeta, 'formatos')
    presets, codigo_p, error_p = leer(carpeta, 'presets')
    exportar, _, error_e = leer(carpeta, 'exportMedia')
    cola, _, error_c = leer(carpeta, 'colaExport')
    try:
        with open(os.path.join(carpeta, 'mcp.json'), encoding='utf-8', errors='replace') as fichero:
            mcp = respuestas(fichero.read())
    except OSError:
        mcp = {}
    herramientas = [x.get('name') for x in (mcp.get(2) or {}).get('tools') or [] if isinstance(x, dict)]
    return {
        'comandos': {'n': len(lista), 'codigo': codigo, 'error': error if not lista else '',
                     'union': buscar(UNION), 'copiaSinRecodificar': buscar(COPIA),
                     'exportar': sorted(x.get('id') for x in lista if str(x.get('id', '')).startswith(('export.',
                                                                                                        'file.export')))},
        'formatos': {'codigo': codigo_f, 'error': error_f if formatos is None else '',
                     'lista': [{k: x.get(k) for k in ('id', 'label', 'extension', 'video', 'audio', 'available')}
                               for x in formatos or [] if isinstance(x, dict)]},
        'presets': {'codigo': codigo_p, 'error': error_p if presets is None else '',
                    'lista': [{k: x.get(k) for k in ('name', 'category', 'format')} for x in presets or []
                              if isinstance(x, dict)]},
        'exportMedia': exportar if exportar is not None else {'error': error_e},
        'colaExport': cola if cola is not None else {'error': error_c},
        'mcp': {'servidor': (mcp.get(1) or {}).get('serverInfo'), 'herramientas': herramientas},
    }


def markdown(r):
    c, f, p = r['comandos'], r['formatos'], r['presets']
    union = ', '.join(x['id'] for x in c['union']) or 'ninguno'
    copia = ', '.join(x['id'] for x in c['copiaSinRecodificar']) or 'ninguno'
    lineas = ['### Catálogo de FilmCraft (sin red, 0 USD; dato de la ficha)', '',
              f'- Comandos: {c["n"]} (código {c["codigo"]}{"; " + c["error"] if c["error"] else ""}); de exportar: '
              f'{", ".join(c["exportar"]) or "ninguno"}',
              f'- ¿Unión propia de clips? {union}. ¿Copia sin recodificar? {copia}',
              '- Formatos de exportación: ' + (', '.join(f'{x["id"]}{"" if x.get("available") else " (no disponible)"}'
                                                       for x in f['lista']) or f'ninguno ({f["error"]})'),
              f'- Presets: {len(p["lista"])}' + (': ' + ', '.join(f'{x["name"]} ({x["format"]})' for x in p['lista'][:25])
                                                 if p['lista'] else f' ({p["error"]})'),
              f'- file.exportMedia: `{json.dumps((r["exportMedia"] or {}).get("params", r["exportMedia"]), ensure_ascii=False)[:300]}`',
              f'- export.queue.add: `{json.dumps((r["colaExport"] or {}).get("params", r["colaExport"]), ensure_ascii=False)[:300]}`',
              f'- MCP: {r["mcp"]["servidor"]}; herramientas: {", ".join(map(str, r["mcp"]["herramientas"])) or "ninguna"}']
    return '\n'.join(lineas) + '\n'


def main(argv):
    if len(argv) != 2 or not os.path.isdir(argv[1]):
        print('uso: python3 -I catalogo.py <carpeta>', file=sys.stderr)
        return 2
    resumen = resumir(argv[1])
    with open(os.path.join(argv[1], 'catalogo.json'), 'w', encoding='utf-8') as fichero:
        json.dump(resumen, fichero, ensure_ascii=False, indent=1)
    print(markdown(resumen))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
