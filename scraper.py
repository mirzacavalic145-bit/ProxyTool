"""Proxy scraper — pulls free proxies from multiple public sources."""

import re
import asyncio
import logging
from dataclasses import dataclass, field

import aiohttp
from bs4 import BeautifulSoup

logger = logging.getLogger(__name__)

SOURCES = [
    # (url, parser_name)
    ("https://api.proxyscrape.com/v2/?request=getproxies&protocol=http&timeout=10000&country=all", "plain"),
    ("https://api.proxyscrape.com/v2/?request=getproxies&protocol=socks4&timeout=10000&country=all", "plain"),
    ("https://api.proxyscrape.com/v2/?request=getproxies&protocol=socks5&timeout=10000&country=all", "plain"),
    ("https://www.proxy-list.download/api/v1/get?type=http", "plain"),
    ("https://www.proxy-list.download/api/v1/get?type=https", "plain"),
    ("https://www.proxy-list.download/api/v1/get?type=socks4", "plain"),
    ("https://www.proxy-list.download/api/v1/get?type=socks5", "plain"),
    ("https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/http.txt", "plain"),
    ("https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks4.txt", "plain"),
    ("https://raw.githubusercontent.com/TheSpeedX/PROXY-List/master/socks5.txt", "plain"),
    ("https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/http.txt", "plain"),
    ("https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/https.txt", "plain"),
    ("https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/socks4.txt", "plain"),
    ("https://raw.githubusercontent.com/ShiftyTR/Proxy-List/master/socks5.txt", "plain"),
    ("https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/http.txt", "plain"),
    ("https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks4.txt", "plain"),
    ("https://raw.githubusercontent.com/monosans/proxy-list/main/proxies/socks5.txt", "plain"),
    ("https://raw.githubusercontent.com/hookzof/socks5_list/master/proxy.txt", "plain"),
    ("https://raw.githubusercontent.com/clarketm/proxy-list/master/proxy-list-raw.txt", "plain"),
    ("https://raw.githubusercontent.com/mmpx12/proxy-list/master/http.txt", "plain"),
    ("https://raw.githubusercontent.com/mmpx12/proxy-list/master/https.txt", "plain"),
    ("https://raw.githubusercontent.com/mmpx12/proxy-list/master/socks4.txt", "plain"),
    ("https://raw.githubusercontent.com/mmpx12/proxy-list/master/socks5.txt", "plain"),
    ("https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTP_RAW.txt", "plain"),
    ("https://raw.githubusercontent.com/roosterkid/openproxylist/main/HTTPS_RAW.txt", "plain"),
    ("https://raw.githubusercontent.com/roosterkid/openproxylist/main/SOCKS4_RAW.txt", "plain"),
    ("https://raw.githubusercontent.com/roosterkid/openproxylist/main/SOCKS5_RAW.txt", "plain"),
]

# Map URL keywords to protocol type
def _guess_protocol(url: str) -> str:
    url_lower = url.lower()
    if "socks5" in url_lower:
        return "socks5"
    if "socks4" in url_lower:
        return "socks4"
    if "https" in url_lower and "protocol=https" in url_lower:
        return "https"
    # Most raw lists labelled "http" are really http
    return "http"


_IP_PORT_RE = re.compile(r"(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}):(\d{2,5})")


def _parse_plain(text: str) -> list[tuple[str, int]]:
    """Extract ip:port pairs from plain text."""
    results = []
    for match in _IP_PORT_RE.finditer(text):
        ip = match.group(1)
        port = int(match.group(2))
        if 0 < port < 65536:
            results.append((ip, port))
    return results


async def _fetch_source(session: aiohttp.ClientSession, url: str, callback=None) -> list[dict]:
    """Fetch and parse a single proxy source."""
    protocol = _guess_protocol(url)
    proxies = []
    try:
        async with session.get(url, timeout=aiohttp.ClientTimeout(total=15)) as resp:
            if resp.status != 200:
                logger.warning("HTTP %d from %s", resp.status, url)
                return []
            text = await resp.text(errors="replace")
    except Exception as exc:
        logger.debug("Failed to fetch %s: %s", url, exc)
        return []

    for ip, port in _parse_plain(text):
        proxies.append({
            "ip": ip,
            "port": port,
            "protocol": protocol,
            "source": url,
        })

    if callback:
        callback(url, len(proxies))
    return proxies


async def scrape_all(protocols: list[str] | None = None, callback=None) -> list[dict]:
    """
    Scrape all sources and return deduplicated proxy list.

    protocols: filter e.g. ["http", "socks5"]. None = all.
    callback:  optional func(source_url, count) called per source.
    """
    filtered_sources = SOURCES
    if protocols:
        protocols_lower = {p.lower() for p in protocols}
        filtered_sources = [
            (url, parser) for url, parser in SOURCES
            if _guess_protocol(url) in protocols_lower
        ]

    connector = aiohttp.TCPConnector(limit=30, ssl=False)
    async with aiohttp.ClientSession(connector=connector) as session:
        tasks = [_fetch_source(session, url, callback) for url, _ in filtered_sources]
        results = await asyncio.gather(*tasks, return_exceptions=True)

    all_proxies: list[dict] = []
    seen: set[str] = set()
    for result in results:
        if isinstance(result, Exception):
            continue
        for proxy in result:
            key = f"{proxy['ip']}:{proxy['port']}"
            if key not in seen:
                seen.add(key)
                all_proxies.append(proxy)

    logger.info("Scraped %d unique proxies", len(all_proxies))
    return all_proxies
