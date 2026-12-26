# NanoWeb

面向 Nano NAT VPS、OpenVZ/LXC 容器和普通 Linux VPS 的自托管私人网页浏览器。

将网页渲染、脚本重写和 TLS 传输引擎尽量放在访问者自己的浏览器，VPS 仅提供静态资源、鉴权、管理界面和 Wisp TCP 转发。默认不安装 Docker、Node.js、Chromium、数据库或 Cloudflare。适合非常小的测试机，也可在资源充足的 VPS 调高并发。

**实验性项目，适合受邀用户的轻量浏览，不是安全隔离的远程桌面浏览器，也不保证所有网站、视频、账号登录或所有地区的网络可用。**

## 快速安装

将完整仓库克隆到 VPS 后执行：

```sh
sudo sh install.sh
```

在 Alpine root 账户中直接执行 `sh install.sh`，不需要 sudo。一键部署命令（需要 git）：

```sh
git clone https://github.com/aptupdate-y/NanoWeb.git && cd NanoWeb && sh install.sh
```

也可以从 GitHub 下载 Release 源码压缩包，解压后运行相同脚本。请先确认仓库可信，建议发布者提供 SHA-256 校验值。不使用不明来源的 curl 管道安装器。

安装器首先提示设置**网页访问密码、内部和公网端口**，随后依次设置独立管理密码、公网 IP/域名、管理端口、是否公网开放管理后台、是否开启 CF 备用线路及 TLS 方式。密码输入不回显，不作为命令行参数传递，存储为带独立随机盐的 PBKDF2-HMAC-SHA256 摘要。

安装结束输出直连网址、管理地址以及 CF 地址（如果已开启且已获得地址）。首先可以执行无修改的环境检查：

```sh
sh install.sh --check
```

### 建议系统与资源

| 环境 | 建议 |
| --- | --- |
| Alpine Linux 3.21+ / musl | 优先，使用 apk 的 Python/aiohttp 二进制包 |
| Debian 12+、Ubuntu 22.04+ | apt，Python ≥3.10 |
| Fedora / RHEL 9 系列 | dnf/yum；若系统 Python 太旧，尝试 Python 3.11 |
| OpenVZ / LXC / NAT | 不需要 TUN/TAP、Docker 或内核模块；需 TCP 映射和正常 DNS/外网连接 |
| 内存 128 MiB 级别 | 先用直连，限制并发；内存极小或限制严格的机器不保证稳定 |
| 小于 128 MiB | 尽力支持；包管理器、TLS、并发、容器自身占用可能超限 |
| CF 备用 | Cloudflared 额外占内存及磁盘；建议留足余量 |
| 架构 | Linux x86_64 / aarch64 优先；其他架构取决于 Python 包和浏览器组件，CF 仅支持锁文件列出的架构 |

实现支持 systemd、OpenRC 和无前两者的 legacy supervisor（SysV/cron 尽力开机启动）。不需要启动或访问宿主机的 systemd。旧版 Python、限制过严的容器或不完整 init 环境可能需要管理员补齐依赖。安装器不擅自修改防火墙、路由、宿主机 NAT 配置或已占用服务。

## NAT 示例

实际公网端口由主机商控制，并不是 VM 能决定的。示例使用文档保留地址，请替换。

| 用途 | VPS 内部 TCP 端口 | 主机商公网 TCP 端口 |
| --- | ---: | ---: |
| 直连 HTTPS | 443 | 40443 |
| 管理 HTTPS（可选公网开放） | 8443 | 50443 |
| CF 本地 HTTP（可选） | 18080 | 不需要映射 |
| 地址发现页 HTTP（可选） | 8081 | 60443 |

若公网 IP 为 203.0.113.10，直连填公网端口 40443，访问 `https://203.0.113.10:40443/`。管理端默认仅绑定 127.0.0.1；若选择公开映射，则用配置的公网管理端口访问。SSH 转发示例：

```sh
ssh -p SSH公网端口 -L 8443:127.0.0.1:8443 root@你的公网IP
```

