#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
turkey_map.py - Gerçek 81 İl Sınırlı Yüksek Çözünürlüklü Türkiye Haritası Motoru
`assets/turkey_provinces.geojson` (81 ilin gerçek idari sınırları) dosyasını bellek içinde
önbellekleyerek Matplotlib üzerine pürüzsüz, keskin, kıyı şeridi ve 81 il sınırlı haritalar çizer.
Dosya silinirse açık GeoJSON kaynağından otomatik indirir; internet yoksa yedek poligona düşer.
"""

import json
import os
import sys
import urllib.request
from typing import Any, Dict, List, Optional, Tuple

from matplotlib.collections import PatchCollection
from matplotlib.patches import Polygon as MplPolygon

from cities_tr import HUB_EDGES, TURKEY_CITIES, TURKEY_OUTLINE
from database import BASE_DIR

GEOJSON_REMOTE_URL = "https://raw.githubusercontent.com/cihadturhan/tr-geojson/master/geo/tr-cities-utf8.json"
_ALIAS = {"Afyon": "Afyonkarahisar", "İçel": "Mersin", "Hakkâri": "Hakkari"}

# Bellek içi önbellek: {il_adi: [ring_coords_list, ...]}
_PROVINCE_RINGS_CACHE: Optional[Dict[str, List[List[Tuple[float, float]]]]] = None


def _geojson_paths() -> Tuple[str, str]:
    user_p = os.path.join(BASE_DIR, "assets", "turkey_provinces.geojson")
    bundle_p = (
        os.path.join(getattr(sys, "_MEIPASS", BASE_DIR), "assets", "turkey_provinces.geojson")
        if getattr(sys, "frozen", False)
        else user_p
    )
    return user_p, bundle_p


def _download_geojson(target_path: str) -> bool:
    try:
        os.makedirs(os.path.dirname(target_path), exist_ok=True)
        req = urllib.request.Request(GEOJSON_REMOTE_URL, headers={"User-Agent": "KaragozExpress/1.0"})
        with urllib.request.urlopen(req, timeout=8) as r:
            raw = r.read().decode("utf-8")
        gj = json.loads(raw)
        if len(gj.get("features", [])) < 70:
            return False
        for ft in gj["features"]:
            nm = _ALIAS.get(ft.get("properties", {}).get("name", ""), ft.get("properties", {}).get("name", ""))
            ft["properties"]["name"] = nm
        with open(target_path, "w", encoding="utf-8") as f:
            json.dump(gj, f, ensure_ascii=False, separators=(",", ":"))
        return True
    except Exception:
        return False


def load_turkey_provinces_geometry(allow_download: bool = True) -> Dict[str, List[List[Tuple[float, float]]]]:
    """81 ilin GeoJSON çokgen halkalarını yükler ve bellek içinde önbellekler."""
    global _PROVINCE_RINGS_CACHE
    if _PROVINCE_RINGS_CACHE is not None:
        return _PROVINCE_RINGS_CACHE

    user_p, bundle_p = _geojson_paths()
    src = user_p if os.path.exists(user_p) else (bundle_p if os.path.exists(bundle_p) else "")
    if not src and allow_download:
        if _download_geojson(user_p):
            src = user_p

    rings_map: Dict[str, List[List[Tuple[float, float]]]] = {}
    if src and os.path.exists(src):
        try:
            with open(src, "r", encoding="utf-8") as f:
                gj = json.load(f)
            for ft in gj.get("features", []):
                nm = _ALIAS.get(ft.get("properties", {}).get("name", ""), ft.get("properties", {}).get("name", ""))
                geom = ft.get("geometry") or {}
                gtype = geom.get("type")
                coords = geom.get("coordinates") or []
                poly_rings: List[List[Tuple[float, float]]] = []
                if gtype == "Polygon" and coords:
                    poly_rings.append([(float(pt[0]), float(pt[1])) for pt in coords[0]])
                elif gtype == "MultiPolygon":
                    for poly in coords:
                        if poly and poly[0]:
                            poly_rings.append([(float(pt[0]), float(pt[1])) for pt in poly[0]])
                if nm and poly_rings:
                    rings_map[nm] = poly_rings
        except Exception:
            rings_map = {}

    _PROVINCE_RINGS_CACHE = rings_map
    return rings_map


def curved_arc_xy(lon1: float, lat1: float, lon2: float, lat2: float, bend: float = 0.14, steps: int = 24) -> Tuple[List[float], List[float]]:
    """İki şehir arasında estetik parabolik/Bezier rota yayı üretir."""
    mx, my = (lon1 + lon2) / 2.0, (lat1 + lat2) / 2.0
    dx, dy = lon2 - lon1, lat2 - lat1
    dist = (dx * dx + dy * dy) ** 0.5
    if dist < 0.01:
        return [lon1, lon2], [lat1, lat2]
    # Kuzeye doğru hafif kavis ver
    nx, ny = -dy / dist, dx / dist
    if ny < 0:
        nx, ny = -nx, -ny
    cx = mx + nx * dist * bend
    cy = my + ny * dist * bend
    xs, ys = [], []
    for i in range(steps + 1):
        t = i / steps
        u = 1.0 - t
        xs.append(u * u * lon1 + 2 * u * t * cx + t * t * lon2)
        ys.append(u * u * lat1 + 2 * u * t * cy + t * t * lat2)
    return xs, ys


def draw_turkey_provinces_base(
    ax: Any,
    pal: Dict[str, str],
    is_dark: bool,
    highlight_cities: Optional[Dict[str, str]] = None,
    active_counts: Optional[Dict[str, int]] = None,
    show_hub_network: bool = True,
) -> bool:
    """
    81 ilin gerçek sınırlarını Matplotlib eksenine çizer.
    highlight_cities: {il_adi: hex_renk} belirli illeri öne çıkarır.
    active_counts: {il_adi: adet} kargo yoğunluğuna göre hafif ısı tonu uygular.
    GeoJSON çizildiyse True, yedek siluet çizildiyse False döndürür.
    """
    sea_bg = "#131C26" if is_dark else "#D8E8F4"
    land_base = "#2B2521" if is_dark else "#EFE7DA"
    land_warm = "#3C2D22" if is_dark else "#F6DEC7"
    land_hot = "#52321E" if is_dark else "#F2C6A0"
    border_clr = "#574D45" if is_dark else "#B8ABA0"

    ax.set_facecolor(sea_bg)
    rings_map = load_turkey_provinces_geometry()

    if rings_map:
        patches: List[MplPolygon] = []
        face_colors: List[str] = []
        edge_colors: List[str] = []
        line_widths: List[float] = []
        hl = highlight_cities or {}
        cnts = active_counts or {}

        for city, rings in rings_map.items():
            if city in hl:
                fc, ec, lw = hl[city], "#FFFFFF" if is_dark else "#1C1917", 1.15
            else:
                c_val = cnts.get(city, 0)
                fc = land_hot if c_val >= 3 else (land_warm if c_val >= 1 else land_base)
                ec, lw = border_clr, 0.55
            for ring in rings:
                patches.append(MplPolygon(ring, closed=True))
                face_colors.append(fc)
                edge_colors.append(ec)
                line_widths.append(lw)

        pc = PatchCollection(
            patches,
            facecolors=face_colors,
            edgecolors=edge_colors,
            linewidths=line_widths,
            zorder=1,
            antialiased=True,
        )
        ax.add_collection(pc)
        used_geojson = True
    else:
        ox, oy = [p[0] for p in TURKEY_OUTLINE], [p[1] for p in TURKEY_OUTLINE]
        ax.fill(ox, oy, color=land_base, alpha=0.95, zorder=1)
        ax.plot(ox, oy, color=border_clr, linewidth=1.2, zorder=2)
        used_geojson = False

    if show_hub_network:
        net_clr = "#786B61" if is_dark else "#9A8B7E"
        for u, v, _w in HUB_EDGES:
            if u in TURKEY_CITIES and v in TURKEY_CITIES:
                la1, lo1, _, _ = TURKEY_CITIES[u]
                la2, lo2, _, _ = TURKEY_CITIES[v]
                ax.plot([lo1, lo2], [la1, la2], color=net_clr, linewidth=0.75, linestyle=":", alpha=0.45, zorder=2)

    # Deniz isimleri (zarif filigran)
    sea_txt = "#3E5469" if is_dark else "#7A9BB5"
    ax.text(34.5, 42.32, "KARADENİZ", color=sea_txt, fontsize=7.5, fontweight="bold", ha="center", alpha=0.7, zorder=1)
    ax.text(32.5, 35.62, "AKDENİZ", color=sea_txt, fontsize=7.5, fontweight="bold", ha="center", alpha=0.7, zorder=1)
    ax.text(26.1, 38.6, "EGE", color=sea_txt, fontsize=7.0, fontweight="bold", ha="center", alpha=0.7, zorder=1)

    ax.set_xlim(25.4, 45.2)
    ax.set_ylim(35.3, 42.65)
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_color(pal["border"])
        sp.set_linewidth(0.8)
    return used_geojson
