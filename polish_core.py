#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
polish_core.py - Karagöz Express Kusursuz Sunum Çekirdeği:
1. Gelir-Gider, KDV ve Net Kâr Marjı Analizi + En Kârlı Hatlar
2. %20 KDV Dökümlü Resmi E-Arşiv / Kargo Faturası PDF
3. A4'e 4'lü (2x2) Toplu Kargo Etiketi PDF
4. Özel Karagöz Express Çok Çözünürlüklü Uygulama İkonu (.ico / .png) Üretici
"""

import os
import uuid
from typing import Any, Dict, List, Optional

from PIL import Image, ImageDraw
from reportlab.graphics.barcode import code128
from reportlab.lib import colors as rl_colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

import reports as rep
from database import (
    DEFAULT_SETTINGS,
    TURKEY_CITIES,
    DatabaseManager,
    format_dt_tr,
    format_tl,
    now_iso,
)


def compute_profitability_metrics(db: DatabaseManager) -> Dict[str, Any]:
    """Kargo geliri, KDV matrahı, hat yakıt/bakım maliyeti, kurye dağıtım maliyeti ve tazminatlarla Net Kârı hesaplar."""
    cfg = db.get_settings()
    km_cost = float(cfg.get("km_yakit_maliyet", DEFAULT_SETTINGS["km_yakit_maliyet"]))
    cour_cost = float(cfg.get("kurye_teslim_maliyet", DEFAULT_SETTINGS["kurye_teslim_maliyet"]))
    vat_rate = float(cfg.get("kdv_orani", DEFAULT_SETTINGS["kdv_orani"]))

    shipments = db.get_all_shipments()
    with db._connect() as conn:
        claim_map: Dict[int, float] = {}
        for r in conn.execute("SELECT kargo_id, COALESCE(SUM(onaylanan_tutar), 0) AS amt FROM hasar_tazminat WHERE durum='Onaylandı' GROUP BY kargo_id"):
            claim_map[int(r["kargo_id"])] = float(r["amt"])

    brut_tot = matrah_tot = kdv_tot = yakit_tot = dagitim_tot = tazminat_tot = 0.0
    route_agg: Dict[str, Dict[str, Any]] = {}

    for s in shipments:
        brut = float(s.get("ucret") or 0.0)
        matrah = brut / (1.0 + vat_rate / 100.0) if vat_rate > 0 else brut
        kdv = brut - matrah
        unit = max(float(s.get("agirlik") or 1.0), float(s.get("desi") or 1.0))
        # Parsiyel hat aracı (~450 kg/desi konsolide kapasite) üzerinden gönderi başına yakıt payı
        load_share = min(1.0, max(0.025, unit / 450.0))
        yakit = float(s.get("mesafe_km") or 20.0) * km_cost * load_share
        tags = s.get("ozel_etiketler") or ""
        dagitim = cour_cost * (1.35 if "Soğuk Zincir" in tags else (1.20 if "Ekspres" in tags else 1.0))
        tazm = claim_map.get(int(s["id"]), 0.0)
        maliyet = yakit + dagitim + tazm
        net = matrah - maliyet

        brut_tot += brut; matrah_tot += matrah; kdv_tot += kdv
        yakit_tot += yakit; dagitim_tot += dagitim; tazminat_tot += tazm

        rt_key = f"{s['gonderici_il']} → {s['alici_il']}"
        b = route_agg.setdefault(rt_key, {"hat": rt_key, "adet": 0, "gelir": 0.0, "maliyet": 0.0, "net_kar": 0.0})
        b["adet"] += 1
        b["gelir"] += matrah
        b["maliyet"] += maliyet
        b["net_kar"] += net

    toplam_maliyet = yakit_tot + dagitim_tot + tazminat_tot
    net_kar = matrah_tot - toplam_maliyet
    marj = (net_kar / matrah_tot * 100.0) if matrah_tot > 0 else 0.0

    routes = []
    for v in route_agg.values():
        rmarj = (v["net_kar"] / v["gelir"] * 100.0) if v["gelir"] > 0 else 0.0
        routes.append({
            "hat": v["hat"], "adet": v["adet"], "gelir": round(v["gelir"], 2),
            "maliyet": round(v["maliyet"], 2), "net_kar": round(v["net_kar"], 2), "marj": round(rmarj, 1),
        })
    routes.sort(key=lambda x: (-x["net_kar"], -x["adet"]))

    return {
        "kdv_orani": vat_rate, "km_yakit_maliyet": km_cost, "kurye_teslim_maliyet": cour_cost,
        "brut_gelir": round(brut_tot, 2), "matrah_toplam": round(matrah_tot, 2), "kdv_toplam": round(kdv_tot, 2),
        "yakit_toplam": round(yakit_tot, 2), "dagitim_toplam": round(dagitim_tot, 2),
        "tazminat_toplam": round(tazminat_tot, 2), "toplam_maliyet": round(toplam_maliyet, 2),
        "net_kar": round(net_kar, 2), "kar_marji": round(marj, 1),
        "routes": routes, "gonderi_sayisi": len(shipments),
    }


def generate_vat_invoice_pdf(shipment: Dict[str, Any], filepath: str, settings: Optional[Dict[str, str]] = None) -> None:
    """%20 KDV dökümlü, QR doğrulamalı resmi Karagöz Express E-Arşiv / Kargo Faturası PDF üretir."""
    rep._ensure_pdf_fonts()
    cfg = settings or DEFAULT_SETTINGS
    company = cfg.get("firma_adi", DEFAULT_SETTINGS["firma_adi"]).strip() or DEFAULT_SETTINGS["firma_adi"]
    vat_rate = float(cfg.get("kdv_orani", DEFAULT_SETTINGS["kdv_orani"]))

    total_incl = float(shipment["ucret"])
    disc_pct = float(shipment.get("indirim_orani") or 0.0)
    matrah = round(total_incl / (1.0 + vat_rate / 100.0), 2) if vat_rate > 0 else total_incl
    vat_amt = round(total_incl - matrah, 2)
    brut_before_disc = round(matrah / (1.0 - disc_pct / 100.0), 2) if 0 < disc_pct < 90 else matrah
    disc_amt = round(brut_before_disc - matrah, 2)

    inv_no = f"FTR-{now_iso()[:4]}-{int(shipment['id']):06d}"
    ettn = str(uuid.uuid5(uuid.NAMESPACE_DNS, f"{company}-{shipment['takip_no']}-{inv_no}")).upper()

    c = pdf_canvas.Canvas(filepath, pagesize=A4)
    w, h, m = A4[0], A4[1], 14 * mm

    # Üst Obsidyen & Bakır Fatura Bandı
    c.setFillColor(rl_colors.HexColor("#1C1917")); c.roundRect(m, h - 36 * mm, w - 2 * m, 24 * mm, 4 * mm, fill=1, stroke=0)
    c.setFillColor(rl_colors.HexColor("#EA580C")); c.rect(m, h - 36 * mm, 4.5 * mm, 24 * mm, fill=1, stroke=0)
    c.setFillColor(rl_colors.white); c.setFont(rep.PDF_BOLD, 15.5)
    c.drawString(m + 8 * mm, h - 21.5 * mm, company[:38])
    c.setFont(rep.PDF_REG, 8.8); c.setFillColor(rl_colors.HexColor("#FDBA74"))
    c.drawString(m + 8 * mm, h - 28.5 * mm, "E-ARŞİV KARGO TAŞIMA FATURASI (BİLGİLENDİRME TASLAĞI)")
    c.setFillColor(rl_colors.white); c.setFont(rep.PDF_BOLD, 12.5)
    c.drawRightString(w - m - 6 * mm, h - 21 * mm, f"FATURA NO: {inv_no}")
    c.setFont(rep.PDF_REG, 8.3); c.setFillColor(rl_colors.HexColor("#D6CFC7"))
    c.drawRightString(w - m - 6 * mm, h - 28.5 * mm, f"Düzenleme: {format_dt_tr(now_iso())}  |  Takip: {shipment['takip_no']}")

    # Satıcı & Fatura Muhatabı + E-Arşiv QR
    y_box, bh = h - 42 * mm, 42 * mm
    left_w = (w - 2 * m - 36 * mm) / 2
    # Satıcı
    c.setFillColor(rl_colors.HexColor("#FBF7F0")); c.setStrokeColor(rl_colors.HexColor("#DED6CA"))
    c.roundRect(m, y_box - bh, left_w, bh, 3 * mm, fill=1, stroke=1)
    c.setFillColor(rl_colors.HexColor("#C2410C")); c.setFont(rep.PDF_BOLD, 8.8)
    c.drawString(m + 4 * mm, y_box - 6.5 * mm, "HİZMET SAĞLAYICI (SATICI)")
    c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(rep.PDF_BOLD, 9.2)
    c.drawString(m + 4 * mm, y_box - 13 * mm, company[:32])
    c.setFont(rep.PDF_REG, 8)
    c.drawString(m + 4 * mm, y_box - 19 * mm, "V.D.: Büyük Mükellefler  |  VKN: 4920815340")
    c.drawString(m + 4 * mm, y_box - 24.5 * mm, "Genel Merkez: İstanbul Tuzla Lojistik Üssü")
    c.drawString(m + 4 * mm, y_box - 30 * mm, "Yetkili: Yusuf Efe Karagöz | 444 0 574")
    c.drawString(m + 4 * mm, y_box - 36 * mm, f"ETTN: {ettn[:28]}...")

    # Alıcı / Fatura Muhatabı
    payer_pfx = "alici" if shipment["odeme_turu"] == "Alıcı Ödemeli" else "gonderici"
    x2 = m + left_w + 4 * mm
    c.setFillColor(rl_colors.white); c.roundRect(x2, y_box - bh, left_w, bh, 3 * mm, fill=1, stroke=1)
    c.setFillColor(rl_colors.HexColor("#0F766E")); c.setFont(rep.PDF_BOLD, 8.8)
    c.drawString(x2 + 4 * mm, y_box - 6.5 * mm, f"FATURA MUHATABI ({shipment['odeme_turu'].upper()})")
    c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(rep.PDF_BOLD, 9.2)
    c.drawString(x2 + 4 * mm, y_box - 13 * mm, shipment[f"{payer_pfx}_ad"][:32])
    c.setFont(rep.PDF_REG, 8)
    c.drawString(x2 + 4 * mm, y_box - 19 * mm, f"Tel: {shipment[f'{payer_pfx}_tel']}")
    c.drawString(x2 + 4 * mm, y_box - 24.5 * mm, f"İl / İlçe: {shipment[f'{payer_pfx}_il']} / {shipment[f'{payer_pfx}_ilce']}")
    for li, ln in enumerate(rep._wrap_text(shipment[f"{payer_pfx}_adres"], 36)[:2]):
        c.drawString(x2 + 4 * mm, y_box - (30 + li * 4.5) * mm, ln)

    # QR E-Arşiv Doğrulama
    qr_txt = f"EARSIV:{inv_no}\nETTN:{ettn}\nTAKIP:{shipment['takip_no']}\nMATRAH:{matrah:.2f}\nKDV:{vat_amt:.2f}\nTOPLAM:{total_incl:.2f}"
    c.drawImage(rep._make_qr_reader(qr_txt), w - m - 30 * mm, y_box - 36 * mm, width=29 * mm, height=29 * mm)
    c.setFillColor(rl_colors.HexColor("#57534E")); c.setFont(rep.PDF_BOLD, 6.8)
    c.drawCentredString(w - m - 15.5 * mm, y_box - 40.5 * mm, "e-ARŞİV QR DOĞRULAMA")

    # Hizmet Kalemleri Tablosu
    yt = y_box - bh - 10 * mm
    c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(rep.PDF_BOLD, 10)
    c.drawString(m, yt, "FATURA HİZMET VE TAŞIMA KALEMLERİ")
    yt -= 5 * mm
    c.setFillColor(rl_colors.HexColor("#292524")); c.rect(m, yt - 7.5 * mm, w - 2 * m, 7.5 * mm, fill=1, stroke=0)
    c.setFillColor(rl_colors.white); c.setFont(rep.PDF_BOLD, 8.2)
    for xo, lbl in [(2, "#"), (10, "Hizmet Açıklaması"), (96, "Miktar / Birim"), (126, "İndirim"), (146, "KDV %"), (160, "Tutar (KDV Hariç)")]:
        c.drawString(m + xo * mm, yt - 5.2 * mm, lbl)

    items = [
        ("1", f"Şehirlerarası Kargo Taşıma ({shipment['gonderici_il']} → {shipment['alici_il']}, {shipment['mesafe_km']:.0f} km)",
         f"{max(shipment['agirlik'], shipment['desi']):.1f} kg/desi", f"%{disc_pct:.0f}" if disc_pct > 0 else "-", f"%{vat_rate:.0f}", format_tl(matrah)),
    ]
    if shipment.get("ozel_etiketler"):
        items.append(("2", f"Özel Taşıma Hizmeti ({shipment['ozel_etiketler']})", "1 Paket", "-", f"%{vat_rate:.0f}", "Dahil"))
    if shipment.get("odeme_turu") == "Kapıda Ödeme" and float(shipment.get("kapida_urun_bedeli") or 0) > 0:
        items.append((str(len(items) + 1), f"Kapıda Ödeme Tahsilat Aracılık Hizmeti (Ürün Bedeli: {format_tl(float(shipment['kapida_urun_bedeli']))})", "1 İşlem", "-", f"%{vat_rate:.0f}", "Dahil"))

    ry = yt - 14.5 * mm
    c.setFont(rep.PDF_REG, 8.2)
    for idx, row in enumerate(items):
        c.setFillColor(rl_colors.HexColor("#F8FAFC") if idx % 2 == 0 else rl_colors.white)
        c.rect(m, ry - 2 * mm, w - 2 * m, 8 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.HexColor("#0F172A"))
        c.drawString(m + 2 * mm, ry + 0.8 * mm, row[0])
        c.drawString(m + 10 * mm, ry + 0.8 * mm, row[1][:48])
        c.drawString(m + 96 * mm, ry + 0.8 * mm, row[2])
        c.drawString(m + 126 * mm, ry + 0.8 * mm, row[3])
        c.drawString(m + 146 * mm, ry + 0.8 * mm, row[4])
        c.drawRightString(w - m - 3 * mm, ry + 0.8 * mm, row[5])
        ry -= 8.5 * mm

    # KDV & Toplam Özet Kutusu
    sum_w, sum_h = 82 * mm, 42 * mm
    sx, sy = w - m - sum_w, ry - 12 * mm
    c.setFillColor(rl_colors.HexColor("#FBF7F0")); c.setStrokeColor(rl_colors.HexColor("#EA580C"))
    c.roundRect(sx, sy - sum_h, sum_w, sum_h, 3 * mm, fill=1, stroke=1)
    c.setFont(rep.PDF_REG, 8.8); c.setFillColor(rl_colors.HexColor("#44403C"))
    c.drawString(sx + 4 * mm, sy - 8 * mm, "Hizmet Ara Toplam (KDV Hariç):")
    c.drawRightString(sx + sum_w - 4 * mm, sy - 8 * mm, format_tl(brut_before_disc))
    c.drawString(sx + 4 * mm, sy - 15 * mm, f"Kurumsal İndirim (%{disc_pct:.0f}):")
    c.drawRightString(sx + sum_w - 4 * mm, sy - 15 * mm, f"-{format_tl(disc_amt)}" if disc_amt > 0 else "0,00 ₺")
    c.drawString(sx + 4 * mm, sy - 22 * mm, "KDV Matrahı (Net Tutar):")
    c.drawRightString(sx + sum_w - 4 * mm, sy - 22 * mm, format_tl(matrah))
    c.drawString(sx + 4 * mm, sy - 29 * mm, f"Hesaplanan KDV (%{vat_rate:.0f}):")
    c.drawRightString(sx + sum_w - 4 * mm, sy - 29 * mm, format_tl(vat_amt))
    c.setFillColor(rl_colors.HexColor("#EA580C")); c.rect(sx + 0.5, sy - sum_h + 0.5, sum_w - 1, 9.5 * mm, fill=1, stroke=0)
    c.setFillColor(rl_colors.white); c.setFont(rep.PDF_BOLD, 10.2)
    c.drawString(sx + 4 * mm, sy - sum_h + 3.2 * mm, "ÖDENECEK TOPLAM:")
    c.drawRightString(sx + sum_w - 4 * mm, sy - sum_h + 3.2 * mm, format_tl(total_incl))

    # Sol tarafta Sevk Özeti & Barkod
    c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(rep.PDF_BOLD, 9)
    c.drawString(m, sy - 7 * mm, "GÖNDERİ & SEVKİYAT REFERANSI")
    c.setFont(rep.PDF_REG, 8.2); c.setFillColor(rl_colors.HexColor("#44403C"))
    c.drawString(m, sy - 13 * mm, f"Gönderici: {shipment['gonderici_ad'][:38]} ({shipment['gonderici_il']})")
    c.drawString(m, sy - 18.5 * mm, f"Alıcı: {shipment['alici_ad'][:38]} ({shipment['alici_il']})")
    c.drawString(m, sy - 24 * mm, f"Araç / Kurye: {shipment['arac_plaka'] or '-'} / {shipment['kurye_adi'] or '-'}")
    code128.Code128(shipment["takip_no"], barHeight=12 * mm, barWidth=0.38 * mm).drawOn(c, m, sy - 41 * mm)

    c.setFillColor(rl_colors.HexColor("#64748B")); c.setFont(rep.PDF_REG, 7.5)
    c.drawCentredString(w / 2, 12 * mm, f"{company} — Elektronik KDV'li Kargo Fatura Taslağı | ETTN: {ettn}")
    c.save()


def generate_batch_labels_pdf(shipments: List[Dict[str, Any]], filepath: str, settings: Optional[Dict[str, str]] = None) -> int:
    """Seçilen kargoları tek A4 sayfaya 4'lü (2x2) kesim çizgili profesyonel toplu kargo etiketi PDF olarak üretir."""
    if not shipments:
        raise ValueError("Toplu etiket üretmek için en az bir kargo seçilmelidir.")
    rep._ensure_pdf_fonts()
    cfg = settings or DEFAULT_SETTINGS
    company = cfg.get("firma_adi", DEFAULT_SETTINGS["firma_adi"]).strip() or DEFAULT_SETTINGS["firma_adi"]

    c = pdf_canvas.Canvas(filepath, pagesize=A4)
    w, h = A4
    mx, my, gx, gy = 9 * mm, 9 * mm, 6 * mm, 6 * mm
    cw = (w - 2 * mx - gx) / 2
    ch = (h - 2 * my - gy) / 2

    for idx, sh in enumerate(shipments):
        slot = idx % 4
        if idx > 0 and slot == 0:
            c.showPage()
        if slot == 0:
            # Sayfa ortası kesim kılavuz çizgileri
            c.saveState()
            c.setStrokeColor(rl_colors.HexColor("#CBD5E1")); c.setDash(3, 3); c.setLineWidth(0.6)
            c.line(w / 2, my / 2, w / 2, h - my / 2)
            c.line(mx / 2, h / 2, w - mx / 2, h / 2)
            c.restoreState()

        col_i, row_i = slot % 2, slot // 2
        x0 = mx + col_i * (cw + gx)
        y0 = h - my - (row_i + 1) * ch - row_i * gy

        # Dış kart çerçevesi
        c.setFillColor(rl_colors.white); c.setStrokeColor(rl_colors.HexColor("#443C36")); c.setLineWidth(1)
        c.roundRect(x0, y0, cw, ch, 3 * mm, fill=1, stroke=1)

        # Üst Obsidyen + Bakır Başlık
        c.setFillColor(rl_colors.HexColor("#1C1917")); c.roundRect(x0, y0 + ch - 15 * mm, cw, 15 * mm, 3 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.HexColor("#EA580C")); c.rect(x0, y0 + ch - 15 * mm, 3.2 * mm, 15 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.white); c.setFont(rep.PDF_BOLD, 9.5)
        c.drawString(x0 + 5.5 * mm, y0 + ch - 6.5 * mm, company[:26])
        c.setFillColor(rl_colors.HexColor("#FDBA74")); c.setFont(rep.PDF_BOLD, 8.5)
        c.drawString(x0 + 5.5 * mm, y0 + ch - 12 * mm, sh["takip_no"])
        c.setFillColor(rl_colors.white); c.setFont(rep.PDF_REG, 7.2)
        c.drawRightString(x0 + cw - 3 * mm, y0 + ch - 12 * mm, format_dt_tr(sh["tahmini_teslimat"])[:10])

        # Rota Şeridi
        oc = TURKEY_CITIES.get(sh["gonderici_il"], (0, 0, "", "00"))[3]
        dc = TURKEY_CITIES.get(sh["alici_il"], (0, 0, "", "00"))[3]
        c.setFillColor(rl_colors.HexColor("#FBF7F0")); c.rect(x0 + 0.6, y0 + ch - 25 * mm, cw - 1.2, 10 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(rep.PDF_BOLD, 10)
        c.drawCentredString(x0 + cw / 2, y0 + ch - 21.5 * mm, f"{oc} {sh['gonderici_il'].upper()}  →  {dc} {sh['alici_il'].upper()}")

        # Code128 Barkod + QR
        code128.Code128(sh["takip_no"], barHeight=13 * mm, barWidth=0.33 * mm).drawOn(c, x0 + 3.5 * mm, y0 + ch - 41 * mm)
        qr_d = f"TAKIP:{sh['takip_no']}\nROTA:{sh['gonderici_il']}->{sh['alici_il']}\nALICI:{sh['alici_ad']}\nPIN:{sh.get('teslim_kodu', '')}"
        c.drawImage(rep._make_qr_reader(qr_d), x0 + cw - 23.5 * mm, y0 + ch - 48 * mm, width=20.5 * mm, height=20.5 * mm)
        c.setFillColor(rl_colors.HexColor("#57534E")); c.setFont(rep.PDF_BOLD, 7.6)
        c.drawString(x0 + 4.5 * mm, y0 + ch - 46.5 * mm, f"{sh['agirlik']} kg  |  {sh['desi']} desi  |  PIN: {sh.get('teslim_kodu') or '-'}")

        # Gönderici & Alıcı Kutuları
        c.setStrokeColor(rl_colors.HexColor("#DED6CA")); c.setLineWidth(0.6)
        c.line(x0 + 3 * mm, y0 + ch - 50 * mm, x0 + cw - 3 * mm, y0 + ch - 50 * mm)
        c.setFillColor(rl_colors.HexColor("#C2410C")); c.setFont(rep.PDF_BOLD, 7.4)
        c.drawString(x0 + 4 * mm, y0 + ch - 55 * mm, "GÖNDERİCİ:")
        c.setFillColor(rl_colors.HexColor("#0F172A")); c.setFont(rep.PDF_BOLD, 8)
        c.drawString(x0 + 23 * mm, y0 + ch - 55 * mm, sh["gonderici_ad"][:28])
        c.setFont(rep.PDF_REG, 7.3)
        c.drawString(x0 + 4 * mm, y0 + ch - 60 * mm, f"{sh['gonderici_il']}/{sh['gonderici_ilce']} • {sh['gonderici_tel']}")

        c.setFillColor(rl_colors.HexColor("#0F766E")); c.setFont(rep.PDF_BOLD, 7.8)
        c.drawString(x0 + 4 * mm, y0 + ch - 68 * mm, "ALICI:")
        c.setFillColor(rl_colors.HexColor("#0F172A")); c.setFont(rep.PDF_BOLD, 8.8)
        c.drawString(x0 + 16 * mm, y0 + ch - 68 * mm, sh["alici_ad"][:28])
        c.setFont(rep.PDF_REG, 7.6)
        c.drawString(x0 + 4 * mm, y0 + ch - 73.5 * mm, f"Tel: {sh['alici_tel']}  |  {sh['alici_il']} / {sh['alici_ilce']}")
        for li, ln in enumerate(rep._wrap_text(sh["alici_adres"], 42)[:3]):
            c.drawString(x0 + 4 * mm, y0 + ch - (79 + li * 4.4) * mm, ln)

        # Araç, Şube, Ödeme & Özel Etiket Alt Bandı
        c.setFillColor(rl_colors.HexColor("#F8FAFC")); c.rect(x0 + 0.6, y0 + 14 * mm, cw - 1.2, 22 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(rep.PDF_REG, 7.4)
        c.drawString(x0 + 4 * mm, y0 + 31 * mm, f"Şube: {sh['mevcut_sube'][:36]}")
        c.drawString(x0 + 4 * mm, y0 + 25.5 * mm, f"Araç: {sh['arac_plaka'] or '-'}  |  Kurye: {sh['kurye_adi'] or '-'}")
        c.setFont(rep.PDF_BOLD, 8)
        c.setFillColor(rl_colors.HexColor("#BE123C") if sh["ozel_etiketler"] else rl_colors.HexColor("#44403C"))
        c.drawString(x0 + 4 * mm, y0 + 18.5 * mm, f"Etiket: {(sh['ozel_etiketler'] or 'Standart')[:38]}")

        # Ödeme / COD Şeridi
        is_cod = sh["odeme_turu"] == "Kapıda Ödeme"
        c.setFillColor(rl_colors.HexColor("#EA580C") if is_cod else rl_colors.HexColor("#292524"))
        c.roundRect(x0 + 3 * mm, y0 + 3.5 * mm, cw - 6 * mm, 8.5 * mm, 2 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.white); c.setFont(rep.PDF_BOLD, 8.2)
        cod_amt = float(sh.get("kapida_urun_bedeli") or 0)
        pay_txt = f"KAPIDA ÖDEME • TAHSİLAT: {format_tl(cod_amt)}" if (is_cod and cod_amt > 0) else f"{sh['odeme_turu'].upper()}  |  {format_tl(float(sh['ucret']))}"
        c.drawCentredString(x0 + cw / 2, y0 + 6.3 * mm, pay_txt)

    c.save()
    return len(shipments)


def generate_karagoz_icon(base_dir: str, force: bool = False) -> str:
    """Karagöz Express Obsidyen & Bakır Turuncu özel çok çözünürlüklü .ico ve .png logosunu üretir."""
    ico_path = os.path.join(base_dir, "karagoz_logo.ico")
    png_path = os.path.join(base_dir, "karagoz_logo.png")
    if not force and os.path.exists(ico_path) and os.path.exists(png_path):
        return ico_path
    sz = 512
    img = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
    dr = ImageDraw.Draw(img)

    # Obsidyen koyu yuvarlak kare zemin + Bakır Turuncu çerçeve
    dr.rounded_rectangle([18, 18, sz - 18, sz - 18], radius=108, fill=(28, 25, 23, 255), outline=(234, 88, 12, 255), width=22)
    # Üst hız şeritleri (bakır ve kehribar)
    dr.rounded_rectangle([72, 92, 240, 122], radius=14, fill=(234, 88, 12, 255))
    dr.rounded_rectangle([72, 138, 188, 162], radius=11, fill=(253, 186, 116, 255))
    # İzometrik kargo küpü + ileri hız oku
    dr.polygon([(260, 135), (395, 198), (395, 342), (260, 405), (125, 342), (125, 198)], fill=(234, 88, 12, 255))
    dr.polygon([(260, 135), (395, 198), (260, 260), (125, 198)], fill=(251, 146, 60, 255))
    dr.polygon([(260, 260), (395, 198), (395, 342), (260, 405)], fill=(194, 65, 12, 255))
    # Paket üzerindeki beyaz hızlı ok / 'K' vektör çizgisi
    dr.polygon([(176, 255), (275, 255), (275, 224), (355, 282), (275, 340), (275, 309), (176, 309)], fill=(250, 247, 242, 255))
    # Alt teal aksan çizgisi
    dr.rounded_rectangle([120, 424, 392, 448], radius=12, fill=(13, 148, 136, 255))

    img.resize((256, 256), Image.LANCZOS).save(png_path, format="PNG")
    img.save(ico_path, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ico_path
