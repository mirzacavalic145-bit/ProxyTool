"""ProxyTool — GUI for scraping and checking proxies."""

import asyncio
import threading
import os
import sys
import logging
from datetime import datetime

import customtkinter as ctk

from scraper import scrape_all
from checker import check_proxies
from exporter import export_txt

logging.basicConfig(level=logging.INFO)

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("blue")

OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")


class ProxyToolApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.title("ProxyTool — Scraper & Checker")
        self.geometry("1100x720")
        self.minsize(900, 600)

        self.scraped_proxies: list[dict] = []
        self.checked_proxies: list[dict] = []
        self._running = False

        self._build_ui()

    # ──────────────────────────── UI ────────────────────────────

    def _build_ui(self):
        # ── Top controls ──
        top = ctk.CTkFrame(self)
        top.pack(fill="x", padx=10, pady=(10, 5))

        ctk.CTkLabel(top, text="Protocols:", font=("Segoe UI", 13, "bold")).pack(side="left", padx=(10, 5))

        self.proto_vars = {}
        for proto in ("HTTP", "HTTPS", "SOCKS4", "SOCKS5"):
            var = ctk.BooleanVar(value=True)
            self.proto_vars[proto.lower()] = var
            ctk.CTkCheckBox(top, text=proto, variable=var, width=90).pack(side="left", padx=2)

        ctk.CTkLabel(top, text="  Timeout (s):").pack(side="left", padx=(15, 2))
        self.timeout_var = ctk.StringVar(value="10")
        ctk.CTkEntry(top, textvariable=self.timeout_var, width=50).pack(side="left")

        ctk.CTkLabel(top, text="  Threads:").pack(side="left", padx=(15, 2))
        self.concurrency_var = ctk.StringVar(value="150")
        ctk.CTkEntry(top, textvariable=self.concurrency_var, width=50).pack(side="left")

        self.geo_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(top, text="Geo Lookup", variable=self.geo_var).pack(side="left", padx=(15, 0))

        # ── Buttons ──
        btn_frame = ctk.CTkFrame(self)
        btn_frame.pack(fill="x", padx=10, pady=5)

        self.scrape_btn = ctk.CTkButton(btn_frame, text="Scrape Proxies", command=self._on_scrape,
                                         fg_color="#2563eb", hover_color="#1d4ed8", width=160, height=36)
        self.scrape_btn.pack(side="left", padx=5)

        self.check_btn = ctk.CTkButton(btn_frame, text="Check Proxies", command=self._on_check,
                                        fg_color="#059669", hover_color="#047857", width=160, height=36,
                                        state="disabled")
        self.check_btn.pack(side="left", padx=5)

        self.export_btn = ctk.CTkButton(btn_frame, text="Export Results", command=self._on_export,
                                         fg_color="#7c3aed", hover_color="#6d28d9", width=160, height=36,
                                         state="disabled")
        self.export_btn.pack(side="left", padx=5)

        self.stop_btn = ctk.CTkButton(btn_frame, text="Stop", command=self._on_stop,
                                       fg_color="#dc2626", hover_color="#b91c1c", width=100, height=36,
                                       state="disabled")
        self.stop_btn.pack(side="left", padx=5)

        # ── Stats bar ──
        stats = ctk.CTkFrame(self)
        stats.pack(fill="x", padx=10, pady=2)

        self.lbl_scraped = ctk.CTkLabel(stats, text="Scraped: 0", font=("Segoe UI", 12))
        self.lbl_scraped.pack(side="left", padx=10)
        self.lbl_alive = ctk.CTkLabel(stats, text="Alive: 0", font=("Segoe UI", 12), text_color="#22c55e")
        self.lbl_alive.pack(side="left", padx=10)
        self.lbl_dead = ctk.CTkLabel(stats, text="Dead: 0", font=("Segoe UI", 12), text_color="#ef4444")
        self.lbl_dead.pack(side="left", padx=10)
        self.lbl_progress = ctk.CTkLabel(stats, text="", font=("Segoe UI", 12))
        self.lbl_progress.pack(side="left", padx=10)

        # ── Progress bar ──
        self.progress = ctk.CTkProgressBar(self, height=8)
        self.progress.pack(fill="x", padx=10, pady=2)
        self.progress.set(0)

        # ── Proxy table (using textbox as simple table) ──
        cols_frame = ctk.CTkFrame(self)
        cols_frame.pack(fill="x", padx=10, pady=(5, 0))
        header = f"{'Protocol':<10}{'IP:Port':<24}{'Speed':<10}{'Anonymity':<14}{'Country':<20}{'City':<15}"
        ctk.CTkLabel(cols_frame, text=header, font=("Consolas", 12, "bold"),
                     anchor="w").pack(fill="x", padx=5)

        self.table = ctk.CTkTextbox(self, font=("Consolas", 11), state="disabled",
                                     wrap="none")
        self.table.pack(fill="both", expand=True, padx=10, pady=(0, 5))

        # ── Log area ──
        ctk.CTkLabel(self, text="Log", font=("Segoe UI", 11, "bold"), anchor="w").pack(
            fill="x", padx=15, pady=(2, 0))
        self.log_box = ctk.CTkTextbox(self, height=100, font=("Consolas", 10), state="disabled")
        self.log_box.pack(fill="x", padx=10, pady=(0, 10))

    # ──────────────────────────── Helpers ────────────────────────────

    def _log(self, msg: str):
        ts = datetime.now().strftime("%H:%M:%S")
        self.log_box.configure(state="normal")
        self.log_box.insert("end", f"[{ts}] {msg}\n")
        self.log_box.see("end")
        self.log_box.configure(state="disabled")

    def _set_table(self, proxies: list[dict]):
        self.table.configure(state="normal")
        self.table.delete("1.0", "end")
        for p in proxies:
            addr = f"{p['ip']}:{p['port']}"
            speed = f"{p.get('speed_ms', '?')}ms"
            anon = p.get("anonymity", "?")
            country = p.get("country", "?")
            city = p.get("city", "")
            line = f"{p['protocol']:<10}{addr:<24}{speed:<10}{anon:<14}{country:<20}{city:<15}\n"
            self.table.insert("end", line)
        self.table.configure(state="disabled")

    def _update_stats(self):
        alive = len(self.checked_proxies)
        dead = len(self.scraped_proxies) - alive if self.scraped_proxies else 0
        self.lbl_scraped.configure(text=f"Scraped: {len(self.scraped_proxies)}")
        self.lbl_alive.configure(text=f"Alive: {alive}")
        self.lbl_dead.configure(text=f"Dead: {dead}")

    def _set_running(self, running: bool):
        self._running = running
        state_on = "normal"
        state_off = "disabled"
        self.scrape_btn.configure(state=state_off if running else state_on)
        self.check_btn.configure(state=state_off if running or not self.scraped_proxies else state_on)
        self.export_btn.configure(state=state_off if running or not self.checked_proxies else state_on)
        self.stop_btn.configure(state=state_on if running else state_off)

    # ──────────────────────────── Actions ────────────────────────────

    def _on_scrape(self):
        protocols = [p for p, var in self.proto_vars.items() if var.get()]
        if not protocols:
            self._log("ERROR: Select at least one protocol.")
            return

        self._set_running(True)
        self.scraped_proxies = []
        self.checked_proxies = []
        self._update_stats()
        self.progress.set(0)
        self._log(f"Scraping proxies ({', '.join(p.upper() for p in protocols)})...")

        self._cancel = False

        def _run():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            source_count = [0]

            def cb(url, count):
                source_count[0] += 1
                self.after(0, lambda: self._log(f"  [{source_count[0]}] {count} proxies from {url.split('/')[2]}"))

            try:
                proxies = loop.run_until_complete(scrape_all(protocols, callback=cb))
            except Exception as e:
                self.after(0, lambda: self._log(f"ERROR: {e}"))
                self.after(0, lambda: self._set_running(False))
                return
            finally:
                loop.close()

            self.scraped_proxies = proxies
            self.after(0, lambda: self._log(f"Scraping complete — {len(proxies)} unique proxies found."))
            self.after(0, self._update_stats)
            self.after(0, lambda: self.progress.set(1))
            self.after(0, lambda: self._set_running(False))

        threading.Thread(target=_run, daemon=True).start()

    def _on_check(self):
        if not self.scraped_proxies:
            return

        self._set_running(True)
        self.checked_proxies = []
        self._update_stats()
        self.progress.set(0)
        self._cancel = False

        try:
            timeout = float(self.timeout_var.get())
        except ValueError:
            timeout = 10.0
        try:
            concurrency = int(self.concurrency_var.get())
        except ValueError:
            concurrency = 150
        check_geo = self.geo_var.get()

        total = len(self.scraped_proxies)
        self._log(f"Checking {total} proxies (timeout={timeout}s, concurrency={concurrency})...")

        alive_count = [0]
        dead_count = [0]

        def cb(checked, total_count, result):
            if result:
                alive_count[0] += 1
                self.checked_proxies.append(result)
            else:
                dead_count[0] += 1

            if checked % 20 == 0 or checked == total_count:
                pct = checked / total_count if total_count else 0
                self.after(0, lambda c=checked, t=total_count, a=alive_count[0], d=dead_count[0]: (
                    self.progress.set(c / t),
                    self.lbl_alive.configure(text=f"Alive: {a}"),
                    self.lbl_dead.configure(text=f"Dead: {d}"),
                    self.lbl_progress.configure(text=f"Checked: {c}/{t}"),
                ))

        def _run():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                results = loop.run_until_complete(
                    check_proxies(self.scraped_proxies, concurrency, timeout, check_geo, cb)
                )
            except Exception as e:
                self.after(0, lambda: self._log(f"ERROR: {e}"))
                self.after(0, lambda: self._set_running(False))
                return
            finally:
                loop.close()

            self.checked_proxies = results
            self.after(0, lambda: self._set_table(results))
            self.after(0, lambda: self._log(f"Check complete — {len(results)}/{total} alive."))
            self.after(0, self._update_stats)
            self.after(0, lambda: self.progress.set(1))
            self.after(0, lambda: self.lbl_progress.configure(text="Done"))
            self.after(0, lambda: self._set_running(False))

        threading.Thread(target=_run, daemon=True).start()

    def _on_export(self):
        if not self.checked_proxies:
            return
        try:
            files = export_txt(self.checked_proxies, OUTPUT_DIR)
            self._log(f"Exported {len(self.checked_proxies)} proxies to:")
            for f in files:
                self._log(f"  → {f}")
        except Exception as e:
            self._log(f"Export error: {e}")

    def _on_stop(self):
        self._cancel = True
        self._log("Stop requested — finishing current tasks...")
        self._set_running(False)


def main():
    app = ProxyToolApp()
    app.mainloop()


if __name__ == "__main__":
    main()
