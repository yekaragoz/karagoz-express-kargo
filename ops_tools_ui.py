#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ops_tools_ui.py - Karagöz Express Saha Hızlandırma & Müşteri Paylaşım Araçları
1. Şube Hızlı Okut-Geç İstasyonu (Seri Barkod/QR Kabul & Sevkiyat + winsound sesli onay)
2. Hızlı Komut Paleti (Ctrl+K) — Ekran, Kargo, Şube, Araç ve Sistem Komutlarına Anında Erişim
3. Müşteri Takip Kartı Oluşturucu — Tek Dosya Çevrimdışı HTML Takip Sayfası + WhatsApp Mesaj Taslağı
"""

import base64
import html
import io
import json
import os
import sys
import tkinter as tk
from datetime import datetime
from tkinter import filedialog, messagebox
from typing import Any, Callable, Dict, List, Optional, Tuple

import customtkinter as ctk

from cities_tr import TURKEY_SORTED_CITIES, get_city_plate, get_city_region
from database import (
    ROLE_ADMIN,
    ROLE_STAFF,
    STATUS_COLORS,
    STATUS_LIST,
    compute_progress,
    dt_to_iso,
    format_dt_tr,
    format_tl,
    get_delay_or_remaining_text,
    tr_lower,
)

try:
    import winsound
    HAS_WINSOUND = True
except ImportError:
    winsound = None
    HAS_WINSOUND = False


def play_feedback_beep(ok: bool = True, enabled: bool = True) -> None:
    """Windows üzerinde seri okutma onay veya uyarı sesi çalar (diğer OS'lerde sessiz geçer)."""
    if not enabled or not HAS_WINSOUND or sys.platform != "win32":
        return
    try:
        if ok:
            winsound.Beep(980, 65)
            winsound.Beep(1320, 85)
        else:
            winsound.Beep(320, 180)
    except Exception:
        pass


# =============================================================================
# 1. ŞUBE HIZLI OKUT-GEÇ İSTASYONU (SERİ BARKOD / QR KABUL & SEVKİYAT)
# =============================================================================
def render_quick_scan_station(parent: Any, app: Any) -> None:
    """Şubelerde yoğun paket giriş-çıkışını tek taramayla anında güncelleyen seri barkod istasyonu."""
    pal = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")
    scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
    scroll.pack(fill="both", expand=True, padx=16, pady=10)

    # Üst Bilgi & Canlı Sayaç Kartları
    kpi_row = ctk.CTkFrame(scroll, fg_color="transparent")
    kpi_row.pack(fill="x", pady=(0, 10))
    for i in range(4):
        kpi_row.columnconfigure(i, weight=1, uniform="qsk")

    stat_state = {"ok": 0, "err": 0, "kg": 0.0, "desi": 0.0}
    stat_lbls: Dict[str, ctk.CTkLabel] = {}
    for idx, (key, title, clr) in enumerate([
        ("ok", "Başarılı Okutma", "#16A34A"),
        ("err", "Hatalı / Engellenen", "#E11D48"),
        ("kg", "Toplam İşlenen Ağırlık", "#EA580C"),
        ("desi", "Toplam İşlenen Desi", "#0D9488"),
    ]):
        c = app._card(kpi_row)
        c.grid(row=0, column=idx, padx=5, sticky="nsew")
        ctk.CTkFrame(c, height=4, fg_color=clr, corner_radius=3).pack(fill="x", padx=12, pady=(8, 4))
        ctk.CTkLabel(c, text=title, font=ctk.CTkFont(family=ff, size=11, weight="bold"), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=14)
        vl = ctk.CTkLabel(c, text="0" if idx < 2 else ("0.0 kg" if idx == 2 else "0.0 desi"),
                          font=ctk.CTkFont(family=ff, size=20, weight="bold"), text_color=clr, anchor="w")
        vl.pack(fill="x", padx=14, pady=(2, 8))
        stat_lbls[key] = vl

    # Hedef Operasyon Profili (Sabit kalır, her okutulan kargoya otomatik uygulanır)
    cfg_card = app._card(scroll)
    cfg_card.pack(fill="x", padx=5, pady=(0, 10))
    hdr_c = ctk.CTkFrame(cfg_card, fg_color="transparent")
    hdr_c.pack(fill="x", padx=16, pady=(10, 6))
    ctk.CTkLabel(
        hdr_c, text="⚙️  İstasyon Hedef Profili (Okutulan her kargoya otomatik uygulanır)",
        font=ctk.CTkFont(family=ff, size=13, weight="bold"), text_color=pal["accent"],
    ).pack(side="left")
    sound_var = tk.BooleanVar(value=True)
    ctk.CTkSwitch(hdr_c, text="🔊 Sesli Onay (Bip)", variable=sound_var, font=ctk.CTkFont(family=ff, size=11, weight="bold")).pack(side="right")

    fg = ctk.CTkFrame(cfg_card, fg_color="transparent")
    fg.pack(fill="x", padx=14, pady=(0, 12))
    for i in range(4):
        fg.columnconfigure(i, weight=1, uniform="qsf")

    for col, txt in enumerate(["Uygulanacak Durum *", "Bulunduğu İl (81 İl) *", "Şube / Aktarma Merkezi *", "Atanacak Araç Plakası"]):
        ctk.CTkLabel(fg, text=txt, font=ctk.CTkFont(family=ff, size=11, weight="bold")).grid(row=0, column=col, sticky="w", padx=4)

    cb_status = ctk.CTkComboBox(fg, values=STATUS_LIST)
    cb_status.set("Aktarma Merkezinde")
    cb_city = ctk.CTkComboBox(fg, values=TURKEY_SORTED_CITIES)
    cb_city.set("İstanbul")
    branches = app._get_branch_names()
    cb_branch = ctk.CTkComboBox(fg, values=branches)
    cb_branch.set(branches[0] if branches else "İstanbul Marmara Aktarma Merkezi")
    veh_opts = ["(Mevcut Aracı Koru)"] + app._get_vehicle_dropdown_options()
    cb_veh = ctk.CTkComboBox(fg, values=veh_opts)
    cb_veh.set("(Mevcut Aracı Koru)")
    for col, w in enumerate((cb_status, cb_city, cb_branch, cb_veh)):
        w.grid(row=1, column=col, sticky="ew", padx=4, pady=(2, 8))

    ctk.CTkLabel(fg, text="Kurye / Sorumlu", font=ctk.CTkFont(family=ff, size=11, weight="bold")).grid(row=2, column=0, sticky="w", padx=4)
    ctk.CTkLabel(fg, text="Seri Tarama Açıklama Notu", font=ctk.CTkFont(family=ff, size=11, weight="bold")).grid(row=2, column=1, columnspan=3, sticky="w", padx=4)
    cb_cour = ctk.CTkComboBox(fg, values=["(Mevcut Kuryeyi Koru)"] + app._get_courier_names())
    cb_cour.set("(Mevcut Kuryeyi Koru)")
    cb_cour.grid(row=3, column=0, sticky="ew", padx=4, pady=(2, 2))
    ent_note = ctk.CTkEntry(fg, placeholder_text="Örn. Gece aktarma bandından seri taramayla kabul edildi")
    ent_note.insert(0, "Hızlı Okut-Geç İstasyonu ile seri tarama yapıldı.")
    ent_note.grid(row=3, column=1, columnspan=3, sticky="ew", padx=4, pady=(2, 2))

    # Dev Seri Barkod Okutma Kutusu
    scan_card = app._card(scroll, border_color=pal["accent"])
    scan_card.pack(fill="x", padx=5, pady=(0, 10))
    ctk.CTkLabel(
        scan_card, text="⚡  Barkod / QR Okutun veya Takip Numarasını Yazıp ENTER'a Basın",
        font=ctk.CTkFont(family=ff, size=14, weight="bold"), text_color=pal["accent"], anchor="w",
    ).pack(fill="x", padx=16, pady=(12, 6))

    srow = ctk.CTkFrame(scan_card, fg_color="transparent")
    srow.pack(fill="x", padx=16, pady=(0, 8))
    ent_code = ctk.CTkEntry(
        srow, height=46, corner_radius=11,
        font=ctk.CTkFont(family=ff, size=16, weight="bold"),
        placeholder_text="KRG-2026-XXXXXX okutun ve ENTER basın...",
    )
    ent_code.pack(side="left", fill="x", expand=True, padx=(0, 8))

    banner_lbl = ctk.CTkLabel(
        scan_card, text="Hazır — Barkod okuyucu veya klavyeden takip numarası bekleniyor.",
        font=ctk.CTkFont(family=ff, size=12, weight="bold"), text_color=pal["text_muted"], anchor="w",
    )
    banner_lbl.pack(fill="x", padx=16, pady=(0, 10))

    # Hızlı Test İçin Aktif Kargo Çipleri
    active_tnums = [s["takip_no"] for s in app.db.get_all_shipments() if s["durum"] != "Teslim Edildi"][:6]
    if active_tnums:
        qrow = ctk.CTkFrame(scan_card, fg_color="transparent")
        qrow.pack(fill="x", padx=16, pady=(0, 10))
        ctk.CTkLabel(qrow, text="Hızlı Test Kargoları:", font=ctk.CTkFont(family=ff, size=10, weight="bold"), text_color=pal["text_muted"]).pack(side="left", padx=(0, 6))
        for tn in active_tnums:
            ctk.CTkButton(
                qrow, text=tn, height=24, width=114, corner_radius=8,
                fg_color=pal["card_alt"], text_color=pal["text"], border_width=1, border_color=pal["border"],
                hover_color=pal["border"], font=ctk.CTkFont(family=ff, size=10, weight="bold"),
                command=lambda code=tn: _process_code(code),
            ).pack(side="left", padx=3)

    # Canlı Okutma Geçmişi Tablosu
    tcard = app._card(scroll, radius=12)
    tcard.pack(fill="both", expand=True, padx=5, pady=(0, 6))
    log_tree = app._build_treeview(tcard, [
        ("saat", "Saat", 95), ("takip", "Takip No", 135), ("sonuc", "Sonuç", 110),
        ("eski", "Önceki Durum", 145), ("yeni", "Yeni Durum", 155),
        ("sube", "Şube / İl", 210), ("arac", "Araç Plaka", 110), ("mesaj", "Detay", 260),
    ], height=10)

    def _refresh_stats() -> None:
        stat_lbls["ok"].configure(text=str(stat_state["ok"]))
        stat_lbls["err"].configure(text=str(stat_state["err"]))
        stat_lbls["kg"].configure(text=f"{stat_state['kg']:.1f} kg")
        stat_lbls["desi"].configure(text=f"{stat_state['desi']:.1f} desi")

    def _process_code(raw_code: Optional[str] = None) -> None:
        code = (raw_code if raw_code is not None else ent_code.get()).strip().upper()
        ent_code.delete(0, "end")
        if not code:
            return
        now_t = datetime.now().strftime("%H:%M:%S")
        now_iso_s = dt_to_iso(datetime.now())
        sh = app.db.get_shipment_by_tracking(code)
        if not sh:
            stat_state["err"] += 1
            _refresh_stats()
            play_feedback_beep(ok=False, enabled=sound_var.get())
            banner_lbl.configure(text=f"❌  '{code}' takip numaralı gönderi bulunamadı!", text_color=pal["danger"])
            log_tree.insert("", 0, values=(now_t, code, "❌ Bulunamadı", "-", "-", "-", "-", "Geçersiz takip numarası"), tags=("delayed",))
            return

        old_st = sh["durum"]
        new_st = cb_status.get().strip()
        new_il = cb_city.get().strip()
        new_sb = cb_branch.get().strip()
        v_pick = cb_veh.get().strip()
        plate = sh.get("arac_plaka", "") if v_pick.startswith("(Mevcut") else app._extract_plate(v_pick)
        c_pick = cb_cour.get().strip()
        courier = sh.get("kurye_adi", "") if c_pick.startswith("(Mevcut") else c_pick
        dep_s = now_iso_s if new_st in ("Çıkış Şubesinden Yola Çıktı", "Dağıtıma Çıktı") else (sh.get("kalkis_zamani") or now_iso_s)
        arr_s = now_iso_s if new_st in ("Aktarma Merkezinde", "Varış Şubesinde", "Teslim Edildi") else (sh.get("varis_zamani") or "")
        note = ent_note.get().strip() or "Hızlı Okut-Geç İstasyonu ile güncellendi."

        try:
            app.db.update_shipment_operation(
                app.current_user, sh["id"], new_st, new_il, new_sb, plate, courier, dep_s, arr_s, sh["tahmini_teslimat"], note,
            )
            app.db.log_audit(app.current_user, "Seri Barkod İstasyonu", f"Hızlı okutma: {old_st} -> {new_st} ({new_sb})", tracking_no=code)
            stat_state["ok"] += 1
            stat_state["kg"] += float(sh.get("agirlik") or 0.0)
            stat_state["desi"] += float(sh.get("desi") or 0.0)
            _refresh_stats()
            app._update_delayed_badge(force=True)
            play_feedback_beep(ok=True, enabled=sound_var.get())
            banner_lbl.configure(text=f"✔  {code} başarıyla güncellendi: {old_st} → {new_st} ({new_sb})", text_color=pal["success"])
            log_tree.insert("", 0, values=(
                now_t, code, "✔ Güncellendi", old_st, new_st, f"{new_il} / {new_sb}", plate or "-", f"{sh['agirlik']} kg / {sh['desi']} desi",
            ), tags=("delivered",))
        except (ValueError, PermissionError) as exc:
            stat_state["err"] += 1
            _refresh_stats()
            play_feedback_beep(ok=False, enabled=sound_var.get())
            banner_lbl.configure(text=f"⚠️  {code} engellendi: {exc}", text_color=pal["danger"])
            log_tree.insert("", 0, values=(now_t, code, "⚠ Engellendi", old_st, new_st, f"{new_il} / {new_sb}", plate or "-", str(exc)), tags=("delayed",))

    def _scan_camera() -> None:
        from scanner import scan_barcode_or_qr
        code, msg = scan_barcode_or_qr()
        if not code:
            messagebox.showwarning("Kamera / Barkod", msg)
            return
        _process_code(code)

    ctk.CTkButton(
        srow, text="⚡ Okut & Güncelle", width=154, height=46, corner_radius=11,
        fg_color=pal["success"], hover_color="#047857", font=ctk.CTkFont(family=ff, size=13, weight="bold"),
        command=_process_code,
    ).pack(side="left", padx=(0, 6))
    ctk.CTkButton(
        srow, text="📷 Kamera QR", width=124, height=46, corner_radius=11,
        fg_color=pal["secondary"], hover_color=pal["secondary_hover"], font=ctk.CTkFont(family=ff, size=12, weight="bold"),
        command=_scan_camera,
    ).pack(side="left")

    ent_code.bind("<Return>", lambda _e: _process_code())
    app.after(60, lambda: ent_code.focus_set() if ent_code.winfo_exists() else None)


# =============================================================================
# 2. HIZLI KOMUT PALETİ (CTRL+K)
# =============================================================================
def open_command_palette(app: Any) -> None:
    """Ctrl+K ile açılan modern klavye komut ve anlık arama paleti."""
    if not app.current_user:
        return
    if getattr(app, "_cmd_palette_win", None) and app._cmd_palette_win.winfo_exists():
        app._cmd_palette_win.focus_set()
        return

    pal = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")
    win = ctk.CTkToplevel(app)
    app._cmd_palette_win = win
    win.title("⌘ Hızlı Komut Paleti (Ctrl+K)")
    win.geometry("640x470")
    win.resizable(False, False)
    win.configure(fg_color=pal["bg"])
    win.transient(app)
    win.grab_set()

    # Ortala
    app.update_idletasks()
    px = max(40, app.winfo_rootx() + (app.winfo_width() - 640) // 2)
    py = max(40, app.winfo_rooty() + 85)
    win.geometry(f"640x470+{px}+{py}")

    top = ctk.CTkFrame(win, fg_color=pal["card"], corner_radius=12, border_width=1, border_color=pal["accent"])
    top.pack(fill="x", padx=14, pady=(14, 8))
    ctk.CTkLabel(top, text="⌘", font=ctk.CTkFont(family=ff, size=18, weight="bold"), text_color=pal["accent"]).pack(side="left", padx=(12, 6), pady=8)
    ent = ctk.CTkEntry(top, height=38, border_width=0, fg_color="transparent", font=ctk.CTkFont(family=ff, size=14),
                       placeholder_text="Ekran, KRG takip no, plaka, şube veya komut ara (↑↓ Seç • Enter Çalıştır • Esc Kapat)...")
    ent.pack(side="left", fill="x", expand=True, padx=(0, 10), pady=6)

    # Komut havuzunu rol yetkisine göre oluştur
    items: List[Tuple[str, str, Callable[[], None]]] = []
    nav_labels = {
        "dashboard": "📊 Ekran: Ana Panel (Dashboard)",
        "radar": "🛰️ Ekran: Canlı Filo & 81 İl Radarı",
        "quick_scan": "⚡ Ekran: Şube Hızlı Okut-Geç İstasyonu",
        "calendar": "📅 Ekran: Lojistik Takvimi & Araç Bakım",
        "period_reports": "📑 Ekran: Dönemsel & Bölgesel Rapor Merkezi",
        "new_shipment": "📦 Ekran: Yeni Kargo Oluştur (F2)",
        "courier_panel": "🛵 Ekran: Kurye Zimmetli Kargolarım",
        "tracking": "🧭 Ekran: Kargo Sorgulama & Rota Simülasyonu (F3)",
        "operations": "🚚 Ekran: Operasyon & Kargo Listesi",
        "voyages": "📋 Ekran: Sefer ve Manifesto Yönetimi",
        "corporate": "🏛️ Ekran: Kurumsal Müşteri Carisi",
        "cod": "💵 Ekran: Kapıda Ödeme (COD) Mutabakatı",
        "claims": "🛡️ Ekran: Hasar, İade & Tazminat",
        "analytics": "📈 Ekran: Gecikme Tahmini, SLA & Net Kâr",
        "branches": "🏢 Ekran: Şube ve Aktarma Merkezi Yönetimi",
        "fleet": "🚛 Ekran: Araç Filosu & Kurye Yönetimi",
        "admin": "⚙️ Ekran: Admin Paneli, Hedefler & Çöp Kutusu",
    }
    for k in app.nav_buttons.keys():
        if k in nav_labels:
            items.append((nav_labels[k], "Ekran Geçişi", lambda key=k: app.navigate(key)))

    # Hızlı sistem aksiyonları
    from polish_ui import open_change_password_dialog, open_lock_screen_dialog
    from smart_ui import open_desi_calculator_dialog
    items.extend([
        ("📐 Araç: Desi, Mesafe ve Fiyat Hesaplayıcı", "Hızlı Araç", lambda: open_desi_calculator_dialog(app)),
        ("🔔 Araç: Bildirim Merkezi (Gecikmiş / Hareketsiz / Bakım)", "Hızlı Araç", app._open_notifications_center),
        ("⛶ Görünüm: Tam Ekran Aç / Kapat (F11)", "Pencere Modu", app.win_mgr.toggle_fullscreen),
        ("🗖 Görünüm: Tam Pencere / Normal Boyut", "Pencere Modu", app.win_mgr.toggle_maximized),
        ("🌓 Tema: Koyu / Açık Tema Değiştir", "Görünüm", lambda: app._on_main_theme_change("Açık" if ctk.get_appearance_mode() == "Dark" else "Koyu")),
    ])
    if not getattr(app, "is_demo_mode", False):
        items.append(("🔑 Güvenlik: Şifremi Değiştir", "Güvenlik", lambda: open_change_password_dialog(app)))
        items.append(("🔒 Güvenlik: Ekranı Kilitle", "Güvenlik", lambda: open_lock_screen_dialog(app)))
    if app.current_user["rol"] in (ROLE_ADMIN, ROLE_STAFF):
        items.append(("📗 Dışa Aktar: Excel Raporu (.xlsx)", "Rapor", app._export_excel_dialog))

    # Canlı kargo takip numaraları
    is_cour = app.current_user["rol"] not in (ROLE_ADMIN, ROLE_STAFF)
    sh_list = app.db.get_courier_shipments(app.current_user["ad_soyad"]) if is_cour else app.db.get_all_shipments()[:60]
    for s in sh_list:
        items.append((
            f"📦 {s['takip_no']}  •  {s['gonderici_il']} → {s['alici_il']} ({s['durum']})",
            f"Alıcı: {s['alici_ad']}",
            lambda tn=s["takip_no"]: app.open_tracking_for(tn),
        ))

    if not is_cour:
        for v in app.db.get_all_vehicles()[:20]:
            items.append((
                f"🚛 Araç: {v['plaka']} ({v['arac_tipi']} • {v['durum']})",
                v["bagli_sube"],
                lambda: app.navigate("fleet") if "fleet" in app.nav_buttons else None,
            ))

    list_frame = ctk.CTkFrame(win, fg_color=pal["card"], corner_radius=12, border_width=1, border_color=pal["border"])
    list_frame.pack(fill="both", expand=True, padx=14, pady=(0, 12))

    lb = tk.Listbox(
        list_frame, bg=pal["card"], fg=pal["text"], selectbackground=pal["accent"], selectforeground="#FFFFFF",
        font=(ff, 11), borderwidth=0, highlightthickness=0, activestyle="none",
    )
    lb.pack(fill="both", expand=True, padx=8, pady=8)

    visible_actions: List[Callable[[], None]] = []

    def _filter(_e: Any = None) -> None:
        q = tr_lower(ent.get().strip())
        lb.delete(0, "end")
        visible_actions.clear()
        for label, sub, fn in items:
            if not q or q in tr_lower(f"{label} {sub}"):
                lb.insert("end", f"  {label}   —   {sub}")
                visible_actions.append(fn)
                if len(visible_actions) >= 40:
                    break
        if visible_actions:
            lb.selection_set(0)
            lb.activate(0)

    def _execute(_e: Any = None) -> None:
        sel = lb.curselection()
        idx = sel[0] if sel else 0
        if 0 <= idx < len(visible_actions):
            act = visible_actions[idx]
            win.destroy()
            act()

    def _move(delta: int) -> str:
        if not visible_actions:
            return "break"
        sel = lb.curselection()
        cur = sel[0] if sel else 0
        nxt = max(0, min(len(visible_actions) - 1, cur + delta))
        lb.selection_clear(0, "end")
        lb.selection_set(nxt)
        lb.see(nxt)
        return "break"

    ent.bind("<KeyRelease>", _filter)
    ent.bind("<Return>", _execute)
    ent.bind("<Down>", lambda _e: _move(1))
    ent.bind("<Up>", lambda _e: _move(-1))
    lb.bind("<Double-1>", _execute)
    lb.bind("<Return>", _execute)
    win.bind("<Escape>", lambda _e: win.destroy())
    _filter()
    ent.focus_set()


# =============================================================================
# 3. MÜŞTERİ TAKİP KARTI OLUŞTURUCU (ÇEVRİMDIŞI HTML + WHATSAPP TASLAĞI)
# =============================================================================
def build_whatsapp_tracking_text(shipment: Dict[str, Any], settings: Optional[Dict[str, str]] = None) -> str:
    """Alıcıya WhatsApp veya SMS üzerinden gönderilebilecek hazır Türkçe takip mesajı üretir."""
    firma = (settings or {}).get("firma_adi", "KARAGÖZ EXPRESS LOJİSTİK")
    rem_txt, _ = get_delay_or_remaining_text(shipment)
    pin_part = f"\n🔐 Teslimat Doğrulama Kodu (PIN): *{shipment['teslim_kodu']}*" if shipment.get("teslim_kodu") else ""
    cod_amt = float(shipment.get("kapida_urun_bedeli") or 0.0)
    cod_part = f"\n💵 Kapıda Tahsilat Tutarı: *{format_tl(cod_amt)}*" if (shipment["odeme_turu"] == "Kapıda Ödeme" and cod_amt > 0) else ""
    return (
        f"🚚 *{firma} — Gönderi Bilgilendirmesi*\n\n"
        f"Sayın *{shipment['alici_ad']}*,\n"
        f"*{shipment['takip_no']}* takip numaralı gönderinizin güncel durumu aşağıdadır:\n\n"
        f"• 📌 *Durum:* {shipment['durum']}\n"
        f"• 🗺️ *Güzergâh:* {shipment['gonderici_il']} [{get_city_plate(shipment['gonderici_il'])}] → {shipment['alici_il']} [{get_city_plate(shipment['alici_il'])}] ({shipment['mesafe_km']:.0f} km)\n"
        f"• 📍 *Mevcut Konum:* {shipment['mevcut_il']} — {shipment['mevcut_sube']}\n"
        f"• 🚛 *Araç / Kurye:* {shipment.get('arac_plaka') or '-'} / {shipment.get('kurye_adi') or '-'}\n"
        f"• ⏱️ *Tahmini Teslimat:* {format_dt_tr(shipment['tahmini_teslimat'])} ({rem_txt})"
        f"{pin_part}{cod_part}\n\n"
        f"İyi günler dileriz. — {firma}"
    )


def generate_customer_tracking_html(
    shipment: Dict[str, Any],
    stops: List[Dict[str, Any]],
    history: List[Dict[str, Any]],
    filepath: str,
    settings: Optional[Dict[str, str]] = None,
) -> str:
    """Alıcının internet olmadan bile tarayıcıda açabileceği şık tek dosya HTML takip kartı üretir."""
    firma = (settings or {}).get("firma_adi", "KARAGÖZ EXPRESS LOJİSTİK")
    progress_pct = int(round(compute_progress(shipment, stops) * 100))
    rem_txt, is_delayed = get_delay_or_remaining_text(shipment)
    st_color = STATUS_COLORS.get(shipment["durum"], "#EA580C")

    # Gömülü base64 QR kodu oluştur (lazy import qrcode)
    import qrcode
    qr = qrcode.QRCode(box_size=5, border=2)
    qr.add_data(f"{firma} | {shipment['takip_no']} | {shipment['gonderici_il']}->{shipment['alici_il']} | {shipment['durum']}")
    qr.make(fit=True)
    qr_buf = io.BytesIO()
    qr.make_image(fill_color="#1C1917", back_color="#FFFFFF").save(qr_buf, format="PNG")
    qr_b64 = base64.b64encode(qr_buf.getvalue()).decode("ascii")

    e = html.escape
    stops_html = ""
    for st in stops:
        ds = st["durak_durumu"]
        cls = "done" if ds == "Tamamlandı" else ("cur" if ds == "Mevcut Konum" else "wait")
        icon = "✔" if ds == "Tamamlandı" else ("●" if ds == "Mevcut Konum" else "○")
        t_str = format_dt_tr(st["gerceklesen_zaman"] or st["planlanan_zaman"])
        stops_html += (
            f'<div class="stop {cls}"><div class="stop-dot">{icon}</div>'
            f'<div class="stop-city">{st["sira_no"]}. {e(st["il"])}</div>'
            f'<div class="stop-sub">{e(st["sube_adi"])}</div>'
            f'<div class="stop-time">{e(t_str)}</div></div>'
        )

    hist_html = ""
    for h in reversed(history):
        hist_html += (
            f'<div class="tl-item"><div class="tl-time">{e(format_dt_tr(h["zaman"]))}</div>'
            f'<div class="tl-body"><strong>{e(h["durum"])}</strong> — {e(h["il"])} / {e(h["sube"])}'
            f'<div class="tl-note">{e(h.get("aciklama") or "")}</div></div></div>'
        )

    doc = f"""<!DOCTYPE html>
<html lang="tr">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{e(firma)} — Kargo Takip ({e(shipment['takip_no'])})</title>
<style>
  *{{box-sizing:border-box;margin:0;padding:0;font-family:'Segoe UI',system-ui,sans-serif}}
  body{{background:#141210;color:#FAF7F2;padding:28px 16px;line-height:1.5}}
  .wrap{{max-width:860px;margin:0 auto;background:#1C1917;border:1px solid #3B342E;border-radius:18px;overflow:hidden;box-shadow:0 20px 50px rgba(0,0,0,.45)}}
  .hero{{background:linear-gradient(120deg,#1C1917 0%,#362216 58%,#1F1B18 100%);border-bottom:3px solid #EA580C;padding:24px 28px;display:flex;justify-content:space-between;align-items:center;gap:16px;flex-wrap:wrap}}
  .brand{{font-size:13px;font-weight:700;color:#FDBA74;letter-spacing:.8px;text-transform:uppercase}}
  .tn{{font-size:28px;font-weight:800;margin:4px 0}}
  .route{{color:#D6CFC7;font-size:14px}}
  .badge{{display:inline-block;padding:6px 14px;border-radius:999px;font-weight:700;font-size:13px;background:{st_color};color:#fff;margin-top:10px}}
  .qr{{background:#fff;padding:8px;border-radius:12px;text-align:center}}
  .qr img{{width:104px;height:104px;display:block}}
  .qr span{{color:#1C1917;font-size:10px;font-weight:700}}
  .sec{{padding:22px 28px;border-bottom:1px solid #2E2824}}
  .pbar-wrap{{background:#2E2824;height:12px;border-radius:99px;overflow:hidden;margin:10px 0 18px}}
  .pbar{{height:100%;width:{progress_pct}%;background:linear-gradient(90deg,#EA580C,#14B8A6);border-radius:99px}}
  .grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:12px}}
  .card{{background:#231F1C;border:1px solid #3B342E;border-radius:12px;padding:12px 14px}}
  .card .k{{font-size:11px;color:#A89F96;text-transform:uppercase;font-weight:700}}
  .card .v{{font-size:14px;font-weight:700;margin-top:4px;color:#FAF7F2}}
  .stops{{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:10px;margin-top:8px}}
  .stop{{background:#231F1C;border:1px solid #3B342E;border-radius:10px;padding:10px;text-align:center}}
  .stop.done{{border-color:#16A34A;background:#0F291E}}
  .stop.cur{{border-color:#EA580C;background:#3B2012}}
  .stop-dot{{font-size:15px;font-weight:800;margin-bottom:3px}}
  .stop-city{{font-weight:700;font-size:13px}}
  .stop-sub{{font-size:11px;color:#C4B9AE;margin-top:2px}}
  .stop-time{{font-size:10px;color:#A89F96;margin-top:4px}}
  .tl-item{{display:flex;gap:14px;padding:10px 0;border-bottom:1px dashed #2E2824}}
  .tl-time{{min-width:130px;font-size:12px;font-weight:700;color:#FDBA74}}
  .tl-note{{font-size:12px;color:#A89F96;margin-top:2px}}
  .foot{{padding:14px 28px;font-size:11px;color:#A89F96;text-align:center;background:#181512}}
</style>
</head>
<body>
<div class="wrap">
  <div class="hero">
    <div>
      <div class="brand">🚚 {e(firma)} • MÜŞTERİ GÖNDERİ TAKİP KARTI</div>
      <div class="tn">{e(shipment['takip_no'])}</div>
      <div class="route">{e(shipment['gonderici_il'])} ({e(get_city_region(shipment['gonderici_il']))}) → {e(shipment['alici_il'])} ({e(get_city_region(shipment['alici_il']))}) • {shipment['mesafe_km']:.0f} km</div>
      <span class="badge">{e(shipment['durum'])} (%{progress_pct})</span>
    </div>
    <div class="qr"><img src="data:image/png;base64,{qr_b64}" alt="QR"><span>DOĞRULAMA QR</span></div>
  </div>
  <div class="sec">
    <div style="display:flex;justify-content:space-between;font-weight:700;font-size:13px">
      <span>İstikamet İlerlemesi</span><span style="color:{'#FB7185' if is_delayed else '#4ADE80'}">{e(rem_txt)}</span>
    </div>
    <div class="pbar-wrap"><div class="pbar"></div></div>
    <div class="grid">
      <div class="card"><div class="k">Alıcı</div><div class="v">{e(shipment['alici_ad'])}</div></div>
      <div class="card"><div class="k">Mevcut Konum</div><div class="v">{e(shipment['mevcut_il'])} — {e(shipment['mevcut_sube'])}</div></div>
      <div class="card"><div class="k">Tahmini Teslimat</div><div class="v">{e(format_dt_tr(shipment['tahmini_teslimat']))}</div></div>
      <div class="card"><div class="k">Ödeme / Paket</div><div class="v">{e(shipment['odeme_turu'])} • {shipment['agirlik']} kg / {shipment['desi']} desi</div></div>
    </div>
  </div>
  <div class="sec">
    <h3 style="font-size:15px;margin-bottom:8px;color:#FDBA74">🧭 Rota Durak Zinciri</h3>
    <div class="stops">{stops_html}</div>
  </div>
  <div class="sec">
    <h3 style="font-size:15px;margin-bottom:6px;color:#FDBA74">🕒 Gönderi Hareket Geçmişi</h3>
    {hist_html}
  </div>
  <div class="sec" id="recent-sec" style="display:none">
    <h3 style="font-size:14px;margin-bottom:8px;color:#FDBA74">⚡ Son Görüntülenen Kargolar (Tarayıcı localStorage Önbelleği)</h3>
    <div id="recent-list" style="display:flex;flex-wrap:wrap;gap:8px"></div>
  </div>
  <div class="foot">Oluşturulma: {e(format_dt_tr(dt_to_iso(datetime.now())))} • Bu takip kartı çevrimdışı olarak herhangi bir tarayıcıda görüntülenebilir • {e(firma)}</div>
</div>
<script>
(function(){{
  const KEY = "krg_recent_tracks";
  const current = {json.dumps({
      "takip_no": shipment["takip_no"],
      "durum": shipment["durum"],
      "route": f"{shipment['gonderici_il']} -> {shipment['alici_il']}",
      "konum": f"{shipment['mevcut_il']} - {shipment['mevcut_sube']}",
      "eta": format_dt_tr(shipment["tahmini_teslimat"]),
  }, ensure_ascii=False)};
  try {{
    const prev = JSON.parse(localStorage.getItem(KEY) || "[]").filter(x => x && x.takip_no !== current.takip_no);
    prev.unshift(current);
    const trimmed = prev.slice(0, 8);
    localStorage.setItem(KEY, JSON.stringify(trimmed));
    const sec = document.getElementById("recent-sec");
    const box = document.getElementById("recent-list");
    if (trimmed.length && sec && box) {{
      sec.style.display = "block";
      box.textContent = "";
      trimmed.forEach(it => {{
        const chip = document.createElement("span");
        chip.style.cssText = "background:#231F1C;border:1px solid #3B342E;border-radius:999px;padding:5px 12px;font-size:12px;color:#FAF7F2";
        const b = document.createElement("strong");
        b.textContent = it.takip_no;
        chip.appendChild(b);
        chip.appendChild(document.createTextNode(" • " + it.durum + " (" + it.route + ")"));
        box.appendChild(chip);
      }});
    }}
  }} catch (_e) {{}}
  // Yerel masaüstü servisi açıksa sessiz Stale-While-Revalidate + 10 dk /api/health uyanık tutma
  function keepAlive(){{ fetch("http://127.0.0.1:18741/api/health").catch(()=>{{}}); }}
  setInterval(keepAlive, 600000);
}})();
</script>
</body>
</html>"""

    with open(filepath, "w", encoding="utf-8") as f:
        f.write(doc)
    return filepath


def open_customer_share_dialog(app: Any, shipment: Dict[str, Any]) -> None:
    """Müşteri HTML Takip Kartı ve WhatsApp / SMS mesaj paylaşım penceresini açar."""
    pal = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")
    win = ctk.CTkToplevel(app)
    win.title(f"Müşteri Takip Kartı & WhatsApp — {shipment['takip_no']}")
    win.geometry("620x460")
    win.configure(fg_color=pal["bg"])
    win.transient(app)
    win.grab_set()

    ctk.CTkLabel(
        win, text=f"🌐  Müşteri Takip Kartı & Paylaşım — {shipment['takip_no']}",
        font=ctk.CTkFont(family=ff, size=16, weight="bold"), text_color=pal["accent"],
    ).pack(anchor="w", padx=18, pady=(14, 2))
    ctk.CTkLabel(
        win, text="Alıcıya WhatsApp/SMS bilgilendirme metnini tek tıkla kopyalayın veya internet gerektirmeyen HTML takip kartı oluşturun.",
        font=ctk.CTkFont(family=ff, size=11), text_color=pal["text_muted"], wraplength=580, anchor="w", justify="left",
    ).pack(anchor="w", padx=18, pady=(0, 10))

    msg_text = build_whatsapp_tracking_text(shipment, app.db.get_settings())
    tb = ctk.CTkTextbox(win, height=250, font=ctk.CTkFont(family=ff, size=12))
    tb.pack(fill="both", expand=True, padx=18, pady=(0, 12))
    tb.insert("1.0", msg_text)

    brow = ctk.CTkFrame(win, fg_color="transparent")
    brow.pack(fill="x", padx=18, pady=(0, 16))

    def _copy_msg() -> None:
        txt = tb.get("1.0", "end").strip()
        win.clipboard_clear()
        win.clipboard_append(txt)
        win.update()
        messagebox.showinfo("Panoya Kopyalandı", "WhatsApp / SMS takip bilgilendirme metni panoya kopyalandı!", parent=win)

    def _save_html() -> None:
        path = filedialog.asksaveasfilename(
            parent=win, title="Çevrimdışı Müşteri Takip Kartı (HTML) Kaydet",
            defaultextension=".html", initialfile=f"Takip_Karti_{shipment['takip_no']}.html",
            filetypes=[("HTML Dosyası", "*.html")],
        )
        if not path:
            return
        stops = app.db.get_shipment_stops(shipment["id"])
        hist = app.db.get_shipment_history(shipment["id"])
        cfg = app.db.get_settings()

        def _done(_res: Any) -> None:
            app.db.log_audit(app.current_user, "Müşteri HTML Takip Kartı", f"Çevrimdışı takip kartı oluşturuldu: {os.path.basename(path)}", tracking_no=shipment["takip_no"])
            if messagebox.askyesno("Takip Kartı Hazır", f"QR kodlu çevrimdışı HTML takip kartı kaydedildi:\n{path}\n\nTarayıcıda önizlemek ister misiniz?"):
                from reports import open_file_os
                open_file_os(path)

        app.run_async_export("HTML takip kartı hazırlanıyor...", lambda: generate_customer_tracking_html(shipment, stops, hist, path, cfg), _done, "HTML Hatası")

    ctk.CTkButton(
        brow, text="📋  WhatsApp / SMS Metnini Kopyala", height=38, corner_radius=10,
        fg_color="#16A34A", hover_color="#15803D", font=ctk.CTkFont(family=ff, size=12, weight="bold"),
        command=_copy_msg,
    ).pack(side="left", fill="x", expand=True, padx=(0, 8))
    ctk.CTkButton(
        brow, text="🌐  Çevrimdışı HTML Takip Kartı Kaydet", height=38, corner_radius=10,
        fg_color=pal["accent"], hover_color=pal["accent_hover"], font=ctk.CTkFont(family=ff, size=12, weight="bold"),
        command=_save_html,
    ).pack(side="left", fill="x", expand=True, padx=(8, 0))
