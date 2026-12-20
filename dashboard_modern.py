#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dashboard_modern.py - Karagöz Express Modern Görsel Ana Sayfa (Dashboard)
Koyu/Açık temalı karşılama bannerı, Pillow/özel PNG kargo kamyonu & rota/paket illüstrasyonları,
önbellekli CTkImage KPI ikonları, pencere boyutuna duyarlı esnek grid (6x1 <-> 3x2) ve
bellekten düzgün temizlenen (FigureRegistry) gömülü Matplotlib grafikleri.
"""

from typing import Any, Dict, List

import customtkinter as ctk

from database import (
    ROLE_ADMIN,
    ROLE_STAFF,
    STATUS_COLORS,
    STATUS_LIST,
    format_dt_tr,
    format_tl,
    get_delay_or_remaining_text,
)


def render_modern_dashboard(parent: Any, app: Any) -> None:
    """Modern, görsel ve yeniden boyutlandırmaya tam uyumlu Ana Panel ekranını çizer."""
    pal = app.palette()
    is_dark = ctk.get_appearance_mode() == "Dark"
    firma = app.db.get_settings().get("firma_adi", "KARAGÖZ EXPRESS LOJİSTİK")
    user = app.current_user or {"ad_soyad": "Yusuf Efe Karagöz", "rol": ROLE_ADMIN}

    stats = app.db.get_dashboard_stats()
    recent_hist = app.db.get_recent_history(6)
    branch_cnt = len(app.db.get_all_branches(only_active=True))
    fleet_all = app.db.get_all_vehicles()
    active_veh = sum(1 for v in fleet_all if v["durum"] != "Bakımda")

    scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
    scroll.pack(fill="both", expand=True, padx=16, pady=12)

    # -------------------------------------------------------------------------
    # 1. KARŞILAMA GÖRSEL BANNERI (KOYU / AÇIK TEMA + KARGO KAMYONU İLLÜSTRASYONU)
    # -------------------------------------------------------------------------
    hero_card = ctk.CTkFrame(
        scroll, height=172, corner_radius=16, fg_color=pal["card"],
        border_width=1, border_color=pal["accent"] if is_dark else pal["border"],
    )
    hero_card.pack(fill="x", padx=4, pady=(0, 14))
    hero_card.pack_propagate(False)

    init_w = max(860, app.winfo_width() - 290)
    banner_bg_lbl = ctk.CTkLabel(hero_card, text="", image=app.assets.get_banner(init_w, 170))
    banner_bg_lbl.place(relx=0, rely=0, relwidth=1.0, relheight=1.0)

    hero_overlay = ctk.CTkFrame(hero_card, fg_color="transparent")
    hero_overlay.place(relx=0, rely=0, relwidth=1.0, relheight=1.0)

    hero_left = ctk.CTkFrame(hero_overlay, fg_color="transparent")
    hero_left.pack(side="left", fill="both", expand=True, padx=(24, 10), pady=14)

    badge_bg = "#3B2418" if is_dark else "#FDE8D8"
    badge_fg = "#FDBA74" if is_dark else "#9A3412"
    ctk.CTkLabel(
        hero_left, text=f"  🚚  {firma}  •  CANLI LOJİSTİK OPERASYON MERKEZİ  ",
        font=ctk.CTkFont(size=10, weight="bold"), fg_color=badge_bg, text_color=badge_fg, corner_radius=7,
    ).pack(anchor="w", pady=(0, 6))

    ctk.CTkLabel(
        hero_left, text=f"Hoş geldiniz, {user['ad_soyad']}",
        font=ctk.CTkFont(size=22, weight="bold"), text_color=pal["text"], anchor="w",
    ).pack(anchor="w")

    summary_line = (
        f"{stats['total']} toplam gönderi   •   {stats['in_transit']} yolda/aktarmada   •   "
        f"{stats['out_for_delivery']} dağıtımda   •   {branch_cnt} aktif şube & {active_veh} hazır araç"
    )
    ctk.CTkLabel(
        hero_left, text=summary_line,
        font=ctk.CTkFont(size=12), text_color=pal["text_muted"], anchor="w",
    ).pack(anchor="w", pady=(3, 10))

    qa_row = ctk.CTkFrame(hero_left, fg_color="transparent")
    qa_row.pack(anchor="w")
    if user.get("rol") in (ROLE_ADMIN, ROLE_STAFF):
        ctk.CTkButton(
            qa_row, text="📦  Yeni Kargo (F2)", height=32, width=142, corner_radius=9,
            fg_color=pal["accent"], hover_color=pal["accent_hover"], font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: app.navigate("new_shipment"),
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            qa_row, text="🛰️  Canlı Filo Radarı", height=32, width=152, corner_radius=9,
            fg_color=pal["secondary"], hover_color=pal["secondary_hover"], font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: app.navigate("radar"),
        ).pack(side="left", padx=(0, 8))
    ctk.CTkButton(
        qa_row, text="🧭  Kargo Sorgula (F3)", height=32, width=154, corner_radius=9,
        fg_color=pal["card_alt"], text_color=pal["text"], border_width=1, border_color=pal["border"],
        hover_color=pal["border"], font=ctk.CTkFont(size=12, weight="bold"),
        command=lambda: app.navigate("tracking"),
    ).pack(side="left")

    hero_right = ctk.CTkFrame(hero_overlay, fg_color="transparent")
    hero_right.pack(side="right", padx=(6, 22), pady=10)
    truck_lbl = ctk.CTkLabel(hero_right, text="", image=app.assets.get_image("hero_truck.png", (276, 138)))
    truck_lbl.pack(anchor="center")

    # -------------------------------------------------------------------------
    # 2. ÖNBELLEKLİ CTKIMAGE İKONLU ESNEK 6'LI KPI KARTLARI (6x1 <-> 3x2)
    # -------------------------------------------------------------------------
    kpi_grid = ctk.CTkFrame(scroll, fg_color="transparent")
    kpi_grid.pack(fill="x", pady=(0, 14))

    kpi_defs = [
        ("Toplam Kargo", str(stats["total"]), "Kayıtlı tüm gönderiler", "#EA580C", "icon_total.png"),
        ("Yolda / Aktarmada", str(stats["in_transit"]), "Şube & aktarma hattında", "#D97706", "icon_transit.png"),
        ("Dağıtımda", str(stats["out_for_delivery"]), "Kurye teslimatında", "#0D9488", "icon_delivery.png"),
        ("Bugün Teslim", str(stats["delivered_today"]), "Bugün tamamlanan", "#16A34A", "icon_delivered.png"),
        ("Gecikmiş Gönderi", str(stats["delayed_count"]), "Tahmini süreyi aşan", "#E11D48", "icon_delayed.png"),
        ("Toplam Gelir", format_tl(stats["total_revenue"]), "Toplam taşıma cirosu", "#B45309", "icon_revenue.png"),
    ]
    kpi_cards: List[ctk.CTkFrame] = []
    for idx, (title, val, sub, color, icon_file) in enumerate(kpi_defs):
        hl = idx == 4 and stats["delayed_count"] > 0
        c = app._card(kpi_grid, border_color=color if hl else None)
        ctk.CTkFrame(c, height=4, fg_color=color, corner_radius=4).pack(fill="x", padx=12, pady=(10, 8))
        top_r = ctk.CTkFrame(c, fg_color="transparent")
        top_r.pack(fill="x", padx=12)
        icon_im = app.assets.get_image(icon_file, (36, 36))
        ctk.CTkLabel(top_r, text="", image=icon_im).pack(side="left", padx=(0, 10))
        txt_col = ctk.CTkFrame(top_r, fg_color="transparent")
        txt_col.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(txt_col, text=title, font=ctk.CTkFont(size=11, weight="bold"), text_color=pal["text_muted"], anchor="w").pack(fill="x")
        ctk.CTkLabel(
            txt_col, text=val, font=ctk.CTkFont(size=20 if idx < 5 else 16, weight="bold"),
            text_color=color if hl else pal["text"], anchor="w",
        ).pack(fill="x", pady=(1, 0))
        ctk.CTkLabel(c, text=sub, font=ctk.CTkFont(size=10), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=12, pady=(6, 10))
        kpi_cards.append(c)

    layout_state = {"cols": 0}

    def _layout_kpis(win_w: int) -> None:
        if not kpi_grid.winfo_exists():
            return
        cols = 6 if win_w >= 1340 else 3
        if cols == layout_state["cols"]:
            return
        layout_state["cols"] = cols
        for i in range(6):
            kpi_grid.columnconfigure(i, weight=1 if i < cols else 0, uniform="kpi" if i < cols else "")
        for idx, card in enumerate(kpi_cards):
            card.grid_forget()
            r, col_i = divmod(idx, cols)
            card.grid(row=r, column=col_i, padx=5, pady=5, sticky="nsew")

    _layout_kpis(max(1000, app.winfo_width()))

    # -------------------------------------------------------------------------
    # 3. GÖMÜLÜ MATPLOTLİB GRAFİKLERİ (LAZY RENDER + BELLEK TEMİZLİKLİ FIGUREREGISTRY)
    # -------------------------------------------------------------------------
    chart_card = app._card(scroll)
    chart_card.pack(fill="x", padx=4, pady=(0, 14))
    ch_hdr = ctk.CTkFrame(chart_card, fg_color="transparent")
    ch_hdr.pack(fill="x", padx=16, pady=(10, 0))
    ctk.CTkLabel(ch_hdr, text="📊  Anlık Operasyon ve Şehir Yoğunluğu Grafikleri", font=ctk.CTkFont(size=14, weight="bold"), text_color=pal["text"]).pack(side="left")
    ctk.CTkLabel(ch_hdr, text="SQLite İndeksli Canlı Veri • Gecikmesiz Yükleme", font=ctk.CTkFont(size=10, weight="bold"), text_color=pal["secondary"]).pack(side="right")

    chart_holder = ctk.CTkFrame(chart_card, fg_color="transparent", height=365)
    chart_holder.pack(fill="both", expand=True)
    chart_loading = ctk.CTkLabel(
        chart_holder, text="📊  Grafikler hazırlanıyor...",
        font=ctk.CTkFont(size=12, weight="bold"), text_color=pal["text_muted"],
    )
    chart_loading.pack(expand=True, pady=120)

    def _draw_charts_lazy() -> None:
        if not chart_holder.winfo_exists():
            return
        try:
            chart_loading.destroy()
        except Exception:
            pass
        from ui import ensure_matplotlib
        _, Figure, FigureCanvasTkAgg, _ = ensure_matplotlib()
        fig = app.fig_registry.register("dashboard", Figure(figsize=(11.2, 3.85), dpi=98, facecolor=pal["chart_bg"]))
        ax1, ax2 = fig.add_subplot(121), fig.add_subplot(122)
        for ax in (ax1, ax2):
            ax.set_facecolor(pal["chart_bg"])
            ax.tick_params(colors=pal["text"], labelsize=9)
            ax.spines["top"].set_visible(False)
            ax.spines["right"].set_visible(False)
            ax.spines["left"].set_color(pal["chart_grid"])
            ax.spines["bottom"].set_color(pal["chart_grid"])

        st_lbls = [s.replace("Çıkış Şubesinden Yola Çıktı", "Yola Çıktı").replace("Aktarma Merkezinde", "Aktarmada") for s in STATUS_LIST]
        st_vals = [stats["status_counts"].get(s, 0) for s in STATUS_LIST]
        b1 = ax1.barh(range(len(st_lbls)), st_vals, color=[STATUS_COLORS[s] for s in STATUS_LIST], height=0.62)
        ax1.set_yticks(range(len(st_lbls)))
        ax1.set_yticklabels(st_lbls, color=pal["text"], fontsize=9)
        ax1.invert_yaxis()
        ax1.set_title("Durum Bazlı Kargo Dağılımı", color=pal["text"], fontsize=11, fontweight="bold", pad=8)
        ax1.grid(axis="x", linestyle="--", alpha=0.38, color=pal["chart_grid"])
        ax1.set_xlim(0, max(max(st_vals, default=1) + 1.4, 3))
        for b, v in zip(b1, st_vals):
            ax1.text(b.get_width() + 0.12, b.get_y() + b.get_height() / 2, str(v), va="center", color=pal["text"], fontsize=9, fontweight="bold")

        if stats["top_cities"]:
            cn, cv = [x[0] for x in stats["top_cities"]], [x[1] for x in stats["top_cities"]]
            cols = ["#EA580C", "#D97706", "#0D9488", "#16A34A", "#CA8A04", "#B45309", "#0F766E", "#C2410C"]
            b2 = ax2.bar(range(len(cn)), cv, color=[cols[i % len(cols)] for i in range(len(cn))], width=0.58)
            ax2.set_xticks(range(len(cn)))
            ax2.set_xticklabels(cn, rotation=24, ha="right", color=pal["text"], fontsize=9)
            ax2.set_ylim(0, max(max(cv, default=1) + 1.4, 3))
            for b, v in zip(b2, cv):
                ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.12, str(v), ha="center", color=pal["text"], fontsize=9, fontweight="bold")
        ax2.set_title("Şehir Bazlı Kargo Yoğunluğu (Çıkış + Varış)", color=pal["text"], fontsize=11, fontweight="bold", pad=8)
        ax2.grid(axis="y", linestyle="--", alpha=0.38, color=pal["chart_grid"])

        fig.tight_layout(pad=1.8)
        fig.subplots_adjust(bottom=0.24)
        cv_tk = FigureCanvasTkAgg(fig, master=chart_holder)
        cv_tk.draw()
        cv_tk.get_tk_widget().pack(fill="both", expand=True, padx=10, pady=(4, 10))

    app.after(20, _draw_charts_lazy)

    # -------------------------------------------------------------------------
    # 4. GÖRSEL LOJİSTİK VİTRİN ŞERİDİ (ROTA HARİTASI & GÜVENLİ PAKET İLLÜSTRASYONU)
    # -------------------------------------------------------------------------
    vis_row = ctk.CTkFrame(scroll, fg_color="transparent")
    vis_row.pack(fill="x", padx=4, pady=(0, 14))
    vis_row.columnconfigure(0, weight=1, uniform="vis")
    vis_row.columnconfigure(1, weight=1, uniform="vis")

    v1 = app._card(vis_row)
    v1.grid(row=0, column=0, padx=(0, 6), sticky="nsew")
    ctk.CTkLabel(v1, text="", image=app.assets.get_image("illus_route.png", (184, 92))).pack(side="left", padx=(12, 10), pady=10)
    v1_t = ctk.CTkFrame(v1, fg_color="transparent")
    v1_t.pack(side="left", fill="both", expand=True, padx=(0, 12), pady=10)
    ctk.CTkLabel(v1_t, text="Türkiye Geneli Aktarma & Filo Ağı", font=ctk.CTkFont(size=13, weight="bold"), text_color=pal["accent"], anchor="w").pack(fill="x")
    ctk.CTkLabel(
        v1_t, text=f"{branch_cnt} aktif şube ve aktarma merkezi üzerinden {active_veh} aktif araçla kesintisiz sevkiyat takibi.",
        font=ctk.CTkFont(size=11), text_color=pal["text_muted"], justify="left", anchor="w", wraplength=300,
    ).pack(fill="x", pady=(3, 6))
    if user.get("rol") in (ROLE_ADMIN, ROLE_STAFF):
        ctk.CTkButton(v1_t, text="Canlı Radarı Aç →", height=26, width=132, fg_color=pal["accent"], hover_color=pal["accent_hover"],
                      font=ctk.CTkFont(size=11, weight="bold"), command=lambda: app.navigate("radar")).pack(anchor="w")

    v2 = app._card(vis_row)
    v2.grid(row=0, column=1, padx=(6, 0), sticky="nsew")
    ctk.CTkLabel(v2, text="", image=app.assets.get_image("illus_package.png", (156, 92))).pack(side="left", padx=(12, 10), pady=10)
    v2_t = ctk.CTkFrame(v2, fg_color="transparent")
    v2_t.pack(side="left", fill="both", expand=True, padx=(0, 12), pady=10)
    ctk.CTkLabel(v2_t, text="Dijital İmza, 4'lü Etiket & KDV'li Fatura", font=ctk.CTkFont(size=13, weight="bold"), text_color=pal["secondary"], anchor="w").pack(fill="x")
    ctk.CTkLabel(
        v2_t, text="QR/Barkod doğrulama, 4 haneli teslimat PIN'i, toplu PDF etiket ve kurumsal finansal raporlar tek ekranda.",
        font=ctk.CTkFont(size=11), text_color=pal["text_muted"], justify="left", anchor="w", wraplength=300,
    ).pack(fill="x", pady=(3, 6))
    if user.get("rol") in (ROLE_ADMIN, ROLE_STAFF):
        ctk.CTkButton(v2_t, text="Operasyon & Liste →", height=26, width=142, fg_color=pal["secondary"], hover_color=pal["secondary_hover"],
                      font=ctk.CTkFont(size=11, weight="bold"), command=lambda: app.navigate("operations")).pack(anchor="w")

    # -------------------------------------------------------------------------
    # 5. ALT BÖLÜM: GECİKMİŞ KARGOLAR & SON LOJİSTİK HAREKETLERİ
    # -------------------------------------------------------------------------
    bot = ctk.CTkFrame(scroll, fg_color="transparent")
    bot.pack(fill="x", padx=4, pady=(0, 8))
    bot.columnconfigure(0, weight=1, uniform="b")
    bot.columnconfigure(1, weight=1, uniform="b")

    dc = app._card(bot)
    dc.grid(row=0, column=0, padx=(0, 6), sticky="nsew")
    ctk.CTkLabel(dc, text="⚠️  Gecikmiş & Öncelikli Kargolar", font=ctk.CTkFont(size=14, weight="bold"), text_color=pal["danger"], anchor="w").pack(fill="x", padx=16, pady=(12, 6))
    if stats["delayed_list"]:
        for s in stats["delayed_list"][:5]:
            rt, _ = get_delay_or_remaining_text(s)
            rf = ctk.CTkFrame(dc, fg_color=pal["danger_bg"], corner_radius=10)
            rf.pack(fill="x", padx=14, pady=4)
            ctk.CTkLabel(
                rf, text=f"{s['takip_no']}  •  {s['gonderici_il']} → {s['alici_il']}\nKonum: {s['mevcut_sube']}  |  {rt}",
                font=ctk.CTkFont(size=11), justify="left", anchor="w",
            ).pack(side="left", padx=12, pady=7, fill="x", expand=True)
            ctk.CTkButton(
                rf, text="İncele", width=68, height=28, fg_color=pal["danger"], hover_color="#B91C1C",
                command=lambda tn=s["takip_no"]: app.open_tracking_for(tn),
            ).pack(side="right", padx=10, pady=7)
    else:
        ctk.CTkLabel(dc, text="✔  Tüm kargolar tahmini teslimat süresi içerisindedir.", text_color=pal["success"], font=ctk.CTkFont(size=12, weight="bold")).pack(padx=16, pady=24)

    rc = app._card(bot)
    rc.grid(row=0, column=1, padx=(6, 0), sticky="nsew")
    ctk.CTkLabel(rc, text="🕒  Son Lojistik Hareketleri", font=ctk.CTkFont(size=14, weight="bold"), anchor="w").pack(fill="x", padx=16, pady=(12, 6))
    for h in recent_hist[:5]:
        rf = ctk.CTkFrame(rc, fg_color=pal["card_alt"], corner_radius=10)
        rf.pack(fill="x", padx=14, pady=4)
        ctk.CTkLabel(
            rf, text=f"{h['takip_no']}  •  {h['durum']} ({format_dt_tr(h['zaman'])})\n{h['il']} - {h['sube']}  |  Plaka: {h['arac_plaka'] or '-'}",
            font=ctk.CTkFont(size=11), justify="left", anchor="w",
        ).pack(side="left", padx=12, pady=7, fill="x", expand=True)
        ctk.CTkButton(
            rf, text="Takip", width=66, height=28, fg_color=pal["accent"], hover_color=pal["accent_hover"],
            command=lambda tn=h["takip_no"]: app.open_tracking_for(tn),
        ).pack(side="right", padx=10, pady=7)

    # Pencere boyutu değiştiğinde (Tam Pencere / Tam Ekran / Normal) banner + KPI grid uyumu
    def _on_dash_resize(win_w: int, _win_h: int) -> None:
        if not hero_card.winfo_exists():
            return
        avail_w = max(640, win_w - 290)
        try:
            banner_bg_lbl.configure(image=app.assets.get_banner(avail_w, 170))
            tr_w = 296 if avail_w >= 1150 else (240 if avail_w >= 900 else 196)
            truck_lbl.configure(image=app.assets.get_image("hero_truck.png", (tr_w, tr_w // 2)))
            _layout_kpis(win_w)
        except Exception:
            pass

    app.win_mgr.register_resize_listener("dashboard", _on_dash_resize)
