#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fast_cache.py - Karagöz Express Saliselik Açılış & Sorgulama Altyapısı (Yalnızca Stdlib — <3 ms import)
1. TTLCache: 60 saniye TTL'li, thread-safe bellek içi (In-Memory RAM) kargo önbelleği
2. LocalTrackingStore: Son sorgulanan kargoları disk üzerinde kalıcı tutan yerel depo (LocalStorage eşdeğeri)
   — 0ms anında gösterim + Stale-While-Revalidate + Prefetch desteği
3. HealthKeepAliveService: Veritabanını yormayan hafif `/api/health` (200 OK) uç noktası ve
   10 dakikalık sessiz arka plan ping mekanizması.
"""

import json
import os
import threading
import time
import urllib.request
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, List, Optional, Tuple


class TTLCache:
    """Thread-safe, 60 saniye TTL'li LRU Bellek İçi (RAM) Önbellek."""

    def __init__(self, ttl_seconds: float = 60.0, max_size: int = 512) -> None:
        self.ttl_seconds = float(ttl_seconds)
        self.max_size = int(max_size)
        self._lock = threading.Lock()
        self._store: OrderedDict[str, Tuple[float, int, Any]] = OrderedDict()
        self.hits: int = 0
        self.misses: int = 0

    def get(self, key: str, expected_version: Optional[int] = None) -> Optional[Any]:
        k = key.strip().upper()
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(k)
            if entry is None:
                self.misses += 1
                return None
            exp_ts, ver, val = entry
            if now > exp_ts or (expected_version is not None and ver != expected_version):
                self._store.pop(k, None)
                self.misses += 1
                return None
            self._store.move_to_end(k)
            self.hits += 1
            return val

    def set(self, key: str, value: Any, version: int = 0) -> None:
        k = key.strip().upper()
        exp_ts = time.monotonic() + self.ttl_seconds
        with self._lock:
            self._store[k] = (exp_ts, version, value)
            self._store.move_to_end(k)
            while len(self._store) > self.max_size:
                self._store.popitem(last=False)

    def invalidate(self, key: Optional[str] = None) -> None:
        with self._lock:
            if key is None:
                self._store.clear()
            else:
                self._store.pop(key.strip().upper(), None)

    def stats(self) -> Dict[str, Any]:
        with self._lock:
            return {"size": len(self._store), "hits": self.hits, "misses": self.misses, "ttl_s": self.ttl_seconds}


class LocalTrackingStore:
    """
    Tarayıcıdaki localStorage eşdeğeri kalıcı yerel kargo önbelleği (`assets/recent_tracking_cache.json`).
    Son aranan takip numaralarını ve özet verilerini saklayarak 0ms ilk görünüm ve Stale-While-Revalidate sağlar.
    """

    def __init__(self, filepath: str, max_items: int = 10) -> None:
        self.filepath = filepath
        self.max_items = max_items
        self._lock = threading.Lock()
        self._data: Dict[str, Any] = {"recent": [], "snapshots": {}}
        self._load()

    def _load(self) -> None:
        if not os.path.exists(self.filepath):
            return
        try:
            with open(self.filepath, "r", encoding="utf-8") as f:
                raw = json.load(f)
            if isinstance(raw, dict):
                self._data["recent"] = list(raw.get("recent", []))[: self.max_items]
                self._data["snapshots"] = dict(raw.get("snapshots", {}))
        except Exception:
            self._data = {"recent": [], "snapshots": {}}

    def _save(self) -> None:
        try:
            os.makedirs(os.path.dirname(self.filepath), exist_ok=True)
            with open(self.filepath, "w", encoding="utf-8") as f:
                json.dump(self._data, f, ensure_ascii=False, separators=(",", ":"))
        except Exception:
            pass

    def record(self, tracking_no: str, bundle: Dict[str, Any]) -> None:
        tn = tracking_no.strip().upper()
        if not tn or not bundle or not bundle.get("shipment"):
            return
        with self._lock:
            rec: List[str] = [x for x in self._data["recent"] if x != tn]
            rec.insert(0, tn)
            self._data["recent"] = rec[: self.max_items]
            # Sadece gerekli son anlık görüntüyü sakla
            self._data["snapshots"][tn] = {
                "cached_at": time.time(),
                "shipment": bundle["shipment"],
                "stops": bundle.get("stops", []),
                "history": bundle.get("history", []),
            }
            # Eski snapshotları temizle
            keep = set(self._data["recent"])
            for k in list(self._data["snapshots"].keys()):
                if k not in keep:
                    self._data["snapshots"].pop(k, None)
            self._save()

    def get_recent_numbers(self) -> List[str]:
        with self._lock:
            return list(self._data["recent"])

    def get_last_number(self) -> str:
        with self._lock:
            return self._data["recent"][0] if self._data["recent"] else ""

    def get_snapshot(self, tracking_no: str) -> Optional[Dict[str, Any]]:
        tn = tracking_no.strip().upper()
        with self._lock:
            snap = self._data["snapshots"].get(tn)
            return dict(snap) if snap else None


