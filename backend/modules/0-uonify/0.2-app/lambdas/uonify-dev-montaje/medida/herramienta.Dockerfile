# Uonify · herramienta de medida del motor de montaje (F2, paso 8, I1a): ffmpeg y ffprobe de Debian 13 «trixie»
# sobre la base del motor y de la API, por digest. NUNCA entra en la imagen del motor ni en la del producto (F0.7:
# ffmpeg solo donde se mide): la construye medida/herramienta.sh en el runner del job que la usa, no se sube a ningún
# registro y corre siempre sin red, con la raíz de solo lectura y solo la carpeta del caso montada.
# Queda fijado: la base, por el digest del índice (la misma línea FROM que el Dockerfile del motor; una prueba lo
# comprueba); el snapshot de Debian, por fecha y hora (trixie, trixie-updates y trixie-security del mismo instante,
# igual o posterior al 06-10-2026 de la base), y la versión de cada paquete de ffmpeg. El keyring de Debian de la
# base firma los índices del snapshot: un índice o un paquete cambiado no pasa. Si snapshot.debian.org no responde,
# herramienta.sh lo intenta 3 veces y para; no hay plan B (deb.debian.org no guarda las versiones viejas).
# Sin «# syntax=» (el frontend es el del BuildKit del runner) y sin contexto: el build lee este fichero por stdin.
# Si cambia este fichero, cambian las claves de la caché del workflow (sus 16 primeros hex del sha256; una prueba
# lo comprueba) y la etiqueta que herramienta.sh compara al cargar la caché.
FROM docker.io/library/python:3.12-slim@sha256:a6e34c598f2467ed0e9a8d349809fcd8b5c603269512df273a0bb1784edc11b1

# apt: Check-Valid-Until=false porque los Release de un snapshot caducan; 5 reintentos dentro de apt y sin
# paquetes recomendados. ffmpeg 7.1.5 y sus 8 bibliotecas, todas de la misma versión de origen.
RUN set -eu; \
    s=20261120T000000Z; v=7:7.1.5-0+deb13u1; k=/usr/share/keyrings/debian-archive-keyring.pgp; \
    printf '%s\n' 'Types: deb' "URIs: https://snapshot.debian.org/archive/debian/$s/" 'Suites: trixie trixie-updates' \
      'Components: main' "Signed-By: $k" '' 'Types: deb' "URIs: https://snapshot.debian.org/archive/debian-security/$s/" \
      'Suites: trixie-security' 'Components: main' "Signed-By: $k" > /etc/apt/sources.list.d/debian.sources; \
    apt-get -o Acquire::Check-Valid-Until=false -o Acquire::Retries=5 update; \
    apt-get -o Acquire::Retries=5 install -y --no-install-recommends ffmpeg=$v libavcodec61=$v libavdevice61=$v \
      libavfilter10=$v libavformat61=$v libavutil59=$v libpostproc58=$v libswresample5=$v libswscale8=$v; \
    apt-get clean; \
    rm -rf /var/lib/apt/lists/*; \
    ffmpeg -hide_banner -version | head -n 1; \
    useradd --uid 10001 --no-log-init --no-create-home --shell /usr/sbin/nologin medida

ENV HOME=/tmp LANG=C.UTF-8 PYTHONDONTWRITEBYTECODE=1
USER 10001:10001
