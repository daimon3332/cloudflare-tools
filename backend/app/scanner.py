import asyncio
import ipaddress
import random
import socket
import ssl
import time
from collections import Counter
from datetime import datetime
from typing import Callable, Awaitable

from .models import ScanRequest, ScanResult
from .rules import rule_store

CF_IPV4_CIDRS = [
    "103.21.244.0/22", "103.22.200.0/22", "103.31.4.0/22", "104.16.0.0/13",
    "104.24.0.0/14", "108.162.192.0/18", "131.0.72.0/22", "141.101.64.0/18",
    "162.158.0.0/15", "172.64.0.0/13", "173.245.48.0/20", "188.114.96.0/20",
    "190.93.240.0/20", "197.234.240.0/22", "198.41.128.0/17",
]

CF_IPV6_CIDRS = [
    "2400:cb00::/32", "2606:4700::/32", "2803:f800::/32", "2405:b500::/32",
    "2405:8100::/32", "2a06:98c0::/29", "2c0f:f248::/32",
]

AIRPORT_CODES = {
    "HKG": "香港", "TPE": "台湾台北", "KHH": "台湾高雄", "MFM": "澳门",
    "NRT": "日本东京", "HND": "日本东京羽田", "KIX": "日本大阪", "NGO": "日本名古屋", "FUK": "日本福冈",
    "ICN": "韩国首尔仁川", "SIN": "新加坡", "BKK": "泰国曼谷", "KUL": "马来西亚吉隆坡",
    "CGK": "印尼雅加达", "MNL": "菲律宾马尼拉", "SGN": "越南胡志明市", "HAN": "越南河内",
    "SJC": "美国加州圣何塞", "LAX": "美国洛杉矶", "SEA": "美国西雅图", "PDX": "美国波特兰",
    "SFO": "美国旧金山", "LAS": "美国拉斯维加斯", "DFW": "美国达拉斯", "IAH": "美国休斯敦",
    "ORD": "美国芝加哥", "ATL": "美国亚特兰大", "MIA": "美国迈阿密",
    "IAD": "美国华盛顿/弗吉尼亚阿什本", "EWR": "美国新泽西/纽约都会区", "JFK": "美国纽约",
    "BOS": "美国波士顿", "LHR": "英国伦敦", "MAN": "英国曼彻斯特", "CDG": "法国巴黎",
    "FRA": "德国法兰克福", "MUC": "德国慕尼黑", "AMS": "荷兰阿姆斯特丹",
    "MAD": "西班牙马德里", "BCN": "西班牙巴塞罗那", "LIS": "葡萄牙里斯本",
    "MXP": "意大利米兰", "FCO": "意大利罗马", "ZRH": "瑞士苏黎世",
    "VIE": "奥地利维也纳", "WAW": "波兰华沙", "PRG": "捷克布拉格",
    "ARN": "瑞典斯德哥尔摩", "CPH": "丹麦哥本哈根", "HEL": "芬兰赫尔辛基",
    "DUB": "爱尔兰都柏林", "SYD": "澳大利亚悉尼", "MEL": "澳大利亚墨尔本",
    "BNE": "澳大利亚布里斯班", "PER": "澳大利亚珀斯", "AKL": "新西兰奥克兰",
    "GRU": "巴西圣保罗", "GIG": "巴西里约热内卢", "EZE": "阿根廷布宜诺斯艾利斯",
    "SCL": "智利圣地亚哥", "LIM": "秘鲁利马", "BOG": "哥伦比亚波哥大",
    "MEX": "墨西哥墨西哥城", "JNB": "南非约翰内斯堡", "CPT": "南非开普敦",
    "CAI": "埃及开罗", "NBO": "肯尼亚内罗毕", "DXB": "阿联酋迪拜", "DOH": "卡塔尔多哈",
}

Progress = Callable[[dict], Awaitable[None]]
TLS_PORTS = {443, 2053, 2083, 2087, 2096, 8443}
PLAIN_PORTS = {80, 8080, 8880, 2052, 2082, 2086, 2095}


def region_name(code: str) -> str:
    return AIRPORT_CODES.get(code, code or "未知地区")


def region_label(code: str) -> str:
    return f"{code}（{region_name(code)}）" if code else "未知地区"


def random_ip(network):
    start = int(network.network_address) + 1
    end = int(network.broadcast_address) - 1
    return str(ipaddress.ip_address(random.randint(start, end)))