然后在当前电脑打开 `https://127.0.0.1:8443/`。已有证书如果不包含 localhost / 127.0.0.1，可以用其原有域名做本地转发访问，或使用单独安全的管理访问方式。部分浏览器需要同步配置 DNS/本地解析以匹配证书。管理后台与网页浏览入口分离，CF 仅转发浏览入口。

## HTTPS

默认生成 365 天 EC 自签名证书，包含访问主机名、localhost 和 127.0.0.1。**Service Worker 和 WebCrypto 要求受信任的安全上下文**，仅在浏览器页面跳过证书告警可能不够。请使用安全渠道获取服务端公钥证书并配置对应设备的信任；切勿把私钥分发给客户端。推荐直接使用正常受信任的 HTTPS 证书。

已有证书选择 `existing`，填写完整证书链和私钥路径。本项目不自动申请域名或 ACME 证书，不会修改 80 端口的其他服务。可用自己的域名和 DNS-01/其他适用的 ACME 方法预先获得证书；续期后由管理员将新证书链和私钥安全更新至 `/etc/nanoweb/tls.crt` 和 `/etc/nanoweb/tls.key`，保持私钥权限 600，运行 `nanowebctl restart`。IP 证书应包含正确的 IP SAN。不要关闭整台设备的 TLS 验证。

## 网页功能

- 地址栏支持 HTTP(S) 网址、搜索词、前进/后退、刷新、全屏。
- YouTube 链接可进入轻量嵌入播放器，支持常见 watch/shorts/live/youtu.be 链接与基础起播时间；可切回原网页。播放取决于网站、出站 IP、浏览器、视频的嵌入许可及网络。
- 支持 libcurl 和 Epoxy 两种浏览器端传输，切换后刷新。
- 管理后台可改站点名、首页标题、副标题、登录页标题和提示、页脚、节点标识、主题色、快捷入口（最多 12 个）、默认地址栏、默认传输和会话时间。
- 查看服务进程 RSS、运行时长、当前连接数、转发流数、流量计数、当前 CF 备用地址。流量计数为本次进程运行累计，非主机商计费数据。
- 两种密码独立；管理员修改密码后对应角色会话立即撤销（已连接的 WebSocket 最迟由定期检查断开）。进程重启后所有会话失效。

不同设备或独立浏览器配置的站点 Cookie、存储及 NanoWeb 登录会话不随链接分享。相同浏览器配置可能保留网站状态；请为不同人员使用独立浏览器配置。Cookie 不用于跨用户同步，服务不是经正式审计的多租户浏览器。切勿用于高敏感信息。

## CF 备用线路（默认关闭）

可在安装时选择开启 Cloudflare Quick Tunnel。它无需账户和自有域名，使用官方临时 `*.trycloudflare.com` 地址，重新启动后地址可能改变。该功能不承诺固定域名、SLA、中国大陆连通性或长期连续服务。详见 [Cloudflare Quick Tunnels 官方文档](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/do-more-with-tunnels/trycloudflare/)。

- 直连入口的 `/links`：线路查看页面。
- 直连入口的 `/cf.txt`：返回当前 CF 地址；未就绪返回 503。
- 直连入口的 `/cf`：跳转至当前 CF 地址。
- 选择额外 HTTP 地址发现页时，其 `/cf.txt`、`/links` 和 `/cf` 功能相同，但不提供登录、转发或管理功能。HTTP 地址可能被网络中间人修改，只适合不含秘密的地址发现；使用 HTTPS 校验具体入口。
- `nanowebctl urls` 也会获取当前随机域名。

Cloudflared 使用 HTTP/2 传输、单核 GC 调整，固定版本与 SHA-256 验证；仍可能在 128 MiB 容器上发生 OOM。若无备用线路需要，关闭 CF 是资源最省的默认方式。需要正式固定域名时应使用自己管理的域名和命名隧道，Quick Tunnel 本身不提供保留随机域名功能。

## 运维

```sh
nanowebctl status
nanowebctl doctor
nanowebctl urls
nanowebctl logs
nanowebctl restart
nanowebctl reset-password viewer
nanowebctl reset-password admin
nanowebctl stop
nanowebctl start
```