class HealthKeepAliveService:
    """
    Veritabanını yormadan `GET /api/health` -> `200 OK` döndüren hafif yerel HTTP servisi
    ve 10 dakikalık sessiz keep-alive ping yöneticisi.
    """

    def __init__(self, port: int = 18741, tracking_lookup: Optional[Callable[[str], Optional[Dict[str, Any]]]] = None) -> None:
        self.requested_port = port
        self.port: int = 0
        self.started_at = time.monotonic()
        self.ping_count: int = 0
        self._tracking_lookup = tracking_lookup
        self._server: Optional[ThreadingHTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def set_tracking_lookup(self, fn: Callable[[str], Optional[Dict[str, Any]]]) -> None:
        self._tracking_lookup = fn

    def start(self) -> int:
        if self._server is not None:
            return self.port
        svc = self

        class _Handler(BaseHTTPRequestHandler):
            def log_message(self, _fmt: str, *_args: Any) -> None:
                return  # Sessiz çalışma (konsol kirliliği yok)

            def _send_json(self, status: int, payload: Dict[str, Any]) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                path = self.path.split("?", 1)[0].rstrip("/")
                if path == "/api/health":
                    # Veritabanına dokunmadan 0ms 200 OK yanıtı
                    self._send_json(200, {
                        "status": "ok",
                        "service": "karagoz-express",
                        "uptime_s": round(time.monotonic() - svc.started_at, 1),
                    })
                    return
                if path.startswith("/api/track/") and svc._tracking_lookup:
                    tn = path.split("/api/track/", 1)[1].strip()
                    res = svc._tracking_lookup(tn)
                    if res and res.get("shipment"):
                        sh = res["shipment"]
                        public_summary = {
                            "takip_no": sh.get("takip_no", ""),
                            "durum": sh.get("durum", ""),
                            "gonderici_il": sh.get("gonderici_il", ""),
                            "alici_il": sh.get("alici_il", ""),
                            "mevcut_il": sh.get("mevcut_il", ""),
                            "mevcut_sube": sh.get("mevcut_sube", ""),
                            "tahmini_teslimat": sh.get("tahmini_teslimat", ""),
                        }
                        self._send_json(200, {"status": "ok", "source": res.get("source", "cache"), "data": public_summary})
                    else:
                        self._send_json(404, {"status": "not_found", "message": "Kargo bulunamadı"})
                    return
                self._send_json(404, {"status": "not_found"})

        for cand_port in (self.requested_port, 0):
            try:
                self._server = ThreadingHTTPServer(("127.0.0.1", cand_port), _Handler)
                self._server.daemon_threads = True
                self.port = int(self._server.server_address[1])
                break
            except OSError:
                continue

        if self._server is not None:
            self._thread = threading.Thread(target=self._server.serve_forever, name="krg_health_srv", daemon=True)
            self._thread.start()
        return self.port

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}" if self.port else ""

    @property
    def health_url(self) -> str:
        return f"{self.base_url}/api/health" if self.port else ""

    def ping_health(self, timeout: float = 1.5) -> bool:
        """Arka planda sessizce `/api/health` uç noktasına ping atar (200 OK doğrular)."""
        if not self.port:
            return False
        try:
            with urllib.request.urlopen(self.health_url, timeout=timeout) as r:
                if r.status == 200:
                    self.ping_count += 1
                    return True
        except Exception:
            pass
        return False

    def stop(self) -> None:
        if self._server is not None:
            try:
                self._server.shutdown()
                self._server.server_close()
            except Exception:
                pass
            self._server = None
            self.port = 0