def generate_ipv4(limit: int | None) -> list[str]:
    subnets = []
    for cidr in CF_IPV4_CIDRS:
        subnets.extend(list(ipaddress.ip_network(cidr, strict=False).subnets(new_prefix=24)))
    limit = limit or len(subnets)
    first = random.sample(subnets, min(limit, len(subnets)))
    ips = [random_ip(item) for item in first]
    while len(ips) < limit:
        ips.append(random_ip(random.choice(subnets)))
    return ips


def generate_ipv6(limit: int | None) -> list[str]:
    networks = [ipaddress.ip_network(cidr, strict=False) for cidr in CF_IPV6_CIDRS]
    limit = limit or 700
    return [random_ip(random.choice(networks)) for _ in range(limit)]


def distribute_targets(ips: list[str], ports: list[int], total: int | None) -> list[tuple[str, int]]:
    targets = [(ip, port) for ip in ips for port in ports]
    random.shuffle(targets)
    return targets[:total] if total else targets


def socket_address(ip: str, port: int):
    return (ip, port, 0, 0) if ":" in ip else (ip, port)


async def tcp_ping(ip: str, port: int, timeout: float = 1.0) -> float | None:
    family = socket.AF_INET6 if ":" in ip else socket.AF_INET
    sock = socket.socket(family, socket.SOCK_STREAM)
    sock.setblocking(False)
    start = time.perf_counter()
    try:
        await asyncio.wait_for(asyncio.get_running_loop().sock_connect(sock, socket_address(ip, port)), timeout=timeout)
        return round((time.perf_counter() - start) * 1000, 2)
    except Exception:
        return None
    finally:
        sock.close()


async def measure_latency(ip: str, port: int) -> float | None:
    values = []
    for _ in range(2):
        latency = await tcp_ping(ip, port)
        if latency is not None:
            values.append(latency)
        await asyncio.sleep(0.03)
    return min(values) if values else None


def open_cf_socket(ip: str, port: int, use_tls: bool, timeout: float = 3.0):
    if ":" in ip:
        raw = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
        raw.settimeout(timeout)
        raw.connect(socket_address(ip, port))
    else:
        raw = socket.create_connection((ip, port), timeout=timeout)
    raw.settimeout(timeout)
    if not use_tls:
        return raw
    ssl_ctx = ssl.create_default_context()
    ssl_ctx.check_hostname = False
    ssl_ctx.verify_mode = ssl.CERT_NONE
    return ssl_ctx.wrap_socket(raw, server_hostname="speed.cloudflare.com")


def recv_http(sock, limit: int = 65536) -> bytes:
    data = b""
    while len(data) < limit:
        try:
            chunk = sock.recv(4096)
        except socket.timeout:
            break
        if not chunk:
            break
        data += chunk
        if b"\ncolo=" in data or b"\r\n\r\n" in data and len(data) > 4096:
            break
    return data


def parse_colo(data: bytes) -> str | None:
    text = data.decode("utf-8", errors="ignore")
    for line in text.splitlines():
        if line.startswith("colo="):
            code = line.split("=", 1)[1].strip().upper()
            if code and code != "UNKNOWN":
                return code
        if line.lower().startswith("cf-ray:") and "-" in line:
            code = line.rsplit("-", 1)[-1].strip().upper()
            if len(code) == 3 and code.isalpha():
                return code
    return None


def get_colo_sync(ip: str, port: int) -> str | None:
    modes = [True] if port in TLS_PORTS else [False] if port in PLAIN_PORTS else [True, False]
    req = b"GET /cdn-cgi/trace HTTP/1.1\r\nHost: speed.cloudflare.com\r\nUser-Agent: Mozilla/5.0\r\nConnection: close\r\n\r\n"
    for use_tls in modes:
        sock = None
        try:
            sock = open_cf_socket(ip, port, use_tls, timeout=3)
            sock.sendall(req)
            code = parse_colo(recv_http(sock))
            if code:
                return code
        except Exception:
            continue
        finally:
            if sock:
                try:
                    sock.close()
                except Exception:
                    pass
    return None


async def get_colo(ip: str, port: int) -> str | None:
    return await asyncio.to_thread(get_colo_sync, ip, port)


def measure_download_speed_sync(ip: str, port: int, duration_limit: float = 3.0) -> float | None:
    use_tls = port in TLS_PORTS
    req = b"GET /__down?bytes=50000000 HTTP/1.1\r\nHost: speed.cloudflare.com\r\nUser-Agent: Mozilla/5.0\r\nAccept: */*\r\nConnection: close\r\n\r\n"
    sock = None
    body = 0
    header = b""
    header_done = False
    start = time.perf_counter()
    try:
        sock = open_cf_socket(ip, port, use_tls, timeout=3)
        sock.sendall(req)
        while time.perf_counter() - start < duration_limit:
            chunk = sock.recv(65536)
            if not chunk:
                break
            if header_done:
                body += len(chunk)
                continue
            header += chunk
            if b"\r\n\r\n" in header:
                header_done = True
                body += len(header.split(b"\r\n\r\n", 1)[1])
        elapsed = max(time.perf_counter() - start, 0.1)
        return round(body / 1024 / 1024 / elapsed, 2) if body else None
    except Exception:
        return None
    finally:
        if sock:
            try:
                sock.close()
            except Exception:
                pass


