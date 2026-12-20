#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
auth_ui.py - Karagöz Express Gerçek Kimlik Doğrulama Arayüzü
- Boş şifre/kullanıcı alanlarıyla gerçek Giriş Yap (5 hatalı deneme kilidi)
- 81 İl & Şube seçimli, tam doğrulamalı Kayıt Ol sekmesi (PBKDF2-HMAC tuzlu parola)
- Güvenlik sorusuyla çalışan 2 adımlı Şifremi Unuttum penceresi
- Gerçek hesaplardan tamamen izole 'Demo Modu ile Dene' başlatıcısı
"""

import time
import tkinter as tk
from tkinter import messagebox
from typing import Any, Dict, List, Optional

import customtkinter as ctk

from cities_tr import TURKEY_SORTED_CITIES, get_city_region
from database import ROLE_COURIER, ROLE_STAFF, SECURITY_QUESTIONS, STATUS_COLORS, format_dt_tr, get_delay_or_remaining_text


def open_forgot_password_dialog(app: Any) -> None:
    """Güvenlik sorusu doğrulaması ile çalışan 2 adımlı Şifremi Unuttum penceresi."""
    pal = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")
    win = ctk.CTkToplevel(app)
    win.title("Şifremi Unuttum — Hesap Kurtarma")
    win.geometry("490x500")
    win.resizable(False, False)
    win.configure(fg_color=pal["bg"])
    win.transient(app)
    win.grab_set()

    ctk.CTkLabel(
        win, text="🔑  Şifre Sıfırlama (Güvenlik Sorusu)",
        font=ctk.CTkFont(family=ff, size=17, weight="bold"), text_color=pal["accent"],
    ).pack(pady=(18, 2))
    ctk.CTkLabel(
        win, text="Kullanıcı adınızı veya e-posta adresinizi girerek güvenlik sorunuzu doğrulayın.",
        font=ctk.CTkFont(family=ff, size=11), text_color=pal["text_muted"], wraplength=430,
    ).pack(pady=(0, 12))

    body = ctk.CTkFrame(win, fg_color=pal["card"], corner_radius=14, border_width=1, border_color=pal["border"])
    body.pack(fill="both", expand=True, padx=20, pady=(0, 16))

    ctk.CTkLabel(body, text="1. Adım — Kullanıcı Adı veya E-posta *", font=ctk.CTkFont(family=ff, size=11, weight="bold"), anchor="w").pack(fill="x", padx=18, pady=(14, 4))
    row1 = ctk.CTkFrame(body, fg_color="transparent")
    row1.pack(fill="x", padx=18, pady=(0, 10))
    ent_ident = ctk.CTkEntry(row1, height=36, placeholder_text="Örn. kullanıcı_adi veya ad@firma.com")
    ent_ident.pack(side="left", fill="x", expand=True, padx=(0, 8))

    state = {"verified_user": ""}

    q_box = ctk.CTkFrame(body, fg_color=pal["card_alt"], corner_radius=10, border_width=1, border_color=pal["border"])
    q_box.pack(fill="x", padx=18, pady=(0, 10))
    q_lbl = ctk.CTkLabel(
        q_box, text="Güvenlik sorunuz burada görünecektir...",
        font=ctk.CTkFont(family=ff, size=12, weight="bold"), text_color=pal["text_muted"], anchor="w", wraplength=390,
    )
    q_lbl.pack(fill="x", padx=12, pady=10)

    ctk.CTkLabel(body, text="2. Adım — Güvenlik Sorusu Cevabı *", font=ctk.CTkFont(family=ff, size=11, weight="bold"), anchor="w").pack(fill="x", padx=18, pady=(2, 3))
    ent_ans = ctk.CTkEntry(body, height=34, placeholder_text="Kayıt olurken verdiğiniz cevap", state="disabled")
    ent_ans.pack(fill="x", padx=18, pady=(0, 8))

    ctk.CTkLabel(body, text="Yeni Şifre (En az 6 karakter) *", font=ctk.CTkFont(family=ff, size=11, weight="bold"), anchor="w").pack(fill="x", padx=18, pady=(0, 3))
    ent_pw1 = ctk.CTkEntry(body, height=34, show="•", placeholder_text="Yeni şifreniz", state="disabled")
    ent_pw1.pack(fill="x", padx=18, pady=(0, 8))

    ctk.CTkLabel(body, text="Yeni Şifre Tekrarı *", font=ctk.CTkFont(family=ff, size=11, weight="bold"), anchor="w").pack(fill="x", padx=18, pady=(0, 3))
    ent_pw2 = ctk.CTkEntry(body, height=34, show="•", placeholder_text="Yeni şifrenizi tekrar giriniz", state="disabled")
    ent_pw2.pack(fill="x", padx=18, pady=(0, 8))

    err_lbl = ctk.CTkLabel(body, text="", font=ctk.CTkFont(family=ff, size=11, weight="bold"), text_color=pal["danger"], wraplength=400)
    err_lbl.pack(padx=18, pady=(2, 6))

    btn_reset = ctk.CTkButton(
        body, text="🔐  Şifreyi Sıfırla", height=38, corner_radius=10,
        fg_color=pal["success"], hover_color="#047857",
        font=ctk.CTkFont(family=ff, size=13, weight="bold"), state="disabled",
    )

    def _lookup() -> None:
        err_lbl.configure(text="")
        try:
            uname, q_text = app.db.get_security_question(ent_ident.get())
            state["verified_user"] = uname
            q_lbl.configure(text=f"❓  {q_text}", text_color=pal["accent"])
            for w in (ent_ans, ent_pw1, ent_pw2, btn_reset):
                w.configure(state="normal")
            ent_ans.focus_set()
        except ValueError as exc:
            err_lbl.configure(text=str(exc))

    def _do_reset() -> None:
        err_lbl.configure(text="")
        try:
            uname = app.db.reset_password_by_security_answer(
                state["verified_user"] or ent_ident.get(),
                ent_ans.get(),
                ent_pw1.get(),
                ent_pw2.get(),
            )
            messagebox.showinfo(
                "Şifre Sıfırlandı",
                f"'{uname}' hesabının şifresi güvenli şekilde güncellendi.\nArtık yeni şifrenizle giriş yapabilirsiniz.",
                parent=win,
            )
            win.destroy()
        except ValueError as exc:
            err_lbl.configure(text=str(exc))

    ctk.CTkButton(
        row1, text="Soru Getir", width=98, height=36, corner_radius=9,
        fg_color=pal["accent"], hover_color=pal["accent_hover"],
        font=ctk.CTkFont(family=ff, size=11, weight="bold"), command=_lookup,
    ).pack(side="right")
    btn_reset.configure(command=_do_reset)
    btn_reset.pack(fill="x", padx=18, pady=(2, 14))
    ent_ident.bind("<Return>", lambda _e: _lookup())


def render_auth_screen(app: Any) -> None:
    """Modern Giriş Yap + Kayıt Ol + Şifremi Unuttum + İzole Demo Modu açılış ekranını çizer."""
    app._invalidate_all_views()
    app.win_mgr.bind_buttons(None, None)
    app._clear(app.root_container)

    pal = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")
    is_dark = ctk.get_appearance_mode() == "Dark"
    firma = app.db.get_settings().get("firma_adi", "KARAGÖZ EXPRESS LOJİSTİK")
    app.root_container.configure(fg_color=pal["bg"])

    # Üst çubuk: Tema değiştirici + Pencere / Tam Ekran kontrolleri
    top = ctk.CTkFrame(app.root_container, fg_color="transparent")
    top.pack(fill="x", padx=22, pady=(14, 4))
    ctk.CTkLabel(
        top, text=f"🚚  {firma}  •  81 İl Kurumsal Kargo Portalı",
        font=ctk.CTkFont(family=ff, size=13, weight="bold"), text_color=pal["accent"],
    ).pack(side="left")

    top_r = ctk.CTkFrame(top, fg_color="transparent")
    top_r.pack(side="right")
    max_b = ctk.CTkButton(
        top_r, text="🗖 Tam Pencere", width=102, height=30, corner_radius=15,
        fg_color=pal["card_alt"], text_color=pal["text"], border_width=1, border_color=pal["border"],
        hover_color=pal["border"], font=ctk.CTkFont(family=ff, size=10, weight="bold"),
        command=app.win_mgr.toggle_maximized,
    )
    max_b.pack(side="left", padx=(0, 6))
    fs_b = ctk.CTkButton(
        top_r, text="⛶ Tam Ekran", width=92, height=30, corner_radius=15,
        fg_color=pal["card_alt"], text_color=pal["secondary"], border_width=1, border_color=pal["secondary"],
        hover_color=pal["border"], font=ctk.CTkFont(family=ff, size=10, weight="bold"),
        command=app.win_mgr.toggle_fullscreen,
    )
    fs_b.pack(side="left", padx=(0, 10))
    app.win_mgr.bind_buttons(max_b, fs_b)

    seg_theme = ctk.CTkSegmentedButton(
        top_r, values=["Koyu Tema", "Açık Tema"], width=176, command=app._on_login_theme
    )
    seg_theme.set("Koyu Tema" if is_dark else "Açık Tema")
    seg_theme.pack(side="left")

    # -------------------------------------------------------------------------
    # ANINDA AÇILIŞ (0ms) HIZLI KARGO SORGULAMA ŞERİDİ (PREFETCH + SWR + RAM CACHE)
    # -------------------------------------------------------------------------
    qt_card = ctk.CTkFrame(
        app.root_container, fg_color=pal["card"], corner_radius=14, border_width=1, border_color=pal["border"]
    )
    qt_card.pack(fill="x", padx=26, pady=(6, 4))

    qt_top = ctk.CTkFrame(qt_card, fg_color="transparent")
    qt_top.pack(fill="x", padx=14, pady=(8, 4))

    ctk.CTkLabel(
        qt_top, text="⚡ Hızlı Kargo Takip:",
        font=ctk.CTkFont(family=ff, size=12, weight="bold"), text_color=pal["accent"],
    ).pack(side="left", padx=(0, 8))

    qt_entry = ctk.CTkEntry(
        qt_top, width=220, height=32, corner_radius=9,
        placeholder_text="Takip no yazın veya yapıştırın...",
    )
    qt_entry.pack(side="left", padx=(0, 6))

    qt_result_lbl = ctk.CTkLabel(
        qt_top,
        text="Giriş yapmadan takip numaranızla anlık durum sorgulayabilirsiniz (60s RAM Önbellek + UNIQUE INDEX).",
        font=ctk.CTkFont(family=ff, size=11), text_color=pal["text_muted"], anchor="w", justify="left",
    )

    qt_chips_row = ctk.CTkFrame(qt_card, fg_color="transparent")
    qt_chips_row.pack(fill="x", padx=14, pady=(0, 7))
    qt_state = {"seq": 0}

    def _format_public_status(bundle: Dict[str, Any], badge: str) -> tuple[str, str]:
        sh = bundle["shipment"]
        rem_txt, delayed = get_delay_or_remaining_text(sh)
        clr = pal["danger"] if delayed else STATUS_COLORS.get(sh["durum"], pal["secondary"])
        txt = (
            f"● {sh['takip_no']}  |  {sh['durum']}  •  {sh['gonderici_il']} → {sh['alici_il']}  •  "
            f"Konum: {sh['mevcut_il']} ({sh['mevcut_sube']})  •  ETA: {format_dt_tr(sh['tahmini_teslimat'])} ({rem_txt})  [{badge}]"
        )
        return txt, clr

    def _render_qt_chips() -> None:
        if not qt_chips_row.winfo_exists():
            return
        for ch in qt_chips_row.winfo_children():
            ch.destroy()
        recents = app.local_store.get_recent_numbers()[:6]
        if not recents:
            ctk.CTkLabel(
                qt_chips_row, text="Son aramalarınız yerel önbellekte saklanır; sonraki açılışta 0ms'de yüklenir.",
                font=ctk.CTkFont(family=ff, size=10), text_color=pal["text_muted"],
            ).pack(side="left")
            return
        ctk.CTkLabel(
            qt_chips_row, text="Son Aramalar:",
            font=ctk.CTkFont(family=ff, size=10, weight="bold"), text_color=pal["text_muted"],
        ).pack(side="left", padx=(0, 6))
        for code in recents:
            ctk.CTkButton(
                qt_chips_row, text=code, height=22, width=10, corner_radius=11,
                fg_color=pal["card_alt"], text_color=pal["text"], border_width=1, border_color=pal["border"],
                hover_color=pal["accent"], font=ctk.CTkFont(family=ff, size=10, weight="bold"),
                command=lambda c=code: _pick_recent(c),
            ).pack(side="left", padx=(0, 5))

    def _query_quick(code_override: Optional[str] = None) -> None:
        tn = (code_override if code_override is not None else qt_entry.get()).strip().upper()
        if not tn:
            qt_result_lbl.configure(text="⚠ Lütfen bir takip numarası giriniz.", text_color=pal["warning"])
            return
        qt_state["seq"] += 1
        cur_seq = qt_state["seq"]
        t0 = time.perf_counter()
        bundle = app.db.get_tracking_bundle_cached(tn)
        ms = (time.perf_counter() - t0) * 1000.0
        if not bundle:
            qt_result_lbl.configure(text=f"⚠ '{tn}' takip numarasına ait gönderi bulunamadı ({ms:.2f} ms).", text_color=pal["danger"])
            return
        app.local_store.record(bundle["shipment"]["takip_no"], bundle)
        _render_qt_chips()
        src_lbl = f"⚡ RAM Önbellek {ms:.2f} ms" if bundle.get("source") == "ram_cache" else f"⚡ UNIQUE INDEX {ms:.2f} ms"
        txt, clr = _format_public_status(bundle, src_lbl)
        if qt_state["seq"] == cur_seq and qt_result_lbl.winfo_exists():
            qt_result_lbl.configure(text=txt, text_color=clr)

    def _pick_recent(code: str) -> None:
        qt_entry.delete(0, "end")
        qt_entry.insert(0, code)
        snap = app.local_store.get_snapshot(code)
        if snap and snap.get("shipment"):
            qt_state["seq"] += 1
            cur_seq = qt_state["seq"]
            txt, clr = _format_public_status(snap, "⚡ 0ms Yerel Önbellek • Doğrulanıyor")
            qt_result_lbl.configure(text=txt, text_color=clr)

            def _reval(fresh: Optional[Dict[str, Any]]) -> None:
                if not fresh or qt_state["seq"] != cur_seq or not qt_result_lbl.winfo_exists():
                    return
                app.local_store.record(fresh["shipment"]["takip_no"], fresh)
                ftxt, fclr = _format_public_status(fresh, "⚡ 0ms Önbellek • ✔ Güncel")
                qt_result_lbl.configure(text=ftxt, text_color=fclr)

            app.bg_runner.submit(app, lambda: app.db.get_tracking_bundle_cached(code), on_success=_reval)
        else:
            _query_quick(code)

    def _prefetch_auth_input() -> None:
        if not qt_entry.winfo_exists():
            return
        code = qt_entry.get().strip().upper()
        if len(code) >= 8:
            app.bg_runner.submit(app, lambda: app.db.prefetch_tracking(code))

    ctk.CTkButton(
        qt_top, text="🔍 Sorgula", width=92, height=32, corner_radius=9,
        fg_color=pal["accent"], hover_color=pal["accent_hover"],
        font=ctk.CTkFont(family=ff, size=11, weight="bold"), command=_query_quick,
    ).pack(side="left", padx=(0, 12))
    qt_result_lbl.pack(side="left", fill="x", expand=True)

    qt_entry.bind("<Return>", lambda _e: _query_quick())
    qt_entry.bind("<KeyRelease>", lambda _e: app.debouncer.schedule(app, "auth_qt_prefetch", 180, _prefetch_auth_input))
    _render_qt_chips()

    # Son sorgulanan kargo varsa açılışta 0ms'de yerel önbellekten göster + arka planda sessizce doğrula (SWR)
    _last_recent = app.local_store.get_recent_numbers()
    if _last_recent:
        _first_tn = _last_recent[0]
        _first_snap = app.local_store.get_snapshot(_first_tn)
        if _first_snap and _first_snap.get("shipment"):
            qt_entry.insert(0, _first_tn)
            _init_txt, _init_clr = _format_public_status(_first_snap, "⚡ 0ms Önbellek • Güncelleniyor")
            qt_result_lbl.configure(text=_init_txt, text_color=_init_clr)
            _init_seq = qt_state["seq"]

            def _swr_init_done(fresh: Optional[Dict[str, Any]]) -> None:
                if not fresh or qt_state["seq"] != _init_seq or not qt_result_lbl.winfo_exists():
                    return
                app.local_store.record(fresh["shipment"]["takip_no"], fresh)
                ftxt, fclr = _format_public_status(fresh, "⚡ 0ms Önbellek • ✔ Güncel")
                qt_result_lbl.configure(text=ftxt, text_color=fclr)

            app.bg_runner.submit(app, lambda c=_first_tn: app.db.get_tracking_bundle_cached(c), on_success=_swr_init_done)

    # Esnek, tam ekrana ve küçük ekranlara tam yayılan ana yerleşim
    shell = ctk.CTkFrame(app.root_container, fg_color="transparent")
    shell.pack(fill="both", expand=True, padx=26, pady=(8, 20))
    shell.rowconfigure(0, weight=1)
    shell.columnconfigure(0, weight=5, uniform="auth")
    shell.columnconfigure(1, weight=6, uniform="auth")

    # -------------------------------------------------------------------------
    # SOL PANEL: KARAGÖZ EXPRESS MARKA VİTRİNİ & DEMO MODU KARTI
    # -------------------------------------------------------------------------
    left_card = ctk.CTkFrame(
        shell, fg_color=pal["card"], corner_radius=18, border_width=1, border_color=pal["border"]
    )
    left_card.grid(row=0, column=0, padx=(0, 12), sticky="nsew")
    left_scroll = ctk.CTkScrollableFrame(left_card, fg_color="transparent")
    left_scroll.pack(fill="both", expand=True, padx=6, pady=6)

    ctk.CTkFrame(left_scroll, height=5, fg_color=pal["accent"], corner_radius=4).pack(fill="x", padx=14, pady=(10, 12))
    ctk.CTkLabel(
        left_scroll, text="  TÜRKİYE 81 İL LOJİSTİK AĞI  ",
        font=ctk.CTkFont(family=ff, size=10, weight="bold"),
        fg_color="#3B2418" if is_dark else "#FDE8D8",
        text_color="#FDBA74" if is_dark else "#9A3412",
        corner_radius=7,
    ).pack(anchor="w", padx=16)

    ctk.CTkLabel(
        left_scroll, text=firma, font=ctk.CTkFont(family=ff, size=23, weight="bold"),
        text_color=pal["text"], anchor="w",
    ).pack(fill="x", padx=16, pady=(8, 2))
    desc_lbl = ctk.CTkLabel(
        left_scroll,
        text="01 Adana'dan 81 Düzce'ye gerçek Haversine mesafe, aktarma rota simülasyonu, filo kapasite kontrolü ve kurumsal finans yönetimi.",
        font=ctk.CTkFont(family=ff, size=12), text_color=pal["text_muted"], justify="left", anchor="w", wraplength=480,
    )
    desc_lbl.pack(fill="x", padx=16, pady=(0, 12))

    # Yerel Pillow görselleri (internet bağımsız, önbellekli)
    img_row = ctk.CTkFrame(left_scroll, fg_color="transparent")
    img_row.pack(fill="x", padx=12, pady=(4, 12))
    truck_lbl = ctk.CTkLabel(img_row, text="", image=app.assets.get_image("hero_truck.png", (250, 125)))
    truck_lbl.pack(side="left", padx=(4, 6))
    route_lbl = ctk.CTkLabel(img_row, text="", image=app.assets.get_image("illus_route.png", (196, 98)))
    route_lbl.pack(side="right", padx=(6, 4))

    # Güvenlik özellikleri rozeti
    sec_box = ctk.CTkFrame(left_scroll, fg_color=pal["card_alt"], corner_radius=12, border_width=1, border_color=pal["border"])
    sec_box.pack(fill="x", padx=14, pady=(2, 12))
    bullet_lbls = []
    for bullet in [
        "🔐  Her kullanıcıya özel tuzlanmış PBKDF2-HMAC-SHA256 parola koruması",
        "🛡️  5 hatalı girişte geçici kilitleme ve güvenlik sorusuyla kurtarma",
        "🗺️  81 il, 7 coğrafi bölge ve 12 bölgesel aktarma merkezi rota ağı",
        "👥  Yönetici, Şube Personeli ve Kurye rol bazlı yetkilendirme",
    ]:
        bl = ctk.CTkLabel(
            sec_box, text=bullet, font=ctk.CTkFont(family=ff, size=11),
            text_color=pal["text"], anchor="w", justify="left", wraplength=470,
        )
        bl.pack(fill="x", padx=14, pady=4)
        bullet_lbls.append(bl)

    # Ayrı Demo Modu Kartı (gerçek hesaplardan izole)
    demo_box = ctk.CTkFrame(
        left_scroll, fg_color="#2B2118" if is_dark else "#FDF1E6",
        corner_radius=14, border_width=1, border_color=pal["warning"],
    )
    demo_box.pack(fill="x", padx=14, pady=(4, 14))
    ctk.CTkLabel(
        demo_box, text="🎮  Hızlı İnceleme / Sunum İçin Ayrı Demo Modu",
        font=ctk.CTkFont(family=ff, size=13, weight="bold"), text_color=pal["warning"], anchor="w",
    ).pack(fill="x", padx=14, pady=(10, 2))
    demo_desc_lbl = ctk.CTkLabel(
        demo_box,
        text="Hesap oluşturmadan sistemi 81 ilden hazır örnek kargolar, canlı filo radarı ve grafiklerle izole demo veritabanında test edin. Gerçek hesaplarınız etkilenmez.",
        font=ctk.CTkFont(family=ff, size=11), text_color=pal["text_muted"], justify="left", anchor="w", wraplength=470,
    )
    demo_desc_lbl.pack(fill="x", padx=14, pady=(0, 10))
    ctk.CTkButton(
        demo_box, text="🎮  Demo Modu ile Dene (İzole Önizleme)", height=38, corner_radius=10,
        fg_color="#B45309", hover_color="#92400E", text_color="#FFFFFF",
        font=ctk.CTkFont(family=ff, size=12, weight="bold"),
        command=app.enter_demo_mode,
    ).pack(fill="x", padx=14, pady=(0, 12))

    def _on_auth_resize(win_w: int, _win_h: int) -> None:
        if not left_card.winfo_exists():
            return
        try:
            col_w = max(360, int((win_w - 110) * 0.43))
            desc_lbl.configure(wraplength=col_w)
            demo_desc_lbl.configure(wraplength=col_w)
            for bl in bullet_lbls:
                bl.configure(wraplength=col_w - 10)
            tw_img = 290 if win_w >= 1650 else (250 if win_w >= 1300 else 210)
            rw_img = 224 if win_w >= 1650 else (196 if win_w >= 1300 else 166)
            truck_lbl.configure(image=app.assets.get_image("hero_truck.png", (tw_img, tw_img // 2)))
            route_lbl.configure(image=app.assets.get_image("illus_route.png", (rw_img, rw_img // 2)))
        except Exception:
            pass

    app.win_mgr.register_resize_listener("auth", _on_auth_resize)

    # -------------------------------------------------------------------------
    # SAĞ PANEL: GERÇEK GİRİŞ YAP & KAYIT OL SEKMELERİ
    # -------------------------------------------------------------------------
    right_card = ctk.CTkFrame(
        shell, fg_color=pal["card"], corner_radius=18, border_width=1, border_color=pal["border"]
    )
    right_card.grid(row=0, column=1, padx=(12, 0), sticky="nsew")

    auth_tabs = ctk.CTkTabview(
        right_card, fg_color=pal["card"], corner_radius=14,
        segmented_button_fg_color=pal["card_alt"],
        segmented_button_selected_color=pal["accent"],
        segmented_button_selected_hover_color=pal["accent_hover"],
    )
    auth_tabs.pack(fill="both", expand=True, padx=16, pady=14)
    tab_login = auth_tabs.add("🔐  Giriş Yap")
    tab_reg = auth_tabs.add("✨  Kayıt Ol")

    # ==================== SEKME 1: GİRİŞ YAP (ŞİFRE ÖNCEDEN DOLU DEĞİL!) ====================
    ctk.CTkLabel(
        tab_login, text="Hesabınıza Giriş Yapın",
        font=ctk.CTkFont(family=ff, size=20, weight="bold"), text_color=pal["text"], anchor="w",
    ).pack(fill="x", padx=18, pady=(18, 2))
    ctk.CTkLabel(
        tab_login, text="Kullanıcı adınız veya kayıtlı e-posta adresiniz ile oturum açın.",
        font=ctk.CTkFont(family=ff, size=11), text_color=pal["text_muted"], anchor="w",
    ).pack(fill="x", padx=18, pady=(0, 18))

    ctk.CTkLabel(tab_login, text="Kullanıcı Adı veya E-posta *", font=ctk.CTkFont(family=ff, size=12, weight="bold"), anchor="w").pack(fill="x", padx=18, pady=(0, 4))
    app.login_user_entry = ctk.CTkEntry(tab_login, height=40, corner_radius=10, placeholder_text="Kullanıcı adınızı veya e-postanızı giriniz")
    app.login_user_entry.pack(fill="x", padx=18, pady=(0, 14))

    ctk.CTkLabel(tab_login, text="Şifre *", font=ctk.CTkFont(family=ff, size=12, weight="bold"), anchor="w").pack(fill="x", padx=18, pady=(0, 4))
    app.login_pass_entry = ctk.CTkEntry(tab_login, height=40, corner_radius=10, show="•", placeholder_text="Şifrenizi giriniz")
    app.login_pass_entry.pack(fill="x", padx=18, pady=(0, 10))

    opt_row = ctk.CTkFrame(tab_login, fg_color="transparent")
    opt_row.pack(fill="x", padx=18, pady=(0, 10))
    app.show_pass_var = tk.BooleanVar(value=False)
    ctk.CTkCheckBox(
        opt_row, text="Şifreyi göster", variable=app.show_pass_var,
        font=ctk.CTkFont(family=ff, size=11),
        command=lambda: app.login_pass_entry.configure(show="" if app.show_pass_var.get() else "•"),
    ).pack(side="left")
    ctk.CTkButton(
        opt_row, text="🔑 Şifremi Unuttum?", width=136, height=26, fg_color="transparent",
        text_color=pal["accent"], hover_color=pal["card_alt"],
        font=ctk.CTkFont(family=ff, size=11, weight="bold"),
        command=lambda: open_forgot_password_dialog(app),
    ).pack(side="right")

    app.login_error_lbl = ctk.CTkLabel(
        tab_login, text="", font=ctk.CTkFont(family=ff, size=11, weight="bold"),
        text_color=pal["danger"], wraplength=410, anchor="w", justify="left",
    )
    app.login_error_lbl.pack(fill="x", padx=18, pady=(2, 10))

    ctk.CTkButton(
        tab_login, text="Giriş Yap  →", height=44, corner_radius=11,
        fg_color=pal["accent"], hover_color=pal["accent_hover"],
        font=ctk.CTkFont(family=ff, size=14, weight="bold"),
        command=app._handle_login,
    ).pack(fill="x", padx=18, pady=(2, 14))

    sep_info = ctk.CTkFrame(tab_login, fg_color=pal["card_alt"], corner_radius=10, border_width=1, border_color=pal["border"])
    sep_info.pack(fill="x", padx=18, pady=(8, 10))
    ctk.CTkLabel(
        sep_info,
        text="Hesabınız yok mu? Yukarıdaki '✨ Kayıt Ol' sekmesinden saniyeler içinde gerçek hesabınızı oluşturabilir veya sol alttaki Demo Modu ile sistemi inceleyebilirsiniz.",
        font=ctk.CTkFont(family=ff, size=11), text_color=pal["text_muted"], wraplength=390, justify="left", anchor="w",
    ).pack(fill="x", padx=12, pady=10)

    app.login_user_entry.bind("<Return>", lambda _e: app.login_pass_entry.focus_set())
    app.login_pass_entry.bind("<Return>", lambda _e: app._handle_login())

    # ==================== SEKME 2: KAYIT OL (LAZY LOAD — YALNIZCA TIKLANINCA YÜKLENİR) ====================
    reg_built = {"done": False}

    def _build_register_tab() -> None:
        if reg_built["done"] or not tab_reg.winfo_exists():
            return
        reg_built["done"] = True
        reg_scroll = ctk.CTkScrollableFrame(tab_reg, fg_color="transparent")
        reg_scroll.pack(fill="both", expand=True, padx=4, pady=4)

        has_admin = app.db.has_any_admin()
        role_hint = (
            "Yeni kayıt olan kullanıcılar Şube Personeli veya Kurye rolüyle açılır (Yönetici sonradan rol değiştirebilir)."
            if has_admin
            else "Sistemde henüz Yönetici bulunmadığından ilk kayıt olan bu hesaba otomatik Yönetici (Admin) yetkisi verilecektir."
        )
        ctk.CTkLabel(
            reg_scroll, text="Yeni Hesap Oluştur",
            font=ctk.CTkFont(family=ff, size=18, weight="bold"), text_color=pal["text"], anchor="w",
        ).pack(fill="x", padx=10, pady=(4, 2))
        ctk.CTkLabel(
            reg_scroll, text=role_hint,
            font=ctk.CTkFont(family=ff, size=10), text_color=pal["secondary"] if not has_admin else pal["text_muted"],
            wraplength=430, justify="left", anchor="w",
        ).pack(fill="x", padx=10, pady=(0, 10))

        grid = ctk.CTkFrame(reg_scroll, fg_color="transparent")
        grid.pack(fill="x", padx=8)
        grid.columnconfigure(0, weight=1, uniform="rg")
        grid.columnconfigure(1, weight=1, uniform="rg")

        def _lbl(r: int, c: int, txt: str, span: int = 1) -> None:
            ctk.CTkLabel(grid, text=txt, font=ctk.CTkFont(family=ff, size=11, weight="bold"), anchor="w").grid(
                row=r, column=c, columnspan=span, sticky="w", padx=4, pady=(4, 2)
            )

        _lbl(0, 0, "Ad Soyad *")
        _lbl(0, 1, "Kullanıcı Adı *")
        reg_fname = ctk.CTkEntry(grid, height=34, placeholder_text="Örn. Ahmet Yılmaz")
        reg_uname = ctk.CTkEntry(grid, height=34, placeholder_text="Örn. ahmet.yilmaz")
        reg_fname.grid(row=1, column=0, sticky="ew", padx=4, pady=(0, 6))
        reg_uname.grid(row=1, column=1, sticky="ew", padx=4, pady=(0, 6))

        _lbl(2, 0, "E-posta Adresi *")
        _lbl(2, 1, "Telefon *")
        reg_email = ctk.CTkEntry(grid, height=34, placeholder_text="ad.soyad@firma.com")
        reg_phone = ctk.CTkEntry(grid, height=34, placeholder_text="05XX XXX XX XX")
        reg_email.grid(row=3, column=0, sticky="ew", padx=4, pady=(0, 6))
        reg_phone.grid(row=3, column=1, sticky="ew", padx=4, pady=(0, 6))

        _lbl(4, 0, "Şehir (81 İl) *")
        _lbl(4, 1, "Şube / Çalışma Birimi")
        existing_branches: List[str] = app._get_branch_names(include_genel=False)
        reg_city = ctk.CTkComboBox(grid, values=TURKEY_SORTED_CITIES, height=34)
        reg_city.set("İstanbul")
        reg_branch = ctk.CTkComboBox(grid, values=existing_branches or ["İstanbul Merkez Şubesi"], height=34)
        reg_branch.set(existing_branches[0] if existing_branches else "İstanbul Merkez Şubesi")

        def _on_reg_city_pick(city_name: str) -> None:
            matched = [b for b in existing_branches if b.startswith(city_name)]
            reg_branch.set(matched[0] if matched else f"{city_name} Merkez Şubesi ({get_city_region(city_name)})")

        reg_city.configure(command=_on_reg_city_pick)
        reg_city.grid(row=5, column=0, sticky="ew", padx=4, pady=(0, 6))
        reg_branch.grid(row=5, column=1, sticky="ew", padx=4, pady=(0, 6))

        _lbl(6, 0, "Hesap Rolü *")
        _lbl(6, 1, "Güvenlik Sorusu *")
        reg_role = ctk.CTkComboBox(grid, values=[ROLE_STAFF, ROLE_COURIER], height=34)
        reg_role.set(ROLE_STAFF)
        if not has_admin:
            reg_role.set("Yönetici (İlk Kayıt)")
            reg_role.configure(state="disabled")
        reg_sq = ctk.CTkComboBox(grid, values=SECURITY_QUESTIONS, height=34)
        reg_sq.set(SECURITY_QUESTIONS[0])
        reg_role.grid(row=7, column=0, sticky="ew", padx=4, pady=(0, 6))
        reg_sq.grid(row=7, column=1, sticky="ew", padx=4, pady=(0, 6))

        _lbl(8, 0, "Güvenlik Sorusu Cevabı (Şifre Kurtarma İçin) *", span=2)
        reg_sa = ctk.CTkEntry(grid, height=34, placeholder_text="Cevabınız PBKDF2 ile şifrelenerek saklanır")
        reg_sa.grid(row=9, column=0, columnspan=2, sticky="ew", padx=4, pady=(0, 6))

        _lbl(10, 0, "Şifre (En az 6 karakter) *")
        _lbl(10, 1, "Şifre Tekrarı *")
        reg_pw1 = ctk.CTkEntry(grid, height=34, show="•", placeholder_text="En az 6 karakter")
        reg_pw2 = ctk.CTkEntry(grid, height=34, show="•", placeholder_text="Şifrenizi tekrar giriniz")
        reg_pw1.grid(row=11, column=0, sticky="ew", padx=4, pady=(0, 6))
        reg_pw2.grid(row=11, column=1, sticky="ew", padx=4, pady=(0, 6))

        reg_err_lbl = ctk.CTkLabel(
            reg_scroll, text="", font=ctk.CTkFont(family=ff, size=11, weight="bold"),
            text_color=pal["danger"], wraplength=420, anchor="w", justify="left",
        )
        reg_err_lbl.pack(fill="x", padx=12, pady=(4, 6))

        def _handle_register() -> None:
            reg_err_lbl.configure(text="")
            try:
                new_user = app.db.register_user(
                    full_name=reg_fname.get(),
                    username=reg_uname.get(),
                    email=reg_email.get(),
                    phone=reg_phone.get(),
                    city=reg_city.get(),
                    branch=reg_branch.get(),
                    role_choice=reg_role.get(),
                    security_question=reg_sq.get(),
                    security_answer=reg_sa.get(),
                    password=reg_pw1.get(),
                    password_confirm=reg_pw2.get(),
                )
                messagebox.showinfo(
                    "Kayıt Başarılı",
                    f"Hoş geldiniz, {new_user['ad_soyad']}!\n\n"
                    f"• Kullanıcı Adı: {new_user['kullanici_adi']}\n"
                    f"• Atanan Rol: {new_user['rol']}\n"
                    f"• Şehir / Şube: {new_user['sehir']} — {new_user['bagli_sube']}\n\n"
                    f"Hesabınızla oturumunuz otomatik olarak başlatılıyor.",
                )
                app._complete_login(new_user, is_demo=False)
            except ValueError as exc:
                reg_err_lbl.configure(text=f"⚠  {exc}")

        ctk.CTkButton(
            reg_scroll, text="✨  Hesap Oluştur ve Giriş Yap", height=42, corner_radius=10,
            fg_color=pal["success"], hover_color="#047857",
            font=ctk.CTkFont(family=ff, size=13, weight="bold"),
            command=_handle_register,
        ).pack(fill="x", padx=12, pady=(2, 10))

    def _on_auth_tab_change() -> None:
        if "Kayıt" in auth_tabs.get():
            _build_register_tab()

    auth_tabs.configure(command=_on_auth_tab_change)
