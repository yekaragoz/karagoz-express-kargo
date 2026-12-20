#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
assets_manager.py - Karagöz Express Yerel Görsel & İkon Üreticisi (Pillow + CTkImage Önbelleği)
Proje içindeki `assets/` klasöründe modern kargo kamyonu, koli paketi, rota haritası,
karşılama bannerı ve KPI kart ikonlarını internet bağımlılığı olmadan otomatik üretir.
Kullanıcı kendi PNG görsellerini aynı dosya adıyla `assets/` klasörüne koyarsa
program mevcut dosyaları asla ezmez ve otomatik olarak onları kullanır.
"""

import math
import os
import sys
from typing import Dict, Optional, Tuple

from PIL import Image, ImageDraw

from database import BASE_DIR, TURKEY_OUTLINE

ASSET_SPECS = {
    "banner_dark.png": "Ana sayfa koyu tema karşılama banner arka planı (1280x210)",
    "banner_light.png": "Ana sayfa açık tema karşılama banner arka planı (1280x210)",
    "hero_truck.png": "Ana sayfa karşılama kargo kamyonu illüstrasyonu (360x180, şeffaf PNG)",
    "illus_route.png": "Türkiye rota & aktarma ağı illüstrasyonu (260x130, şeffaf PNG)",
    "illus_package.png": "Güvenli teslimat & barkodlu koli illüstrasyonu (220x130, şeffaf PNG)",
    "illus_tracking.png": "Kargo sorgulama & canlı konum pin illüstrasyonu (260x130)",
    "illus_scanner.png": "Hızlı okut-geç barkod/QR tarayıcı illüstrasyonu (260x130)",
    "illus_courier.png": "Kurye dijital imza & PIN teslimat illüstrasyonu (260x130)",
    "illus_voyage.png": "Sefer & manifesto yükleme illüstrasyonu (260x130)",
    "illus_corporate.png": "Kurumsal müşteri cari & indirim illüstrasyonu (260x130)",
    "illus_cod.png": "Kapıda ödeme (COD) mutabakat illüstrasyonu (260x130)",
    "illus_claims.png": "Hasar, iade & tazminat inceleme illüstrasyonu (260x130)",
    "illus_analytics.png": "Analiz, SLA karnesi & kârlılık grafik illüstrasyonu (260x130)",
    "illus_calendar.png": "Lojistik takvimi & araç bakım hatırlatma illüstrasyonu (260x130)",
    "illus_fleet.png": "Araç filosu & yük kapasitesi illüstrasyonu (260x130)",
    "illus_branches.png": "81 il şube & aktarma ağı illüstrasyonu (260x130)",
    "illus_admin.png": "Admin kontrol, güvenlik & veritabanı illüstrasyonu (260x130)",
    "icon_total.png": "KPI Kart İkonu: Toplam Kargo (128x128)",
    "icon_transit.png": "KPI Kart İkonu: Yolda / Aktarmada (128x128)",
    "icon_delivery.png": "KPI Kart İkonu: Dağıtımda (128x128)",
    "icon_delivered.png": "KPI Kart İkonu: Bugün Teslim Edilen (128x128)",
    "icon_delayed.png": "KPI Kart İkonu: Gecikmiş Gönderi (128x128)",
    "icon_revenue.png": "KPI Kart İkonu: Toplam Kargo Geliri (128x128)",
}


def _lerp_color(c1: Tuple[int, int, int], c2: Tuple[int, int, int], t: float) -> Tuple[int, int, int]:
    t = max(0.0, min(1.0, t))
    return (
        int(c1[0] + (c2[0] - c1[0]) * t),
        int(c1[1] + (c2[1] - c1[1]) * t),
        int(c1[2] + (c2[2] - c1[2]) * t),
    )


def _draw_linear_gradient(img: Image.Image, c_left: Tuple[int, int, int], c_mid: Tuple[int, int, int], c_right: Tuple[int, int, int]) -> None:
    w, h = img.size
    dr = ImageDraw.Draw(img)
    for x in range(w):
        t = x / max(1, w - 1)
        col = _lerp_color(c_left, c_mid, t * 2.0) if t < 0.5 else _lerp_color(c_mid, c_right, (t - 0.5) * 2.0)
        dr.line([(x, 0), (x, h)], fill=(*col, 255))


def _bezier_points(p0: Tuple[float, float], p1: Tuple[float, float], p2: Tuple[float, float], steps: int = 28):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        x = u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0]
        y = u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]
        pts.append((x, y))
    return pts


def _project_turkey_outline(x0: float, y0: float, w: float, h: float):
    # lon: 25.8..44.8, lat: 35.8..42.1
    pts = []
    for lon, lat in TURKEY_OUTLINE:
        px = x0 + ((lon - 25.8) / 19.0) * w
        py = y0 + (1.0 - (lat - 35.8) / 6.3) * h
        pts.append((px, py))
    return pts


def _gen_banner(path: str, dark: bool) -> None:
    w, h = 1280, 210
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    if dark:
        _draw_linear_gradient(img, (24, 21, 18), (46, 33, 25), (27, 24, 21))
        glow_a = (234, 88, 12, 34)
        glow_b = (13, 148, 136, 28)
        grid_c = (255, 247, 237, 16)
        map_fill = (250, 247, 242, 18)
        map_line = (234, 88, 12, 68)
        arc_c1 = (251, 146, 60, 150)
        arc_c2 = (45, 212, 191, 135)
        node_core = (255, 247, 237, 235)
    else:
        _draw_linear_gradient(img, (253, 248, 241), (247, 233, 214), (243, 236, 226))
        glow_a = (234, 88, 12, 26)
        glow_b = (13, 148, 136, 22)
        grid_c = (154, 52, 18, 16)
        map_fill = (194, 65, 12, 18)
        map_line = (194, 65, 12, 65)
        arc_c1 = (194, 65, 12, 150)
        arc_c2 = (15, 118, 110, 135)
        node_core = (28, 25, 23, 225)

    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)

    # Yumuşak radyal ışık katmanları
    for r in range(240, 20, -24):
        alpha = max(4, int(glow_a[3] * (1.0 - r / 260.0)))
        dr.ellipse([w - 310 - r, h // 2 - r, w - 310 + r, h // 2 + r], fill=(glow_a[0], glow_a[1], glow_a[2], alpha))
    for r in range(210, 20, -24):
        alpha = max(3, int(glow_b[3] * (1.0 - r / 230.0)))
        dr.ellipse([480 - r, 24 - r, 480 + r, 24 + r], fill=(glow_b[0], glow_b[1], glow_b[2], alpha))

    # İnce geometrik lojistik ızgarası (sağ yarıda)
    for gx in range(520, w, 46):
        dr.line([(gx, 0), (gx, h)], fill=grid_c, width=1)
    for gy in range(28, h, 42):
        dr.line([(520, gy), (w, gy)], fill=grid_c, width=1)

    # Stilize Türkiye silueti (sağ-orta bölgede zarif filigran)
    tr_pts = _project_turkey_outline(560, 28, 430, 150)
    dr.polygon(tr_pts, fill=map_fill, outline=map_line)

    # Türkiye lojistik hat yayları (İstanbul -> Ankara -> İzmir -> Gaziantep)
    hubs = [(618, 62), (710, 88), (595, 122), (826, 138), (924, 92)]
    curves = [
        (hubs[0], (665, 42), hubs[1], arc_c1),
        (hubs[0], (582, 92), hubs[2], arc_c2),
        (hubs[1], (770, 74), hubs[3], arc_c1),
        (hubs[1], (820, 44), hubs[4], arc_c2),
    ]
    for p0, p1, p2, col in curves:
        pts = _bezier_points(p0, p1, p2, 26)
        dr.line(pts, fill=col, width=3)
    for hx, hy in hubs:
        dr.ellipse([hx - 9, hy - 9, hx + 9, hy + 9], fill=(234, 88, 12, 65))
        dr.ellipse([hx - 4, hy - 4, hx + 4, hy + 4], fill=node_core)

    # Sol kenar bakır aksan şeridi ve alt ince çizgi
    dr.rectangle([0, 0, 8, h], fill=(234, 88, 12, 255))
    dr.rectangle([0, h - 3, w, h], fill=(234, 88, 12, 110))

    img = Image.alpha_composite(img, ov)
    img.save(path, format="PNG")


def _gen_hero_truck(path: str) -> None:
    """2x supersampling ile keskin, modern Karagöz Express kargo kamyonu illüstrasyonu."""
    scale = 2
    w, h = 360 * scale, 180 * scale
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)

    # Yol ve yumuşak zemin gölgesi
    dr.rounded_rectangle([70, 294, 665, 316], radius=11, fill=(28, 25, 23, 85))
    dr.rounded_rectangle([55, 304, 675, 312], radius=4, fill=(234, 88, 12, 160))

    # Sol hız çizgileri
    dr.rounded_rectangle([24, 108, 134, 122], radius=7, fill=(251, 146, 60, 220))
    dr.rounded_rectangle([52, 140, 134, 152], radius=6, fill=(13, 148, 136, 210))
    dr.rounded_rectangle([14, 172, 116, 184], radius=6, fill=(234, 88, 12, 185))

    # Kargo Kasası (Bakır Turuncu + gölge şeridi)
    dr.rounded_rectangle([146, 62, 466, 256], radius=22, fill=(234, 88, 12, 255), outline=(255, 237, 213, 160), width=4)
    dr.rounded_rectangle([146, 218, 466, 256], radius=12, fill=(194, 65, 12, 255))
    # Kasa üstü parlaklık
    dr.rounded_rectangle([168, 78, 444, 96], radius=8, fill=(251, 146, 60, 170))
    # Kasa üzerindeki izometrik koli amblemi + hız oku
    dr.polygon([(270, 112), (336, 142), (336, 198), (270, 228), (204, 198), (204, 142)], fill=(250, 247, 242, 245))
    dr.polygon([(270, 112), (336, 142), (270, 170), (204, 142)], fill=(254, 215, 170, 255))
    dr.line([(270, 170), (270, 228)], fill=(234, 88, 12, 255), width=5)
    # Yan teal ekspres şerit
    dr.rounded_rectangle([356, 128, 442, 146], radius=8, fill=(13, 148, 136, 255))
    dr.rounded_rectangle([356, 160, 422, 174], radius=7, fill=(255, 247, 237, 215))
    dr.rounded_rectangle([356, 188, 434, 200], radius=6, fill=(253, 186, 116, 210))

    # Şasi bağlantısı
    dr.rectangle([160, 252, 616, 272], fill=(41, 37, 36, 255))

    # Kabin (Obsidyen koyu + eğimli ön cam + far)
    cab_pts = [(476, 110), (576, 110), (636, 176), (636, 266), (476, 266)]
    dr.polygon(cab_pts, fill=(38, 34, 31, 255), outline=(120, 113, 108, 220))
    dr.rounded_rectangle([476, 110, 566, 266], radius=16, fill=(38, 34, 31, 255))
    # Ön cam (açık buz mavisi / cam yansıması)
    win_pts = [(506, 128), (566, 128), (612, 180), (506, 180)]
    dr.polygon(win_pts, fill=(56, 189, 248, 235))
    dr.polygon([(516, 134), (546, 134), (528, 174), (512, 174)], fill=(224, 242, 254, 150))
    # Kabin bakır detay + kapı kolu + ön far
    dr.rounded_rectangle([490, 200, 626, 214], radius=6, fill=(234, 88, 12, 255))
    dr.rounded_rectangle([612, 226, 638, 248], radius=6, fill=(253, 224, 71, 255))
    # Far ışık huzmesi
    dr.polygon([(638, 226), (710, 208), (710, 266), (638, 248)], fill=(253, 224, 71, 45))

    # Tekerlekler (çift jantlı)
    for cx in (238, 396, 564):
        cy = 272
        dr.ellipse([cx - 38, cy - 38, cx + 38, cy + 38], fill=(24, 21, 19, 255), outline=(168, 162, 158, 255), width=5)
        dr.ellipse([cx - 20, cy - 20, cx + 20, cy + 20], fill=(214, 211, 209, 255))
        dr.ellipse([cx - 9, cy - 9, cx + 9, cy + 9], fill=(234, 88, 12, 255))

    img.resize((360, 180), Image.LANCZOS).save(path, format="PNG")


def _gen_illus_route(path: str) -> None:
    scale = 2
    w, h = 260 * scale, 130 * scale
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)

    dr.rounded_rectangle([12, 12, w - 12, h - 12], radius=28, fill=(36, 31, 28, 235), outline=(234, 88, 12, 180), width=4)
    tr_pts = _project_turkey_outline(44, 34, w - 88, h - 68)
    dr.polygon(tr_pts, fill=(68, 59, 52, 210), outline=(168, 162, 158, 160))

    p0, p1, p2 = (108, 108), (260, 56), (416, 156)
    dr.line(_bezier_points(p0, p1, p2, 32), fill=(234, 88, 12, 255), width=7)
    dr.line(_bezier_points(p0, (190, 188), (336, 186), 24), fill=(13, 148, 136, 235), width=5)

    for (px, py), col in [(p0, (22, 163, 74, 255)), ((256, 106), (245, 158, 11, 255)), (p2, (234, 88, 12, 255))]:
        dr.ellipse([px - 18, py - 18, px + 18, py + 18], fill=(col[0], col[1], col[2], 70))
        dr.ellipse([px - 10, py - 10, px + 10, py + 10], fill=col, outline=(255, 255, 255, 255), width=3)

    img.resize((260, 130), Image.LANCZOS).save(path, format="PNG")


def _gen_illus_package(path: str) -> None:
    scale = 2
    w, h = 220 * scale, 130 * scale
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)

    dr.rounded_rectangle([12, 12, w - 12, h - 12], radius=28, fill=(36, 31, 28, 235), outline=(13, 148, 136, 190), width=4)
    # İzometrik koli
    cx, cy = 196, 132
    top_f = [(cx, cy - 76), (cx + 88, cy - 34), (cx, cy + 8), (cx - 88, cy - 34)]
    left_f = [(cx - 88, cy - 34), (cx, cy + 8), (cx, cy + 92), (cx - 88, cy + 50)]
    right_f = [(cx + 88, cy - 34), (cx, cy + 8), (cx, cy + 92), (cx + 88, cy + 50)]
    dr.polygon(top_f, fill=(251, 146, 60, 255))
    dr.polygon(left_f, fill=(234, 88, 12, 255))
    dr.polygon(right_f, fill=(194, 65, 12, 255))
    # Bant + barkod etiketi
    dr.polygon([(cx - 24, cy - 64), (cx + 12, cy - 47), (cx + 56, cy - 18), (cx + 20, cy - 2)], fill=(254, 243, 199, 235))
    dr.polygon([(cx - 72, cy + 8), (cx - 24, cy + 31), (cx - 24, cy + 68), (cx - 72, cy + 45)], fill=(255, 253, 249, 245))
    for bx in range(0, 36, 7):
        dr.line([(cx - 66 + bx, cy + 18 + bx // 2), (cx - 66 + bx, cy + 40 + bx // 2)], fill=(28, 25, 23, 255), width=3)

    # Sağda onaylı teslimat kalkanı
    sx, sy = 342, 132
    dr.ellipse([sx - 48, sy - 48, sx + 48, sy + 48], fill=(22, 163, 74, 255), outline=(255, 255, 255, 240), width=5)
    dr.line([(sx - 20, sy + 2), (sx - 4, sy + 18), (sx + 24, sy - 16)], fill=(255, 255, 255, 255), width=10, joint="curve")

    img.resize((220, 130), Image.LANCZOS).save(path, format="PNG")


def _gen_kpi_icon(path: str, kind: str) -> None:
    """128x128 (256px supersampled) modern yuvarlak kare kargo KPI ikonları."""
    sz = 256
    img = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)

    themes = {
        "total": ((234, 88, 12), (194, 65, 12)),
        "transit": ((217, 119, 6), (180, 83, 9)),
        "delivery": ((13, 148, 136), (15, 118, 110)),
        "delivered": ((22, 163, 74), (21, 128, 61)),
        "delayed": ((225, 29, 72), (190, 18, 60)),
        "revenue": ((180, 83, 9), (146, 64, 14)),
    }
    bg_top, bg_bot = themes[kind]
    dr.rounded_rectangle([14, 14, sz - 14, sz - 14], radius=62, fill=(*bg_top, 255))
    dr.rounded_rectangle([14, sz // 2, sz - 14, sz - 14], radius=56, fill=(*bg_bot, 170))
    dr.rounded_rectangle([18, 18, sz - 18, sz - 18], radius=58, outline=(255, 255, 255, 60), width=5)
    wh = (255, 253, 249, 255)
    soft = (255, 253, 249, 175)

    if kind == "total":
        # 3D koli kutusu
        dr.polygon([(128, 52), (196, 86), (128, 120), (60, 86)], fill=wh)
        dr.polygon([(60, 94), (124, 126), (124, 198), (60, 166)], fill=soft)
        dr.polygon([(196, 94), (132, 126), (132, 198), (196, 166)], fill=wh)
    elif kind == "transit":
        # Kargo kamyonu silueti
        dr.rounded_rectangle([46, 78, 154, 164], radius=14, fill=wh)
        dr.polygon([(160, 102), (196, 102), (214, 132), (214, 164), (160, 164)], fill=soft)
        dr.ellipse([68, 152, 110, 194], fill=wh, outline=(*bg_bot, 255), width=6)
        dr.ellipse([162, 152, 204, 194], fill=wh, outline=(*bg_bot, 255), width=6)
    elif kind == "delivery":
        # Hızlı dağıtım oku & hedef halkası
        dr.ellipse([54, 54, 202, 202], outline=soft, width=14)
        dr.polygon([(82, 128), (146, 128), (146, 96), (194, 128), (146, 160), (146, 128)], fill=wh)
        dr.rounded_rectangle([72, 116, 152, 140], radius=10, fill=wh)
    elif kind == "delivered":
        # Onaylı teslimat kalkanı + tik
        dr.polygon([(128, 48), (192, 74), (186, 146), (128, 204), (70, 146), (64, 74)], fill=soft)
        dr.line([(92, 128), (118, 154), (166, 98)], fill=wh, width=18, joint="curve")
    elif kind == "delayed":
        # Saat + ünlem uyarısı
        dr.ellipse([52, 52, 204, 204], outline=wh, width=16)
        dr.line([(128, 84), (128, 134), (164, 152)], fill=wh, width=16, joint="curve")
        dr.ellipse([168, 42, 214, 88], fill=(254, 240, 138, 255))
    elif kind == "revenue":
        # Yükselen gelir çubukları + madeni daire
        dr.rounded_rectangle([58, 144, 88, 196], radius=8, fill=soft)
        dr.rounded_rectangle([104, 112, 134, 196], radius=8, fill=wh)
        dr.rounded_rectangle([150, 72, 180, 196], radius=8, fill=wh)
        dr.line([(56, 124), (118, 88), (188, 56)], fill=(254, 240, 138, 255), width=10, joint="curve")

    img.resize((128, 128), Image.LANCZOS).save(path, format="PNG")


def _gen_page_illus(path: str, kind: str) -> None:
    """Tüm alt sayfalar için 260x130 (2x supersampled) modern Bakır/Obsidyen/Teal lojistik illüstrasyonları."""
    w, h = 520, 260
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)

    copper = (234, 88, 12, 255)
    copper_l = (251, 146, 60, 255)
    teal = (13, 148, 136, 255)
    teal_l = (45, 212, 191, 255)
    amber = (245, 158, 11, 255)
    green = (22, 163, 74, 255)
    crimson = (225, 29, 72, 255)
    cream = (250, 247, 242, 255)
    muted = (168, 159, 150, 220)
    card_bg = (36, 31, 28, 240)
    panel = (48, 41, 36, 255)

    border_col = {
        "tracking": copper, "scanner": teal, "courier": green, "voyage": copper,
        "corporate": amber, "cod": teal, "claims": crimson, "analytics": copper,
        "calendar": amber, "fleet": teal, "branches": copper, "admin": crimson,
    }.get(kind, copper)

    dr.rounded_rectangle([12, 12, w - 12, h - 12], radius=30, fill=card_bg, outline=(*border_col[:3], 195), width=4)
    # Hafif arka ızgara & radyal ışık
    for gx in range(52, w - 40, 48):
        dr.line([(gx, 24), (gx, h - 24)], fill=(255, 247, 237, 12), width=2)
    for r in (110, 74, 42):
        dr.ellipse([w - 150 - r, 130 - r, w - 150 + r, 130 + r], fill=(border_col[0], border_col[1], border_col[2], 18))

    if kind == "tracking":
        # Rota yayı + canlı konum pin + küçük koli
        dr.line(_bezier_points((70, 190), (240, 45), (430, 155), 36), fill=copper, width=9)
        dr.line(_bezier_points((70, 190), (160, 120), (255, 110), 20), fill=green, width=9)
        dr.ellipse([54, 174, 86, 206], fill=green, outline=cream, width=4)
        dr.ellipse([414, 139, 446, 171], fill=crimson, outline=cream, width=4)
        # Konum pini (merkez)
        px, py = 258, 108
        dr.ellipse([px - 44, py - 44, px + 44, py + 44], fill=(234, 88, 12, 55))
        dr.polygon([(px, py + 52), (px - 26, py + 6), (px + 26, py + 6)], fill=copper)
        dr.ellipse([px - 30, py - 30, px + 30, py + 30], fill=copper, outline=cream, width=5)
        dr.ellipse([px - 12, py - 12, px + 12, py + 12], fill=cream)
        # Sağ üst takip kartı mini
        dr.rounded_rectangle([326, 42, 476, 106], radius=14, fill=panel, outline=teal, width=3)
        dr.rounded_rectangle([344, 58, 434, 70], radius=5, fill=teal_l)
        dr.rounded_rectangle([344, 78, 456, 88], radius=4, fill=muted)

    elif kind == "scanner":
        # Barkod etiketi + kırmızı/turuncu lazer çizgisi + yeşil onay
        dr.rounded_rectangle([62, 46, 306, 214], radius=18, fill=cream, outline=teal, width=4)
        bx = 88
        for bw in (10, 5, 14, 6, 8, 12, 5, 10, 14, 6, 9, 12, 6, 10):
            dr.rectangle([bx, 74, bx + bw, 174], fill=(28, 25, 23, 255))
            bx += bw + 6
        # Lazer tarama hattı
        dr.rounded_rectangle([42, 122, 326, 134], radius=6, fill=(234, 88, 12, 235))
        dr.line([(42, 128), (326, 128)], fill=(254, 240, 138, 255), width=4)
        # Sağda onay çemberi
        sx, sy = 408, 130
        dr.ellipse([sx - 56, sy - 56, sx + 56, sy + 56], fill=green, outline=cream, width=5)
        dr.line([(sx - 24, sy + 2), (sx - 4, sy + 22), (sx + 28, sy - 20)], fill=cream, width=12, joint="curve")

    elif kind == "courier":
        # Dijital imza tableti + imza çizgisi + küçük koli + PIN rozeti
        dr.rounded_rectangle([54, 40, 300, 220], radius=22, fill=panel, outline=green, width=4)
        dr.rounded_rectangle([72, 62, 282, 174], radius=12, fill=cream)
        sig_pts = _bezier_points((96, 142), (146, 82), (186, 138), 16) + _bezier_points((186, 138), (222, 166), (258, 96), 16)
        dr.line(sig_pts, fill=(28, 25, 23, 255), width=6, joint="curve")
        dr.rounded_rectangle([146, 188, 208, 204], radius=7, fill=green)
        # Sağda koli + 4 haneli PIN rozeti
        dr.rounded_rectangle([334, 114, 462, 212], radius=16, fill=copper, outline=copper_l, width=4)
        dr.rectangle([386, 114, 410, 152], fill=(254, 243, 199, 235))
        dr.rounded_rectangle([330, 44, 466, 98], radius=14, fill=teal, outline=cream, width=3)
        for dx in (358, 384, 410, 436):
            dr.ellipse([dx - 8, 63, dx + 8, 79], fill=cream)

    elif kind == "voyage":
        # Sefer tırı + manifesto panosu
        dr.rounded_rectangle([48, 84, 238, 182], radius=16, fill=copper, outline=copper_l, width=4)
        dr.polygon([(246, 108), (300, 108), (324, 144), (324, 182), (246, 182)], fill=(58, 52, 48, 255), outline=muted)
        dr.polygon([(256, 118), (294, 118), (312, 144), (256, 144)], fill=(56, 189, 248, 235))
        for cx in (96, 192, 286):
            dr.ellipse([cx - 22, 164, cx + 22, 208], fill=(24, 21, 19, 255), outline=cream, width=4)
            dr.ellipse([cx - 8, 178, cx + 8, 194], fill=copper)
        # Manifesto belgesi
        dr.rounded_rectangle([354, 44, 474, 216], radius=16, fill=cream, outline=amber, width=4)
        dr.rounded_rectangle([386, 32, 442, 54], radius=8, fill=amber)
        for ry in (76, 106, 136, 166):
            dr.ellipse([372, ry, 386, ry + 14], fill=green if ry < 150 else copper)
            dr.rounded_rectangle([396, ry + 2, 456, ry + 12], radius=4, fill=(68, 60, 54, 220))

    elif kind == "corporate":
        # Kurumsal bina + cari kartı + indirim rozeti
        dr.rounded_rectangle([62, 52, 204, 216], radius=14, fill=panel, outline=amber, width=4)
        for wy in (76, 112, 148):
            for wx in (84, 122, 160):
                dr.rounded_rectangle([wx, wy, wx + 24, wy + 22], radius=5, fill=amber if (wx + wy) % 2 == 0 else teal_l)
        dr.rounded_rectangle([118, 182, 148, 216], radius=6, fill=copper)
        # Cari ekstre kartı
        dr.rounded_rectangle([238, 72, 464, 204], radius=18, fill=panel, outline=teal, width=4)
        dr.rounded_rectangle([260, 96, 370, 112], radius=5, fill=cream)
        dr.rounded_rectangle([260, 126, 434, 140], radius=5, fill=teal_l)
        dr.rounded_rectangle([260, 156, 396, 170], radius=5, fill=muted)
        # İndirim yıldız çemberi
        dr.ellipse([392, 34, 476, 118], fill=copper, outline=cream, width=4)
        dr.line([(418, 92), (450, 60)], fill=cream, width=8)
        dr.ellipse([414, 58, 428, 72], fill=cream)
        dr.ellipse([440, 82, 454, 96], fill=cream)

    elif kind == "cod":
        # Kredi kartı + nakit banknot + mutabakat kalkanı
        dr.rounded_rectangle([54, 62, 276, 198], radius=20, fill=teal, outline=teal_l, width=4)
        dr.rectangle([54, 94, 276, 120], fill=(24, 21, 19, 220))
        dr.rounded_rectangle([78, 142, 134, 172], radius=8, fill=amber)
        dr.rounded_rectangle([156, 152, 250, 166], radius=5, fill=cream)
        # Sağda para + onay kalkanı
        dr.rounded_rectangle([312, 128, 464, 206], radius=16, fill=green, outline=cream, width=4)
        dr.ellipse([368, 146, 408, 186], fill=(255, 255, 255, 75), outline=cream, width=4)
        dr.polygon([(388, 36), (448, 56), (442, 114), (388, 152), (334, 114), (328, 56)], fill=copper, outline=cream, width=4)
        dr.line([(366, 94), (382, 110), (414, 74)], fill=cream, width=10, joint="curve")

    elif kind == "claims":
        # Hasarlı koli + büyüteç + iade döngüsü
        dr.rounded_rectangle([66, 78, 224, 208], radius=18, fill=copper, outline=copper_l, width=4)
        dr.line([(96, 108), (194, 178)], fill=crimson, width=10)
        dr.line([(194, 108), (96, 178)], fill=crimson, width=10)
        # Büyüteç
        dr.ellipse([240, 52, 356, 168], fill=(56, 189, 248, 60), outline=cream, width=10)
        dr.line([(342, 154), (386, 198)], fill=amber, width=16)
        # Sağda güvenlik kalkanı
        dr.polygon([(434, 52), (484, 72), (478, 142), (434, 196), (390, 142), (384, 72)], fill=teal, outline=cream, width=4)
        dr.line([(414, 120), (430, 136), (456, 102)], fill=cream, width=9, joint="curve")

    elif kind == "analytics":
        # Çok renkli sütun grafiği + trend çizgisi + SLA halkası
        bars = [(70, 150, copper), (126, 118, amber), (182, 92, teal), (238, 62, green), (294, 106, crimson)]
        for bx, by, col in bars:
            dr.rounded_rectangle([bx, by, bx + 38, 212], radius=8, fill=col)
        dr.line([(89, 134), (145, 102), (201, 78), (257, 48), (313, 86)], fill=cream, width=6, joint="curve")
        for px, py in [(89, 134), (145, 102), (201, 78), (257, 48)]:
            dr.ellipse([px - 8, py - 8, px + 8, py + 8], fill=amber, outline=cream, width=3)
        # SLA halka göstergesi
        cx, cy = 418, 130
        dr.ellipse([cx - 58, cy - 58, cx + 58, cy + 58], outline=panel, width=18)
        dr.arc([cx - 58, cy - 58, cx + 58, cy + 58], start=-90, end=215, fill=green, width=18)
        dr.ellipse([cx - 20, cy - 20, cx + 20, cy + 20], fill=copper)

    elif kind == "calendar":
        # Takvim + bakım saat/uyarı rozeti
        dr.rounded_rectangle([62, 52, 294, 216], radius=18, fill=panel, outline=amber, width=4)
        dr.rounded_rectangle([62, 52, 294, 98], radius=16, fill=copper)
        for rx in (112, 244):
            dr.rounded_rectangle([rx - 10, 34, rx + 10, 68], radius=8, fill=cream)
        for gy in (118, 152, 184):
            for gx in (88, 138, 188, 238):
                col = green if (gx == 188 and gy == 152) else (crimson if (gx == 238 and gy == 118) else muted)
                dr.rounded_rectangle([gx, gy, gx + 30, gy + 20], radius=6, fill=col)
        # Saat rozeti
        cx, cy = 406, 134
        dr.ellipse([cx - 60, cy - 60, cx + 60, cy + 60], fill=panel, outline=teal, width=8)
        dr.line([(cx, cy - 34), (cx, cy), (cx + 28, cy + 16)], fill=cream, width=10, joint="curve")
        dr.ellipse([cx + 24, cy - 62, cx + 64, cy - 22], fill=amber, outline=cream, width=3)

    elif kind == "fleet":
        # İki araçlı filo + kapasite doluluk çubuğu
        dr.rounded_rectangle([46, 98, 206, 178], radius=14, fill=teal, outline=teal_l, width=4)
        dr.polygon([(212, 118), (254, 118), (274, 146), (274, 178), (212, 178)], fill=panel, outline=teal_l)
        for cx in (88, 240):
            dr.ellipse([cx - 20, 160, cx + 20, 200], fill=(24, 21, 19, 255), outline=cream, width=4)
        # Kapasite göstergesi
        dr.rounded_rectangle([308, 54, 474, 206], radius=18, fill=panel, outline=copper, width=4)
        for idx, (pct, col) in enumerate([(0.82, green), (0.64, amber), (0.94, crimson)]):
            yy = 82 + idx * 38
            dr.rounded_rectangle([328, yy, 454, yy + 18], radius=8, fill=(28, 24, 21, 255))
            dr.rounded_rectangle([328, yy, int(328 + 126 * pct), yy + 18], radius=8, fill=col)

    elif kind == "branches":
        # Merkez hub binası + 4 bağlı bölge düğümü
        hub = (260, 130)
        pts = [(94, 72), (108, 194), (424, 76), (414, 194)]
        for pt in pts:
            dr.line([hub, pt], fill=teal_l, width=6)
            dr.ellipse([pt[0] - 24, pt[1] - 24, pt[0] + 24, pt[1] + 24], fill=panel, outline=amber, width=4)
            dr.ellipse([pt[0] - 10, pt[1] - 10, pt[0] + 10, pt[1] + 10], fill=copper)
        dr.ellipse([hub[0] - 58, hub[1] - 58, hub[0] + 58, hub[1] + 58], fill=copper, outline=cream, width=5)
        dr.rounded_rectangle([hub[0] - 26, hub[1] - 24, hub[0] + 26, hub[1] + 26], radius=8, fill=cream)
        dr.rectangle([hub[0] - 8, hub[1] + 4, hub[0] + 8, hub[1] + 26], fill=copper)

    else:  # admin
        # Güvenlik kalkanı + veritabanı silindiri + sistem göstergesi
        dr.polygon([(148, 44), (224, 70), (214, 152), (148, 214), (82, 152), (72, 70)], fill=copper, outline=cream, width=5)
        dr.line([(122, 128), (144, 150), (182, 102)], fill=cream, width=12, joint="curve")
        # Veritabanı silindiri
        for dy in (152, 114, 76):
            dr.rounded_rectangle([278, dy, 456, dy + 42], radius=16, fill=panel, outline=teal_l, width=4)
            dr.ellipse([424, dy + 14, 440, dy + 30], fill=green if dy < 140 else amber)

    img.resize((260, 130), Image.LANCZOS).save(path, format="PNG")


class AssetManager:
    """`assets/` klasöründeki görselleri yöneten ve CTkImage nesnelerini bellek içinde önbellekleyen sınıf."""

    def __init__(self, base_dir: Optional[str] = None):
        self.base_dir = base_dir or BASE_DIR
        self.assets_dir = os.path.join(self.base_dir, "assets")
        self._bundle_dir = (
            os.path.join(getattr(sys, "_MEIPASS", self.base_dir), "assets")
            if getattr(sys, "frozen", False)
            else self.assets_dir
        )
        self._pil_cache: Dict[str, Image.Image] = {}
        self._ctk_cache: Dict[Tuple[str, str, int, int], object] = {}
        self.ensure_assets()

    def _resolve_path(self, filename: str) -> str:
        user_p = os.path.join(self.assets_dir, filename)
        if os.path.exists(user_p):
            return user_p
        return os.path.join(self._bundle_dir, filename)

    def ensure_assets(self, force_regenerate: bool = False) -> str:
        """Eksik görselleri Pillow ile otomatik üretir; kullanıcının koyduğu mevcut PNG'lere dokunmaz."""
        os.makedirs(self.assets_dir, exist_ok=True)
        generators = {
            "banner_dark.png": lambda p: _gen_banner(p, dark=True),
            "banner_light.png": lambda p: _gen_banner(p, dark=False),
            "hero_truck.png": _gen_hero_truck,
            "illus_route.png": _gen_illus_route,
            "illus_package.png": _gen_illus_package,
            "illus_tracking.png": lambda p: _gen_page_illus(p, "tracking"),
            "illus_scanner.png": lambda p: _gen_page_illus(p, "scanner"),
            "illus_courier.png": lambda p: _gen_page_illus(p, "courier"),
            "illus_voyage.png": lambda p: _gen_page_illus(p, "voyage"),
            "illus_corporate.png": lambda p: _gen_page_illus(p, "corporate"),
            "illus_cod.png": lambda p: _gen_page_illus(p, "cod"),
            "illus_claims.png": lambda p: _gen_page_illus(p, "claims"),
            "illus_analytics.png": lambda p: _gen_page_illus(p, "analytics"),
            "illus_calendar.png": lambda p: _gen_page_illus(p, "calendar"),
            "illus_fleet.png": lambda p: _gen_page_illus(p, "fleet"),
            "illus_branches.png": lambda p: _gen_page_illus(p, "branches"),
            "illus_admin.png": lambda p: _gen_page_illus(p, "admin"),
            "icon_total.png": lambda p: _gen_kpi_icon(p, "total"),
            "icon_transit.png": lambda p: _gen_kpi_icon(p, "transit"),
            "icon_delivery.png": lambda p: _gen_kpi_icon(p, "delivery"),
            "icon_delivered.png": lambda p: _gen_kpi_icon(p, "delivered"),
            "icon_delayed.png": lambda p: _gen_kpi_icon(p, "delayed"),
            "icon_revenue.png": lambda p: _gen_kpi_icon(p, "revenue"),
        }
        for fname, fn in generators.items():
            fpath = os.path.join(self.assets_dir, fname)
            if force_regenerate or not os.path.exists(fpath):
                try:
                    fn(fpath)
                except Exception:
                    pass

        readme_p = os.path.join(self.assets_dir, "OKU_BENI.txt")
        if not os.path.exists(readme_p):
            lines = [
                "KARAGÖZ EXPRESS — GÖRSEL VE İKON KLASÖRÜ (assets/)",
                "=" * 60,
                "Bu klasördeki herhangi bir PNG dosyasını kendi görselinizle",
                "değiştirdiğinizde uygulama otomatik olarak sizin görselinizi kullanır.",
                "Program mevcut dosyaların üzerine yazmaz.\n",
            ]
            for fn, desc in ASSET_SPECS.items():
                lines.append(f"• {fn:20s} : {desc}")
            try:
                with open(readme_p, "w", encoding="utf-8") as f:
                    f.write("\n".join(lines) + "\n")
            except OSError:
                pass
        return self.assets_dir

    def _load_pil(self, filename: str) -> Image.Image:
        if filename not in self._pil_cache:
            path = self._resolve_path(filename)
            if not os.path.exists(path):
                self.ensure_assets()
                path = self._resolve_path(filename)
            with Image.open(path) as im:
                self._pil_cache[filename] = im.convert("RGBA")
        return self._pil_cache[filename]

    def get_image(self, filename: str, size: Tuple[int, int]):
        import customtkinter as ctk
        w, h = max(8, int(size[0])), max(8, int(size[1]))
        key = (filename, filename, w, h)
        if key not in self._ctk_cache:
            pil_im = self._load_pil(filename)
            self._ctk_cache[key] = ctk.CTkImage(light_image=pil_im, dark_image=pil_im, size=(w, h))
        return self._ctk_cache[key]

    def get_themed_image(self, light_filename: str, dark_filename: str, size: Tuple[int, int]):
        import customtkinter as ctk
        w, h = max(8, int(size[0])), max(8, int(size[1]))
        key = (light_filename, dark_filename, w, h)
        if key not in self._ctk_cache:
            im_l = self._load_pil(light_filename)
            im_d = self._load_pil(dark_filename)
            self._ctk_cache[key] = ctk.CTkImage(light_image=im_l, dark_image=im_d, size=(w, h))
        return self._ctk_cache[key]

    def get_banner(self, width: int = 1080, height: int = 165):
        # Boyutu 40px adımlarına yuvarlayarak yeniden boyutlandırmada önbellek isabetini artır
        rw = max(560, int(round(width / 40.0) * 40))
        rh = max(130, int(round(height / 10.0) * 10))
        return self.get_themed_image("banner_light.png", "banner_dark.png", (rw, rh))

    def clear_cache(self) -> None:
        self._pil_cache.clear()
        self._ctk_cache.clear()
