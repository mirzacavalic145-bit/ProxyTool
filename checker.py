"""Proxy checker — tests connectivity, speed, anonymity, and geo location."""

import asyncio
import time
import logging

import aiohttp
from aiohttp_socks import ProxyConnector, ProxyType

logger = logging.getLogger(__name__)

# Public endpoints used for checking
_JUDGE_URL = "http://httpbin.org/get"
_GEO_URL = "https://ipapi.co/{ip}/json/"
_MY_IP_URL = "https://api.ipify.org?format=text"

PROXY_TYPE_MAP = {
    "http": ProxyType.HTTP,
    "https": ProxyType.HTTP,
    "socks4": ProxyType.SOCKS4,
    "socks5": ProxyType.SOCKS5,
}

_real_ip: str | None = None


async def _get_real_ip() -> str:
    """Fetch our real public IP once (used for anonymity check)."""
    global _real_ip
    if _real_ip:
        return _real_ip
    try:
        async with aiohttp.ClientSession() as s:
            async with s.get(_MY_IP_URL, timeout=aiohttp.ClientTimeout(total=10)) as r:
                _real_ip = (await r.text()).strip()
    except Exception:
        _real_ip = ""
    return _real_ip


async def _get_geo(session: aiohttp.ClientSession, ip: str) -> dict:
    """Look up country / city for an IP."""
    try:
        url = _GEO_URL.format(ip=ip)
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=8)) as r:
            if r.status == 200:
                data = await r.json(content_type=None)
                return {
                    "country": data.get("country_name", "Unknown"),
                    "country_code": data.get("country_code", "??"),
                    "city": data.get("city", ""),
                    "region": data.get("region", ""),
                }
    except Exception:
        pass
    return {"country": "Unknown", "country_code": "??", "city": "", "region": ""}


def _anonymity_level(judge_headers: dict, real_ip: str, proxy_ip: str) -> str:
    """
    Determine anonymity level from the judge response headers.
    - Transparent: forwards real IP in headers
    - Anonymous: identifies as proxy but hides real IP
    - Elite: no proxy indicators, real IP hidden
    """
    headers_str = str(judge_headers).lower()
    real_ip = real_ip or ""

    if real_ip and real_ip in headers_str:
        return "Transparent"

    proxy_indicators = ["via", "x-forwarded-for", "x-proxy-id", "forwarded"]
    origin = judge_headers.get("origin", "")
    all_values = " ".join(str(v) for v in judge_headers.values()).lower()

    if real_ip and real_ip in all_values:
        return "Transparent"

    for indicator in proxy_indicators:
        if indicator in headers_str and indicator in {k.lower() for k in judge_headers.get("headers", {})}:
            return "Anonymous"

    return "Elite"


async def check_proxy(proxy: dict, timeout_sec: float = 10, check_geo: bool = True) -> dict | None:
    """
    Check a single proxy. Returns enriched dict or None if dead.
    """
    ip = proxy["ip"]
    port = proxy["port"]
    protocol = proxy["protocol"]

    proxy_type = PROXY_TYPE_MAP.get(protocol)
    if not proxy_type:
        return None

    proxy_url = f"{protocol}://{ip}:{port}"

    try:
        connector = ProxyConnector(
            proxy_type=proxy_type,
            host=ip,
            port=port,
            rdns=True,
        )
        client_timeout = aiohttp.ClientTimeout(total=timeout_sec)

        start = time.perf_counter()
        async with aiohttp.ClientSession(connector=connector, timeout=client_timeout) as session:
            async with session.get(_JUDGE_URL) as resp:
                elapsed = round((time.perf_counter() - start) * 1000)  # ms
                if resp.status != 200:
                    return None
                data = await resp.json(content_type=None)
    except Exception:
        return None

    real_ip = await _get_real_ip()
    anonymity = _anonymity_level(data, real_ip, ip)

    result = {
        **proxy,
        "speed_ms": elapsed,
        "anonymity": anonymity,
        "alive": True,
    }

    if check_geo:
        async with aiohttp.ClientSession() as geo_session:
            geo = await _get_geo(geo_session, ip)
            result.update(geo)

    return result


async def check_proxies(
    proxies: list[dict],
    concurrency: int = 100,
    timeout_sec: float = 10,
    check_geo: bool = True,
    callback=None,
) -> list[dict]:
    """
    Check a list of proxies concurrently.

    callback: optional func(checked_count, total, result_or_none) called per proxy.
    """
    real_ip = await _get_real_ip()
    alive: list[dict] = []
    sem = asyncio.Semaphore(concurrency)
    checked = 0
    total = len(proxies)

    async def _worker(proxy: dict):
        nonlocal checked
        async with sem:
            result = await check_proxy(proxy, timeout_sec, check_geo)
            checked += 1
            if result:
                alive.append(result)
            if callback:
                callback(checked, total, result)

    tasks = [_worker(p) for p in proxies]
    await asyncio.gather(*tasks, return_exceptions=True)

    alive.sort(key=lambda p: p.get("speed_ms", 99999))
    logger.info("Alive: %d / %d", len(alive), total)
    return alive
