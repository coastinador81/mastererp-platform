# Keepalive TCP real del runner del job medida (uonify-montaje-medida.yml): boto3 pone SO_KEEPALIVE
# (tcp_keepalive=True) y el kernel manda la primera sonda a los 60 s, no a las 2 h de serie, para que un NAT no
# corte una invocación síncrona larga. Era el run del paso; sale al script en I1a para que el workflow no pase de
# 480 líneas, sin cambiar lo que hace.
# Uso: bash keepalive.sh (con sudo en el runner). Sale con 1 si el kernel no lo acepta.
set -euo pipefail
sudo sysctl -w net.ipv4.tcp_keepalive_time=60 net.ipv4.tcp_keepalive_intvl=30 net.ipv4.tcp_keepalive_probes=5
[ "$(sysctl -n net.ipv4.tcp_keepalive_time)" = 60 ] || { echo "::error::El keepalive del kernel no ha bajado"; exit 1; }
