#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
web_app/server.py - Karagöz Express Lojistik Web & Mobil PWA Sunucusu (FastAPI)
- Anında açılış (0ms ilk ekran) + veritabanını yormayan GET/HEAD /api/health (200 OK)
- SQLite UNIQUE INDEX + 60 sn TTL bellek içi RAM önbelleği (TTLCache)
- 3 Rollü RBAC (Yönetici, Şube Personeli, Kurye), PBKDF2-HMAC + HMAC-SHA256 Token & Vitrin Demo Modu
- Ağır PDF / Excel / Analiz kütüphaneleri için tam dinamik tembel yükleme (Lazy Import)
- Bulut/Render ortamında saat başı otomatik temiz 81 il demo yenilemesi (yerel DB'ye dokunmaz)
"""

from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import io
import json
import os
import secrets
import sys
import tempfile
import time
import zipfile
from contextlib import asynccontextmanager
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

PROJECT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from cities_tr import (
    HUB_EDGES,
    TURKEY_CITIES,
    TURKEY_REGIONS,
    TURKEY_SORTED_CITIES,
    get_city_plate,
    get_city_region,
    haversine_road_km,
)
from database import (
    AUDIT_ACTION_TYPES,
    BRANCH_TYPES,
    DEFAULT_SETTINGS,
    DELIVERY_FAIL_REASONS,
    PAYMENT_TYPES,
    ROLE_ADMIN,
    ROLE_COURIER,
    ROLE_LIST,
    ROLE_STAFF,
    SECURITY_QUESTIONS,
    STATUS_COLORS,
    STATUS_LIST,
    VEHICLE_STATUSES,
    VEHICLE_TYPES,
    DatabaseManager,
    build_route_stops,
    calculate_fee,
    compute_progress,
    dt_to_iso,
    estimate_delivery_hours,
    estimate_eta_iso,
    format_dt_tr,
    format_tl,
    get_delay_or_remaining_text,
    is_shipment_delayed,
    now_iso,
    tr_lower,
)
from enterprise import (
    CLAIM_STATUSES,
    CLAIM_TYPES,
    COD_METHODS,
    COD_STAGES,
    CORP_PAYMENT_METHODS,
    VOYAGE_STATUSES,
    EnterpriseManager,
)

STATIC_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
ASSETS_DIR = os.path.join(PROJECT_DIR, "assets")
APP_VERSION = "5.0"

ROLE_ALLOWED_VIEWS: Dict[str, List[str]] = {
    ROLE_ADMIN: [
        "dashboard", "tracking", "radar", "operations", "new_shipment", "quick_scan",
        "voyages", "corporate", "cod", "claims", "analytics", "calendar", "period_reports",
        "branches", "fleet", "admin",
    ],
    ROLE_STAFF: [
        "dashboard", "tracking", "radar", "operations", "new_shipment", "quick_scan",
        "voyages", "corporate", "cod", "claims", "analytics", "calendar", "period_reports",
    ],
    ROLE_COURIER: ["courier_panel", "cod", "tracking"],
}


class _AppServices:
    def __init__(self) -> None:
        t0 = time.perf_counter()
        self.boot_ts = time.time()
        db_path = os.environ.get("KRG_DB_PATH", "").strip() or None
        self.db = DatabaseManager(db_path=db_path) if db_path else DatabaseManager()
        self.ent = EnterpriseManager(self.db)

        secret = os.environ.get("KRG_SECRET_KEY", "").strip()
        if not secret:
            cfg = self.db.get_settings()
            secret = cfg.get("web_token_secret", "").strip()
            if not secret:
                secret = secrets.token_hex(32)
                with self.db._connect() as conn:
                    conn.execute(
                        "INSERT OR REPLACE INTO sistem_ayarlari (anahtar, deger) VALUES ('web_token_secret', ?)",
                        (secret,),
                    )
        self.secret = secret.encode("utf-8")
        self.boot_ms = round((time.perf_counter() - t0) * 1000.0, 1)


_svc: Optional[_AppServices] = None


def get_svc() -> _AppServices:
    global _svc
    if _svc is None:
        _svc = _AppServices()
    return _svc


def _is_cloud_demo_mode() -> bool:
    return bool(os.environ.get("RENDER") or os.environ.get("KRG_DEMO_AUTO_RESET") == "1")


def _is_demo_enabled() -> bool:
    """Şifresiz vitrin demo girişi yalnızca bulut vitrin ortamında veya KRG_ENABLE_DEMO=1 iken açıktır."""
    return _is_cloud_demo_mode() or os.environ.get("KRG_ENABLE_DEMO") == "1"


def _is_admin_panel_enabled() -> bool:
    """Admin Paneli yalnızca yerel (local) kurulumda açıktır; bulut deploy ortamında gizlenir ve engellenir."""
    if os.environ.get("KRG_ENABLE_CLOUD_ADMIN") == "1":
        return True
    if os.environ.get("KRG_HIDE_ADMIN") == "1":
        return False
    if _is_cloud_demo_mode():
        return False
    if any(os.environ.get(k) for k in ("RENDER", "RAILWAY_ENVIRONMENT", "FLY_APP_NAME", "VERCEL", "K_SERVICE", "DYNO")):
        return False
    return True


def _allowed_views_for(role: str) -> List[str]:
    views = list(ROLE_ALLOWED_VIEWS.get(role, ["tracking"]))
    if not _is_admin_panel_enabled() and "admin" in views:
        views.remove("admin")
    return views


def _block_demo(actor: Dict[str, Any]) -> None:
    if actor.get("is_demo"):
        raise HTTPException(status_code=403, detail="Vitrin Demo oturumunda kullanıcı ve sistem ayarları değiştirilemez.")


def _minutes_until_next_hour() -> int:
    return max(1, 60 - datetime.now().minute)


def _system_admin_actor() -> Dict[str, Any]:
    return {
        "id": 1,
        "kullanici_adi": "admin",
        "ad_soyad": "Yusuf Efe Karagöz",
        "rol": ROLE_ADMIN,
        "bagli_sube": "Genel Merkez",
        "aktif": 1,
    }


async def _hourly_cloud_demo_reset_loop() -> None:
    """Yalnızca bulut/Render vitrin ortamında saat başı temiz 60 günlük 81 il demo verisine sıfırlar."""
    while True:
        wait_sec = max(30, _minutes_until_next_hour() * 60)
        await asyncio.sleep(wait_sec)
        try:
            from demo_data import load_rich_demo_data
            s = get_svc()
            load_rich_demo_data(s.db, _system_admin_actor())
        except Exception:
            pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    s = get_svc()
    reset_task = None
    if _is_cloud_demo_mode():
        try:
            if len(s.db.get_all_shipments()) < 15:
                from demo_data import load_rich_demo_data
                load_rich_demo_data(s.db, _system_admin_actor())
        except Exception:
            pass
        reset_task = asyncio.create_task(_hourly_cloud_demo_reset_loop())
    try:
        yield
    finally:
        if reset_task is not None:
            reset_task.cancel()
        s.db.close_all_connections()


app = FastAPI(
    title="Karagöz Express Lojistik — Web & Mobil PWA API",
    version=APP_VERSION,
    lifespan=lifespan,
)

cors_origins = [o.strip() for o in os.environ.get("KRG_CORS_ORIGINS", "*").split(",") if o.strip()]
app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins or ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def performance_and_cache_middleware(request: Request, call_next):
    t0 = time.perf_counter()
    resp = await call_next(request)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    resp.headers["X-Response-Time-Ms"] = str(elapsed_ms)
    path = request.url.path
    if path in ("/", "/sw.js", "/manifest.json") or path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    elif path.startswith("/assets/"):
        resp.headers.setdefault("Cache-Control", "public, max-age=604800, stale-while-revalidate=2592000")
    elif path.startswith("/static/"):
        resp.headers.setdefault("Cache-Control", "public, max-age=86400, stale-while-revalidate=604800")
    return resp


# ------------------------------------------------------------------
# HMAC-SHA256 Token & Rol Tabanlı Erişim (RBAC)
# ------------------------------------------------------------------
def _b64e(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64d(txt: str) -> bytes:
    return base64.urlsafe_b64decode(txt + "=" * ((4 - len(txt) % 4) % 4))


def create_token(user: Dict[str, Any], ttl_seconds: int = 7 * 86400, is_demo: bool = False) -> str:
    s = get_svc()
    payload = {
        "uid": int(user.get("id", 0)),
        "u": user["kullanici_adi"],
        "r": user["rol"],
        "fn": user["ad_soyad"],
        "sb": user.get("bagli_sube", ""),
        "demo": bool(is_demo),
        "exp": int(time.time()) + ttl_seconds,
    }
    body = _b64e(json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    sig = _b64e(hmac.new(s.secret, body.encode("ascii"), hashlib.sha256).digest())
    return f"{body}.{sig}"


def verify_token(token: str) -> Dict[str, Any]:
    s = get_svc()
    if "." not in token:
        raise HTTPException(status_code=401, detail="Geçersiz oturum anahtarı.")
    body, sig = token.split(".", 1)
    expected = _b64e(hmac.new(s.secret, body.encode("ascii"), hashlib.sha256).digest())
    if not hmac.compare_digest(sig, expected):
        raise HTTPException(status_code=401, detail="Oturum doğrulanamadı.")
    try:
        data = json.loads(_b64d(body).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(status_code=401, detail="Bozuk oturum verisi.") from exc
    if int(data.get("exp", 0)) < int(time.time()):
        raise HTTPException(status_code=401, detail="Oturum süresi doldu, tekrar giriş yapınız.")
    return data


def _token_to_actor(tok: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "id": tok.get("uid", 0),
        "kullanici_adi": tok["u"],
        "ad_soyad": tok["fn"],
        "rol": tok["r"],
        "bagli_sube": tok.get("sb", ""),
        "is_demo": bool(tok.get("demo", False)),
    }


def current_actor(
    authorization: Optional[str] = Header(default=None),
    token: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    raw = ""
    if authorization and authorization.lower().startswith("bearer "):
        raw = authorization[7:].strip()
    elif token:
        raw = token.strip()
    if not raw:
        raise HTTPException(status_code=401, detail="Giriş yapmanız gerekiyor.")
    return _token_to_actor(verify_token(raw))


def require_staff_or_admin(actor: Dict[str, Any] = Depends(current_actor)) -> Dict[str, Any]:
    if actor["rol"] not in (ROLE_ADMIN, ROLE_STAFF):
        raise HTTPException(status_code=403, detail="Bu işlem için Yönetici veya Şube Personeli yetkisi gereklidir.")
    return actor


def require_admin(actor: Dict[str, Any] = Depends(current_actor)) -> Dict[str, Any]:
    if actor["rol"] != ROLE_ADMIN:
        raise HTTPException(status_code=403, detail="Bu işlem yalnızca Yönetici (Admin) yetkisiyle yapılabilir.")
    return actor


def require_local_admin(actor: Dict[str, Any] = Depends(require_admin)) -> Dict[str, Any]:
    if not _is_admin_panel_enabled():
        raise HTTPException(
            status_code=403,
            detail="Yönetici (Admin) Kontrol Paneli canlı/deploy ortamında güvenlik nedeniyle gizlenmiştir (yalnızca localde çalışır).",
        )
    return actor


def _handle_err(exc: Exception) -> None:
    if isinstance(exc, PermissionError):
        raise HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=400, detail=str(exc))
    raise HTTPException(status_code=500, detail=str(exc))


def _temp_file_response(suffix: str, filename: str, media_type: str, writer) -> Response:
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp.close()
    try:
        writer(tmp.name)
        with open(tmp.name, "rb") as fh:
            data = fh.read()
        return Response(
            content=data,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )
    finally:
        try:
            os.unlink(tmp.name)
        except OSError:
            pass


def _enrich_shipment(sh: Dict[str, Any], stops: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    rem_txt, delayed = get_delay_or_remaining_text(sh)
    out = dict(sh)
    out["delay_text"] = rem_txt
    out["is_delayed"] = delayed
    out["eta_tr"] = format_dt_tr(sh.get("tahmini_teslimat"))
    out["kalkis_tr"] = format_dt_tr(sh.get("kalkis_zamani"))
    out["teslim_tr"] = format_dt_tr(sh.get("teslim_zamani"))
    out["ucret_tr"] = format_tl(float(sh.get("ucret") or 0))
    out["status_color"] = STATUS_COLORS.get(sh.get("durum", ""), "#EA580C")
    if stops is not None:
        out["progress_pct"] = int(round(compute_progress(sh, stops) * 100))
    return out


def _public_tracking_payload(bundle: Dict[str, Any], elapsed_ms: float) -> Dict[str, Any]:
    """Giriş yapmadan sorgulama için yalnızca güvenli genel kargo bilgilerini (PII/PIN hariç) döndürür."""
    sh = bundle["shipment"]
    stops = bundle.get("stops", [])
    history = bundle.get("history", [])
    rem_txt, delayed = get_delay_or_remaining_text(sh)
    progress_pct = int(round(compute_progress(sh, stops) * 100))
    pub_stops = [
        {
            "sira_no": st["sira_no"],
            "il": st["il"],
            "sube_adi": st["sube_adi"],
            "durak_tipi": st["durak_tipi"],
            "durak_durumu": st["durak_durumu"],
            "zaman_tr": format_dt_tr(st.get("gerceklesen_zaman") or st.get("planlanan_zaman")),
            "coords": list(TURKEY_CITIES[st["il"]][:2]) if st["il"] in TURKEY_CITIES else None,
        }
        for st in stops
    ]
    pub_hist = [
        {
            "zaman": h["zaman"],
            "zaman_tr": format_dt_tr(h["zaman"]),
            "durum": h["durum"],
            "il": h["il"],
            "sube": h["sube"],
            "arac_plaka": h.get("arac_plaka", ""),
            "aciklama": h.get("aciklama", ""),
        }
        for h in history
    ]
    return {
        "takip_no": sh["takip_no"],
        "durum": sh["durum"],
        "status_color": STATUS_COLORS.get(sh["durum"], "#EA580C"),
        "gonderici_il": sh["gonderici_il"],
        "gonderici_ilce": sh["gonderici_ilce"],
        "alici_il": sh["alici_il"],
        "alici_ilce": sh["alici_ilce"],
        "mevcut_il": sh["mevcut_il"],
        "mevcut_sube": sh["mevcut_sube"],
        "mesafe_km": sh["mesafe_km"],
        "agirlik": sh["agirlik"],
        "desi": sh["desi"],
        "ozel_etiketler": sh.get("ozel_etiketler", ""),
        "tahmini_teslimat": sh["tahmini_teslimat"],
        "eta_tr": format_dt_tr(sh["tahmini_teslimat"]),
        "teslim_tr": format_dt_tr(sh.get("teslim_zamani")),
        "guncelleme_zamani": sh.get("guncelleme_zamani", ""),
        "delay_text": rem_txt,
        "is_delayed": delayed,
        "progress_pct": progress_pct,
        "stops": pub_stops,
        "history": pub_hist,
        "source": bundle.get("source", "sqlite_index"),
        "elapsed_ms": round(elapsed_ms, 3),
    }


# ------------------------------------------------------------------
# Pydantic İstek Modelleri
# ------------------------------------------------------------------
class LoginIn(BaseModel):
    identifier: str
    password: str


class DemoLoginIn(BaseModel):
    role: str = "admin"  # "admin" | "staff" | "courier"


class RegisterIn(BaseModel):
    full_name: str
    username: str
    email: str
    phone: str
    city: str = "İstanbul"
    branch: str = ""
    role_choice: str = ROLE_STAFF
    security_question: str = SECURITY_QUESTIONS[0]
    security_answer: str
    password: str
    password_confirm: str


class ForgotQuestionIn(BaseModel):
    identifier: str


class ForgotResetIn(BaseModel):
    identifier: str
    answer: str
    new_password: str
    confirm_password: str


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str


class DesiCalcIn(BaseModel):
    origin: str = "İstanbul"
    dest: str = "Ankara"
    width_cm: float = 30.0
    length_cm: float = 25.0
    height_cm: float = 20.0
    weight_kg: float = 2.5
    payment_type: str = "Gönderici Ödemeli"
    fragile: bool = False
    cold_chain: bool = False
    express: bool = False
    sensitive: bool = False
    discount_pct: float = 0.0


class ShipmentCreateIn(BaseModel):
    takip_no: str = ""
    gonderici_ad: str
    gonderici_tel: str
    gonderici_il: str
    gonderici_ilce: str = "Merkez"
    gonderici_adres: str
    alici_ad: str
    alici_tel: str
    alici_il: str
    alici_ilce: str = "Merkez"
    alici_adres: str
    agirlik: float = Field(gt=0)
    desi: float = Field(gt=0)
    odeme_turu: str = "Gönderici Ödemeli"
    kapida_urun_bedeli: float = 0.0
    fragile: bool = False
    cold_chain: bool = False
    express: bool = False
    sensitive: bool = False
    ozel_not: str = ""
    arac_plaka: str = ""
    kurye_adi: str = ""
    kurumsal_musteri_id: Optional[int] = None


class OperationUpdateIn(BaseModel):
    durum: str
    mevcut_il: str
    mevcut_sube: str
    arac_plaka: str = ""
    kurye_adi: str = ""
    kalkis_zamani: str = ""
    varis_zamani: str = ""
    tahmini_teslimat: str = ""
    aciklama: str = ""


class SmartSearchIn(BaseModel):
    query: str = ""


class QuickScanIn(BaseModel):
    tracking_no: str
    durum: str
    mevcut_il: str
    mevcut_sube: str
    arac_plaka: str = ""
    kurye_adi: str = ""
    aciklama: str = ""


class CourierCompleteIn(BaseModel):
    delivered: bool
    receiver_name: str = ""
    delivery_code: str = ""
    fail_reason: str = ""
    note: str = ""
    cod_method: str = "Nakit"
    signature_data_url: str = ""


class VoyageCreateIn(BaseModel):
    arac_plaka: str
    surucu_kurye: str = ""
    cikis_il: str
    cikis_sube: str
    hedef_il: str
    hedef_sube: str
    kalkis_zamani: str = ""
    kargo_ids: List[int]
    notlar: str = ""


class VoyageStatusIn(BaseModel):
    durum: str
    current_city: str
    current_branch: str
    event_iso: str = ""
    note: str = ""


class VoyageAddShipmentsIn(BaseModel):
    kargo_ids: List[int]


class CorporateCustomerIn(BaseModel):
    id: Optional[int] = None
    firma_adi: str
    vergi_no: str = ""
    yetkili_ad: str
    telefon: str
    eposta: str = ""
    il: str = "İstanbul"
    ilce: str = "Merkez"
    adres: str
    indirim_orani: float = 10.0
    kredi_limiti: float = 50000.0
    notlar: str = ""
    aktif: int = 1


class CorporatePaymentIn(BaseModel):
    tutar: float = Field(gt=0)
    odeme_yontemi: str = "Havale/EFT"
    aciklama: str = ""


class CodUpdateIn(BaseModel):
    new_stage: str
    method: str = "Nakit"
    urun_bedeli: Optional[float] = None
    ref_note: str = ""


class SecondDeliveryIn(BaseModel):
    new_eta_iso: str = ""
    plate: str = ""
    courier: str = ""
    note: str = ""


class ReturnShipmentIn(BaseModel):
    note: str = ""


class ClaimCreateIn(BaseModel):
    kargo_id: int
    talep_turu: str = "Hasarlı Paket"
    talep_tutari: float = 0.0
    aciklama: str


class ClaimUpdateIn(BaseModel):
    new_status: str
    approved_amount: float = 0.0
    decision_note: str = ""


class BranchIn(BaseModel):
    id: Optional[int] = None
    sube_adi: str
    tip: str = "Şube"
    il: str
    ilce: str = "Merkez"
    adres: str
    telefon: str
    cikis_saatleri: str = "09:00, 14:00, 19:00"
    aktif: int = 1


class VehicleIn(BaseModel):
    id: Optional[int] = None
    plaka: str
    arac_tipi: str = "Panelvan"
    max_agirlik_kg: float = Field(gt=0)
    max_desi: float = Field(gt=0)
    bagli_sube: str
    durum: str = "Müsait"
    varsayilan_kurye: str = ""
    notlar: str = ""


class VehicleMaintIn(BaseModel):
    muayene_tarihi: str = ""
    sigorta_tarihi: str = ""
    sonraki_bakim_tarihi: str = ""


class UserCreateIn(BaseModel):
    kullanici_adi: str
    sifre: str
    ad_soyad: str
    rol: str = ROLE_STAFF
    bagli_sube: str = "Genel Merkez"


class UserUpdateIn(BaseModel):
    ad_soyad: str
    rol: str
    bagli_sube: str = ""
    aktif: int = 1
    yeni_sifre: str = ""


class KpiTargetIn(BaseModel):
    hedef_tipi: str = "Şube"
    hedef_adi: str
    sla_hedef_yuzde: float = 92.0
    aylik_ciro_hedef: float = 25000.0
    hareketsiz_esik_saat: int = 24


# ------------------------------------------------------------------
# 1. VERİTABANINI YORMAYAN HAFİF /api/health (GET + HEAD — 200 OK)
# ------------------------------------------------------------------
@app.api_route("/api/health", methods=["GET", "HEAD"])
def api_health():
    """Render health check, UptimeRobot ve 10 dk frontend keep-alive için DB'ye dokunmadan 200 OK döner."""
    s = _svc
    return JSONResponse(
        status_code=200,
        content={
            "status": "ok",
            "service": "karagoz-express-kargo",
            "version": APP_VERSION,
            "cloud_demo": _is_cloud_demo_mode(),
            "uptime_s": round(time.time() - s.boot_ts, 1) if s else 0.0,
            "db_touched": False,
        },
    )


# ------------------------------------------------------------------
# 2. AÇIK (0ms) KARGO TAKİP, PREFETCH & SABİTLER
# ------------------------------------------------------------------
@app.get("/api/public/track/{takip_no}")
def api_public_track(takip_no: str):
    """60 sn TTL RAM Önbellek + SQLite UNIQUE INDEX ile saliselik açık kargo sorgulama."""
    s = get_svc()
    t0 = time.perf_counter()
    bundle = s.db.get_tracking_bundle_cached(takip_no)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    if not bundle:
        raise HTTPException(status_code=404, detail=f"'{takip_no.strip().upper()}' takip numarasına ait kargo bulunamadı.")
    return _public_tracking_payload(bundle, elapsed_ms)


@app.get("/api/public/samples")
def api_public_samples():
    """Vitrin/hızlı deneme için birkaç aktif takip numarası örneği döndürür."""
    s = get_svc()
    if not _is_demo_enabled():
        return {"samples": [], "cache_stats": s.db.get_cache_stats(), "cloud_demo": False}
    rows = s.db.get_all_shipments()[:6]
    return {
        "samples": [
            {
                "takip_no": r["takip_no"],
                "durum": r["durum"],
                "route": f"{r['gonderici_il']} → {r['alici_il']}",
            }
            for r in rows
        ],
        "cache_stats": s.db.get_cache_stats(),
        "cloud_demo": _is_cloud_demo_mode(),
    }


@app.get("/api/meta/constants")
def api_meta_constants():
    s = get_svc()
    cfg = s.db.get_settings()
    return {
        "firma_adi": cfg.get("firma_adi", DEFAULT_SETTINGS["firma_adi"]),
        "cities_sorted": TURKEY_SORTED_CITIES,
        "cities_meta": {
            c: {"lat": v[0], "lon": v[1], "hub": v[2], "plate": v[3], "region": get_city_region(c)}
            for c, v in TURKEY_CITIES.items()
        },
        "regions": TURKEY_REGIONS,
        "statuses": STATUS_LIST,
        "status_colors": STATUS_COLORS,
        "payment_types": PAYMENT_TYPES,
        "vehicle_types": VEHICLE_TYPES,
        "vehicle_statuses": VEHICLE_STATUSES,
        "branch_types": BRANCH_TYPES,
        "fail_reasons": DELIVERY_FAIL_REASONS,
        "security_questions": SECURITY_QUESTIONS,
        "voyage_statuses": VOYAGE_STATUSES,
        "cod_stages": COD_STAGES,
        "cod_methods": COD_METHODS,
        "claim_types": CLAIM_TYPES,
        "claim_statuses": CLAIM_STATUSES,
        "corp_payment_methods": CORP_PAYMENT_METHODS,
        "audit_action_types": AUDIT_ACTION_TYPES,
        "roles": ROLE_LIST,
        "cloud_demo": _is_cloud_demo_mode(),
        "demo_enabled": _is_demo_enabled(),
        "admin_panel_enabled": _is_admin_panel_enabled(),
    }


# ------------------------------------------------------------------
# 3. KİMLİK DOĞRULAMA (GİRİŞ, KAYIT, ŞİFREMİ UNUTTUM, 3 ROLLÜ DEMO)
# ------------------------------------------------------------------
@app.post("/api/auth/login")
def api_login(body: LoginIn):
    s = get_svc()
    user, err = s.db.authenticate_user(body.identifier, body.password)
    if not user:
        raise HTTPException(status_code=401, detail=err)
    s.db.log_audit(user, "Giriş Yapıldı", f"{user['ad_soyad']} ({user['rol']}) web/mobil üzerinden giriş yaptı.")
    tok = create_token(user, is_demo=False)
    return {
        "token": tok,
        "user": user,
        "allowed_views": _allowed_views_for(user["rol"]),
        "is_demo": False,
    }


@app.post("/api/auth/demo")
def api_demo_login(body: DemoLoginIn):
    """Şifre paylaşmadan güvenli HMAC demo token ile Yönetici, Şube Personeli veya Kurye vitrin oturumu açar."""
    if not _is_demo_enabled():
        raise HTTPException(status_code=403, detail="Vitrin demo girişi bu sunucuda kapalıdır.")
    s = get_svc()
    role_key = (body.role or "admin").strip().lower()
    target_role = ROLE_ADMIN if role_key == "admin" else (ROLE_COURIER if role_key == "courier" else ROLE_STAFF)
    users = s.db.get_all_users()
    picked = next((u for u in users if u["rol"] == target_role and u["aktif"]), None)
    if not picked:
        picked = {
            "id": 1,
            "kullanici_adi": f"demo_{role_key}",
            "ad_soyad": "Yusuf Efe Karagöz" if target_role == ROLE_ADMIN else ("Zeynep Aktaş" if target_role == ROLE_STAFF else "Mehmet Kaya"),
            "rol": target_role,
            "bagli_sube": "81 İl Vitrin Ortamı",
            "aktif": 1,
        }
    if len(s.db.get_all_shipments()) < 10:
        from demo_data import load_rich_demo_data
        load_rich_demo_data(s.db, _system_admin_actor())
    s.db.log_audit(picked, "Demo Modu Başlatıldı", f"Web vitrin demo oturumu açıldı ({target_role}).")
    tok = create_token(picked, ttl_seconds=6 * 3600, is_demo=True)
    return {
        "token": tok,
        "user": {k: picked[k] for k in ("id", "kullanici_adi", "ad_soyad", "rol", "bagli_sube") if k in picked},
        "allowed_views": _allowed_views_for(picked["rol"]),
        "is_demo": True,
    }


@app.post("/api/auth/register")
def api_register(body: RegisterIn):
    s = get_svc()
    try:
        new_user = s.db.register_user(
            full_name=body.full_name,
            username=body.username,
            email=body.email,
            phone=body.phone,
            city=body.city,
            branch=body.branch,
            role_choice=body.role_choice,
            security_question=body.security_question,
            security_answer=body.security_answer,
            password=body.password,
            password_confirm=body.password_confirm,
        )
    except Exception as exc:
        _handle_err(exc)
    tok = create_token(new_user, is_demo=False)
    return {
        "token": tok,
        "user": new_user,
        "allowed_views": _allowed_views_for(new_user["rol"]),
        "is_demo": False,
    }


@app.post("/api/auth/forgot/question")
def api_forgot_question(body: ForgotQuestionIn):
    s = get_svc()
    try:
        uname, question = s.db.get_security_question(body.identifier)
        return {"username": uname, "question": question}
    except Exception as exc:
        _handle_err(exc)


@app.post("/api/auth/forgot/reset")
def api_forgot_reset(body: ForgotResetIn):
    s = get_svc()
    try:
        uname = s.db.reset_password_by_security_answer(body.identifier, body.answer, body.new_password, body.confirm_password)
        return {"ok": True, "username": uname}
    except Exception as exc:
        _handle_err(exc)


@app.get("/api/auth/me")
def api_me(actor: Dict[str, Any] = Depends(current_actor)):
    return {
        "user": actor,
        "allowed_views": _allowed_views_for(actor["rol"]),
        "is_demo": bool(actor.get("is_demo")),
        "cloud_demo": _is_cloud_demo_mode(),
        "admin_panel_enabled": _is_admin_panel_enabled(),
    }


@app.post("/api/auth/change-password")
def api_change_password(body: ChangePasswordIn, actor: Dict[str, Any] = Depends(current_actor)):
    if actor.get("is_demo"):
        raise HTTPException(status_code=403, detail="Vitrin Demo oturumunda şifre değiştirilemez.")
    s = get_svc()
    try:
        s.db.change_own_password(actor, body.current_password, body.new_password)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


# ------------------------------------------------------------------
# 4. DASHBOARD, BİLDİRİMLER & DESİ-FİYAT HESAPLAYICI
# ------------------------------------------------------------------
@app.get("/api/dashboard")
def api_dashboard(actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    stats = s.db.get_dashboard_stats()
    branches = s.db.get_all_branches(only_active=True)
    fleet = s.db.get_all_vehicles()
    recent_hist = s.db.get_recent_history(8)
    for h in recent_hist:
        h["zaman_tr"] = format_dt_tr(h["zaman"])
    delayed_cards = [_enrich_shipment(sh) for sh in stats["delayed_list"][:8]]
    return {
        "total": stats["total"],
        "in_transit": stats["in_transit"],
        "out_for_delivery": stats["out_for_delivery"],
        "delivered_today": stats["delivered_today"],
        "delayed_count": stats["delayed_count"],
        "total_revenue": stats["total_revenue"],
        "total_revenue_tr": format_tl(stats["total_revenue"]),
        "status_counts": stats["status_counts"],
        "top_cities": stats["top_cities"],
        "delayed_list": delayed_cards,
        "recent_history": recent_hist,
        "branch_count": len(branches),
        "active_vehicles": sum(1 for v in fleet if v["durum"] != "Bakımda"),
        "total_vehicles": len(fleet),
        "cache_stats": s.db.get_cache_stats(),
    }


@app.get("/api/notifications")
def api_notifications(actor: Dict[str, Any] = Depends(current_actor)):
    from analytics import collect_system_notifications
    s = get_svc()
    alerts = collect_system_notifications(s.db, actor)
    return {"count": len(alerts), "alerts": alerts}


@app.post("/api/calculator/desi")
def api_desi_calculator(body: DesiCalcIn):
    s = get_svc()
    if body.origin not in TURKEY_CITIES or body.dest not in TURKEY_CITIES:
        raise HTTPException(status_code=400, detail="Geçerli çıkış ve varış ili seçiniz.")
    desi = round(max(0.5, (body.width_cm * body.length_cm * body.height_cm) / 3000.0), 2)
    fee = calculate_fee(
        body.origin, body.dest, body.weight_kg, desi, body.payment_type,
        fragile=body.fragile, cold_chain=body.cold_chain, express=body.express, sensitive=body.sensitive,
        tariffs=s.db.get_settings(), discount_pct=body.discount_pct,
    )
    hours = estimate_delivery_hours(body.origin, body.dest, is_express=body.express)
    dep_iso = dt_to_iso(datetime.now() + timedelta(hours=2))
    eta_iso = estimate_eta_iso(dep_iso, body.origin, body.dest, is_express=body.express)
    stops = build_route_stops(body.origin, "Merkez", body.dest, "Merkez", dep_iso, eta_iso)
    return {
        "desi": desi,
        "estimated_hours": hours,
        "origin_plate": get_city_plate(body.origin),
        "dest_plate": get_city_plate(body.dest),
        "dep_tr": format_dt_tr(dep_iso),
        "eta_tr": format_dt_tr(eta_iso),
        "stops_preview": [st["sube_adi"] for st in stops],
        **fee,
        "toplam_tr": format_tl(fee["toplam"]),
    }


@app.get("/api/shipments/next-tracking")
def api_next_tracking(actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    return {"takip_no": get_svc().db.generate_tracking_no()}


@app.get("/api/shipments/excel-template")
def api_excel_template(actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    from reports import generate_bulk_import_template
    return _temp_file_response(
        ".xlsx",
        "Karagoz_Express_Toplu_Kargo_Sablonu.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        lambda p: generate_bulk_import_template(p),
    )


@app.post("/api/shipments/import-excel")
async def api_import_excel(file: UploadFile = File(...), actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    from reports import import_shipments_from_excel
    s = get_svc()
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=400, detail="Boş dosya yüklendi.")
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tf:
        tf.write(raw)
        tmp_p = tf.name
    try:
        ok_cnt, created, errs = import_shipments_from_excel(s.db, actor, tmp_p)
        return {"ok": True, "imported": ok_cnt, "created": created, "errors": errs}
    except Exception as exc:
        _handle_err(exc)
    finally:
        try:
            os.remove(tmp_p)
        except OSError:
            pass


# ------------------------------------------------------------------
# 5. KARGOLAR, TAKİP, SİMÜLASYON, AKILLI ARAMA & HIZLI OKUT-GEÇ
# ------------------------------------------------------------------
@app.get("/api/shipments")
def api_list_shipments(
    q: str = "",
    status: str = "Tümü",
    city: str = "Tümü",
    delayed_only: bool = False,
    actor: Dict[str, Any] = Depends(current_actor),
):
    s = get_svc()
    if actor["rol"] == ROLE_COURIER:
        rows = s.db.get_courier_shipments(actor["ad_soyad"])
    else:
        rows = s.db.get_all_shipments()
    ql = tr_lower(q.strip())
    out = []
    for r in rows:
        if delayed_only and not is_shipment_delayed(r):
            continue
        if status and status not in ("Tümü", "Tüm Durumlar") and r["durum"] != status:
            continue
        if city and city not in ("Tümü", "Tüm İller") and city not in (r["gonderici_il"], r["alici_il"], r["mevcut_il"]):
            continue
        if ql:
            hay = tr_lower(f"{r['takip_no']} {r['gonderici_ad']} {r['alici_ad']} {r['gonderici_il']} {r['alici_il']} {r['mevcut_il']} {r['mevcut_sube']} {r['arac_plaka']} {r['kurye_adi']} {r['durum']}")
            if ql not in hay:
                continue
        out.append(_enrich_shipment(r))
    return {"total": len(out), "items": out}


@app.get("/api/shipments/track/{takip_no}")
def api_track_authenticated(takip_no: str, force: bool = False, actor: Dict[str, Any] = Depends(current_actor)):
    s = get_svc()
    t0 = time.perf_counter()
    bundle = s.db.get_tracking_bundle_cached(takip_no, force_refresh=force)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    if not bundle:
        raise HTTPException(status_code=404, detail=f"'{takip_no}' takip numarasına ait kargo bulunamadı.")
    sh = bundle["shipment"]
    if actor["rol"] == ROLE_COURIER and tr_lower(sh.get("kurye_adi")) != tr_lower(actor["ad_soyad"]):
        raise HTTPException(status_code=403, detail="Kurye hesabıyla yalnızca kendi zimmetinizdeki kargoları görüntüleyebilirsiniz.")
    stops = bundle["stops"]
    for st in stops:
        st["planlanan_tr"] = format_dt_tr(st.get("planlanan_zaman"))
        st["gerceklesen_tr"] = format_dt_tr(st.get("gerceklesen_zaman"))
        st["coords"] = list(TURKEY_CITIES[st["il"]][:2]) if st["il"] in TURKEY_CITIES else None
    hist = bundle["history"]
    for h in hist:
        h["zaman_tr"] = format_dt_tr(h.get("zaman"))
    notifs = s.db.get_customer_notifications(tracking_query=sh["takip_no"])
    for n in notifs:
        n["zaman_tr"] = format_dt_tr(n.get("zaman"))
    return {
        "shipment": _enrich_shipment(sh, stops),
        "stops": stops,
        "history": hist,
        "notifications": notifs,
        "source": bundle.get("source", "sqlite_index"),
        "elapsed_ms": round(elapsed_ms, 3),
    }


@app.post("/api/shipments")
def api_create_shipment(body: ShipmentCreateIn, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    if body.gonderici_il not in TURKEY_CITIES or body.alici_il not in TURKEY_CITIES:
        raise HTTPException(status_code=400, detail="Geçerli 81 il listesi içerisinden çıkış ve varış ili seçiniz.")
    try:
        tn = body.takip_no.strip().upper() or s.db.generate_tracking_no()
        disc = 0.0
        if body.kurumsal_musteri_id:
            cust = s.ent.get_corporate_customer_by_id(body.kurumsal_musteri_id)
            if cust:
                disc = float(cust.get("indirim_orani") or 0.0)
        fee = calculate_fee(
            body.gonderici_il, body.alici_il, body.agirlik, body.desi, body.odeme_turu,
            fragile=body.fragile, cold_chain=body.cold_chain, express=body.express, sensitive=body.sensitive,
            tariffs=s.db.get_settings(), discount_pct=disc,
        )
        dep_iso = dt_to_iso(datetime.now() + timedelta(hours=1))
        eta_iso = estimate_eta_iso(dep_iso, body.gonderici_il, body.alici_il, is_express=body.express)
        tags = [t for t, flg in [("Kırılabilir", body.fragile), ("Soğuk Zincir", body.cold_chain), ("Ekspres", body.express), ("Hassas", body.sensitive)] if flg]
        plate = body.arac_plaka.strip().upper()
        courier = body.kurye_adi.strip()
        if plate and not courier:
            v = s.db.get_vehicle_by_plate(plate)
            if v:
                courier = v.get("varsayilan_kurye", "")
        stops = build_route_stops(body.gonderici_il, body.gonderici_ilce, body.alici_il, body.alici_ilce, dep_iso, eta_iso, plate, courier)
        data = {
            "takip_no": tn,
            "gonderici_ad": body.gonderici_ad.strip(),
            "gonderici_tel": body.gonderici_tel.strip(),
            "gonderici_il": body.gonderici_il,
            "gonderici_ilce": body.gonderici_ilce.strip() or "Merkez",
            "gonderici_adres": body.gonderici_adres.strip(),
            "alici_ad": body.alici_ad.strip(),
            "alici_tel": body.alici_tel.strip(),
            "alici_il": body.alici_il,
            "alici_ilce": body.alici_ilce.strip() or "Merkez",
            "alici_adres": body.alici_adres.strip(),
            "agirlik": round(body.agirlik, 2),
            "desi": round(body.desi, 2),
            "mesafe_km": fee["mesafe_km"],
            "ozel_etiketler": ", ".join(tags),
            "ozel_not": body.ozel_not.strip(),
            "odeme_turu": body.odeme_turu,
            "ucret": fee["toplam"],
            "durum": "Kabul Edildi",
            "mevcut_il": body.gonderici_il,
            "mevcut_sube": stops[0]["sube_adi"],
            "arac_plaka": plate,
            "kurye_adi": courier,
            "kalkis_zamani": dep_iso,
            "tahmini_teslimat": eta_iso,
            "kurumsal_musteri_id": body.kurumsal_musteri_id,
            "indirim_orani": disc,
            "kapida_urun_bedeli": round(body.kapida_urun_bedeli, 2) if body.odeme_turu == "Kapıda Ödeme" else 0.0,
        }
        k_id = s.db.create_shipment(actor, data, stops, f"Web/Mobil portal üzerinden kabul edildi ({stops[0]['sube_adi']}).")
        sh = s.db.get_shipment_by_id(k_id)
        return {"ok": True, "id": k_id, "takip_no": tn, "shipment": _enrich_shipment(sh)}
    except Exception as exc:
        _handle_err(exc)


@app.put("/api/shipments/{kargo_id}/operation")
def api_update_operation(kargo_id: int, body: OperationUpdateIn, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    sh = s.db.get_shipment_by_id(kargo_id)
    if not sh:
        raise HTTPException(status_code=404, detail="Kargo bulunamadı.")
    try:
        s.db.update_shipment_operation(
            actor, kargo_id, body.durum, body.mevcut_il, body.mevcut_sube.strip(),
            body.arac_plaka.strip().upper(), body.kurye_adi.strip(),
            body.kalkis_zamani.strip() or sh.get("kalkis_zamani", ""),
            body.varis_zamani.strip(),
            body.tahmini_teslimat.strip() or sh["tahmini_teslimat"],
            body.aciklama.strip(),
        )
        return {"ok": True, "shipment": _enrich_shipment(s.db.get_shipment_by_id(kargo_id))}
    except Exception as exc:
        _handle_err(exc)


@app.post("/api/shipments/{kargo_id}/simulate")
def api_simulate_step(kargo_id: int, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    try:
        msg = s.db.advance_shipment_simulation(actor, kargo_id)
        sh = s.db.get_shipment_by_id(kargo_id)
        return {"ok": True, "message": msg, "shipment": _enrich_shipment(sh)}
    except Exception as exc:
        _handle_err(exc)


@app.delete("/api/shipments/{kargo_id}")
def api_delete_shipment(kargo_id: int, actor: Dict[str, Any] = Depends(require_admin)):
    s = get_svc()
    try:
        s.db.delete_shipment(actor, kargo_id)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.post("/api/shipments/smart-search")
def api_smart_search(body: SmartSearchIn, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    from analytics import parse_and_execute_smart_search
    s = get_svc()
    res = parse_and_execute_smart_search(s.db, body.query)
    res["items"] = [_enrich_shipment(x) for x in res.pop("shipments", [])]
    return res


@app.post("/api/quick-scan")
def api_quick_scan(body: QuickScanIn, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    sh = s.db.get_shipment_by_tracking(body.tracking_no)
    if not sh:
        raise HTTPException(status_code=404, detail=f"'{body.tracking_no}' takip numaralı kargo bulunamadı.")
    old_status = sh["durum"]
    try:
        s.db.update_shipment_operation(
            actor, sh["id"], body.durum, body.mevcut_il, body.mevcut_sube.strip(),
            body.arac_plaka.strip().upper() or sh.get("arac_plaka", ""),
            body.kurye_adi.strip() or sh.get("kurye_adi", ""),
            now_iso() if body.durum in ("Çıkış Şubesinden Yola Çıktı", "Dağıtıma Çıktı") else (sh.get("kalkis_zamani") or now_iso()),
            now_iso() if body.durum in ("Aktarma Merkezinde", "Varış Şubesinde", "Teslim Edildi") else (sh.get("varis_zamani") or ""),
            sh["tahmini_teslimat"],
            body.aciklama.strip() or "Hızlı Okut-Geç İstasyonu ile seri tarama yapıldı.",
        )
        s.db.log_audit(actor, "Seri Barkod İstasyonu", f"Web Hızlı Okut-Geç: {old_status} -> {body.durum} ({body.mevcut_sube})", tracking_no=sh["takip_no"])
        return {"ok": True, "old_status": old_status, "shipment": _enrich_shipment(s.db.get_shipment_by_id(sh["id"]))}
    except Exception as exc:
        _handle_err(exc)


# ------------------------------------------------------------------
# 6. KURYE PANELİ (AKILLI DAĞITIM SIRASI + DİJİTAL İMZA + 4 HANELİ PIN)
# ------------------------------------------------------------------
@app.get("/api/courier/shipments")
def api_courier_shipments(only_active: bool = True, smart: bool = False, actor: Dict[str, Any] = Depends(current_actor)):
    s = get_svc()
    if actor["rol"] == ROLE_COURIER:
        rows = s.db.get_courier_shipments(actor["ad_soyad"], only_active=only_active)
    else:
        rows = [x for x in s.db.get_all_shipments() if (not only_active or x["durum"] != "Teslim Edildi")]
    if smart and rows:
        from analytics import compute_smart_delivery_order
        plan = compute_smart_delivery_order(s.db, rows)
        items = []
        for it in plan:
            en = _enrich_shipment(it["shipment"])
            en["sira_no"] = it["sira_no"]
            en["oncelik_puani"] = it["oncelik_puani"]
            en["oncelik_gerekcesi"] = it["oncelik_gerekcesi"]
            items.append(en)
        return {"smart": True, "items": items}
    return {"smart": False, "items": [_enrich_shipment(r) for r in rows]}


@app.post("/api/courier/{kargo_id}/complete")
def api_courier_complete(kargo_id: int, body: CourierCompleteIn, actor: Dict[str, Any] = Depends(current_actor)):
    s = get_svc()
    if actor["rol"] != ROLE_COURIER:
        raise HTTPException(status_code=403, detail="Bu işlem yalnızca Kurye rolündeki kullanıcılar içindir.")
    sh = s.db.get_shipment_by_id(kargo_id)
    if not sh:
        raise HTTPException(status_code=404, detail="Kargo bulunamadı.")
    sig_path = ""
    if body.delivered and body.signature_data_url and body.signature_data_url.startswith("data:image/"):
        try:
            _, b64part = body.signature_data_url.split(",", 1)
            raw = base64.b64decode(b64part)
            sig_path = os.path.join(s.db.get_deliveries_dir(), f"imza_{sh['takip_no']}_{int(time.time())}.png")
            with open(sig_path, "wb") as f:
                f.write(raw)
        except Exception:
            sig_path = ""
    try:
        s.db.courier_complete_delivery(
            actor, kargo_id, delivered=body.delivered,
            receiver_name=body.receiver_name, delivery_code=body.delivery_code,
            fail_reason=body.fail_reason, note=body.note,
            cod_method=body.cod_method, signature_path=sig_path,
        )
        return {"ok": True, "shipment": _enrich_shipment(s.db.get_shipment_by_id(kargo_id))}
    except Exception as exc:
        _handle_err(exc)


# ------------------------------------------------------------------
# 7. CANLI 81 İL FİLO RADARI
# ------------------------------------------------------------------
@app.get("/api/radar")
def api_radar(actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    active = [sh for sh in s.db.get_all_shipments() if sh["durum"] != "Teslim Edildi"]
    vehicles_map = {v["plaka"].upper(): v for v in s.db.get_all_vehicles()}
    points = []
    city_counts: Dict[str, int] = {}
    for sh in active:
        city = sh["mevcut_il"]
        if city not in TURKEY_CITIES:
            continue
        lat, lon, _, plate = TURKEY_CITIES[city]
        o_coords = list(TURKEY_CITIES[sh["gonderici_il"]][:2]) if sh["gonderici_il"] in TURKEY_CITIES else [lat, lon]
        d_coords = list(TURKEY_CITIES[sh["alici_il"]][:2]) if sh["alici_il"] in TURKEY_CITIES else [lat, lon]
        city_counts[city] = city_counts.get(city, 0) + 1
        rt, dl = get_delay_or_remaining_text(sh)
        veh = vehicles_map.get((sh.get("arac_plaka") or "").upper())
        points.append({
            "id": sh["id"],
            "takip_no": sh["takip_no"],
            "durum": sh["durum"],
            "status_color": STATUS_COLORS.get(sh["durum"], "#EA580C"),
            "is_delayed": dl,
            "delay_text": rt,
            "mevcut_il": city,
            "mevcut_sube": sh["mevcut_sube"],
            "gonderici_il": sh["gonderici_il"],
            "alici_il": sh["alici_il"],
            "arac_plaka": sh.get("arac_plaka", ""),
            "arac_tipi": veh["arac_tipi"] if veh else "",
            "arac_doluluk": round(float(veh["doluluk_yuzde"]), 0) if veh else None,
            "kurye_adi": sh.get("kurye_adi", ""),
            "alici_ad": sh.get("alici_ad", ""),
            "alici_tel": sh.get("alici_tel", ""),
            "ozel_etiketler": sh.get("ozel_etiketler", "") or "",
            "eta_tr": format_dt_tr(sh.get("tahmini_teslimat")),
            "ucret_tr": format_tl(float(sh.get("ucret") or 0.0)),
            "lat": lat,
            "lon": lon,
            "origin_coords": o_coords,
            "dest_coords": d_coords,
            "plate": plate,
        })
    hub_edges = [
        [TURKEY_CITIES[u][0], TURKEY_CITIES[u][1], TURKEY_CITIES[v][0], TURKEY_CITIES[v][1]]
        for u, v, _w in HUB_EDGES
        if u in TURKEY_CITIES and v in TURKEY_CITIES
    ]
    return {
        "active_count": len(points),
        "delayed_count": sum(1 for p in points if p["is_delayed"]),
        "cold_count": sum(1 for p in points if "Soğuk Zincir" in (p["ozel_etiketler"] or "")),
        "out_count": sum(1 for p in points if p["durum"] == "Dağıtıma Çıktı"),
        "active_vehicles": sum(1 for v in vehicles_map.values() if v["durum"] == "Seferde"),
        "active_cities": len(city_counts),
        "city_counts": city_counts,
        "hub_edges": hub_edges,
        "points": points,
    }


# ------------------------------------------------------------------
# 8. KURUMSAL MODÜLLER (SEFER, CARİ, COD, HASAR/İADE)
# ------------------------------------------------------------------
@app.get("/api/voyages")
def api_list_voyages(actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    rows = s.ent.get_all_voyages()
    for v in rows:
        v["kalkis_tr"] = format_dt_tr(v.get("kalkis_zamani"))
        v["varis_tr"] = format_dt_tr(v.get("varis_zamani"))
    return {"items": rows, "available": s.ent.get_available_shipments_for_voyage()}


@app.post("/api/voyages")
def api_create_voyage(body: VoyageCreateIn, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    try:
        vid, sno = s.ent.create_voyage(
            actor, body.arac_plaka, body.surucu_kurye, body.cikis_il, body.cikis_sube,
            body.hedef_il, body.hedef_sube, body.kalkis_zamani or now_iso(), body.kargo_ids, body.notlar,
        )
        return {"ok": True, "id": vid, "sefer_no": sno}
    except Exception as exc:
        _handle_err(exc)


@app.post("/api/voyages/{sefer_id}/status")
def api_bulk_voyage_status(sefer_id: int, body: VoyageStatusIn, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    try:
        cnt = s.ent.bulk_update_voyage_status(
            actor, sefer_id, body.durum, body.current_city, body.current_branch,
            body.event_iso or now_iso(), body.note,
        )
        return {"ok": True, "updated_count": cnt}
    except Exception as exc:
        _handle_err(exc)


@app.delete("/api/voyages/{sefer_id}")
def api_delete_voyage(sefer_id: int, actor: Dict[str, Any] = Depends(require_admin)):
    s = get_svc()
    try:
        s.ent.delete_voyage(actor, sefer_id)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.get("/api/voyages/{sefer_id}/shipments")
def api_voyage_shipments(sefer_id: int, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    rows = s.ent.get_voyage_shipments(sefer_id)
    return {"items": [_enrich_shipment(r) for r in rows]}


@app.post("/api/voyages/{sefer_id}/shipments")
def api_voyage_add_shipments(sefer_id: int, body: VoyageAddShipmentsIn, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    try:
        added = s.ent.add_shipments_to_voyage(actor, sefer_id, body.kargo_ids)
        return {"ok": True, "added": added}
    except Exception as exc:
        _handle_err(exc)


@app.delete("/api/voyages/{sefer_id}/shipments/{kargo_id}")
def api_voyage_remove_shipment(sefer_id: int, kargo_id: int, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    try:
        s.ent.remove_shipment_from_voyage(actor, sefer_id, kargo_id)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.get("/api/corporate")
def api_list_corporate(actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    return {"items": s.ent.get_all_corporate_customers()}


@app.post("/api/corporate")
def api_save_corporate(body: CorporateCustomerIn, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    try:
        cid = s.ent.save_corporate_customer(
            actor, body.firma_adi, body.vergi_no, body.yetkili_ad, body.telefon, body.eposta,
            body.il, body.ilce, body.adres, body.indirim_orani, body.kredi_limiti, body.notlar,
            body.aktif, musteri_id=body.id,
        )
        return {"ok": True, "id": cid}
    except Exception as exc:
        _handle_err(exc)


@app.delete("/api/corporate/{musteri_id}")
def api_delete_corporate(musteri_id: int, actor: Dict[str, Any] = Depends(require_admin)):
    s = get_svc()
    try:
        s.ent.delete_corporate_customer(actor, musteri_id)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.get("/api/corporate/{musteri_id}/ledger")
def api_corporate_ledger(musteri_id: int, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    rows = s.ent.get_corporate_ledger(musteri_id)
    for r in rows:
        r["zaman_tr"] = format_dt_tr(r["zaman"])
    return {"items": rows}


@app.post("/api/corporate/{musteri_id}/payment")
def api_corporate_payment(musteri_id: int, body: CorporatePaymentIn, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    try:
        s.ent.record_corporate_payment(actor, musteri_id, body.tutar, body.odeme_yontemi, body.aciklama)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.get("/api/cod")
def api_list_cod(stage: str = "Tümü", method: str = "Tümü", q: str = "", actor: Dict[str, Any] = Depends(current_actor)):
    s = get_svc()
    cname = actor["ad_soyad"] if actor["rol"] == ROLE_COURIER else None
    rows = s.ent.get_cod_records(stage_filter=stage, method_filter=method, query=q, courier_name=cname)
    summary = s.ent.get_cod_summary(courier_name=cname)
    return {"summary": summary, "items": rows}


@app.put("/api/cod/{cod_id}")
def api_update_cod(cod_id: int, body: CodUpdateIn, actor: Dict[str, Any] = Depends(current_actor)):
    s = get_svc()
    try:
        s.ent.update_cod_stage(actor, cod_id, body.new_stage, body.method, body.urun_bedeli, body.ref_note)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.get("/api/claims")
def api_list_claims(status: str = "Tümü", q: str = "", actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    return {
        "claims": s.ent.get_all_claims(status_filter=status, query=q),
        "undelivered": [_enrich_shipment(u) for u in s.ent.get_undelivered_shipments()],
    }


@app.post("/api/claims/second-delivery/{kargo_id}")
def api_second_delivery(kargo_id: int, body: SecondDeliveryIn, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    try:
        eta = body.new_eta_iso or dt_to_iso(datetime.now() + timedelta(hours=18))
        s.ent.schedule_second_delivery(actor, kargo_id, eta, body.plate, body.courier, body.note)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.post("/api/claims/return/{kargo_id}")
def api_create_return(kargo_id: int, body: ReturnShipmentIn, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    try:
        ret_tn = s.ent.create_return_shipment(actor, kargo_id, body.note)
        return {"ok": True, "return_tracking_no": ret_tn}
    except Exception as exc:
        _handle_err(exc)


@app.post("/api/claims")
def api_create_claim(body: ClaimCreateIn, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    try:
        tno = s.ent.create_damage_claim(actor, body.kargo_id, body.talep_turu, body.talep_tutari, body.aciklama)
        return {"ok": True, "talep_no": tno}
    except Exception as exc:
        _handle_err(exc)


@app.put("/api/claims/{claim_id}")
def api_update_claim(claim_id: int, body: ClaimUpdateIn, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    try:
        s.ent.update_damage_claim(actor, claim_id, body.new_status, body.approved_amount, body.decision_note)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


# ------------------------------------------------------------------
# 9. ANALİTİK, SLA, KÂRLILIK, TAKVİM & DÖNEMSEL RAPORLAR (LAZY IMPORT)
# ------------------------------------------------------------------
@app.get("/api/analytics/overview")
def api_analytics_overview(actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    from analytics import (
        compute_branch_courier_scorecards,
        compute_performance_metrics,
        detect_stale_shipments,
        evaluate_kpi_targets,
    )
    from polish_core import compute_profitability_metrics

    s = get_svc()
    return {
        "performance": compute_performance_metrics(s.db),
        "scorecards": compute_branch_courier_scorecards(s.db),
        "profitability": compute_profitability_metrics(s.db),
        "kpi_eval": evaluate_kpi_targets(s.db),
        "stale": detect_stale_shipments(s.db, threshold_hours=24),
    }


@app.get("/api/reports/period")
def api_period_report(
    start_date: str = "",
    end_date: str = "",
    region: str = "Tüm Bölgeler",
    payment: str = "Tümü",
    actor: Dict[str, Any] = Depends(require_staff_or_admin),
):
    from analytics import compute_period_report
    s = get_svc()
    cfg = s.db.get_settings()
    end_d = end_date or datetime.now().strftime("%Y-%m-%d")
    start_d = start_date or (datetime.now() - timedelta(days=60)).strftime("%Y-%m-%d")
    rep = compute_period_report(s.db, start_d, end_d, region_filter=region, payment_filter=payment)
    rep["kdv_orani"] = float(cfg.get("kdv_orani", DEFAULT_SETTINGS["kdv_orani"]))
    rep["shipments"] = [
        {
            "id": x.get("id"),
            "takip_no": x.get("takip_no"),
            "durum": x.get("durum"),
            "gonderici_il": x.get("gonderici_il"),
            "alici_il": x.get("alici_il"),
            "varis_bolge": get_city_region(x.get("alici_il", "")),
            "ucret": float(x.get("ucret") or 0.0),
            "ucret_tr": format_tl(float(x.get("ucret") or 0.0)),
            "odeme_turu": x.get("odeme_turu"),
            "olusturma_zamani": x.get("olusturma_zamani"),
            "olusturma_tr": format_dt_tr(x.get("olusturma_zamani")),
            "is_delayed": is_shipment_delayed(x) or x.get("durum") == "Teslim Edilemedi",
        }
        for x in rep.get("shipments", [])[:250]
    ]
    return rep


@app.get("/api/reports/period.pdf")
def api_period_report_pdf(
    start_date: str = "",
    end_date: str = "",
    region: str = "Tüm Bölgeler",
    payment: str = "Tümü",
    actor: Dict[str, Any] = Depends(require_staff_or_admin),
):
    from analytics import compute_period_report
    from reportlab.lib import colors as rl_colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as pdf_canvas
    import reports as rep_mod

    s = get_svc()
    end_d = end_date or datetime.now().strftime("%Y-%m-%d")
    start_d = start_date or (datetime.now() - timedelta(days=60)).strftime("%Y-%m-%d")
    r = compute_period_report(s.db, start_d, end_d, region_filter=region, payment_filter=payment)
    cfg = s.db.get_settings()

    def _build(path: str) -> None:
        rep_mod._ensure_pdf_fonts()
        w, h = A4
        m = 14 * mm
        c = pdf_canvas.Canvas(path, pagesize=A4)
        c.setFillColor(rl_colors.HexColor("#141210"))
        c.rect(0, h - 28 * mm, w, 28 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.HexColor("#EA580C"))
        c.rect(0, h - 29.2 * mm, w, 1.2 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.white)
        c.setFont(rep_mod.PDF_BOLD, 15)
        c.drawString(m, h - 13 * mm, f"{cfg.get('firma_adi', DEFAULT_SETTINGS['firma_adi'])} — DÖNEMSEL RAPOR")
        c.setFont(rep_mod.PDF_REG, 9)
        c.drawString(m, h - 21 * mm, f"Dönem: {start_d} / {end_d}  •  Bölge: {region}  •  Ödeme: {payment}")
        y = h - 40 * mm
        c.setFillColor(rl_colors.HexColor("#1C1917"))
        c.setFont(rep_mod.PDF_BOLD, 10)
        for line in [
            f"Toplam Gönderi: {r['toplam_gonderi']} ({r['teslim_edilen']} teslim)  |  SLA: %{r['sla_yuzde']:.1f}  |  Gecikmiş: {r['gecikmis_sayisi']}",
            f"Brüt Ciro: {format_tl(r['brut_ciro'])}  |  Matrah: {format_tl(r['matrah_toplam'])}  |  KDV: {format_tl(r['kdv_toplam'])}",
            f"Maliyet: {format_tl(r['maliyet_toplam'])}  |  Tahmini Net Kâr: {format_tl(r['net_kar'])} (Marj %{r['kar_marji']:.1f})",
        ]:
            c.drawString(m, y, line)
            y -= 6.5 * mm
        y -= 4 * mm
        c.setFont(rep_mod.PDF_BOLD, 10.5)
        c.setFillColor(rl_colors.HexColor("#EA580C"))
        c.drawString(m, y, "7 Coğrafi Bölge Bazlı Özet")
        y -= 6 * mm
        c.setFont(rep_mod.PDF_REG, 9)
        c.setFillColor(rl_colors.HexColor("#1C1917"))
        for rb in r["regions"]:
            c.drawString(m, y, f"{rb['bolge']:22s}  •  {rb['adet']:3d} kargo  •  Brüt: {format_tl(rb['ciro'])}  •  Net Kâr: {format_tl(rb['net_kar'])}")
            y -= 5.5 * mm
        y -= 5 * mm
        c.setFont(rep_mod.PDF_BOLD, 10.5)
        c.setFillColor(rl_colors.HexColor("#0D9488"))
        c.drawString(m, y, f"Gönderi Listesi (İlk {min(25, len(r['shipments']))} Kayıt)")
        y -= 6 * mm
        c.setFont(rep_mod.PDF_REG, 8.2)
        c.setFillColor(rl_colors.HexColor("#1C1917"))
        for sh in r["shipments"][:25]:
            if y < 18 * mm:
                break
            c.drawString(m, y, f"{sh['takip_no']} | {format_dt_tr(sh.get('olusturma_zamani'))} | {sh['gonderici_il']} -> {sh['alici_il']} | {sh['durum']} | {format_tl(float(sh['ucret']))}")
            y -= 5 * mm
        c.showPage()
        c.save()

    return _temp_file_response(".pdf", f"Donemsel_Rapor_{start_d}_{end_d}.pdf", "application/pdf", _build)


@app.get("/api/reports/period.xlsx")
def api_period_report_excel(
    start_date: str = "",
    end_date: str = "",
    region: str = "Tüm Bölgeler",
    payment: str = "Tümü",
    actor: Dict[str, Any] = Depends(require_staff_or_admin),
):
    from analytics import compute_period_report
    import openpyxl

    s = get_svc()
    end_d = end_date or datetime.now().strftime("%Y-%m-%d")
    start_d = start_date or (datetime.now() - timedelta(days=60)).strftime("%Y-%m-%d")
    r = compute_period_report(s.db, start_d, end_d, region_filter=region, payment_filter=payment)

    def _build(path: str) -> None:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Bölgesel Özet"
        ws.append(["Bölge", "Gönderi Adedi", "Brüt Ciro (TL)", "Tahmini Net Kâr (TL)"])
        for rb in r["regions"]:
            ws.append([rb["bolge"], rb["adet"], round(rb["ciro"], 2), round(rb["net_kar"], 2)])
        ws2 = wb.create_sheet("Dönem Kargoları")
        ws2.append(["Takip No", "Tarih", "Çıkış", "Varış", "Varış Bölgesi", "Durum", "Ödeme", "Ücret (TL)"])
        for sh in r["shipments"]:
            ws2.append([
                sh["takip_no"], format_dt_tr(sh.get("olusturma_zamani")), sh["gonderici_il"], sh["alici_il"],
                get_city_region(sh["alici_il"]), sh["durum"], sh["odeme_turu"], float(sh["ucret"]),
            ])
        wb.save(path)

    return _temp_file_response(
        ".xlsx",
        f"Donemsel_Rapor_{start_d}_{end_d}.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        _build,
    )


@app.get("/api/calendar")
def api_calendar(actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    all_sh = s.db.get_all_shipments()
    active = [_enrich_shipment(x) for x in all_sh if x["durum"] != "Teslim Edildi"]
    eta_events = []
    for x in all_sh:
        d_iso = (x.get("tahmini_teslimat") or "")[:10]
        if len(d_iso) == 10:
            eta_events.append({
                "date": d_iso,
                "takip_no": x["takip_no"],
                "gonderici_il": x["gonderici_il"],
                "alici_il": x["alici_il"],
                "alici_ad": x["alici_ad"],
                "durum": x["durum"],
            })
    reminders = s.db.get_upcoming_vehicle_reminders(within_days=30)
    crit_count = sum(1 for r in reminders if r.get("seviye") == "Kritik")
    voyages = s.ent.get_all_voyages()
    vehicles = s.db.get_all_vehicles()
    return {
        "upcoming_etas": active[:40],
        "eta_events": eta_events,
        "vehicle_reminders": reminders,
        "crit_count": crit_count,
        "voyages": voyages,
        "vehicles": vehicles,
    }


# ------------------------------------------------------------------
# 10. ŞUBE, ARAÇ FİLOSU & ADMİN PANELİ
# ------------------------------------------------------------------
@app.get("/api/branches")
def api_list_branches(actor: Dict[str, Any] = Depends(current_actor)):
    return {"items": get_svc().db.get_all_branches()}


@app.post("/api/branches")
def api_save_branch(body: BranchIn, actor: Dict[str, Any] = Depends(require_admin)):
    try:
        get_svc().db.save_branch(
            actor, body.sube_adi, body.tip, body.il, body.ilce, body.adres,
            body.telefon, body.cikis_saatleri, body.aktif, branch_id=body.id,
        )
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.delete("/api/branches/{branch_id}")
def api_delete_branch(branch_id: int, actor: Dict[str, Any] = Depends(require_admin)):
    try:
        get_svc().db.delete_branch(actor, branch_id)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.get("/api/fleet")
def api_list_fleet(actor: Dict[str, Any] = Depends(current_actor)):
    s = get_svc()
    vehicles = s.db.get_all_vehicles()
    couriers = s.db.get_active_couriers()
    all_sh = s.db.get_all_shipments()
    c_stats = []
    for c in couriers:
        nm = c["ad_soyad"]
        mine = [x for x in all_sh if tr_lower(x.get("kurye_adi")) == tr_lower(nm)]
        act = [x for x in mine if x["durum"] != "Teslim Edildi"]
        deliv = [x for x in mine if x["durum"] == "Teslim Edildi"]
        delayed = [x for x in act if is_shipment_delayed(x)]
        plates = sorted({v["plaka"] for v in vehicles if tr_lower(v.get("varsayilan_kurye")) == tr_lower(nm)})
        c_stats.append({
            "ad_soyad": nm,
            "kullanici_adi": c.get("kullanici_adi", ""),
            "bagli_sube": c.get("bagli_sube", ""),
            "araclar": ", ".join(plates) if plates else "-",
            "aktif_kargo": len(act),
            "teslim_edilen": len(deliv),
            "gecikmis": len(delayed),
            "aktif_kg": round(sum(float(x.get("agirlik") or 0) for x in act), 1),
        })
    return {"vehicles": vehicles, "couriers": couriers, "courier_summary": c_stats}


@app.post("/api/fleet")
def api_save_vehicle(body: VehicleIn, actor: Dict[str, Any] = Depends(require_admin)):
    try:
        get_svc().db.save_vehicle(
            actor, body.plaka, body.arac_tipi, body.max_agirlik_kg, body.max_desi,
            body.bagli_sube, body.durum, body.varsayilan_kurye, body.notlar, vehicle_id=body.id,
        )
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.put("/api/fleet/{vehicle_id}/maintenance")
def api_vehicle_maint(vehicle_id: int, body: VehicleMaintIn, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    try:
        get_svc().db.update_vehicle_maintenance(actor, vehicle_id, body.muayene_tarihi, body.sigorta_tarihi, body.sonraki_bakim_tarihi)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.delete("/api/fleet/{vehicle_id}")
def api_delete_vehicle(vehicle_id: int, actor: Dict[str, Any] = Depends(require_admin)):
    try:
        get_svc().db.delete_vehicle(actor, vehicle_id)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.get("/api/admin/overview")
def api_admin_overview(actor: Dict[str, Any] = Depends(require_local_admin)):
    s = get_svc()
    users = s.db.get_all_users()
    for u in users:
        u.pop("sifre_hash", None)
        u.pop("guvenlik_cevabi_hash", None)
        u["kayit_tr"] = format_dt_tr(u.get("olusturma_zamani"))
    branches = ["Genel Merkez"] + [b["sube_adi"] for b in s.db.get_all_branches() if b["sube_adi"] != "Genel Merkez"]
    return {
        "users": users,
        "branches": branches,
        "settings": {k: v for k, v in s.db.get_settings().items() if k != "web_token_secret"},
        "db_summary": s.db.get_db_summary(),
        "cache_stats": s.db.get_cache_stats(),
        "kpi_targets": s.db.get_kpi_targets(),
        "trash": s.db.get_trash_items(),
    }


@app.get("/api/admin/backup.db")
def api_admin_backup_db(actor: Dict[str, Any] = Depends(require_local_admin)):
    s = get_svc()
    return _temp_file_response(
        ".db",
        f"karagoz_express_yedek_{datetime.now():%Y%m%d_%H%M}.db",
        "application/octet-stream",
        lambda p: s.db.backup_database(actor, p),
    )


@app.post("/api/admin/users")
def api_admin_create_user(body: UserCreateIn, actor: Dict[str, Any] = Depends(require_local_admin)):
    _block_demo(actor)
    try:
        get_svc().db.create_user(actor, body.kullanici_adi, body.sifre, body.ad_soyad, body.rol, body.bagli_sube)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.put("/api/admin/users/{user_id}")
def api_admin_update_user(user_id: int, body: UserUpdateIn, actor: Dict[str, Any] = Depends(require_local_admin)):
    _block_demo(actor)
    try:
        get_svc().db.update_user(actor, user_id, body.ad_soyad, body.rol, body.bagli_sube, body.aktif, body.yeni_sifre)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.delete("/api/admin/users/{user_id}")
def api_admin_delete_user(user_id: int, actor: Dict[str, Any] = Depends(require_local_admin)):
    _block_demo(actor)
    try:
        get_svc().db.delete_user(actor, user_id)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.get("/api/admin/audit")
def api_admin_audit(user_filter: str = "", tracking_query: str = "", action_filter: str = "", actor: Dict[str, Any] = Depends(require_local_admin)):
    rows = get_svc().db.get_audit_logs(user_filter=user_filter, tracking_query=tracking_query, action_filter=action_filter)[:150]
    for r in rows:
        r["zaman_tr"] = format_dt_tr(r["zaman"])
    return {"items": rows}


@app.get("/api/admin/notifications")
def api_admin_notifications(q: str = "", channel: str = "Tümü", actor: Dict[str, Any] = Depends(require_local_admin)):
    rows = get_svc().db.get_customer_notifications(tracking_query=q, channel=channel)[:150]
    for r in rows:
        r["zaman_tr"] = format_dt_tr(r["zaman"])
    return {"items": rows}


@app.put("/api/admin/settings")
def api_admin_settings(updates: Dict[str, str], actor: Dict[str, Any] = Depends(require_local_admin)):
    _block_demo(actor)
    clean = {k: v for k, v in updates.items() if k != "web_token_secret"}
    try:
        get_svc().db.save_settings(actor, clean)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.post("/api/admin/kpi-targets")
def api_admin_save_kpi(body: KpiTargetIn, actor: Dict[str, Any] = Depends(require_local_admin)):
    try:
        get_svc().db.save_kpi_target(actor, body.hedef_tipi, body.hedef_adi, body.sla_hedef_yuzde, body.aylik_ciro_hedef, body.hareketsiz_esik_saat)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.delete("/api/admin/kpi-targets/{target_id}")
def api_admin_del_kpi(target_id: int, actor: Dict[str, Any] = Depends(require_local_admin)):
    try:
        get_svc().db.delete_kpi_target(actor, target_id)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.post("/api/admin/trash/{trash_id}/restore")
def api_admin_restore_trash(trash_id: int, actor: Dict[str, Any] = Depends(require_local_admin)):
    try:
        lbl = get_svc().db.restore_trash_item(actor, trash_id)
        return {"ok": True, "restored": lbl}
    except Exception as exc:
        _handle_err(exc)


@app.delete("/api/admin/trash/{trash_id}")
def api_admin_purge_trash(trash_id: int, actor: Dict[str, Any] = Depends(require_local_admin)):
    try:
        get_svc().db.purge_trash_item(actor, trash_id)
        return {"ok": True}
    except Exception as exc:
        _handle_err(exc)


@app.post("/api/admin/demo/load")
def api_admin_load_demo(actor: Dict[str, Any] = Depends(require_local_admin)):
    from demo_data import load_rich_demo_data
    res = load_rich_demo_data(get_svc().db, actor)
    return {"ok": True, "summary": res}


@app.post("/api/admin/demo/reset")
def api_admin_reset_db(actor: Dict[str, Any] = Depends(require_local_admin)):
    from demo_data import reset_database
    reset_database(get_svc().db, actor)
    return {"ok": True}


# ------------------------------------------------------------------
# 11. PDF / EXCEL / CSV İNDİRMELERİ (DİNAMİK TEMBEL YÜKLEME)
# ------------------------------------------------------------------
@app.get("/api/shipments/{kargo_id}/label.pdf")
def api_pdf_label(kargo_id: int, actor: Dict[str, Any] = Depends(current_actor)):
    from reports import generate_shipping_label_pdf
    s = get_svc()
    sh = s.db.get_shipment_by_id(kargo_id)
    if not sh:
        raise HTTPException(status_code=404, detail="Kargo bulunamadı.")
    stops = s.db.get_shipment_stops(kargo_id)
    cfg = s.db.get_settings()
    s.db.log_audit(actor, "PDF Etiket Oluşturuldu", f"Web PDF etiket indirildi: {sh['takip_no']}", tracking_no=sh["takip_no"])
    return _temp_file_response(".pdf", f"Kargo_Etiketi_{sh['takip_no']}.pdf", "application/pdf",
                               lambda p: generate_shipping_label_pdf(sh, stops, p, cfg))


@app.get("/api/shipments/{kargo_id}/receipt.pdf")
def api_pdf_receipt(kargo_id: int, actor: Dict[str, Any] = Depends(current_actor)):
    from reports import generate_delivery_receipt_pdf
    s = get_svc()
    sh = s.db.get_shipment_by_id(kargo_id)
    if not sh:
        raise HTTPException(status_code=404, detail="Kargo bulunamadı.")
    stops = s.db.get_shipment_stops(kargo_id)
    hist = s.db.get_shipment_history(kargo_id)
    cfg = s.db.get_settings()
    return _temp_file_response(".pdf", f"Teslimat_Tutanagi_{sh['takip_no']}.pdf", "application/pdf",
                               lambda p: generate_delivery_receipt_pdf(sh, stops, hist, p, cfg))


@app.get("/api/shipments/{kargo_id}/invoice.pdf")
def api_pdf_invoice(kargo_id: int, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    from polish_core import generate_vat_invoice_pdf
    s = get_svc()
    sh = s.db.get_shipment_by_id(kargo_id)
    if not sh:
        raise HTTPException(status_code=404, detail="Kargo bulunamadı.")
    cfg = s.db.get_settings()
    return _temp_file_response(".pdf", f"Fatura_{sh['takip_no']}.pdf", "application/pdf",
                               lambda p: generate_vat_invoice_pdf(sh, p, cfg))


@app.get("/api/shipments/{kargo_id}/tracking-card.html")
def api_customer_tracking_card(kargo_id: int, actor: Dict[str, Any] = Depends(current_actor)):
    import html as html_mod
    import qrcode
    s = get_svc()
    sh = s.db.get_shipment_by_id(kargo_id)
    if not sh:
        raise HTTPException(status_code=404, detail="Kargo bulunamadı.")
    stops = s.db.get_shipment_stops(kargo_id)
    hist = s.db.get_shipment_history(kargo_id)
    cfg = s.db.get_settings()
    firma = cfg.get("firma_adi", DEFAULT_SETTINGS["firma_adi"])
    pct = int(round(compute_progress(sh, stops) * 100))
    rt, _ = get_delay_or_remaining_text(sh)
    qr = qrcode.QRCode(box_size=4, border=2)
    qr.add_data(f"{firma} | {sh['takip_no']} | {sh['gonderici_il']}->{sh['alici_il']} | {sh['durum']}")
    qr.make(fit=True)
    buf = io.BytesIO()
    qr.make_image(fill_color="#141210", back_color="#FFFFFF").save(buf, format="PNG")
    qr_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    stop_html = "".join(
        f"<div style='padding:8px 10px;border:1px solid #443C36;border-radius:8px;background:{'#EA580C' if st['durak_durumu']=='Mevcut Konum' else '#231F1C'}'>"
        f"<b>{st['sira_no']}. {html_mod.escape(st['il'])}</b><br><small>{html_mod.escape(st['sube_adi'])}</small></div>"
        for st in stops
    )
    hist_html = "".join(
        f"<div style='padding:8px 0;border-bottom:1px dashed #443C36'><b>{html_mod.escape(h['durum'])}</b> — {html_mod.escape(h['il'])} / {html_mod.escape(h['sube'])}"
        f" <small style='color:#A89F96'>({format_dt_tr(h['zaman'])})</small><br><small>{html_mod.escape(h.get('aciklama',''))}</small></div>"
        for h in reversed(hist)
    )
    doc = (
        f"<!doctype html><html lang='tr'><head><meta charset='utf-8'><title>{html_mod.escape(sh['takip_no'])} — {html_mod.escape(firma)}</title>"
        f"<style>body{{margin:0;padding:24px;background:#141210;color:#FAF7F2;font-family:Segoe UI,sans-serif}}.card{{max-width:780px;margin:0 auto;background:#231F1C;border:1px solid #443C36;border-radius:14px;padding:20px}}</style></head>"
        f"<body><div class='card'><div style='display:flex;justify-content:space-between;align-items:center;gap:14px'>"
        f"<div><div style='color:#EA580C;font-weight:800'>{html_mod.escape(firma)}</div><h1 style='margin:4px 0'>{html_mod.escape(sh['takip_no'])}</h1>"
        f"<div>{html_mod.escape(sh['gonderici_il'])} → {html_mod.escape(sh['alici_il'])} • <b>{html_mod.escape(sh['durum'])}</b> ({html_mod.escape(rt)})</div>"
        f"<div style='color:#A89F96;margin-top:4px'>Mevcut Konum: {html_mod.escape(sh['mevcut_il'])} — {html_mod.escape(sh['mevcut_sube'])}</div></div>"
        f"<img src='data:image/png;base64,{qr_b64}' width='104' height='104' style='border-radius:8px;background:#fff;padding:4px'/></div>"
        f"<div style='margin:14px 0;height:10px;background:#141210;border-radius:99px;overflow:hidden'><div style='height:100%;width:{pct}%;background:#EA580C'></div></div>"
        f"<div style='display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px;margin-bottom:14px'>{stop_html}</div>"
        f"<h3>Hareket Geçmişi</h3>{hist_html}</div></body></html>"
    )
    return Response(
        content=doc.encode("utf-8"),
        media_type="text/html; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="Takip_Karti_{sh["takip_no"]}.html"'},
    )


@app.get("/api/shipments/batch-labels.pdf")
def api_pdf_batch_labels(ids: str = "", actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    from polish_core import generate_batch_labels_pdf
    s = get_svc()
    if ids.strip():
        id_list = [int(x) for x in ids.split(",") if x.strip().isdigit()]
        shipments = [sh for sh in (s.db.get_shipment_by_id(i) for i in id_list) if sh]
    else:
        shipments = s.db.get_all_shipments()[:12]
    if not shipments:
        raise HTTPException(status_code=400, detail="Etiket basılacak kargo bulunamadı.")
    cfg = s.db.get_settings()
    return _temp_file_response(".pdf", f"Toplu_Etiket_{len(shipments)}_Adet.pdf", "application/pdf",
                               lambda p: generate_batch_labels_pdf(shipments, p, cfg))


@app.get("/api/voyages/{sefer_id}/manifest.pdf")
def api_pdf_manifest(sefer_id: int, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    voy = s.ent.get_voyage_by_id(sefer_id)
    if not voy:
        raise HTTPException(status_code=404, detail="Sefer bulunamadı.")
    return _temp_file_response(".pdf", f"Sefer_Manifestosu_{voy['sefer_no']}.pdf", "application/pdf",
                               lambda p: s.ent.generate_manifest_pdf(sefer_id, p))


@app.get("/api/corporate/{musteri_id}/statement.pdf")
def api_pdf_statement(musteri_id: int, actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    s = get_svc()
    cust = s.ent.get_corporate_customer_by_id(musteri_id)
    if not cust:
        raise HTTPException(status_code=404, detail="Kurumsal müşteri bulunamadı.")
    return _temp_file_response(".pdf", f"Cari_Ekstre_{musteri_id}.pdf", "application/pdf",
                               lambda p: s.ent.generate_corporate_statement_pdf(musteri_id, p))


@app.get("/api/reports/executive.pdf")
def api_pdf_executive(actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    from reports import generate_executive_summary_pdf
    s = get_svc()
    cfg = s.db.get_settings()
    return _temp_file_response(".pdf", f"Karagoz_Express_Yonetici_Ozeti_{datetime.now():%Y%m%d}.pdf", "application/pdf",
                               lambda p: generate_executive_summary_pdf(s.db, p, cfg))


@app.get("/api/export/excel")
def api_export_excel(actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    from reports import export_to_excel
    s = get_svc()
    return _temp_file_response(
        ".xlsx",
        f"Karagoz_Express_Rapor_{datetime.now():%Y%m%d}.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        lambda p: export_to_excel(s.db, p),
    )


@app.get("/api/export/csv")
def api_export_csv(actor: Dict[str, Any] = Depends(require_staff_or_admin)):
    from reports import export_to_csv
    s = get_svc()
    with tempfile.TemporaryDirectory() as td:
        base_csv = os.path.join(td, "kargolar.csv")
        c1, c2 = export_to_csv(s.db, base_csv)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.write(c1, arcname="kargolar.csv")
            zf.write(c2, arcname="hareket_gecmisi.csv")
        return Response(
            content=buf.getvalue(),
            media_type="application/zip",
            headers={"Content-Disposition": f'attachment; filename="Karagoz_Express_CSV_{datetime.now():%Y%m%d}.zip"'},
        )


# ------------------------------------------------------------------
# 12. PWA STATİK SUNUMU (/, /manifest.json, /sw.js, /static, /assets)
# ------------------------------------------------------------------
@app.get("/manifest.json")
def pwa_manifest():
    return JSONResponse({
        "name": "Karagöz Express Lojistik | 81 İl Kargo Takip & Yönetim",
        "short_name": "Karagöz Express",
        "description": "81 İl Kargo Takip, Canlı Filo Radarı, Sefer Manifestosu, Kurumsal Cari ve Kurye Dijital İmza Platformu",
        "start_url": "/",
        "display": "standalone",
        "background_color": "#141210",
        "theme_color": "#EA580C",
        "icons": [
            {"src": "/logo.png", "sizes": "256x256", "type": "image/png", "purpose": "any maskable"},
        ],
    })


@app.get("/logo.png")
def serve_logo():
    logo_path = os.path.join(PROJECT_DIR, "karagoz_logo.png")
    if not os.path.exists(logo_path):
        from polish_core import generate_karagoz_icon
        generate_karagoz_icon(PROJECT_DIR)
    if os.path.exists(logo_path):
        return FileResponse(logo_path, media_type="image/png")
    raise HTTPException(status_code=404, detail="Logo bulunamadı.")


@app.get("/sw.js")
def service_worker():
    return FileResponse(os.path.join(STATIC_DIR, "sw.js"), media_type="application/javascript")


if os.path.isdir(ASSETS_DIR):
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")
if os.path.isdir(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


@app.get("/")
def serve_index():
    return FileResponse(os.path.join(STATIC_DIR, "index.html"), media_type="text/html; charset=utf-8")
