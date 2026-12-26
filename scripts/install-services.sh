#!/bin/sh
set -eu
# Runtime service configuration is intentionally independent of editable settings.
manager="$1"
cf="$2"
case "$manager" in
 systemd)
   for kind in web edge; do
     name=nanoweb
     [ "$kind" = web ] || name=nanoweb-edge
     cat >"/etc/systemd/system/$name.service" <<EOF
[Unit]
Description=NanoWeb $kind
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
ExecStart=/opt/nanoweb/scripts/run.sh $kind
Restart=on-failure
RestartSec=4
TimeoutStopSec=15
WorkingDirectory=/opt/nanoweb
UMask=0022
NoNewPrivileges=true
LimitNOFILE=1024

[Install]
WantedBy=multi-user.target
EOF
   done
   systemctl daemon-reload
   systemctl enable nanoweb
   if [ "$cf" -gt 0 ]; then systemctl enable nanoweb-edge; else systemctl disable nanoweb-edge >/dev/null 2>&1 || :; fi
   ;;
 openrc)
   for kind in web edge; do
     name=nanoweb
     [ "$kind" = web ] || name=nanoweb-edge
     cat >"/etc/init.d/$name" <<EOF
#!/sbin/openrc-run
name="NanoWeb $kind"
command=/opt/nanoweb/scripts/run.sh
command_args="$kind"
directory=/opt/nanoweb
supervisor=supervise-daemon
respawn_delay=4
respawn_max=10
respawn_period=60
output_log=/var/log/nanoweb/$kind.log
error_log=/var/log/nanoweb/$kind.log
depend() { need net; }
EOF
     chmod 755 "/etc/init.d/$name"
   done
   rc-update add nanoweb default
   if [ "$cf" -gt 0 ]; then rc-update add nanoweb-edge default; else rc-update del nanoweb-edge default >/dev/null 2>&1 || :; fi
   ;;
 legacy)
   cat >/etc/init.d/nanoweb <<'EOF'
#!/bin/sh
### BEGIN INIT INFO
# Provides: nanoweb
# Required-Start: $network $local_fs
# Required-Stop: $network $local_fs
# Default-Start: 2 3 4 5
# Default-Stop: 0 1 6
# Short-Description: NanoWeb
### END INIT INFO
. /etc/nanoweb/launch.env
/opt/nanoweb/scripts/legacy-service.sh web "$1" || exit $?
if [ "$CF_PORT" -gt 0 ]; then /opt/nanoweb/scripts/legacy-service.sh edge "$1"; fi
EOF
   chmod 755 /etc/init.d/nanoweb
   if command -v update-rc.d >/dev/null 2>&1 && [ -d /etc/rc2.d ]; then
      update-rc.d nanoweb defaults
   elif command -v chkconfig >/dev/null 2>&1; then
      chkconfig --add nanoweb
   elif command -v crontab >/dev/null 2>&1; then
      # Preserve unrelated entries; this fallback needs an active cron daemon.
      cron_tmp=$(mktemp)
      trap 'rm -f "$cron_tmp"' EXIT
      (crontab -l 2>/dev/null || :) | grep -v '# nanoweb-managed$' >"$cron_tmp" || :
      printf '%s\n' '@reboot /etc/init.d/nanoweb start # nanoweb-managed' >>"$cron_tmp"
      crontab "$cron_tmp"
      rm -f "$cron_tmp"
      echo "已登记 @reboot，请用 nanowebctl doctor 检查 cron 是否运行"
   else
      echo "警告：无可用开机自启管理器。服务可以运行，但需自行调用 nanowebctl start"
   fi
   ;;
 *) exit 2 ;;
esac
