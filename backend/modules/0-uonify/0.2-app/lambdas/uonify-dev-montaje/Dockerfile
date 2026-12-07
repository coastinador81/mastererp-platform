# Uonify · motor de montaje: imagen de la Lambda de pruebas uonify-dev-montaje-medida (F2, pasos 4, 7, 8 y 9
# del plan magro). Solo la construye la CI (.github/workflows/uonify-montaje-medida.yml), en arm64 y nunca en
# un Mac, con un contexto montado desde git: este Dockerfile y los 12 ficheros que copia. Dos etapas:
# - «filmcraft» baja la release oficial de FilmCraft 0.9.0 y comprueba sus huellas (decisión 4 del dueño,
#   D-MONTAJE-F2-DECISIONES-3-4-20261124): si no casan, el build para y no se reintenta;
# - la final lleva solo filmcraft-cli, sus licencias, un NOTICE propio, awslambdaric fijado por hash y el
#   código del motor: handler.py, exec_guard.py (guardián del hijo), driver.py (cliente MCP), mp4_check.py,
#   sonda.py (la sonda de red del hijo, que estaba dentro de exec_guard.py hasta I3a) y, desde I3b, el evento
#   «montaje»: montaje.py (su flujo), contrato.py (su esquema), transporte.py (GET, PUT y la marca por HTTPS) y
#   tapa.py (tapar(), que sale de handler.py). Ni la GUI, ni iconos, ni install.sh, ni la marca ArtCraft.
# Sin «# syntax=»: el frontend es el del BuildKit del runner, como en el Dockerfile de la API.

# La misma base que la API (Dockerfile de 0.2-app, líneas 11-14; la CI comprueba que es igual):
# python:3.12-slim del 06-10-2026 (Python 3.12.15 sobre Debian 13 «trixie»), fijada por el índice; en
# linux/arm64 resuelve al manifiesto sha256:16bf2b5c59a08523519d3c8589deca849285dee1d62a3653e124c3dba340f15e.
FROM docker.io/library/python:3.12-slim@sha256:a6e34c598f2467ed0e9a8d349809fcd8b5c603269512df273a0bb1784edc11b1 AS filmcraft

# Tamaño y sha256 del paquete y del binario, fijados en descargar_filmcraft.py. Un fallo de red se reintenta
# 2 veces; una huella distinta o una release que ya no está (4xx) paran sin reintentar, cada una con su
# marca, que el workflow distingue. Deja en /salida solo bin/filmcraft-cli (0555) y licencias/ (los 5
# textos, 0444), cada uno con un nombre fijo.
COPY descargar_filmcraft.py /descarga/
RUN python3 -I /descarga/descargar_filmcraft.py /salida

FROM docker.io/library/python:3.12-slim@sha256:a6e34c598f2467ed0e9a8d349809fcd8b5c603269512df273a0bb1784edc11b1

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /opt/uonify/motor

# awslambdaric 2.0.12 (el cliente del Runtime API de Lambda) y su única dependencia, simplejson: solo sus
# ruedas cp312 manylinux aarch64 con el sha256 de requirements.txt; pip no compila ni baja nada más, y pip
# check confirma que no falta ninguna dependencia. Los reintentos de pip solo valen para este RUN.
# Después, el usuario de las pruebas con docker, /work como enlace de root a /tmp/craft/work (lo único
# escribible en Lambda; lo usan los pasos 7 y 8, y la CI comprueba el enlace) y ningún fichero setuid ni
# setgid (F0.5, corrección 3).
COPY requirements.txt ./
RUN PIP_RETRIES=10 PIP_DEFAULT_TIMEOUT=60 pip install --no-cache-dir --require-hashes --only-binary=:all: \
      --no-deps -r requirements.txt \
    && pip check \
    && useradd --uid 10001 --no-log-init --no-create-home --shell /usr/sbin/nologin motor \
    && ln -s /tmp/craft/work /work \
    && find / -xdev -type f -perm /6000 -exec chmod a-s {} +

# Todo es de root y legible por cualquier uid: el binario 0555, las licencias 0444 y el resto 0644 (el
# contexto sale de git con umask 0022). El motor no escribe nada en la imagen: solo en /tmp/craft.
COPY --from=filmcraft /salida/ /opt/filmcraft/
COPY NOTICE /opt/filmcraft/NOTICE
COPY handler.py exec_guard.py driver.py mp4_check.py sonda.py montaje.py contrato.py transporte.py tapa.py ./

# Usuario: Lambda solo toma de la imagen ENTRYPOINT, CMD, WORKDIR y ENV e ignora USER; siempre arranca la
# función con su propio usuario sin privilegios (el ping lo enseña en «uid»), y por eso todo es legible
# por cualquier uid. USER vale para las pruebas de la CI con docker, que así tampoco corren como root.
USER 10001:10001
ENTRYPOINT ["/usr/local/bin/python3", "-m", "awslambdaric"]
CMD ["handler.manejar"]
