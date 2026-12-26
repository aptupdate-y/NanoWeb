#!/bin/sh
set -eu
kind="${1:?}"; action="${2:?}"
case "$kind" in web|edge) ;; *) exit 2;; esac
pidfile="/run/nanoweb-$kind-supervisor.pid"
running(){
  [ -s "$pidfile" ] || return 1
  pid=$(cat "$pidfile")
  case "$pid" in ''|*[!0-9]*) return 1;; esac
  [ -r "/proc/$pid/cmdline" ] || return 1
  tr '\000' ' ' < "/proc/$pid/cmdline" | grep -qF "/opt/nanoweb/scripts/legacy-supervise.sh $kind"
}
case "$action" in
  start)
    if running; then exit 0; fi
    rm -f "$pidfile"
    nohup /opt/nanoweb/scripts/legacy-supervise.sh "$kind" </dev/null >>"/var/log/nanoweb/$kind.log" 2>&1 &
    sleep 1
    running
    ;;
  stop)
    if running; then
      kill "$pid"
      i=0
      while running && [ "$i" -lt 15 ]; do sleep 1; i=$((i+1)); done
      running && exit 1
    fi
    rm -f "$pidfile"
    ;;
  restart) "$0" "$kind" stop; "$0" "$kind" start ;;
  status) if running; then echo "$kind: running"; else echo "$kind: stopped"; exit 1; fi ;;
  *) exit 2;;
esac