目录：

- `/opt/nanoweb`：源代码、浏览器资源及可选 cloudflared；程序文件不由服务用户写入。
- `/etc/nanoweb`：root 专属运行配置、TLS 证书、私钥、启动环境。
- `/var/lib/nanoweb/settings.json`：落地页设置与密码摘要（权限 600）。
- `/var/log/nanoweb`：服务日志、CF 地址公告；默认不记录逐条转发请求。

卸载程序并停用自启（保留设置、证书和日志）：

```sh
nanowebctl uninstall --yes
```

1.0.0 不自动原地覆盖已有安装。更新前先备份以上配置与数据，阅读新版本变更；若需完全重新安装，卸载后由管理员将保留的配置目录移至安全位置，再安装。不要直接将包含旧版文件格式和未知配置的备份覆盖新版本。脚本失败时会显示具体步骤；若已经建立服务或目录，保留它们便于排查，不会自动删除用户数据。

### 无人值守配置

先以 root 创建权限 600 的两个文件（每个第一行是一类独立密码）。示例环境变量不包含真实密码：

```sh
NANO_HOST=proxy.example.org \
NANO_DIRECT_PORT=443 NANO_PUBLIC_PORT=40443 \
NANO_ADMIN_PORT=8443 NANO_ADMIN_PUBLIC_PORT=50443 \
NANO_ADMIN_BIND=0.0.0.0 \
NANO_WEB_PASSWORD_FILE=/root/nanoweb-viewer.pass \
NANO_ADMIN_PASSWORD_FILE=/root/nanoweb-admin.pass \
sh install.sh --non-interactive
```

可选变量：`NANO_CF_PORT`（0 默认关闭）、`NANO_DISCOVERY_PORT`（0 默认关闭）、`NANO_TLS`（selfsigned/existing）、`NANO_CERT`、`NANO_KEY`、`NANO_MAX_STREAMS`（8–256，默认 48）、`NANO_MAX_CLIENTS`（1–32，默认 8）、`NANO_VENDOR_CACHE`（存有原始锁定 npm tgz 的目录）。完成安装后安全删除暂存的密码文件。端口检查仅能检查本机，不能验证主机商映射。

## 架构与限制

```text
Browser (Scramjet / Service Worker / WASM + transport)
        | HTTPS + authenticated Wisp WebSocket
        v
NanoWeb (Python + aiohttp, limited TCP streams)
        | resolved public addresses, TCP 80/443
        v
Destination website
```

代理仅支持公网 TCP 80 和 443，禁止私网、回环、链路本地、CGNAT、组播及已知自身目标；不支持任意端口 SOCKS、UDP、HTTP CONNECT 或开放公共代理。资源按全局和单客户端限制。使用邀请制，不向不受信任的用户提供服务。密码、会话和用户输入的网页仍需信任本机管理员。代理可能无法处理复杂浏览器 API、DRM、验证码、银行/登录页。请合法合规使用并遵守网站与服务商条款。

## 开发与测试

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
python scripts/fetch-vendor.py
python -m unittest discover -s tests -v
sh -n install.sh
```

测试涉及独立 Cookie、后台角色鉴权、密码修改、跨来源请求限制、Wisp 数据和流量窗口、私网目标阻止与地址发现接口。CI 包含 Ubuntu 和 Alpine 容器测试。单元测试不替代实体 NAT、各 OpenVZ 版本、实际公网/YouTube 播放实测。

## 授权

NanoWeb 以 AGPL-3.0 发布（见 LICENSE）。浏览器引擎及传输组件由 MercuryWorkshop 项目提供，依赖版本、校验值和源码入口见 [THIRD_PARTY.md](THIRD_PARTY.md)。部署者须遵守第三方许可及 AGPL 网络源码提供义务。浏览入口提供 `/source.tar.gz` 作为 NanoWeb 本身的源码下载入口；分发对应版本依赖的完整对应源码及许可仍是部署者的责任。项目不是 MercuryWorkshop、YouTube 或 Cloudflare 的官方产品。
