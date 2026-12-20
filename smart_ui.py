#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
smart_ui.py - Karagöz Express İleri Sunum Arayüz Bileşenleri:
1. Canvas Tabanlı Dijital İmza Alanı (SignaturePad -> PNG)
2. Üst Menü Desi ve Fiyat Hesaplayıcı Penceresi
3. Doğal Türkçe Akıllı Arama Çubuğu ve Örnek Sorgu Çipleri
4. Şube ve Kurye Performans Karnesi (SLA) Sekmesi + Yönetici Özet PDF
"""

import os
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import filedialog, messagebox, ttk
from typing import Any, Callable, Dict, List, Optional

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from PIL import Image, ImageDraw

from analytics import compute_branch_courier_scorecards, parse_and_execute_smart_search
from cities_tr import get_city_plate, get_city_region
from database import (
    PAYMENT_TYPES,
    ROLE_ADMIN,
    ROLE_STAFF,
    TURKEY_SORTED_CITIES,
    calculate_fee,
    estimate_delivery_hours,
    format_dt_tr,
    format_tl,
    dt_to_iso,
)
from reports import generate_executive_summary_pdf, open_file_os


class SignaturePad(ctk.CTkFrame):
    """Alıcının fareyle imza atıp doğrudan deliveries/ klasörüne PNG kaydedebildiği Canvas bileşeni."""

    def __init__(self, master, width: int = 340, height: int = 115, font_family: str = "Bahnschrift", **kwargs):
        super().__init__(master, **kwargs)
        self.pad_w, self.pad_h = width, height
        self._last_xy: Optional[tuple] = None
        self._stroke_count = 0
        self._img = Image.new("RGB", (width, height), (255, 255, 255))
        self._pil_draw = ImageDraw.Draw(self._img)

        top = ctk.CTkFrame(self, fg_color="transparent")
        top.pack(fill="x", padx=6, pady=(4, 2))
        ctk.CTkLabel(top, text="✍ Alıcı Dijital İmzası (Fareyle Çiziniz)", font=ctk.CTkFont(family=font_family, size=11, weight="bold")).pack(side="left")
        ctk.CTkButton(top, text="Temizle", width=66, height=24, fg_color="#64748B", hover_color="#475569", command=self.clear).pack(side="right")

        self.canvas = tk.Canvas(self, width=width, height=height, bg="#FFFFFF", highlightthickness=1, highlightbackground="#C2410C", cursor="pencil")
        self.canvas.pack(padx=6, pady=(0, 6))
        self._draw_placeholder()

        self.canvas.bind("<Button-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)

    def _draw_placeholder(self) -> None:
        self.canvas.create_line(18, self.pad_h - 22, self.pad_w - 18, self.pad_h - 22, fill="#E2E8F0", dash=(4, 3), tags="guide")
        self.canvas.create_text(self.pad_w // 2, self.pad_h - 11, text="İmza Çizgisi", fill="#94A3B8", font=("Trebuchet MS", 8), tags="guide")

    def _on_press(self, event) -> None:
        self._last_xy = (event.x, event.y)
        self.canvas.create_oval(event.x - 1, event.y - 1, event.x + 1, event.y + 1, fill="#122A54", outline="#122A54")
        self._pil_draw.ellipse([event.x - 1, event.y - 1, event.x + 1, event.y + 1], fill=(18, 42, 84))
        self._stroke_count += 1

    def _on_drag(self, event) -> None:
        if self._last_xy:
            x0, y0 = self._last_xy
            x1, y1 = max(0, min(self.pad_w, event.x)), max(0, min(self.pad_h, event.y))
            self.canvas.create_line(x0, y0, x1, y1, fill="#122A54", width=2.6, capstyle=tk.ROUND, smooth=True)
            self._pil_draw.line([(x0, y0), (x1, y1)], fill=(18, 42, 84), width=3)
            self._last_xy = (x1, y1)
            self._stroke_count += 1

    def _on_release(self, _event) -> None:
        self._last_xy = None

    def has_signature(self) -> bool:
        return self._stroke_count >= 3

    def clear(self) -> None:
        self.canvas.delete("all")
        self._img = Image.new("RGB", (self.pad_w, self.pad_h), (255, 255, 255))
        self._pil_draw = ImageDraw.Draw(self._img)
        self._stroke_count = 0
        self._last_xy = None
        self._draw_placeholder()

    def save_png(self, filepath: str) -> str:
        os.makedirs(os.path.dirname(filepath), exist_ok=True)
        self._img.save(filepath, format="PNG")
        return filepath


def open_desi_calculator_dialog(app: Any) -> None:
    """Üst menüden açılan pratik Desi, Mesafe, Tahmini Ücret ve Teslim Süresi Hesaplayıcı penceresi."""
    p = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")
    win = ctk.CTkToplevel(app)
    win.title("Desi, Fiyat ve Teslim Süresi Hesaplayıcı")
    win.geometry("620x590")
    win.configure(fg_color=p["bg"])
    win.transient(app)
    win.grab_set()

    hdr = ctk.CTkFrame(win, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["border"])
    hdr.pack(fill="x", padx=16, pady=(14, 10))
    ctk.CTkLabel(hdr, text="📐 Desi, Ücret ve Tahmini Teslim Süresi Hesaplayıcı", font=ctk.CTkFont(family=ff, size=16, weight="bold"), text_color=p["text"]).pack(anchor="w", padx=14, pady=(10, 2))
    ctk.CTkLabel(hdr, text="Kargo kaydı açmadan önce en × boy × yükseklik (cm) ve güzergâha göre anlık fiyat hesaplayın.", font=ctk.CTkFont(family=ff, size=11), text_color=p["text_muted"]).pack(anchor="w", padx=14, pady=(0, 10))

    form = ctk.CTkFrame(win, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["border"])
    form.pack(fill="x", padx=16, pady=6)
    for col in range(4):
        form.grid_columnconfigure(col, weight=1)

    ctk.CTkLabel(form, text="En (cm)", font=ctk.CTkFont(family=ff, size=11, weight="bold")).grid(row=0, column=0, sticky="w", padx=10, pady=(10, 2))
    ctk.CTkLabel(form, text="Boy (cm)", font=ctk.CTkFont(family=ff, size=11, weight="bold")).grid(row=0, column=1, sticky="w", padx=10, pady=(10, 2))
    ctk.CTkLabel(form, text="Yükseklik (cm)", font=ctk.CTkFont(family=ff, size=11, weight="bold")).grid(row=0, column=2, sticky="w", padx=10, pady=(10, 2))
    ctk.CTkLabel(form, text="Ağırlık (kg)", font=ctk.CTkFont(family=ff, size=11, weight="bold")).grid(row=0, column=3, sticky="w", padx=10, pady=(10, 2))

    e_en, e_boy, e_yuk, e_kg = ctk.CTkEntry(form), ctk.CTkEntry(form), ctk.CTkEntry(form), ctk.CTkEntry(form)
    for idx, (ent, defv) in enumerate([(e_en, "40"), (e_boy, "30"), (e_yuk, "25"), (e_kg, "6.5")]):
        ent.insert(0, defv)
        ent.grid(row=1, column=idx, sticky="ew", padx=10, pady=(0, 10))

    ctk.CTkLabel(form, text="Çıkış İli", font=ctk.CTkFont(family=ff, size=11, weight="bold")).grid(row=2, column=0, columnspan=2, sticky="w", padx=10, pady=(4, 2))
    ctk.CTkLabel(form, text="Varış İli", font=ctk.CTkFont(family=ff, size=11, weight="bold")).grid(row=2, column=2, columnspan=2, sticky="w", padx=10, pady=(4, 2))
    cb_orig = ctk.CTkComboBox(form, values=TURKEY_SORTED_CITIES); cb_orig.set("İstanbul")
    cb_dest = ctk.CTkComboBox(form, values=TURKEY_SORTED_CITIES); cb_dest.set("Ankara")
    cb_orig.grid(row=3, column=0, columnspan=2, sticky="ew", padx=10, pady=(0, 10))
    cb_dest.grid(row=3, column=2, columnspan=2, sticky="ew", padx=10, pady=(0, 10))

    ctk.CTkLabel(form, text="Ödeme Türü", font=ctk.CTkFont(family=ff, size=11, weight="bold")).grid(row=4, column=0, columnspan=2, sticky="w", padx=10, pady=(2, 2))
    cb_pay = ctk.CTkComboBox(form, values=PAYMENT_TYPES); cb_pay.set(PAYMENT_TYPES[0])
    cb_pay.grid(row=5, column=0, columnspan=2, sticky="ew", padx=10, pady=(0, 12))

    chk_f = ctk.CTkFrame(form, fg_color="transparent")
    chk_f.grid(row=4, column=2, rowspan=2, columnspan=2, sticky="nsew", padx=10, pady=4)
    v_fr, v_co, v_ex, v_se = ctk.BooleanVar(), ctk.BooleanVar(), ctk.BooleanVar(), ctk.BooleanVar()
    ctk.CTkCheckBox(chk_f, text="Kırılabilir", variable=v_fr).grid(row=0, column=0, sticky="w", padx=4, pady=2)
    ctk.CTkCheckBox(chk_f, text="Soğuk Zincir", variable=v_co).grid(row=0, column=1, sticky="w", padx=4, pady=2)
    ctk.CTkCheckBox(chk_f, text="Ekspres / Acil", variable=v_ex).grid(row=1, column=0, sticky="w", padx=4, pady=2)
    ctk.CTkCheckBox(chk_f, text="Hassas / Sıvı", variable=v_se).grid(row=1, column=1, sticky="w", padx=4, pady=2)

    res_card = ctk.CTkFrame(win, fg_color=p["card_alt"], corner_radius=12, border_width=1, border_color=p["accent"])
    res_card.pack(fill="both", expand=True, padx=16, pady=8)
    lbl_total = ctk.CTkLabel(res_card, text="Tahmini Ücret: -", font=ctk.CTkFont(family=ff, size=24, weight="bold"), text_color=p["accent"])
    lbl_total.pack(anchor="w", padx=16, pady=(12, 4))
    lbl_detail = ctk.CTkLabel(res_card, text="", justify="left", font=ctk.CTkFont(family=ff, size=12), text_color=p["text"])
    lbl_detail.pack(anchor="w", padx=16, pady=(2, 12))

    last_calc: Dict[str, Any] = {}

    def _calc(*_):
        try:
            en = float((e_en.get() or "0").replace(",", "."))
            boy = float((e_boy.get() or "0").replace(",", "."))
            yuk = float((e_yuk.get() or "0").replace(",", "."))
            kg = float((e_kg.get() or "0").replace(",", "."))
            if min(en, boy, yuk, kg) <= 0:
                raise ValueError
            desi = round((en * boy * yuk) / 3000.0, 2)
            orig, dest = cb_orig.get(), cb_dest.get()
            fee = calculate_fee(orig, dest, kg, desi, cb_pay.get(), v_fr.get(), v_co.get(), v_ex.get(), v_se.get(), app.db.get_settings())
            hrs = estimate_delivery_hours(orig, dest, v_ex.get())
            eta_tr = format_dt_tr(dt_to_iso(datetime.now() + timedelta(hours=hrs + 2)))
            lbl_total.configure(text=f"Tahmini Ücret: {format_tl(fee['toplam'])}")
            lbl_detail.configure(
                text=(
                    f"• Hacimsel Desi (E×B×Y / 3000): {desi:.2f} desi   |   Ağırlık: {kg:.2f} kg\n"
                    f"• Ücretlendirilen Birim: {fee['ucretlendirilen_birim']:.2f} (Büyük olan baz alınır)\n"
                    f"• Güzergâh & Mesafe: {orig} [{get_city_plate(orig)} • {get_city_region(orig)}] → {dest} [{get_city_plate(dest)} • {get_city_region(dest)}] ({fee['mesafe_km']:.0f} km)\n"
                    f"• Tarife Dağılımı: Baz {format_tl(fee['baz_ucret'])} + Ağırlık/Desi {format_tl(fee['agirlik_ucreti'])} + Mesafe {format_tl(fee['mesafe_ucreti'])} + Ek {format_tl(fee['ek_hizmet'])}\n"
                    f"• Tahmini Teslim Süresi: ~{hrs} saat ({max(1, round(hrs / 24))} iş günü) • Tahmini Varış: {eta_tr}"
                )
            )
            last_calc.update({"orig": orig, "dest": dest, "kg": kg, "desi": desi, "pay": cb_pay.get(), "fr": v_fr.get(), "co": v_co.get(), "ex": v_ex.get(), "se": v_se.get()})
        except ValueError:
            lbl_total.configure(text="Geçerli sayısal ölçü giriniz")
            lbl_detail.configure(text="En, boy, yükseklik (cm) ve ağırlık (kg) alanlarına pozitif sayılar yazınız.")

    for w in (e_en, e_boy, e_yuk, e_kg):
        w.bind("<KeyRelease>", _calc)
    for cb in (cb_orig, cb_dest, cb_pay):
        cb.configure(command=_calc)
    for v in (v_fr, v_co, v_ex, v_se):
        v.trace_add("write", _calc)
    _calc()

    btns = ctk.CTkFrame(win, fg_color="transparent")
    btns.pack(fill="x", padx=16, pady=(2, 14))
    if app.current_user and app.current_user.get("rol") in (ROLE_ADMIN, ROLE_STAFF):
        def _apply_to_new():
            if not last_calc:
                return
            win.destroy()
            app.navigate("new_shipment")
            try:
                app.ns_g_il.set(last_calc["orig"]); app.ns_a_il.set(last_calc["dest"])
                app.ns_agirlik.delete(0, "end"); app.ns_agirlik.insert(0, str(last_calc["kg"]))
                app.ns_desi.delete(0, "end"); app.ns_desi.insert(0, str(last_calc["desi"]))
                app.ns_odeme.set(last_calc["pay"])
                app.ns_fragile.set(last_calc["fr"]); app.ns_cold.set(last_calc["co"])
                app.ns_express.set(last_calc["ex"]); app.ns_sensitive.set(last_calc["se"])
                app._recalc_preview()
            except Exception:
                pass
        ctk.CTkButton(btns, text="📦 Bu Bilgilerle Yeni Kargo Aç", height=36, fg_color=p["accent"], hover_color=p["accent_hover"], command=_apply_to_new).pack(side="left")
    ctk.CTkButton(btns, text="Kapat", width=96, height=36, fg_color="#64748B", hover_color="#475569", command=win.destroy).pack(side="right")


def build_smart_search_bar(parent, app: Any, on_apply: Callable[[List[Dict[str, Any]], str], None]) -> Dict[str, Any]:
    """Kargo listesinin üstüne doğal Türkçe sorguları çözen yerel Akıllı Arama çubuğunu yerleştirir."""
    p = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")
    box = ctk.CTkFrame(parent, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["accent"])
    box.pack(fill="x", padx=14, pady=(8, 4))

    row1 = ctk.CTkFrame(box, fg_color="transparent")
    row1.pack(fill="x", padx=10, pady=(8, 4))
    ctk.CTkLabel(row1, text="🧠 Akıllı Arama:", font=ctk.CTkFont(family=ff, size=12, weight="bold"), text_color=p["accent"]).pack(side="left", padx=(0, 8))
    ent = ctk.CTkEntry(row1, height=34, placeholder_text='Örn: "Ankara çıkışlı gecikmiş kargolar", "kapıda ödemesi bekleyen gönderiler", "bu hafta en çok teslimat yapan kurye"')
    ent.pack(side="left", fill="x", expand=True, padx=(0, 8))

    banner = ctk.CTkLabel(box, text="", font=ctk.CTkFont(family=ff, size=11, weight="bold"), text_color=p["accent"], anchor="w", justify="left")

    def _run_smart(preset: Optional[str] = None):
        if preset is not None:
            ent.delete(0, "end"); ent.insert(0, preset)
        q = ent.get().strip()
        if not q:
            banner.pack_forget()
            on_apply(app.db.get_all_shipments(), "")
            return
        res = parse_and_execute_smart_search(app.db, q, app.db.get_all_shipments())
        msg = res["insight"] or res["summary"]
        banner.configure(text=msg, text_color="#16A34A" if res["insight"] else p["accent"])
        banner.pack(fill="x", padx=12, pady=(0, 6))
        on_apply(res["shipments"], msg)

    def _clear():
        ent.delete(0, "end")
        banner.pack_forget()
        on_apply(app.db.get_all_shipments(), "")

    ent.bind("<Return>", lambda _e: _run_smart())
    ctk.CTkButton(row1, text="Akıllı Filtrele", width=116, height=34, fg_color=p["accent"], hover_color=p["accent_hover"], command=_run_smart).pack(side="left", padx=(0, 6))
    ctk.CTkButton(row1, text="Temizle", width=76, height=34, fg_color="#64748B", hover_color="#475569", command=_clear).pack(side="left")

    chips = ctk.CTkFrame(box, fg_color="transparent")
    chips.pack(fill="x", padx=10, pady=(0, 6))
    ctk.CTkLabel(chips, text="Hızlı Örnekler:", font=ctk.CTkFont(family=ff, size=10), text_color=p["text_muted"]).pack(side="left", padx=(0, 6))
    examples = [
        "Ankara çıkışlı gecikmiş kargolar",
        "kapıda ödemesi bekleyen gönderiler",
        "soğuk zincir paketler",
        "bu hafta en çok teslimat yapan kurye",
        "teslim edilemeyen kargolar",
    ]
    for ex in examples:
        ctk.CTkButton(
            chips, text=ex, height=24, corner_radius=12, fg_color=p["card_alt"], hover_color=p["accent"],
            text_color=p["text"], font=ctk.CTkFont(family=ff, size=10), command=lambda t=ex: _run_smart(t),
        ).pack(side="left", padx=3)

    return {"entry": ent, "run": _run_smart, "clear": _clear}


def render_performance_scorecard_tab(parent, app: Any) -> None:
    """Şube ve Kurye Performans Karnesi (SLA, Ort. Süre, İade & Hasar) sekmesi ve Yönetici Özet PDF."""
    p = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")
    data = compute_branch_courier_scorecards(app.db)
    sm = data["summary"]

    scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
    scroll.pack(fill="both", expand=True)

    # Üst Başlık + Yönetici Özet PDF Butonu
    top = ctk.CTkFrame(scroll, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["border"])
    top.pack(fill="x", padx=6, pady=(4, 8))
    left = ctk.CTkFrame(top, fg_color="transparent"); left.pack(side="left", padx=14, pady=10)
    ctk.CTkLabel(left, text="🏆 Şube ve Kurye Performans Karnesi (SLA & Kalite Ölçümü)", font=ctk.CTkFont(family=ff, size=16, weight="bold"), text_color=p["text"]).pack(anchor="w")
    ctk.CTkLabel(left, text=f"Lider Şube: {sm['en_iyi_sube']}   •   Lider Kurye: {sm['en_iyi_kurye']}", font=ctk.CTkFont(family=ff, size=11), text_color=p["text_muted"]).pack(anchor="w")

    def _export_exec_pdf():
        path = filedialog.asksaveasfilename(title="Yönetici Özet PDF Raporu Kaydet", defaultextension=".pdf", initialfile=f"Yonetici_Ozet_Raporu_{datetime.now():%Y%m%d_%H%M}.pdf", filetypes=[("PDF", "*.pdf")])
        if not path:
            return
        if hasattr(app, "run_async_export"):
            app.run_async_export(
                "Yönetici Özet PDF hazırlanıyor...",
                lambda: generate_executive_summary_pdf(app.db, path, app.db.get_settings()),
                on_done=lambda _r: (
                    app.db.log_audit(app.current_user, "Yönetici Özet PDF Raporu", f"Grafikli yönetici özet PDF raporu oluşturuldu: {os.path.basename(path)}"),
                    open_file_os(path) if messagebox.askyesno("Rapor Oluşturuldu", f"Grafikli Yönetici Özet PDF Raporu kaydedildi:\n{path}\n\nŞimdi açmak ister misiniz?") else None,
                ),
            )
            return
        try:
            generate_executive_summary_pdf(app.db, path, app.db.get_settings())
            app.db.log_audit(app.current_user, "Yönetici Özet PDF Raporu", f"Grafikli yönetici özet PDF raporu oluşturuldu: {os.path.basename(path)}")
            if messagebox.askyesno("Rapor Oluşturuldu", f"Grafikli Yönetici Özet PDF Raporu kaydedildi:\n{path}\n\nŞimdi açmak ister misiniz?"):
                open_file_os(path)
        except Exception as exc:
            messagebox.showerror("PDF Hatası", str(exc))

    ctk.CTkButton(top, text="📄 Yönetici Özet PDF Raporu", height=38, width=215, fg_color=p["accent"], hover_color=p["accent_hover"], font=ctk.CTkFont(family=ff, size=12, weight="bold"), command=_export_exec_pdf).pack(side="right", padx=14, pady=10)

    # 5 KPI Kartı
    kpi_row = ctk.CTkFrame(scroll, fg_color="transparent")
    kpi_row.pack(fill="x", padx=6, pady=(0, 8))
    for i in range(5):
        kpi_row.grid_columnconfigure(i, weight=1)
    kpis = [
        ("Genel SLA (Zamanında)", f"%{sm['genel_sla']:.1f}", "#16A34A"),
        ("Ort. Teslim Süresi", f"{sm['genel_ort_saat']:.1f} saat", "#0D9488"),
        ("İade / Başarısız Oranı", f"%{sm['genel_iade_orani']:.1f}", "#D97706"),
        ("Hasar / Kayıp Oranı", f"%{sm['genel_hasar_orani']:.1f}", "#E11D48"),
        ("Dijital İmzalı Teslim", f"{sm['imzali_teslim_sayisi']} / {sm['teslim_edilen']}", p["accent"]),
    ]
    for i, (t, v, col) in enumerate(kpis):
        c = ctk.CTkFrame(kpi_row, fg_color=p["card"], corner_radius=10, border_width=1, border_color=p["border"])
        c.grid(row=0, column=i, sticky="ew", padx=4)
        ctk.CTkFrame(c, height=4, fg_color=col, corner_radius=2).pack(fill="x", padx=8, pady=(6, 4))
        ctk.CTkLabel(c, text=t, font=ctk.CTkFont(family=ff, size=11), text_color=p["text_muted"]).pack(anchor="w", padx=10)
        ctk.CTkLabel(c, text=v, font=ctk.CTkFont(family=ff, size=19, weight="bold"), text_color=col).pack(anchor="w", padx=10, pady=(0, 8))

    # Gömülü Matplotlib Karşılaştırma Grafikleri (Şube SLA + Kurye SLA)
    charts = ctk.CTkFrame(scroll, fg_color="transparent")
    charts.pack(fill="x", padx=6, pady=(0, 8))
    charts.grid_columnconfigure(0, weight=1); charts.grid_columnconfigure(1, weight=1)

    for col_i, (title, rows_d, name_k) in enumerate([
        ("Şube Bazlı Zamanında Teslimat (SLA %)", data["branches"][:7], "sube_adi"),
        ("Kurye Bazlı Zamanında Teslimat (SLA %)", data["couriers"][:7], "kurye_adi"),
    ]):
        cf = ctk.CTkFrame(charts, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["border"])
        cf.grid(row=0, column=col_i, sticky="nsew", padx=4)
        fig = Figure(figsize=(5.4, 2.7), dpi=96, facecolor=p["card"])
        if hasattr(app, "fig_registry"):
            app.fig_registry.register("analytics", fig)
        ax = fig.add_subplot(111, facecolor=p["card"])
        if rows_d:
            names = [r[name_k].replace(" Aktarma Merkezi", " Akt.").replace(" Şubesi", "")[:20] for r in rows_d][::-1]
            vals = [r["sla_yuzde"] for r in rows_d][::-1]
            bar_cols = ["#16A34A" if v >= 85 else "#D97706" if v >= 70 else "#E11D48" for v in vals]
            ax.barh(names, vals, color=bar_cols, height=0.58)
            ax.set_xlim(0, 114)
            for idx, v in enumerate(vals):
                ax.text(v + 2, idx, f"%{v:.0f}", va="center", fontsize=8, fontweight="bold", color=p["text"])
        ax.set_title(title, fontsize=10, fontweight="bold", color=p["text"])
        ax.tick_params(colors=p["text"], labelsize=8)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        for sp in ("bottom", "left"):
            ax.spines[sp].set_color(p["border"])
        ax.grid(axis="x", linestyle="--", alpha=0.25, color=p["text_muted"])
        fig.tight_layout()
        cv = FigureCanvasTkAgg(fig, master=cf)
        cv.draw()
        cv.get_tk_widget().pack(fill="both", expand=True, padx=6, pady=6)

    # Şube & Kurye Karne Tabloları
    def _build_score_tree(title: str, rows_d: List[Dict[str, Any]], name_k: str, col0_lbl: str):
        box = ctk.CTkFrame(scroll, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["border"])
        box.pack(fill="x", padx=6, pady=(0, 8))
        ctk.CTkLabel(box, text=title, font=ctk.CTkFont(family=ff, size=13, weight="bold"), text_color=p["text"]).pack(anchor="w", padx=12, pady=(8, 4))
        tf = ctk.CTkFrame(box, fg_color="transparent"); tf.pack(fill="x", padx=10, pady=(0, 10))
        cols = ("ad", "top", "tes", "imz", "sla", "sure", "iad", "has", "puan", "not")
        tv = ttk.Treeview(tf, columns=cols, show="headings", height=min(8, max(4, len(rows_d))))
        specs = [("ad", col0_lbl, 230), ("top", "Gönderi", 68), ("tes", "Teslim", 64), ("imz", "İmzalı", 64), ("sla", "SLA %", 72), ("sure", "Ort. Süre", 86), ("iad", "İade %", 72), ("has", "Hasar %", 74), ("puan", "Puan", 64), ("not", "Karne Notu", 82)]
        for c_id, h_lbl, cw in specs:
            tv.heading(c_id, text=h_lbl); tv.column(c_id, width=cw, anchor="w" if c_id == "ad" else "center")
        tv.tag_configure("good", foreground="#16A34A")
        tv.tag_configure("mid", foreground="#EA580C")
        tv.tag_configure("bad", foreground="#E11D48")
        for r in rows_d:
            tag = "good" if r["karne_notu"] in ("A+", "A") else ("mid" if r["karne_notu"] == "B" else "bad")
            tv.insert("", "end", values=(r[name_k], r["toplam_gonderi"], r["teslim_edilen"], r["imzali_teslim"], f"%{r['sla_yuzde']:.1f}", f"{r['ort_teslim_saat']:.1f} sa", f"%{r['iade_orani']:.1f}", f"%{r['hasar_orani']:.1f}", f"{r['performans_puani']:.1f}", r["karne_notu"]), tags=(tag,))
        tv.pack(fill="x", expand=True)

    _build_score_tree("🏢 Şube ve Aktarma Merkezi Performans Karnesi", data["branches"], "sube_adi", "Şube / Aktarma Merkezi")
    _build_score_tree("🚚 Kurye Performans Karnesi", data["couriers"], "kurye_adi", "Kurye Adı")
