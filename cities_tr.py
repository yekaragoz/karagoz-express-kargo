#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
cities_tr.py - Türkiye'nin 81 İlinin Tam Veri Katmanı (01 Adana -> 81 Düzce)
Plaka kodu, coğrafi bölge, gerçek enlem-boylam koordinatları, bağlı olduğu ana
aktarma merkezi, Haversine kara yolu mesafe hesabı ve Dijkstra aktarma rota motoru.
"""

import heapq
import math
from typing import Dict, List, Tuple

TURKEY_REGIONS: List[str] = [
    "Marmara",
    "Ege",
    "Akdeniz",
    "İç Anadolu",
    "Karadeniz",
    "Doğu Anadolu",
    "Güneydoğu Anadolu",
]

# Ana bölgesel aktarma merkezleri (7 bölgenin tamamını kapsayan 12 merkez)
HUB_NAMES: Dict[str, str] = {
    "İstanbul": "İstanbul Marmara Aktarma Merkezi",
    "Bursa": "Bursa Güney Marmara Aktarma Merkezi",
    "İzmir": "İzmir Ege Aktarma Merkezi",
    "Ankara": "Ankara İç Anadolu Aktarma Merkezi",
    "Antalya": "Antalya Akdeniz Aktarma Merkezi",
    "Adana": "Adana Çukurova Aktarma Merkezi",
    "Samsun": "Samsun Karadeniz Aktarma Merkezi",
    "Trabzon": "Trabzon Doğu Karadeniz Aktarma Merkezi",
    "Kayseri": "Kayseri Orta Anadolu Aktarma Merkezi",
    "Gaziantep": "Gaziantep Güneydoğu Aktarma Merkezi",
    "Diyarbakır": "Diyarbakır Dicle Aktarma Merkezi",
    "Erzurum": "Erzurum Doğu Anadolu Aktarma Merkezi",
}

DEFAULT_REGIONAL_HUBS: List[Tuple[str, str, str, str, str, str, str]] = [
    ("İstanbul Marmara Aktarma Merkezi", "Aktarma Merkezi", "İstanbul", "Tuzla", "Orhanlı Lojistik Üssü 3. Kapı", "0216 581 10 00", "06:00, 12:00, 18:00, 23:30"),
    ("Ankara İç Anadolu Aktarma Merkezi", "Aktarma Merkezi", "Ankara", "Kazan", "Saray Lojistik Merkezi B Blok", "0312 815 20 00", "07:00, 13:30, 20:00, 00:30"),
    ("İzmir Ege Aktarma Merkezi", "Aktarma Merkezi", "İzmir", "Kemalpaşa", "Kemalpaşa OSB Lojistik Bulvarı No:18", "0232 877 30 00", "07:30, 14:00, 21:00"),
    ("Bursa Güney Marmara Aktarma Merkezi", "Aktarma Merkezi", "Bursa", "Nilüfer", "Hasanağa Lojistik Alanı No:4", "0224 411 40 00", "08:00, 14:30, 20:30"),
    ("Antalya Akdeniz Aktarma Merkezi", "Aktarma Merkezi", "Antalya", "Kepez", "Antalya OSB 2. Kısım No:11", "0242 258 50 00", "08:00, 15:00, 21:30"),
    ("Adana Çukurova Aktarma Merkezi", "Aktarma Merkezi", "Adana", "Sarıçam", "Hacı Sabancı OSB Lojistik Cad.", "0322 394 60 00", "07:00, 14:00, 22:00"),
    ("Samsun Karadeniz Aktarma Merkezi", "Aktarma Merkezi", "Samsun", "Tekkeköy", "Merkez OSB Depo 7", "0362 266 70 00", "08:00, 15:30, 21:00"),
    ("Trabzon Doğu Karadeniz Aktarma Merkezi", "Aktarma Merkezi", "Trabzon", "Arsin", "Arsin OSB Lojistik Tesisleri", "0462 711 80 00", "08:30, 16:00, 22:00"),
    ("Kayseri Orta Anadolu Aktarma Merkezi", "Aktarma Merkezi", "Kayseri", "Melikgazi", "Kayseri OSB 18. Cad. No:22", "0352 321 90 00", "07:30, 14:30, 21:30"),
    ("Gaziantep Güneydoğu Aktarma Merkezi", "Aktarma Merkezi", "Gaziantep", "Şehitkamil", "3. OSB Lojistik Merkezi No:9", "0342 337 15 00", "07:00, 14:00, 21:00"),
    ("Diyarbakır Dicle Aktarma Merkezi", "Aktarma Merkezi", "Diyarbakır", "Yenişehir", "Elazığ Yolu 12. Km Lojistik Park", "0412 255 25 00", "08:00, 15:00, 21:00"),
    ("Erzurum Doğu Anadolu Aktarma Merkezi", "Aktarma Merkezi", "Erzurum", "Aziziye", "1. OSB Kargo Terminali No:5", "0442 242 35 00", "08:30, 15:30, 20:30"),
]

HUB_EDGES: List[Tuple[str, str, int]] = [
    ("İstanbul", "Bursa", 155),
    ("İstanbul", "Ankara", 450),
    ("İstanbul", "Samsun", 735),
    ("Bursa", "İzmir", 345),
    ("Bursa", "Ankara", 385),
    ("İzmir", "Antalya", 455),
    ("İzmir", "Ankara", 585),
    ("Ankara", "Antalya", 480),
    ("Ankara", "Samsun", 415),
    ("Ankara", "Kayseri", 320),
    ("Ankara", "Adana", 490),
    ("Antalya", "Adana", 545),
    ("Samsun", "Trabzon", 330),
    ("Samsun", "Kayseri", 440),
    ("Kayseri", "Adana", 330),
    ("Kayseri", "Gaziantep", 315),
    ("Kayseri", "Erzurum", 605),
    ("Adana", "Gaziantep", 220),
    ("Gaziantep", "Diyarbakır", 315),
    ("Trabzon", "Erzurum", 300),
    ("Diyarbakır", "Erzurum", 385),
]

HUB_GRAPH: Dict[str, List[Tuple[str, int]]] = {h: [] for h in HUB_NAMES}
for _u, _v, _w in HUB_EDGES:
    HUB_GRAPH[_u].append((_v, _w))
    HUB_GRAPH[_v].append((_u, _w))

# -----------------------------------------------------------------------------
# TÜRKİYE'NİN 81 İLİ — 01 ADANA'DAN 81 DÜZCE'YE EKSİKSİZ TAM LİSTE (81 SATIR)
# Format: (plaka, il_adi, cografi_bolge, enlem_lat, boylam_lon, ana_aktarma_merkezi)
# -----------------------------------------------------------------------------
PROVINCES_81: List[Tuple[str, str, str, float, float, str]] = [
    ("01", "Adana", "Akdeniz", 37.0000, 35.3213, "Adana"),
    ("02", "Adıyaman", "Güneydoğu Anadolu", 37.7648, 38.2786, "Gaziantep"),
    ("03", "Afyonkarahisar", "Ege", 38.7507, 30.5567, "Ankara"),
    ("04", "Ağrı", "Doğu Anadolu", 39.7191, 43.0503, "Erzurum"),
    ("05", "Amasya", "Karadeniz", 40.6499, 35.8353, "Samsun"),
    ("06", "Ankara", "İç Anadolu", 39.9334, 32.8597, "Ankara"),
    ("07", "Antalya", "Akdeniz", 36.8969, 30.7133, "Antalya"),
    ("08", "Artvin", "Karadeniz", 41.1828, 41.8183, "Trabzon"),
    ("09", "Aydın", "Ege", 37.8560, 27.8416, "İzmir"),
    ("10", "Balıkesir", "Marmara", 39.6484, 27.8826, "Bursa"),
    ("11", "Bilecik", "Marmara", 40.1451, 29.9799, "Bursa"),
    ("12", "Bingöl", "Doğu Anadolu", 38.8855, 40.4966, "Diyarbakır"),
    ("13", "Bitlis", "Doğu Anadolu", 38.4006, 42.1095, "Diyarbakır"),
    ("14", "Bolu", "Karadeniz", 40.7350, 31.6061, "Ankara"),
    ("15", "Burdur", "Akdeniz", 37.7203, 30.2908, "Antalya"),
    ("16", "Bursa", "Marmara", 40.1885, 29.0610, "Bursa"),
    ("17", "Çanakkale", "Marmara", 40.1553, 26.4142, "Bursa"),
    ("18", "Çankırı", "İç Anadolu", 40.6013, 33.6134, "Ankara"),
    ("19", "Çorum", "Karadeniz", 40.5506, 34.9556, "Samsun"),
    ("20", "Denizli", "Ege", 37.7765, 29.0864, "İzmir"),
    ("21", "Diyarbakır", "Güneydoğu Anadolu", 37.9144, 40.2306, "Diyarbakır"),
    ("22", "Edirne", "Marmara", 41.6771, 26.5557, "İstanbul"),
    ("23", "Elazığ", "Doğu Anadolu", 38.6810, 39.2264, "Diyarbakır"),
    ("24", "Erzincan", "Doğu Anadolu", 39.7500, 39.5000, "Erzurum"),
    ("25", "Erzurum", "Doğu Anadolu", 39.9043, 41.2679, "Erzurum"),
    ("26", "Eskişehir", "İç Anadolu", 39.7767, 30.5206, "Ankara"),
    ("27", "Gaziantep", "Güneydoğu Anadolu", 37.0662, 37.3833, "Gaziantep"),
    ("28", "Giresun", "Karadeniz", 40.9128, 38.3895, "Trabzon"),
    ("29", "Gümüşhane", "Karadeniz", 40.4603, 39.4814, "Trabzon"),
    ("30", "Hakkari", "Doğu Anadolu", 37.5744, 43.7408, "Diyarbakır"),
    ("31", "Hatay", "Akdeniz", 36.2023, 36.1613, "Adana"),
    ("32", "Isparta", "Akdeniz", 37.7648, 30.5566, "Antalya"),
    ("33", "Mersin", "Akdeniz", 36.8121, 34.6415, "Adana"),
    ("34", "İstanbul", "Marmara", 41.0082, 28.9784, "İstanbul"),
    ("35", "İzmir", "Ege", 38.4237, 27.1428, "İzmir"),
    ("36", "Kars", "Doğu Anadolu", 40.6167, 43.1000, "Erzurum"),
    ("37", "Kastamonu", "Karadeniz", 41.3887, 33.7827, "Samsun"),
    ("38", "Kayseri", "İç Anadolu", 38.7312, 35.4787, "Kayseri"),
    ("39", "Kırklareli", "Marmara", 41.7333, 27.2167, "İstanbul"),
    ("40", "Kırşehir", "İç Anadolu", 39.1425, 34.1709, "Kayseri"),
    ("41", "Kocaeli", "Marmara", 40.8533, 29.8815, "İstanbul"),
    ("42", "Konya", "İç Anadolu", 37.8746, 32.4932, "Ankara"),
    ("43", "Kütahya", "Ege", 39.4167, 29.9833, "Bursa"),
    ("44", "Malatya", "Doğu Anadolu", 38.3552, 38.3095, "Gaziantep"),
    ("45", "Manisa", "Ege", 38.6191, 27.4289, "İzmir"),
    ("46", "Kahramanmaraş", "Akdeniz", 37.5858, 36.9371, "Gaziantep"),
    ("47", "Mardin", "Güneydoğu Anadolu", 37.3212, 40.7245, "Diyarbakır"),
    ("48", "Muğla", "Ege", 37.2153, 28.3636, "İzmir"),
    ("49", "Muş", "Doğu Anadolu", 38.7433, 41.5065, "Erzurum"),
    ("50", "Nevşehir", "İç Anadolu", 38.6244, 34.7239, "Kayseri"),
    ("51", "Niğde", "İç Anadolu", 37.9667, 34.6833, "Kayseri"),
    ("52", "Ordu", "Karadeniz", 40.9839, 37.8764, "Samsun"),
    ("53", "Rize", "Karadeniz", 41.0201, 40.5234, "Trabzon"),
    ("54", "Sakarya", "Marmara", 40.7569, 30.3783, "İstanbul"),
    ("55", "Samsun", "Karadeniz", 41.2867, 36.3300, "Samsun"),
    ("56", "Siirt", "Güneydoğu Anadolu", 37.9333, 41.9500, "Diyarbakır"),
    ("57", "Sinop", "Karadeniz", 42.0231, 35.1531, "Samsun"),
    ("58", "Sivas", "İç Anadolu", 39.7477, 37.0179, "Kayseri"),
    ("59", "Tekirdağ", "Marmara", 40.9833, 27.5167, "İstanbul"),
    ("60", "Tokat", "Karadeniz", 40.3167, 36.5500, "Samsun"),
    ("61", "Trabzon", "Karadeniz", 41.0027, 39.7168, "Trabzon"),
    ("62", "Tunceli", "Doğu Anadolu", 39.1079, 39.5401, "Erzurum"),
    ("63", "Şanlıurfa", "Güneydoğu Anadolu", 37.1674, 38.7955, "Gaziantep"),
    ("64", "Uşak", "Ege", 38.6823, 29.4082, "İzmir"),
    ("65", "Van", "Doğu Anadolu", 38.4891, 43.4089, "Erzurum"),
    ("66", "Yozgat", "İç Anadolu", 39.8181, 34.8147, "Kayseri"),
    ("67", "Zonguldak", "Karadeniz", 41.4564, 31.7987, "Ankara"),
    ("68", "Aksaray", "İç Anadolu", 38.3687, 34.0370, "Kayseri"),
    ("69", "Bayburt", "Karadeniz", 40.2552, 40.2249, "Trabzon"),
    ("70", "Karaman", "İç Anadolu", 37.1759, 33.2287, "Adana"),
    ("71", "Kırıkkale", "İç Anadolu", 39.8468, 33.5153, "Ankara"),
    ("72", "Batman", "Güneydoğu Anadolu", 37.8812, 41.1351, "Diyarbakır"),
    ("73", "Şırnak", "Güneydoğu Anadolu", 37.5164, 42.4611, "Diyarbakır"),
    ("74", "Bartın", "Karadeniz", 41.6344, 32.3375, "Ankara"),
    ("75", "Ardahan", "Doğu Anadolu", 41.1105, 42.7022, "Erzurum"),
    ("76", "Iğdır", "Doğu Anadolu", 39.9237, 44.0450, "Erzurum"),
    ("77", "Yalova", "Marmara", 40.6500, 29.2667, "Bursa"),
    ("78", "Karabük", "Karadeniz", 41.2061, 32.6204, "Ankara"),
    ("79", "Kilis", "Güneydoğu Anadolu", 36.7184, 37.1212, "Gaziantep"),
    ("80", "Osmaniye", "Akdeniz", 37.0742, 36.2478, "Adana"),
    ("81", "Düzce", "Karadeniz", 40.8438, 31.1565, "İstanbul"),
]

# Geriye dönük tam uyumlu sözlük: {il_adi: (lat, lon, aktarma_merkezi, plaka)}
TURKEY_CITIES: Dict[str, Tuple[float, float, str, str]] = {
    ad: (lat, lon, hub, plaka)
    for plaka, ad, _bolge, lat, lon, hub in PROVINCES_81
}

# Zenginleştirilmiş il meta veri sözlüğü (bölge, plaka, koordinat, aktarma merkezi)
TURKEY_CITY_INFO: Dict[str, Dict[str, object]] = {
    ad: {
        "plaka": plaka,
        "ad": ad,
        "bolge": bolge,
        "lat": lat,
        "lon": lon,
        "hub": hub,
        "hub_adi": HUB_NAMES.get(hub, f"{hub} Aktarma Merkezi"),
    }
    for plaka, ad, bolge, lat, lon, hub in PROVINCES_81
}

# Türkçe alfabe sırasına göre 81 il listesi (Ç, Ğ, I, İ, Ö, Ş, Ü doğru konumda)
_TR_ORDER = {ch: idx for idx, ch in enumerate("abcçdefgğhıijklmnoöprsştuüvyz")}


def tr_sort_key(text: str) -> List[int]:
    low = text.replace("İ", "i").replace("I", "ı").lower()
    return [_TR_ORDER.get(ch, 100 + ord(ch)) for ch in low]


TURKEY_SORTED_CITIES: List[str] = sorted(TURKEY_CITIES.keys(), key=tr_sort_key)
TURKEY_PLATE_LIST: List[str] = [f"{plaka} - {ad}" for plaka, ad, *_ in PROVINCES_81]

# Türkiye sınır poligonu (gömülü harita ve canlı filo radarı için)
TURKEY_OUTLINE: List[Tuple[float, float]] = [
    (26.15, 40.60), (26.40, 41.70), (27.20, 42.05), (28.05, 41.95), (28.95, 41.25),
    (29.85, 41.15), (31.10, 41.15), (32.35, 41.75), (33.75, 41.95), (35.15, 42.05),
    (36.35, 41.35), (37.85, 41.05), (39.75, 41.05), (41.55, 41.50), (42.85, 41.55),
    (43.55, 41.10), (43.75, 40.25), (44.80, 39.65), (44.45, 38.45), (44.75, 37.25),
    (43.65, 37.15), (42.40, 37.15), (40.70, 37.05), (38.80, 36.70), (36.75, 36.75),
    (36.10, 35.85), (35.80, 36.30), (36.15, 36.85), (35.30, 36.55), (34.30, 36.45),
    (33.35, 36.10), (32.40, 36.15), (31.40, 36.85), (30.50, 36.25), (29.10, 36.60),
    (27.45, 36.90), (27.20, 37.85), (26.35, 38.30), (27.05, 38.80), (26.10, 39.50),
    (26.40, 40.20), (26.15, 40.60),
]


def get_city_region(city: str) -> str:
    info = TURKEY_CITY_INFO.get(city)
    return str(info["bolge"]) if info else "İç Anadolu"


def get_city_plate(city: str) -> str:
    info = TURKEY_CITY_INFO.get(city)
    return str(info["plaka"]) if info else "06"


def get_city_hub(city: str) -> str:
    info = TURKEY_CITY_INFO.get(city)
    return str(info["hub"]) if info else "Ankara"


def get_city_coords(city: str) -> Tuple[float, float]:
    rec = TURKEY_CITIES.get(city)
    return (rec[0], rec[1]) if rec else (39.9334, 32.8597)


def get_cities_by_region(region: str) -> List[str]:
    return sorted([ad for _p, ad, b, *_ in PROVINCES_81 if b == region], key=tr_sort_key)


def haversine_road_km(city1: str, city2: str, road_factor: float = 1.24) -> float:
    """İki il arasındaki gerçek kuş uçuşu Haversine mesafesini kara yolu katsayısıyla hesaplar (km)."""
    if city1 == city2:
        return 20.0
    if city1 not in TURKEY_CITIES or city2 not in TURKEY_CITIES:
        return 350.0
    lat1, lon1, _, _ = TURKEY_CITIES[city1]
    lat2, lon2, _, _ = TURKEY_CITIES[city2]
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2.0) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2.0) ** 2
    )
    great_circle_km = 2.0 * 6371.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return round(great_circle_km * road_factor, 1)


def find_hub_path(start_hub: str, end_hub: str) -> List[str]:
    """İki bölgesel aktarma merkezi arasındaki en kısa aktarma zincirini Dijkstra ile bulur."""
    if start_hub == end_hub:
        return [start_hub]
    pq: List[Tuple[int, str, List[str]]] = [(0, start_hub, [start_hub])]
    visited = set()
    while pq:
        dist, node, path = heapq.heappop(pq)
        if node in visited:
            continue
        visited.add(node)
        if node == end_hub:
            return path
        for nxt, w in HUB_GRAPH.get(node, []):
            if nxt not in visited:
                heapq.heappush(pq, (dist + w, nxt, path + [nxt]))
    return [start_hub, end_hub]
