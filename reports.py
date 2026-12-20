#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
reports.py - Karagöz Express PDF Kargo Etiketi, Dijital İmzalı & Fotoğraflı
PDF Teslimat Tutanağı, Grafikli Yönetici Özet PDF Raporu ve Excel / CSV Modülü.
"""

import csv
import io
import math
import os
import subprocess
import sys
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

import matplotlib
import openpyxl
import qrcode
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from PIL import Image, ImageDraw
from reportlab.graphics.barcode import code128
from reportlab.lib import colors as rl_colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as pdf_canvas

from database import (
    DEFAULT_SETTINGS,
    PAYMENT_TYPES,
    ROLE_ADMIN,
    ROLE_STAFF,
    TURKEY_CITIES,
    DatabaseManager,
    build_route_stops,
    calculate_fee,
    dt_to_iso,
    estimate_eta_iso,
    format_dt_tr,
    format_tl,
    get_delay_or_remaining_text,
    now_iso,
    parse_positive_float,
    tr_lower,
)

_PDF_FONT_READY = False
PDF_REG, PDF_BOLD = "Helvetica", "Helvetica-Bold"


def open_file_os(filepath: str) -> None:
    try:
        if sys.platform.startswith("win"):
            os.startfile(filepath)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", filepath])
        else:
            subprocess.Popen(["xdg-open", filepath])
    except Exception:
        pass


def _ensure_pdf_fonts() -> None:
    global _PDF_FONT_READY, PDF_REG, PDF_BOLD
    if _PDF_FONT_READY:
        return
    mpl_ttf = os.path.join(matplotlib.get_data_path(), "fonts", "ttf")
    for reg_p, bold_p in [
        (r"C:\Windows\Fonts\trebuc.ttf", r"C:\Windows\Fonts\trebucbd.ttf"),
        (os.path.join(mpl_ttf, "DejaVuSans.ttf"), os.path.join(mpl_ttf, "DejaVuSans-Bold.ttf")),
        (r"C:\Windows\Fonts\candara.ttf", r"C:\Windows\Fonts\candarab.ttf"),
    ]:
        if os.path.exists(reg_p) and os.path.exists(bold_p):
            try:
                pdfmetrics.registerFont(TTFont("TRSans", reg_p))
                pdfmetrics.registerFont(TTFont("TRSans-Bold", bold_p))
                PDF_REG, PDF_BOLD = "TRSans", "TRSans-Bold"
                break
            except Exception:
                continue
    _PDF_FONT_READY = True


def _wrap_text(text: str, max_chars: int) -> List[str]:
    lines, cur = [], ""
    for w in (text or "-").split():
        if len(cur) + len(w) + 1 <= max_chars:
            cur = f"{cur} {w}".strip()
        else:
            if cur:
                lines.append(cur)
            cur = w
    return lines + ([cur] if cur else []) or ["-"]


def _make_qr_reader(qr_data: str) -> ImageReader:
    qr = qrcode.QRCode(version=2, box_size=5, border=1)
    qr.add_data(qr_data)
    qr.make(fit=True)
    buf = io.BytesIO()
    qr.make_image(fill_color="black", back_color="white").save(buf, format="PNG")
    buf.seek(0)
    return ImageReader(buf)


def create_sample_signature_png(dest_path: str, signer_name: str = "Alici") -> str:
    """Demo teslimatları için el yazısı görünümünde gerçekçi dijital imza PNG dosyası üretir."""
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    img = Image.new("RGB", (360, 120), (255, 255, 255))
    dr = ImageDraw.Draw(img)
    seed = sum(ord(ch) * (i + 1) for i, ch in enumerate(signer_name or "A")) % 97
    pts: List[Tuple[float, float]] = []
    for i in range(62):
        t = i / 61.0
        x = 28 + t * 295 + 14 * math.sin(t * 14 + seed * 0.1)
        y = 64 + 24 * math.sin(t * (7 + seed % 4) + seed * 0.2) * math.cos(t * 2.1) - 10 * t
        pts.append((max(10, min(350, x)), max(12, min(98, y))))
    for i in range(len(pts) - 1):
        dr.line([pts[i], pts[i + 1]], fill=(18, 42, 84), width=3)
    dr.line([(36, 98), (324, 92)], fill=(18, 42, 84), width=2)
    img.save(dest_path, format="PNG")
    return dest_path


def create_sample_delivery_photo_png(dest_path: str, tracking_no: str, receiver_name: str) -> str:
    """Demo teslimat kanıt fotoğrafı PNG görseli oluşturur."""
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    img = Image.new("RGB", (480, 300), (242, 236, 228))
    dr = ImageDraw.Draw(img)
    dr.rectangle([0, 0, 480, 52], fill=(28, 25, 23))
    dr.rectangle([0, 0, 10, 52], fill=(234, 88, 12))
    dr.text((22, 18), f"KARAGOZ EXPRESS - TESLIMAT KANIT FOTO | {tracking_no}", fill=(253, 186, 116))
    dr.rectangle([135, 86, 345, 236], fill=(196, 152, 106), outline=(92, 64, 40), width=3)
    dr.line([(135, 134), (345, 134)], fill=(92, 64, 40), width=2)
    dr.rectangle([212, 86, 268, 236], fill=(234, 88, 12))
    dr.rectangle([152, 152, 224, 198], fill=(255, 255, 255), outline=(60, 60, 60), width=1)
    dr.text((158, 168), tracking_no[-9:], fill=(28, 25, 23))
    dr.text((24, 262), f"Teslim Alan: {receiver_name.encode('ascii', 'replace').decode('ascii')} | Durum: SAGLAM TESLIM", fill=(22, 101, 52))
    img.save(dest_path, format="PNG")
    return dest_path


def _draw_party_boxes(c, shipment: Dict[str, Any], m: float, y_party: float, party_h: float, half_w: float, specs: List[Tuple[str, str, str]]) -> None:
    for idx, (title, bg, pfx) in enumerate(specs):
        x0 = m + idx * (half_w + 6 * mm)
        c.setFillColor(rl_colors.white); c.setStrokeColor(rl_colors.HexColor("#CBD5E1"))
        c.roundRect(x0, y_party - party_h, half_w, party_h, 3 * mm, fill=1, stroke=1)
        c.setFillColor(rl_colors.HexColor(bg)); c.rect(x0 + 0.5, y_party - 9 * mm, half_w - 1, 8.5 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.HexColor("#0F172A")); c.setFont(PDF_BOLD, 9.5)
        c.drawString(x0 + 4 * mm, y_party - 6.2 * mm, title)
        c.setFont(PDF_BOLD, 10); c.drawString(x0 + 4 * mm, y_party - 15 * mm, shipment[f"{pfx}_ad"][:36])
        c.setFont(PDF_REG, 8.8)
        c.drawString(x0 + 4 * mm, y_party - 21 * mm, f"Tel: {shipment[f'{pfx}_tel']}  |  {shipment[f'{pfx}_il']} / {shipment[f'{pfx}_ilce']}")
        for li, ln in enumerate(_wrap_text(shipment[f"{pfx}_adres"], 42)[:3]):
            c.drawString(x0 + 4 * mm, y_party - (27 + li * 4.5) * mm, ln)


def generate_shipping_label_pdf(shipment: Dict[str, Any], stops: List[Dict[str, Any]], filepath: str, settings: Optional[Dict[str, str]] = None) -> None:
    _ensure_pdf_fonts()
    cfg = settings or DEFAULT_SETTINGS
    company = cfg.get("firma_adi", DEFAULT_SETTINGS["firma_adi"]).strip() or DEFAULT_SETTINGS["firma_adi"]
    subtitle = cfg.get("firma_alt_baslik", DEFAULT_SETTINGS["firma_alt_baslik"]).strip() or DEFAULT_SETTINGS["firma_alt_baslik"]
    c = pdf_canvas.Canvas(filepath, pagesize=A4)
    w, h, m = A4[0], A4[1], 14 * mm

    c.setFillColor(rl_colors.HexColor("#1C1917")); c.roundRect(m, h - 36 * mm, w - 2 * m, 24 * mm, 4 * mm, fill=1, stroke=0)
    c.setFillColor(rl_colors.HexColor("#EA580C")); c.rect(m, h - 36 * mm, 4 * mm, 24 * mm, fill=1, stroke=0)
    c.setFillColor(rl_colors.white); c.setFont(PDF_BOLD, 15.5); c.drawString(m + 8 * mm, h - 22 * mm, company[:40])
    c.setFont(PDF_REG, 9); c.setFillColor(rl_colors.HexColor("#FDBA74")); c.drawString(m + 8 * mm, h - 29 * mm, subtitle[:52])
    c.setFillColor(rl_colors.white); c.setFont(PDF_BOLD, 13); c.drawRightString(w - m - 6 * mm, h - 21.5 * mm, shipment["takip_no"])
    c.setFont(PDF_REG, 8.5); c.setFillColor(rl_colors.HexColor("#D6CFC7"))
    c.drawRightString(w - m - 6 * mm, h - 29 * mm, f"Tarih: {format_dt_tr(now_iso())}  |  Durum: {shipment['durum']}")

    y_top, box_h = h - 41 * mm, 36 * mm
    c.setStrokeColor(rl_colors.HexColor("#DED6CA")); c.setFillColor(rl_colors.HexColor("#FBF7F0"))
    c.roundRect(m, y_top - box_h, w - 2 * m, box_h, 3 * mm, fill=1, stroke=1)
    code128.Code128(shipment["takip_no"], barHeight=17 * mm, barWidth=0.45 * mm).drawOn(c, m + 6 * mm, y_top - 24 * mm)
    c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(PDF_BOLD, 9.5)
    c.drawString(m + 8 * mm, y_top - 31 * mm, f"TAKİP NO: {shipment['takip_no']}")

    oc = TURKEY_CITIES.get(shipment["gonderici_il"], (0, 0, "", "00"))[3]
    dc = TURKEY_CITIES.get(shipment["alici_il"], (0, 0, "", "00"))[3]
    c.setFont(PDF_BOLD, 11.5); c.drawCentredString(w / 2 + 12 * mm, y_top - 12 * mm, f"{oc} {shipment['gonderici_il'].upper()}  →  {dc} {shipment['alici_il'].upper()}")
    c.setFont(PDF_REG, 8.5); c.setFillColor(rl_colors.HexColor("#57534E"))
    c.drawCentredString(w / 2 + 12 * mm, y_top - 19 * mm, f"Mesafe: {shipment['mesafe_km']:.0f} km  |  {shipment['agirlik']} kg  |  {shipment['desi']} desi")
    c.drawCentredString(w / 2 + 12 * mm, y_top - 25.5 * mm, f"{shipment['odeme_turu']}  |  Ücret: {format_tl(float(shipment['ucret']))}")
    if shipment.get("teslim_kodu"):
        c.setFont(PDF_BOLD, 8.5); c.setFillColor(rl_colors.HexColor("#C2410C"))
        c.drawCentredString(w / 2 + 12 * mm, y_top - 31.5 * mm, f"Alıcı Teslim Kodu (PIN): {shipment['teslim_kodu']}")
    qr_data = f"FIRMA:{company}\nTAKIP:{shipment['takip_no']}\nROTA:{shipment['gonderici_il']}->{shipment['alici_il']}\nALICI:{shipment['alici_ad']} ({shipment['alici_tel']})\nETA:{format_dt_tr(shipment['tahmini_teslimat'])}"
    c.drawImage(_make_qr_reader(qr_data), w - m - 33 * mm, y_top - box_h + 3 * mm, width=30 * mm, height=30 * mm)

    y_party, party_h, half_w = y_top - box_h - 6 * mm, 44 * mm, (w - 2 * m - 6 * mm) / 2
    _draw_party_boxes(c, shipment, m, y_party, party_h, half_w, [("GÖNDERİCİ BİLGİLERİ", "#FFEDD5", "gonderici"), ("ALICI BİLGİLERİ", "#CCFBF1", "alici")])

    y_ops, ops_h = y_party - party_h - 6 * mm, 34 * mm
    c.setFillColor(rl_colors.HexColor("#FBF7F0")); c.setStrokeColor(rl_colors.HexColor("#DED6CA"))
    c.roundRect(m, y_ops - ops_h, w - 2 * m, ops_h, 3 * mm, fill=1, stroke=1)
    c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(PDF_BOLD, 9.5)
    c.drawString(m + 4 * mm, y_ops - 6.5 * mm, "SEVKİYAT, ARAÇ VE ÖZEL TAŞIMA BİLGİLERİ")
    c.setFont(PDF_REG, 8.8)
    c.drawString(m + 4 * mm, y_ops - 13 * mm, f"Mevcut Konum: {shipment['mevcut_il']} - {shipment['mevcut_sube']}")
    c.drawString(m + 4 * mm, y_ops - 19 * mm, f"Araç Plakası: {shipment['arac_plaka'] or '-'}   |   Kurye: {shipment['kurye_adi'] or '-'}")
    c.drawString(m + 4 * mm, y_ops - 25 * mm, f"Kalkış: {format_dt_tr(shipment['kalkis_zamani'])}   |   Tahmini Teslimat: {format_dt_tr(shipment['tahmini_teslimat'])}")
    c.setFont(PDF_BOLD, 8.8); c.setFillColor(rl_colors.HexColor("#BE123C") if shipment["ozel_etiketler"] else rl_colors.HexColor("#44403C"))
    c.drawString(m + 4 * mm, y_ops - 31 * mm, f"Özel Etiket: {shipment['ozel_etiketler'] or 'Standart'}   |   Not: {(shipment['ozel_not'] or '-')[:55]}")

    y_rt = y_ops - ops_h - 7 * mm
    c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(PDF_BOLD, 10); c.drawString(m, y_rt, "PLANLANAN İSTİKAMET VE AKTARMA DURAKLARI")
    yt = y_rt - 5 * mm
    c.setFillColor(rl_colors.HexColor("#292524")); c.rect(m, yt - 7 * mm, w - 2 * m, 7 * mm, fill=1, stroke=0)
    c.setFillColor(rl_colors.white); c.setFont(PDF_BOLD, 8.2)
    for x_off, lbl in [(2, "#"), (10, "İl"), (36, "Şube / Aktarma Merkezi"), (106, "Planlanan Zaman"), (142, "Durum")]:
        c.drawString(m + x_off * mm, yt - 5 * mm, lbl)
    ry = yt - 13 * mm; c.setFont(PDF_REG, 8.2)
    for st in stops[:9]:
        c.setFillColor(rl_colors.HexColor("#F8FAFC") if st["sira_no"] % 2 == 0 else rl_colors.white)
        c.rect(m, ry - 1.5 * mm, w - 2 * m, 6.5 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.HexColor("#0F172A"))
        c.drawString(m + 2 * mm, ry + 0.5 * mm, str(st["sira_no"]))
        c.drawString(m + 10 * mm, ry + 0.5 * mm, st["il"])
        c.drawString(m + 36 * mm, ry + 0.5 * mm, st["sube_adi"][:38])
        c.drawString(m + 106 * mm, ry + 0.5 * mm, format_dt_tr(st["planlanan_zaman"]))
        c.drawString(m + 142 * mm, ry + 0.5 * mm, st["durak_durumu"])
        ry -= 6.5 * mm

    sig_y, sig_h, sig_w = 22 * mm, 26 * mm, (w - 2 * m - 8 * mm) / 3
    for idx, title in enumerate(["TESLİM EDEN KURYE", "TESLİM ALAN (ALICI)", "ŞUBE ONAY / KAŞE"]):
        sx = m + idx * (sig_w + 4 * mm)
        c.setStrokeColor(rl_colors.HexColor("#94A3B8")); c.setFillColor(rl_colors.white)
        c.roundRect(sx, sig_y, sig_w, sig_h, 2.5 * mm, fill=1, stroke=1)
        c.setFillColor(rl_colors.HexColor("#334155")); c.setFont(PDF_BOLD, 8.2)
        c.drawCentredString(sx + sig_w / 2, sig_y + sig_h - 6 * mm, title)
        c.setFont(PDF_REG, 7.5)
        c.drawString(sx + 3 * mm, sig_y + 11 * mm, "Ad Soyad:")
        c.drawString(sx + 3 * mm, sig_y + 4 * mm, "Tarih / İmza:")
    c.setFillColor(rl_colors.HexColor("#64748B")); c.setFont(PDF_REG, 7.5)
    c.drawCentredString(w / 2, 12 * mm, f"Bu belge {company} Masaüstü Kargo Takip Sistemi tarafından elektronik olarak oluşturulmuştur.")
    c.save()


def generate_delivery_receipt_pdf(
    shipment: Dict[str, Any], stops: List[Dict[str, Any]], history: List[Dict[str, Any]],
    filepath: str, settings: Optional[Dict[str, str]] = None,
) -> None:
    """4 haneli PIN, gerçek dijital imza PNG görseli ve isteğe bağlı teslimat fotoğrafı ile PDF Teslimat Tutanağı üretir."""
    _ensure_pdf_fonts()
    cfg = settings or DEFAULT_SETTINGS
    company = cfg.get("firma_adi", DEFAULT_SETTINGS["firma_adi"]).strip() or DEFAULT_SETTINGS["firma_adi"]
    c = pdf_canvas.Canvas(filepath, pagesize=A4)
    w, h, m = A4[0], A4[1], 14 * mm

    c.setFillColor(rl_colors.HexColor("#134E4A")); c.roundRect(m, h - 35 * mm, w - 2 * m, 23 * mm, 4 * mm, fill=1, stroke=0)
    c.setFillColor(rl_colors.HexColor("#EA580C")); c.rect(m, h - 35 * mm, 4 * mm, 23 * mm, fill=1, stroke=0)
    c.setFillColor(rl_colors.white); c.setFont(PDF_BOLD, 15); c.drawString(m + 8 * mm, h - 21.5 * mm, f"{company[:34]} — TESLİMAT TUTANAĞI")
    c.setFont(PDF_REG, 8.8); c.setFillColor(rl_colors.HexColor("#99F6E4"))
    c.drawString(m + 8 * mm, h - 28.5 * mm, "4 HANELİ PIN + DİJİTAL İMZA DOĞRULAMALI RESMİ TESLİM BELGESİ")
    c.setFillColor(rl_colors.white); c.setFont(PDF_BOLD, 12.5); c.drawRightString(w - m - 6 * mm, h - 21.5 * mm, shipment["takip_no"])
    c.setFont(PDF_REG, 8.5); c.drawRightString(w - m - 6 * mm, h - 28.5 * mm, f"Tutanak: {format_dt_tr(now_iso())}")

    y_top, box_h = h - 41 * mm, 38 * mm
    c.setFillColor(rl_colors.HexColor("#ECFDF5")); c.setStrokeColor(rl_colors.HexColor("#10B981"))
    c.roundRect(m, y_top - box_h, w - 2 * m, box_h, 3 * mm, fill=1, stroke=1)
    c.setFillColor(rl_colors.HexColor("#065F46")); c.setFont(PDF_BOLD, 11.2)
    c.drawString(m + 5 * mm, y_top - 8.5 * mm, "✔  TESLİMAT DOĞRULANDI VE TAMAMLANDI")
    c.setFillColor(rl_colors.HexColor("#0F172A")); c.setFont(PDF_REG, 9)
    alan = shipment.get("teslim_alan_ad") or shipment["alici_ad"]
    pin = shipment.get("teslim_kodu") or "-"
    teslim_t = format_dt_tr(shipment.get("teslim_zamani") or now_iso())
    sig_path = shipment.get("imza_yolu") or ""
    photo_path = shipment.get("teslim_foto_yolu") or ""
    has_sig, has_photo = bool(sig_path and os.path.exists(sig_path)), bool(photo_path and os.path.exists(photo_path))
    c.drawString(m + 5 * mm, y_top - 15.5 * mm, f"Teslim Alan Kişi: {alan}   |   Dijital İmza: {'Mevcut ✔' if has_sig else 'Yok'}")
    c.drawString(m + 5 * mm, y_top - 21.5 * mm, f"Doğrulanan Teslim Kodu (PIN): {pin}   |   Teslim Zamanı: {teslim_t}")
    c.drawString(m + 5 * mm, y_top - 27.5 * mm, f"Teslim Eden Kurye: {shipment['kurye_adi'] or '-'}   |   Araç: {shipment['arac_plaka'] or '-'}")
    c.drawString(m + 5 * mm, y_top - 33.5 * mm, f"Ödeme: {shipment['odeme_turu']} ({format_tl(float(shipment['ucret']))})   |   Paket: {shipment['agirlik']} kg / {shipment['desi']} desi")
    qr_data = f"TUTANAK:{shipment['takip_no']}\nTESLIM_ALAN:{alan}\nPIN:{pin}\nZAMAN:{teslim_t}\nIMZA:{'EVET' if has_sig else 'HAYIR'}"
    c.drawImage(_make_qr_reader(qr_data), w - m - 33 * mm, y_top - box_h + 4 * mm, width=29 * mm, height=29 * mm)

    y_party, party_h, half_w = y_top - box_h - 5 * mm, 40 * mm, (w - 2 * m - 6 * mm) / 2
    _draw_party_boxes(c, shipment, m, y_party, party_h, half_w, [("GÖNDERİCİ", "#FFEDD5", "gonderici"), ("ALICI", "#CCFBF1", "alici")])

    y_hist = y_party - party_h - 7 * mm
    c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(PDF_BOLD, 9.8); c.drawString(m, y_hist, "KARGO HAREKET VE TESLİMAT ZAMAN ÇİZELGESİ")
    yt = y_hist - 4.5 * mm
    c.setFillColor(rl_colors.HexColor("#292524")); c.rect(m, yt - 6.5 * mm, w - 2 * m, 6.5 * mm, fill=1, stroke=0)
    c.setFillColor(rl_colors.white); c.setFont(PDF_BOLD, 8)
    for x_off, lbl in [(2, "Tarih-Saat"), (34, "Durum"), (76, "Şube / Aktarma"), (134, "Açıklama")]:
        c.drawString(m + x_off * mm, yt - 4.6 * mm, lbl)
    ry = yt - 12 * mm; c.setFont(PDF_REG, 7.6)
    for idx, ev in enumerate(history[-8:]):
        c.setFillColor(rl_colors.HexColor("#F8FAFC") if idx % 2 == 0 else rl_colors.white)
        c.rect(m, ry - 1.5 * mm, w - 2 * m, 5.8 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.HexColor("#0F172A"))
        c.drawString(m + 2 * mm, ry + 0.5 * mm, format_dt_tr(ev["zaman"]))
        c.drawString(m + 34 * mm, ry + 0.5 * mm, ev["durum"][:24])
        c.drawString(m + 76 * mm, ry + 0.5 * mm, ev["sube"][:32])
        c.drawString(m + 134 * mm, ry + 0.5 * mm, (ev.get("aciklama") or "-")[:32])
        ry -= 5.8 * mm

    # Barkod + Beyan + (Varsa) Teslimat Kanıt Fotoğrafı
    code128.Code128(shipment["takip_no"], barHeight=12 * mm, barWidth=0.40 * mm).drawOn(c, m, 62 * mm)
    c.setFillColor(rl_colors.HexColor("#334155")); c.setFont(PDF_REG, 7.8)
    c.drawString(m, 57.5 * mm, f"Gönderinin eksiksiz ve sağlam teslim edildiğini beyan ederiz. PIN: {pin} | Durak: {len(stops)}")
    if has_photo:
        px, py, pw, ph = w - m - 44 * mm, 55 * mm, 44 * mm, 26 * mm
        c.setStrokeColor(rl_colors.HexColor("#CBD5E1")); c.setFillColor(rl_colors.white)
        c.roundRect(px, py, pw, ph, 2 * mm, fill=1, stroke=1)
        try:
            c.drawImage(ImageReader(photo_path), px + 1.5 * mm, py + 4.5 * mm, width=pw - 3 * mm, height=ph - 6 * mm, preserveAspectRatio=True, anchor="c")
        except Exception:
            pass
        c.setFillColor(rl_colors.HexColor("#475569")); c.setFont(PDF_BOLD, 6.8)
        c.drawCentredString(px + pw / 2, py + 1.3 * mm, "TESLİMAT KANIT FOTOĞRAFI")

    # İmza Blokları (Sağ kutuda GERÇEK DİJİTAL İMZA GÖRSELİ!)
    sig_y, sig_h, sig_w = 18 * mm, 34 * mm, (w - 2 * m - 6 * mm) / 2
    for idx, (title, person) in enumerate([("TESLİM EDEN KURYE", shipment["kurye_adi"] or "-"), ("TESLİM ALAN (DİJİTAL İMZA)", alan)]):
        sx = m + idx * (sig_w + 6 * mm)
        c.setStrokeColor(rl_colors.HexColor("#10B981") if (idx == 1 and has_sig) else rl_colors.HexColor("#94A3B8"))
        c.setFillColor(rl_colors.white)
        c.roundRect(sx, sig_y, sig_w, sig_h, 2.5 * mm, fill=1, stroke=1)
        c.setFillColor(rl_colors.HexColor("#0F172A")); c.setFont(PDF_BOLD, 8.3)
        c.drawCentredString(sx + sig_w / 2, sig_y + sig_h - 5.5 * mm, title)
        c.setFont(PDF_REG, 7.8)
        c.drawString(sx + 4 * mm, sig_y + sig_h - 10.5 * mm, f"Ad Soyad: {person[:34]}")
        if idx == 1 and has_sig:
            try:
                c.drawImage(ImageReader(sig_path), sx + 6 * mm, sig_y + 6.5 * mm, width=sig_w - 12 * mm, height=15.5 * mm, preserveAspectRatio=True, anchor="c", mask="auto")
            except Exception:
                pass
            c.setFillColor(rl_colors.HexColor("#047857")); c.setFont(PDF_BOLD, 7.2)
            c.drawString(sx + 4 * mm, sig_y + 2.2 * mm, f"✔ Dijital İmza Onaylı • {teslim_t}")
        else:
            c.drawString(sx + 4 * mm, sig_y + 5 * mm, f"Tarih / İmza: {teslim_t}")

    c.setFillColor(rl_colors.HexColor("#64748B")); c.setFont(PDF_REG, 7.5)
    c.drawCentredString(w / 2, 10 * mm, f"{company} — Resmi Elektronik Teslimat Tutanağı")
    c.save()


def _fig_to_reader(fig: Figure) -> ImageReader:
    buf = io.BytesIO()
    FigureCanvasAgg(fig).print_png(buf)
    buf.seek(0)
    return ImageReader(buf)


def generate_executive_summary_pdf(db: DatabaseManager, filepath: str, settings: Optional[Dict[str, str]] = None) -> None:
    """Şube/Kurye SLA Performans Karnesi, 60 günlük trend grafikleri ve finansal özet içeren 2 sayfalık Yönetici Özet PDF Raporu."""
    from analytics import compute_branch_courier_scorecards, compute_performance_metrics
    from enterprise import EnterpriseManager

    _ensure_pdf_fonts()
    cfg = settings or DEFAULT_SETTINGS
    company = cfg.get("firma_adi", DEFAULT_SETTINGS["firma_adi"]).strip() or DEFAULT_SETTINGS["firma_adi"]
    stats = db.get_dashboard_stats()
    perf = compute_performance_metrics(db)
    cards = compute_branch_courier_scorecards(db)
    csum = cards["summary"]
    ent = EnterpriseManager(db)
    cod_sum = ent.get_cod_summary()
    corps = ent.get_all_corporate_customers()
    voyages = ent.get_all_voyages()
    claims = ent.get_all_claims()

    c = pdf_canvas.Canvas(filepath, pagesize=A4)
    w, h, m = A4[0], A4[1], 14 * mm

    def _draw_header(sub_title: str, page_txt: str):
        c.setFillColor(rl_colors.HexColor("#1C1917")); c.roundRect(m, h - 34 * mm, w - 2 * m, 22 * mm, 4 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.HexColor("#EA580C")); c.rect(m, h - 34 * mm, 4 * mm, 22 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.white); c.setFont(PDF_BOLD, 14.5); c.drawString(m + 8 * mm, h - 21 * mm, f"{company[:32]} — YÖNETİCİ ÖZET RAPORU")
        c.setFont(PDF_REG, 8.6); c.setFillColor(rl_colors.HexColor("#FDBA74")); c.drawString(m + 8 * mm, h - 28 * mm, sub_title)
        c.setFillColor(rl_colors.white); c.setFont(PDF_BOLD, 9); c.drawRightString(w - m - 6 * mm, h - 21 * mm, page_txt)
        c.setFont(PDF_REG, 8); c.setFillColor(rl_colors.HexColor("#D6CFC7")); c.drawRightString(w - m - 6 * mm, h - 28 * mm, f"Rapor: {format_dt_tr(now_iso())}")

    # ================= SAYFA 1: KPI + TREND & KURYE SLA GRAFİKLERİ + FİNANS =================
    _draw_header("OPERASYONEL PERFORMANS, SLA KARNESİ VE FİNANSAL ÖZET", "Sayfa 1 / 2")

    kpis = [
        ("TOPLAM GÖNDERİ", str(stats["total"]), f"Teslim: {csum['teslim_edilen']}", "#EA580C"),
        ("GENEL SLA BAŞARISI", f"%{csum['genel_sla']:.1f}", f"Gecikmiş Aktif: {stats['delayed_count']}", "#16A34A"),
        ("ORT. TESLİM SÜRESİ", f"{csum['genel_ort_saat']:.1f} sa", f"Ort. Hız: {perf['avg_speed_kmh']} km/s", "#0D9488"),
        ("TOPLAM KARGO GELİRİ", format_tl(stats["total_revenue"]), f"Kurumsal: {len(corps)} firma", "#D97706"),
        ("İADE / HASAR ORANI", f"%{csum['genel_iade_orani']:.1f} / %{csum['genel_hasar_orani']:.1f}", f"Tazminat: {len(claims)} talep", "#E11D48"),
        ("DİJİTAL İMZA KANITI", str(csum["imzali_teslim_sayisi"]), f"COD Açık: {format_tl(cod_sum['finansal_acik'])}", "#7C3AED"),
    ]
    cw, ch, gap = (w - 2 * m - 8 * mm) / 3, 21 * mm, 4 * mm
    for idx, (lbl, val, sub, col) in enumerate(kpis):
        r, col_i = divmod(idx, 3)
        kx = m + col_i * (cw + gap)
        ky = h - 40 * mm - r * (ch + 3.5 * mm)
        c.setFillColor(rl_colors.HexColor("#FBF7F0")); c.setStrokeColor(rl_colors.HexColor("#DED6CA"))
        c.roundRect(kx, ky - ch, cw, ch, 2.5 * mm, fill=1, stroke=1)
        c.setFillColor(rl_colors.HexColor(col)); c.rect(kx, ky - ch, 2.5 * mm, ch, fill=1, stroke=0)
        c.setFillColor(rl_colors.HexColor("#57534E")); c.setFont(PDF_BOLD, 7.2); c.drawString(kx + 5 * mm, ky - 5.5 * mm, lbl)
        c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(PDF_BOLD, 12.5); c.drawString(kx + 5 * mm, ky - 13 * mm, val[:20])
        c.setFillColor(rl_colors.HexColor("#78716C")); c.setFont(PDF_REG, 7.2); c.drawString(kx + 5 * mm, ky - 18.2 * mm, sub[:28])

    # Grafik 1: Son 60 Gün Zamanında vs Gecikmeli Trend
    matplotlib.rcParams["font.sans-serif"] = ["Trebuchet MS", "DejaVu Sans"]
    f1 = Figure(figsize=(4.4, 2.7), dpi=160, facecolor="#FFFFFF")
    ax1 = f1.add_subplot(111)
    lbls1 = [b["label"] for b in perf["trend_60d"]]
    x1 = list(range(len(lbls1)))
    ax1.bar([i - 0.18 for i in x1], [b["on_time"] for b in perf["trend_60d"]], width=0.35, color="#0D9488", label="Zamanında")
    ax1.bar([i + 0.18 for i in x1], [b["late"] for b in perf["trend_60d"]], width=0.35, color="#E11D48", label="Gecikmeli")
    ax1.set_title("Son 60 Gün Teslimat Trendi", fontsize=9.5, fontweight="bold", color="#1C1917")
    ax1.set_xticks(x1); ax1.set_xticklabels(lbls1, fontsize=7, rotation=18)
    ax1.legend(fontsize=7, frameon=False); ax1.grid(axis="y", linestyle="--", alpha=0.3)
    f1.tight_layout()

    # Grafik 2: Kurye SLA % Karşılaştırma
    f2 = Figure(figsize=(4.4, 2.7), dpi=160, facecolor="#FFFFFF")
    ax2 = f2.add_subplot(111)
    top_c = cards["couriers"][:7]
    if top_c:
        cn = [r["kurye_adi"][:15] for r in top_c][::-1]
        cv = [r["sla_yuzde"] for r in top_c][::-1]
        cols2 = ["#16A34A" if v >= 85 else "#D97706" if v >= 70 else "#E11D48" for v in cv]
        ax2.barh(cn, cv, color=cols2, height=0.58)
        ax2.set_xlim(0, 112)
        for idx, v in enumerate(cv):
            ax2.text(v + 2, idx, f"%{v:.0f}", va="center", fontsize=7.5, fontweight="bold", color="#1C1917")
    ax2.set_title("Kurye Zamanında Teslimat (SLA %)", fontsize=9.5, fontweight="bold", color="#1C1917")
    ax2.tick_params(labelsize=7.5); ax2.grid(axis="x", linestyle="--", alpha=0.3)
    f2.tight_layout()

    gy, gh, gw = h - 154 * mm, 64 * mm, (w - 2 * m - 4 * mm) / 2
    c.setStrokeColor(rl_colors.HexColor("#DED6CA"))
    c.roundRect(m, gy, gw, gh, 2.5 * mm, fill=0, stroke=1)
    c.drawImage(_fig_to_reader(f1), m + 1.5 * mm, gy + 1.5 * mm, width=gw - 3 * mm, height=gh - 3 * mm, preserveAspectRatio=True, anchor="c")
    c.roundRect(m + gw + 4 * mm, gy, gw, gh, 2.5 * mm, fill=0, stroke=1)
    c.drawImage(_fig_to_reader(f2), m + gw + 5.5 * mm, gy + 1.5 * mm, width=gw - 3 * mm, height=gh - 3 * mm, preserveAspectRatio=True, anchor="c")

    # Kurumsal & Finansal Özet Kutusu
    fy, fh = gy - 8 * mm, 52 * mm
    c.setFillColor(rl_colors.HexColor("#FBF7F0")); c.setStrokeColor(rl_colors.HexColor("#DED6CA"))
    c.roundRect(m, fy - fh, w - 2 * m, fh, 3 * mm, fill=1, stroke=1)
    c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(PDF_BOLD, 10)
    c.drawString(m + 5 * mm, fy - 7 * mm, "KURUMSAL OPERASYON VE FİNANSAL KONTROL ÖZETİ")
    c.setFont(PDF_REG, 8.8)
    tot_corp_bal = sum(float(x["bakiye"]) for x in corps)
    open_claims = sum(1 for cl in claims if cl["durum"] == "İnceleniyor")
    lines_fin = [
        f"• Lider Performans Şubesi: {csum['en_iyi_sube']}   |   Lider Kurye: {csum['en_iyi_kurye']}",
        f"• Aktif / Planlı Sefer & Manifesto: {len(voyages)} sefer   |   Yüksek Riskli Aktif Gönderi: {perf['risk_summary']['Yüksek']}",
        f"• Kurumsal Müşteri Carisi: {len(corps)} anlaşmalı firma   |   Toplam Alacak Bakiyesi: {format_tl(tot_corp_bal)}",
        f"• Kapıda Ödeme (COD) Mutabakatı: Kuryede {format_tl(cod_sum['tutarlar']['Kuryede'])} + Şubede {format_tl(cod_sum['tutarlar']['Şubede'])} = Finansal Açık {format_tl(cod_sum['finansal_acik'])}",
        f"• Hasar / Tazminat Yönetimi: Toplam {len(claims)} talep ({open_claims} incelemede)   |   Göndericiye Aktarılan COD: {format_tl(cod_sum['tutarlar']['Göndericiye Aktarıldı'])}",
    ]
    for i, ln in enumerate(lines_fin):
        c.drawString(m + 5 * mm, fy - (15 + i * 7.2) * mm, ln)

    c.setFillColor(rl_colors.HexColor("#64748B")); c.setFont(PDF_REG, 7.5)
    c.drawCentredString(w / 2, 12 * mm, f"{company} — Yönetici Özet Performans Raporu (1/2)")
    c.showPage()

    # ================= SAYFA 2: ŞUBE SLA GRAFİĞİ + ŞUBE & KURYE KARNELERİ =================
    _draw_header("ŞUBE VE KURYE PERFORMANS KARNESİ (SLA, SÜRE, İADE & HASAR)", "Sayfa 2 / 2")

    f3 = Figure(figsize=(8.6, 2.5), dpi=160, facecolor="#FFFFFF")
    ax3 = f3.add_subplot(111)
    top_b = cards["branches"][:8]
    if top_b:
        bn = [r["sube_adi"].replace(" Aktarma Merkezi", " Akt.").replace(" Şubesi", "")[:22] for r in top_b]
        bs = [r["sla_yuzde"] for r in top_b]
        cols3 = ["#0D9488" if v >= 85 else "#EA580C" if v >= 70 else "#E11D48" for v in bs]
        bars3 = ax3.bar(bn, bs, color=cols3, width=0.52)
        ax3.set_ylim(0, 118)
        for bar, v in zip(bars3, bs):
            ax3.text(bar.get_x() + bar.get_width() / 2, v + 3, f"%{v:.0f}", ha="center", fontsize=7.5, fontweight="bold")
    ax3.set_title("Şube Bazlı Zamanında Teslimat Oranı (SLA %)", fontsize=9.8, fontweight="bold", color="#1C1917")
    ax3.tick_params(axis="x", labelsize=7, rotation=14); ax3.grid(axis="y", linestyle="--", alpha=0.3)
    f3.tight_layout()
    c.setStrokeColor(rl_colors.HexColor("#DED6CA"))
    c.roundRect(m, h - 98 * mm, w - 2 * m, 58 * mm, 2.5 * mm, fill=0, stroke=1)
    c.drawImage(_fig_to_reader(f3), m + 2 * mm, h - 96.5 * mm, width=w - 2 * m - 4 * mm, height=55 * mm, preserveAspectRatio=True, anchor="c")

    def _draw_score_table(start_y: float, title: str, rows_data: List[Dict[str, Any]], name_col: str, limit: int = 8) -> float:
        c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(PDF_BOLD, 9.8); c.drawString(m, start_y, title)
        yt = start_y - 4.5 * mm
        c.setFillColor(rl_colors.HexColor("#292524")); c.rect(m, yt - 6.5 * mm, w - 2 * m, 6.5 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.white); c.setFont(PDF_BOLD, 7.6)
        cols = [(2, "Şube / Kurye"), (68, "Gönderi"), (84, "Teslim"), (100, "SLA %"), (118, "Ort. Süre"), (138, "İade %"), (154, "Hasar %"), (170, "Not")]
        for x_off, lbl in cols:
            c.drawString(m + x_off * mm, yt - 4.6 * mm, lbl)
        ry = yt - 12 * mm; c.setFont(PDF_REG, 7.5)
        for idx, r in enumerate(rows_data[:limit]):
            c.setFillColor(rl_colors.HexColor("#F8FAFC") if idx % 2 == 0 else rl_colors.white)
            c.rect(m, ry - 1.5 * mm, w - 2 * m, 5.8 * mm, fill=1, stroke=0)
            c.setFillColor(rl_colors.HexColor("#0F172A"))
            c.drawString(m + 2 * mm, ry + 0.5 * mm, str(r[name_col])[:36])
            c.drawString(m + 68 * mm, ry + 0.5 * mm, str(r["toplam_gonderi"]))
            c.drawString(m + 84 * mm, ry + 0.5 * mm, str(r["teslim_edilen"]))
            c.drawString(m + 100 * mm, ry + 0.5 * mm, f"%{r['sla_yuzde']:.1f}")
            c.drawString(m + 118 * mm, ry + 0.5 * mm, f"{r['ort_teslim_saat']:.1f} sa")
            c.drawString(m + 138 * mm, ry + 0.5 * mm, f"%{r['iade_orani']:.1f}")
            c.drawString(m + 154 * mm, ry + 0.5 * mm, f"%{r['hasar_orani']:.1f}")
            c.setFont(PDF_BOLD, 7.8); c.setFillColor(rl_colors.HexColor("#16A34A" if r["karne_notu"] in ("A+", "A") else "#EA580C" if r["karne_notu"] == "B" else "#E11D48"))
            c.drawString(m + 171 * mm, ry + 0.5 * mm, r["karne_notu"])
            c.setFont(PDF_REG, 7.5)
            ry -= 5.8 * mm
        return ry - 4 * mm

    next_y = _draw_score_table(h - 105 * mm, "ŞUBE VE AKTARMA MERKEZİ PERFORMANS KARNESİ", cards["branches"], "sube_adi", limit=8)
    _draw_score_table(min(next_y, 118 * mm), "KURYE PERFORMANS KARNESİ", cards["couriers"], "kurye_adi", limit=9)

    c.setFillColor(rl_colors.HexColor("#64748B")); c.setFont(PDF_REG, 7.5)
    c.drawCentredString(w / 2, 12 * mm, f"{company} — Yönetici Onayı: Yusuf Efe Karagöz | Elektronik Performans Raporu (2/2)")
    c.save()


def generate_bulk_import_template(filepath: str) -> None:
    wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Toplu Kargo Sablonu"
    headers = [
        "Gönderici Adı *", "Gönderici Tel *", "Çıkış İli *", "Çıkış İlçesi *", "Gönderici Adres *",
        "Alıcı Adı *", "Alıcı Tel *", "Varış İli *", "Varış İlçesi *", "Alıcı Adres *",
        "Ağırlık (kg) *", "Desi *", "Ödeme Türü *", "Özel Etiketler", "Özel Not", "Araç Plakası", "Kurye Adı",
    ]
    ws.append(headers)
    h_fill, h_font = PatternFill("solid", fgColor="C2410C"), Font(name="Trebuchet MS", size=11, bold=True, color="FFFFFF")
    for ci in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=ci); cell.fill, cell.font = h_fill, h_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 24
    ws.append(["Atlas Teknoloji A.Ş.", "0216 444 12 34", "İstanbul", "Kadıköy", "Moda Cad. No:12", "Ahmet Yılmaz", "0532 111 22 33", "Ankara", "Çankaya", "Kızılay Atatürk Blv. No:45", 4.5, 6.0, "Gönderici Ödemeli", "Kırılabilir", "Dik taşıyınız", "34 KRG 104", "Mehmet Kaya"])
    ws.append(["Ege Gıda Sanayi", "0232 333 44 55", "İzmir", "Bornova", "Sanayi Cad. No:8", "Merve Demir", "0535 666 77 88", "Antalya", "Muratpaşa", "Lara Cad. No:90", 12.0, 15.0, "Alıcı Ödemeli", "Soğuk Zincir, Ekspres / Acil", "Hızlı teslimat", "35 LOJ 802", "Hakan Çelik"])
    for ci in range(1, len(headers) + 1):
        ws.column_dimensions[get_column_letter(ci)].width = 22
    wb.save(filepath)


def import_shipments_from_excel(db: DatabaseManager, actor: Dict[str, Any], filepath: str) -> Tuple[int, List[str], List[str]]:
    if actor.get("rol") not in (ROLE_ADMIN, ROLE_STAFF):
        raise PermissionError("Toplu Excel yükleme için Yönetici veya Şube Personeli yetkisi gereklidir.")
    wb = openpyxl.load_workbook(filepath, data_only=True); ws = wb.active; cfg = db.get_settings()
    avail = [v for v in db.get_all_vehicles() if v["durum"] != "Bakımda"]
    def_plate = avail[0]["plaka"] if avail else "34 KRG 104"
    def_courier = (avail[0]["varsayilan_kurye"] if avail and avail[0]["varsayilan_kurye"] else "Mehmet Kaya")
    city_map = {tr_lower(c): c for c in TURKEY_CITIES}
    created_tnums, errors = [], []
    for row_idx, row in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
        if not row or all(cell is None or str(cell).strip() == "" for cell in row):
            continue
        vals = [str(cell).strip() if cell is not None else "" for cell in list(row) + [""] * 17][:17]
        try:
            g_ad, g_tel, g_il_raw, g_ilce, g_adr, a_ad, a_tel, a_il_raw, a_ilce, a_adr = vals[:10]
            kg_raw, desi_raw, odeme, tags, note, plate_in, courier_in = vals[10:17]
            if not all([g_ad, g_tel, g_il_raw, g_ilce, g_adr, a_ad, a_tel, a_il_raw, a_ilce, a_adr]):
                raise ValueError("Zorunlu gönderici/alıcı alanlarından biri eksik.")
            g_il, a_il = city_map.get(tr_lower(g_il_raw)), city_map.get(tr_lower(a_il_raw))
            if not g_il or not a_il:
                raise ValueError(f"Geçersiz il: '{g_il_raw}' / '{a_il_raw}'")
            kg, desi = parse_positive_float(kg_raw, "Ağırlık"), parse_positive_float(desi_raw, "Desi")
            odeme_clean = odeme if odeme in PAYMENT_TYPES else PAYMENT_TYPES[0]
            plate, courier = (plate_in.upper() if plate_in else def_plate), (courier_in if courier_in else def_courier)
            dep_iso = dt_to_iso(datetime.now() + timedelta(hours=2))
            eta_iso = estimate_eta_iso(dep_iso, g_il, a_il, is_express=("Ekspres" in tags))
            fee = calculate_fee(g_il, a_il, kg, desi, odeme_clean, "Kırılabilir" in tags, "Soğuk Zincir" in tags, "Ekspres" in tags, "Hassas" in tags, cfg)
            tn = db.generate_tracking_no()
            stops = build_route_stops(g_il, g_ilce, a_il, a_ilce, dep_iso, eta_iso, plate, courier)
            db.create_shipment(actor, {
                "takip_no": tn, "gonderici_ad": g_ad, "gonderici_tel": g_tel, "gonderici_il": g_il, "gonderici_ilce": g_ilce, "gonderici_adres": g_adr,
                "alici_ad": a_ad, "alici_tel": a_tel, "alici_il": a_il, "alici_ilce": a_ilce, "alici_adres": a_adr,
                "agirlik": kg, "desi": desi, "mesafe_km": fee["mesafe_km"], "ozel_etiketler": tags, "ozel_not": note,
                "odeme_turu": odeme_clean, "ucret": fee["toplam"], "durum": "Kabul Edildi", "mevcut_il": g_il, "mevcut_sube": stops[0]["sube_adi"],
                "arac_plaka": plate, "kurye_adi": courier, "kalkis_zamani": dep_iso, "tahmini_teslimat": eta_iso,
            }, stops, f"Excel toplu aktarımı ile oluşturuldu ({os.path.basename(filepath)}).")
            created_tnums.append(tn)
        except Exception as exc:
            errors.append(f"Satır {row_idx}: {str(exc).splitlines()[0]}")
    db.log_audit(actor, "Toplu Excel Aktarımı", f"Dosya: {os.path.basename(filepath)} | Başarılı: {len(created_tnums)} | Hatalı: {len(errors)}")
    return len(created_tnums), created_tnums, errors


def export_to_excel(db: DatabaseManager, filepath: str) -> None:
    wb = openpyxl.Workbook()
    h_fill, h_font = PatternFill("solid", fgColor="1C1917"), Font(name="Trebuchet MS", size=11, bold=True, color="FDBA74")
    d_fill, d_font = PatternFill("solid", fgColor="FFE4E6"), Font(name="Trebuchet MS", size=10, bold=True, color="9F1239")
    n_font = Font(name="Trebuchet MS", size=10, color="1C1917")
    border = Border(**{side: Side(style="thin", color="CBD5E1") for side in ("left", "right", "top", "bottom")})

    def write_sheet(ws, headers: List[str], rows: List[List[Any]], delayed: Optional[List[bool]] = None):
        ws.append(headers)
        for ci in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=ci); cell.fill, cell.font, cell.border = h_fill, h_font, border
            cell.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 24; ws.freeze_panes = "A2"
        for ri, rdata in enumerate(rows, start=2):
            ws.append(rdata)
            is_del = delayed[ri - 2] if delayed else False
            for ci in range(1, len(headers) + 1):
                cell = ws.cell(row=ri, column=ci); cell.font, cell.border = (d_font if is_del else n_font), border
                if is_del:
                    cell.fill = d_fill
                cell.alignment = Alignment(vertical="center")
        for ci in range(1, len(headers) + 1):
            ml = max(len(str(ws.cell(row=r, column=ci).value or "")) for r in range(1, ws.max_row + 1))
            ws.column_dimensions[get_column_letter(ci)].width = min(44, max(13, ml + 4))

    ws1 = wb.active; ws1.title = "Kargolar"
    s_rows, s_flags = [], []
    for s in db.get_all_shipments():
        rt, dl = get_delay_or_remaining_text(s); s_flags.append(dl)
        s_rows.append([s["takip_no"], s["durum"], rt, s["gonderici_ad"], s["gonderici_tel"], s["gonderici_il"], s["gonderici_ilce"], s["alici_ad"], s["alici_tel"], s["alici_il"], s["alici_ilce"], s["mevcut_il"], s["mevcut_sube"], s["arac_plaka"], s["kurye_adi"], format_dt_tr(s["kalkis_zamani"]), format_dt_tr(s["varis_zamani"]), format_dt_tr(s["tahmini_teslimat"]), format_dt_tr(s["teslim_zamani"]), s.get("teslim_alan_ad", ""), "Var" if s.get("imza_yolu") else "-", s["agirlik"], s["desi"], s["mesafe_km"], s["odeme_turu"], float(s["ucret"]), s["ozel_etiketler"], s["ozel_not"]])
    write_sheet(ws1, ["Takip No", "Durum", "Gecikme", "Gönderici", "Gönderici Tel", "Çıkış İli", "Çıkış İlçesi", "Alıcı", "Alıcı Tel", "Varış İli", "Varış İlçesi", "Mevcut İl", "Mevcut Şube", "Araç Plakası", "Kurye", "Kalkış", "Varış", "Tahmini Teslimat", "Teslim Zamanı", "Teslim Alan", "Dijital İmza", "Ağırlık (kg)", "Desi", "Mesafe (km)", "Ödeme Türü", "Ücret (TL)", "Özel Etiketler", "Özel Not"], s_rows, s_flags)
    write_sheet(wb.create_sheet("Hareket Gecmisi"), ["Takip No", "Zaman", "Durum", "İl", "Şube / Aktarma", "Araç Plakası", "Kurye", "Kalkış", "Varış", "Açıklama"], [[h["takip_no"], format_dt_tr(h["zaman"]), h["durum"], h["il"], h["sube"], h["arac_plaka"], h["kurye_adi"], format_dt_tr(h["kalkis_saati"]), format_dt_tr(h["varis_saati"]), h["aciklama"]] for h in db.get_all_history()])
    write_sheet(wb.create_sheet("Rota Duraklari"), ["Takip No", "Sıra", "İl", "Şube / Aktarma", "Tip", "Durum", "Planlanan", "Gerçekleşen", "Plaka", "Kurye"], [[d["takip_no"], d["sira_no"], d["il"], d["sube_adi"], d["durak_tipi"], d["durak_durumu"], format_dt_tr(d["planlanan_zaman"]), format_dt_tr(d["gerceklesen_zaman"]), d["arac_plaka"], d["kurye_adi"]] for d in db.get_all_stops()])
    write_sheet(wb.create_sheet("Subeler ve Aktarma"), ["Şube / Merkez Adı", "Tip", "İl", "İlçe", "Telefon", "Günlük Çıkış Saatleri", "Adres", "Durum"], [[b["sube_adi"], b["tip"], b["il"], b["ilce"], b["telefon"], b["cikis_saatleri"], b["adres"], "Aktif" if b["aktif"] else "Pasif"] for b in db.get_all_branches()])
    write_sheet(wb.create_sheet("Arac Filosu"), ["Plaka", "Araç Tipi", "Bağlı Şube", "Durum", "Mevcut Yük (kg)", "Maks. Ağırlık (kg)", "Mevcut Desi", "Maks. Desi", "Doluluk %", "Varsayılan Kurye"], [[v["plaka"], v["arac_tipi"], v["bagli_sube"], v["durum"], v["mevcut_yuk_kg"], v["max_agirlik_kg"], v["mevcut_yuk_desi"], v["max_desi"], v["doluluk_yuzde"], v["varsayilan_kurye"]] for v in db.get_all_vehicles()])
    write_sheet(wb.create_sheet("Musteri Bildirimleri"), ["Tarih-Saat", "Takip No", "Kanal", "Alıcı", "İletişim", "Tetikleyen Durum", "Konu", "Mesaj"], [[format_dt_tr(n["zaman"]), n["takip_no"], n["kanal"], n["alici_ad"], n["alici_iletisim"], n["durum_tetikleyici"], n["konu"], n["mesaj"]] for n in db.get_customer_notifications()])
    wb.save(filepath)


def export_to_csv(db: DatabaseManager, filepath: str) -> Tuple[str, str]:
    base, ext = os.path.splitext(filepath)
    hist_path = f"{base}_hareket_gecmisi{ext or '.csv'}"
    with open(filepath, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Takip No", "Durum", "Gecikme", "Gönderici", "Çıkış İli", "Alıcı", "Varış İli", "Mevcut Şube", "Araç Plakası", "Kurye", "Kalkış", "Tahmini Teslimat", "Teslim Alan", "Ağırlık", "Desi", "Ödeme Türü", "Ücret (TL)", "Özel Etiketler"])
        for s in db.get_all_shipments():
            rt, _ = get_delay_or_remaining_text(s)
            w.writerow([s["takip_no"], s["durum"], rt, s["gonderici_ad"], s["gonderici_il"], s["alici_ad"], s["alici_il"], s["mevcut_sube"], s["arac_plaka"], s["kurye_adi"], format_dt_tr(s["kalkis_zamani"]), format_dt_tr(s["tahmini_teslimat"]), s.get("teslim_alan_ad", ""), s["agirlik"], s["desi"], s["odeme_turu"], f"{float(s['ucret']):.2f}", s["ozel_etiketler"]])
    with open(hist_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["Takip No", "Zaman", "Durum", "İl", "Şube / Aktarma", "Plaka", "Kurye", "Kalkış", "Varış", "Açıklama"])
        for h in db.get_all_history():
            w.writerow([h["takip_no"], format_dt_tr(h["zaman"]), h["durum"], h["il"], h["sube"], h["arac_plaka"], h["kurye_adi"], format_dt_tr(h["kalkis_saati"]), format_dt_tr(h["varis_saati"]), h["aciklama"]])
    return filepath, hist_path
