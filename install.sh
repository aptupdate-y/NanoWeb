#!/bin/sh
# NanoWeb one-command installer; POSIX sh, no Docker, no Node runtime.
set -eu
umask 022
APP=/opt/nanoweb
CONF=/etc/nanoweb
DATA=/var/lib/nanoweb
HERE=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
die(){ printf '%s\n' "错误：$*" >&2; exit 1; }
info(){ printf '\n%s\n' "$*"; }
need(){ command -v "$1" >/dev/null 2>&1; }
check(){
  printf '%s\n' "NanoWeb 安装前检查"
  uname -sm
  [ ! -r /etc/os-release ] || cat /etc/os-release
  awk '/MemTotal|MemAvailable/{print}' /proc/meminfo 2>/dev/null || :
  for f in /sys/fs/cgroup/memory.max /sys/fs/cgroup/memory/memory.limit_in_bytes; do
    [ ! -r "$f" ] || { printf 'cgroup limit: '; cat "$f"; }
  done
  df -h / /opt 2>/dev/null || df -h /
  for x in apk apt-get dnf yum systemctl rc-service python3 openssl curl; do
    if need "$x"; then printf '%s: %s\n' "$x" "$(command -v "$x")"; fi
  done
  printf '%s\n' "NAT 外部映射须由主机商配置，本脚本不会更改宿主机网络。"
}
MODE=interactive
case "${1:-}" in
  --check) check; exit 0;;
  --non-interactive) MODE=auto;;
  --help|-h) printf '%s\n' 'sudo sh install.sh [--check | --non-interactive]'; exit 0;;
  '') ;;
  *) die "未知选项 $1";;
esac
[ "$(id -u)" -eq 0 ] || die "请以 root 运行"
[ "$(uname -s)" = Linux ] || die "需要 Linux"
[ -f "$HERE/vendor-lock.json" ] && [ -f "$HERE/nanoweb/server.py" ] || die "请先下载或克隆完整项目"
[ ! -e "$APP" ] && [ ! -e "$CONF" ] && [ ! -e "$DATA" ] && [ ! -e /usr/local/bin/nanowebctl ] || die "检测到已有 NanoWeb；不覆盖现有安装。详见 README 更新/卸载。"
[ ! -e /etc/init.d/nanoweb ] && [ ! -e /etc/systemd/system/nanoweb.service ] || die "服务名称已存在"
ask(){
  label="$1"; default="$2"
  printf '%s [%s]：' "$label" "$default" >&2
  IFS= read -r value </dev/tty || die "输入结束"
  printf '%s' "${value:-$default}"
}
secret(){
  printf '%s：' "$1" >&2
  old=$(stty -g </dev/tty) || die "需要终端"
  trap 'stty "$old" </dev/tty; exit 1' INT TERM HUP
  stty -echo </dev/tty
  IFS= read -r value </dev/tty || { stty "$old" </dev/tty; die "输入结束"; }
  stty "$old" </dev/tty
  trap - INT TERM HUP
  printf '\n' >&2
  printf '%s' "$value"
}
yesno(){ case "$1" in y|Y|yes|YES) return 0;; n|N|no|NO) return 1;; *) die "请输入 y 或 n";; esac; }
port(){
  case "$1" in ''|*[!0-9]*) die "端口必须是整数";; esac
  [ "${#1}" -le 5 ] && [ "$1" -ge "$2" ] && [ "$1" -le 65535 ] || die "端口范围错误"
}
if [ "$MODE" = interactive ]; then
  [ -r /dev/tty ] || die "无交互终端；使用 --non-interactive"
  info "NanoWeb | 轻量私人网页浏览器"
  WEBPASS=$(secret '1. 设置网页访问密码（8–128 字符）')
  [ "$WEBPASS" = "$(secret '再次输入访问密码')" ] || die "两次密码不一致"
  DIRECT=$(ask '2. VPS 内部 HTTPS 监听 TCP 端口' 443)
  PUBLIC=$(ask '3. NAT 公网映射端口（独立 VPS 填相同端口）' "$DIRECT")
  ADMINPASS=$(secret '4. 设置独立管理密码（8–128 字符）')
  [ "$ADMINPASS" = "$(secret '再次输入管理密码')" ] || die "两次密码不一致"
  HOST=$(ask '5. 访问用公网 IPv4 / DNS 域名（不含协议、端口）' '')
  ADMIN=$(ask '6. 管理后台 VPS 内部 HTTPS 端口' 8443)
  if yesno "$(ask '允许公网访问管理后台？（默认仅本地 SSH 转发）y/n' n)"; then
     ADMIN_BIND=0.0.0.0; ADMIN_PUBLIC=$(ask '管理后台 NAT 公网映射端口' "$ADMIN")
  else ADMIN_BIND=127.0.0.1; ADMIN_PUBLIC="$ADMIN"; fi
  CF=0; DISC=0
  if yesno "$(ask '开启 Cloudflare Quick Tunnel 备用线路？y/n（默认关闭）' n)"; then
    CF=$(ask 'Cloudflare 内部回环监听端口' 18080)
    if yesno "$(ask '启用独立 HTTP 地址发现页？仅显示线路，不接受密码。y/n' n)"; then
      DISC=$(ask '地址发现页内部监听端口（公网映射由你设置）' 8081)
    fi
  fi
  TLS=$(ask 'TLS 模式：selfsigned 或 existing（已有证书）' selfsigned)
  if [ "$TLS" = existing ]; then
    CERT_SRC=$(ask '证书链绝对路径' '')
    KEY_SRC=$(ask '私钥绝对路径' '')
  fi
  STREAMS=48; CLIENTS=8
