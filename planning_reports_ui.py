#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
planning_reports_ui.py - Karagöz Express İleri Planlama, Hedef Takibi ve Dönemsel Rapor Merkezi
1. Lojistik Takvimi & Araç Muayene/Sigorta/Bakım Hatırlatıcısı (Aylık Görsel Ajanda)
2. Hareketsiz ("Takılı Kalmış") Kargo Dedektörü & Şube/Kurye Aylık KPI Hedef Takibi
3. Tarih Aralığı & 7 Coğrafi Bölge Filtreli Dönemsel Rapor Merkezi (PDF + Excel Çıktılı)
"""

import calendar
import os
from datetime import date, datetime, timedelta
from tkinter import filedialog, messagebox
from typing import Any, Dict, List, Optional

import customtkinter as ctk
import openpyxl
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors as rl_colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas as pdf_canvas

import reports as rep
from analytics import compute_period_report, detect_stale_shipments, evaluate_kpi_targets
from cities_tr import TURKEY_REGIONS, get_city_region
from database import (
    DEFAULT_SETTINGS,
    PAYMENT_TYPES,
    ROLE_ADMIN,
    format_dt_tr,
    format_tl,
    now_iso,
)
from reports import open_file_os

TR_MONTHS = [
    "", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
    "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık",
]
TR_WEEKDAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"]


def _fmt_date_tr(iso_d: str) -> str:
    if not iso_d:
        return ""
    try:
        return datetime.strptime(iso_d[:10], "%Y-%m-%d").strftime("%d.%m.%Y")
    except ValueError:
        return iso_d


def _parse_date_iso(tr_text: str) -> str:
    s = (tr_text or "").strip()
    if not s:
        return ""
    for fmt in ("%d.%m.%Y", "%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s[:10], fmt).strftime("%Y-%m-%d")
        except ValueError:
            continue
    raise ValueError(f"Tarih formatı geçersiz ('{s}'). Örnek: 01.12.2026")


# =============================================================================
# 1. LOJİSTİK TAKVİMİ & ARAÇ MUAYENE / SİGORTA / BAKIM HATIRLATICISI
# =============================================================================
def render_calendar_view(parent: Any, app: Any) -> None:
    """Aylık lojistik ETA, sefer kalkış ve araç bakım/muayene görsel takvim ekranı."""
    pal = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")
    today = date.today()
    state = {"year": today.year, "month": today.month, "selected_iso": today.isoformat()}

    wrap = ctk.CTkScrollableFrame(parent, fg_color="transparent")
    wrap.pack(fill="both", expand=True, padx=16, pady=10)

    # Üst Özet Hatırlatma Şeridi
    reminders = app.db.get_upcoming_vehicle_reminders(within_days=30)
    crit_cnt = sum(1 for r in reminders if r["seviye"] == "Kritik")
    rem_bar = app._card(wrap, radius=12, border_color=pal["danger"] if crit_cnt > 0 else pal["border"])
    rem_bar.pack(fill="x", pady=(0, 10))
    ctk.CTkLabel(
        rem_bar,
        text=f"📅  Lojistik Ajanda & Filo Bakım Takibi   •   Önümüzdeki 30 günde {len(reminders)} araç bakım/muayene/sigorta kaydı ({crit_cnt} kritik)",
        font=ctk.CTkFont(family=ff, size=12, weight="bold"),
        text_color=pal["danger"] if crit_cnt > 0 else pal["accent"],
    ).pack(side="left", padx=14, pady=9)

    body = ctk.CTkFrame(wrap, fg_color="transparent")
    body.pack(fill="both", expand=True)
    body.columnconfigure(0, weight=13, uniform="cal")
    body.columnconfigure(1, weight=9, uniform="cal")

    # SOL: AYLIK TAKVİM IZGARASI
    cal_card = app._card(body)
    cal_card.grid(row=0, column=0, padx=(0, 8), sticky="nsew")

    nav = ctk.CTkFrame(cal_card, fg_color="transparent")
    nav.pack(fill="x", padx=14, pady=(12, 8))
    month_lbl = ctk.CTkLabel(nav, text="", font=ctk.CTkFont(family=ff, size=17, weight="bold"), text_color=pal["text"])
    month_lbl.pack(side="left")

    nav_r = ctk.CTkFrame(nav, fg_color="transparent")
    nav_r.pack(side="right")

    grid_box = ctk.CTkFrame(cal_card, fg_color="transparent")
    grid_box.pack(fill="both", expand=True, padx=10, pady=(0, 10))

    leg = ctk.CTkFrame(cal_card, fg_color="transparent")
    leg.pack(fill="x", padx=14, pady=(0, 10))
    ctk.CTkLabel(
        leg, text="📦 Tahmini Teslimat (ETA)   •   🚛 Sefer Kalkışı   •   🔧 Araç Muayene / Sigorta / Bakım",
        font=ctk.CTkFont(family=ff, size=10, weight="bold"), text_color=pal["text_muted"],
    ).pack(side="left")

    # SAĞ: SEÇİLİ GÜN DETAYI + ARAÇ BAKIM/MUAYENE PLANLAYICI
    right_col = ctk.CTkFrame(body, fg_color="transparent")
    right_col.grid(row=0, column=1, padx=(8, 0), sticky="nsew")

    day_card = app._card(right_col)
    day_card.pack(fill="both", expand=True, pady=(0, 10))
    day_title = ctk.CTkLabel(day_card, text="", font=ctk.CTkFont(family=ff, size=14, weight="bold"), text_color=pal["accent"], anchor="w")
    day_title.pack(fill="x", padx=14, pady=(12, 4))
    day_tree_box = ctk.CTkFrame(day_card, fg_color="transparent")
    day_tree_box.pack(fill="both", expand=True, padx=4, pady=(0, 8))
    day_tree = app._build_treeview(day_tree_box, [
        ("tur", "Tür", 108), ("ref", "Takip / Plaka", 120), ("detay", "Açıklama / Güzergâh", 215), ("durum", "Durum", 105),
    ], height=10)

    def _on_day_dbl(_e: Any) -> None:
        sel = day_tree.selection()
        if not sel:
            return
        vals = day_tree.item(sel[0], "values")
        if vals and str(vals[1]).startswith("KRG-"):
            app.open_tracking_for(str(vals[1]))

    day_tree.bind("<Double-1>", _on_day_dbl)

    # Araç Bakım / Muayene / Sigorta Tarih Düzenleyici
    maint_card = app._card(right_col)
    maint_card.pack(fill="x")
    ctk.CTkLabel(
        maint_card, text="🔧  Araç Muayene, Sigorta & Bakım Tarih Planlayıcı",
        font=ctk.CTkFont(family=ff, size=13, weight="bold"), text_color=pal["secondary"], anchor="w",
    ).pack(fill="x", padx=14, pady=(10, 6))

    vehicles = app.db.get_all_vehicles()
    veh_map = {f"{v['plaka']} ({v['arac_tipi']})": v for v in vehicles}
    veh_keys = list(veh_map.keys()) or ["Araç Yok"]

    mf = ctk.CTkFrame(maint_card, fg_color="transparent")
    mf.pack(fill="x", padx=12, pady=(0, 12))
    mf.columnconfigure(0, weight=1, uniform="mf")
    mf.columnconfigure(1, weight=1, uniform="mf")

    ctk.CTkLabel(mf, text="Araç Seçiniz", font=ctk.CTkFont(family=ff, size=11, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=4)
    cb_v = ctk.CTkComboBox(mf, values=veh_keys)
    cb_v.set(veh_keys[0])
    cb_v.grid(row=1, column=0, columnspan=2, sticky="ew", padx=4, pady=(2, 6))

    ctk.CTkLabel(mf, text="TÜVTÜRK Muayene (GG.AA.YYYY)", font=ctk.CTkFont(family=ff, size=10, weight="bold")).grid(row=2, column=0, sticky="w", padx=4)
    ctk.CTkLabel(mf, text="Sigorta Bitiş (GG.AA.YYYY)", font=ctk.CTkFont(family=ff, size=10, weight="bold")).grid(row=2, column=1, sticky="w", padx=4)
    e_muay = ctk.CTkEntry(mf, placeholder_text="GG.AA.YYYY")
    e_sig = ctk.CTkEntry(mf, placeholder_text="GG.AA.YYYY")
    e_muay.grid(row=3, column=0, sticky="ew", padx=4, pady=(2, 6))
    e_sig.grid(row=3, column=1, sticky="ew", padx=4, pady=(2, 6))

    ctk.CTkLabel(mf, text="Sonraki Periyodik Bakım (GG.AA.YYYY)", font=ctk.CTkFont(family=ff, size=10, weight="bold")).grid(row=4, column=0, sticky="w", padx=4)
    e_bak = ctk.CTkEntry(mf, placeholder_text="GG.AA.YYYY")
    e_bak.grid(row=5, column=0, sticky="ew", padx=4, pady=(2, 2))

    def _load_veh_dates(choice: str) -> None:
        v = veh_map.get(choice)
        if not v:
            return
        for ent, col in ((e_muay, "muayene_tarihi"), (e_sig, "sigorta_bitis"), (e_bak, "sonraki_bakim_tarihi")):
            ent.delete(0, "end")
            ent.insert(0, _fmt_date_tr(v.get(col) or ""))

    cb_v.configure(command=_load_veh_dates)
    _load_veh_dates(veh_keys[0])

    def _collect_month_events() -> Dict[str, List[Dict[str, str]]]:
        ev_map: Dict[str, List[Dict[str, str]]] = {}
        for s in app.db.get_all_shipments():
            d_iso = (s.get("tahmini_teslimat") or "")[:10]
            if len(d_iso) == 10:
                ev_map.setdefault(d_iso, []).append({
                    "kind": "eta", "tur": "📦 Kargo ETA", "ref": s["takip_no"],
                    "detay": f"{s['gonderici_il']} → {s['alici_il']} ({s['alici_ad']})", "durum": s["durum"],
                })
        for vg in app.ent.get_all_voyages():
            d_iso = (vg.get("kalkis_zamani") or vg.get("olusturma_zamani") or "")[:10]
            if len(d_iso) == 10:
                ev_map.setdefault(d_iso, []).append({
                    "kind": "voy", "tur": "🚛 Sefer", "ref": vg["sefer_no"],
                    "detay": f"{vg['cikis_il']} → {vg['hedef_il']} ({vg['arac_plaka']})", "durum": vg["durum"],
                })
        for v in app.db.get_all_vehicles():
            for col, lbl in (("muayene_tarihi", "🔧 Muayene"), ("sigorta_bitis", "🛡️ Sigorta"), ("sonraki_bakim_tarihi", "🔧 Bakım")):
                d_iso = (v.get(col) or "")[:10]
                if len(d_iso) == 10:
                    ev_map.setdefault(d_iso, []).append({
                        "kind": "mnt", "tur": lbl, "ref": v["plaka"],
                        "detay": f"{v['arac_tipi']} • {v['bagli_sube']}", "durum": v["durum"],
                    })
        return ev_map

    def _show_day_details(iso_d: str, ev_map: Dict[str, List[Dict[str, str]]]) -> None:
        state["selected_iso"] = iso_d
        items = ev_map.get(iso_d, [])
        day_title.configure(text=f"📌  {_fmt_date_tr(iso_d)} Günü Görev ve Kargoları ({len(items)} kayıt)")
        for ch in day_tree.get_children():
            day_tree.delete(ch)
        for idx, it in enumerate(items):
            tag = "delayed" if it["kind"] == "mnt" else ("out" if it["kind"] == "voy" else ("delivered" if it["durum"] == "Teslim Edildi" else ("even" if idx % 2 == 0 else "odd")))
            day_tree.insert("", "end", values=(it["tur"], it["ref"], it["detay"], it["durum"]), tags=(tag,))

    def _draw_month() -> None:
        for ch in grid_box.winfo_children():
            ch.destroy()
        yr, mo = state["year"], state["month"]
        month_lbl.configure(text=f"📅  {TR_MONTHS[mo]} {yr}")
        ev_map = _collect_month_events()

        for c_i, wd in enumerate(TR_WEEKDAYS):
            grid_box.columnconfigure(c_i, weight=1, uniform="calcol")
            ctk.CTkLabel(grid_box, text=wd, font=ctk.CTkFont(family=ff, size=11, weight="bold"), text_color=pal["text_muted"]).grid(row=0, column=c_i, pady=(0, 4))

        cal = calendar.Calendar(firstweekday=0)
        for r_i, week in enumerate(cal.monthdatescalendar(yr, mo), start=1):
            grid_box.rowconfigure(r_i, weight=1)
            for c_i, d_obj in enumerate(week):
                iso_d = d_obj.isoformat()
                in_mo = (d_obj.month == mo)
                evs = ev_map.get(iso_d, [])
                n_eta = sum(1 for e in evs if e["kind"] == "eta")
                n_voy = sum(1 for e in evs if e["kind"] == "voy")
                n_mnt = sum(1 for e in evs if e["kind"] == "mnt")

                badges = []
                if n_eta:
                    badges.append(f"📦{n_eta}")
                if n_voy:
                    badges.append(f"🚛{n_voy}")
                if n_mnt:
                    badges.append(f"🔧{n_mnt}")

                is_sel = (iso_d == state["selected_iso"])
                is_tod = (d_obj == today)
                fg_c = pal["accent"] if is_sel else (pal["card_alt"] if in_mo else pal["bg"])
                bd_c = pal["warning"] if n_mnt > 0 else (pal["accent"] if is_tod else pal["border"])
                txt_c = "#FFFFFF" if is_sel else (pal["text"] if in_mo else pal["text_muted"])

                lbl_txt = f"{d_obj.day}\n" + (" ".join(badges) if badges else " ")
                btn = ctk.CTkButton(
                    grid_box, text=lbl_txt, height=58, corner_radius=9,
                    fg_color=fg_c, hover_color=pal["accent_hover"] if is_sel else pal["border"],
                    text_color=txt_c, border_width=2 if (is_tod or n_mnt > 0) else 1, border_color=bd_c,
                    font=ctk.CTkFont(family=ff, size=10, weight="bold"),
                    command=lambda d=iso_d: (_show_day_details(d, ev_map), _draw_month()),
                )
                btn.grid(row=r_i, column=c_i, padx=2, pady=2, sticky="nsew")

        _show_day_details(state["selected_iso"], ev_map)

    def _shift_month(delta: int) -> None:
        m = state["month"] + delta
        y = state["year"]
        if m < 1:
            m, y = 12, y - 1
        elif m > 12:
            m, y = 1, y + 1
        state["month"], state["year"] = m, y
        state["selected_iso"] = date(y, m, 1).isoformat()
        _draw_month()

    def _go_today() -> None:
        state["year"], state["month"], state["selected_iso"] = today.year, today.month, today.isoformat()
        _draw_month()

    def _save_maint() -> None:
        v = veh_map.get(cb_v.get())
        if not v:
            return
        try:
            app.db.update_vehicle_maintenance(app.current_user, v["id"], e_muay.get(), e_sig.get(), e_bak.get())
            for fresh in app.db.get_all_vehicles():
                if fresh["id"] == v["id"]:
                    veh_map[cb_v.get()] = fresh
            app._update_delayed_badge(force=True)
            _draw_month()
            messagebox.showinfo("Bakım Planı Güncellendi", f"{v['plaka']} aracının muayene/sigorta/bakım tarihleri takvime işlendi.")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Tarih Hatası", str(exc))

    ctk.CTkButton(mf, text="💾 Tarihleri Kaydet", height=32, fg_color=pal["success"], hover_color="#047857",
                  font=ctk.CTkFont(family=ff, size=11, weight="bold"), command=_save_maint).grid(row=5, column=1, sticky="ew", padx=4, pady=(2, 2))

    ctk.CTkButton(nav_r, text="◀ Önceki", width=78, height=30, fg_color=pal["card_alt"], text_color=pal["text"], border_width=1, border_color=pal["border"], command=lambda: _shift_month(-1)).pack(side="left", padx=2)
    ctk.CTkButton(nav_r, text="Bugün", width=66, height=30, fg_color=pal["accent"], hover_color=pal["accent_hover"], command=_go_today).pack(side="left", padx=2)
    ctk.CTkButton(nav_r, text="Sonraki ▶", width=78, height=30, fg_color=pal["card_alt"], text_color=pal["text"], border_width=1, border_color=pal["border"], command=lambda: _shift_month(1)).pack(side="left", padx=2)
    _draw_month()


# =============================================================================
# 2. HAREKETSİZ ("TAKILI KALMIŞ") KARGO DEDEKTÖRÜ & KPI HEDEFLERİ SEKMESİ
# =============================================================================
def render_kpi_stale_tab(parent: Any, app: Any) -> None:
    """Analiz ekranı 4. sekmesi: Hareketsiz Kargo Dedektörü ve Şube/Kurye Aylık KPI Hedefleri."""
    pal = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")
    is_admin = app.current_user["rol"] == ROLE_ADMIN

    scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
    scroll.pack(fill="both", expand=True, padx=4, pady=4)

    # BÖLÜM A: HAREKETSİZ ("TAKILI KALMIŞ") KARGO DEDEKTÖRÜ
    st_card = app._card(scroll)
    st_card.pack(fill="x", padx=4, pady=(0, 12))
    shdr = ctk.CTkFrame(st_card, fg_color="transparent")
    shdr.pack(fill="x", padx=14, pady=(10, 6))
    ctk.CTkLabel(
        shdr, text="🕵️  Hareketsiz ('Takılı Kalmış') Kargo Dedektörü (Çift tıkla takip et)",
        font=ctk.CTkFont(family=ff, size=14, weight="bold"), text_color=pal["danger"],
    ).pack(side="left")

    thresh_cb = ctk.CTkComboBox(shdr, values=["12 saat", "24 saat", "36 saat", "48 saat", "72 saat"], width=110, height=30)
    thresh_cb.set("24 saat")
    thresh_cb.pack(side="right", padx=(6, 0))
    ctk.CTkLabel(shdr, text="Hareketsizlik Eşiği:", font=ctk.CTkFont(family=ff, size=11, weight="bold"), text_color=pal["text_muted"]).pack(side="right")

    st_cnt_lbl = ctk.CTkLabel(st_card, text="", font=ctk.CTkFont(family=ff, size=11, weight="bold"), text_color=pal["text_muted"], anchor="w")
    st_cnt_lbl.pack(fill="x", padx=14, pady=(0, 4))

    st_tbox = ctk.CTkFrame(st_card, fg_color="transparent")
    st_tbox.pack(fill="x", padx=6, pady=(0, 10))
    st_tree = app._build_treeview(st_tbox, [
        ("takip", "Takip No", 130), ("saat", "Hareketsiz Süre", 125), ("seviye", "Risk", 90),
        ("durum", "Durum", 150), ("guzergah", "Güzergâh", 150), ("sube", "Son Tarama Şubesi", 215),
        ("son", "Son Hareket", 130), ("arac", "Plaka / Kurye", 160),
    ], height=7)
    st_tree.bind("<Double-1>", lambda _e: app.open_tracking_for(st_tree.selection()[0]) if st_tree.selection() else None)

    def _refresh_stale(_val: Any = None) -> None:
        hrs = int(thresh_cb.get().split()[0])
        rows = detect_stale_shipments(app.db, threshold_hours=hrs)
        st_cnt_lbl.configure(
            text=f"⚠ Son {hrs} saattir yeni tarama görmeyen {len(rows)} aktif gönderi tespit edildi." if rows else f"✔ Son {hrs} saatte hareketsiz kalan aktif kargo bulunmamaktadır.",
            text_color=pal["danger"] if rows else pal["success"],
        )
        for ch in st_tree.get_children():
            st_tree.delete(ch)
        for r in rows:
            tag = "delayed" if r["seviye"] == "Kritik" else "out"
            st_tree.insert("", "end", iid=r["takip_no"], values=(
                r["takip_no"], f"{r['hareketsiz_saat']:.1f} saat", f"🔴 {r['seviye']}" if r["seviye"] == "Kritik" else "🟡 Uyarı",
                r["durum"], r["guzergah"], r["mevcut_sube"], r["son_hareket"], f"{r['arac_plaka']} / {r['kurye_adi']}",
            ), tags=(tag,))

    thresh_cb.configure(command=_refresh_stale)
    _refresh_stale()

    # BÖLÜM B: ŞUBE & KURYE AYLIK KPI HEDEFLERİ
    kpi_card = app._card(scroll)
    kpi_card.pack(fill="x", padx=4, pady=(0, 8))
    khdr = ctk.CTkFrame(kpi_card, fg_color="transparent")
    khdr.pack(fill="x", padx=14, pady=(10, 6))
    ctk.CTkLabel(khdr, text="🏆  Şube & Kurye Aylık SLA ve Ciro Hedef Takibi (KPI)", font=ctk.CTkFont(family=ff, size=14, weight="bold"), text_color=pal["accent"]).pack(side="left")
    k_sum_lbl = ctk.CTkLabel(khdr, text="", font=ctk.CTkFont(family=ff, size=11, weight="bold"), text_color=pal["text_muted"])
    k_sum_lbl.pack(side="right")

    kt_box = ctk.CTkFrame(kpi_card, fg_color="transparent")
    kt_box.pack(fill="x", padx=6, pady=(0, 10))
    kpi_tree = app._build_treeview(kt_box, [
        ("tip", "Tip", 80), ("ad", "Şube / Kurye Adı", 230), ("hsla", "Hedef SLA", 95),
        ("gsla", "Gerçek SLA", 95), ("sdur", "SLA Durumu", 125),
        ("hciro", "Aylık Ciro Hedefi", 130), ("gciro", "Son 30 Gün Ciro", 130), ("cpct", "Ciro %", 85),
    ], height=7)

    def _refresh_kpi() -> None:
        ev = evaluate_kpi_targets(app.db)
        k_sum_lbl.configure(text=f"✔ Hedefte: {ev['hedefte_sayisi']}   •   ⚠ Hedef Altı: {ev['hedef_alti_sayisi']}")
        for ch in kpi_tree.get_children():
            kpi_tree.delete(ch)
        for r in ev["rows"]:
            tag = "delivered" if r["sla_durum"] == "Hedefte" else "delayed"
            kpi_tree.insert("", "end", iid=str(r["id"]), values=(
                r["hedef_tipi"], r["hedef_adi"], f"%{r['hedef_sla']:.1f}", f"%{r['gercek_sla']:.1f}",
                f"✔ {r['sla_durum']}" if r["sla_durum"] == "Hedefte" else f"⚠ {r['sla_durum']}",
                format_tl(r["hedef_ciro"]), format_tl(r["gercek_ciro"]), f"%{r['ciro_yuzde']:.0f}",
            ), tags=(tag,))

    _refresh_kpi()

    if is_admin:
        form = ctk.CTkFrame(kpi_card, fg_color=pal["card_alt"], corner_radius=10, border_width=1, border_color=pal["border"])
        form.pack(fill="x", padx=12, pady=(0, 12))
        for i in range(5):
            form.columnconfigure(i, weight=1, uniform="kf")
        for col, t in enumerate(["Hedef Tipi", "Şube / Kurye Adı", "SLA Hedefi (%)", "Aylık Ciro Hedefi (₺)", "İşlem"]):
            ctk.CTkLabel(form, text=t, font=ctk.CTkFont(family=ff, size=10, weight="bold")).grid(row=0, column=col, sticky="w", padx=6, pady=(8, 2))

        cb_ht = ctk.CTkComboBox(form, values=["Şube", "Kurye"])
        cb_ht.set("Şube")
        cb_ha = ctk.CTkComboBox(form, values=app._get_branch_names())
        cb_ha.set(app._get_branch_names()[0])
        e_sla = ctk.CTkEntry(form); e_sla.insert(0, "90")
        e_ciro = ctk.CTkEntry(form); e_ciro.insert(0, "6000")

        def _on_ht_change(val: str) -> None:
            opts = app._get_branch_names() if val == "Şube" else app._get_courier_names()
            cb_ha.configure(values=opts)
            if opts:
                cb_ha.set(opts[0])

        cb_ht.configure(command=_on_ht_change)
        cb_ht.grid(row=1, column=0, sticky="ew", padx=6, pady=(0, 10))
        cb_ha.grid(row=1, column=1, sticky="ew", padx=6, pady=(0, 10))
        e_sla.grid(row=1, column=2, sticky="ew", padx=6, pady=(0, 10))
        e_ciro.grid(row=1, column=3, sticky="ew", padx=6, pady=(0, 10))

        act = ctk.CTkFrame(form, fg_color="transparent")
        act.grid(row=1, column=4, sticky="ew", padx=6, pady=(0, 10))

        def _save_t() -> None:
            try:
                app.db.save_kpi_target(app.current_user, cb_ht.get(), cb_ha.get(), float(e_sla.get().replace(",", ".")), float(e_ciro.get().replace(",", ".")))
                app._update_delayed_badge(force=True)
                _refresh_kpi()
                messagebox.showinfo("KPI Hedefi Kaydedildi", f"{cb_ha.get()} için aylık KPI hedefi güncellendi.")
            except (ValueError, PermissionError) as exc:
                messagebox.showwarning("Hedef Hatası", str(exc))

        def _del_t() -> None:
            sel = kpi_tree.selection()
            if not sel:
                return
            try:
                app.db.delete_kpi_target(app.current_user, int(sel[0]))
                _refresh_kpi()
            except (ValueError, PermissionError) as exc:
                messagebox.showwarning("Uyarı", str(exc))

        ctk.CTkButton(act, text="💾 Kaydet", height=30, fg_color=pal["success"], hover_color="#047857", font=ctk.CTkFont(family=ff, size=11, weight="bold"), command=_save_t).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkButton(act, text="🗑️", width=36, height=30, fg_color="transparent", border_width=1, border_color=pal["danger"], text_color=pal["danger"], command=_del_t).pack(side="right")


# =============================================================================
# 3. TARİH ARALIĞI & BÖLGE FİLTRELİ DÖNEMSEL RAPOR MERKEZİ (PDF + EXCEL)
# =============================================================================
def generate_period_report_pdf(report: Dict[str, Any], filepath: str, settings: Optional[Dict[str, str]] = None) -> None:
    """Seçili tarih aralığı ve bölge filtresine göre Dönemsel Yönetim Raporu PDF üretir."""
    rep._ensure_pdf_fonts()
    cfg = settings or DEFAULT_SETTINGS
    company = cfg.get("firma_adi", DEFAULT_SETTINGS["firma_adi"]).strip()

    c = pdf_canvas.Canvas(filepath, pagesize=A4)
    w, h, m = A4[0], A4[1], 14 * mm

    c.setFillColor(rl_colors.HexColor("#1C1917")); c.roundRect(m, h - 34 * mm, w - 2 * m, 22 * mm, 4 * mm, fill=1, stroke=0)
    c.setFillColor(rl_colors.HexColor("#EA580C")); c.rect(m, h - 34 * mm, 4 * mm, 22 * mm, fill=1, stroke=0)
    c.setFillColor(rl_colors.white); c.setFont(rep.PDF_BOLD, 15)
    c.drawString(m + 8 * mm, h - 20.5 * mm, f"{company} — DÖNEMSEL YÖNETİM RAPORU")
    c.setFont(rep.PDF_REG, 9); c.setFillColor(rl_colors.HexColor("#FDBA74"))
    c.drawString(
        m + 8 * mm, h - 28 * mm,
        f"Dönem: {_fmt_date_tr(report['start_date']) or 'Başlangıç'} - {_fmt_date_tr(report['end_date']) or 'Bugün'}  |  Bölge: {report['region_filter']}  |  Ödeme: {report['payment_filter']}",
    )

    y = h - 44 * mm
    kpis = [
        ("Toplam Gönderi", str(report["toplam_gonderi"])),
        ("Brüt Ciro", format_tl(report["brut_ciro"])),
        ("KDV (%20)", format_tl(report["kdv_toplam"])),
        ("Net Kâr / Marj", f"{format_tl(report['net_kar'])} (%{report['kar_marji']:.1f})"),
        ("Zamanında SLA", f"%{report['sla_yuzde']:.1f}"),
        ("İade / Hasar", f"%{report['iade_orani']:.1f} / {report['hasar_sayisi']} ad."),
    ]
    cw = (w - 2 * m - 10 * mm) / 3.0
    for idx, (lbl, val) in enumerate(kpis):
        rx = m + (idx % 3) * (cw + 5 * mm)
        ry = y - (idx // 3) * 18 * mm
        c.setFillColor(rl_colors.HexColor("#FAF7F2")); c.setStrokeColor(rl_colors.HexColor("#D4C9BC"))
        c.roundRect(rx, ry - 14 * mm, cw, 15 * mm, 2.5 * mm, fill=1, stroke=1)
        c.setFillColor(rl_colors.HexColor("#6B6259")); c.setFont(rep.PDF_BOLD, 8)
        c.drawString(rx + 3 * mm, ry - 4.5 * mm, lbl)
        c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(rep.PDF_BOLD, 11)
        c.drawString(rx + 3 * mm, ry - 11.2 * mm, val)

    y -= 42 * mm
    c.setFillColor(rl_colors.HexColor("#EA580C")); c.setFont(rep.PDF_BOLD, 11)
    c.drawString(m, y, "7 Coğrafi Bölge Bazlı Ciro ve Kârlılık Dökümü")
    y -= 6 * mm
    c.setFillColor(rl_colors.HexColor("#292524")); c.rect(m, y - 5 * mm, w - 2 * m, 7 * mm, fill=1, stroke=0)
    c.setFillColor(rl_colors.white); c.setFont(rep.PDF_BOLD, 8.5)
    for xp, txt in [(m + 3 * mm, "Bölge"), (m + 62 * mm, "Gönderi"), (m + 95 * mm, "Brüt Ciro"), (m + 140 * mm, "Tahmini Net Kâr")]:
        c.drawString(xp, y - 3.3 * mm, txt)
    y -= 9 * mm
    c.setFont(rep.PDF_REG, 8.5)
    for idx, r in enumerate(report["regions"]):
        if idx % 2 == 0:
            c.setFillColor(rl_colors.HexColor("#F4EFE6")); c.rect(m, y - 3.5 * mm, w - 2 * m, 6 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.HexColor("#1C1917"))
        c.drawString(m + 3 * mm, y - 1.5 * mm, r["bolge"])
        c.drawString(m + 62 * mm, y - 1.5 * mm, str(r["adet"]))
        c.drawString(m + 95 * mm, y - 1.5 * mm, format_tl(r["ciro"]))
        c.drawString(m + 140 * mm, y - 1.5 * mm, format_tl(r["net_kar"]))
        y -= 6.2 * mm

    y -= 8 * mm
    c.setFillColor(rl_colors.HexColor("#EA580C")); c.setFont(rep.PDF_BOLD, 11)
    c.drawString(m, y, f"Dönem Gönderi Örnekleri (Toplam {len(report['shipments'])} kayıttan ilk 18)")
    y -= 6 * mm
    c.setFillColor(rl_colors.HexColor("#292524")); c.rect(m, y - 5 * mm, w - 2 * m, 6.5 * mm, fill=1, stroke=0)
    c.setFillColor(rl_colors.white); c.setFont(rep.PDF_BOLD, 8)
    for xp, txt in [(m + 2 * mm, "Takip No"), (m + 35 * mm, "Güzergâh"), (m + 84 * mm, "Durum"), (m + 128 * mm, "Ödeme"), (m + 160 * mm, "Ücret")]:
        c.drawString(xp, y - 3.2 * mm, txt)
    y -= 8 * mm
    c.setFont(rep.PDF_REG, 7.8)
    for s in report["shipments"][:18]:
        if y < 22 * mm:
            break
        c.setFillColor(rl_colors.HexColor("#1C1917"))
        c.drawString(m + 2 * mm, y, s["takip_no"])
        c.drawString(m + 35 * mm, y, f"{s['gonderici_il']} -> {s['alici_il']}"[:28])
        c.drawString(m + 84 * mm, y, s["durum"][:24])
        c.drawString(m + 128 * mm, y, s["odeme_turu"][:16])
        c.drawString(m + 160 * mm, y, format_tl(float(s["ucret"])))
        y -= 5.2 * mm

    c.setFillColor(rl_colors.HexColor("#6B6259")); c.setFont(rep.PDF_REG, 7.5)
    c.drawCentredString(w / 2, 10 * mm, f"{company} • Rapor Oluşturma: {format_dt_tr(now_iso())}")
    c.save()


def export_period_report_excel(report: Dict[str, Any], filepath: str) -> None:
    """Seçili dönemsel raporu Bölge Özeti + Filtrelenmiş Kargolar sekmeleriyle Excel'e aktarır."""
    wb = openpyxl.Workbook()
    hdr_fill = PatternFill("solid", fgColor="1C1917")
    hdr_font = Font(color="FFFFFF", bold=True, size=10)

    ws1 = wb.active
    ws1.title = "Bölgesel Özet"
    ws1.append(["Dönem", f"{_fmt_date_tr(report['start_date'])} - {_fmt_date_tr(report['end_date'])}", "Bölge", report["region_filter"], "Ödeme", report["payment_filter"]])
    ws1.append(["Toplam Gönderi", report["toplam_gonderi"], "Brüt Ciro (TL)", report["brut_ciro"], "Net Kâr (TL)", report["net_kar"]])
    ws1.append([])
    ws1.append(["Coğrafi Bölge", "Gönderi Sayısı", "Brüt Ciro (TL)", "Tahmini Net Kâr (TL)"])
    for c_i in range(1, 5):
        cell = ws1.cell(row=4, column=c_i)
        cell.fill, cell.font, cell.alignment = hdr_fill, hdr_font, Alignment(horizontal="center")
    for r in report["regions"]:
        ws1.append([r["bolge"], r["adet"], round(r["ciro"], 2), round(r["net_kar"], 2)])

    ws2 = wb.create_sheet("Dönem Kargoları")
    cols = ["Takip No", "Tarih", "Çıkış İli", "Çıkış Bölgesi", "Varış İli", "Varış Bölgesi", "Durum", "Ödeme Türü", "Mesafe (km)", "Ücret (TL)"]
    ws2.append(cols)
    for c_i in range(1, len(cols) + 1):
        cell = ws2.cell(row=1, column=c_i)
        cell.fill, cell.font = hdr_fill, hdr_font
    for s in report["shipments"]:
        ws2.append([
            s["takip_no"], format_dt_tr(s["olusturma_zamani"]),
            s["gonderici_il"], get_city_region(s["gonderici_il"]),
            s["alici_il"], get_city_region(s["alici_il"]),
            s["durum"], s["odeme_turu"], float(s["mesafe_km"]), float(s["ucret"]),
        ])
    wb.save(filepath)


