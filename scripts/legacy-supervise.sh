#!/bin/sh
# A minimal process supervisor for containers without systemd/OpenRC.
set -eu
kind="${1:?}"
case "$kind" in web|edge) ;; *) exit 2;; esac
pidfile="/run/nanoweb-$kind-supervisor.pid"
child=""
stop(){
  trap - TERM INT HUP
  [ -z "$child" ] || { kill "$child" 2>/dev/null || :; wait "$child" 2>/dev/null || :; }
  rm -f "$pidfile"
  exit 0
}
trap stop TERM INT HUP
printf '%s\n' "$$" > "$pidfile"
while :; do
  /opt/nanoweb/scripts/run.sh "$kind" &
  child=$!
  wait "$child" || :
  child=""
  sleep 4
done
