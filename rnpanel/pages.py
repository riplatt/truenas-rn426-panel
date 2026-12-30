import subprocess, socket, glob, re

# Virtual container/VM bridge interfaces whose internal IPs (e.g. Docker
# 172.16.x.1 on TrueNAS SCALE) should not clutter the Hostname/IP page.
# Real user bridges like br0/br1 and VPN interfaces like tailscale0/wg0 stay.
_SKIP_IFACE_RE = re.compile(
    r"^(?:docker\d*|br-[0-9a-f]{12}|veth|cni\d*|flannel|kube|virbr|podman)", re.I)

# --------------------------------------------------------------------------
# Info pages -- each returns (line1, line2)
# --------------------------------------------------------------------------
def _sh(cmd):
    try:
        return subprocess.check_output(cmd, shell=True, text=True, timeout=4).strip()
    except Exception:
        return ""

def _ip():
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("1.1.1.1", 80))
        ip = s.getsockname()[0]; s.close(); return ip
    except Exception:
        return "no-ip"

def _parse_ips(ip_out, primary=None):
    """Parse `ip -4 -o addr show scope global` output into a deduplicated list
    of IPv4 addresses, placing `primary` first when valid. Pure function."""
    ips = []
    if primary and primary != "no-ip":
        ips.append(primary)
    for line in (ip_out or "").splitlines():
        parts = line.split()
        if len(parts) >= 2 and _SKIP_IFACE_RE.match(parts[1].rstrip(":")):
            continue
        try:
            idx = parts.index("inet")
        except ValueError:
            continue
        if idx + 1 < len(parts):
            addr = parts[idx + 1].split("/", 1)[0]
            if addr and addr not in ips:
                ips.append(addr)
    return ips or ["no-ip"]

def _ips():
    return _parse_ips(_sh("ip -4 -o addr show scope global"), _ip())

def page_host(sub=0):
    host = socket.gethostname()
    ips = _ips()
    if len(ips) == 1:
        return (host[:12], ips[0])
    pos = sub % len(ips)
    tag = " %d/%d" % (pos + 1, len(ips))
    return (host[:12 - len(tag)] + tag, ips[pos])
page_host.has_sub = True

def _parse_pools(zpool_out):
    """Parse `zpool list -H -o name,health,cap` into (name, health, cap) tuples,
    ordering data pools ahead of TrueNAS's boot-pool. Pure function."""
    data, boot = [], []
    for line in (zpool_out or "").splitlines():
        p = line.split()
        if len(p) < 3:
            continue
        item = (p[0], p[1], p[2])
        if p[0] == "boot-pool":
            boot.append(item)
        else:
            data.append(item)
    return data + boot

def page_pool(sub=0):
    pools = _parse_pools(_sh("zpool list -H -o name,health,cap"))
    if not pools:
        return ("Pool", "n/a")
    if len(pools) == 1:
        name, health, cap = pools[0]
        return ("Pool " + name[:7], "%s %s" % (health[:7], cap))
    pos = sub % len(pools)
    name, health, cap = pools[pos]
    tag = " %d/%d" % (pos + 1, len(pools))
    return (name[:12 - len(tag)] + tag, "%s %s" % (health[:7], cap))
page_pool.has_sub = True

def page_temp():
    t = fan = ""
    for hw in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        try:
            if open(hw + "/name").read().strip() == "coretemp":
                t = "CPU %dC" % max(int(open(f).read()) // 1000 for f in glob.glob(hw + "/temp*_input"))
        except Exception:
            pass
    for hw in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        try:
            for f in sorted(glob.glob(hw + "/fan*_input")):
                r = int(open(f).read())
                if r > 0:
                    fan = "Fan %drpm" % r; break
            if fan:
                break
        except Exception:
            pass
    return (t or "CPU ?", fan or "Fan ?")

def page_uptime():
    up = float(open("/proc/uptime").read().split()[0])
    d, h, m = int(up // 86400), int((up % 86400) // 3600), int((up % 3600) // 60)
    la = open("/proc/loadavg").read().split()[0]
    return ("Up %dd %dh" % (d, h) if d else "Up %dh %dm" % (h, m), "Load " + la)

PAGES = [page_host, page_pool, page_temp, page_uptime]