def render_period_reports_view(parent: Any, app: Any) -> None:
    """Tarih Aralığı, 7 Coğrafi Bölge ve Ödeme Türü filtreli Dönemsel Rapor Merkezi."""
    pal = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")
    scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
    scroll.pack(fill="both", expand=True, padx=16, pady=10)

    # Filtre & Dışa Aktarım Çubuğu
    fbar = app._card(scroll, radius=12)
    fbar.pack(fill="x", pady=(0, 10))
    row1 = ctk.CTkFrame(fbar, fg_color="transparent")
    row1.pack(fill="x", padx=12, pady=(10, 6))

    today = date.today()
    e_start = ctk.CTkEntry(row1, width=106, height=32, placeholder_text="GG.AA.YYYY")
    e_start.insert(0, (today - timedelta(days=60)).strftime("%d.%m.%Y"))
    e_end = ctk.CTkEntry(row1, width=106, height=32, placeholder_text="GG.AA.YYYY")
    e_end.insert(0, today.strftime("%d.%m.%Y"))
    cb_reg = ctk.CTkComboBox(row1, values=["Tüm Bölgeler"] + TURKEY_REGIONS, width=158, height=32)
    cb_reg.set("Tüm Bölgeler")
    cb_pay = ctk.CTkComboBox(row1, values=["Tümü"] + PAYMENT_TYPES, width=155, height=32)
    cb_pay.set("Tümü")

    ctk.CTkLabel(row1, text="Başlangıç:", font=ctk.CTkFont(family=ff, size=11, weight="bold")).pack(side="left", padx=(0, 4))
    e_start.pack(side="left", padx=(0, 8))
    ctk.CTkLabel(row1, text="Bitiş:", font=ctk.CTkFont(family=ff, size=11, weight="bold")).pack(side="left", padx=(0, 4))
    e_end.pack(side="left", padx=(0, 10))
    ctk.CTkLabel(row1, text="Bölge:", font=ctk.CTkFont(family=ff, size=11, weight="bold")).pack(side="left", padx=(0, 4))
    cb_reg.pack(side="left", padx=(0, 10))
    ctk.CTkLabel(row1, text="Ödeme:", font=ctk.CTkFont(family=ff, size=11, weight="bold")).pack(side="left", padx=(0, 4))
    cb_pay.pack(side="left", padx=(0, 10))

    row2 = ctk.CTkFrame(fbar, fg_color="transparent")
    row2.pack(fill="x", padx=12, pady=(0, 10))

    body_holder = ctk.CTkFrame(scroll, fg_color="transparent")
    body_holder.pack(fill="both", expand=True)
    cached_rep: Dict[str, Any] = {"data": None}

    def _apply_preset(days: Optional[int]) -> None:
        e_start.delete(0, "end")
        e_end.delete(0, "end")
        if days is not None:
            e_start.insert(0, (today - timedelta(days=days)).strftime("%d.%m.%Y"))
            e_end.insert(0, today.strftime("%d.%m.%Y"))
        _run_report()

    for lbl, d_val in [("Son 7 Gün", 7), ("Son 30 Gün", 30), ("Son 60 Gün", 60), ("Tüm Zamanlar", None)]:
        ctk.CTkButton(
            row2, text=lbl, width=96, height=28, corner_radius=8,
            fg_color=pal["card_alt"], text_color=pal["text"], border_width=1, border_color=pal["border"],
            hover_color=pal["border"], font=ctk.CTkFont(family=ff, size=10, weight="bold"),
            command=lambda dv=d_val: _apply_preset(dv),
        ).pack(side="left", padx=(0, 5))

    def _export_pdf() -> None:
        data = cached_rep.get("data")
        if not data:
            return
        path = filedialog.asksaveasfilename(title="Dönemsel Yönetim Raporu PDF Kaydet", defaultextension=".pdf",
                                            initialfile=f"Donemsel_Rapor_{datetime.now():%Y%m%d_%H%M}.pdf", filetypes=[("PDF", "*.pdf")])
        if not path:
            return
        cfg = app.db.get_settings()
        app.run_async_export(
            "Dönemsel PDF raporu hazırlanıyor...",
            lambda: generate_period_report_pdf(data, path, cfg),
            on_done=lambda _r: (
                app.db.log_audit(app.current_user, "Dönemsel Yönetim Raporu", f"Dönemsel PDF raporu oluşturuldu: {os.path.basename(path)}"),
                open_file_os(path) if messagebox.askyesno("PDF Hazır", f"Dönemsel Yönetim Raporu kaydedildi:\n{path}\n\nŞimdi açmak ister misiniz?") else None,
            ),
            err_title="Rapor PDF Hatası",
        )

    def _export_xlsx() -> None:
        data = cached_rep.get("data")
        if not data:
            return
        path = filedialog.asksaveasfilename(title="Dönemsel Rapor Excel Kaydet", defaultextension=".xlsx",
                                            initialfile=f"Donemsel_Rapor_{datetime.now():%Y%m%d_%H%M}.xlsx", filetypes=[("Excel", "*.xlsx")])
        if not path:
            return
        app.run_async_export(
            "Dönemsel Excel raporu hazırlanıyor...",
            lambda: export_period_report_excel(data, path),
            on_done=lambda _r: (
                app.db.log_audit(app.current_user, "Dönemsel Yönetim Raporu", f"Dönemsel Excel raporu oluşturuldu: {os.path.basename(path)}"),
                messagebox.showinfo("Excel Hazır", f"Dönemsel bölge ve kargo raporu kaydedildi:\n{path}"),
            ),
            err_title="Rapor Excel Hatası",
        )

    def _run_report() -> None:
        try:
            s_iso = _parse_date_iso(e_start.get())
            e_iso = _parse_date_iso(e_end.get())
            if s_iso and e_iso and s_iso > e_iso:
                raise ValueError("Başlangıç tarihi bitiş tarihinden büyük olamaz.")
        except ValueError as exc:
            messagebox.showwarning("Tarih Hatası", str(exc))
            return

        data = compute_period_report(app.db, s_iso, e_iso, cb_reg.get(), cb_pay.get())
        cached_rep["data"] = data
        app.fig_registry.close_group("period_reports")
        for ch in body_holder.winfo_children():
            ch.destroy()

        # 6 Dönem KPI Kartı
        kgrid = ctk.CTkFrame(body_holder, fg_color="transparent")
        kgrid.pack(fill="x", pady=(0, 10))
        for i in range(6):
            kgrid.columnconfigure(i, weight=1, uniform="prk")
        for idx, (t, v, sub, clr) in enumerate([
            ("Dönem Gönderi", str(data["toplam_gonderi"]), f"{data['teslim_edilen']} teslim edildi", "#EA580C"),
            ("Brüt Ciro", format_tl(data["brut_ciro"]), f"Matrah: {format_tl(data['matrah_toplam'])}", "#0D9488"),
            ("%20 KDV", format_tl(data["kdv_toplam"]), f"Maliyet: {format_tl(data['maliyet_toplam'])}", "#7C3AED"),
            ("Tahmini Net Kâr", format_tl(data["net_kar"]), f"Net Marj: %{data['kar_marji']:.1f}", "#16A34A" if data["net_kar"] >= 0 else "#E11D48"),
            ("Zamanında SLA", f"%{data['sla_yuzde']:.1f}", f"{data['gecikmis_sayisi']} aktif gecikmiş", "#D97706"),
            ("İade / Hasar", f"%{data['iade_orani']:.1f}", f"{data['hasar_sayisi']} hasar kaydı", "#E11D48"),
        ]):
            c = app._card(kgrid)
            c.grid(row=0, column=idx, padx=4, sticky="nsew")
            ctk.CTkFrame(c, height=4, fg_color=clr, corner_radius=3).pack(fill="x", padx=10, pady=(8, 4))
            ctk.CTkLabel(c, text=t, font=ctk.CTkFont(family=ff, size=10, weight="bold"), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=10)
            ctk.CTkLabel(c, text=v, font=ctk.CTkFont(family=ff, size=16, weight="bold"), text_color=clr, anchor="w").pack(fill="x", padx=10, pady=(2, 1))
            ctk.CTkLabel(c, text=sub, font=ctk.CTkFont(family=ff, size=9), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=10, pady=(0, 8))

        # 2 Matplotlib Grafiği (Bölgesel Ciro/Net Kâr + Dönem Trendi)
        ch_row = ctk.CTkFrame(body_holder, fg_color="transparent")
        ch_row.pack(fill="x", pady=(0, 10))
        ch_row.columnconfigure(0, weight=1, uniform="prc")
        ch_row.columnconfigure(1, weight=1, uniform="prc")

        c1 = app._card(ch_row); c1.grid(row=0, column=0, padx=(0, 5), sticky="nsew")
        fig1 = app.fig_registry.register("period_reports", Figure(figsize=(5.6, 3.0), dpi=96, facecolor=pal["chart_bg"]))
        ax1 = fig1.add_subplot(111, facecolor=pal["chart_bg"])
        regs = data["regions"]
        r_names = [r["bolge"].replace(" Anadolu", " An.") for r in regs]
        xs = list(range(len(regs)))
        ax1.bar([x - 0.18 for x in xs], [r["ciro"] for r in regs], width=0.35, color="#EA580C", label="Brüt Ciro")
        ax1.bar([x + 0.18 for x in xs], [r["net_kar"] for r in regs], width=0.35, color="#16A34A", label="Net Kâr")
        ax1.set_xticks(xs); ax1.set_xticklabels(r_names, rotation=22, ha="right", color=pal["text"], fontsize=8)
        ax1.set_title("7 Coğrafi Bölge Bazlı Ciro ve Net Kâr (TL)", color=pal["text"], fontsize=10, fontweight="bold")
        ax1.tick_params(colors=pal["text"], labelsize=8)
        for sp in ("top", "right"):
            ax1.spines[sp].set_visible(False)
        ax1.grid(axis="y", linestyle="--", alpha=0.3, color=pal["chart_grid"])
        ax1.legend(facecolor=pal["card"], edgecolor=pal["border"], labelcolor=pal["text"], fontsize=8)
        fig1.tight_layout()
        cv1 = FigureCanvasTkAgg(fig1, master=c1); cv1.draw(); cv1.get_tk_widget().pack(fill="both", expand=True, padx=6, pady=6)

        c2 = app._card(ch_row); c2.grid(row=0, column=1, padx=(5, 0), sticky="nsew")
        fig2 = app.fig_registry.register("period_reports", Figure(figsize=(5.6, 3.0), dpi=96, facecolor=pal["chart_bg"]))
        ax2 = fig2.add_subplot(111, facecolor=pal["chart_bg"])
        dt_rows = data["daily_trend"][-16:]
        if dt_rows:
            dx = list(range(len(dt_rows)))
            ax2.plot(dx, [d["ciro"] for d in dt_rows], color="#0D9488", marker="o", linewidth=2.2, markersize=5)
            ax2.fill_between(dx, [d["ciro"] for d in dt_rows], color="#0D9488", alpha=0.18)
            ax2.set_xticks(dx); ax2.set_xticklabels([d["tarih"][5:] for d in dt_rows], rotation=28, ha="right", color=pal["text"], fontsize=7.5)
        ax2.set_title("Dönemsel Günlük Ciro Trendi (TL)", color=pal["text"], fontsize=10, fontweight="bold")
        ax2.tick_params(colors=pal["text"], labelsize=8)
        for sp in ("top", "right"):
            ax2.spines[sp].set_visible(False)
        ax2.grid(axis="y", linestyle="--", alpha=0.3, color=pal["chart_grid"])
        fig2.tight_layout()
        cv2 = FigureCanvasTkAgg(fig2, master=c2); cv2.draw(); cv2.get_tk_widget().pack(fill="both", expand=True, padx=6, pady=6)

        # Filtrelenmiş Kargolar Tablosu
        tcard = app._card(body_holder, radius=12)
        tcard.pack(fill="both", expand=True)
        tr = app._build_treeview(tcard, [
            ("tn", "Takip No", 130), ("tarih", "Tarih", 125), ("guz", "Güzergâh", 155),
            ("bolge", "Varış Bölgesi", 135), ("durum", "Durum", 155), ("odeme", "Ödeme", 130), ("ucret", "Ücret", 100),
        ], height=9)
        tr.bind("<Double-1>", lambda _e: app.open_tracking_for(tr.selection()[0]) if tr.selection() else None)
        for idx, s in enumerate(data["shipments"][:200]):
            tag = "delivered" if s["durum"] == "Teslim Edildi" else ("delayed" if s["durum"] == "Teslim Edilemedi" else ("even" if idx % 2 == 0 else "odd"))
            tr.insert("", "end", iid=s["takip_no"], values=(
                s["takip_no"], format_dt_tr(s["olusturma_zamani"]),
                f"{s['gonderici_il']} → {s['alici_il']}", get_city_region(s["alici_il"]),
                s["durum"], s["odeme_turu"], format_tl(float(s["ucret"])),
            ), tags=(tag,))

    ctk.CTkButton(row1, text="📊 Raporla", width=102, height=32, fg_color=pal["accent"], hover_color=pal["accent_hover"], font=ctk.CTkFont(family=ff, size=11, weight="bold"), command=_run_report).pack(side="right")
    ctk.CTkButton(row2, text="📗 Excel Çıktısı", width=124, height=28, fg_color="#0F766E", hover_color="#115E59", font=ctk.CTkFont(family=ff, size=10, weight="bold"), command=_export_xlsx).pack(side="right", padx=(6, 0))
    ctk.CTkButton(row2, text="📄 Dönemsel PDF Raporu", width=165, height=28, fg_color="#7C3AED", hover_color="#6D28D9", font=ctk.CTkFont(family=ff, size=10, weight="bold"), command=_export_pdf).pack(side="right")

    _run_report()