else
  [ -r "${NANO_WEB_PASSWORD_FILE:-/nonexistent}" ] && [ -r "${NANO_ADMIN_PASSWORD_FILE:-/nonexistent}" ] || die "需要两个密码文件"
  IFS= read -r WEBPASS < "$NANO_WEB_PASSWORD_FILE" || [ -n "$WEBPASS" ]
  IFS= read -r ADMINPASS < "$NANO_ADMIN_PASSWORD_FILE" || [ -n "$ADMINPASS" ]
  HOST="${NANO_HOST:-}"; DIRECT="${NANO_DIRECT_PORT:-443}"; PUBLIC="${NANO_PUBLIC_PORT:-$DIRECT}"
  ADMIN="${NANO_ADMIN_PORT:-8443}"; ADMIN_PUBLIC="${NANO_ADMIN_PUBLIC_PORT:-$ADMIN}"; ADMIN_BIND="${NANO_ADMIN_BIND:-127.0.0.1}"
  CF="${NANO_CF_PORT:-0}"; DISC="${NANO_DISCOVERY_PORT:-0}"
  TLS="${NANO_TLS:-selfsigned}"; CERT_SRC="${NANO_CERT:-}"; KEY_SRC="${NANO_KEY:-}"
  STREAMS="${NANO_MAX_STREAMS:-48}"; CLIENTS="${NANO_MAX_CLIENTS:-8}"
