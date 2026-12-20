#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
polish_ui.py - Karagöz Express Kusursuz Sunum Arayüz Modülleri:
1. Türkiye Geneli Canlı Filo & Kargo Radarı (Etkileşimli Harita + Detay Kartı)
2. Gelir-Gider, KDV & Net Kâr Analizi Sekmesi
3. Admin Paneli Çöp Kutusu (Soft Delete / Tek Tıkla Geri Al)
4. Şifre Değiştirme & Oturum Ekran Kilidi Pencereleri
"""

import math
import os
from datetime import datetime
from tkinter import filedialog, messagebox, ttk
from typing import Any, Dict, List, Optional

import customtkinter as ctk
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.lines import Line2D

from database import (
    HUB_EDGES,
    TURKEY_CITIES,
    TURKEY_OUTLINE,
    format_dt_tr,
    format_tl,
    get_delay_or_remaining_text,
    is_shipment_delayed,
)
from polish_core import compute_profitability_metrics, generate_vat_invoice_pdf
from reports import open_file_os
from turkey_map import curved_arc_xy, draw_turkey_provinces_base


# =============================================================================
# 1. TÜRKİYE GENELİ CANLI FİLO VE KARGO RADARI
# =============================================================================
def render_live_radar_view(parent, app: Any) -> None:
    """Yoldaki, aktarmadaki, dağıtımdaki ve gecikmiş tüm aktif kargoları tek Türkiye haritasında gösterir."""
    p = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")
    wrap = ctk.CTkFrame(parent, fg_color="transparent")
    wrap.pack(fill="both", expand=True, padx=16, pady=10)

    all_active = [s for s in app.db.get_all_shipments() if s["durum"] != "Teslim Edildi"]
    vehicles_map = {v["plaka"].upper(): v for v in app.db.get_all_vehicles()}
    delayed_n = sum(1 for s in all_active if is_shipment_delayed(s))
    cold_n = sum(1 for s in all_active if "Soğuk Zincir" in (s.get("ozel_etiketler") or ""))
    out_n = sum(1 for s in all_active if s["durum"] == "Dağıtıma Çıktı")
    active_vehs = sum(1 for v in vehicles_map.values() if v["durum"] == "Seferde")

    # Üst KPI ve Filtre Barı
    top = ctk.CTkFrame(wrap, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["border"])
    top.pack(fill="x", pady=(0, 8))
    left_info = ctk.CTkFrame(top, fg_color="transparent")
    left_info.pack(side="left", padx=14, pady=8)
    ctk.CTkLabel(left_info, text="🛰️ Türkiye Geneli Canlı Filo & Kargo Radarı", font=ctk.CTkFont(family=ff, size=15, weight="bold"), text_color=p["text"]).pack(anchor="w")
    ctk.CTkLabel(
        left_info,
        text=f"Aktif Gönderi: {len(all_active)}  •  🔴 Gecikmiş: {delayed_n}  •  ❄️ Soğuk Zincir: {cold_n}  •  🟡 Dağıtımda: {out_n}  •  🚛 Seferde Araç: {active_vehs}",
        font=ctk.CTkFont(family=ff, size=11, weight="bold"), text_color=p["text_muted"],
    ).pack(anchor="w")

    filter_seg = ctk.CTkSegmentedButton(top, values=["Tümü", "Gecikmiş", "Soğuk Zincir", "Dağıtımda", "Yolda / Aktarma"])
    filter_seg.set("Tümü")
    filter_seg.pack(side="right", padx=14, pady=10)

    body = ctk.CTkFrame(wrap, fg_color="transparent")
    body.pack(fill="both", expand=True)
    body.columnconfigure(0, weight=13)
    body.columnconfigure(1, weight=8)
    body.rowconfigure(0, weight=1)

    map_card = ctk.CTkFrame(body, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["border"])
    map_card.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

    right_col = ctk.CTkFrame(body, fg_color="transparent")
    right_col.grid(row=0, column=1, sticky="nsew")

    tbl_card = ctk.CTkFrame(right_col, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["border"])
    tbl_card.pack(fill="both", expand=True, pady=(0, 8))
    radar_tree = app._build_treeview(tbl_card, [
        ("tn", "Takip No", 112), ("konum", "Mevcut İl", 84), ("durum", "Durum", 118),
        ("plaka", "Plaka", 86), ("gec", "Zaman", 98),
    ], height=9)

    det_card = ctk.CTkFrame(right_col, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["accent"])
    det_card.pack(fill="x")
    det_title = ctk.CTkLabel(det_card, text="📍 Haritadan veya listeden kargo seçiniz", font=ctk.CTkFont(family=ff, size=13, weight="bold"), text_color=p["accent"], anchor="w")
    det_title.pack(fill="x", padx=12, pady=(10, 2))
    det_body = ctk.CTkLabel(det_card, text="Aktif gönderilerin canlı konumu, araç doluluğu ve gecikme bilgisi burada görüntülenir.", font=ctk.CTkFont(family=ff, size=11), text_color=p["text"], justify="left", anchor="w", wraplength=380)
    det_body.pack(fill="x", padx=12, pady=(2, 8))

    det_btns = ctk.CTkFrame(det_card, fg_color="transparent")
    det_btns.pack(fill="x", padx=12, pady=(0, 10))
    state: Dict[str, Any] = {"filtered": list(all_active), "selected": None, "coords": []}

    def _open_selected_tracking():
        sh = state.get("selected")
        if sh:
            app.open_tracking_for(sh["takip_no"])

    def _invoice_selected():
        sh = state.get("selected")
        if not sh:
            return
        path = filedialog.asksaveasfilename(title="KDV'li Fatura PDF Kaydet", defaultextension=".pdf", initialfile=f"Fatura_{sh['takip_no']}.pdf", filetypes=[("PDF", "*.pdf")])
        if not path:
            return
        try:
            generate_vat_invoice_pdf(sh, path, app.db.get_settings())
            app.db.log_audit(app.current_user, "PDF KDV'li Fatura", f"Radar üzerinden fatura oluşturuldu: {os.path.basename(path)}", tracking_no=sh["takip_no"])
            if messagebox.askyesno("Fatura Oluşturuldu", f"KDV'li PDF Fatura kaydedildi:\n{path}\n\nŞimdi açmak ister misiniz?"):
                open_file_os(path)
        except Exception as exc:
            messagebox.showerror("Fatura Hatası", str(exc))

    ctk.CTkButton(det_btns, text="🧭 Rota & Simülasyona Git", height=32, fg_color=p["accent"], hover_color=p["accent_hover"], command=_open_selected_tracking).pack(side="left", padx=(0, 6))
    ctk.CTkButton(det_btns, text="🧾 KDV'li Fatura PDF", height=32, fg_color=p["secondary"], hover_color=p["secondary_hover"], command=_invoice_selected).pack(side="left")

    map_canvas_holder = ctk.CTkFrame(map_card, fg_color="transparent")
    map_canvas_holder.pack(fill="both", expand=True, padx=6, pady=6)

    def _color_for_shipment(s: Dict[str, Any]) -> str:
        if is_shipment_delayed(s) or s["durum"] == "Teslim Edilemedi":
            return "#E11D48"
        if "Soğuk Zincir" in (s.get("ozel_etiketler") or ""):
            return "#0EA5E9"
        if s["durum"] == "Dağıtıma Çıktı":
            return "#F59E0B"
        return "#EA580C"

    def _draw_radar():
        if hasattr(app, "fig_registry"):
            app.fig_registry.close_group("radar")
        for ch in map_canvas_holder.winfo_children():
            ch.destroy()
        fig = Figure(figsize=(7.2, 4.9), dpi=98, facecolor=p["chart_bg"])
        if hasattr(app, "fig_registry"):
            app.fig_registry.register("radar", fig)
        ax = fig.add_subplot(111, facecolor=p["chart_bg"])

        # Gerçek 81 il sınırlı yüksek çözünürlüklü GeoJSON Türkiye haritası
        is_dark = ctk.get_appearance_mode() == "Dark"
        sel_sh = state.get("selected")
        active_counts: Dict[str, int] = {}
        for s in state["filtered"]:
            active_counts[s["mevcut_il"]] = active_counts.get(s["mevcut_il"], 0) + 1
        hl_cities: Dict[str, str] = {}
        if sel_sh:
            hl_cities[sel_sh["gonderici_il"]] = "#16A34A" if is_dark else "#86EFAC"
            hl_cities[sel_sh["alici_il"]] = "#E11D48" if is_dark else "#FDA4AF"
            hl_cities[sel_sh["mevcut_il"]] = "#EA580C" if is_dark else "#FDBA74"
        draw_turkey_provinces_base(ax, p, is_dark, highlight_cities=hl_cities, active_counts=active_counts, show_hub_network=True)

        # Aktif kargoların kavisli güzergâh yayları ve konum noktaları
        city_seen: Dict[str, int] = {}
        plotted_coords = []
        for s in state["filtered"]:
            cur_c = s["mevcut_il"]
            if cur_c not in TURKEY_CITIES:
                continue
            lat, lon, _, _ = TURKEY_CITIES[cur_c]
            cnt = city_seen.get(cur_c, 0)
            city_seen[cur_c] = cnt + 1
            if cnt > 0:
                ang = cnt * 1.15
                lon += 0.24 * math.cos(ang)
                lat += 0.16 * math.sin(ang)

            is_sel = bool(sel_sh and sel_sh["id"] == s["id"])
            if s["gonderici_il"] in TURKEY_CITIES and s["alici_il"] in TURKEY_CITIES:
                ola, olo, _, _ = TURKEY_CITIES[s["gonderici_il"]]
                dla, dlo, _, _ = TURKEY_CITIES[s["alici_il"]]
                if is_sel:
                    x1, y1 = curved_arc_xy(olo, ola, lon, lat, bend=0.14)
                    x2, y2 = curved_arc_xy(lon, lat, dlo, dla, bend=0.14)
                    ax.plot(x1, y1, color="#16A34A", linewidth=2.5, linestyle="-", zorder=4)
                    ax.plot(x2, y2, color="#14B8A6", linewidth=2.3, linestyle="--", zorder=4)
                    ax.scatter([olo, dlo], [ola, dla], s=60, c=["#16A34A", "#E11D48"], edgecolors="#FFFFFF", linewidths=1.2, zorder=5)
                else:
                    ax_x, ax_y = curved_arc_xy(olo, ola, dlo, dla, bend=0.10, steps=14)
                    ax.plot(ax_x, ax_y, color=p["accent"], linewidth=0.6, alpha=0.22, zorder=2)

            clr = _color_for_shipment(s)
            if is_sel:
                ax.scatter([lon], [lat], s=270, facecolors="none", edgecolors="#14B8A6", linewidths=2.3, zorder=6)
            elif clr == "#E11D48":
                ax.scatter([lon], [lat], s=185, facecolors="none", edgecolors="#E11D48", linewidths=1.4, alpha=0.70, zorder=5)

            ax.scatter([lon], [lat], s=96 if is_sel else 66, c=[clr], edgecolors="#FFFFFF", linewidths=1.1, zorder=7)
            plotted_coords.append((lon, lat, s))

        # Ana aktarma merkez isimleri
        for hub_city in ("İstanbul", "Ankara", "İzmir", "Antalya", "Adana", "Samsun", "Trabzon", "Diyarbakır", "Erzurum", "Van"):
            if hub_city in TURKEY_CITIES:
                la, lo, _, _ = TURKEY_CITIES[hub_city]
                ax.text(lo, la - 0.34, hub_city, fontsize=7.2, fontweight="bold", color=p["text"], alpha=0.82, ha="center", zorder=4)

        state["coords"] = plotted_coords
        ax.set_title(f"Gerçek 81 İl Canlı Operasyon Radarı — {len(state['filtered'])} Aktif Kargo (Tıklayarak İnceleyin)", color=p["text"], fontsize=10.5, fontweight="bold", pad=6)
        handles = [
            Line2D([0], [0], marker="o", color="none", markerfacecolor="#E11D48", markeredgecolor="#FFF", markersize=7, label="Gecikmiş / Başarısız"),
            Line2D([0], [0], marker="o", color="none", markerfacecolor="#0EA5E9", markeredgecolor="#FFF", markersize=7, label="Soğuk Zincir"),
            Line2D([0], [0], marker="o", color="none", markerfacecolor="#F59E0B", markeredgecolor="#FFF", markersize=7, label="Dağıtımda"),
            Line2D([0], [0], marker="o", color="none", markerfacecolor="#EA580C", markeredgecolor="#FFF", markersize=7, label="Yolda / Aktarma"),
        ]
        ax.legend(handles=handles, loc="lower left", frameon=True, facecolor=p["card"], edgecolor=p["border"], labelcolor=p["text"], fontsize=7.6, ncol=2)
        fig.tight_layout(pad=0.6)

        cv = FigureCanvasTkAgg(fig, master=map_canvas_holder)
        cv.draw()

        def _on_click(ev):
            if ev.xdata is None or ev.ydata is None or not state["coords"]:
                return
            best = min(state["coords"], key=lambda it: (it[0] - ev.xdata) ** 2 + (it[1] - ev.ydata) ** 2)
            if ((best[0] - ev.xdata) ** 2 + (best[1] - ev.ydata) ** 2) <= 1.2:
                _select_shipment(best[2], from_map=True)

        cv.mpl_connect("button_press_event", _on_click)
        cv.get_tk_widget().pack(fill="both", expand=True)

    def _select_shipment(sh: Dict[str, Any], from_map: bool = False):
        state["selected"] = sh
        rt, dl = get_delay_or_remaining_text(sh)
        veh = vehicles_map.get((sh.get("arac_plaka") or "").upper())
        veh_txt = f"{veh['plaka']} ({veh['arac_tipi']} • Doluluk %{veh['doluluk_yuzde']:.0f})" if veh else (sh.get("arac_plaka") or "-")
        det_title.configure(text=f"📦 {sh['takip_no']}  •  {sh['gonderici_il']} → {sh['alici_il']}", text_color=p["danger"] if dl else p["accent"])
        det_body.configure(
            text=(
                f"Durum: {sh['durum']}   |   Zaman: {rt}\n"
                f"Mevcut Konum: {sh['mevcut_il']} — {sh['mevcut_sube']}\n"
                f"Araç: {veh_txt}   |   Kurye: {sh['kurye_adi'] or '-'}\n"
                f"Alıcı: {sh['alici_ad']} ({sh['alici_tel']})   |   Etiket: {sh['ozel_etiketler'] or 'Standart'}\n"
                f"ETA: {format_dt_tr(sh['tahmini_teslimat'])}   |   Ücret: {format_tl(float(sh['ucret']))}"
            )
        )
        if from_map and radar_tree.exists(str(sh["id"])):
            radar_tree.selection_set(str(sh["id"]))
            radar_tree.see(str(sh["id"]))
        _draw_radar()

    def _refresh_radar(_val=None):
        mode = filter_seg.get()
        rows = []
        for s in all_active:
            if mode == "Gecikmiş" and not (is_shipment_delayed(s) or s["durum"] == "Teslim Edilemedi"):
                continue
            if mode == "Soğuk Zincir" and "Soğuk Zincir" not in (s.get("ozel_etiketler") or ""):
                continue
            if mode == "Dağıtımda" and s["durum"] != "Dağıtıma Çıktı":
                continue
            if mode == "Yolda / Aktarma" and s["durum"] not in ("Çıkış Şubesinden Yola Çıktı", "Aktarma Merkezinde", "Varış Şubesinde"):
                continue
            rows.append(s)
        state["filtered"] = rows
        for i in radar_tree.get_children():
            radar_tree.delete(i)
        for idx, s in enumerate(rows):
            rt, dl = get_delay_or_remaining_text(s)
            tag = "delayed" if dl else ("out" if s["durum"] == "Dağıtıma Çıktı" else ("even" if idx % 2 == 0 else "odd"))
            radar_tree.insert("", "end", iid=str(s["id"]), values=(s["takip_no"], s["mevcut_il"], s["durum"], s["arac_plaka"] or "-", rt), tags=(tag,))
        if rows:
            _select_shipment(rows[0])
        else:
            state["selected"] = None
            det_title.configure(text="Bu filtrede aktif kargo bulunamadı")
            det_body.configure(text="Diğer radar filtrelerini deneyebilirsiniz.")
            _draw_radar()

    def _on_tree_sel(_e):
        sel = radar_tree.selection()
        if sel:
            sh = next((x for x in state["filtered"] if str(x["id"]) == sel[0]), None)
            if sh:
                _select_shipment(sh, from_map=False)

    radar_tree.bind("<<TreeviewSelect>>", _on_tree_sel)
    radar_tree.bind("<Double-1>", lambda _e: _open_selected_tracking())
    filter_seg.configure(command=_refresh_radar)
    _refresh_radar()


# =============================================================================
# 2. GELİR–GİDER, KDV VE NET KÂR ANALİZİ SEKMESİ
# =============================================================================
def render_finance_profit_tab(parent, app: Any) -> None:
    """Kargo geliri, KDV matrahı, yakıt/kurye/tazminat giderleri ve en kârlı hatları görselleştirir."""
    p = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")
    m = compute_profitability_metrics(app.db)

    scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
    scroll.pack(fill="both", expand=True)

    # Üst Bilgilendirme
    info = ctk.CTkFrame(scroll, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["border"])
    info.pack(fill="x", padx=6, pady=(4, 8))
    ctk.CTkLabel(info, text="💹 Gelir–Gider, %KDV ve Net Kâr Marjı Analizi", font=ctk.CTkFont(family=ff, size=16, weight="bold"), text_color=p["text"]).pack(anchor="w", padx=14, pady=(10, 2))
    ctk.CTkLabel(
        info,
        text=f"Aktif Maliyet Parametreleri: KDV %{m['kdv_orani']:.0f}  •  Hat Yakıt/Bakım: {format_tl(m['km_yakit_maliyet'])}/km  •  Kurye Dağıtım: {format_tl(m['kurye_teslim_maliyet'])}/paket  (Admin → Genel Ayarlar'dan düzenlenebilir)",
        font=ctk.CTkFont(family=ff, size=11), text_color=p["text_muted"],
    ).pack(anchor="w", padx=14, pady=(0, 10))

    # 5 Finansal KPI Kartı
    kpi = ctk.CTkFrame(scroll, fg_color="transparent")
    kpi.pack(fill="x", padx=6, pady=(0, 8))
    for i in range(5):
        kpi.grid_columnconfigure(i, weight=1)
    cards = [
        ("Brüt Kargo Geliri", format_tl(m["brut_gelir"]), f"{m['gonderi_sayisi']} gönderi (KDV dahil)", "#EA580C"),
        (f"KDV Matrahı / %{m['kdv_orani']:.0f} KDV", format_tl(m["matrah_toplam"]), f"KDV: {format_tl(m['kdv_toplam'])}", "#0D9488"),
        ("Toplam Maliyet", format_tl(m["toplam_maliyet"]), f"Yakıt+Kurye+Tazminat", "#E11D48"),
        ("Tahmini Net Kâr", format_tl(m["net_kar"]), "Matrah − Operasyonel Gider", "#16A34A" if m["net_kar"] >= 0 else "#E11D48"),
        ("Net Kâr Marjı", f"%{m['kar_marji']:.1f}", "Net Kâr / KDV Hariç Gelir", "#D97706"),
    ]
    for i, (t, v, sub, col) in enumerate(cards):
        c = ctk.CTkFrame(kpi, fg_color=p["card"], corner_radius=10, border_width=1, border_color=p["border"])
        c.grid(row=0, column=i, sticky="ew", padx=4)
        ctk.CTkFrame(c, height=4, fg_color=col, corner_radius=2).pack(fill="x", padx=8, pady=(6, 4))
        ctk.CTkLabel(c, text=t, font=ctk.CTkFont(family=ff, size=11), text_color=p["text_muted"]).pack(anchor="w", padx=10)
        ctk.CTkLabel(c, text=v, font=ctk.CTkFont(family=ff, size=17, weight="bold"), text_color=col).pack(anchor="w", padx=10)
        ctk.CTkLabel(c, text=sub, font=ctk.CTkFont(family=ff, size=10), text_color=p["text_muted"]).pack(anchor="w", padx=10, pady=(0, 8))

    # 2 Matplotlib Finans Grafiği
    ch_row = ctk.CTkFrame(scroll, fg_color="transparent")
    ch_row.pack(fill="x", padx=6, pady=(0, 8))
    ch_row.grid_columnconfigure(0, weight=1); ch_row.grid_columnconfigure(1, weight=1)

    # Sol Grafik: Gelir vs Gider Kalemleri vs Net Kâr
    f_l = ctk.CTkFrame(ch_row, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["border"])
    f_l.grid(row=0, column=0, sticky="nsew", padx=4)
    fig1 = Figure(figsize=(5.3, 2.8), dpi=96, facecolor=p["card"])
    if hasattr(app, "fig_registry"):
        app.fig_registry.register("analytics", fig1)
    ax1 = fig1.add_subplot(111, facecolor=p["card"])
    lbls1 = ["Net Gelir", "Yakıt/Hat", "Kurye Dağ.", "Tazminat", "Net Kâr"]
    vals1 = [m["matrah_toplam"], m["yakit_toplam"], m["dagitim_toplam"], m["tazminat_toplam"], m["net_kar"]]
    clrs1 = ["#0D9488", "#D97706", "#EA580C", "#E11D48", "#16A34A" if m["net_kar"] >= 0 else "#E11D48"]
    bars1 = ax1.bar(lbls1, vals1, color=clrs1, width=0.55)
    for b, v in zip(bars1, vals1):
        ax1.text(b.get_x() + b.get_width() / 2, v + (max(vals1 + [10]) * 0.03), f"{v:,.0f}₺", ha="center", fontsize=7.6, fontweight="bold", color=p["text"])
    ax1.set_title("Gelir–Gider Kalemleri ve Net Kâr (₺)", fontsize=10, fontweight="bold", color=p["text"])
    ax1.tick_params(colors=p["text"], labelsize=8)
    for sp in ("top", "right"):
        ax1.spines[sp].set_visible(False)
    for sp in ("bottom", "left"):
        ax1.spines[sp].set_color(p["border"])
    ax1.grid(axis="y", linestyle="--", alpha=0.25, color=p["text_muted"])
    fig1.tight_layout()
    cv1 = FigureCanvasTkAgg(fig1, master=f_l); cv1.draw(); cv1.get_tk_widget().pack(fill="both", expand=True, padx=6, pady=6)

    # Sağ Grafik: En Kârlı 8 Hat
    f_r = ctk.CTkFrame(ch_row, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["border"])
    f_r.grid(row=0, column=1, sticky="nsew", padx=4)
    fig2 = Figure(figsize=(5.3, 2.8), dpi=96, facecolor=p["card"])
    if hasattr(app, "fig_registry"):
        app.fig_registry.register("analytics", fig2)
    ax2 = fig2.add_subplot(111, facecolor=p["card"])
    top_rt = m["routes"][:8]
    if top_rt:
        rn = [r["hat"].replace("→", "->")[:22] for r in top_rt][::-1]
        rv = [r["net_kar"] for r in top_rt][::-1]
        rc = ["#16A34A" if v >= 0 else "#E11D48" for v in rv]
        ax2.barh(rn, rv, color=rc, height=0.56)
        for i, v in enumerate(rv):
            ax2.text(v + max(10, abs(max(rv, default=100)) * 0.02), i, f"{v:,.0f}₺", va="center", fontsize=7.6, fontweight="bold", color=p["text"])
    ax2.set_title("En Kârlı Lojistik Hatları (Net Kâr ₺)", fontsize=10, fontweight="bold", color=p["text"])
    ax2.tick_params(colors=p["text"], labelsize=8)
    for sp in ("top", "right"):
        ax2.spines[sp].set_visible(False)
    for sp in ("bottom", "left"):
        ax2.spines[sp].set_color(p["border"])
    ax2.grid(axis="x", linestyle="--", alpha=0.25, color=p["text_muted"])
    fig2.tight_layout()
    cv2 = FigureCanvasTkAgg(fig2, master=f_r); cv2.draw(); cv2.get_tk_widget().pack(fill="both", expand=True, padx=6, pady=6)

    # Hat Bazlı Kârlılık Tablosu
    tbox = ctk.CTkFrame(scroll, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["border"])
    tbox.pack(fill="x", padx=6, pady=(0, 8))
    ctk.CTkLabel(tbox, text="📊 Hat Bazlı Gelir–Gider ve Kâr Marjı Dökümü", font=ctk.CTkFont(family=ff, size=13, weight="bold"), text_color=p["text"]).pack(anchor="w", padx=12, pady=(8, 4))
    tf = ctk.CTkFrame(tbox, fg_color="transparent"); tf.pack(fill="x", padx=10, pady=(0, 10))
    tv = ttk.Treeview(tf, columns=("hat", "adet", "gelir", "mal", "net", "marj"), show="headings", height=min(10, max(5, len(m["routes"]))))
    for cid, lbl, cw in [("hat", "Güzergâh (Hat)", 220), ("adet", "Adet", 70), ("gelir", "KDV Hariç Gelir", 130), ("mal", "Toplam Maliyet", 130), ("net", "Net Kâr", 130), ("marj", "Kâr Marjı %", 100)]:
        tv.heading(cid, text=lbl); tv.column(cid, width=cw, anchor="w" if cid == "hat" else "center")
    tv.tag_configure("pos", foreground="#16A34A"); tv.tag_configure("neg", foreground="#E11D48")
    for r in m["routes"]:
        tv.insert("", "end", values=(r["hat"], r["adet"], format_tl(r["gelir"]), format_tl(r["maliyet"]), format_tl(r["net_kar"]), f"%{r['marj']:.1f}"), tags=("pos" if r["net_kar"] >= 0 else "neg",))
    tv.pack(fill="x", expand=True)


# =============================================================================
# 3. ADMIN PANELİ — ÇÖP KUTUSU (SOFT DELETE / GERİ AL)
# =============================================================================
def render_trash_tab(parent, app: Any) -> None:
    """Silinen kargo, şube, araç ve kurumsal müşteri kayıtlarını güvenli biçimde geri yükler veya kalıcı siler."""
    p = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")

    top = ctk.CTkFrame(parent, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["border"])
    top.pack(fill="x", padx=8, pady=(8, 6))
    ctk.CTkLabel(top, text="🗑️ Çöp Kutusu — Silinen Kayıtları Geri Al", font=ctk.CTkFont(family=ff, size=14, weight="bold"), text_color=p["text"]).pack(side="left", padx=12, pady=10)
    type_seg = ctk.CTkSegmentedButton(top, values=["Tümü", "Kargo", "Şube", "Araç", "Kurumsal Müşteri"])
    type_seg.set("Tümü")
    type_seg.pack(side="right", padx=12, pady=8)

    tcard = ctk.CTkFrame(parent, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["border"])
    tcard.pack(fill="both", expand=True, padx=8, pady=4)
    tree = app._build_treeview(tcard, [
        ("id", "ID", 54), ("tur", "Kayıt Türü", 130), ("baslik", "Silinen Kayıt Özeti", 390),
        ("tn", "Takip No", 125), ("silen", "Silen Kullanıcı", 115), ("zaman", "Silme Zamanı", 135),
    ], height=12)

    btns = ctk.CTkFrame(parent, fg_color="transparent")
    btns.pack(fill="x", padx=8, pady=(6, 10))
    status_lbl = ctk.CTkLabel(btns, text="", font=ctk.CTkFont(family=ff, size=11, weight="bold"), text_color=p["text_muted"])
    status_lbl.pack(side="left", padx=4)

    def _refresh(_v=None):
        for i in tree.get_children():
            tree.delete(i)
        items = app.db.get_trash_items(type_seg.get())
        for idx, it in enumerate(items):
            tree.insert("", "end", iid=str(it["id"]), values=(it["id"], it["kayit_turu"], it["kayit_baslik"], it["takip_no"] or "-", it["silen_kullanici"], format_dt_tr(it["silme_zamani"])), tags=("even" if idx % 2 == 0 else "odd",))
        status_lbl.configure(text=f"Çöp kutusunda {len(items)} kayıt bekliyor.")

    def _restore():
        sel = tree.selection()
        if not sel:
            messagebox.showwarning("Seçim Gerekli", "Lütfen geri yüklenecek kaydı seçiniz.")
            return
        try:
            lbl = app.db.restore_trash_item(app.current_user, int(sel[0]))
            messagebox.showinfo("Geri Yüklendi", f"Kayıt başarıyla geri yüklendi:\n{lbl}")
            app._update_delayed_badge()
            _refresh()
        except Exception as exc:
            messagebox.showerror("Geri Yükleme Hatası", str(exc))

    def _purge():
        sel = tree.selection()
        if not sel:
            messagebox.showwarning("Seçim Gerekli", "Lütfen kalıcı olarak silinecek kaydı seçiniz.")
            return
        if not messagebox.askyesno("Kalıcı Silme Onayı", "Seçili kayıt çöp kutusundan kalıcı olarak silinecek ve geri alınamayacaktır.\n\nDevam etmek istiyor musunuz?"):
            return
        try:
            app.db.purge_trash_item(app.current_user, int(sel[0]))
            _refresh()
        except Exception as exc:
            messagebox.showerror("Hata", str(exc))

    def _empty():
        if not messagebox.askyesno("Çöp Kutusunu Boşalt", "Çöp kutusundaki TÜM kayıtlar kalıcı olarak silinecektir.\n\nOnaylıyor musunuz?"):
            return
        cnt = app.db.empty_trash(app.current_user)
        messagebox.showinfo("Boşaltıldı", f"{cnt} kayıt kalıcı olarak silindi.")
        _refresh()

    ctk.CTkButton(btns, text="🔥 Çöp Kutusunu Boşalt", width=158, height=34, fg_color="transparent", border_width=1, border_color=p["danger"], text_color=p["danger"], hover_color=p["danger_bg"], command=_empty).pack(side="right", padx=(6, 0))
    ctk.CTkButton(btns, text="🗑️ Kalıcı Sil", width=110, height=34, fg_color=p["danger"], hover_color="#B91C1C", command=_purge).pack(side="right", padx=(6, 0))
    ctk.CTkButton(btns, text="♻️ Seçili Kaydı Geri Yükle", width=185, height=34, fg_color=p["success"], hover_color="#047857", font=ctk.CTkFont(family=ff, size=12, weight="bold"), command=_restore).pack(side="right")

    type_seg.configure(command=_refresh)
    _refresh()


# =============================================================================
# 4. ŞİFRE DEĞİŞTİRME & EKRAN KİLİDİ PENCERELERİ
# =============================================================================
def open_change_password_dialog(app: Any) -> None:
    """Aktif kullanıcının kendi şifresini güvenli biçimde değiştirmesini sağlar."""
    p = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")
    win = ctk.CTkToplevel(app)
    win.title("Şifre Değiştir")
    win.geometry("410x330")
    win.configure(fg_color=p["bg"])
    win.transient(app)
    win.grab_set()

    card = ctk.CTkFrame(win, fg_color=p["card"], corner_radius=12, border_width=1, border_color=p["border"])
    card.pack(fill="both", expand=True, padx=16, pady=16)
    ctk.CTkLabel(card, text="🔑 Hesap Şifresi Değiştir", font=ctk.CTkFont(family=ff, size=16, weight="bold"), text_color=p["text"]).pack(anchor="w", padx=16, pady=(14, 2))
    ctk.CTkLabel(card, text=f"Kullanıcı: {app.current_user['ad_soyad']} ({app.current_user['kullanici_adi']})", font=ctk.CTkFont(family=ff, size=11), text_color=p["text_muted"]).pack(anchor="w", padx=16, pady=(0, 10))

    e_cur = ctk.CTkEntry(card, show="•", height=34, placeholder_text="Mevcut şifreniz")
    e_new = ctk.CTkEntry(card, show="•", height=34, placeholder_text="Yeni şifre (en az 4 karakter)")
    e_rep = ctk.CTkEntry(card, show="•", height=34, placeholder_text="Yeni şifre (tekrar)")
    for w in (e_cur, e_new, e_rep):
        w.pack(fill="x", padx=16, pady=6)

    def _save():
        if e_new.get().strip() != e_rep.get().strip():
            messagebox.showwarning("Uyarı", "Yeni şifre ve tekrar alanı eşleşmiyor.", parent=win)
            return
        try:
            app.db.change_own_password(app.current_user, e_cur.get(), e_new.get())
            messagebox.showinfo("Başarılı", "Şifreniz PBKDF2-SHA256 ile güvenli olarak güncellendi!", parent=win)
            win.destroy()
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Şifre Hatası", str(exc), parent=win)

    row = ctk.CTkFrame(card, fg_color="transparent")
    row.pack(fill="x", padx=16, pady=(12, 10))
    ctk.CTkButton(row, text="Kaydet", height=36, fg_color=p["accent"], hover_color=p["accent_hover"], command=_save).pack(side="left", fill="x", expand=True, padx=(0, 6))
    ctk.CTkButton(row, text="İptal", width=90, height=36, fg_color="#64748B", hover_color="#475569", command=win.destroy).pack(side="right")


def open_lock_screen_dialog(app: Any) -> None:
    """Aktif oturumu kapatmadan ekranı şifreli kilit altına alır."""
    if not app.current_user:
        return
    app.db.log_audit(app.current_user, "Ekran Kilitlendi", f"{app.current_user['kullanici_adi']} ekranı güvenlik kilidine aldı.")
    p = app.palette()
    ff = getattr(app, "ui_font", "Bahnschrift")
    win = ctk.CTkToplevel(app)
    win.title("🔒 Karagöz Express — Ekran Kilitli")
    win.geometry("420x310")
    win.configure(fg_color=p["bg"])
    win.transient(app)
    win.grab_set()
    win.protocol("WM_DELETE_WINDOW", lambda: None)  # Şifresiz kapatmayı engelle

    card = ctk.CTkFrame(win, fg_color=p["card"], corner_radius=14, border_width=2, border_color=p["accent"])
    card.pack(fill="both", expand=True, padx=16, pady=16)
    ctk.CTkLabel(card, text="🔒  OTURUM KİLİTLENDİ", font=ctk.CTkFont(family=ff, size=18, weight="bold"), text_color=p["accent"]).pack(pady=(22, 4))
    ctk.CTkLabel(card, text=f"{app.current_user['ad_soyad']}  ({app.current_user['rol']})", font=ctk.CTkFont(family=ff, size=13, weight="bold"), text_color=p["text"]).pack(pady=(0, 4))
    ctk.CTkLabel(card, text="Devam etmek için şifrenizi giriniz:", font=ctk.CTkFont(family=ff, size=11), text_color=p["text_muted"]).pack(pady=(0, 10))

    pw_ent = ctk.CTkEntry(card, show="•", height=36, width=260, placeholder_text="Şifreniz")
    pw_ent.pack(pady=4)
    pw_ent.focus_set()
    err_lbl = ctk.CTkLabel(card, text="", font=ctk.CTkFont(family=ff, size=11, weight="bold"), text_color=p["danger"])
    err_lbl.pack(pady=(2, 6))

    def _unlock(_e=None):
        u, err = app.db.authenticate_user(app.current_user["kullanici_adi"], pw_ent.get())
        if not u:
            err_lbl.configure(text=err)
            pw_ent.delete(0, "end")
            return
        win.destroy()

    def _force_logout():
        win.destroy()
        app._logout()

    pw_ent.bind("<Return>", _unlock)
    br = ctk.CTkFrame(card, fg_color="transparent")
    br.pack(fill="x", padx=28, pady=(6, 12))
    ctk.CTkButton(br, text="🔓 Kilidi Aç", height=36, fg_color=p["success"], hover_color="#047857", command=_unlock).pack(side="left", fill="x", expand=True, padx=(0, 6))
    ctk.CTkButton(br, text="🚪 Çıkış Yap", width=105, height=36, fg_color=p["danger"], hover_color="#B91C1C", command=_force_logout).pack(side="right")
