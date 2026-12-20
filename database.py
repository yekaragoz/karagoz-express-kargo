#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
database.py - Karagöz Express Lojistik Veritabanı Yönetimi (SQLite), RBAC,
Şube/Aktarma Ağı, Araç Filosu Kapasite Kontrolü, Tarife Ayarları,
Kurumsal/Sefer/COD/Hasar/Teslimat Kanıtı Şeması ve Yedekleme Modülü.
"""

import hashlib
import hmac
import json
import os
import random
import re
import secrets
import shutil
import sqlite3
import sys
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from fast_cache import TTLCache

from cities_tr import (
    DEFAULT_REGIONAL_HUBS,
    HUB_EDGES,
    HUB_GRAPH,
    HUB_NAMES,
    PROVINCES_81,
    TURKEY_CITIES,
    TURKEY_CITY_INFO,
    TURKEY_OUTLINE,
    TURKEY_PLATE_LIST,
    TURKEY_REGIONS,
    TURKEY_SORTED_CITIES,
    find_hub_path,
    get_city_coords,
    get_city_hub,
    get_city_plate,
    get_city_region,
    haversine_road_km as road_distance_km,
)

BASE_DIR = (
    os.path.dirname(os.path.abspath(sys.executable))
    if getattr(sys, "frozen", False)
    else os.path.dirname(os.path.abspath(__file__))
)
DB_PATH = os.path.join(BASE_DIR, "kargo_takip.db")
DEMO_DB_PATH = os.path.join(BASE_DIR, "kargo_takip_demo.db")
MAX_LOGIN_ATTEMPTS = 5
LOGIN_LOCKOUT_SECONDS = 60

SECURITY_QUESTIONS: List[str] = [
    "İlkokul öğretmeninizin adı nedir?",
    "Doğduğunuz şehir hangisidir?",
    "İlk evcil hayvanınızın adı nedir?",
    "En sevdiğiniz çocukluk arkadaşınızın adı nedir?",
    "Annenizin doğum şehri hangisidir?",
    "İlk aracınızın veya telefonunuzun markası nedir?",
]

ROLE_ADMIN, ROLE_STAFF, ROLE_COURIER = "Yönetici", "Şube Personeli", "Kurye"
ROLE_LIST = [ROLE_ADMIN, ROLE_STAFF, ROLE_COURIER]

STATUS_LIST = [
    "Kabul Edildi", "Çıkış Şubesinden Yola Çıktı", "Aktarma Merkezinde",
    "Varış Şubesinde", "Dağıtıma Çıktı", "Teslim Edildi", "Teslim Edilemedi",
]
IN_TRANSIT_STATUSES = {"Çıkış Şubesinden Yola Çıktı", "Aktarma Merkezinde", "Varış Şubesinde"}
PAYMENT_TYPES = ["Gönderici Ödemeli", "Alıcı Ödemeli", "Kapıda Ödeme"]

STATUS_COLORS = {
    "Kabul Edildi": "#D97706", "Çıkış Şubesinden Yola Çıktı": "#EA580C",
    "Aktarma Merkezinde": "#CA8A04", "Varış Şubesinde": "#0D9488",
    "Dağıtıma Çıktı": "#B45309", "Teslim Edildi": "#16A34A", "Teslim Edilemedi": "#E11D48",
}

VEHICLE_TYPES = ["Panelvan", "Kamyonet", "Tır / Çekici", "Frigorifik (Soğuk Zincir)", "Motosiklet"]
VEHICLE_STATUSES = ["Müsait", "Seferde", "Bakımda"]
BRANCH_TYPES = ["Şube", "Aktarma Merkezi"]

DELIVERY_FAIL_REASONS = [
    "Alıcı adreste bulunamadı", "Adres hatalı / eksik", "Alıcı teslimatı reddetti",
    "Alıcıya telefonla ulaşılamadı", "İş yeri / bina kapalı",
    "Kapıda ödeme tutarı hazır değil", "Diğer (açıklamada belirtildi)",
]

AUDIT_ACTION_TYPES = [
    "Giriş Yapıldı", "Çıkış Yapıldı", "Kargo Oluşturuldu", "Operasyon Güncellendi", "Kargo Silindi",
    "Kurye Teslimatı (Teslim Edildi)", "Kurye Teslimatı (Teslim Edilemedi)", "PDF Etiket Oluşturuldu",
    "Veri Dışa Aktarıldı", "Şube İşlemi", "Araç Filosu İşlemi", "Kullanıcı Yönetimi",
    "Ayarlar Güncellendi", "Veritabanı Yedekleme", "Veritabanı Geri Yükleme", "Otomatik Yedekleme",
    "Rota Simülasyonu", "Toplu Excel Aktarımı", "PDF Teslimat Tutanağı", "Demo Verisi Yüklendi",
    "Veritabanı Sıfırlandı", "Sefer ve Manifesto İşlemi", "Toplu Sefer Güncellemesi",
    "PDF Sefer Manifestosu", "Kurumsal Cari İşlemi", "Kurumsal Tahsilat", "PDF Hesap Ekstresi",
    "Kapıda Ödeme Mutabakatı", "İkinci Dağıtım Planlandı", "İade Kargosu Oluşturuldu",
    "Hasar / Tazminat İşlemi", "Yönetici Özet PDF Raporu", "Akıllı Dağıtım Sırası",
    "Çöp Kutusundan Geri Yüklendi", "Çöp Kutusu Kalıcı Silme", "Şifre Değiştirildi",
    "Hatalı Giriş Kilidi", "Ekran Kilitlendi", "PDF KDV'li Fatura", "Toplu PDF Etiket", "Canlı Filo Radarı",
    "Yeni Kullanıcı Kaydı", "Şifre Sıfırlandı", "Demo Modu Başlatıldı",
    "Seri Barkod İstasyonu", "Müşteri HTML Takip Kartı", "KPI Hedef Güncellendi",
    "Araç Bakım / Muayene Planı", "Dönemsel Yönetim Raporu",
]

DEFAULT_SETTINGS: Dict[str, str] = {
    "firma_adi": "KARAGÖZ EXPRESS LOJİSTİK",
    "firma_alt_baslik": "KARGO TAŞIMA ETİKETİ VE TESLİM FİŞİ",
    "baz_ucret": "65.0", "kg_desi_birim_ucret": "18.5", "km_birim_ucret": "0.16",
    "kirilabilir_ucret": "45.0", "soguk_zincir_ucret": "120.0", "ekspres_ucret": "90.0",
    "hassas_ucret": "35.0", "kapida_odeme_ucret": "35.0",
    "km_yakit_maliyet": "3.2", "kurye_teslim_maliyet": "22.0", "kdv_orani": "20.0",
}

def hash_password(password: str, salt_hex: Optional[str] = None, iterations: int = 120_000) -> str:
    """Her kullanıcıya özel rastgele 16 bayt tuz (salt) ile hashlib.pbkdf2_hmac SHA-256 üretir."""
    salt = bytes.fromhex(salt_hex) if salt_hex else secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations).hex()
    return f"pbkdf2_sha256${iterations}${salt.hex()}${dk}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Yeni (pbkdf2_sha256$iters$salt$dk) ve eski (salt:dk) PBKDF2 formatlarını güvenli karşılaştırır."""
    if not stored_hash:
        return False
    try:
        if stored_hash.startswith("pbkdf2_sha256$"):
            parts = stored_hash.split("$")
            if len(parts) != 4:
                return False
            iters = int(parts[1])
            salt = bytes.fromhex(parts[2])
            expected_hex = parts[3]
            dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iters).hex()
            return hmac.compare_digest(dk, expected_hex)
        if ":" in stored_hash:
            salt_hex, expected_hex = stored_hash.split(":", 1)
            salt = bytes.fromhex(salt_hex)
            dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 100_000).hex()
            return hmac.compare_digest(dk, expected_hex)
    except ValueError:
        return False
    return False


def tr_lower(text: Optional[str]) -> str:
    return (text or "").replace("İ", "i").replace("I", "ı").lower()


def format_tl(amount: float) -> str:
    return f"{amount:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " ₺"


