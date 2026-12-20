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

import customtkinter as ctk
from PIL import Image, ImageDraw

from database import BASE_DIR, TURKEY_OUTLINE

ASSET_SPECS = {
    "banner_dark.png": "Ana sayfa koyu tema karşılama banner arka planı (1280x210)",
    "banner_light.png": "Ana sayfa açık tema karşılama banner arka planı (1280x210)",
    "hero_truck.png": "Ana sayfa karşılama kargo kamyonu illüstrasyonu (360x180, şeffaf PNG)",
    "illus_route.png": "Türkiye rota & aktarma ağı illüstrasyonu (260x130, şeffaf PNG)",
    "illus_package.png": "Güvenli teslimat & barkodlu koli illüstrasyonu (220x130, şeffaf PNG)",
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
        self._ctk_cache: Dict[Tuple[str, str, int, int], ctk.CTkImage] = {}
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

    def get_image(self, filename: str, size: Tuple[int, int]) -> ctk.CTkImage:
        w, h = max(8, int(size[0])), max(8, int(size[1]))
        key = (filename, filename, w, h)
        if key not in self._ctk_cache:
            pil_im = self._load_pil(filename)
            self._ctk_cache[key] = ctk.CTkImage(light_image=pil_im, dark_image=pil_im, size=(w, h))
        return self._ctk_cache[key]

    def get_themed_image(self, light_filename: str, dark_filename: str, size: Tuple[int, int]) -> ctk.CTkImage:
        w, h = max(8, int(size[0])), max(8, int(size[1]))
        key = (light_filename, dark_filename, w, h)
        if key not in self._ctk_cache:
            im_l = self._load_pil(light_filename)
            im_d = self._load_pil(dark_filename)
            self._ctk_cache[key] = ctk.CTkImage(light_image=im_l, dark_image=im_d, size=(w, h))
        return self._ctk_cache[key]

    def get_banner(self, width: int = 1080, height: int = 165) -> ctk.CTkImage:
        # Boyutu 40px adımlarına yuvarlayarak yeniden boyutlandırmada önbellek isabetini artır
        rw = max(560, int(round(width / 40.0) * 40))
        rh = max(130, int(round(height / 10.0) * 10))
        return self.get_themed_image("banner_light.png", "banner_dark.png", (rw, rh))

    def clear_cache(self) -> None:
        self._pil_cache.clear()
        self._ctk_cache.clear()