async def measure_download_speed(ip: str, port: int) -> float | None:
    return await asyncio.to_thread(measure_download_speed_sync, ip, port)


def apply_rule(results: list[ScanResult], request: ScanRequest) -> list[ScanResult]:
    active = rule_store.active_rule(request.rule_id)
    regions = [x.upper() for x in (request.regions or [])]
    quota = {}
    if active:
        if not regions:
            regions = [x.upper() for x in active.regions]
        quota = {k.upper(): v for k, v in active.quota.items()}
    ordered = sorted(results, key=lambda item: item.latency)
    if quota:
        selected: list[ScanResult] = []
        for code, value in quota.items():
            group = [item for item in ordered if item.iata_code == code]
            selected.extend(group if value == "all" else group[: int(value)])
        return selected
    if regions:
        allow = set(regions)
        return [item for item in ordered if item.iata_code in allow]
    return ordered


class Scanner:
    def __init__(self, request: ScanRequest, progress: Progress, stop_event: asyncio.Event):
        self.request = request
        self.progress = progress
        self.stop_event = stop_event
        self.results: list[ScanResult] = []

    async def emit(self, payload: dict):
        await self.progress(payload)

    async def run(self) -> list[ScanResult]:
        port_count = max(len(self.request.ports), 1)
        ip_count = max((self.request.scan_count or 0) // port_count + (1 if (self.request.scan_count or 0) % port_count else 0), 1) if self.request.scan_count else None
        ips = generate_ipv4(ip_count) if self.request.ip_version == 4 else generate_ipv6(ip_count)
        targets = distribute_targets(ips, self.request.ports, self.request.scan_count)
        total = len(targets)
        await self.emit({"type": "log", "message": f"生成 {len(ips)} 个 IPv{self.request.ip_version} IP，总测试目标 {total}，端口 {','.join(map(str, self.request.ports))}"})
        semaphore = asyncio.Semaphore(self.request.workers)
        start = time.time()
        completed = 0

        allowed_regions = {code.upper() for code in self.request.regions}

        async def test(ip: str, port: int):
            async with semaphore:
                if self.stop_event.is_set():
                    return None
                latency = await measure_latency(ip, port)
                if latency is None or latency > self.request.latency_limit:
                    return None
                colo = await get_colo(ip, port)
                if not colo or (allowed_regions and colo not in allowed_regions):
                    return None
                return ScanResult(
                    ip=ip,
                    port=port,
                    latency=latency,
                    iata_code=colo,
                    region=region_name(colo),
                    scan_time=datetime.now().strftime("%H:%M:%S"),
                )

        tasks = [asyncio.create_task(test(ip, port)) for ip, port in targets]
        for future in asyncio.as_completed(tasks):
            if self.stop_event.is_set():
                for task in tasks:
                    task.cancel()
                break
            item = await future
            completed += 1
            if item:
                self.results.append(item)
            elapsed = max(time.time() - start, 0.1)
            if completed % 20 == 0 or completed == total:
                await self.emit({
                    "type": "progress",
                    "current": completed,
                    "total": total,
                    "available": len(self.results),
                    "speed": round(completed / elapsed, 1),
                    "message": f"已完成 {completed}/{total}，可用 {len(self.results)}",
                })
        filtered = apply_rule(self.results, self.request)
        counts = Counter(result.iata_code for result in self.results)
        await self.emit({"type": "log", "message": "扫描完成！统计信息："})
        await self.emit({"type": "log", "message": f"可用 IPv{self.request.ip_version} 地址: {len(self.results)} 个"})
        await self.emit({"type": "log", "message": f"地区统计（共 {len(counts)} 个不同地区）：" })
        for code, count in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
            await self.emit({"type": "log", "message": f"  {region_label(code)}: {count}个IP"})
        await self.emit({"type": "log", "message": f"扫描端口: {','.join(map(str, self.request.ports))}"})
        await self.emit({"type": "log", "message": f"当前规则可保留: {len(filtered)} 个"})
        return sorted(self.results, key=lambda item: item.latency)