fi
[ "${#WEBPASS}" -ge 8 ] && [ "${#WEBPASS}" -le 128 ] || die "访问密码长度需 8–128"
[ "${#ADMINPASS}" -ge 8 ] && [ "${#ADMINPASS}" -le 128 ] || die "管理密码长度需 8–128"
[ "$WEBPASS" != "$ADMINPASS" ] || die "两个密码必须不同"
for p in "$DIRECT" "$PUBLIC" "$ADMIN" "$ADMIN_PUBLIC"; do port "$p" 1; done
for p in "$CF" "$DISC"; do port "$p" 0; done
case "$ADMIN_BIND" in 0.0.0.0|127.0.0.1) ;; *) die "管理监听地址不支持";; esac
case "$TLS" in selfsigned) ;; existing) [ -r "$CERT_SRC" ] && [ -r "$KEY_SRC" ] || die "证书/私钥不可读";; *) die "TLS 模式不支持";; esac
[ -n "$HOST" ] || die "需要公网 IP 或域名"
# First gather and validate inputs, then change the machine.
info "1/6 安装运行依赖"
free_kb=$(df -Pk /opt 2>/dev/null | awk 'NR==2 {print $4}')
case "$free_kb" in ''|*[!0-9]*) :;; *) [ "$free_kb" -ge 30720 ] || die "磁盘可用空间不足 30 MiB";; esac
if [ "$CF" -gt 0 ]; then info "Cloudflared 将额外占用内存与磁盘；128 MiB 小机建议先测试直连。"; fi
if need apk; then
  apk add --no-cache python3 py3-aiohttp openssl ca-certificates curl tar
elif need apt-get; then
  export DEBIAN_FRONTEND=noninteractive
  apt-get update
  apt-get install -y --no-install-recommends python3 python3-aiohttp openssl ca-certificates curl tar
elif need dnf || need yum; then
  M=dnf; need dnf || M=yum
  "$M" install -y python3 openssl ca-certificates curl tar
  if ! python3 -c 'import sys; assert sys.version_info >= (3,10)' 2>/dev/null; then
    "$M" install -y python3.11 python3.11-pip
  fi
else
  info "未识别包管理器，检查现有 Python/aiohttp/OpenSSL/curl/tar"
fi
PYTHON=""
for x in python3 python3.13 python3.12 python3.11 python3.10; do
  if need "$x" && "$x" -c 'import sys; assert sys.version_info >= (3,10)' 2>/dev/null; then PYTHON=$(command -v "$x"); break; fi
done
[ -n "$PYTHON" ] || die "需要 Python >=3.10（旧系统请更新 Python）"
if ! "$PYTHON" -c 'import aiohttp; assert tuple(map(int,aiohttp.__version__.split(".")[:2])) >= (3,8)' 2>/dev/null; then
  info "系统 aiohttp 不可用，尝试独立二进制轮子虚拟环境（不在小机编译）"
  if need apt-get; then apt-get install -y --no-install-recommends python3-venv; fi
  [ ! -e /opt/nanoweb-venv ] || die "/opt/nanoweb-venv 已存在"
  "$PYTHON" -m venv /opt/nanoweb-venv || die "无法创建 venv；请安装对应 Python venv/pip 模块"
  PYTHON=/opt/nanoweb-venv/bin/python
  "$PYTHON" -m pip install --no-cache-dir --only-binary=:all: 'aiohttp>=3.8,<4' || die "无法获取兼容 aiohttp 二进制包"
fi
for x in openssl curl tar install; do need "$x" || die "缺少 $x"; done
# Stage all downloaded files before changing service configuration.
mkdir -p /opt
stage=$(mktemp -d /opt/.nanoweb-stage.XXXXXX)
tempconf=$(mktemp -d /opt/.nanoweb-conf.XXXXXX)
trap 'rm -rf "$stage" "$tempconf"' EXIT
trap 'exit 1' HUP INT TERM
HOST=$("$PYTHON" -c 'import sys;sys.path.insert(0,sys.argv[1]);from nanoweb.config import canonical_host;print(canonical_host(sys.argv[2]))' "$HERE" "$HOST") || die "无效主机名"
"$PYTHON" - "$DIRECT" "$PUBLIC" "$ADMIN" "$ADMIN_PUBLIC" "$CF" "$DISC" "$STREAMS" "$CLIENTS" <<'PY'
import sys
d,p,a,ap,c,x,s,n=map(int,sys.argv[1:])
l=[d,a]+[k for k in (c,x) if k]
if len(set(l))!=len(l) or p==ap or not (8<=s<=256 and 1<=n<=32):
    raise SystemExit("端口重复或并发设置非法")