def now_iso() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def dt_to_iso(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M")


def format_dt_tr(iso_str: Optional[str]) -> str:
    if not iso_str:
        return "-"
    try:
        return datetime.strptime(iso_str[:16], "%Y-%m-%d %H:%M").strftime("%d.%m.%Y %H:%M")
    except ValueError:
        return iso_str


def parse_dt_tr(text: str, field_name: str = "Tarih-Saat") -> str:
    cleaned = text.strip()
    if not cleaned:
        raise ValueError(f"{field_name} alanı boş bırakılamaz.")
    for fmt in ("%d.%m.%Y %H:%M", "%d/%m/%Y %H:%M", "%Y-%m-%d %H:%M"):
        try:
            return datetime.strptime(cleaned, fmt).strftime("%Y-%m-%d %H:%M")
        except ValueError:
            continue
    raise ValueError(f"{field_name} formatı geçersiz ('{cleaned}').\nÖrnek: 20.12.2026 14:30")


def parse_positive_float(text: str, field_name: str, allow_zero: bool = False) -> float:
    cleaned = text.strip().replace(",", ".")
    if not cleaned:
        raise ValueError(f"{field_name} alanı boş bırakılamaz.")
    try:
        val = float(cleaned)
    except ValueError:
        raise ValueError(f"{field_name} alanına yalnızca sayısal değer giriniz (örn. 4.5).")
    if (not allow_zero and val <= 0) or (allow_zero and val < 0) or val > 100000:
        raise ValueError(f"{field_name} değeri geçerli sınırlar dışındadır.")
    return round(val, 2)


def is_shipment_delayed(shipment: Dict[str, Any]) -> bool:
    if shipment.get("durum") == "Teslim Edildi" or not shipment.get("tahmini_teslimat"):
        return False
    try:
        return datetime.now() > datetime.strptime(shipment["tahmini_teslimat"][:16], "%Y-%m-%d %H:%M")
    except ValueError:
        return False


def get_delay_or_remaining_text(shipment: Dict[str, Any]) -> Tuple[str, bool]:
    if shipment.get("durum") == "Teslim Edildi":
        return f"Teslim Edildi ({format_dt_tr(shipment.get('teslim_zamani'))})", False
    eta = shipment.get("tahmini_teslimat")
    if not eta:
        return "Planlanıyor", False
    try:
        eta_dt = datetime.strptime(eta[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        return "-", False
    diff = eta_dt - datetime.now()
    days, rem = divmod(int(abs(diff.total_seconds()) // 60), 1440)
    hours, mins = divmod(rem, 60)
    parts = ([f"{days} gün"] if days else []) + ([f"{hours} saat"] if hours else [])
    if not days and mins:
        parts.append(f"{mins} dk")
    dur = " ".join(parts) or "1 dk"
    return (f"GECİKTİ (+{dur})", True) if diff.total_seconds() < 0 else (f"Kalan: {dur}", False)


def estimate_delivery_hours(origin: str, dest: str, is_express: bool = False) -> int:
    d = road_distance_km(origin, dest)
    hrs = 14 if d <= 50 else 22 if d <= 250 else 32 if d <= 550 else 46 if d <= 900 else 64
    return max(8, int(round(hrs * 0.65))) if is_express else hrs


def estimate_eta_iso(dep_iso: str, origin: str, dest: str, is_express: bool = False) -> str:
    try:
        dep_dt = datetime.strptime(dep_iso[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        dep_dt = datetime.now()
    return (dep_dt + timedelta(hours=estimate_delivery_hours(origin, dest, is_express))).strftime("%Y-%m-%d %H:%M")


def build_route_stops(
    origin_city: str, origin_dist: str, dest_city: str, dest_dist: str,
    dep_iso: str, eta_iso: str, plate: str = "", courier: str = "",
) -> List[Dict[str, Any]]:
    o_hub = TURKEY_CITIES.get(origin_city, (0, 0, "Ankara", "06"))[2]
    d_hub = TURKEY_CITIES.get(dest_city, (0, 0, "Ankara", "06"))[2]
    stops: List[Dict[str, Any]] = [
        {"il": origin_city, "sube_adi": f"{origin_city} {origin_dist.strip() or 'Merkez'} Çıkış Şubesi", "durak_tipi": "Çıkış Şubesi"}
    ]
    for hc in find_hub_path(o_hub, d_hub):
        stops.append({"il": hc, "sube_adi": HUB_NAMES.get(hc, f"{hc} Aktarma Merkezi"), "durak_tipi": "Aktarma Merkezi"})
    stops.append({"il": dest_city, "sube_adi": f"{dest_city} {dest_dist.strip() or 'Merkez'} Varış Şubesi", "durak_tipi": "Varış Şubesi"})
    try:
        start_dt = datetime.strptime(dep_iso[:16], "%Y-%m-%d %H:%M")
        end_dt = datetime.strptime(eta_iso[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        start_dt, end_dt = datetime.now(), datetime.now() + timedelta(hours=36)
    total_secs = max(3600, int((end_dt - start_dt).total_seconds()))
    for idx, st in enumerate(stops):
        planned = start_dt + timedelta(seconds=int(total_secs * (idx / max(1, len(stops) - 1))))
        st.update({
            "sira_no": idx + 1, "planlanan_zaman": dt_to_iso(planned), "gerceklesen_zaman": "",
            "durak_durumu": "Mevcut Konum" if idx == 0 else "Bekliyor",
            "arac_plaka": plate if idx == 0 else "", "kurye_adi": courier if idx == 0 else "",
        })
    return stops


def calculate_fee(
    origin: str, dest: str, weight: float, desi: float, payment_type: str,
    fragile: bool = False, cold_chain: bool = False, express: bool = False,
    sensitive: bool = False, tariffs: Optional[Dict[str, str]] = None, discount_pct: float = 0.0,
) -> Dict[str, float]:
    cfg = tariffs or DEFAULT_SETTINGS
    base = float(cfg.get("baz_ucret", DEFAULT_SETTINGS["baz_ucret"]))
    per_unit = float(cfg.get("kg_desi_birim_ucret", DEFAULT_SETTINGS["kg_desi_birim_ucret"]))
    per_km = float(cfg.get("km_birim_ucret", DEFAULT_SETTINGS["km_birim_ucret"]))
    dist, unit = road_distance_km(origin, dest), max(weight, desi)
    w_fee, d_fee = round(unit * per_unit, 2), round(dist * per_km, 2)
    extras = (
        (float(cfg.get("kirilabilir_ucret", 45.0)) if fragile else 0.0)
        + (float(cfg.get("soguk_zincir_ucret", 120.0)) if cold_chain else 0.0)
        + (float(cfg.get("ekspres_ucret", 90.0)) if express else 0.0)
        + (float(cfg.get("hassas_ucret", 35.0)) if sensitive else 0.0)
        + (float(cfg.get("kapida_odeme_ucret", 35.0)) if payment_type == "Kapıda Ödeme" else 0.0)
    )
    subtotal = round(base + w_fee + d_fee + extras, 2)
    disc_rate = max(0.0, min(60.0, float(discount_pct or 0.0)))
    disc_amt = round(subtotal * (disc_rate / 100.0), 2)
    return {
        "mesafe_km": dist, "ucretlendirilen_birim": unit, "baz_ucret": base,
        "agirlik_ucreti": w_fee, "mesafe_ucreti": d_fee, "ek_hizmet": round(extras, 2),
        "ara_toplam": subtotal, "indirim_orani": disc_rate, "indirim_tutari": disc_amt,
        "toplam": round(max(0.0, subtotal - disc_amt), 2),
    }


def compute_progress(shipment: Dict[str, Any], stops: List[Dict[str, Any]]) -> float:
    fixed = {"Teslim Edildi": 1.0, "Dağıtıma Çıktı": 0.92, "Teslim Edilemedi": 0.90, "Varış Şubesinde": 0.80, "Kabul Edildi": 0.10}
    if shipment.get("durum") in fixed:
        return fixed[shipment["durum"]]
    cur_idx = 0
    for i, st in enumerate(stops):
        if st.get("durak_durumu") == "Mevcut Konum":
            cur_idx = i
            break
        if st.get("durak_durumu") == "Tamamlandı":
            cur_idx = i
    ratio = cur_idx / max(1, len(stops) - 1)
    if shipment.get("durum") == "Çıkış Şubesinden Yola Çıktı":
        return max(0.24, min(0.68, (cur_idx + 0.5) / max(1, len(stops) - 1) * 0.78))
    return max(0.32, min(0.74, 0.20 + ratio * 0.62))


class DatabaseManager:
    def __init__(self, db_path: str = DB_PATH):
        self.db_path = db_path
        self._failed_logins: Dict[str, Tuple[int, Optional[datetime]]] = {}
        self._local = threading.local()
        self._conn_lock = threading.Lock()
        self._all_conns: List[sqlite3.Connection] = []
        self._data_version: int = 1
        self._tracking_cache = TTLCache(ttl_seconds=60.0, max_size=512)
        self.init_database()
        self.seed_initial_data()

    @property
    def data_version(self) -> int:
        return self._data_version

    def bump_version(self) -> None:
        self._data_version += 1
        self._tracking_cache.invalidate()

    def get_deliveries_dir(self) -> str:
        d = os.path.join(os.path.dirname(os.path.abspath(self.db_path)), "deliveries")
        os.makedirs(d, exist_ok=True)
        return d

    def _get_connection(self) -> sqlite3.Connection:
        conn: Optional[sqlite3.Connection] = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                conn.execute("SELECT 1")
                return conn
            except sqlite3.Error:
                self._local.conn = None
        conn = sqlite3.connect(self.db_path, timeout=15.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA synchronous = NORMAL")
        conn.execute("PRAGMA cache_size = -16000")
        conn.execute("PRAGMA temp_store = MEMORY")
        conn.execute("PRAGMA mmap_size = 67108864")
        conn.execute("PRAGMA busy_timeout = 5000")
        self._local.conn = conn
        with self._conn_lock:
            self._all_conns.append(conn)
        return conn

    def close_all_connections(self) -> None:
        with self._conn_lock:
            for c in list(self._all_conns):
                try:
                    c.commit()
                    c.close()
                except Exception:
                    pass
            self._all_conns.clear()
        self._local = threading.local()

    @contextmanager
    def _connect(self):
        conn = self._get_connection()
        before = conn.total_changes
        try:
            yield conn
            conn.commit()
            if conn.total_changes != before:
                self._data_version += 1
        except Exception:
            try:
                conn.rollback()
            except sqlite3.Error:
                pass
            raise

    def init_database(self) -> None:
        with self._connect() as conn:
            conn.executescript("""
CREATE TABLE IF NOT EXISTS kullanicilar (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kullanici_adi TEXT UNIQUE NOT NULL, sifre_hash TEXT NOT NULL,
    ad_soyad TEXT NOT NULL, rol TEXT NOT NULL, bagli_sube TEXT DEFAULT '', aktif INTEGER NOT NULL DEFAULT 1, olusturma_zamani TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS subeler (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sube_adi TEXT UNIQUE NOT NULL, tip TEXT NOT NULL, il TEXT NOT NULL, ilce TEXT NOT NULL,
    adres TEXT NOT NULL, telefon TEXT NOT NULL, cikis_saatleri TEXT NOT NULL, aktif INTEGER NOT NULL DEFAULT 1, olusturma_zamani TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS araclar (
    id INTEGER PRIMARY KEY AUTOINCREMENT, plaka TEXT UNIQUE NOT NULL, arac_tipi TEXT NOT NULL, max_agirlik_kg REAL NOT NULL,
    max_desi REAL NOT NULL, bagli_sube TEXT NOT NULL, durum TEXT NOT NULL DEFAULT 'Müsait',
    varsayilan_kurye TEXT DEFAULT '', notlar TEXT DEFAULT '', olusturma_zamani TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sistem_ayarlari (anahtar TEXT PRIMARY KEY, deger TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS denetim_kayitlari (
    id INTEGER PRIMARY KEY AUTOINCREMENT, zaman TEXT NOT NULL, kullanici_adi TEXT NOT NULL,
    kullanici_rol TEXT NOT NULL, islem_turu TEXT NOT NULL, takip_no TEXT DEFAULT '', detay TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kargolar (
    id INTEGER PRIMARY KEY AUTOINCREMENT, takip_no TEXT UNIQUE NOT NULL,
    gonderici_ad TEXT NOT NULL, gonderici_tel TEXT NOT NULL, gonderici_il TEXT NOT NULL, gonderici_ilce TEXT NOT NULL, gonderici_adres TEXT NOT NULL,
    alici_ad TEXT NOT NULL, alici_tel TEXT NOT NULL, alici_il TEXT NOT NULL, alici_ilce TEXT NOT NULL, alici_adres TEXT NOT NULL,
    agirlik REAL NOT NULL, desi REAL NOT NULL, mesafe_km REAL NOT NULL, ozel_etiketler TEXT DEFAULT '', ozel_not TEXT DEFAULT '',
    odeme_turu TEXT NOT NULL, ucret REAL NOT NULL, durum TEXT NOT NULL, mevcut_il TEXT NOT NULL, mevcut_sube TEXT NOT NULL,
    arac_plaka TEXT DEFAULT '', kurye_adi TEXT DEFAULT '', kalkis_zamani TEXT DEFAULT '', varis_zamani TEXT DEFAULT '',
    tahmini_teslimat TEXT NOT NULL, teslim_zamani TEXT DEFAULT '', teslim_kodu TEXT DEFAULT '', teslim_alan_ad TEXT DEFAULT '',
    teslim_edilememe_nedeni TEXT DEFAULT '', kurumsal_musteri_id INTEGER DEFAULT NULL, indirim_orani REAL DEFAULT 0,
    kapida_urun_bedeli REAL DEFAULT 0, iade_kaynak_takip_no TEXT DEFAULT '', imza_yolu TEXT DEFAULT '',
    teslim_foto_yolu TEXT DEFAULT '', olusturma_zamani TEXT NOT NULL, guncelleme_zamani TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kargo_duraklari (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kargo_id INTEGER NOT NULL, sira_no INTEGER NOT NULL,
    il TEXT NOT NULL, sube_adi TEXT NOT NULL, durak_tipi TEXT NOT NULL, planlanan_zaman TEXT DEFAULT '', gerceklesen_zaman TEXT DEFAULT '',
    durak_durumu TEXT NOT NULL, arac_plaka TEXT DEFAULT '', kurye_adi TEXT DEFAULT '',
    FOREIGN KEY (kargo_id) REFERENCES kargolar(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS hareket_gecmisi (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kargo_id INTEGER NOT NULL, takip_no TEXT NOT NULL, zaman TEXT NOT NULL,
    durum TEXT NOT NULL, il TEXT NOT NULL, sube TEXT NOT NULL, arac_plaka TEXT DEFAULT '', kurye_adi TEXT DEFAULT '',
    kalkis_saati TEXT DEFAULT '', varis_saati TEXT DEFAULT '', aciklama TEXT DEFAULT '',
    FOREIGN KEY (kargo_id) REFERENCES kargolar(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS musteri_bildirimleri (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kargo_id INTEGER NOT NULL, takip_no TEXT NOT NULL, zaman TEXT NOT NULL,
    kanal TEXT NOT NULL, alici_ad TEXT NOT NULL, alici_iletisim TEXT NOT NULL, konu TEXT NOT NULL, mesaj TEXT NOT NULL,
    durum_tetikleyici TEXT NOT NULL, olusturan_kullanici TEXT DEFAULT 'sistem',
    FOREIGN KEY (kargo_id) REFERENCES kargolar(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS seferler (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sefer_no TEXT UNIQUE NOT NULL, arac_plaka TEXT NOT NULL,
    surucu_kurye TEXT DEFAULT '', cikis_il TEXT NOT NULL, cikis_sube TEXT NOT NULL, hedef_il TEXT NOT NULL,
    hedef_sube TEXT NOT NULL, durum TEXT NOT NULL DEFAULT 'Planlandı', kalkis_zamani TEXT DEFAULT '',
    varis_zamani TEXT DEFAULT '', notlar TEXT DEFAULT '', olusturan_kullanici TEXT DEFAULT 'sistem',
    olusturma_zamani TEXT NOT NULL, guncelleme_zamani TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sefer_kargolari (
    id INTEGER PRIMARY KEY AUTOINCREMENT, sefer_id INTEGER NOT NULL, kargo_id INTEGER NOT NULL,
    eklenme_zamani TEXT NOT NULL, UNIQUE(sefer_id, kargo_id),
    FOREIGN KEY (sefer_id) REFERENCES seferler(id) ON DELETE CASCADE,
    FOREIGN KEY (kargo_id) REFERENCES kargolar(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS kurumsal_musteriler (
    id INTEGER PRIMARY KEY AUTOINCREMENT, firma_adi TEXT UNIQUE NOT NULL, vergi_no TEXT DEFAULT '',
    yetkili_ad TEXT NOT NULL, telefon TEXT NOT NULL, eposta TEXT DEFAULT '', il TEXT NOT NULL,
    ilce TEXT DEFAULT '', adres TEXT NOT NULL, indirim_orani REAL NOT NULL DEFAULT 0,
    kredi_limiti REAL NOT NULL DEFAULT 50000, notlar TEXT DEFAULT '', aktif INTEGER NOT NULL DEFAULT 1, olusturma_zamani TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cari_hareketler (
    id INTEGER PRIMARY KEY AUTOINCREMENT, musteri_id INTEGER NOT NULL, zaman TEXT NOT NULL,
    islem_turu TEXT NOT NULL, takip_no TEXT DEFAULT '', odeme_yontemi TEXT DEFAULT 'Cari Hesap',
    tutar REAL NOT NULL, aciklama TEXT DEFAULT '', kullanici_adi TEXT DEFAULT 'sistem',
    FOREIGN KEY (musteri_id) REFERENCES kurumsal_musteriler(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS cod_mutabakat (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kargo_id INTEGER UNIQUE NOT NULL, takip_no TEXT NOT NULL,
    gonderici_ad TEXT NOT NULL, alici_ad TEXT NOT NULL, kurye_adi TEXT DEFAULT '', sube_adi TEXT DEFAULT '',
    urun_bedeli REAL NOT NULL DEFAULT 0, kargo_ucreti REAL NOT NULL DEFAULT 0,
    tahsil_yontemi TEXT NOT NULL DEFAULT 'Belirtilmedi', durum TEXT NOT NULL DEFAULT 'Bekliyor',
    kurye_tahsil_zamani TEXT DEFAULT '', sube_teslim_zamani TEXT DEFAULT '',
    gonderici_aktarim_zamani TEXT DEFAULT '', referans_not TEXT DEFAULT '', guncelleme_zamani TEXT NOT NULL,
    FOREIGN KEY (kargo_id) REFERENCES kargolar(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS hasar_tazminat (
    id INTEGER PRIMARY KEY AUTOINCREMENT, talep_no TEXT UNIQUE NOT NULL, kargo_id INTEGER NOT NULL,
    takip_no TEXT NOT NULL, talep_turu TEXT NOT NULL, durum TEXT NOT NULL DEFAULT 'İnceleniyor',
    talep_tutari REAL NOT NULL DEFAULT 0, onaylanan_tutar REAL NOT NULL DEFAULT 0,
    foto_yolu TEXT DEFAULT '', aciklama TEXT NOT NULL, karar_notu TEXT DEFAULT '',
    olusturan_kullanici TEXT DEFAULT 'sistem', olusturma_zamani TEXT NOT NULL, guncelleme_zamani TEXT NOT NULL,
    FOREIGN KEY (kargo_id) REFERENCES kargolar(id) ON DELETE CASCADE);
CREATE TABLE IF NOT EXISTS cop_kutusu (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kayit_turu TEXT NOT NULL, kayit_baslik TEXT NOT NULL,
    takip_no TEXT DEFAULT '', json_veri TEXT NOT NULL, silen_kullanici TEXT NOT NULL, silme_zamani TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS kpi_hedefleri (
    id INTEGER PRIMARY KEY AUTOINCREMENT, hedef_tipi TEXT NOT NULL, hedef_adi TEXT NOT NULL,
    sla_hedef_yuzde REAL NOT NULL DEFAULT 90.0, aylik_ciro_hedef REAL NOT NULL DEFAULT 5000.0,
    hareketsiz_esik_saat INTEGER NOT NULL DEFAULT 24, guncelleme_zamani TEXT NOT NULL,
    UNIQUE(hedef_tipi, hedef_adi));
""")
            self._ensure_columns(conn, "kullanicilar", [
                ("eposta", "TEXT DEFAULT ''"),
                ("telefon", "TEXT DEFAULT ''"),
                ("sehir", "TEXT DEFAULT ''"),
                ("guvenlik_sorusu", "TEXT DEFAULT ''"),
                ("guvenlik_cevabi_hash", "TEXT DEFAULT ''"),
            ])
            self._ensure_columns(conn, "araclar", [
                ("muayene_tarihi", "TEXT DEFAULT ''"),
                ("sigorta_bitis", "TEXT DEFAULT ''"),
                ("sonraki_bakim_tarihi", "TEXT DEFAULT ''"),
            ])
            self._ensure_columns(conn, "kargolar", [
                ("teslim_kodu", "TEXT DEFAULT ''"), ("teslim_alan_ad", "TEXT DEFAULT ''"), ("teslim_edilememe_nedeni", "TEXT DEFAULT ''"),
                ("kurumsal_musteri_id", "INTEGER DEFAULT NULL"), ("indirim_orani", "REAL DEFAULT 0"),
                ("kapida_urun_bedeli", "REAL DEFAULT 0"), ("iade_kaynak_takip_no", "TEXT DEFAULT ''"),
                ("imza_yolu", "TEXT DEFAULT ''"), ("teslim_foto_yolu", "TEXT DEFAULT ''"),
            ])
            for k, v in DEFAULT_SETTINGS.items():
                conn.execute("INSERT OR IGNORE INTO sistem_ayarlari (anahtar, deger) VALUES (?, ?)", (k, v))
            # Eski varsayılan marka/yönetici adını sorunsuz yükselt
            conn.execute("UPDATE sistem_ayarlari SET deger=? WHERE anahtar='firma_adi' AND deger='ANADOLU EXPRESS LOJİSTİK'", (DEFAULT_SETTINGS["firma_adi"],))
            conn.execute("UPDATE kullanicilar SET ad_soyad='Yusuf Efe Karagöz' WHERE kullanici_adi='admin' AND ad_soyad='Ahmet Karahan'")
            self._ensure_performance_indexes(conn)

    @staticmethod
    def _ensure_performance_indexes(conn: sqlite3.Connection) -> None:
        """Sık sorgulanan takip no (UNIQUE INDEX), durum, şube, tarih, kurye ve log sütunlarına SQLite indeksleri ekler."""
        conn.executescript("""
CREATE UNIQUE INDEX IF NOT EXISTS uidx_kargolar_takip_no ON kargolar(takip_no);
CREATE UNIQUE INDEX IF NOT EXISTS uidx_kargolar_takip_upper ON kargolar(UPPER(takip_no));
CREATE INDEX IF NOT EXISTS idx_kargolar_durum ON kargolar(durum);
CREATE INDEX IF NOT EXISTS idx_kargolar_mevcut_sube ON kargolar(mevcut_sube);
CREATE INDEX IF NOT EXISTS idx_kargolar_mevcut_il ON kargolar(mevcut_il);
CREATE INDEX IF NOT EXISTS idx_kargolar_guzergah ON kargolar(gonderici_il, alici_il);
CREATE INDEX IF NOT EXISTS idx_kargolar_eta ON kargolar(tahmini_teslimat);
CREATE INDEX IF NOT EXISTS idx_kargolar_olusturma ON kargolar(olusturma_zamani DESC);
CREATE INDEX IF NOT EXISTS idx_kargolar_kurye ON kargolar(kurye_adi);
CREATE INDEX IF NOT EXISTS idx_kargolar_plaka ON kargolar(arac_plaka);
CREATE INDEX IF NOT EXISTS idx_hareket_kargo_zaman ON hareket_gecmisi(kargo_id, zaman);
CREATE INDEX IF NOT EXISTS idx_hareket_takip ON hareket_gecmisi(takip_no);
CREATE INDEX IF NOT EXISTS idx_hareket_zaman_desc ON hareket_gecmisi(zaman DESC, id DESC);
CREATE INDEX IF NOT EXISTS idx_durak_kargo_sira ON kargo_duraklari(kargo_id, sira_no);
CREATE INDEX IF NOT EXISTS idx_denetim_zaman_filtre ON denetim_kayitlari(zaman DESC, kullanici_adi, islem_turu);
CREATE INDEX IF NOT EXISTS idx_bildirim_takip_zaman ON musteri_bildirimleri(takip_no, zaman DESC);
CREATE INDEX IF NOT EXISTS idx_cod_durum_kurye ON cod_mutabakat(durum, kurye_adi);
CREATE INDEX IF NOT EXISTS idx_cari_musteri_zaman ON cari_hareketler(musteri_id, zaman DESC);
CREATE INDEX IF NOT EXISTS idx_kullanicilar_eposta ON kullanicilar(LOWER(eposta));
""")

    @staticmethod
    def _ensure_columns(conn: sqlite3.Connection, table: str, cols: List[Tuple[str, str]]) -> None:
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        for col_name, col_def in cols:
            if col_name not in existing:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")

    def authenticate_user(self, identifier: str, password: str) -> Tuple[Optional[Dict[str, Any]], str]:
        ident = identifier.strip()
        pw = password.strip()
        if not ident or not pw:
            return None, "Kullanıcı adı (veya e-posta) ve şifre alanları boş bırakılamaz."
        ukey = tr_lower(ident)
        now = datetime.now()
        fails, lock_until = self._failed_logins.get(ukey, (0, None))
        if lock_until and now < lock_until:
            rem_s = int((lock_until - now).total_seconds()) + 1
            return None, f"Çok fazla hatalı giriş denemesi! Lütfen {rem_s} saniye sonra tekrar deneyiniz."
        if lock_until and now >= lock_until:
            fails = 0
            self._failed_logins.pop(ukey, None)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM kullanicilar WHERE LOWER(kullanici_adi)=LOWER(?) OR (eposta != '' AND LOWER(eposta)=LOWER(?))",
                (ident, ident),
            ).fetchone()
            if not row or not verify_password(pw, row["sifre_hash"]):
                fails += 1
                if fails >= MAX_LOGIN_ATTEMPTS:
                    self._failed_logins[ukey] = (fails, now + timedelta(seconds=LOGIN_LOCKOUT_SECONDS))
                    self.log_audit(
                        None,
                        "Hatalı Giriş Kilidi",
                        f"'{ident}' hesabı {MAX_LOGIN_ATTEMPTS} art arda hatalı deneme nedeniyle {LOGIN_LOCKOUT_SECONDS} saniye geçici olarak kilitlendi.",
                    )
                    return None, f"{MAX_LOGIN_ATTEMPTS} kez art arda hatalı giriş yapıldı! Güvenlik nedeniyle {LOGIN_LOCKOUT_SECONDS} saniye beklemeniz gerekiyor."
                self._failed_logins[ukey] = (fails, None)
                return None, f"Hatalı kullanıcı adı/e-posta veya şifre! (Kalan deneme: {MAX_LOGIN_ATTEMPTS - fails})"
            if not row["aktif"]:
                return None, "Bu kullanıcı hesabı pasif durumdadır. Yönetici ile iletişime geçiniz."
            self._failed_logins.pop(ukey, None)
            return {
                k: row[k]
                for k in ("id", "kullanici_adi", "ad_soyad", "rol", "bagli_sube", "eposta", "telefon", "sehir", "aktif")
                if k in row.keys()
            }, ""

    def has_any_admin(self) -> bool:
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM kullanicilar WHERE rol=?", (ROLE_ADMIN,)).fetchone()[0] > 0

    def register_user(
        self,
        full_name: str,
        username: str,
        email: str,
        phone: str,
        city: str,
        branch: str,
        role_choice: str,
        security_question: str,
        security_answer: str,
        password: str,
        password_confirm: str,
    ) -> Dict[str, Any]:
        """Gerçek yeni kullanıcı kaydı: doğrulamalar, benzersizlik, tuzlanmış PBKDF2 şifre ve ilk kayıt Yönetici kuralı."""
        fname = full_name.strip()
        uname = username.strip()
        mail = email.strip().lower()
        tel = phone.strip()
        il = city.strip()
        sube = branch.strip() or f"{il} Merkez Şubesi"
        sq = security_question.strip()
        sa = security_answer.strip()
        pw = password.strip()
        pw2 = password_confirm.strip()

        if not all([fname, uname, mail, tel, il, sq, sa, pw, pw2]):
            raise ValueError("Lütfen tüm zorunlu kayıt alanlarını eksiksiz doldurunuz.")
        if len(fname) < 3:
            raise ValueError("Ad Soyad en az 3 karakter olmalıdır.")
        if len(uname) < 3 or not re.match(r"^[A-Za-z0-9_.\-]+$", uname):
            raise ValueError("Kullanıcı adı en az 3 karakter olmalı ve yalnızca harf, rakam, nokta, alt çizgi veya tire içermelidir.")
        if not re.match(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$", mail):
            raise ValueError("Lütfen geçerli bir e-posta adresi giriniz (örn. ad.soyad@firma.com).")
        digits_tel = "".join(ch for ch in tel if ch.isdigit())
        if len(digits_tel) < 10:
            raise ValueError("Lütfen geçerli bir telefon numarası giriniz (en az 10 rakam).")
        if il not in TURKEY_CITIES:
            raise ValueError("Lütfen Türkiye'nin 81 ilinden geçerli bir şehir seçiniz.")
        if len(sa) < 2:
            raise ValueError("Güvenlik sorusu cevabı en az 2 karakter olmalıdır.")
        if len(pw) < 6:
            raise ValueError("Şifreniz güvenlik için en az 6 karakter olmalıdır.")
        if pw != pw2:
            raise ValueError("Şifre ve Şifre Tekrarı alanları birbiriyle uyuşmuyor.")

        with self._connect() as conn:
            if conn.execute("SELECT 1 FROM kullanicilar WHERE LOWER(kullanici_adi)=LOWER(?)", (uname,)).fetchone():
                raise ValueError(f"'{uname}' kullanıcı adı zaten kayıtlı. Lütfen farklı bir kullanıcı adı seçiniz.")
            if conn.execute("SELECT 1 FROM kullanicilar WHERE eposta != '' AND LOWER(eposta)=LOWER(?)", (mail,)).fetchone():
                raise ValueError(f"'{mail}' e-posta adresi zaten başka bir hesapta kayıtlı.")

            # İlk kayıt olan kullanıcı (sistemde hiç Yönetici yoksa) otomatik Yönetici olur;
            # diğer yeni kullanıcılar Şube Personeli veya Kurye rolüyle açılır.
            has_admin = conn.execute("SELECT COUNT(*) FROM kullanicilar WHERE rol=?", (ROLE_ADMIN,)).fetchone()[0] > 0
            assigned_role = ROLE_ADMIN if not has_admin else (role_choice if role_choice in (ROLE_STAFF, ROLE_COURIER) else ROLE_STAFF)

            ts = now_iso()
            cur = conn.execute(
                """INSERT INTO kullanicilar
                   (kullanici_adi, sifre_hash, ad_soyad, rol, bagli_sube, eposta, telefon, sehir, guvenlik_sorusu, guvenlik_cevabi_hash, aktif, olusturma_zamani)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)""",
                (
                    uname,
                    hash_password(pw),
                    fname,
                    assigned_role,
                    sube,
                    mail,
                    tel,
                    il,
                    sq,
                    hash_password(tr_lower(sa)),
                    ts,
                ),
            )
            uid = int(cur.lastrowid)

        user_dict = {
            "id": uid,
            "kullanici_adi": uname,
            "ad_soyad": fname,
            "rol": assigned_role,
            "bagli_sube": sube,
            "eposta": mail,
            "telefon": tel,
            "sehir": il,
            "aktif": 1,
        }
        self.log_audit(user_dict, "Yeni Kullanıcı Kaydı", f"Yeni hesap oluşturuldu: {uname} ({fname} • {assigned_role} • {il})")
        return user_dict

    def get_security_question(self, identifier: str) -> Tuple[str, str]:
        """Kullanıcı adı veya e-posta için tanımlı güvenlik sorusunu döndürür."""
        ident = identifier.strip()
        if not ident:
            raise ValueError("Lütfen kullanıcı adınızı veya e-posta adresinizi giriniz.")
        with self._connect() as conn:
            row = conn.execute(
                "SELECT kullanici_adi, guvenlik_sorusu, guvenlik_cevabi_hash, aktif FROM kullanicilar WHERE LOWER(kullanici_adi)=LOWER(?) OR (eposta != '' AND LOWER(eposta)=LOWER(?))",
                (ident, ident),
            ).fetchone()
        if not row:
            raise ValueError("Bu kullanıcı adı veya e-posta adresiyle eşleşen bir hesap bulunamadı.")
        if not row["aktif"]:
            raise ValueError("Bu hesap pasif durumdadır. Yönetici ile iletişime geçiniz.")
        if not row["guvenlik_sorusu"] or not row["guvenlik_cevabi_hash"]:
            raise ValueError("Bu hesap için güvenlik sorusu tanımlanmamış. Lütfen yöneticiden şifre sıfırlama talep ediniz.")
        return row["kullanici_adi"], row["guvenlik_sorusu"]

    def reset_password_by_security_answer(
        self, identifier: str, answer: str, new_password: str, confirm_password: str
    ) -> str:
        """Güvenlik sorusu cevabını PBKDF2 ile doğrulayıp kullanıcı şifresini sıfırlar."""
        ident = identifier.strip()
        ans = tr_lower(answer.strip())
        npw = new_password.strip()
        npw2 = confirm_password.strip()
        if not ident or not ans or not npw or not npw2:
            raise ValueError("Lütfen tüm alanları doldurunuz.")
        if len(npw) < 6:
            raise ValueError("Yeni şifre en az 6 karakter olmalıdır.")
        if npw != npw2:
            raise ValueError("Yeni şifre ve tekrarı birbiriyle uyuşmuyor.")

        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, kullanici_adi, ad_soyad, rol, eposta, guvenlik_cevabi_hash, aktif FROM kullanicilar WHERE LOWER(kullanici_adi)=LOWER(?) OR (eposta != '' AND LOWER(eposta)=LOWER(?))",
                (ident, ident),
            ).fetchone()
            if not row or not row["aktif"]:
                raise ValueError("Aktif kullanıcı hesabı bulunamadı.")
            if not row["guvenlik_cevabi_hash"] or not verify_password(ans, row["guvenlik_cevabi_hash"]):
                raise ValueError("Güvenlik sorusu cevabı hatalı! Lütfen tekrar deneyiniz.")
            conn.execute("UPDATE kullanicilar SET sifre_hash=? WHERE id=?", (hash_password(npw), row["id"]))

        self._failed_logins.pop(tr_lower(row["kullanici_adi"]), None)
        if row["eposta"]:
            self._failed_logins.pop(tr_lower(row["eposta"]), None)
        self.log_audit(
            {"kullanici_adi": row["kullanici_adi"], "rol": row["rol"]},
            "Şifre Sıfırlandı",
            f"{row['kullanici_adi']} ({row['ad_soyad']}) güvenlik sorusu doğrulaması ile şifresini sıfırladı.",
        )
        return row["kullanici_adi"]

    def change_own_password(self, actor: Dict[str, Any], current_password: str, new_password: str) -> None:
        if not actor or not (actor.get("id") or actor.get("kullanici_adi")):
            raise PermissionError("Şifre değiştirmek için aktif oturum gereklidir.")
        npw = new_password.strip()
        if len(npw) < 4:
            raise ValueError("Yeni şifre en az 4 karakter olmalıdır.")
        with self._connect() as conn:
            row = None
            if actor.get("kullanici_adi"):
                row = conn.execute(
                    "SELECT id, sifre_hash FROM kullanicilar WHERE LOWER(kullanici_adi)=LOWER(?)",
                    (actor["kullanici_adi"],),
                ).fetchone()
            if not row and actor.get("id"):
                row = conn.execute("SELECT id, sifre_hash FROM kullanicilar WHERE id=?", (actor["id"],)).fetchone()
            if not row or not verify_password(current_password.strip(), row["sifre_hash"]):
                raise ValueError("Mevcut şifreniz hatalı!")
            if verify_password(npw, row["sifre_hash"]):
                raise ValueError("Yeni şifre mevcut şifrenizle aynı olamaz.")
            conn.execute("UPDATE kullanicilar SET sifre_hash=? WHERE id=?", (hash_password(npw), row["id"]))
        self.log_audit(actor, "Şifre Değiştirildi", f"{actor['kullanici_adi']} kullanıcısı kendi şifresini güncelledi.")

    def log_audit(self, actor: Optional[Dict[str, Any]], action_type: str, detail: str, tracking_no: str = "") -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO denetim_kayitlari (zaman, kullanici_adi, kullanici_rol, islem_turu, takip_no, detay) VALUES (?, ?, ?, ?, ?, ?)",
                (now_iso(), actor["kullanici_adi"] if actor else "sistem", actor["rol"] if actor else "Sistem", action_type, tracking_no, detail),
            )

    def get_audit_logs(self, user_filter: str = "", tracking_query: str = "", action_filter: str = "") -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = [dict(r) for r in conn.execute("SELECT * FROM denetim_kayitlari ORDER BY zaman DESC, id DESC")]
        tq = tr_lower(tracking_query.strip())
        return [
            r for r in rows
            if (not user_filter or user_filter == "Tümü" or r["kullanici_adi"] == user_filter)
            and (not action_filter or action_filter == "Tümü" or r["islem_turu"] == action_filter)
            and (not tq or tq in tr_lower(f"{r['takip_no']} {r['detay']} {r['kullanici_adi']}"))
        ]

    def get_all_users(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(
                "SELECT id, kullanici_adi, ad_soyad, rol, bagli_sube, eposta, telefon, sehir, aktif, olusturma_zamani FROM kullanicilar ORDER BY id ASC"
            )]

    def get_active_couriers(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            return [dict(r) for r in conn.execute("SELECT id, kullanici_adi, ad_soyad, bagli_sube, aktif FROM kullanicilar WHERE rol=? ORDER BY ad_soyad ASC", (ROLE_COURIER,))]

    def create_user(self, actor: Dict[str, Any], username: str, password: str, full_name: str, role: str, branch: str) -> None:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Bu işlem için Yönetici yetkisi gereklidir.")
        uname, fname = username.strip(), full_name.strip()
        if len(uname) < 3 or not fname or len(password.strip()) < 4 or role not in ROLE_LIST:
            raise ValueError("Kullanıcı adı (min 3), ad soyad, şifre (min 4) ve geçerli rol zorunludur.")
        try:
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO kullanicilar (kullanici_adi, sifre_hash, ad_soyad, rol, bagli_sube, aktif, olusturma_zamani) VALUES (?, ?, ?, ?, ?, 1, ?)",
                    (uname, hash_password(password.strip()), fname, role, branch.strip(), now_iso()),
                )
        except sqlite3.IntegrityError:
            raise ValueError(f"'{uname}' kullanıcı adı zaten kayıtlı.")
        self.log_audit(actor, "Kullanıcı Yönetimi", f"Yeni kullanıcı eklendi: {uname} ({fname} - {role})")

    def update_user(self, actor: Dict[str, Any], user_id: int, full_name: str, role: str, branch: str, is_active: int, new_password: str = "") -> None:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Bu işlem için Yönetici yetkisi gereklidir.")
        fname = full_name.strip()
        if not fname or role not in ROLE_LIST or (new_password.strip() and len(new_password.strip()) < 4):
            raise ValueError("Ad soyad, geçerli rol ve (girildiyse min 4 karakter) şifre zorunludur.")
        with self._connect() as conn:
            target = conn.execute("SELECT * FROM kullanicilar WHERE id=?", (user_id,)).fetchone()
            if not target:
                raise ValueError("Güncellenecek kullanıcı bulunamadı.")
            if target["id"] == actor["id"] and (not is_active or role != ROLE_ADMIN):
                raise ValueError("Kendi açık yönetici hesabınızı pasif yapamaz veya rolünü düşüremezsiniz.")
            if target["rol"] == ROLE_ADMIN and (not is_active or role != ROLE_ADMIN):
                if conn.execute("SELECT COUNT(*) FROM kullanicilar WHERE rol=? AND aktif=1", (ROLE_ADMIN,)).fetchone()[0] <= 1:
                    raise ValueError("Sistemdeki son aktif Yönetici hesabı pasif edilemez veya rolü değiştirilemez.")
            if new_password.strip():
                conn.execute("UPDATE kullanicilar SET ad_soyad=?, rol=?, bagli_sube=?, aktif=?, sifre_hash=? WHERE id=?",
                             (fname, role, branch.strip(), is_active, hash_password(new_password.strip()), user_id))
            else:
                conn.execute("UPDATE kullanicilar SET ad_soyad=?, rol=?, bagli_sube=?, aktif=? WHERE id=?",
                             (fname, role, branch.strip(), is_active, user_id))
        self.log_audit(actor, "Kullanıcı Yönetimi", f"Kullanıcı güncellendi: {target['kullanici_adi']} -> {role}, {'Aktif' if is_active else 'Pasif'}{' (şifre yenilendi)' if new_password.strip() else ''}")

    def delete_user(self, actor: Dict[str, Any], user_id: int) -> None:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Bu işlem için Yönetici yetkisi gereklidir.")
        with self._connect() as conn:
            target = conn.execute("SELECT * FROM kullanicilar WHERE id=?", (user_id,)).fetchone()
            if not target:
                raise ValueError("Silinecek kullanıcı bulunamadı.")
            if target["id"] == actor["id"]:
                raise ValueError("Kendi açık oturumunuzun bağlı olduğu kullanıcı hesabını silemezsiniz!")
            if target["rol"] == ROLE_ADMIN and conn.execute("SELECT COUNT(*) FROM kullanicilar WHERE rol=?", (ROLE_ADMIN,)).fetchone()[0] <= 1:
                raise ValueError("Sistemdeki son Yönetici (Admin) hesabı silinemez!")
            conn.execute("DELETE FROM kullanicilar WHERE id=?", (user_id,))
        self.log_audit(actor, "Kullanıcı Yönetimi", f"Kullanıcı silindi: {target['kullanici_adi']} ({target['ad_soyad']} - {target['rol']})")

    def get_all_branches(self, only_active: bool = False) -> List[Dict[str, Any]]:
        q = "SELECT * FROM subeler" + (" WHERE aktif=1" if only_active else "") + " ORDER BY tip DESC, il ASC, sube_adi ASC"
        with self._connect() as conn:
            return [dict(r) for r in conn.execute(q)]

    def save_branch(self, actor: Dict[str, Any], sube_adi: str, tip: str, il: str, ilce: str, adres: str, telefon: str, cikis_saatleri: str, aktif: int = 1, branch_id: Optional[int] = None) -> None:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Şube/aktarma yönetimi için Yönetici yetkisi gereklidir.")
        if not sube_adi.strip() or il not in TURKEY_CITIES or not ilce.strip() or not adres.strip() or not telefon.strip() or tip not in BRANCH_TYPES or not cikis_saatleri.strip():
            raise ValueError("Şube adı, tip, il, ilçe, adres, telefon ve çıkış saatleri zorunludur.")
        vals = (sube_adi.strip(), tip, il, ilce.strip(), adres.strip(), telefon.strip(), cikis_saatleri.strip(), aktif)
        try:
            with self._connect() as conn:
                if branch_id:
                    conn.execute("UPDATE subeler SET sube_adi=?, tip=?, il=?, ilce=?, adres=?, telefon=?, cikis_saatleri=?, aktif=? WHERE id=?", (*vals, branch_id))
                else:
                    conn.execute("INSERT INTO subeler (sube_adi, tip, il, ilce, adres, telefon, cikis_saatleri, aktif, olusturma_zamani) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (*vals, now_iso()))
        except sqlite3.IntegrityError:
            raise ValueError(f"'{sube_adi.strip()}' adında bir şube/aktarma merkezi zaten mevcut.")
        self.log_audit(actor, "Şube İşlemi", f"{tip} {'güncellendi' if branch_id else 'eklendi'}: {sube_adi.strip()} ({il}/{ilce})")

    def delete_branch(self, actor: Dict[str, Any], branch_id: int) -> None:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Şube silme için Yönetici yetkisi gereklidir.")
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM subeler WHERE id=?", (branch_id,)).fetchone()
            if not row:
                raise ValueError("Silinecek şube bulunamadı.")
            b_dict = dict(row)
            conn.execute("DELETE FROM subeler WHERE id=?", (branch_id,))
        self.archive_to_trash(actor, "Şube", f"{b_dict['sube_adi']} ({b_dict['il']}/{b_dict['ilce']})", "", {"branch": b_dict})
        self.log_audit(actor, "Şube İşlemi", f"Şube/aktarma çöp kutusuna taşındı: {b_dict['sube_adi']}")

    def get_all_vehicles(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            vehicles = [dict(r) for r in conn.execute("SELECT * FROM araclar ORDER BY durum ASC, plaka ASC")]
        for v in vehicles:
            used_kg, used_desi, cnt = self.get_vehicle_active_load(v["plaka"])
            v.update({"mevcut_yuk_kg": used_kg, "mevcut_yuk_desi": used_desi, "aktif_kargo_sayisi": cnt})
            v["doluluk_yuzde"] = round(min(100.0, max((used_kg / v["max_agirlik_kg"] * 100.0) if v["max_agirlik_kg"] > 0 else 0.0, (used_desi / v["max_desi"] * 100.0) if v["max_desi"] > 0 else 0.0)), 1)
        return vehicles

    def get_vehicle_by_plate(self, plate: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            r = conn.execute("SELECT * FROM araclar WHERE UPPER(plaka)=UPPER(?)", (plate.strip(),)).fetchone()
            return dict(r) if r else None

    def get_vehicle_active_load(self, plate: str, exclude_kargo_id: Optional[int] = None) -> Tuple[float, float, int]:
        if not plate.strip():
            return 0.0, 0.0, 0
        sql = "SELECT COALESCE(SUM(agirlik), 0) AS kg, COALESCE(SUM(desi), 0) AS ds, COUNT(*) AS cnt FROM kargolar WHERE UPPER(arac_plaka)=UPPER(?) AND durum != 'Teslim Edildi'"
        params: Tuple[Any, ...] = (plate.strip(),)
        if exclude_kargo_id is not None:
            sql += " AND id != ?"
            params = (plate.strip(), exclude_kargo_id)
        with self._connect() as conn:
            row = conn.execute(sql, params).fetchone()
            return round(float(row["kg"]), 2), round(float(row["ds"]), 2), int(row["cnt"])

    def validate_vehicle_assignment(self, plate: str, cargo_kg: float, cargo_desi: float, new_status: str = "Kabul Edildi", exclude_kargo_id: Optional[int] = None) -> None:
        if not plate.strip() or new_status == "Teslim Edildi":
            return
        vehicle = self.get_vehicle_by_plate(plate)
        if not vehicle:
            return
        if vehicle["durum"] == "Bakımda":
            raise ValueError(f"ARAÇ ATAMA ENGELLENDİ!\n\nSeçilen '{vehicle['plaka']}' ({vehicle['arac_tipi']}) plakalı araç şu anda 'Bakımda' durumundadır.")
        cur_kg, cur_desi, cnt = self.get_vehicle_active_load(vehicle["plaka"], exclude_kargo_id=exclude_kargo_id)
        tot_kg, tot_desi = round(cur_kg + cargo_kg, 2), round(cur_desi + cargo_desi, 2)
        if tot_kg > vehicle["max_agirlik_kg"] or tot_desi > vehicle["max_desi"]:
            raise ValueError(
                f"ARAÇ KAPASİTESİ AŞILDI!\n\nAraç: {vehicle['plaka']} ({vehicle['arac_tipi']})\n"
                f"• Mevcut Aktif Yük ({cnt} kargo): {cur_kg} kg / {cur_desi} desi\n• Eklenen: {cargo_kg} kg / {cargo_desi} desi\n"
                f"• Toplam: {tot_kg} kg / {tot_desi} desi | Maks: {vehicle['max_agirlik_kg']} kg / {vehicle['max_desi']} desi"
            )

    def save_vehicle(self, actor: Dict[str, Any], plaka: str, arac_tipi: str, max_kg: float, max_desi: float, bagli_sube: str, durum: str, varsayilan_kurye: str, notlar: str, vehicle_id: Optional[int] = None) -> None:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Araç filosu yönetimi için Yönetici yetkisi gereklidir.")
        p_clean = plaka.strip().upper()
        if len(p_clean) < 5 or arac_tipi not in VEHICLE_TYPES or durum not in VEHICLE_STATUSES or not bagli_sube.strip():
            raise ValueError("Geçerli plaka, araç tipi, bağlı şube ve durum seçiniz.")
        vals = (p_clean, arac_tipi, max_kg, max_desi, bagli_sube.strip(), durum, varsayilan_kurye.strip(), notlar.strip())
        try:
            with self._connect() as conn:
                if vehicle_id:
                    conn.execute("UPDATE araclar SET plaka=?, arac_tipi=?, max_agirlik_kg=?, max_desi=?, bagli_sube=?, durum=?, varsayilan_kurye=?, notlar=? WHERE id=?", (*vals, vehicle_id))
                else:
                    conn.execute("INSERT INTO araclar (plaka, arac_tipi, max_agirlik_kg, max_desi, bagli_sube, durum, varsayilan_kurye, notlar, olusturma_zamani) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (*vals, now_iso()))
        except sqlite3.IntegrityError:
            raise ValueError(f"'{p_clean}' plakalı araç zaten sistemde kayıtlı.")
        self.log_audit(actor, "Araç Filosu İşlemi", f"Araç {'güncellendi' if vehicle_id else 'eklendi'}: {p_clean} ({arac_tipi}, {max_kg}kg/{max_desi}desi, {durum})")

    def delete_vehicle(self, actor: Dict[str, Any], vehicle_id: int) -> None:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Araç silme için Yönetici yetkisi gereklidir.")
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM araclar WHERE id=?", (vehicle_id,)).fetchone()
            if not row:
                raise ValueError("Silinecek araç bulunamadı.")
            v_dict = dict(row)
            conn.execute("DELETE FROM araclar WHERE id=?", (vehicle_id,))
        self.archive_to_trash(actor, "Araç", f"{v_dict['plaka']} ({v_dict['arac_tipi']} - {v_dict['bagli_sube']})", "", {"vehicle": v_dict})
        self.log_audit(actor, "Araç Filosu İşlemi", f"Araç çöp kutusuna taşındı: {v_dict['plaka']}")

    def get_settings(self) -> Dict[str, str]:
        cfg = dict(DEFAULT_SETTINGS)
        with self._connect() as conn:
            for row in conn.execute("SELECT anahtar, deger FROM sistem_ayarlari"):
                cfg[row["anahtar"]] = row["deger"]
        return cfg

    def save_settings(self, actor: Dict[str, Any], updates: Dict[str, str]) -> None:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Sistem ayarları yalnızca Yönetici tarafından değiştirilebilir.")
        if not updates.get("firma_adi", "").strip():
            raise ValueError("Firma adı boş bırakılamaz.")
        cleaned = dict(updates)
        for nk in ("baz_ucret", "kg_desi_birim_ucret", "km_birim_ucret", "kirilabilir_ucret", "soguk_zincir_ucret", "ekspres_ucret", "hassas_ucret", "kapida_odeme_ucret", "km_yakit_maliyet", "kurye_teslim_maliyet", "kdv_orani"):
            if nk in cleaned:
                cleaned[nk] = str(parse_positive_float(str(cleaned[nk]), nk, allow_zero=True))
        with self._connect() as conn:
            for k, v in cleaned.items():
                conn.execute("INSERT OR REPLACE INTO sistem_ayarlari (anahtar, deger) VALUES (?, ?)", (k, str(v).strip()))
        self.log_audit(actor, "Ayarlar Güncellendi", f"Firma: {cleaned.get('firma_adi')} | Baz: {cleaned.get('baz_ucret')} TL | Desi: {cleaned.get('kg_desi_birim_ucret')} TL")

    @staticmethod
    def _sqlite_copy(src_path: str, dst_path: str) -> None:
        s, d = sqlite3.connect(src_path), sqlite3.connect(dst_path)
        try:
            s.backup(d)
        finally:
            d.close(); s.close()

    def backup_database(self, actor: Dict[str, Any], target_path: str) -> None:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Veritabanı yedekleme için Yönetici yetkisi gereklidir.")
        self._sqlite_copy(self.db_path, target_path)
        self.log_audit(actor, "Veritabanı Yedekleme", f"SQLite veritabanı yedeklendi: {os.path.basename(target_path)}")

    def restore_database(self, actor: Dict[str, Any], source_path: str) -> str:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Veritabanı geri yükleme için Yönetici yetkisi gereklidir.")
        if not os.path.exists(source_path):
            raise ValueError("Seçilen yedek dosyası bulunamadı.")
        chk = sqlite3.connect(source_path)
        try:
            tables = {r[0] for r in chk.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {"kargolar", "kullanicilar"}.issubset(tables):
                raise ValueError("Seçilen dosya geçerli bir Karagöz Express SQLite veritabanı yedeği değil.")
        except sqlite3.DatabaseError:
            raise ValueError("Seçilen dosya bozuk veya geçerli bir SQLite dosyası değil.")
        finally:
            chk.close()
        auto_bk = os.path.join(os.path.dirname(self.db_path), f"otomatik_yedek_{datetime.now():%Y%m%d_%H%M%S}.db")
        self.close_all_connections()
        self._sqlite_copy(self.db_path, auto_bk)
        self._sqlite_copy(source_path, self.db_path)
        self.init_database()
        self.bump_version()
        self.log_audit(actor, "Veritabanı Geri Yükleme", f"Geri yüklendi: {os.path.basename(source_path)} (Önceki: {os.path.basename(auto_bk)})")
        return auto_bk

    def get_db_summary(self) -> Dict[str, Any]:
        size_kb = round(os.path.getsize(self.db_path) / 1024.0, 1) if os.path.exists(self.db_path) else 0.0
        with self._connect() as conn:
            counts = {tbl: conn.execute(f"SELECT COUNT(*) FROM {tbl}").fetchone()[0]
                      for tbl in ("kargolar", "hareket_gecmisi", "kullanicilar", "subeler", "araclar", "denetim_kayitlari", "musteri_bildirimleri")}
        return {"path": self.db_path, "size_kb": size_kb, "counts": counts}

    def auto_backup_on_exit(self, keep_days: int = 5) -> str:
        bdir = os.path.join(os.path.dirname(self.db_path), "backups")
        os.makedirs(bdir, exist_ok=True)
        target = os.path.join(bdir, f"kargo_takip_{datetime.now():%Y-%m-%d}.db")
        self._sqlite_copy(self.db_path, target)
        cutoff = (datetime.now() - timedelta(days=keep_days - 1)).strftime("%Y-%m-%d")
        files = sorted(f for f in os.listdir(bdir) if f.startswith("kargo_takip_") and f.endswith(".db"))
        for fn in files:
            dp = fn.replace("kargo_takip_", "").replace(".db", "")
            if len(dp) == 10 and dp < cutoff:
                try:
                    os.remove(os.path.join(bdir, fn))
                except OSError:
                    pass
        rem = sorted(f for f in os.listdir(bdir) if f.startswith("kargo_takip_") and f.endswith(".db"))
        for old_f in rem[:-keep_days]:
            try:
                os.remove(os.path.join(bdir, old_f))
            except OSError:
                pass
        return target

    def get_auto_backups_info(self) -> List[Tuple[str, float]]:
        bdir = os.path.join(os.path.dirname(self.db_path), "backups")
        if not os.path.isdir(bdir):
            return []
        return [(f, round(os.path.getsize(os.path.join(bdir, f)) / 1024.0, 1)) for f in sorted(os.listdir(bdir), reverse=True) if f.endswith(".db")]

    def create_customer_notifications(self, actor: Optional[Dict[str, Any]], kargo_id: int, trigger_status: str, extra_note: str = "") -> None:
        sh = self.get_shipment_by_id(kargo_id)
        if not sh:
            return
        firma = self.get_settings().get("firma_adi", DEFAULT_SETTINGS["firma_adi"])
        tn, alici, tel, sube, il = sh["takip_no"], sh["alici_ad"], sh["alici_tel"], sh["mevcut_sube"], sh["mevcut_il"]
        eta_tr, kurye, pin = format_dt_tr(sh["tahmini_teslimat"]), sh.get("kurye_adi") or "Kurye ekibimiz", sh.get("teslim_kodu") or "----"
        slug = "".join(ch for ch in tr_lower(alici).translate(str.maketrans(" şğüöçı", ".sguoci")) if ch.isalnum() or ch == ".") or "musteri"
        eposta = f"{slug[:24]}@musteri.com.tr"
        msgs = {
            "Kabul Edildi": (f"{firma}: Sayın {alici}, {tn} takip nolu gönderiniz {sube} şubemizden kabul edilmiştir. Tahmini teslimat: {eta_tr}.", f"Kargonuz Kabul Edildi ({tn})"),
            "Çıkış Şubesinden Yola Çıktı": (f"{firma}: {tn} nolu kargonuz {sh['gonderici_il']} şubesinden {sh['arac_plaka'] or 'hat'} aracıyla yola çıkmıştır. ETA: {eta_tr}.", f"Kargonuz Yola Çıktı ({tn})"),
            "Aktarma Merkezinde": (f"{firma}: {tn} nolu gönderiniz {sube} ({il}) aktarma merkezine ulaşmıştır. Tahmini teslimat: {eta_tr}.", f"Aktarma Merkezi Güncellemesi ({tn})"),
            "Varış Şubesinde": (f"{firma}: {tn} nolu gönderiniz {sube} varış şubemize ulaşmıştır. Kısa süre içinde dağıtıma çıkacaktır.", f"Kargonuz Varış Şubesinde ({tn})"),
            "Dağıtıma Çıktı": (f"{firma}: {tn} nolu kargonuz kuryemiz {kurye} ile dağıtıma çıkmıştır. 4 haneli teslim kodunuz: {pin}.", f"Kargonuz Dağıtıma Çıktı - Kod: {pin} ({tn})"),
            "Teslim Edildi": (f"{firma}: {tn} nolu gönderiniz {format_dt_tr(sh.get('teslim_zamani') or now_iso())} tarihinde '{sh.get('teslim_alan_ad') or alici}' adına teslim edilmiştir.", f"Kargonuz Teslim Edildi ({tn})"),
        }
        sms, subj = msgs.get(trigger_status, (f"{firma}: {tn} nolu kargonuz '{sh.get('teslim_edilememe_nedeni') or extra_note or 'Alıcı bulunamadı'}' gerekçesiyle teslim edilememiştir.", f"Teslim Edilemedi ({tn})"))
        body = f"Sayın {alici},\n\n{sms}\n\n• Takip No: {tn}\n• Güzergâh: {sh['gonderici_il']} -> {sh['alici_il']}\n• Konum: {sube} ({il})\n• Durum: {trigger_status}\n• ETA: {eta_tr}\n\n{firma}"
        ts, uname = now_iso(), actor["kullanici_adi"] if actor else "sistem"
        with self._connect() as conn:
            conn.executemany(
                "INSERT INTO musteri_bildirimleri (kargo_id, takip_no, zaman, kanal, alici_ad, alici_iletisim, konu, mesaj, durum_tetikleyici, olusturan_kullanici) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(kargo_id, tn, ts, "SMS", alici, tel, subj, sms, trigger_status, uname), (kargo_id, tn, ts, "E-posta", alici, eposta, subj, body, trigger_status, uname)],
            )

    def get_customer_notifications(self, tracking_query: str = "", channel: str = "Tümü") -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = [dict(r) for r in conn.execute("SELECT * FROM musteri_bildirimleri ORDER BY zaman DESC, id DESC")]
        tq = tr_lower(tracking_query.strip())
        return [r for r in rows if (not channel or channel == "Tümü" or r["kanal"] == channel) and (not tq or tq in tr_lower(f"{r['takip_no']} {r['alici_ad']} {r['mesaj']} {r['durum_tetikleyici']}"))]

    def advance_shipment_simulation(self, actor: Dict[str, Any], kargo_id: int) -> str:
        if actor.get("rol") not in (ROLE_ADMIN, ROLE_STAFF):
            raise PermissionError("Rota simülasyonu yalnızca Yönetici veya Şube Personeli tarafından çalıştırılabilir.")
        sh = self.get_shipment_by_id(kargo_id)
        if not sh:
            raise ValueError("Simüle edilecek kargo bulunamadı.")
        if sh["durum"] == "Teslim Edildi":
            raise ValueError("Bu kargo zaten 'Teslim Edildi' aşamasına ulaşmıştır.")
        stops = self.get_shipment_stops(kargo_id)
        if not stops:
            raise ValueError("Kargo için tanımlı rota durağı bulunamadı.")
        cur_status, now_s = sh["durum"], dt_to_iso(datetime.now())
        plate, courier = sh.get("arac_plaka") or "34 KRG 104", sh.get("kurye_adi") or "Mehmet Kaya"
        cur_idx = next((i for i, s in enumerate(stops) if s["durak_durumu"] == "Mevcut Konum"), 0)
        dest_idx = len(stops) - 1
        if cur_status == "Kabul Edildi":
            next_status, next_idx, dep_s, arr_s = "Çıkış Şubesinden Yola Çıktı", 0, now_s, ""
            note = f"[Simülasyon] {stops[0]['sube_adi']} şubesinden {plate} aracıyla yola çıktı."
        elif cur_status == "Çıkış Şubesinden Yola Çıktı":
            next_idx = min(1, dest_idx)
            next_status = "Aktarma Merkezinde" if next_idx < dest_idx else "Varış Şubesinde"
            dep_s, arr_s = sh.get("kalkis_zamani") or now_s, now_s
            note = f"[Simülasyon] {stops[next_idx]['sube_adi']} ({stops[next_idx]['il']}) noktasına ulaştı."
        elif cur_status == "Aktarma Merkezinde":
            next_idx = min(cur_idx + 1, dest_idx)
            next_status = "Aktarma Merkezinde" if next_idx < dest_idx else "Varış Şubesinde"
            dep_s, arr_s = sh.get("kalkis_zamani") or now_s, now_s
            note = f"[Simülasyon] {stops[next_idx]['sube_adi']} ({stops[next_idx]['il']}) tesisinde işlendi."
        elif cur_status == "Varış Şubesinde":
            next_idx, next_status, dep_s, arr_s = dest_idx, "Dağıtıma Çıktı", now_s, sh.get("varis_zamani") or now_s
            note = f"[Simülasyon] Kurye {courier} ({plate}) ile dağıtıma çıktı."
        else:
            next_idx, next_status, dep_s, arr_s = dest_idx, "Teslim Edildi", sh.get("kalkis_zamani") or now_s, now_s
            note = f"[Simülasyon] Alıcı ({sh['alici_ad']}) tarafından teslim kodu ({sh.get('teslim_kodu') or '0000'}) ile teslim alındı."
        target_stop = stops[next_idx]
        teslim_z = now_s if next_status == "Teslim Edildi" else ""
        teslim_alan = sh["alici_ad"] if next_status == "Teslim Edildi" else (sh.get("teslim_alan_ad") or "")
        with self._connect() as conn:
            conn.execute(
                "UPDATE kargolar SET durum=?, mevcut_il=?, mevcut_sube=?, kalkis_zamani=?, varis_zamani=?, teslim_zamani=?, teslim_alan_ad=?, teslim_edilememe_nedeni='', guncelleme_zamani=? WHERE id=?",
                (next_status, target_stop["il"], target_stop["sube_adi"], dep_s, arr_s, teslim_z, teslim_alan, now_s, kargo_id),
            )
            for idx, st in enumerate(stops):
                if next_status == "Teslim Edildi":
                    st_stat = "Tamamlandı"
                elif next_status == "Çıkış Şubesinden Yola Çıktı":
                    st_stat = "Tamamlandı" if idx == 0 else ("Mevcut Konum" if idx == min(1, dest_idx) else "Bekliyor")
                else:
                    st_stat = "Tamamlandı" if idx < next_idx else ("Mevcut Konum" if idx == next_idx else "Bekliyor")
                if st_stat in ("Tamamlandı", "Mevcut Konum"):
                    conn.execute("UPDATE kargo_duraklari SET durak_durumu=?, gerceklesen_zaman=CASE WHEN gerceklesen_zaman='' THEN ? ELSE gerceklesen_zaman END, arac_plaka=?, kurye_adi=? WHERE id=?", (st_stat, now_s, plate, courier, st["id"]))
                else:
                    conn.execute("UPDATE kargo_duraklari SET durak_durumu=? WHERE id=?", (st_stat, st["id"]))
            conn.execute(
                "INSERT INTO hareket_gecmisi (kargo_id, takip_no, zaman, durum, il, sube, arac_plaka, kurye_adi, kalkis_saati, varis_saati, aciklama) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (kargo_id, sh["takip_no"], now_s, next_status, target_stop["il"], target_stop["sube_adi"], plate, courier, dep_s, arr_s, note),
            )
        self.create_customer_notifications(actor, kargo_id, next_status, note)
        self.log_audit(actor, "Rota Simülasyonu", f"{cur_status} -> {next_status} ({target_stop['sube_adi']})", tracking_no=sh["takip_no"])
        return f"{next_status} — {target_stop['sube_adi']} ({target_stop['il']})"

    def generate_tracking_no(self) -> str:
        year = datetime.now().year
        with self._connect() as conn:
            for _ in range(50):
                code = f"KRG-{year}-{random.randint(100000, 999999)}"
                if not conn.execute("SELECT 1 FROM kargolar WHERE takip_no=?", (code,)).fetchone():
                    return code
        return f"KRG-{year}-{int(datetime.now().timestamp()) % 1000000}"

    def _insert_full_record(self, data: Dict[str, Any], stops: List[Dict[str, Any]], events: List[Tuple]) -> int:
        rec = {
            "kurumsal_musteri_id": None, "indirim_orani": 0.0, "kapida_urun_bedeli": 0.0,
            "iade_kaynak_takip_no": "", "imza_yolu": "", "teslim_foto_yolu": "", **data,
        }
        with self._connect() as conn:
            cur = conn.execute(
                """INSERT INTO kargolar (takip_no, gonderici_ad, gonderici_tel, gonderici_il, gonderici_ilce, gonderici_adres,
                   alici_ad, alici_tel, alici_il, alici_ilce, alici_adres, agirlik, desi, mesafe_km, ozel_etiketler, ozel_not,
                   odeme_turu, ucret, durum, mevcut_il, mevcut_sube, arac_plaka, kurye_adi, kalkis_zamani, varis_zamani,
                   tahmini_teslimat, teslim_zamani, teslim_kodu, teslim_alan_ad, teslim_edilememe_nedeni, kurumsal_musteri_id,
                   indirim_orani, kapida_urun_bedeli, iade_kaynak_takip_no, imza_yolu, teslim_foto_yolu, olusturma_zamani, guncelleme_zamani)
                   VALUES (:takip_no, :gonderici_ad, :gonderici_tel, :gonderici_il, :gonderici_ilce, :gonderici_adres,
                   :alici_ad, :alici_tel, :alici_il, :alici_ilce, :alici_adres, :agirlik, :desi, :mesafe_km, :ozel_etiketler, :ozel_not,
                   :odeme_turu, :ucret, :durum, :mevcut_il, :mevcut_sube, :arac_plaka, :kurye_adi, :kalkis_zamani, :varis_zamani,
                   :tahmini_teslimat, :teslim_zamani, :teslim_kodu, :teslim_alan_ad, :teslim_edilememe_nedeni, :kurumsal_musteri_id,
                   :indirim_orani, :kapida_urun_bedeli, :iade_kaynak_takip_no, :imza_yolu, :teslim_foto_yolu, :olusturma_zamani, :guncelleme_zamani)""",
                rec,
            )
            kargo_id = int(cur.lastrowid)
            conn.executemany(
                "INSERT INTO kargo_duraklari (kargo_id, sira_no, il, sube_adi, durak_tipi, planlanan_zaman, gerceklesen_zaman, durak_durumu, arac_plaka, kurye_adi) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(kargo_id, s["sira_no"], s["il"], s["sube_adi"], s["durak_tipi"], s.get("planlanan_zaman", ""), s.get("gerceklesen_zaman", ""), s.get("durak_durumu", "Bekliyor"), s.get("arac_plaka", ""), s.get("kurye_adi", "")) for s in stops],
            )
            conn.executemany(
                "INSERT INTO hareket_gecmisi (kargo_id, takip_no, zaman, durum, il, sube, arac_plaka, kurye_adi, kalkis_saati, varis_saati, aciklama) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                [(kargo_id, rec["takip_no"], *ev) for ev in events],
            )
            if rec.get("odeme_turu") == "Kapıda Ödeme":
                urun_bed = float(rec.get("kapida_urun_bedeli") or 0.0)
                if urun_bed <= 0:
                    urun_bed = round(float(rec["ucret"]) * 3.5 + 450.0, 2)
                    conn.execute("UPDATE kargolar SET kapida_urun_bedeli=? WHERE id=?", (urun_bed, kargo_id))
                conn.execute(
                    "INSERT OR IGNORE INTO cod_mutabakat (kargo_id, takip_no, gonderici_ad, alici_ad, kurye_adi, sube_adi, urun_bedeli, kargo_ucreti, tahsil_yontemi, durum, guncelleme_zamani) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Belirtilmedi', 'Bekliyor', ?)",
                    (kargo_id, rec["takip_no"], rec["gonderici_ad"], rec["alici_ad"], rec.get("kurye_adi", ""), rec.get("mevcut_sube", ""), urun_bed, float(rec["ucret"]), rec["guncelleme_zamani"]),
                )
            return kargo_id

    def create_shipment(self, actor: Dict[str, Any], data: Dict[str, Any], stops: List[Dict[str, Any]], initial_note: str) -> int:
        if actor.get("rol") not in (ROLE_ADMIN, ROLE_STAFF):
            raise PermissionError("Yeni kargo kaydı için Yönetici veya Şube Personeli yetkisi gereklidir.")
        self.validate_vehicle_assignment(data.get("arac_plaka", ""), float(data["agirlik"]), float(data["desi"]), data["durum"])
        now, pin_code = now_iso(), str(random.randint(1000, 9999))
        full = {**data, "olusturma_zamani": now, "guncelleme_zamani": now, "teslim_zamani": "", "varis_zamani": "", "teslim_kodu": pin_code, "teslim_alan_ad": "", "teslim_edilememe_nedeni": ""}
        ev = (now, data["durum"], data["mevcut_il"], data["mevcut_sube"], data.get("arac_plaka", ""), data.get("kurye_adi", ""), data.get("kalkis_zamani", ""), "", initial_note)
        k_id = self._insert_full_record(full, stops, [ev])
        if data.get("kurumsal_musteri_id"):
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO cari_hareketler (musteri_id, zaman, islem_turu, takip_no, odeme_yontemi, tutar, aciklama, kullanici_adi) VALUES (?, ?, 'Borç (Kargo)', ?, 'Cari Hesap', ?, ?, ?)",
                    (int(data["kurumsal_musteri_id"]), now, data["takip_no"], float(data["ucret"]), f"{data['gonderici_il']} -> {data['alici_il']} (%{float(data.get('indirim_orani') or 0):.0f} indirim)", actor["kullanici_adi"]),
                )
        self.create_customer_notifications(actor, k_id, data["durum"], initial_note)
        self.log_audit(actor, "Kargo Oluşturuldu", f"{data['gonderici_il']} -> {data['alici_il']} | {data['agirlik']}kg/{data['desi']}desi | {format_tl(float(data['ucret']))}", tracking_no=data["takip_no"])
        return k_id

    def update_shipment_operation(self, actor: Dict[str, Any], kargo_id: int, new_status: str, current_city: str, current_branch: str, plate: str, courier: str, departure_iso: str, arrival_iso: str, eta_iso: str, note: str) -> None:
        if actor.get("rol") not in (ROLE_ADMIN, ROLE_STAFF):
            raise PermissionError("Operasyon güncelleme yetkiniz bulunmamaktadır.")
        sh = self.get_shipment_by_id(kargo_id)
        if not sh:
            raise ValueError("Güncellenmek istenen kargo bulunamadı.")
        self.validate_vehicle_assignment(plate, float(sh["agirlik"]), float(sh["desi"]), new_status, exclude_kargo_id=kargo_id)
        now = now_iso()
        teslim_z = (arrival_iso or now) if new_status == "Teslim Edildi" else ""
        with self._connect() as conn:
            conn.execute(
                "UPDATE kargolar SET durum=?, mevcut_il=?, mevcut_sube=?, arac_plaka=?, kurye_adi=?, kalkis_zamani=?, varis_zamani=?, tahmini_teslimat=?, teslim_zamani=?, guncelleme_zamani=? WHERE id=?",
                (new_status, current_city, current_branch, plate, courier, departure_iso, arrival_iso, eta_iso, teslim_z, now, kargo_id),
            )
            self._sync_stops(conn, kargo_id, new_status, current_city, current_branch, plate, courier, arrival_iso or departure_iso or now)
            conn.execute(
                "INSERT INTO hareket_gecmisi (kargo_id, takip_no, zaman, durum, il, sube, arac_plaka, kurye_adi, kalkis_saati, varis_saati, aciklama) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (kargo_id, sh["takip_no"], now, new_status, current_city, current_branch, plate, courier, departure_iso, arrival_iso, note.strip() or f"Operasyon güncellendi: {new_status} ({current_branch})"),
            )
        self.create_customer_notifications(actor, kargo_id, new_status, note)
        self.log_audit(actor, "Operasyon Güncellendi", f"Durum: {new_status} | Şube: {current_branch} | Araç: {plate or '-'} | Kurye: {courier or '-'}", tracking_no=sh["takip_no"])

    def store_delivery_photo(self, tracking_no: str, source_path: str) -> str:
        """İsteğe bağlı teslimat fotoğrafını proje içi deliveries klasörüne PNG olarak kopyalar."""
        if not source_path or not os.path.exists(source_path):
            return ""
        dest = os.path.join(self.get_deliveries_dir(), f"foto_{tracking_no}_{int(datetime.now().timestamp())}.png")
        try:
            from PIL import Image
            with Image.open(source_path) as im:
                im.convert("RGB").save(dest, format="PNG")
        except Exception:
            shutil.copy2(source_path, dest)
        return dest

    def courier_complete_delivery(
        self, actor: Dict[str, Any], kargo_id: int, delivered: bool,
        receiver_name: str = "", delivery_code: str = "", fail_reason: str = "", note: str = "",
        cod_method: str = "Nakit", signature_path: str = "", delivery_photo_path: str = "",
    ) -> None:
        if actor.get("rol") != ROLE_COURIER:
            raise PermissionError("Bu işlem yalnızca Kurye rolündeki kullanıcılar içindir.")
        sh = self.get_shipment_by_id(kargo_id)
        if not sh:
            raise ValueError("Kargo bulunamadı.")
        if tr_lower(sh.get("kurye_adi")) != tr_lower(actor["ad_soyad"]):
            raise PermissionError("Bu kargo sizin zimmetinizde değildir.")
        now = now_iso()
        if delivered:
            r_name, code_in = receiver_name.strip(), delivery_code.strip()
            if not r_name:
                raise ValueError("Teslim alan kişinin Ad Soyad bilgisini giriniz.")
            if not code_in:
                raise ValueError("Alıcı tarafından verilen 4 haneli teslim kodunu giriniz.")
            expected = (sh.get("teslim_kodu") or "").strip()
            if expected and code_in != expected:
                raise ValueError(f"Teslim kodu eşleşmiyor! Girilen: '{code_in}' (Alıcıdaki 4 haneli kodu kontrol ediniz).")
            stored_photo = self.store_delivery_photo(sh["takip_no"], delivery_photo_path) if delivery_photo_path and not os.path.abspath(delivery_photo_path).startswith(os.path.abspath(self.get_deliveries_dir())) else delivery_photo_path
            new_status = "Teslim Edildi"
            extras = []
            if sh.get("odeme_turu") == "Kapıda Ödeme":
                extras.append(f"Kapıda ödeme ({cod_method}) tahsil edildi")
            if signature_path:
                extras.append("Dijital imza alındı")
            if stored_photo:
                extras.append("Teslimat fotoğrafı eklendi")
            extra_txt = (" • " + ", ".join(extras) + ".") if extras else ""
            desc = f"Kurye {actor['ad_soyad']} tarafından '{r_name}' adına PIN ({code_in}) ile teslim edildi.{extra_txt}" + (f" Not: {note.strip()}" if note.strip() else "")
            with self._connect() as conn:
                conn.execute(
                    "UPDATE kargolar SET durum=?, varis_zamani=?, teslim_zamani=?, teslim_alan_ad=?, teslim_edilememe_nedeni='', imza_yolu=CASE WHEN ?!='' THEN ? ELSE imza_yolu END, teslim_foto_yolu=CASE WHEN ?!='' THEN ? ELSE teslim_foto_yolu END, guncelleme_zamani=? WHERE id=?",
                    (new_status, now, now, r_name, signature_path, signature_path, stored_photo, stored_photo, now, kargo_id),
                )
                self._sync_stops(conn, kargo_id, new_status, sh["alici_il"], sh["mevcut_sube"], sh["arac_plaka"], actor["ad_soyad"], now)
                conn.execute(
                    "INSERT INTO hareket_gecmisi (kargo_id, takip_no, zaman, durum, il, sube, arac_plaka, kurye_adi, kalkis_saati, varis_saati, aciklama) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (kargo_id, sh["takip_no"], now, new_status, sh["mevcut_il"], sh["mevcut_sube"], sh["arac_plaka"], actor["ad_soyad"], sh["kalkis_zamani"], now, desc),
                )
                if sh.get("odeme_turu") == "Kapıda Ödeme":
                    m_clean = cod_method if cod_method in ("Nakit", "Kart") else "Nakit"
                    conn.execute("UPDATE cod_mutabakat SET durum='Kuryede', tahsil_yontemi=?, kurye_adi=?, kurye_tahsil_zamani=?, guncelleme_zamani=? WHERE kargo_id=? AND durum='Bekliyor'", (m_clean, actor["ad_soyad"], now, now, kargo_id))
            self.create_customer_notifications(actor, kargo_id, new_status, note)
            self.log_audit(actor, "Kurye Teslimatı (Teslim Edildi)", f"Teslim Alan: {r_name} | Kod: {code_in}{extra_txt}", tracking_no=sh["takip_no"])
        else:
            reason = fail_reason.strip()
            if not reason:
                raise ValueError("Lütfen teslim edilememe gerekçesini seçiniz.")
            desc = f"Teslim edilemedi. Gerekçe: {reason}." + (f" Not: {note.strip()}" if note.strip() else "")
            with self._connect() as conn:
                conn.execute("UPDATE kargolar SET durum='Teslim Edilemedi', varis_zamani=?, teslim_zamani='', teslim_edilememe_nedeni=?, guncelleme_zamani=? WHERE id=?", (now, reason, now, kargo_id))
                self._sync_stops(conn, kargo_id, "Teslim Edilemedi", sh["mevcut_il"], sh["mevcut_sube"], sh["arac_plaka"], actor["ad_soyad"], now)
                conn.execute(
                    "INSERT INTO hareket_gecmisi (kargo_id, takip_no, zaman, durum, il, sube, arac_plaka, kurye_adi, kalkis_saati, varis_saati, aciklama) VALUES (?, ?, ?, 'Teslim Edilemedi', ?, ?, ?, ?, ?, ?, ?)",
                    (kargo_id, sh["takip_no"], now, sh["mevcut_il"], sh["mevcut_sube"], sh["arac_plaka"], actor["ad_soyad"], sh["kalkis_zamani"], now, desc),
                )
            self.create_customer_notifications(actor, kargo_id, "Teslim Edilemedi", reason)
            self.log_audit(actor, "Kurye Teslimatı (Teslim Edilemedi)", f"Gerekçe: {reason} {note.strip()}".strip(), tracking_no=sh["takip_no"])

    @staticmethod
    def _sync_stops(conn: sqlite3.Connection, kargo_id: int, new_status: str, current_city: str, current_branch: str, plate: str, courier: str, event_time: str) -> None:
        stops = conn.execute("SELECT id, il, sube_adi FROM kargo_duraklari WHERE kargo_id=? ORDER BY sira_no ASC", (kargo_id,)).fetchall()
        if not stops:
            return
        m_idx = next((i for i, s in enumerate(stops) if tr_lower(s["sube_adi"]) == tr_lower(current_branch)), -1)
        if m_idx == -1:
            m_idx = next((i for i, s in enumerate(stops) if tr_lower(s["il"]) == tr_lower(current_city)), 0)
        if new_status in ("Teslim Edildi", "Dağıtıma Çıktı", "Teslim Edilemedi", "Varış Şubesinde"):
            m_idx = len(stops) - 1
        for idx, st in enumerate(stops):
            st_stat = "Tamamlandı" if (new_status == "Teslim Edildi" or idx < m_idx) else ("Mevcut Konum" if idx == m_idx else "Bekliyor")
            if idx == m_idx:
                conn.execute("UPDATE kargo_duraklari SET durak_durumu=?, gerceklesen_zaman=?, arac_plaka=?, kurye_adi=? WHERE id=?", (st_stat, event_time, plate, courier, st["id"]))
            elif idx < m_idx:
                conn.execute("UPDATE kargo_duraklari SET durak_durumu=?, gerceklesen_zaman=CASE WHEN gerceklesen_zaman='' THEN planlanan_zaman ELSE gerceklesen_zaman END WHERE id=?", (st_stat, st["id"]))
            else:
                conn.execute("UPDATE kargo_duraklari SET durak_durumu=? WHERE id=?", (st_stat, st["id"]))

    def delete_shipment(self, actor: Dict[str, Any], kargo_id: int) -> None:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Kayıt silme işlemi yalnızca Yönetici yetkisine sahip kullanıcılar tarafından yapılabilir.")
        sh = self.get_shipment_by_id(kargo_id)
        if not sh:
            raise ValueError("Silinecek kargo bulunamadı.")
        stops = self.get_shipment_stops(kargo_id)
        history = self.get_shipment_history(kargo_id)
        with self._connect() as conn:
            cod_row = conn.execute("SELECT * FROM cod_mutabakat WHERE kargo_id=?", (kargo_id,)).fetchone()
            cod_dict = dict(cod_row) if cod_row else None
            conn.execute("DELETE FROM kargolar WHERE id=?", (kargo_id,))
        self.archive_to_trash(
            actor, "Kargo",
            f"{sh['takip_no']} | {sh['gonderici_il']} -> {sh['alici_il']} ({sh['alici_ad']} • {sh['durum']})",
            sh["takip_no"], {"shipment": sh, "stops": stops, "history": history, "cod": cod_dict},
        )
        self.log_audit(actor, "Kargo Silindi", f"Kargo çöp kutusuna taşındı ({sh['gonderici_il']} -> {sh['alici_il']})", tracking_no=sh["takip_no"])

    def archive_to_trash(self, actor: Optional[Dict[str, Any]], kayit_turu: str, baslik: str, takip_no: str, payload: Dict[str, Any]) -> int:
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT INTO cop_kutusu (kayit_turu, kayit_baslik, takip_no, json_veri, silen_kullanici, silme_zamani) VALUES (?, ?, ?, ?, ?, ?)",
                (kayit_turu, baslik, takip_no, json.dumps(payload, ensure_ascii=False), actor["kullanici_adi"] if actor else "sistem", now_iso()),
            )
            return int(cur.lastrowid)

    def get_trash_items(self, type_filter: str = "Tümü") -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = [dict(r) for r in conn.execute("SELECT * FROM cop_kutusu ORDER BY silme_zamani DESC, id DESC")]
        return [r for r in rows if type_filter in ("", "Tümü") or r["kayit_turu"] == type_filter]

    def restore_trash_item(self, actor: Dict[str, Any], trash_id: int) -> str:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Çöp kutusundan geri yükleme yalnızca Yönetici yetkisiyle yapılabilir.")
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM cop_kutusu WHERE id=?", (trash_id,)).fetchone()
            if not row:
                raise ValueError("Geri yüklenecek çöp kutusu kaydı bulunamadı.")
            payload = json.loads(row["json_veri"])
            ktype, baslik = row["kayit_turu"], row["kayit_baslik"]

        if ktype == "Kargo":
            sh = dict(payload["shipment"])
            sh.pop("id", None)
            if self.get_shipment_by_tracking(sh["takip_no"]):
                sh["takip_no"] = self.generate_tracking_no()
            if sh.get("kurumsal_musteri_id"):
                with self._connect() as conn:
                    if not conn.execute("SELECT 1 FROM kurumsal_musteriler WHERE id=?", (sh["kurumsal_musteri_id"],)).fetchone():
                        sh["kurumsal_musteri_id"] = None
            events = [
                (h["zaman"], h["durum"], h["il"], h["sube"], h.get("arac_plaka", ""), h.get("kurye_adi", ""),
                 h.get("kalkis_saati", ""), h.get("varis_saati", ""), h.get("aciklama", ""))
                for h in payload.get("history", [])
            ]
            k_id = self._insert_full_record(sh, payload.get("stops", []), events)
            if payload.get("cod"):
                cd = payload["cod"]
                with self._connect() as conn:
                    conn.execute(
                        "UPDATE cod_mutabakat SET urun_bedeli=?, tahsil_yontemi=?, durum=?, kurye_tahsil_zamani=?, sube_teslim_zamani=?, gonderici_aktarim_zamani=?, referans_not=? WHERE kargo_id=?",
                        (cd.get("urun_bedeli", 0), cd.get("tahsil_yontemi", "Belirtilmedi"), cd.get("durum", "Bekliyor"),
                         cd.get("kurye_tahsil_zamani", ""), cd.get("sube_teslim_zamani", ""), cd.get("gonderici_aktarim_zamani", ""), cd.get("referans_not", ""), k_id),
                    )
            restored_label = f"Kargo ({sh['takip_no']})"
        elif ktype == "Şube":
            b = payload["branch"]
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO subeler (sube_adi, tip, il, ilce, adres, telefon, cikis_saatleri, aktif, olusturma_zamani) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (b["sube_adi"], b["tip"], b["il"], b["ilce"], b["adres"], b["telefon"], b["cikis_saatleri"], b.get("aktif", 1), b.get("olusturma_zamani", now_iso())),
                )
            restored_label = f"Şube ({b['sube_adi']})"
        elif ktype == "Araç":
            v = payload["vehicle"]
            with self._connect() as conn:
                conn.execute(
                    "INSERT INTO araclar (plaka, arac_tipi, max_agirlik_kg, max_desi, bagli_sube, durum, varsayilan_kurye, notlar, olusturma_zamani) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (v["plaka"], v["arac_tipi"], v["max_agirlik_kg"], v["max_desi"], v["bagli_sube"], v["durum"], v.get("varsayilan_kurye", ""), v.get("notlar", ""), v.get("olusturma_zamani", now_iso())),
                )
            restored_label = f"Araç ({v['plaka']})"
        elif ktype == "Kurumsal Müşteri":
            c = payload["customer"]
            with self._connect() as conn:
                cur = conn.execute(
                    "INSERT INTO kurumsal_musteriler (firma_adi, vergi_no, yetkili_ad, telefon, eposta, il, ilce, adres, indirim_orani, kredi_limiti, notlar, aktif, olusturma_zamani) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (c["firma_adi"], c.get("vergi_no", ""), c["yetkili_ad"], c["telefon"], c.get("eposta", ""), c["il"], c.get("ilce", ""), c["adres"], c.get("indirim_orani", 0), c.get("kredi_limiti", 50000), c.get("notlar", ""), c.get("aktif", 1), c.get("olusturma_zamani", now_iso())),
                )
                new_cid = int(cur.lastrowid)
                for h in payload.get("ledger", []):
                    conn.execute(
                        "INSERT INTO cari_hareketler (musteri_id, zaman, islem_turu, takip_no, odeme_yontemi, tutar, aciklama, kullanici_adi) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                        (new_cid, h["zaman"], h["islem_turu"], h.get("takip_no", ""), h.get("odeme_yontemi", "Cari Hesap"), h["tutar"], h.get("aciklama", ""), h.get("kullanici_adi", "sistem")),
                    )
            restored_label = f"Kurumsal Müşteri ({c['firma_adi']})"
        else:
            raise ValueError(f"Desteklenmeyen kayıt türü: {ktype}")

        with self._connect() as conn:
            conn.execute("DELETE FROM cop_kutusu WHERE id=?", (trash_id,))
        self.log_audit(actor, "Çöp Kutusundan Geri Yüklendi", f"Geri yüklendi: {restored_label} ({baslik})", tracking_no=row["takip_no"])
        return restored_label

    def purge_trash_item(self, actor: Dict[str, Any], trash_id: int) -> None:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Kalıcı silme işlemi yalnızca Yönetici yetkisiyle yapılabilir.")
        with self._connect() as conn:
            row = conn.execute("SELECT kayit_turu, kayit_baslik FROM cop_kutusu WHERE id=?", (trash_id,)).fetchone()
            if not row:
                raise ValueError("Kayıt bulunamadı.")
            conn.execute("DELETE FROM cop_kutusu WHERE id=?", (trash_id,))
        self.log_audit(actor, "Çöp Kutusu Kalıcı Silme", f"Kalıcı silindi: [{row['kayit_turu']}] {row['kayit_baslik']}")

    def empty_trash(self, actor: Dict[str, Any]) -> int:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Çöp kutusunu boşaltma yalnızca Yönetici yetkisiyle yapılabilir.")
        with self._connect() as conn:
            cnt = conn.execute("SELECT COUNT(*) FROM cop_kutusu").fetchone()[0]
            conn.execute("DELETE FROM cop_kutusu")
        self.log_audit(actor, "Çöp Kutusu Kalıcı Silme", f"Çöp kutusu tamamen boşaltıldı ({cnt} kayıt).")
        return int(cnt)

    def get_all_shipments(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM kargolar ORDER BY guncelleme_zamani DESC, id DESC")]

    def get_courier_shipments(self, courier_name: str, only_active: bool = False) -> List[Dict[str, Any]]:
        cn = tr_lower(courier_name)
        return [s for s in self.get_all_shipments() if tr_lower(s.get("kurye_adi")) == cn and (not only_active or s["durum"] != "Teslim Edildi")]

    def get_tracking_bundle_cached(self, tracking_no: str, force_refresh: bool = False) -> Optional[Dict[str, Any]]:
        """
        Takip numarası için (shipment, stops, history) paketini 60 sn TTL'li bellek içi RAM önbelleğinden
        veya UNIQUE INDEX (uidx_kargolar_takip_upper) kullanarak tek SQLite bağlantısında saliseler içinde döndürür.
        """
        tn = (tracking_no or "").strip().upper()
        if not tn:
            return None
        ver = self._data_version
        if not force_refresh:
            cached = self._tracking_cache.get(tn, expected_version=ver)
            if cached is not None:
                return {
                    "shipment": dict(cached["shipment"]),
                    "stops": list(cached["stops"]),
                    "history": list(cached["history"]),
                    "source": "ram_cache",
                    "data_version": ver,
                }
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM kargolar WHERE UPPER(takip_no)=UPPER(?)", (tn,)).fetchone()
            if not row:
                return None
            sh = dict(row)
            kid = sh["id"]
            stops = [dict(r) for r in conn.execute("SELECT * FROM kargo_duraklari WHERE kargo_id=? ORDER BY sira_no ASC", (kid,))]
            history = [dict(r) for r in conn.execute("SELECT * FROM hareket_gecmisi WHERE kargo_id=? ORDER BY zaman ASC, id ASC", (kid,))]
        payload = {"shipment": sh, "stops": stops, "history": history}
        self._tracking_cache.set(tn, payload, version=self._data_version)
        return {
            "shipment": dict(sh),
            "stops": list(stops),
            "history": list(history),
            "source": "sqlite_index",
            "data_version": self._data_version,
        }

    def prefetch_tracking(self, tracking_no: str) -> bool:
        """Kullanıcı takip numarasını yazarken/yapıştırırken sorguyu arka planda RAM önbelleğine ön yükler."""
        tn = (tracking_no or "").strip().upper()
        if len(tn) < 6:
            return False
        if self._tracking_cache.get(tn, expected_version=self._data_version) is not None:
            return True
        return self.get_tracking_bundle_cached(tn) is not None

    def invalidate_tracking_cache(self, tracking_no: Optional[str] = None) -> None:
        self._tracking_cache.invalidate(tracking_no)

    def get_cache_stats(self) -> Dict[str, Any]:
        return self._tracking_cache.stats()

    def get_shipment_by_tracking(self, tn: str) -> Optional[Dict[str, Any]]:
        key = (tn or "").strip().upper()
        if not key:
            return None
        cached = self._tracking_cache.get(key, expected_version=self._data_version)
        if cached is not None:
            return dict(cached["shipment"])
        with self._connect() as conn:
            r = conn.execute("SELECT * FROM kargolar WHERE UPPER(takip_no)=UPPER(?)", (key,)).fetchone()
            return dict(r) if r else None

    def get_shipment_by_id(self, kargo_id: int) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            r = conn.execute("SELECT * FROM kargolar WHERE id=?", (kargo_id,)).fetchone()
            return dict(r) if r else None

    def get_shipment_stops(self, kargo_id: int) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM kargo_duraklari WHERE kargo_id=? ORDER BY sira_no ASC", (kargo_id,))]

    def get_shipment_history(self, kargo_id: int) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM hareket_gecmisi WHERE kargo_id=? ORDER BY zaman ASC, id ASC", (kargo_id,))]

    def get_all_history(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM hareket_gecmisi ORDER BY zaman DESC, id DESC")]

    def get_kpi_targets(self, hedef_tipi: str = "") -> List[Dict[str, Any]]:
        q = "SELECT * FROM kpi_hedefleri" + (" WHERE hedef_tipi=?" if hedef_tipi else "") + " ORDER BY hedef_tipi ASC, hedef_adi ASC"
        with self._connect() as conn:
            return [dict(r) for r in (conn.execute(q, (hedef_tipi,)) if hedef_tipi else conn.execute(q))]

    def save_kpi_target(
        self,
        actor: Dict[str, Any],
        hedef_tipi: str,
        hedef_adi: str,
        sla_hedef_yuzde: float,
        aylik_ciro_hedef: float,
        hareketsiz_esik_saat: int = 24,
    ) -> None:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("KPI hedefleri yalnızca Yönetici tarafından tanımlanabilir.")
        if hedef_tipi not in ("Şube", "Kurye") or not hedef_adi.strip():
            raise ValueError("Geçerli hedef tipi (Şube / Kurye) ve hedef adı seçiniz.")
        sla = float(sla_hedef_yuzde)
        ciro = float(aylik_ciro_hedef)
        esik = max(6, min(168, int(hareketsiz_esik_saat)))
        if not (10.0 <= sla <= 100.0) or ciro < 0:
            raise ValueError("SLA hedefi %10-%100 arasında, ciro hedefi 0 veya pozitif olmalıdır.")
        with self._connect() as conn:
            conn.execute(
                """INSERT INTO kpi_hedefleri (hedef_tipi, hedef_adi, sla_hedef_yuzde, aylik_ciro_hedef, hareketsiz_esik_saat, guncelleme_zamani)
                   VALUES (?, ?, ?, ?, ?, ?)
                   ON CONFLICT(hedef_tipi, hedef_adi) DO UPDATE SET
                     sla_hedef_yuzde=excluded.sla_hedef_yuzde,
                     aylik_ciro_hedef=excluded.aylik_ciro_hedef,
                     hareketsiz_esik_saat=excluded.hareketsiz_esik_saat,
                     guncelleme_zamani=excluded.guncelleme_zamani""",
                (hedef_tipi, hedef_adi.strip(), round(sla, 1), round(ciro, 2), esik, now_iso()),
            )
        self.log_audit(actor, "KPI Hedef Güncellendi", f"{hedef_tipi}: {hedef_adi.strip()} | SLA Hedef: %{sla:.1f} | Ciro: {format_tl(ciro)} | Hareketsiz Eşik: {esik}s")

    def delete_kpi_target(self, actor: Dict[str, Any], target_id: int) -> None:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("KPI hedef silme yetkisi yalnızca Yöneticidedir.")
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM kpi_hedefleri WHERE id=?", (target_id,)).fetchone()
            if not row:
                raise ValueError("Silinecek hedef bulunamadı.")
            conn.execute("DELETE FROM kpi_hedefleri WHERE id=?", (target_id,))
        self.log_audit(actor, "KPI Hedef Güncellendi", f"Hedef silindi: {row['hedef_tipi']} - {row['hedef_adi']}")

    @staticmethod
    def _parse_date_only(text: str, label: str) -> str:
        s = (text or "").strip()
        if not s:
            return ""
        for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y"):
            try:
                return datetime.strptime(s[:10], fmt).strftime("%Y-%m-%d")
            except ValueError:
                continue
        raise ValueError(f"{label} tarih formatı geçersiz ('{s}'). Örnek: 25.12.2026")

    def update_vehicle_maintenance(
        self, actor: Dict[str, Any], vehicle_id: int, muayene: str, sigorta: str, bakim: str
    ) -> None:
        if actor.get("rol") not in (ROLE_ADMIN, ROLE_STAFF):
            raise PermissionError("Araç bakım/muayene tarihleri için Yönetici veya Şube Personeli yetkisi gereklidir.")
        m_iso = self._parse_date_only(muayene, "Muayene Tarihi")
        s_iso = self._parse_date_only(sigorta, "Sigorta Bitiş Tarihi")
        b_iso = self._parse_date_only(bakim, "Sonraki Bakım Tarihi")
        with self._connect() as conn:
            v = conn.execute("SELECT plaka FROM araclar WHERE id=?", (vehicle_id,)).fetchone()
            if not v:
                raise ValueError("Araç bulunamadı.")
            conn.execute(
                "UPDATE araclar SET muayene_tarihi=?, sigorta_bitis=?, sonraki_bakim_tarihi=? WHERE id=?",
                (m_iso, s_iso, b_iso, vehicle_id),
            )
        self.log_audit(actor, "Araç Bakım / Muayene Planı", f"{v['plaka']} | Muayene: {m_iso or '-'} | Sigorta: {s_iso or '-'} | Bakım: {b_iso or '-'}")

    def get_upcoming_vehicle_reminders(self, within_days: int = 30) -> List[Dict[str, Any]]:
        today = datetime.now().date()
        reminders: List[Dict[str, Any]] = []
        with self._connect() as conn:
            rows = [dict(r) for r in conn.execute("SELECT id, plaka, arac_tipi, bagli_sube, durum, muayene_tarihi, sigorta_bitis, sonraki_bakim_tarihi FROM araclar")]
        for v in rows:
            for col, label in [
                ("muayene_tarihi", "TÜVTÜRK Muayene"),
                ("sigorta_bitis", "Trafik/Kasko Sigorta"),
                ("sonraki_bakim_tarihi", "Periyodik Bakım"),
            ]:
                val = (v.get(col) or "").strip()
                if not val:
                    continue
                try:
                    dt = datetime.strptime(val[:10], "%Y-%m-%d").date()
                except ValueError:
                    continue
                diff = (dt - today).days
                if diff <= within_days:
                    reminders.append({
                        "vehicle_id": v["id"],
                        "plaka": v["plaka"],
                        "arac_tipi": v["arac_tipi"],
                        "bagli_sube": v["bagli_sube"],
                        "tur": label,
                        "tarih_iso": val[:10],
                        "tarih_tr": dt.strftime("%d.%m.%Y"),
                        "kalan_gun": diff,
                        "seviye": "Kritik" if diff <= 7 else "Uyarı",
                    })
        reminders.sort(key=lambda x: (x["kalan_gun"], x["plaka"]))
        return reminders

    def get_recent_history(self, limit: int = 8) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM hareket_gecmisi ORDER BY zaman DESC, id DESC LIMIT ?", (max(1, int(limit)),))]

    def get_all_stops(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            return [dict(r) for r in conn.execute("SELECT d.*, k.takip_no FROM kargo_duraklari d JOIN kargolar k ON k.id=d.kargo_id ORDER BY k.takip_no, d.sira_no")]

    def get_dashboard_stats(self) -> Dict[str, Any]:
        shipments = self.get_all_shipments()
        today = datetime.now().strftime("%Y-%m-%d")
        delayed_list = [s for s in shipments if is_shipment_delayed(s)]
        status_counts = {st: 0 for st in STATUS_LIST}
        city_counts: Dict[str, int] = {}
        for s in shipments:
            status_counts[s["durum"]] = status_counts.get(s["durum"], 0) + 1
            for c in (s["gonderici_il"], s["alici_il"]):
                city_counts[c] = city_counts.get(c, 0) + 1
        return {
            "total": len(shipments),
            "in_transit": sum(1 for s in shipments if s["durum"] in IN_TRANSIT_STATUSES),
            "out_for_delivery": sum(1 for s in shipments if s["durum"] == "Dağıtıma Çıktı"),
            "delivered_today": sum(1 for s in shipments if s["durum"] == "Teslim Edildi" and (s.get("teslim_zamani") or "").startswith(today)),
            "delayed_count": len(delayed_list), "delayed_list": delayed_list,
            "total_revenue": round(sum(float(s["ucret"]) for s in shipments), 2),
            "status_counts": status_counts, "top_cities": sorted(city_counts.items(), key=lambda x: (-x[1], x[0]))[:8],
        }

    def _insert_seeded_shipment(self, now: datetime, cfg: Dict[str, str], spec: Tuple, actor: Optional[Dict[str, Any]] = None) -> int:
        tn, g, a, kg, desi, tags, note, pay, plate, courier, dep_h, eta_h, stage, pin = spec
        dep_dt, eta_dt = now + timedelta(hours=dep_h), now + timedelta(hours=eta_h)
        cr_dt = dep_dt - timedelta(hours=2)
        fee = calculate_fee(g[2], a[2], kg, desi, pay, "Kırılabilir" in tags, "Soğuk Zincir" in tags, "Ekspres" in tags, "Hassas" in tags, cfg)
        stops = build_route_stops(g[2], g[3], a[2], a[3], dt_to_iso(dep_dt), dt_to_iso(eta_dt), plate, courier)
        orig, dest, hubs = stops[0], stops[-1], stops[1:-1]
        orig["gerceklesen_zaman"] = dt_to_iso(cr_dt)
        events: List[Tuple] = [(dt_to_iso(cr_dt), "Kabul Edildi", orig["il"], orig["sube_adi"], plate, courier, dt_to_iso(dep_dt), "", f"Gönderi kabul edildi ({plate} / {courier}).")]
        status, cur_il, cur_sube, varis_iso, teslim_iso, teslim_alan, fail_reason = "Kabul Edildi", orig["il"], orig["sube_adi"], "", "", "", ""
        if stage != "accepted":
            orig["durak_durumu"] = "Tamamlandı"
            events.append((dt_to_iso(dep_dt), "Çıkış Şubesinden Yola Çıktı", orig["il"], orig["sube_adi"], plate, courier, dt_to_iso(dep_dt), "", f"Hat aracı ({plate}) ile sevk edildi."))
        if stage == "departed":
            tgt = hubs[0] if hubs else orig
            tgt.update({"durak_durumu": "Mevcut Konum", "arac_plaka": plate, "kurye_adi": courier})
            status, cur_il, cur_sube = "Çıkış Şubesinden Yola Çıktı", tgt["il"], tgt["sube_adi"]
        elif stage in ("hub_mid", "hub_delayed"):
            ti = min(len(hubs) - 1, max(0, len(hubs) // 2))
            for hi in range(ti + 1):
                evt = min(now - timedelta(hours=1), dep_dt + timedelta(hours=4 * (hi + 1)))
                hubs[hi].update({"gerceklesen_zaman": dt_to_iso(evt), "arac_plaka": plate, "kurye_adi": courier, "durak_durumu": "Mevcut Konum" if hi == ti else "Tamamlandı"})
                events.append((dt_to_iso(evt), "Aktarma Merkezinde", hubs[hi]["il"], hubs[hi]["sube_adi"], plate, courier, dt_to_iso(dep_dt), dt_to_iso(evt), f"{hubs[hi]['sube_adi']} tesisinde {'ayrıştırma sürüyor' if stage == 'hub_mid' else 'aktarma gecikmesi yaşanıyor'}."))
            status, cur_il, cur_sube, varis_iso = "Aktarma Merkezinde", hubs[ti]["il"], hubs[ti]["sube_adi"], hubs[ti]["gerceklesen_zaman"]
        elif stage in ("arrived_dest", "out_for_delivery", "delivered_today", "failed_delayed", "failed_ontime"):
            step = max(3, int(abs(dep_h) / max(3, len(hubs) + 2)))
            t_cur = dep_dt + timedelta(hours=step)
            for hst in hubs:
                hst.update({"durak_durumu": "Tamamlandı", "gerceklesen_zaman": dt_to_iso(t_cur), "arac_plaka": plate, "kurye_adi": courier})
                events.append((dt_to_iso(t_cur), "Aktarma Merkezinde", hst["il"], hst["sube_adi"], plate, courier, dt_to_iso(dep_dt), dt_to_iso(t_cur), f"{hst['sube_adi']} aktarmasından geçti."))
                t_cur += timedelta(hours=step)
            arr_t = now - timedelta(hours=1 if stage == "arrived_dest" else 4)
            dest.update({"durak_durumu": "Mevcut Konum", "gerceklesen_zaman": dt_to_iso(arr_t), "arac_plaka": plate, "kurye_adi": courier})
            events.append((dt_to_iso(arr_t), "Varış Şubesinde", dest["il"], dest["sube_adi"], plate, courier, dt_to_iso(dep_dt), dt_to_iso(arr_t), "Varış şubesine ulaştı."))
            status, cur_il, cur_sube, varis_iso = "Varış Şubesinde", dest["il"], dest["sube_adi"], dt_to_iso(arr_t)
            if stage != "arrived_dest":
                out_t = now - timedelta(hours=2)
                events.append((dt_to_iso(out_t), "Dağıtıma Çıktı", dest["il"], dest["sube_adi"], plate, courier, dt_to_iso(out_t), "", f"Kurye {courier} ({plate}) ile dağıtıma çıktı."))
                status = "Dağıtıma Çıktı"
                if stage == "delivered_today":
                    del_t = now - timedelta(minutes=45)
                    dest.update({"durak_durumu": "Tamamlandı", "gerceklesen_zaman": dt_to_iso(del_t)})
                    events.append((dt_to_iso(del_t), "Teslim Edildi", dest["il"], dest["sube_adi"], plate, courier, dt_to_iso(out_t), dt_to_iso(del_t), f"Alıcı ({a[0]}) tarafından teslim kodu ({pin}) ile teslim alındı."))
                    status, varis_iso, teslim_iso, teslim_alan = "Teslim Edildi", dt_to_iso(del_t), dt_to_iso(del_t), a[0]
                elif stage in ("failed_delayed", "failed_ontime"):
                    fail_t = now - timedelta(minutes=45)
                    fail_reason = "Alıcı adreste bulunamadı" if stage == "failed_delayed" else "Adres hatalı / eksik"
                    events.append((dt_to_iso(fail_t), "Teslim Edilemedi", dest["il"], dest["sube_adi"], plate, courier, dt_to_iso(out_t), dt_to_iso(fail_t), f"Gerekçe: {fail_reason}."))
                    status, varis_iso = "Teslim Edilemedi", dt_to_iso(fail_t)
        k_id = self._insert_full_record(
            {"takip_no": tn, "gonderici_ad": g[0], "gonderici_tel": g[1], "gonderici_il": g[2], "gonderici_ilce": g[3], "gonderici_adres": g[4],
             "alici_ad": a[0], "alici_tel": a[1], "alici_il": a[2], "alici_ilce": a[3], "alici_adres": a[4],
             "agirlik": kg, "desi": desi, "mesafe_km": fee["mesafe_km"], "ozel_etiketler": tags, "ozel_not": note,
             "odeme_turu": pay, "ucret": fee["toplam"], "durum": status, "mevcut_il": cur_il, "mevcut_sube": cur_sube,
             "arac_plaka": plate, "kurye_adi": courier, "kalkis_zamani": dt_to_iso(dep_dt), "varis_zamani": varis_iso,
             "tahmini_teslimat": dt_to_iso(eta_dt), "teslim_zamani": teslim_iso, "teslim_kodu": pin,
             "teslim_alan_ad": teslim_alan, "teslim_edilememe_nedeni": fail_reason,
             "olusturma_zamani": dt_to_iso(cr_dt), "guncelleme_zamani": events[-1][0]}, stops, events,
        )
        self.create_customer_notifications(actor, k_id, status)
        return k_id

    def seed_initial_data(self) -> None:
        now = datetime.now().replace(second=0, microsecond=0)
        ts = dt_to_iso(now)
        with self._connect() as conn:
            if conn.execute("SELECT COUNT(*) FROM kullanicilar").fetchone()[0] == 0:
                q_city = SECURITY_QUESTIONS[1]
                conn.executemany(
                    """INSERT INTO kullanicilar
                       (kullanici_adi, sifre_hash, ad_soyad, rol, bagli_sube, eposta, telefon, sehir, guvenlik_sorusu, guvenlik_cevabi_hash, aktif, olusturma_zamani)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)""",
                    [
                        ("admin", hash_password("1234"), "Yusuf Efe Karagöz", ROLE_ADMIN, "Genel Merkez", "admin@karagozexpress.com.tr", "0532 100 00 01", "İstanbul", q_city, hash_password("istanbul"), ts),
                        ("personel", hash_password("1234"), "Zeynep Aktaş", ROLE_STAFF, "İstanbul Kadıköy Şubesi", "zeynep@karagozexpress.com.tr", "0532 100 00 02", "İstanbul", q_city, hash_password("istanbul"), ts),
                        ("kurye", hash_password("1234"), "Mehmet Kaya", ROLE_COURIER, "Ankara Çankaya Şubesi", "mehmet@karagozexpress.com.tr", "0532 100 00 03", "Ankara", q_city, hash_password("ankara"), ts),
                        ("kurye2", hash_password("1234"), "Caner Arslan", ROLE_COURIER, "Diyarbakır Kayapınar Şubesi", "caner@karagozexpress.com.tr", "0532 100 00 04", "Diyarbakır", q_city, hash_password("diyarbakır"), ts),
                        ("kurye3", hash_password("1234"), "Hakan Çelik", ROLE_COURIER, "İzmir Bornova Şubesi", "hakan@karagozexpress.com.tr", "0532 100 00 05", "İzmir", q_city, hash_password("izmir"), ts),
                    ],
                )
            if conn.execute("SELECT COUNT(*) FROM subeler").fetchone()[0] == 0:
                branch_rows = DEFAULT_REGIONAL_HUBS + [
                    ("İstanbul Kadıköy Şubesi", "Şube", "İstanbul", "Kadıköy", "Osmanağa Mah. Söğütlüçeşme Cad. No:74", "0216 449 12 34", "09:30, 14:30, 18:30"),
                    ("Ankara Çankaya Şubesi", "Şube", "Ankara", "Çankaya", "Kızılay Mah. Mithatpaşa Cad. No:38", "0312 431 22 10", "09:00, 14:00, 18:00"),
                    ("İzmir Bornova Şubesi", "Şube", "İzmir", "Bornova", "Kazımdirik Mah. Mustafa Kemal Cad. No:52", "0232 343 55 18", "09:30, 15:00, 18:30"),
                    ("Bursa Nilüfer Şubesi", "Şube", "Bursa", "Nilüfer", "İhsaniye Mah. FSM Bulvarı No:29", "0224 249 77 40", "09:00, 14:30, 18:00"),
                    ("Antalya Muratpaşa Şubesi", "Şube", "Antalya", "Muratpaşa", "Fener Mah. Tekelioğlu Cad. No:63", "0242 324 88 90", "09:30, 15:00, 18:30"),
                    ("Diyarbakır Kayapınar Şubesi", "Şube", "Diyarbakır", "Kayapınar", "Fırat Mah. Mahabad Bulvarı No:18", "0412 251 44 60", "09:00, 14:00, 17:30"),
                ]
                conn.executemany("INSERT INTO subeler (sube_adi, tip, il, ilce, adres, telefon, cikis_saatleri, aktif, olusturma_zamani) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)", [(*r, ts) for r in branch_rows])
            if conn.execute("SELECT COUNT(*) FROM araclar").fetchone()[0] == 0:
                fleet_rows = [
                    ("06 KRG 418", "Panelvan", 1200.0, 1500.0, "Ankara Çankaya Şubesi", "Seferde", "Mehmet Kaya", "Şehir içi dağıtım aracı"),
                    ("34 KRG 104", "Panelvan", 1400.0, 1800.0, "İstanbul Kadıköy Şubesi", "Müsait", "Ahmet Demir", "Marmara hızlı dağıtım"),
                    ("35 LOJ 802", "Frigorifik (Soğuk Zincir)", 4500.0, 5000.0, "İzmir Ege Aktarma Merkezi", "Seferde", "Hakan Çelik", "+2/+8°C soğutuculu hat aracı"),
                    ("16 TRK 554", "Kamyonet", 3500.0, 4200.0, "Bursa Güney Marmara Aktarma Merkezi", "Seferde", "Murat Yılmaz", "Bölgesel hat aracı"),
                    ("27 KRG 609", "Tır / Çekici", 18000.0, 22000.0, "Gaziantep Güneydoğu Aktarma Merkezi", "Seferde", "Volkan Koç", "Uzun yol ana hat"),
                    ("01 EXP 912", "Tır / Çekici", 16000.0, 20000.0, "Adana Çukurova Aktarma Merkezi", "Müsait", "Kemal Doğan", "Doğu Anadolu hattı"),
                    ("55 EXP 219", "Kamyonet", 3200.0, 3800.0, "Samsun Karadeniz Aktarma Merkezi", "Müsait", "Emre Şahin", "Karadeniz - İç Anadolu hattı"),
                    ("21 KRG 508", "Panelvan", 1100.0, 1400.0, "Diyarbakır Kayapınar Şubesi", "Seferde", "Caner Arslan", "Diyarbakır dağıtım aracı"),
                    ("41 KRG 220", "Kamyonet", 2800.0, 3400.0, "İstanbul Marmara Aktarma Merkezi", "Müsait", "Serkan Aydın", "Kocaeli-Ege ekspres"),
                    ("34 MOT 112", "Motosiklet", 25.0, 30.0, "İstanbul Kadıköy Şubesi", "Müsait", "Mehmet Kaya", "Küçük acil evrak/paket (Düşük kapasite testi)"),
                    ("34 BKM 901", "Panelvan", 1200.0, 1500.0, "İstanbul Kadıköy Şubesi", "Bakımda", "", "Periyodik motor ve fren bakımında"),
                    ("06 BKM 404", "Kamyonet", 3000.0, 3600.0, "Ankara İç Anadolu Aktarma Merkezi", "Bakımda", "", "Lastik değişimi ve muayene sürecinde"),
                ]
                conn.executemany("INSERT INTO araclar (plaka, arac_tipi, max_agirlik_kg, max_desi, bagli_sube, durum, varsayilan_kurye, notlar, olusturma_zamani) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [(*r, ts) for r in fleet_rows])
            # Eksik araç bakım/muayene tarihlerini ve başlangıç KPI hedeflerini tamamla
            arac_bos = conn.execute("SELECT id FROM araclar WHERE COALESCE(muayene_tarihi, '') = ''").fetchall()
            for idx_a, ar in enumerate(arac_bos):
                m_d = (now + timedelta(days=5 + (idx_a * 11) % 75)).strftime("%Y-%m-%d")
                s_d = (now + timedelta(days=12 + (idx_a * 17) % 95)).strftime("%Y-%m-%d")
                b_d = (now + timedelta(days=3 + (idx_a * 9) % 45)).strftime("%Y-%m-%d")
                conn.execute("UPDATE araclar SET muayene_tarihi=?, sigorta_bitis=?, sonraki_bakim_tarihi=? WHERE id=?", (m_d, s_d, b_d, ar["id"]))
            if conn.execute("SELECT COUNT(*) FROM kpi_hedefleri").fetchone()[0] == 0:
                conn.executemany(
                    "INSERT OR IGNORE INTO kpi_hedefleri (hedef_tipi, hedef_adi, sla_hedef_yuzde, aylik_ciro_hedef, hareketsiz_esik_saat, guncelleme_zamani) VALUES (?, ?, ?, ?, ?, ?)",
                    [
                        ("Şube", "İstanbul Kadıköy Şubesi", 90.0, 6500.0, 24, ts),
                        ("Şube", "Ankara Çankaya Şubesi", 92.0, 5500.0, 24, ts),
                        ("Şube", "İzmir Bornova Şubesi", 88.0, 4800.0, 24, ts),
                        ("Kurye", "Mehmet Kaya", 90.0, 4000.0, 24, ts),
                        ("Kurye", "Serkan Aydın", 88.0, 3500.0, 24, ts),
                    ],
                )
            if conn.execute("SELECT COUNT(*) FROM kurumsal_musteriler").fetchone()[0] == 0:
                conn.executemany(
                    "INSERT INTO kurumsal_musteriler (firma_adi, vergi_no, yetkili_ad, telefon, eposta, il, ilce, adres, indirim_orani, kredi_limiti, notlar, aktif, olusturma_zamani) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)",
                    [
                        ("TeknoMart Elektronik A.Ş.", "8120456910", "Cem Kaya", "0216 445 12 80", "lojistik@teknomart.com.tr", "İstanbul", "Kadıköy", "Caferağa Mah. Moda Cad. No:48/3", 15.0, 150000.0, "Kurumsal e-ticaret anlaşmalı müşteri", ts),
                        ("ModaLife Tekstil A.Ş.", "6140982311", "Seda Yılmaz", "0212 518 22 44", "sevkiyat@modalife.com.tr", "İstanbul", "Şişli", "Halaskargazi Cad. No:95", 20.0, 200000.0, "Aylık 500+ gönderi hacmi", ts),
                    ],
                )
            if conn.execute("SELECT COUNT(*) FROM kargolar").fetchone()[0] > 0:
                return
        yr, cfg = now.year, self.get_settings()
        samples = [
            (f"KRG-{yr}-100142", ("TeknoMart Elektronik A.Ş.", "0216 445 12 80", "İstanbul", "Kadıköy", "Moda Cad. No:48/3"), ("Dr. Selin Karaca", "0532 614 88 21", "Ankara", "Çankaya", "Kızılay Mah. Atatürk Bulvarı No:112/9"), 4.2, 6.0, "Kırılabilir", "Hassas monitör, dik taşıyınız.", "Gönderici Ödemeli", "06 KRG 418", "Mehmet Kaya", -22, 4, "out_for_delivery", "4821"),
            (f"KRG-{yr}-100158", ("ModaLife Tekstil A.Ş.", "0212 518 22 44", "İstanbul", "Şişli", "Halaskargazi Cad. No:95"), ("Mert Yalçın", "0535 772 19 40", "Ankara", "Çankaya", "Bahçelievler 7. Cad. No:42/5"), 2.8, 4.5, "", "Kapıda kimlik ve teslim kodu kontrol ediniz.", "Kapıda Ödeme", "06 KRG 418", "Mehmet Kaya", -19, 5, "out_for_delivery", "7394"),
            (f"KRG-{yr}-100187", ("Ege Biyoteknoloji Lab.", "0232 388 41 19", "İzmir", "Bornova", "Sanayi Cad. No:14"), ("Karadeniz Sağlık Merkezi", "0462 326 70 45", "Trabzon", "Ortahisar", "İnönü Cad. No:62"), 8.5, 12.0, "Soğuk Zincir, Kırılabilir", "+2/+8°C ısı kontrollü numune kutusu.", "Alıcı Ödemeli", "35 LOJ 802", "Hakan Çelik", -18, 26, "hub_mid", "6150"),
            (f"KRG-{yr}-100215", ("Uludağ Otomotiv Yedek Parça", "0224 452 33 90", "Bursa", "Nilüfer", "OSB 4. Cad. No:21"), ("Akdeniz Servis Hizmetleri", "0242 311 29 64", "Antalya", "Muratpaşa", "Lara Cad. No:84/B"), 16.0, 18.5, "", "Fatura paket dışındaki poşettedir.", "Kapıda Ödeme", "16 TRK 554", "Murat Yılmaz", -7, 22, "departed", "2940"),
            (f"KRG-{yr}-100263", ("Başkent Savunma Mühendislik", "0312 278 65 00", "Ankara", "Yenimahalle", "Ostim OSB No:55"), ("Marmara Bilişim Sistemleri", "0212 259 74 30", "İstanbul", "Beşiktaş", "Levent Büyükdere Cad. No:190"), 3.1, 4.0, "Ekspres / Acil", "İmza karşılığı yetkiliye teslim ediniz.", "Gönderici Ödemeli", "34 KRG 104", "Mehmet Kaya", -26, -2, "delivered_today", "5108"),
            (f"KRG-{yr}-100294", ("Fıstıkçıoğlu Gıda Sanayi", "0342 337 19 25", "Gaziantep", "Şahinbey", "Karataş Mah. No:17"), ("Kordon Gurme Market", "0232 464 52 11", "İzmir", "Konak", "Alsancak Kıbrıs Şehitleri No:73"), 24.0, 28.0, "Hassas / Sıvı", "Güneş görmeyen kuru alanda muhafaza ediniz.", "Alıcı Ödemeli", "27 KRG 609", "Volkan Koç", -62, -14, "hub_delayed", "8842"),
            (f"KRG-{yr}-100318", ("Çukurova Tarım Makineleri", "0322 428 90 14", "Adana", "Seyhan", "Ordu Cad. No:31"), ("Palandöken İnşaat A.Ş.", "0442 234 55 82", "Erzurum", "Yakutiye", "Cumhuriyet Cad. No:105"), 32.5, 35.0, "", "Şantiye deposuna teslim edilecek.", "Gönderici Ödemeli", "01 EXP 912", "Kemal Doğan", -34, 6, "arrived_dest", "3319"),
            (f"KRG-{yr}-100349", ("Karadeniz Tekstil Atölyesi", "0362 435 18 76", "Samsun", "İlkadım", "Gazi Cad. No:44"), ("Mevlana Mağazacılık Ltd.", "0332 351 62 49", "Konya", "Selçuklu", "Nalçacı Cad. No:88/A"), 11.4, 15.0, "Ekspres / Acil", "Sezon ürünleri, öncelikli teslimat.", "Gönderici Ödemeli", "55 EXP 219", "Emre Şahin", -28, -1, "delivered_today", "9075"),
            (f"KRG-{yr}-100375", ("Porsuk Seramik ve Tasarım", "0222 230 47 88", "Eskişehir", "Tepebaşı", "İsmet İnönü Cad. No:39"), ("Dicle Mimarlık Ofisi", "0412 228 91 33", "Diyarbakır", "Kayapınar", "Mahabad Bulvarı No:24/6"), 9.8, 13.0, "Kırılabilir", "El yapımı seramik numunesi.", "Kapıda Ödeme", "21 KRG 508", "Caner Arslan", -56, -6, "failed_delayed", "6420"),
            (f"KRG-{yr}-100401", ("Gebze Endüstriyel Otomasyon", "0262 644 71 20", "Kocaeli", "Gebze", "Güzeller OSB No:12"), ("Bodrum Marina Yatçılık", "0252 316 84 15", "Muğla", "Bodrum", "Neyzen Tevfik Cad. No:156"), 14.0, 16.0, "Kırılabilir, Ekspres / Acil", "Akşam sevkiyatı ile çıkış planlandı.", "Gönderici Ödemeli", "41 KRG 220", "Serkan Aydın", 2, 28, "accepted", "1589"),
        ]
        for spec in samples:
            self._insert_seeded_shipment(now, cfg, spec, actor=None)
        self.log_audit(None, "Sistem Başlatıldı", "Karagöz Express ilk veritabanı şeması, varsayılan hesaplar, şube/filo kayıtları ve 10 örnek kargo oluşturuldu.")
