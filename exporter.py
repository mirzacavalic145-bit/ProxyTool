"""Export checked proxies to text files."""

import os
from datetime import datetime


def export_txt(proxies: list[dict], output_dir: str = ".", split_by_protocol: bool = True) -> list[str]:
    """
    Save proxies to text files.

    Returns list of file paths written.
    """
    os.makedirs(output_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    files_written: list[str] = []

    # ── Combined file ──
    combined_path = os.path.join(output_dir, f"proxies_all_{timestamp}.txt")
    with open(combined_path, "w", encoding="utf-8") as f:
        f.write(f"# Proxy list — {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"# Total: {len(proxies)} working proxies\n")
        f.write(f"# Format: protocol://ip:port | speed | anonymity | country\n")
        f.write("#" + "=" * 79 + "\n\n")
        for p in proxies:
            country = p.get("country_code", "??")
            city = p.get("city", "")
            location = f"{country}"
            if city:
                location += f"/{city}"
            line = (
                f"{p['protocol']}://{p['ip']}:{p['port']}"
                f" | {p.get('speed_ms', '?')}ms"
                f" | {p.get('anonymity', '?')}"
                f" | {location}"
            )
            f.write(line + "\n")
    files_written.append(combined_path)

    # ── Per-protocol files ──
    if split_by_protocol:
        by_proto: dict[str, list[dict]] = {}
        for p in proxies:
            by_proto.setdefault(p["protocol"], []).append(p)

        for proto, plist in by_proto.items():
            path = os.path.join(output_dir, f"proxies_{proto}_{timestamp}.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write(f"# {proto.upper()} proxies — {len(plist)} working\n\n")
                for p in plist:
                    f.write(f"{p['ip']}:{p['port']}\n")
            files_written.append(path)

    # ── Elite-only file ──
    elite = [p for p in proxies if p.get("anonymity") == "Elite"]
    if elite:
        path = os.path.join(output_dir, f"proxies_elite_{timestamp}.txt")
        with open(path, "w", encoding="utf-8") as f:
            f.write(f"# Elite (high anonymity) proxies — {len(elite)} working\n\n")
            for p in elite:
                f.write(f"{p['protocol']}://{p['ip']}:{p['port']}\n")
        files_written.append(path)

    return files_written
