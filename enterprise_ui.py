#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
enterprise_ui.py - Kurumsal Lojistik Arayüz Modülleri (CustomTkinter):
- Sefer ve Manifesto Yönetimi
- Kurumsal Müşteri Carisi
- Kapıda Ödeme (COD) Mutabakatı
- Hasar, İade ve Tazminat Yönetimi
"""

import os
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import filedialog, messagebox
from typing import Any, Dict, List, Optional

import customtkinter as ctk
from PIL import Image

from database import (
    ROLE_ADMIN,
    ROLE_COURIER,
    ROLE_STAFF,
    TURKEY_SORTED_CITIES,
    format_dt_tr,
    format_tl,
    parse_dt_tr,
    parse_positive_float,
    tr_lower,
)
from enterprise import (
    CLAIM_STATUSES,
    CLAIM_TYPES,
    COD_METHODS,
    COD_STAGES,
    CORP_PAYMENT_METHODS,
    VOYAGE_STATUSES,
)
from reports import open_file_os


# =============================================================================
# 1. SEFER VE MANİFESTO YÖNETİMİ
# =============================================================================

def render_voyages_view(app: Any, pal: Dict[str, str]) -> None:
    is_admin = app.current_user["rol"] == ROLE_ADMIN
    tabs = ctk.CTkTabview(app.content_area, fg_color=pal["bg"], corner_radius=12)
    tabs.pack(fill="both", expand=True, padx=18, pady=10)
    t_list = tabs.add("🚛  Aktif Seferler & Toplu Durum Güncelleme")
    t_new = tabs.add("➕  Yeni Sefer Oluştur & Paket Yükle")

    # --- SEKME 1: SEFERLER, MANİFESTO İÇERİĞİ VE TOPLU GÜNCELLEME ---
    top_card = app._card(t_list, radius=12)
    top_card.pack(fill="both", expand=True, pady=(4, 8))
    voy_tree = app._build_treeview(top_card, [
        ("no", "Sefer No", 120), ("durum", "Sefer Durumu", 135), ("plaka", "Araç Plakası", 110),
        ("surucu", "Şoför / Kurye", 135), ("hat", "Hat (Çıkış → Hedef)", 165),
        ("paket", "Paket", 65), ("kg", "Toplam Kg", 90), ("desi", "Toplam Desi", 90),
        ("cod", "Toplam COD", 110), ("kalkis", "Kalkış", 125), ("varis", "Son Varış", 125),
    ], height=7)

    mid = ctk.CTkFrame(t_list, fg_color="transparent")
    mid.pack(fill="both", expand=True)
    mid.columnconfigure(0, weight=12, uniform="vm")
    mid.columnconfigure(1, weight=10, uniform="vm")

    # Sol: Araçtaki Paketler & Manifesto PDF
    left_c = app._card(mid, radius=12)
    left_c.grid(row=0, column=0, padx=(0, 6), sticky="nsew")
    lh = ctk.CTkFrame(left_c, fg_color="transparent")
    lh.pack(fill="x", padx=12, pady=(8, 4))
    sel_voy_lbl = ctk.CTkLabel(lh, text="Manifesto Paketleri — Sefer seçiniz", font=ctk.CTkFont(size=13, weight="bold"), text_color=pal["accent"])
    sel_voy_lbl.pack(side="left")
    ctk.CTkButton(lh, text="📄 PDF Sefer Manifestosu", width=165, height=28, fg_color="#B45309", hover_color="#92400E",
                  font=ctk.CTkFont(size=11, weight="bold"), command=lambda: _export_manifest_pdf()).pack(side="right")

    pkg_wrap = ctk.CTkFrame(left_c, fg_color="transparent")
    pkg_wrap.pack(fill="both", expand=True, padx=4, pady=(0, 4))
    pkg_tree = app._build_treeview(pkg_wrap, [
        ("tn", "Takip No", 125), ("alici", "Alıcı", 135), ("varis", "Varış İl", 95),
        ("kg", "Kg / Desi", 85), ("durum", "Mevcut Durum", 135),
    ], height=6)

    add_row = ctk.CTkFrame(left_c, fg_color="transparent")
    add_row.pack(fill="x", padx=10, pady=(2, 8))
    add_combo = ctk.CTkComboBox(add_row, values=["Sefer seçiniz"], width=270, height=30)
    add_combo.pack(side="left", fill="x", expand=True, padx=(0, 6))
    ctk.CTkButton(add_row, text="➕ Ekle", width=72, height=30, fg_color=pal["success"], hover_color="#15803D",
                  command=lambda: _add_one_pkg()).pack(side="left", padx=(0, 4))
    ctk.CTkButton(add_row, text="➖ Çıkar", width=74, height=30, fg_color=pal["card_alt"], text_color=pal["text"],
                  border_width=1, border_color=pal["border"], command=lambda: _remove_one_pkg()).pack(side="left")

    # Sağ: Tek Tıkla Toplu Sefer & Kargo Güncelleme
    right_c = app._card(mid, radius=12)
    right_c.grid(row=0, column=1, padx=(6, 0), sticky="nsew")
    rh = ctk.CTkFrame(right_c, fg_color="transparent")
    rh.pack(fill="x", padx=14, pady=(10, 6))
    ctk.CTkLabel(rh, text="⚡  Tek Tıkla Toplu Sefer & Paket Güncelleme", font=ctk.CTkFont(size=13, weight="bold"), text_color=pal["accent"]).pack(side="left")
    if is_admin:
        ctk.CTkButton(rh, text="🗑️ Seferi Sil", width=92, height=26, fg_color="transparent", border_width=1,
                      border_color=pal["danger"], text_color=pal["danger"], command=lambda: _del_voy()).pack(side="right")

    rf = ctk.CTkFrame(right_c, fg_color="transparent")
    rf.pack(fill="x", padx=14, pady=4)
    rf.columnconfigure(0, weight=1); rf.columnconfigure(1, weight=1)
    ctk.CTkLabel(rf, text="Yeni Sefer Durumu *", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=0, sticky="w", padx=3)
    ctk.CTkLabel(rf, text="Güncel Konum İli *", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=1, sticky="w", padx=3)
    v_stat = ctk.CTkComboBox(rf, values=VOYAGE_STATUSES)
    v_stat.set("Yola Çıktı")
    v_city = ctk.CTkComboBox(rf, values=TURKEY_SORTED_CITIES)
    v_city.set("Ankara")
    v_stat.grid(row=1, column=0, sticky="ew", padx=3, pady=(2, 8))
    v_city.grid(row=1, column=1, sticky="ew", padx=3, pady=(2, 8))

    ctk.CTkLabel(rf, text="Bulunduğu Şube / Aktarma Merkezi *", font=ctk.CTkFont(size=11, weight="bold")).grid(row=2, column=0, sticky="w", padx=3)
    ctk.CTkLabel(rf, text="İşlem Tarih-Saati *", font=ctk.CTkFont(size=11, weight="bold")).grid(row=2, column=1, sticky="w", padx=3)
    br_names = app._get_branch_names()
    v_branch = ctk.CTkComboBox(rf, values=br_names)
    v_branch.set(br_names[0])
    v_branch.grid(row=3, column=0, sticky="ew", padx=3, pady=(2, 8))

    tw = ctk.CTkFrame(rf, fg_color="transparent")
    tw.grid(row=3, column=1, sticky="ew", padx=3, pady=(2, 8))
    v_time = ctk.CTkEntry(tw)
    v_time.insert(0, datetime.now().strftime("%d.%m.%Y %H:%M"))
    v_time.pack(side="left", fill="x", expand=True, padx=(0, 4))
    ctk.CTkButton(tw, text="Şimdi", width=50, height=28, command=lambda: app._set_now(v_time)).pack(side="right")

    ctk.CTkLabel(rf, text="Toplu Hareket Notu", font=ctk.CTkFont(size=11, weight="bold")).grid(row=4, column=0, columnspan=2, sticky="w", padx=3)
    v_note = ctk.CTkEntry(rf, placeholder_text="Örn. Hat aracı aktarma peronuna yanaştı, tüm koliler okutuldu")
    v_note.grid(row=5, column=0, columnspan=2, sticky="ew", padx=3, pady=(2, 10))

    qbtns = ctk.CTkFrame(right_c, fg_color="transparent")
    qbtns.pack(fill="x", padx=14, pady=(0, 10))
    qbtns.columnconfigure(0, weight=1); qbtns.columnconfigure(1, weight=1)
    ctk.CTkButton(qbtns, text="🚀 Yola Çıktı (Toplu)", height=34, fg_color=pal["accent"], hover_color=pal["accent_hover"],
                  font=ctk.CTkFont(size=12, weight="bold"), command=lambda: _apply_bulk("Yola Çıktı")).grid(row=0, column=0, sticky="ew", padx=(0, 4), pady=(0, 6))
    ctk.CTkButton(qbtns, text="🏭 Aktarmaya Ulaştı (Toplu)", height=34, fg_color="#0F766E", hover_color="#115E59",
                  font=ctk.CTkFont(size=12, weight="bold"), command=lambda: _apply_bulk("Aktarma Merkezinde")).grid(row=0, column=1, sticky="ew", padx=(4, 0), pady=(0, 6))
    ctk.CTkButton(qbtns, text="💾 Seçili Durumu Araçtaki Tüm Kargolara Uygula", height=36, fg_color=pal["success"], hover_color="#15803D",
                  font=ctk.CTkFont(size=12, weight="bold"), command=lambda: _apply_bulk(None)).grid(row=1, column=0, columnspan=2, sticky="ew")

    state: Dict[str, Any] = {"sefer_id": None, "avail_map": {}}

    def _refresh_voyages() -> None:
        for i in voy_tree.get_children():
            voy_tree.delete(i)
        voys = app.ent.get_all_voyages()
        for idx, v in enumerate(voys):
            tag = "delivered" if v["durum"] == "Tamamlandı" else ("out" if v["durum"] in ("Yola Çıktı", "Aktarma Merkezinde") else ("even" if idx % 2 == 0 else "odd"))
            voy_tree.insert("", "end", iid=str(v["id"]), values=(
                v["sefer_no"], v["durum"], v["arac_plaka"], v["surucu_kurye"] or "-",
                f"{v['cikis_il']} → {v['hedef_il']}", v["kargo_sayisi"], f"{v['toplam_kg']:.1f}",
                f"{v['toplam_desi']:.1f}", format_tl(v["toplam_cod"]),
                format_dt_tr(v["kalkis_zamani"]), format_dt_tr(v["varis_zamani"]),
            ), tags=(tag,))
        if voys:
            pick = str(state["sefer_id"]) if any(v["id"] == state["sefer_id"] for v in voys) else str(voys[0]["id"])
            voy_tree.selection_set(pick)
            _load_voyage_detail(int(pick))
        else:
            state["sefer_id"] = None
            for i in pkg_tree.get_children():
                pkg_tree.delete(i)
            sel_voy_lbl.configure(text="Henüz kayıtlı sefer bulunmuyor — 'Yeni Sefer Oluştur' sekmesini kullanın")

    def _load_voyage_detail(sid: int) -> None:
        state["sefer_id"] = sid
        voy = app.ent.get_voyage_by_id(sid)
        if not voy:
            return
        pkgs = app.ent.get_voyage_shipments(sid)
        tot_kg = sum(float(p["agirlik"]) for p in pkgs)
        sel_voy_lbl.configure(text=f"{voy['sefer_no']} ({voy['arac_plaka']}) • {len(pkgs)} paket • {tot_kg:.1f} kg")
        for i in pkg_tree.get_children():
            pkg_tree.delete(i)
        for idx, p in enumerate(pkgs):
            pkg_tree.insert("", "end", iid=str(p["id"]), values=(
                p["takip_no"], p["alici_ad"], f"{p['alici_il']}/{p['alici_ilce']}",
                f"{p['agirlik']}/{p['desi']}", p["durum"],
            ), tags=("even" if idx % 2 == 0 else "odd",))
        avail = app.ent.get_available_shipments_for_voyage(sid)
        state["avail_map"] = {f"{a['takip_no']} ({a['gonderici_il']}→{a['alici_il']}, {a['agirlik']}kg)": a["id"] for a in avail}
        opts = list(state["avail_map"].keys()) or ["Eklenebilir aktif kargo yok"]
        add_combo.configure(values=opts)
        add_combo.set(opts[0])
        v_city.set(voy["hedef_il"])
        if voy["hedef_sube"] in br_names:
            v_branch.set(voy["hedef_sube"])

    def _on_voy_sel(_e: Any) -> None:
        sel = voy_tree.selection()
        if sel:
            _load_voyage_detail(int(sel[0]))

    voy_tree.bind("<<TreeviewSelect>>", _on_voy_sel)

    def _add_one_pkg() -> None:
        if not state["sefer_id"]:
            return
        kid = state["avail_map"].get(add_combo.get())
        if not kid:
            messagebox.showwarning("Uyarı", "Eklenecek geçerli bir kargo bulunamadı.")
            return
        try:
            app.ent.add_shipments_to_voyage(app.current_user, state["sefer_id"], [kid])
            _refresh_voyages()
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Kapasite / Yetki Uyarısı", str(exc))

    def _remove_one_pkg() -> None:
        sel = pkg_tree.selection()
        if not state["sefer_id"] or not sel:
            messagebox.showwarning("Seçim Gerekli", "Çıkarmak için listeden bir paket seçiniz.")
            return
        try:
            app.ent.remove_shipment_from_voyage(app.current_user, state["sefer_id"], int(sel[0]))
            _refresh_voyages()
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Uyarı", str(exc))

    def _apply_bulk(override_status: Optional[str]) -> None:
        if not state["sefer_id"]:
            messagebox.showwarning("Seçim Gerekli", "Lütfen önce bir sefer seçiniz.")
            return
        st_val = override_status or v_stat.get()
        try:
            ev_iso = parse_dt_tr(v_time.get(), "İşlem Tarih-Saati")
            cnt = app.ent.bulk_update_voyage_status(app.current_user, state["sefer_id"], st_val, v_city.get(), v_branch.get(), ev_iso, v_note.get())
            v_note.delete(0, "end")
            app._update_delayed_badge()
            _refresh_voyages()
            messagebox.showinfo("Toplu Güncelleme Tamamlandı", f"Sefer '{st_val}' durumuna alındı.\nAraçtaki {cnt} kargonun durumu, konumu, hareket geçmişi ve müşteri bildirimleri toplu güncellendi!")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Doğrulama / Yetki Uyarısı", str(exc))

    def _export_manifest_pdf() -> None:
        if not state["sefer_id"]:
            messagebox.showwarning("Uyarı", "Manifesto için önce bir sefer seçiniz.")
            return
        voy = app.ent.get_voyage_by_id(state["sefer_id"])
        path = filedialog.asksaveasfilename(title="PDF Sefer Manifestosu Kaydet", defaultextension=".pdf",
                                            initialfile=f"Sefer_Manifestosu_{voy['sefer_no']}.pdf", filetypes=[("PDF", "*.pdf")])
        if not path:
            return
        try:
            app.ent.generate_manifest_pdf(state["sefer_id"], path)
            app.db.log_audit(app.current_user, "PDF Sefer Manifestosu", f"{voy['sefer_no']} manifestosu oluşturuldu: {os.path.basename(path)}")
            if messagebox.askyesno("PDF Manifesto Hazır", f"Şoför teslim manifestosu kaydedildi:\n{path}\n\nŞimdi açmak ister misiniz?"):
                open_file_os(path)
        except Exception as exc:
            messagebox.showerror("PDF Hatası", str(exc))

    def _del_voy() -> None:
        if not state["sefer_id"]:
            return
        if messagebox.askyesno("Sefer Silme Onayı", "Seçili sefer kaydı silinsin mi? (Kargoların kendisi silinmez)"):
            try:
                app.ent.delete_voyage(app.current_user, state["sefer_id"])
                state["sefer_id"] = None
                _refresh_voyages()
            except (ValueError, PermissionError) as exc:
                messagebox.showwarning("Uyarı", str(exc))

    # --- SEKME 2: YENİ SEFER OLUŞTUR & TOPLU PAKET SEÇİMİ ---
    nw = ctk.CTkFrame(t_new, fg_color="transparent")
    nw.pack(fill="both", expand=True, pady=4)
    nw.columnconfigure(0, weight=9, uniform="nv")
    nw.columnconfigure(1, weight=12, uniform="nv")

    nf = app._card(nw, radius=12)
    nf.grid(row=0, column=0, padx=(0, 8), sticky="nsew")
    ctk.CTkLabel(nf, text="🚛  Sefer ve Araç Bilgileri", font=ctk.CTkFont(size=14, weight="bold"), text_color=pal["accent"], anchor="w").pack(fill="x", padx=16, pady=(14, 8))

    veh_opts = app._get_vehicle_dropdown_options()
    cour_opts = app._get_courier_names()
    ctk.CTkLabel(nf, text="Atanacak Araç (Kapasite & Bakım Kontrollü) *", font=ctk.CTkFont(size=11, weight="bold"), anchor="w").pack(fill="x", padx=16)
    nv_plate = ctk.CTkComboBox(nf, values=veh_opts)
    nv_plate.set(veh_opts[0]); nv_plate.pack(fill="x", padx=16, pady=(2, 8))

    ctk.CTkLabel(nf, text="Şoför / Sorumlu Kurye *", font=ctk.CTkFont(size=11, weight="bold"), anchor="w").pack(fill="x", padx=16)
    nv_driver = ctk.CTkComboBox(nf, values=cour_opts)
    nv_driver.set(cour_opts[0]); nv_driver.pack(fill="x", padx=16, pady=(2, 8))

    g_il_row = ctk.CTkFrame(nf, fg_color="transparent")
    g_il_row.pack(fill="x", padx=16, pady=(0, 8))
    g_il_row.columnconfigure(0, weight=1); g_il_row.columnconfigure(1, weight=1)
    ctk.CTkLabel(g_il_row, text="Çıkış İli *", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=0, sticky="w", padx=(0, 4))
    ctk.CTkLabel(g_il_row, text="Hedef İli *", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=1, sticky="w", padx=(4, 0))
    nv_oil = ctk.CTkComboBox(g_il_row, values=TURKEY_SORTED_CITIES); nv_oil.set("İstanbul")
    nv_dil = ctk.CTkComboBox(g_il_row, values=TURKEY_SORTED_CITIES); nv_dil.set("Ankara")
    nv_oil.grid(row=1, column=0, sticky="ew", padx=(0, 4), pady=(2, 0))
    nv_dil.grid(row=1, column=1, sticky="ew", padx=(4, 0), pady=(2, 0))

    ctk.CTkLabel(nf, text="Çıkış Şubesi / Aktarma Merkezi *", font=ctk.CTkFont(size=11, weight="bold"), anchor="w").pack(fill="x", padx=16)
    nv_osube = ctk.CTkComboBox(nf, values=br_names); nv_osube.set(br_names[0]); nv_osube.pack(fill="x", padx=16, pady=(2, 8))
    ctk.CTkLabel(nf, text="Hedef Şube / Aktarma Merkezi *", font=ctk.CTkFont(size=11, weight="bold"), anchor="w").pack(fill="x", padx=16)
    nv_dsube = ctk.CTkComboBox(nf, values=br_names); nv_dsube.set(br_names[min(1, len(br_names) - 1)]); nv_dsube.pack(fill="x", padx=16, pady=(2, 8))

    nv_dep = app._field(nf, "Planlanan Kalkış (GG.AA.YYYY SS:DD) *")
    nv_dep.insert(0, (datetime.now() + timedelta(hours=1)).strftime("%d.%m.%Y %H:%M"))
    nv_note = app._field(nf, "Sefer Notu", "Örn. Gece ana hat ekspres seferi")

    # Sağ: Paket Seçim Listesi
    pk_card = app._card(nw, radius=12)
    pk_card.grid(row=0, column=1, padx=(8, 0), sticky="nsew")
    pkh = ctk.CTkFrame(pk_card, fg_color="transparent")
    pkh.pack(fill="x", padx=14, pady=(12, 6))
    ctk.CTkLabel(pkh, text="📦  Araca Yüklenecek Kargoları Seçiniz", font=ctk.CTkFont(size=14, weight="bold")).pack(side="left")
    sel_sum_lbl = ctk.CTkLabel(pkh, text="Seçili: 0 paket • 0.0 kg", font=ctk.CTkFont(size=12, weight="bold"), text_color=pal["accent"])
    sel_sum_lbl.pack(side="right")

    chk_scroll = ctk.CTkScrollableFrame(pk_card, fg_color=pal["card_alt"], corner_radius=10)
    chk_scroll.pack(fill="both", expand=True, padx=14, pady=(0, 10))
    chk_vars: List[Any] = []

    def _update_sel_sum() -> None:
        sel_p = [sh for var, sh in chk_vars if var.get()]
        sel_sum_lbl.configure(text=f"Seçili: {len(sel_p)} paket • {sum(float(x['agirlik']) for x in sel_p):.1f} kg / {sum(float(x['desi']) for x in sel_p):.1f} desi")

    for sh in app.ent.get_available_shipments_for_voyage():
        var = tk.BooleanVar(value=False)
        chk_vars.append((var, sh))
        txt = f"{sh['takip_no']}  |  {sh['gonderici_il']} → {sh['alici_il']}  |  {sh['agirlik']} kg / {sh['desi']} desi  |  {sh['durum']}"
        ctk.CTkCheckBox(chk_scroll, text=txt, variable=var, command=_update_sel_sum, font=ctk.CTkFont(size=11)).pack(anchor="w", padx=8, pady=4)

    def _create_new_voy() -> None:
        ids = [sh["id"] for var, sh in chk_vars if var.get()]
        try:
            dep_iso = parse_dt_tr(nv_dep.get(), "Planlanan Kalkış")
            plate = app._extract_plate(nv_plate.get())
            sid, sno = app.ent.create_voyage(app.current_user, plate, nv_driver.get(), nv_oil.get(), nv_osube.get(), nv_dil.get(), nv_dsube.get(), dep_iso, ids, nv_note.get())
            messagebox.showinfo("Sefer Oluşturuldu", f"{sno} numaralı sefer oluşturuldu ve {len(ids)} paket {plate} aracına yüklendi!")
            app.navigate("voyages")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Sefer / Kapasite Uyarısı", str(exc))

    ctk.CTkButton(pk_card, text="✅  Seferi Oluştur & Seçili Kargoları Araca Yükle", height=40, fg_color=pal["success"], hover_color="#15803D",
                  font=ctk.CTkFont(size=13, weight="bold"), command=_create_new_voy).pack(fill="x", padx=14, pady=(0, 14))

    _refresh_voyages()


# =============================================================================
# 2. KURUMSAL MÜŞTERİ CARİSİ
# =============================================================================

def render_corporate_view(app: Any, pal: Dict[str, str]) -> None:
    is_admin = app.current_user["rol"] == ROLE_ADMIN
    wrap = ctk.CTkFrame(app.content_area, fg_color="transparent")
    wrap.pack(fill="both", expand=True, padx=18, pady=10)

    custs_all = app.ent.get_all_corporate_customers()
    kpi = ctk.CTkFrame(wrap, fg_color="transparent")
    kpi.pack(fill="x", pady=(0, 8))
    for i in range(4):
        kpi.columnconfigure(i, weight=1, uniform="crk")
    for idx, (t, v, clr) in enumerate([
        ("Kurumsal Müşteri", str(len(custs_all)), "#EA580C"),
        ("Bu Ay Kurumsal Gönderi", f"{sum(c['aylik_gonderi_sayisi'] for c in custs_all)} adet", "#0D9488"),
        ("Toplam Alacak Bakiyesi", format_tl(sum(c["bakiye"] for c in custs_all)), "#E11D48"),
        ("Toplam Yapılan Tahsilat", format_tl(sum(c["toplam_tahsilat"] for c in custs_all)), "#16A34A"),
    ]):
        c = app._card(kpi)
        c.grid(row=0, column=idx, padx=5, sticky="nsew")
        ctk.CTkFrame(c, height=3, fg_color=clr, corner_radius=3).pack(fill="x", padx=12, pady=(8, 4))
        ctk.CTkLabel(c, text=t, font=ctk.CTkFont(size=11, weight="bold"), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=14)
        ctk.CTkLabel(c, text=v, font=ctk.CTkFont(size=19, weight="bold"), text_color=clr if idx == 2 else pal["text"], anchor="w").pack(fill="x", padx=14, pady=(2, 8))

    tabs = ctk.CTkTabview(wrap, fg_color=pal["bg"], corner_radius=12)
    tabs.pack(fill="both", expand=True)
    t_main = tabs.add("🏢  Cari Hesaplar, Tahsilat & Ekstre")
    t_edit = tabs.add("➕  Kurumsal Müşteri Ekle / Düzenle")

    # --- SEKME 1: CARİ LİSTESİ + HAREKETLER + TAHSİLAT ---
    fbar = app._card(t_main, radius=10)
    fbar.pack(fill="x", pady=(2, 6))
    c_search = ctk.CTkEntry(fbar, width=280, height=32, placeholder_text="Firma adı, yetkili, VKN veya il ara...")
    c_search.pack(side="left", padx=12, pady=8)
    c_cnt_lbl = ctk.CTkLabel(fbar, text="", font=ctk.CTkFont(size=12, weight="bold"), text_color=pal["text_muted"])
    c_cnt_lbl.pack(side="right", padx=14)

    tc = app._card(t_main, radius=10)
    tc.pack(fill="both", expand=True, pady=(0, 8))
    c_tree = app._build_treeview(tc, [
        ("firma", "Firma Adı", 200), ("yetkili", "Yetkili", 130), ("il", "İl", 90),
        ("ind", "İndirim %", 78), ("ay", "Bu Ay Adet", 85), ("ayt", "Bu Ay Tutar", 110),
        ("borc", "Toplam Borç", 110), ("tah", "Tahsilat", 110), ("bak", "Borç Bakiyesi", 120), ("dur", "Durum", 70),
    ], height=6)

    bot = ctk.CTkFrame(t_main, fg_color="transparent")
    bot.pack(fill="both", expand=True)
    bot.columnconfigure(0, weight=13, uniform="cb")
    bot.columnconfigure(1, weight=8, uniform="cb")

    lc = app._card(bot, radius=10)
    lc.grid(row=0, column=0, padx=(0, 6), sticky="nsew")
    lh = ctk.CTkFrame(lc, fg_color="transparent")
    lh.pack(fill="x", padx=12, pady=(8, 4))
    led_lbl = ctk.CTkLabel(lh, text="Cari Hareketler — Müşteri seçiniz", font=ctk.CTkFont(size=12, weight="bold"), text_color=pal["accent"])
    led_lbl.pack(side="left")
    ctk.CTkButton(lh, text="📄 PDF Hesap Ekstresi", width=155, height=28, fg_color="#B45309", hover_color="#92400E",
                  font=ctk.CTkFont(size=11, weight="bold"), command=lambda: _pdf_statement()).pack(side="right")

    ltw = ctk.CTkFrame(lc, fg_color="transparent")
    ltw.pack(fill="both", expand=True, padx=4, pady=(0, 4))
    led_tree = app._build_treeview(ltw, [
        ("zaman", "Tarih-Saat", 125), ("tur", "İşlem Türü", 105), ("tn", "Takip No", 120),
        ("yon", "Yöntem", 95), ("tutar", "Tutar", 105), ("acik", "Açıklama", 210),
    ], height=6)

    pc = app._card(bot, radius=10)
    pc.grid(row=0, column=1, padx=(6, 0), sticky="nsew")
    ctk.CTkLabel(pc, text="💳  Tahsilat Girişi (Ödeme Al)", font=ctk.CTkFont(size=13, weight="bold"), text_color=pal["success"], anchor="w").pack(fill="x", padx=14, pady=(10, 6))
    pay_amt = app._field(pc, "Tahsilat Tutarı (₺) *", "Örn. 2500.00")
    ctk.CTkLabel(pc, text="Ödeme Yöntemi *", font=ctk.CTkFont(size=11, weight="bold"), anchor="w").pack(fill="x", padx=16)
    pay_mth = ctk.CTkComboBox(pc, values=CORP_PAYMENT_METHODS); pay_mth.set(CORP_PAYMENT_METHODS[0])
    pay_mth.pack(fill="x", padx=16, pady=(2, 8))
    pay_note = app._field(pc, "Dekont / Makbuz Açıklaması", "Örn. Garanti EFT Dekont #4412")
    ctk.CTkButton(pc, text="💰  Tahsilatı Kaydet & Bakiyeden Düş", height=36, fg_color=pal["success"], hover_color="#15803D",
                  font=ctk.CTkFont(size=12, weight="bold"), command=lambda: _save_payment()).pack(fill="x", padx=16, pady=(2, 6))
    ctk.CTkButton(pc, text="✏️  Seçili Müşteriyi Formda Düzenle", height=30, fg_color=pal["card_alt"], text_color=pal["text"],
                  border_width=1, border_color=pal["border"], command=lambda: _load_to_edit_tab()).pack(fill="x", padx=16, pady=(0, 10))

    # --- SEKME 2: MÜŞTERİ EKLE / DÜZENLE ---
    ec = app._card(t_edit, radius=12)
    ec.pack(fill="x", padx=4, pady=6)
    etop = ctk.CTkFrame(ec, fg_color="transparent")
    etop.pack(fill="x", padx=16, pady=(12, 6))
    e_lbl = ctk.CTkLabel(etop, text="Yeni Kurumsal Müşteri Ekle", font=ctk.CTkFont(size=14, weight="bold"), text_color=pal["accent"])
    e_lbl.pack(side="left")
    if is_admin:
        ctk.CTkButton(etop, text="🗑️ Müşteriyi Sil", width=115, height=28, fg_color="transparent", border_width=1,
                      border_color=pal["danger"], text_color=pal["danger"], command=lambda: _del_corp()).pack(side="right", padx=(6, 0))
    ctk.CTkButton(etop, text="➕ Yeni Kayıt Modu", width=135, height=28, fg_color=pal["card_alt"], text_color=pal["text"],
                  border_width=1, border_color=pal["border"], command=lambda: _clear_corp_form()).pack(side="right")

    eg = ctk.CTkFrame(ec, fg_color="transparent")
    eg.pack(fill="x", padx=16, pady=(2, 14))
    for i in range(4):
        eg.columnconfigure(i, weight=1, uniform="cef")
    for col, txt in enumerate(["Firma Adı *", "Vergi No (VKN)", "Yetkili Ad Soyad *", "Telefon *"]):
        ctk.CTkLabel(eg, text=txt, font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=col, sticky="w", padx=4)
    ef_ad, ef_vkn, ef_yet, ef_tel = ctk.CTkEntry(eg), ctk.CTkEntry(eg), ctk.CTkEntry(eg), ctk.CTkEntry(eg)
    for col, w in enumerate((ef_ad, ef_vkn, ef_yet, ef_tel)):
        w.grid(row=1, column=col, sticky="ew", padx=4, pady=(2, 8))

    for col, txt in enumerate(["E-posta", "İl *", "İlçe", "Özel İndirim Oranı (%) *"]):
        ctk.CTkLabel(eg, text=txt, font=ctk.CTkFont(size=11, weight="bold")).grid(row=2, column=col, sticky="w", padx=4)
    ef_mail = ctk.CTkEntry(eg)
    ef_il = ctk.CTkComboBox(eg, values=TURKEY_SORTED_CITIES); ef_il.set("İstanbul")
    ef_ilce = ctk.CTkEntry(eg)
    ef_disc = ctk.CTkEntry(eg); ef_disc.insert(0, "15")
    for col, w in enumerate((ef_mail, ef_il, ef_ilce, ef_disc)):
        w.grid(row=3, column=col, sticky="ew", padx=4, pady=(2, 8))

    for col, txt in enumerate(["Açık Adres *", "Kredi Limiti (₺)", "Notlar", "Durum & Kaydet"]):
        ctk.CTkLabel(eg, text=txt, font=ctk.CTkFont(size=11, weight="bold")).grid(row=4, column=col, sticky="w", padx=4)
    ef_adr = ctk.CTkEntry(eg)
    ef_lim = ctk.CTkEntry(eg); ef_lim.insert(0, "100000")
    ef_not = ctk.CTkEntry(eg)
    ef_adr.grid(row=5, column=0, sticky="ew", padx=4, pady=(2, 4))
    ef_lim.grid(row=5, column=1, sticky="ew", padx=4, pady=(2, 4))
    ef_not.grid(row=5, column=2, sticky="ew", padx=4, pady=(2, 4))
    e_act_f = ctk.CTkFrame(eg, fg_color="transparent")
    e_act_f.grid(row=5, column=3, sticky="ew", padx=4, pady=(2, 4))
    ef_aktif = tk.BooleanVar(value=True)
    ctk.CTkCheckBox(e_act_f, text="Aktif", variable=ef_aktif, width=60).pack(side="left", padx=(0, 6))
    ctk.CTkButton(e_act_f, text="💾 Kaydet", height=32, fg_color=pal["success"], hover_color="#15803D",
                  font=ctk.CTkFont(size=12, weight="bold"), command=lambda: _save_corp()).pack(side="right", fill="x", expand=True)

    cstate: Dict[str, Any] = {"selected_id": None, "edit_id": None}

    def _refresh_corps(_e: Any = None) -> None:
        for i in c_tree.get_children():
            c_tree.delete(i)
        q = tr_lower(c_search.get().strip())
        rows = [c for c in app.ent.get_all_corporate_customers() if not q or q in tr_lower(f"{c['firma_adi']} {c['yetkili_ad']} {c['vergi_no']} {c['il']}")]
        c_cnt_lbl.configure(text=f"Listelenen: {len(rows)} firma")
        for idx, c in enumerate(rows):
            tag = "delayed" if c["bakiye"] > float(c["kredi_limiti"]) else ("even" if idx % 2 == 0 else "odd")
            c_tree.insert("", "end", iid=str(c["id"]), values=(
                c["firma_adi"], c["yetkili_ad"], c["il"], f"%{c['indirim_orani']:.1f}",
                c["aylik_gonderi_sayisi"], format_tl(c["aylik_gonderi_tutari"]),
                format_tl(c["toplam_borc"]), format_tl(c["toplam_tahsilat"]),
                format_tl(c["bakiye"]), "Aktif" if c["aktif"] else "Pasif",
            ), tags=(tag,))
        if rows:
            pick = str(cstate["selected_id"]) if any(r["id"] == cstate["selected_id"] for r in rows) else str(rows[0]["id"])
            c_tree.selection_set(pick)
            _load_ledger(int(pick))

    def _load_ledger(mid: int) -> None:
        cstate["selected_id"] = mid
        cust = app.ent.get_corporate_customer_by_id(mid)
        if not cust:
            return
        led_lbl.configure(text=f"{cust['firma_adi']}  •  İndirim: %{cust['indirim_orani']:.1f}  •  Güncel Bakiye: {format_tl(cust['bakiye'])}")
        for i in led_tree.get_children():
            led_tree.delete(i)
        for idx, mv in enumerate(app.ent.get_corporate_ledger(mid)):
            is_pay = mv["islem_turu"] == "Tahsilat"
            tag = "delivered" if is_pay else ("even" if idx % 2 == 0 else "odd")
            led_tree.insert("", "end", values=(
                format_dt_tr(mv["zaman"]), mv["islem_turu"], mv["takip_no"] or "-", mv["odeme_yontemi"],
                ("-" if is_pay else "+") + format_tl(float(mv["tutar"])), mv["aciklama"],
            ), tags=(tag,))

    c_tree.bind("<<TreeviewSelect>>", lambda _e: _load_ledger(int(c_tree.selection()[0])) if c_tree.selection() else None)
    c_search.bind("<KeyRelease>", _refresh_corps)

    def _save_payment() -> None:
        if not cstate["selected_id"]:
            messagebox.showwarning("Seçim Gerekli", "Tahsilat girmek için bir kurumsal müşteri seçiniz.")
            return
        try:
            amt = parse_positive_float(pay_amt.get(), "Tahsilat Tutarı")
            app.ent.record_corporate_payment(app.current_user, cstate["selected_id"], amt, pay_mth.get(), pay_note.get())
            messagebox.showinfo("Tahsilat Kaydedildi", f"{format_tl(amt)} tahsilat cari hesaba işlendi.")
            app.navigate("corporate")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Tahsilat Uyarısı", str(exc))

    def _pdf_statement() -> None:
        if not cstate["selected_id"]:
            messagebox.showwarning("Uyarı", "Ekstre için önce bir müşteri seçiniz.")
            return
        cust = app.ent.get_corporate_customer_by_id(cstate["selected_id"])
        safe = "".join(ch for ch in cust["firma_adi"] if ch.isalnum() or ch in (" ", "_")).strip().replace(" ", "_")[:24]
        path = filedialog.asksaveasfilename(title="PDF Cari Hesap Ekstresi Kaydet", defaultextension=".pdf",
                                            initialfile=f"Hesap_Ekstresi_{safe}.pdf", filetypes=[("PDF", "*.pdf")])
        if not path:
            return
        try:
            app.ent.generate_corporate_statement_pdf(cstate["selected_id"], path)
            app.db.log_audit(app.current_user, "PDF Hesap Ekstresi", f"{cust['firma_adi']} hesap ekstresi oluşturuldu.")
            if messagebox.askyesno("Ekstre Oluşturuldu", f"PDF Hesap Ekstresi kaydedildi:\n{path}\n\nŞimdi açmak ister misiniz?"):
                open_file_os(path)
        except Exception as exc:
            messagebox.showerror("PDF Hatası", str(exc))

    def _load_to_edit_tab() -> None:
        if not cstate["selected_id"]:
            return
        c = app.ent.get_corporate_customer_by_id(cstate["selected_id"])
        if not c:
            return
        cstate["edit_id"] = c["id"]
        e_lbl.configure(text=f"Düzenleniyor: {c['firma_adi']}")
        for ent, val in [(ef_ad, c["firma_adi"]), (ef_vkn, c["vergi_no"]), (ef_yet, c["yetkili_ad"]), (ef_tel, c["telefon"]),
                         (ef_mail, c["eposta"]), (ef_ilce, c["ilce"]), (ef_disc, str(c["indirim_orani"])),
                         (ef_adr, c["adres"]), (ef_lim, str(c["kredi_limiti"])), (ef_not, c["notlar"])]:
            ent.delete(0, "end"); ent.insert(0, val)
        ef_il.set(c["il"]); ef_aktif.set(bool(c["aktif"]))
        tabs.set("➕  Kurumsal Müşteri Ekle / Düzenle")

    def _clear_corp_form() -> None:
        cstate["edit_id"] = None
        e_lbl.configure(text="Yeni Kurumsal Müşteri Ekle")
        for ent in (ef_ad, ef_vkn, ef_yet, ef_tel, ef_mail, ef_ilce, ef_adr, ef_not):
            ent.delete(0, "end")
        ef_disc.delete(0, "end"); ef_disc.insert(0, "15")
        ef_lim.delete(0, "end"); ef_lim.insert(0, "100000")
        ef_aktif.set(True)

    def _save_corp() -> None:
        try:
            disc = parse_positive_float(ef_disc.get(), "İndirim Oranı", allow_zero=True)
            lim = parse_positive_float(ef_lim.get(), "Kredi Limiti", allow_zero=True)
            app.ent.save_corporate_customer(
                app.current_user, ef_ad.get(), ef_vkn.get(), ef_yet.get(), ef_tel.get(), ef_mail.get(),
                ef_il.get(), ef_ilce.get(), ef_adr.get(), disc, lim, ef_not.get(), 1 if ef_aktif.get() else 0, cstate["edit_id"],
            )
            messagebox.showinfo("Başarılı", "Kurumsal müşteri cari kartı kaydedildi.")
            app.navigate("corporate")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Doğrulama Hatası", str(exc))

    def _del_corp() -> None:
        if not cstate["edit_id"]:
            messagebox.showwarning("Uyarı", "Silmek için önce bir müşteri düzenleme moduna alın.")
            return
        if messagebox.askyesno("Silme Onayı", "Seçili kurumsal müşteri ve cari hareketleri silinsin mi?"):
            try:
                app.ent.delete_corporate_customer(app.current_user, cstate["edit_id"])
                app.navigate("corporate")
            except (ValueError, PermissionError) as exc:
                messagebox.showwarning("Uyarı", str(exc))

    _refresh_corps()


# =============================================================================
# 3. KAPIDA ÖDEME (COD) MUTABAKATI
# =============================================================================

def render_cod_view(app: Any, pal: Dict[str, str]) -> None:
    role = app.current_user["rol"]
    courier_scope = app.current_user["ad_soyad"] if role == ROLE_COURIER else None
    wrap = ctk.CTkFrame(app.content_area, fg_color="transparent")
    wrap.pack(fill="both", expand=True, padx=18, pady=10)

    summ = app.ent.get_cod_summary(courier_name=courier_scope)
    kpi = ctk.CTkFrame(wrap, fg_color="transparent")
    kpi.pack(fill="x", pady=(0, 8))
    for i in range(5):
        kpi.columnconfigure(i, weight=1, uniform="codk")
    for idx, (t, val, sub, clr) in enumerate([
        ("Bekliyor (Teslim Edilmedi)", format_tl(summ["tutarlar"]["Bekliyor"]), f"{summ['sayilar']['Bekliyor']} gönderi", "#A89F96"),
        ("Kuryede (Tahsil Edildi)", format_tl(summ["tutarlar"]["Kuryede"]), f"{summ['sayilar']['Kuryede']} paket zimmette", "#EA580C"),
        ("Şubede (Kasa Tesellüm)", format_tl(summ["tutarlar"]["Şubede"]), f"{summ['sayilar']['Şubede']} aktarım bekliyor", "#D97706"),
        ("Göndericiye Aktarıldı", format_tl(summ["tutarlar"]["Göndericiye Aktarıldı"]), f"{summ['sayilar']['Göndericiye Aktarıldı']} tamamlandı", "#16A34A"),
        ("⚠️ Finansal Açık (Kurye+Şube)", format_tl(summ["finansal_acik"]), f"Nakit: {format_tl(summ['nakit_toplam'])} • Kart: {format_tl(summ['kart_toplam'])}", "#E11D48"),
    ]):
        c = app._card(kpi, border_color=clr if (idx == 4 and summ["finansal_acik"] > 0) else None)
        c.grid(row=0, column=idx, padx=4, sticky="nsew")
        ctk.CTkFrame(c, height=3, fg_color=clr, corner_radius=3).pack(fill="x", padx=10, pady=(8, 4))
        ctk.CTkLabel(c, text=t, font=ctk.CTkFont(size=10, weight="bold"), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=12)
        ctk.CTkLabel(c, text=val, font=ctk.CTkFont(size=17, weight="bold"), text_color=clr if idx in (1, 4) else pal["text"], anchor="w").pack(fill="x", padx=12, pady=(2, 1))
        ctk.CTkLabel(c, text=sub, font=ctk.CTkFont(size=9), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=12, pady=(0, 8))

    fb = app._card(wrap, radius=10)
    fb.pack(fill="x", pady=(0, 8))
    cod_q = ctk.CTkEntry(fb, width=250, height=32, placeholder_text="Takip no, gönderici, alıcı veya kurye ara...")
    cod_q.pack(side="left", padx=12, pady=8)
    cod_sf = ctk.CTkComboBox(fb, values=["Tümü"] + COD_STAGES, width=185, height=32)
    cod_sf.set("Tümü"); cod_sf.pack(side="left", padx=(0, 8), pady=8)
    cod_mf = ctk.CTkComboBox(fb, values=["Tümü"] + COD_METHODS, width=135, height=32)
    cod_mf.set("Tümü"); cod_mf.pack(side="left", padx=(0, 8), pady=8)
    cod_cnt = ctk.CTkLabel(fb, text="", font=ctk.CTkFont(size=12, weight="bold"), text_color=pal["text_muted"])
    cod_cnt.pack(side="right", padx=14)

    tc = app._card(wrap, radius=10)
    tc.pack(fill="both", expand=True, pady=(0, 8))
    cod_tree = app._build_treeview(tc, [
        ("tn", "Takip No", 125), ("durum", "Mutabakat Aşaması", 150), ("yon", "Tahsilat Yöntemi", 115),
        ("urun", "Ürün Bedeli", 105), ("ucret", "Kargo Ücreti", 95), ("kurye", "Kurye", 125),
        ("gond", "Gönderici", 155), ("alici", "Alıcı", 135), ("kdur", "Kargo Durumu", 125), ("ref", "Referans / Dekont", 180),
    ], height=9)

    ec = app._card(wrap, radius=12)
    ec.pack(fill="x")
    sel_cod_lbl = ctk.CTkLabel(ec, text="COD Mutabakat İşlemi — Tablodan bir kapıda ödemeli gönderi seçiniz", font=ctk.CTkFont(size=13, weight="bold"), text_color=pal["accent"], anchor="w")
    sel_cod_lbl.pack(fill="x", padx=16, pady=(10, 4))
    ts_lbl = ctk.CTkLabel(ec, text="", font=ctk.CTkFont(size=11), text_color=pal["text_muted"], anchor="w")
    ts_lbl.pack(fill="x", padx=16, pady=(0, 6))

    fg = ctk.CTkFrame(ec, fg_color="transparent")
    fg.pack(fill="x", padx=16, pady=(0, 10))
    for i in range(4):
        fg.columnconfigure(i, weight=1, uniform="codf")
    for col, txt in enumerate(["Mutabakat Aşaması *", "Tahsilat Yöntemi *", "Tahsil Edilecek Ürün Bedeli (₺)", "Dekont / IBAN / Kasa Ref Notu"]):
        ctk.CTkLabel(fg, text=txt, font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=col, sticky="w", padx=4)
    c_st = ctk.CTkComboBox(fg, values=COD_STAGES); c_st.set("Kuryede")
    c_mt = ctk.CTkComboBox(fg, values=["Nakit", "Kart"]); c_mt.set("Nakit")
    c_amt = ctk.CTkEntry(fg)
    c_ref = ctk.CTkEntry(fg, placeholder_text="Örn. Şube Kasa Makbuz #881 veya EFT Ref")
    for col, w in enumerate((c_st, c_mt, c_amt, c_ref)):
        w.grid(row=1, column=col, sticky="ew", padx=4, pady=(2, 8))

    br = ctk.CTkFrame(ec, fg_color="transparent")
    br.pack(fill="x", padx=16, pady=(0, 12))
    ctk.CTkButton(br, text="🛵 1. Kuryede Tahsil Edildi", height=34, fg_color="#EA580C", hover_color="#C2410C",
                  font=ctk.CTkFont(size=12, weight="bold"), command=lambda: _do_cod("Kuryede")).pack(side="left", padx=(0, 8))
    if role in (ROLE_ADMIN, ROLE_STAFF):
        ctk.CTkButton(br, text="🏢 2. Şubede Teslim Alındı", height=34, fg_color="#D97706", hover_color="#B45309",
                      font=ctk.CTkFont(size=12, weight="bold"), command=lambda: _do_cod("Şubede")).pack(side="left", padx=(0, 8))
    if role == ROLE_ADMIN:
        ctk.CTkButton(br, text="🏦 3. Göndericiye Aktarıldı (Admin)", height=34, fg_color=pal["success"], hover_color="#15803D",
                      font=ctk.CTkFont(size=12, weight="bold"), command=lambda: _do_cod("Göndericiye Aktarıldı")).pack(side="left", padx=(0, 8))
    ctk.CTkButton(br, text="💾 Seçili Değerle Kaydet", height=34, fg_color="#0F766E", hover_color="#115E59",
                  font=ctk.CTkFont(size=12, weight="bold"), command=lambda: _do_cod(None)).pack(side="right")

    st_box: Dict[str, Any] = {"cod_id": None, "map": {}}

    def _refresh_cod(_e: Any = None) -> None:
        for i in cod_tree.get_children():
            cod_tree.delete(i)
        rows = app.ent.get_cod_records(cod_sf.get(), cod_mf.get(), cod_q.get(), courier_name=courier_scope)
        st_box["map"] = {str(r["id"]): r for r in rows}
        cod_cnt.configure(text=f"Kayıt: {len(rows)}")
        for idx, r in enumerate(rows):
            tag = "delayed" if r["durum"] == "Kuryede" else ("out" if r["durum"] == "Şubede" else ("delivered" if r["durum"] == "Göndericiye Aktarıldı" else ("even" if idx % 2 == 0 else "odd")))
            cod_tree.insert("", "end", iid=str(r["id"]), values=(
                r["takip_no"], r["durum"], r["tahsil_yontemi"], format_tl(float(r["urun_bedeli"])),
                format_tl(float(r["kargo_ucreti"])), r["kurye_adi"] or "-", r["gonderici_ad"],
                r["alici_ad"], r["kargo_durumu"], r["referans_not"] or "-",
            ), tags=(tag,))
        if rows:
            pick = str(st_box["cod_id"]) if str(st_box["cod_id"]) in st_box["map"] else str(rows[0]["id"])
            cod_tree.selection_set(pick)
            _load_cod(pick)

    def _load_cod(cid_s: str) -> None:
        r = st_box["map"].get(cid_s)
        if not r:
            return
        st_box["cod_id"] = r["id"]
        sel_cod_lbl.configure(text=f"Seçili COD: {r['takip_no']}  •  Gönderici: {r['gonderici_ad']}  •  Ürün Bedeli: {format_tl(float(r['urun_bedeli']))}  ({r['durum']})")
        ts_lbl.configure(
            text=f"Kurye Tahsilat: {format_dt_tr(r['kurye_tahsil_zamani'])}   |   "
                 f"Şube Tesellüm: {format_dt_tr(r['sube_teslim_zamani'])}   |   "
                 f"Gönderici Aktarım: {format_dt_tr(r['gonderici_aktarim_zamani'])}"
        )
        c_st.set(r["durum"])
        c_mt.set(r["tahsil_yontemi"] if r["tahsil_yontemi"] in ("Nakit", "Kart") else "Nakit")
        c_amt.delete(0, "end"); c_amt.insert(0, str(r["urun_bedeli"]))
        c_ref.delete(0, "end"); c_ref.insert(0, r["referans_not"] or "")

    cod_tree.bind("<<TreeviewSelect>>", lambda _e: _load_cod(cod_tree.selection()[0]) if cod_tree.selection() else None)
    cod_q.bind("<KeyRelease>", _refresh_cod)
    cod_sf.configure(command=_refresh_cod)
    cod_mf.configure(command=_refresh_cod)

    def _do_cod(forced_stage: Optional[str]) -> None:
        if not st_box["cod_id"]:
            messagebox.showwarning("Seçim Gerekli", "Lütfen listeden bir COD kaydı seçiniz.")
            return
        try:
            amt = parse_positive_float(c_amt.get(), "Ürün Bedeli")
            app.ent.update_cod_stage(app.current_user, st_box["cod_id"], forced_stage or c_st.get(), c_mt.get(), amt, c_ref.get())
            messagebox.showinfo("Mutabakat Güncellendi", "Kapıda ödeme mutabakat aşaması başarıyla kaydedildi.")
            app.navigate("cod")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Mutabakat / Yetki Uyarısı", str(exc))

    _refresh_cod()


# =============================================================================
# 4. HASAR, İADE VE TAZMİNAT YÖNETİMİ
# =============================================================================

def render_claims_view(app: Any, pal: Dict[str, str]) -> None:
    is_admin = app.current_user["rol"] == ROLE_ADMIN
    tabs = ctk.CTkTabview(app.content_area, fg_color=pal["bg"], corner_radius=12)
    tabs.pack(fill="both", expand=True, padx=18, pady=10)
    t_ret = tabs.add("↩️  Teslim Edilemeyenler: 2. Dağıtım & İade")
    t_clm = tabs.add("🛡️  Hasar / Kayıp & Tazminat Talepleri")

    # --- SEKME 1: TESLİM EDİLEMEYENLER (2. DAĞITIM + TEK TIKLA İADE) ---
    uc = app._card(t_ret, radius=10)
    uc.pack(fill="both", expand=True, pady=(4, 10))
    und_tree = app._build_treeview(uc, [
        ("tn", "Takip No", 130), ("alici", "Alıcı Adı", 150), ("varis", "Varış İl / İlçe", 135),
        ("neden", "Teslim Edilememe Gerekçesi", 210), ("kurye", "Son Kurye", 130),
        ("sube", "Mevcut Şube", 185), ("iade", "İade Kargo No", 135),
    ], height=8)

    u_bot = ctk.CTkFrame(t_ret, fg_color="transparent")
    u_bot.pack(fill="x")
    u_bot.columnconfigure(0, weight=12, uniform="ub")
    u_bot.columnconfigure(1, weight=9, uniform="ub")

    # Sol: 2. Dağıtım Planlama
    d2_c = app._card(u_bot, radius=12)
    d2_c.grid(row=0, column=0, padx=(0, 8), sticky="nsew")
    ctk.CTkLabel(d2_c, text="📅  2. Dağıtım Planlama", font=ctk.CTkFont(size=14, weight="bold"), text_color=pal["accent"], anchor="w").pack(fill="x", padx=16, pady=(12, 6))
    d2_sel_lbl = ctk.CTkLabel(d2_c, text="Tablodan teslim edilemeyen kargo seçiniz", font=ctk.CTkFont(size=11), text_color=pal["text_muted"], anchor="w")
    d2_sel_lbl.pack(fill="x", padx=16, pady=(0, 6))

    d2g = ctk.CTkFrame(d2_c, fg_color="transparent")
    d2g.pack(fill="x", padx=16, pady=(0, 8))
    for i in range(3):
        d2g.columnconfigure(i, weight=1, uniform="d2")
    for col, txt in enumerate(["Yeni Hedef Zaman (GG.AA.YYYY SS:DD) *", "Araç Plakası *", "Atanacak Kurye *"]):
        ctk.CTkLabel(d2g, text=txt, font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=col, sticky="w", padx=3)
    d2_eta = ctk.CTkEntry(d2g)
    d2_eta.insert(0, (datetime.now() + timedelta(days=1)).strftime("%d.%m.%Y 14:00"))
    d2_plate = ctk.CTkComboBox(d2g, values=app._get_vehicle_dropdown_options())
    d2_plate.set(app._get_vehicle_dropdown_options()[0])
    d2_cour = ctk.CTkComboBox(d2g, values=app._get_courier_names())
    d2_cour.set(app._get_courier_names()[0])
    for col, w in enumerate((d2_eta, d2_plate, d2_cour)):
        w.grid(row=1, column=col, sticky="ew", padx=3, pady=(2, 8))
    d2_note = app._field(d2_c, "2. Dağıtım Notu", "Örn. Alıcı ile telefon görüşmesi yapıldı, yarın 14:00'te adreste")
    ctk.CTkButton(d2_c, text="🛵  2. Dağıtımı Planla ve Dağıtıma Çıkar", height=36, fg_color=pal["success"], hover_color="#15803D",
                  font=ctk.CTkFont(size=12, weight="bold"), command=lambda: _run_second_delivery()).pack(fill="x", padx=16, pady=(0, 12))

    # Sağ: Tek Tıkla Göndericiye İade Kargosu
    rt_c = app._card(u_bot, radius=12)
    rt_c.grid(row=0, column=1, padx=(8, 0), sticky="nsew")
    ctk.CTkLabel(rt_c, text="↩️  Tek Tıkla Göndericiye İade Kargosu", font=ctk.CTkFont(size=14, weight="bold"), text_color=pal["danger"], anchor="w").pack(fill="x", padx=16, pady=(12, 6))
    ctk.CTkLabel(rt_c, text="Teslim edilemeyen paketin gönderici ve alıcısını tersine çevirerek otomatik 'IAD-...' takip numaralı iade gönderisi oluşturur.",
                 font=ctk.CTkFont(size=11), text_color=pal["text_muted"], justify="left", anchor="w", wraplength=420).pack(fill="x", padx=16, pady=(0, 10))
    ret_note = app._field(rt_c, "İade Gerekçesi / Notu", "Örn. 3 gün şubede bekledi, alıcı teslim almadı")
    ctk.CTkButton(rt_c, text="↩️  Göndericiye İade Kargosu Oluştur", height=40, fg_color=pal["danger"], hover_color="#9F1239",
                  font=ctk.CTkFont(size=13, weight="bold"), command=lambda: _run_create_return()).pack(fill="x", padx=16, pady=(8, 12))

    ust: Dict[str, Any] = {"kid": None, "rows": {}}

    def _refresh_undelivered() -> None:
        for i in und_tree.get_children():
            und_tree.delete(i)
        rows = app.ent.get_undelivered_shipments()
        ust["rows"] = {str(r["id"]): r for r in rows}
        for idx, r in enumerate(rows):
            tag = "out" if r["iade_takip_no"] else "delayed"
            und_tree.insert("", "end", iid=str(r["id"]), values=(
                r["takip_no"], r["alici_ad"], f"{r['alici_il']}/{r['alici_ilce']}",
                r.get("teslim_edilememe_nedeni") or "Alıcıya ulaşılamadı",
                r["kurye_adi"] or "-", r["mevcut_sube"], r["iade_takip_no"] or "Henüz İade Yok",
            ), tags=(tag,))
        if rows:
            pick = str(rows[0]["id"])
            und_tree.selection_set(pick)
            _on_und_sel(None)
        else:
            ust["kid"] = None
            d2_sel_lbl.configure(text="Şu anda 'Teslim Edilemedi' durumunda bekleyen gönderi bulunmamaktadır.")

    def _on_und_sel(_e: Any) -> None:
        sel = und_tree.selection()
        if not sel or sel[0] not in ust["rows"]:
            return
        r = ust["rows"][sel[0]]
        ust["kid"] = r["id"]
        d2_sel_lbl.configure(text=f"Seçili: {r['takip_no']} • Alıcı: {r['alici_ad']} ({r['alici_il']}) • Gerekçe: {r.get('teslim_edilememe_nedeni') or '-'}")

    und_tree.bind("<<TreeviewSelect>>", _on_und_sel)

    def _run_second_delivery() -> None:
        if not ust["kid"]:
            messagebox.showwarning("Uyarı", "Lütfen listeden bir gönderi seçiniz.")
            return
        try:
            eta_iso = parse_dt_tr(d2_eta.get(), "Yeni Hedef Zaman")
            app.ent.schedule_second_delivery(app.current_user, ust["kid"], eta_iso, app._extract_plate(d2_plate.get()), d2_cour.get(), d2_note.get())
            app._update_delayed_badge()
            messagebox.showinfo("2. Dağıtım Planlandı", "Gönderi 2. dağıtım için yeniden 'Dağıtıma Çıktı' aşamasına alındı!")
            app.navigate("claims")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Planlama Uyarısı", str(exc))

    def _run_create_return() -> None:
        if not ust["kid"]:
            messagebox.showwarning("Uyarı", "Lütfen iade edilecek gönderiyi seçiniz.")
            return
        if not messagebox.askyesno("İade Onayı", "Seçili gönderi için ters istikamette yeni iade kargosu oluşturulsun mu?"):
            return
        try:
            ret_tn = app.ent.create_return_shipment(app.current_user, ust["kid"], ret_note.get())
            app._update_delayed_badge()
            messagebox.showinfo("İade Kargosu Oluşturuldu", f"Göndericiye dönüş kargosu başarıyla oluşturuldu!\n\nYeni İade Takip No: {ret_tn}")
            app.open_tracking_for(ret_tn)
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("İade Uyarısı", str(exc))

    # --- SEKME 2: HASAR, KAYIP VE TAZMİNAT TALEPLERİ (FOTOĞRAF ÖNİZLEMELİ) ---
    cfb = app._card(t_clm, radius=10)
    cfb.pack(fill="x", pady=(2, 6))
    cl_q = ctk.CTkEntry(cfb, width=250, height=32, placeholder_text="Talep no, takip no, müşteri veya açıklama ara...")
    cl_q.pack(side="left", padx=12, pady=8)
    cl_sf = ctk.CTkComboBox(cfb, values=["Tümü"] + CLAIM_STATUSES, width=155, height=32)
    cl_sf.set("Tümü"); cl_sf.pack(side="left", padx=(0, 10), pady=8)
    cl_cnt = ctk.CTkLabel(cfb, text="", font=ctk.CTkFont(size=12, weight="bold"), text_color=pal["text_muted"])
    cl_cnt.pack(side="right", padx=14)

    ctc = app._card(t_clm, radius=10)
    ctc.pack(fill="both", expand=True, pady=(0, 8))
    cl_tree = app._build_treeview(ctc, [
        ("tno", "Talep No", 115), ("tn", "Takip No", 125), ("tur", "Talep Türü", 115),
        ("durum", "Durum", 105), ("talep", "Talep Tutarı", 105), ("onay", "Onaylanan", 100),
        ("gond", "Gönderici", 145), ("alici", "Alıcı", 135), ("foto", "Kanıt Fotoğrafı", 110), ("tarih", "Açılış", 120),
    ], height=6)

    cbot = ctk.CTkFrame(t_clm, fg_color="transparent")
    cbot.pack(fill="x")
    cbot.columnconfigure(0, weight=10, uniform="clb")
    cbot.columnconfigure(1, weight=10, uniform="clb")
    cbot.columnconfigure(2, weight=8, uniform="clb")

    # Sol: Yeni Hasar / Kayıp Talebi Aç
    nc = app._card(cbot, radius=12)
    nc.grid(row=0, column=0, padx=(0, 6), sticky="nsew")
    ctk.CTkLabel(nc, text="➕  Yeni Hasar / Kayıp Talebi Aç", font=ctk.CTkFont(size=13, weight="bold"), text_color=pal["accent"], anchor="w").pack(fill="x", padx=14, pady=(10, 6))
    all_sh = app.db.get_all_shipments()
    sh_map = {f"{s['takip_no']} ({s['gonderici_il']}→{s['alici_il']})": s["id"] for s in all_sh}
    sh_opts = list(sh_map.keys()) or ["Kargo Yok"]
    ctk.CTkLabel(nc, text="İlgili Kargo *", font=ctk.CTkFont(size=11, weight="bold"), anchor="w").pack(fill="x", padx=14)
    nc_sh = ctk.CTkComboBox(nc, values=sh_opts); nc_sh.set(sh_opts[0]); nc_sh.pack(fill="x", padx=14, pady=(2, 6))

    r_nt = ctk.CTkFrame(nc, fg_color="transparent")
    r_nt.pack(fill="x", padx=14, pady=(0, 6))
    r_nt.columnconfigure(0, weight=1); r_nt.columnconfigure(1, weight=1)
    ctk.CTkLabel(r_nt, text="Talep Türü *", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=0, sticky="w", padx=(0, 4))
    ctk.CTkLabel(r_nt, text="Talep Tutarı (₺) *", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=1, sticky="w", padx=(4, 0))
    nc_type = ctk.CTkComboBox(r_nt, values=CLAIM_TYPES); nc_type.set(CLAIM_TYPES[0])
    nc_amt = ctk.CTkEntry(r_nt); nc_amt.insert(0, "1500")
    nc_type.grid(row=1, column=0, sticky="ew", padx=(0, 4), pady=(2, 0))
    nc_amt.grid(row=1, column=1, sticky="ew", padx=(4, 0), pady=(2, 0))

    nc_desc = app._field(nc, "Hasar / Kayıp Açıklaması *", "Örn. Koli köşesi ezilmiş, ürün kasası çatlamış")
    ph_row = ctk.CTkFrame(nc, fg_color="transparent")
    ph_row.pack(fill="x", padx=14, pady=(0, 8))
    nc_photo_path = tk.StringVar(value="")
    nc_photo_lbl = ctk.CTkLabel(ph_row, text="Fotoğraf seçilmedi", font=ctk.CTkFont(size=10), text_color=pal["text_muted"], anchor="w")
    nc_photo_lbl.pack(side="left", fill="x", expand=True)
    ctk.CTkButton(ph_row, text="📷 Fotoğraf Seç", width=112, height=28, fg_color="#0F766E", hover_color="#115E59",
                  command=lambda: _pick_new_photo()).pack(side="right")
    ctk.CTkButton(nc, text="💾  Hasar / Tazminat Talebi Oluştur", height=34, fg_color=pal["accent"], hover_color=pal["accent_hover"],
                  font=ctk.CTkFont(size=12, weight="bold"), command=lambda: _create_claim()).pack(fill="x", padx=14, pady=(0, 12))

    # Orta: İnceleme ve Yönetici Kararı
    dc = app._card(cbot, radius=12)
    dc.grid(row=0, column=1, padx=6, sticky="nsew")
    dc_title = ctk.CTkLabel(dc, text="⚖️  İnceleme & Tazminat Kararı", font=ctk.CTkFont(size=13, weight="bold"), text_color=pal["accent"], anchor="w")
    dc_title.pack(fill="x", padx=14, pady=(10, 4))
    dc_info = ctk.CTkLabel(dc, text="Tablodan bir talep seçiniz", font=ctk.CTkFont(size=11), text_color=pal["text_muted"], anchor="w", wraplength=340, justify="left")
    dc_info.pack(fill="x", padx=14, pady=(0, 6))

    dr = ctk.CTkFrame(dc, fg_color="transparent")
    dr.pack(fill="x", padx=14, pady=(0, 6))
    dr.columnconfigure(0, weight=1); dr.columnconfigure(1, weight=1)
    ctk.CTkLabel(dr, text="Karar Durumu *", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=0, sticky="w", padx=(0, 4))
    ctk.CTkLabel(dr, text="Onaylanan Tutar (₺)", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=1, sticky="w", padx=(4, 0))
    dc_stat = ctk.CTkComboBox(dr, values=CLAIM_STATUSES); dc_stat.set("İnceleniyor")
    dc_appr = ctk.CTkEntry(dr); dc_appr.insert(0, "0")
    dc_stat.grid(row=1, column=0, sticky="ew", padx=(0, 4), pady=(2, 0))
    dc_appr.grid(row=1, column=1, sticky="ew", padx=(4, 0), pady=(2, 0))

    dc_note = app._field(dc, "İnceleme / Karar Gerekçesi", "Örn. Tutanak ve fotoğraf incelendi, tazminat onaylandı")
    upd_ph_path = tk.StringVar(value="")
    ctk.CTkButton(dc, text="📷 Kanıt Fotoğrafı Ekle / Değiştir", height=28, fg_color=pal["card_alt"], text_color=pal["text"],
                  border_width=1, border_color=pal["border"], command=lambda: _pick_upd_photo()).pack(fill="x", padx=14, pady=(0, 8))
    ctk.CTkButton(dc, text="✅  Tazminat Kararını Kaydet" + ("" if is_admin else " (Yalnızca İnceleme Notu)"), height=34,
                  fg_color=pal["success"], hover_color="#15803D", font=ctk.CTkFont(size=12, weight="bold"),
                  command=lambda: _update_claim()).pack(fill="x", padx=14, pady=(0, 12))

    # Sağ: Fotoğraf Önizleme Kartı
    pv = app._card(cbot, radius=12)
    pv.grid(row=0, column=2, padx=(6, 0), sticky="nsew")
    ctk.CTkLabel(pv, text="🖼️  Kanıt Fotoğrafı Önizleme", font=ctk.CTkFont(size=13, weight="bold"), anchor="w").pack(fill="x", padx=14, pady=(10, 6))
    pv_img_lbl = ctk.CTkLabel(pv, text="Bu talebe ait\nfotoğraf eklenmemiş", width=240, height=155, fg_color=pal["card_alt"], corner_radius=10, text_color=pal["text_muted"])
    pv_img_lbl.pack(padx=14, pady=(2, 8))
    pv_open_btn = ctk.CTkButton(pv, text="🔍 Tam Boyut Aç", height=30, fg_color="#B45309", hover_color="#92400E", state="disabled", command=lambda: _open_claim_photo())
    pv_open_btn.pack(fill="x", padx=14, pady=(0, 12))

    cl_state: Dict[str, Any] = {"claim_id": None, "map": {}, "cur_photo": "", "img_ref": None}

    def _pick_new_photo() -> None:
        p = filedialog.askopenfilename(title="Hasar / Kayıp Kanıt Fotoğrafı Seçiniz", filetypes=[("Görsel Dosyaları", "*.png *.jpg *.jpeg *.bmp *.webp")])
        if p:
            nc_photo_path.set(p)
            nc_photo_lbl.configure(text=os.path.basename(p)[:24])

    def _pick_upd_photo() -> None:
        p = filedialog.askopenfilename(title="Kanıt Fotoğrafı Seçiniz", filetypes=[("Görsel Dosyaları", "*.png *.jpg *.jpeg *.bmp *.webp")])
        if p:
            upd_ph_path.set(p)
            _show_photo_preview(p)

    def _show_photo_preview(path: str) -> None:
        cl_state["cur_photo"] = path
        if path and os.path.exists(path):
            try:
                im = Image.open(path)
                im.thumbnail((240, 155))
                cimg = ctk.CTkImage(light_image=im, dark_image=im, size=im.size)
                cl_state["img_ref"] = cimg
                pv_img_lbl.configure(image=cimg, text="")
                pv_open_btn.configure(state="normal")
                return
            except Exception:
                pass
        cl_state["img_ref"] = None
        pv_img_lbl.configure(image=None, text="Kanıt fotoğrafı yok")
        pv_open_btn.configure(state="disabled")

    def _open_claim_photo() -> None:
        if cl_state["cur_photo"] and os.path.exists(cl_state["cur_photo"]):
            open_file_os(cl_state["cur_photo"])

    def _refresh_claims(_e: Any = None) -> None:
        for i in cl_tree.get_children():
            cl_tree.delete(i)
        rows = app.ent.get_all_claims(cl_sf.get(), cl_q.get())
        cl_state["map"] = {str(r["id"]): r for r in rows}
        cl_cnt.configure(text=f"Talep: {len(rows)}")
        for idx, r in enumerate(rows):
            tag = "delivered" if r["durum"] == "Onaylandı" else ("delayed" if r["durum"] == "Reddedildi" else "out")
            has_p = "✔ Var" if (r["foto_yolu"] and os.path.exists(r["foto_yolu"])) else "Yok"
            cl_tree.insert("", "end", iid=str(r["id"]), values=(
                r["talep_no"], r["takip_no"], r["talep_turu"], r["durum"],
                format_tl(float(r["talep_tutari"])), format_tl(float(r["onaylanan_tutar"])),
                r["gonderici_ad"], r["alici_ad"], has_p, format_dt_tr(r["olusturma_zamani"]),
            ), tags=(tag,))
        if rows:
            pick = str(cl_state["claim_id"]) if str(cl_state["claim_id"]) in cl_state["map"] else str(rows[0]["id"])
            cl_tree.selection_set(pick)
            _load_claim(pick)
        else:
            cl_state["claim_id"] = None
            _show_photo_preview("")

    def _load_claim(cid_s: str) -> None:
        r = cl_state["map"].get(cid_s)
        if not r:
            return
        cl_state["claim_id"] = r["id"]
        upd_ph_path.set("")
        dc_title.configure(text=f"⚖️  {r['talep_no']} ({r['takip_no']}) — {r['durum']}")
        dc_info.configure(text=f"{r['talep_turu']} • Talep: {format_tl(float(r['talep_tutari']))}\nAçıklama: {r['aciklama']}")
        dc_stat.set(r["durum"])
        dc_appr.delete(0, "end"); dc_appr.insert(0, str(r["onaylanan_tutar"] if r["onaylanan_tutar"] > 0 else r["talep_tutari"]))
        dc_note.delete(0, "end"); dc_note.insert(0, r["karar_notu"] or "")
        _show_photo_preview(r["foto_yolu"] or "")

    cl_tree.bind("<<TreeviewSelect>>", lambda _e: _load_claim(cl_tree.selection()[0]) if cl_tree.selection() else None)
    cl_q.bind("<KeyRelease>", _refresh_claims)
    cl_sf.configure(command=_refresh_claims)

    def _create_claim() -> None:
        kid = sh_map.get(nc_sh.get())
        if not kid:
            messagebox.showwarning("Uyarı", "Geçerli bir kargo seçiniz.")
            return
        try:
            amt = parse_positive_float(nc_amt.get(), "Talep Tutarı", allow_zero=True)
            tno = app.ent.create_damage_claim(app.current_user, kid, nc_type.get(), amt, nc_desc.get(), nc_photo_path.get())
            nc_desc.delete(0, "end"); nc_photo_path.set(""); nc_photo_lbl.configure(text="Fotoğraf seçilmedi")
            _refresh_claims()
            messagebox.showinfo("Talep Oluşturuldu", f"{tno} numaralı hasar/tazminat talebi 'İnceleniyor' durumunda açıldı.")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Doğrulama Uyarısı", str(exc))

    def _update_claim() -> None:
        if not cl_state["claim_id"]:
            messagebox.showwarning("Uyarı", "Lütfen listeden bir tazminat talebi seçiniz.")
            return
        try:
            appr = parse_positive_float(dc_appr.get(), "Onaylanan Tutar", allow_zero=True)
            app.ent.update_damage_claim(app.current_user, cl_state["claim_id"], dc_stat.get(), appr, dc_note.get(), upd_ph_path.get())
            _refresh_claims()
            messagebox.showinfo("Talep Güncellendi", "Tazminat inceleme ve karar bilgileri kaydedildi.")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Yetki / Doğrulama Uyarısı", str(exc))

    _refresh_undelivered()
    _refresh_claims()