PY
check
"$PYTHON" - "$CF" <<'PYMEM'
import pathlib,sys
try:
    total=int(next(x.split()[1] for x in pathlib.Path("/proc/meminfo").read_text().splitlines() if x.startswith("MemTotal:")))*1024
    for p in ("/sys/fs/cgroup/memory.max","/sys/fs/cgroup/memory/memory.limit_in_bytes"):
        try:
            n=int(pathlib.Path(p).read_text().strip())
            if n>0:total=min(total,n)
        except (OSError,ValueError):pass
    print(f"估算有效内存上限: {total//1048576} MiB")
    if total<96*1048576: print("警告：低于 96 MiB，请注意安装过程及并发 OOM。")
    if int(sys.argv[1]) and total<192*1048576: print("警告：CF 备用可能超出小容器内存配额。")
except (OSError,ValueError,StopIteration):pass
PYMEM
info "2/6 检查监听端口与 TLS"
config_args(){
  "$PYTHON" "$HERE/scripts/install-config.py" --runtime "$tempconf/runtime.json" --settings "$tempconf/settings.json" --host "$HOST" --direct-port "$DIRECT" --public-port "$PUBLIC" --admin-port "$ADMIN" --admin-public-port "$ADMIN_PUBLIC" --admin-bind "$ADMIN_BIND" --cf-port "$CF" --discovery-port "$DISC" --streams "$STREAMS" --clients "$CLIENTS" --cert "$CERT" --key "$KEY" "$@"
}
CERT="$CONF/tls.crt"; KEY="$CONF/tls.key"
config_args --probe
if [ "$TLS" = selfsigned ]; then
  SAN=$("$PYTHON" -c 'import ipaddress,sys;h=sys.argv[1]; 
try: ipaddress.ip_address(h); print("IP:"+h)
except ValueError: print("DNS:"+h)' "$HOST")
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes -days 365 -subj "/CN=$HOST" -addext "subjectAltName=$SAN,DNS:localhost,IP:127.0.0.1" -addext 'basicConstraints=critical,CA:FALSE' -keyout "$tempconf/tls.key" -out "$tempconf/tls.crt"
else
  cp "$CERT_SRC" "$tempconf/tls.crt"; cp "$KEY_SRC" "$tempconf/tls.key"
fi
chmod 600 "$tempconf/tls.key"; chmod 644 "$tempconf/tls.crt"
"$PYTHON" - "$tempconf/tls.crt" "$tempconf/tls.key" <<'PY'
import ssl,sys
c=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);c.load_cert_chain(*sys.argv[1:])
PY
openssl x509 -in "$tempconf/tls.crt" -checkend 0 -noout
if "$PYTHON" -c 'import ipaddress,sys;ipaddress.ip_address(sys.argv[1])' "$HOST" 2>/dev/null; then
  LC_ALL=C openssl x509 -in "$tempconf/tls.crt" -checkip "$HOST" -noout | grep -q 'does match' || die "证书 IP 不匹配"
else
  LC_ALL=C openssl x509 -in "$tempconf/tls.crt" -checkhost "$HOST" -noout | grep -q 'does match' || die "证书域名不匹配"
fi
info "3/6 校验并下载浏览器组件"
for f in nanoweb scripts tests .github examples; do cp -R "$HERE/$f" "$stage/"; done
for f in install.sh LICENSE README.md SECURITY.md THIRD_PARTY.md CHANGELOG.md requirements.txt vendor-lock.json .gitignore; do cp "$HERE/$f" "$stage/"; done
find "$stage" -type d -name __pycache__ -prune -exec rm -rf {} +
if [ -n "${NANO_VENDOR_CACHE:-}" ]; then
  "$PYTHON" "$stage/scripts/fetch-vendor.py" --cache "$NANO_VENDOR_CACHE"
