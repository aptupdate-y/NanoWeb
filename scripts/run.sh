#!/bin/sh
set -eu
. /etc/nanoweb/launch.env
cd /opt/nanoweb
case "${1:-web}" in
  web) exec "$PYTHON" -m nanoweb.server --config /etc/nanoweb/runtime.json ;;
  edge) exec "$PYTHON" /opt/nanoweb/scripts/run-edge.py ;;
  *) exit 2 ;;
esac
