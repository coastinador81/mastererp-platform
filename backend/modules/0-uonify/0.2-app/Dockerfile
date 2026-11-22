# Uonify · imagen del backend de la app de dev.uonify.com: API y workers (clips usa el mismo manifiesto con
# otro command, que fija el compose). Paso F1.5a del plan F1. Solo la construye la CI
# (.github/workflows/uonify-backend-ci.yml), nunca un Mac ni la EC2, con un contexto montado desde git:
# app/, tests/, tools/ y requirements.lock de este commit, migrations/ del tarball del puente que fija
# migrations.lock (D4) y el .dockerignore de esta carpeta. Repite la receta del build puro con el que
# nacieron las imágenes de DEV (sus 12 capas son las 000-011 de REA-ANCLA-PARIDAD-IMAGENES-DEV-ORIGIN-20261107),
# sin los parches de después. No es reproducible bit a bit: cada build da otro Id (fechas, logs y cachés);
# lo fijado es /app, la base, la config de arranque y las versiones. Ningún paso ejecuta Python tras copiar
# el código: /app sale igual a git, sin .pyc. Sin «# syntax=»: el frontend es el del BuildKit del runner.

# python:3.12-slim del 06-10-2026 (Python 3.12.15 sobre Debian 13 «trixie»), fijada por el índice del
# ancla; en linux/arm64 resuelve al manifiesto sha256:16bf2b5c59a08523519d3c8589deca849285dee1d62a3653e124c3dba340f15e,
# cuyas 4 capas son las 000-003 del ancla (lo comprueba ci/imagen.py).
FROM docker.io/library/python:3.12-slim@sha256:a6e34c598f2467ed0e9a8d349809fcd8b5c603269512df273a0bb1784edc11b1

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app

# Los paquetes del sistema del ancla. Su capa se hizo el 14-10-2026 a las 21:25:06 UTC contra
# deb.debian.org y sin fijar versiones; aquí se piden a snapshot.debian.org en ese instante (resuelve a
# las importaciones 20261014T142845Z de debian y 20261014T172335Z de debian-security), para que cada
# build dé los mismos paquetes. Si deb.debian.org ya servía algo posterior a las 21:2x, la foto no lo
# tiene: lo enseña dpkg.txt de la ficha frente al ancla (REA, F1.7). Pasar a otra foto o fijar versiones
# es un cambio propio, con su PR y la revisión de REA. Las fuentes van en un fichero temporal: /etc/apt
# queda como en la imagen base. snapshot limita las peticiones (429): apt reintenta 10 veces, con esperas
# crecientes de hasta 2 min (Acquire::Retries::Delay::Maximum; por defecto, 30 s), sin gastar un intento.
RUN set -eux; \
    foto=20261014T212506Z; llavero=/usr/share/keyrings/debian-archive-keyring.pgp; \
    for fuente in "debian trixie" "debian trixie-updates" "debian-security trixie-security"; do \
      set -- $fuente; \
      echo "deb [check-valid-until=no signed-by=$llavero] https://snapshot.debian.org/archive/$1/$foto/ $2 main"; \
    done > /tmp/uonify-fuentes.list; \
    apt_o="-o Dir::Etc::SourceList=/tmp/uonify-fuentes.list -o Dir::Etc::SourceParts=/dev/null"; \
    apt_o="$apt_o -o Acquire::Retries=10 -o Acquire::Retries::Delay::Maximum=120"; \
    apt-get $apt_o update; \
    apt-get $apt_o install -y --no-install-recommends libcairo2 \
      tesseract-ocr tesseract-ocr-eng tesseract-ocr-spa tesseract-ocr-fra \
      tesseract-ocr-deu tesseract-ocr-ita tesseract-ocr-por fonts-dejavu-core ghostscript libseccomp2; \
    rm -rf /var/lib/apt/lists/* /tmp/uonify-fuentes.list

# Las 73 dependencias fijadas, que son el cierre completo en Linux con Python 3.12, y el usuario de la
# imagen (en DEV, el compose corre como 1000:1000). --require-hashes llega en F1.10 (README de 0.2-app).
# Los reintentos de pip solo valen para este RUN: no quedan en la config de la imagen.
COPY requirements.lock .
RUN PIP_RETRIES=10 PIP_DEFAULT_TIMEOUT=60 pip install --no-cache-dir -r requirements.lock \
    && useradd --uid 10001 --create-home uonify

COPY app ./app
COPY migrations ./migrations
COPY tests ./tests
COPY tools ./tools
USER uonify
CMD ["python", "-m", "app.run"]