else "$PYTHON" "$stage/scripts/fetch-vendor.py"; fi
if [ "$CF" -gt 0 ]; then
  "$PYTHON" "$stage/scripts/fetch-cloudflared.py"
  "$stage/cloudflared" --version || die "Cloudflared 无法运行，请关闭 CF 重试"
fi
tar -czf "$stage/source.tar.gz" -C "$stage" nanoweb scripts tests .github examples install.sh LICENSE README.md SECURITY.md THIRD_PARTY.md CHANGELOG.md requirements.txt vendor-lock.json .gitignore
printf '%s\n%s\n' "$WEBPASS" "$ADMINPASS" | config_args
unset WEBPASS ADMINPASS
# Install-config writes staged settings, but runtime must refer to persistent data path.
"$PYTHON" - "$tempconf/runtime.json" "$DATA/settings.json" <<'PY'
import json,sys
from pathlib import Path
p=Path(sys.argv[1]);d=json.loads(p.read_text());d["settings"]=sys.argv[2];p.write_text(json.dumps(d,indent=2)+"\n");p.chmod(0o600)
PY
info "4/6 建立独立服务用户及配置"
make_user(){
  id "$1" >/dev/null 2>&1 && return 0
  if need apk; then adduser -S -D -H -s /sbin/nologin "$1"
  else
    need useradd || die "缺少 useradd/adduser"
    shell=/usr/sbin/nologin; [ -x "$shell" ] || shell=/sbin/nologin
    useradd --system --no-create-home --shell "$shell" "$1"
  fi
}
make_user nanoweb
if [ "$CF" -gt 0 ]; then make_user nanoweb-edge; fi
mkdir -m 700 "$CONF" "$DATA"
mkdir -p /var/log/nanoweb
chmod 755 /var/log/nanoweb
if [ "$CF" -gt 0 ]; then
  mkdir -p /var/lib/nanoweb-edge; chown nanoweb-edge /var/lib/nanoweb-edge; chmod 700 /var/lib/nanoweb-edge
fi
mv "$tempconf/runtime.json" "$tempconf/tls.crt" "$tempconf/tls.key" "$CONF/"
mv "$tempconf/settings.json" "$DATA/"
chown nanoweb "$DATA" "$DATA/settings.json"; chmod 600 "$DATA/settings.json"
chmod 755 "$stage"; chmod 755 "$stage/install.sh" "$stage/scripts/"*.sh
mv "$stage" "$APP"
if need systemctl && [ -d /run/systemd/system ]; then MANAGER=systemd
elif need rc-service && need rc-update && [ -d /run/openrc ]; then MANAGER=openrc
else MANAGER=legacy; fi
printf "PYTHON='%s'\nMANAGER='%s'\nCF_PORT='%s'\n" "$PYTHON" "$MANAGER" "$CF" > "$CONF/launch.env"
chmod 600 "$CONF/launch.env"
cd "$APP"; "$PYTHON" -m nanoweb.server --check
info "5/6 安装 $MANAGER 服务"
sh "$APP/scripts/install-services.sh" "$MANAGER" "$CF"
mkdir -p /usr/local/bin
install -m 755 "$APP/scripts/nanowebctl" /usr/local/bin/nanowebctl
nanowebctl start
info "6/6 本机 HTTPS 验收"
i=0
while ! nanowebctl doctor --quiet; do
  i=$((i+1)); [ "$i" -lt 12 ] || die "服务未通过本机健康检查，运行 nanowebctl logs/doctor 排查；配置已保留"
  sleep 1
done
nanowebctl urls
printf '\n%s\n' "安装完成。管理命令：nanowebctl doctor/status/urls/logs"
[ "$TLS" != selfsigned ] || printf '%s\n' "自签名证书在 $CONF/tls.crt；须安全导入客户端信任后使用 WebCrypto/Service Worker。"
printf '%s\n' "服务端本地验收通过不等同于公网 NAT、CF 中国大陆连通性或 YouTube 实际播放验收。"
