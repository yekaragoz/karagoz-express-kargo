#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
ui.py - Karagöz Express Lojistik Masaüstü Arayüzü (CustomTkinter)
Koyu/Açık Tema, Rol Tabanlı Erişim (Yönetici / Şube Personeli / Kurye),
Dashboard, Yeni Kargo, Sorgulama & Türkiye Rota Haritası, Operasyon & Akıllı Arama,
Kurye Dijital İmza & Akıllı Dağıtım, Sefer/Cari/COD/Hasar, SLA Karnesi ve Admin Paneli.
"""

import os
import socket
import sys
import time
import tkinter as tk
from datetime import datetime, timedelta
from tkinter import filedialog, font as tkfont, messagebox, ttk
from typing import Any, Dict, List, Optional, Tuple

import customtkinter as ctk

from assets_manager import AssetManager
from auth_ui import render_auth_screen
from database import (
    AUDIT_ACTION_TYPES,
    BASE_DIR,
    BRANCH_TYPES,
    DEFAULT_SETTINGS,
    DELIVERY_FAIL_REASONS,
    DEMO_DB_PATH,
    HUB_NAMES,
    PAYMENT_TYPES,
    ROLE_ADMIN,
    ROLE_COURIER,
    ROLE_LIST,
    ROLE_STAFF,
    STATUS_COLORS,
    STATUS_LIST,
    TURKEY_CITIES,
    TURKEY_OUTLINE,
    TURKEY_SORTED_CITIES,
    VEHICLE_STATUSES,
    VEHICLE_TYPES,
    DatabaseManager,
    build_route_stops,
    calculate_fee,
    compute_progress,
    dt_to_iso,
    estimate_eta_iso,
    format_dt_tr,
    format_tl,
    get_delay_or_remaining_text,
    is_shipment_delayed,
    now_iso,
    parse_dt_tr,
    parse_positive_float,
    tr_lower,
)
from enterprise import EnterpriseManager
from fast_cache import HealthKeepAliveService, LocalTrackingStore
from perf_manager import BackgroundRunner, Debouncer, FigureRegistry, TablePaginator, WindowDisplayManager

UI_FONT = "Bahnschrift"
_MPL_READY = False
_MAPVIEW_MOD: Any = None
_MAPVIEW_CHECKED = False


def ensure_matplotlib():
    """Matplotlib ve TkAgg backend'ini yalnızca ilk grafik/harita açıldığında dinamik (lazy) yükler."""
    global _MPL_READY
    import matplotlib
    if not _MPL_READY:
        matplotlib.use("TkAgg")
        matplotlib.rcParams["font.family"] = "sans-serif"
        matplotlib.rcParams["font.sans-serif"] = ["Trebuchet MS", "DejaVu Sans"]
        matplotlib.rcParams["axes.unicode_minus"] = False
        _MPL_READY = True
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.figure import Figure
    from matplotlib.lines import Line2D
    return matplotlib, Figure, FigureCanvasTkAgg, Line2D


def get_mapview_module():
    """tkintermapview kütüphanesini yalnızca harita açıldığında dinamik kontrol eder."""
    global _MAPVIEW_MOD, _MAPVIEW_CHECKED
    if not _MAPVIEW_CHECKED:
        _MAPVIEW_CHECKED = True
        try:
            import tkintermapview as _tmv
            _MAPVIEW_MOD = _tmv
        except ImportError:
            _MAPVIEW_MOD = None
    return _MAPVIEW_MOD

PALETTE: Dict[str, Dict[str, str]] = {
    "Dark": {
        "bg": "#141210", "sidebar": "#1C1917", "surface": "#211D1A", "card": "#231F1C",
        "card_alt": "#2E2824", "border": "#443C36", "text": "#FAF7F2", "text_muted": "#A89F96",
        "accent": "#EA580C", "accent_hover": "#C2410C", "secondary": "#0D9488", "secondary_hover": "#0F766E",
        "success": "#16A34A", "warning": "#EAB308", "danger": "#E11D48", "danger_bg": "#4C1220",
        "chart_bg": "#231F1C", "chart_grid": "#443C36",
        "map_land": "#342E29", "map_border": "#786D63", "map_sea": "#181512",
        "tree_bg": "#231F1C", "tree_alt": "#2B2622", "tree_fg": "#FAF7F2",
        "tree_head_bg": "#181512", "tree_head_fg": "#FDBA74", "tree_sel": "#C2410C",
        "row_delayed_bg": "#571723", "row_delayed_fg": "#FFE4E6",
        "row_delivered_bg": "#143A2A", "row_delivered_fg": "#BBF7D0",
        "row_out_bg": "#3F2912", "row_out_fg": "#FDE68A",
    },
    "Light": {
        "bg": "#F5F1EB", "sidebar": "#FFFDF9", "surface": "#FFFDF9", "card": "#FFFFFF",
        "card_alt": "#FBF7F0", "border": "#DED6CA", "text": "#1C1917", "text_muted": "#6B6259",
        "accent": "#C2410C", "accent_hover": "#9A3412", "secondary": "#0F766E", "secondary_hover": "#115E59",
        "success": "#15803D", "warning": "#B45309", "danger": "#BE123C", "danger_bg": "#FFE4E6",
        "chart_bg": "#FFFFFF", "chart_grid": "#E7E0D5",
        "map_land": "#EAE2D6", "map_border": "#A89F96", "map_sea": "#FAF7F2",
        "tree_bg": "#FFFFFF", "tree_alt": "#FAF6F0", "tree_fg": "#1C1917",
        "tree_head_bg": "#EDE6DC", "tree_head_fg": "#443C36", "tree_sel": "#C2410C",
        "row_delayed_bg": "#FFE4E6", "row_delayed_fg": "#9F1239",
        "row_delivered_bg": "#DCFCE7", "row_delivered_fg": "#166534",
        "row_out_bg": "#FEF3C7", "row_out_fg": "#92400E",
    },
}


def _apply_logistics_theme(font_family: str) -> None:
    """CustomTkinter varsayılan mavi temasını ve Roboto fontunu Bakır/Obsidyen + Bahnschrift kimliğiyle değiştirir."""
    ctk.set_default_color_theme("blue")
    t = ctk.ThemeManager.theme
    t["CTkFont"] = {"family": font_family, "size": 13, "weight": "normal"}
    t["CTk"]["fg_color"] = ["#F5F1EB", "#141210"]
    t["CTkToplevel"]["fg_color"] = ["#F5F1EB", "#141210"]
    t["CTkFrame"]["fg_color"] = ["#FFFFFF", "#231F1C"]
    t["CTkFrame"]["top_fg_color"] = ["#FBF7F0", "#2E2824"]
    t["CTkFrame"]["border_color"] = ["#DED6CA", "#443C36"]
    t["CTkButton"]["fg_color"] = ["#C2410C", "#EA580C"]
    t["CTkButton"]["hover_color"] = ["#9A3412", "#C2410C"]
    t["CTkButton"]["border_color"] = ["#DED6CA", "#443C36"]
    t["CTkButton"]["text_color"] = ["#FFFFFF", "#FAF7F2"]
    t["CTkEntry"]["fg_color"] = ["#FFFDF9", "#1B1815"]
    t["CTkEntry"]["border_color"] = ["#D4C9BC", "#524942"]
    t["CTkEntry"]["text_color"] = ["#1C1917", "#FAF7F2"]
    t["CTkEntry"]["placeholder_text_color"] = ["#8C8177", "#8C8177"]
    t["CTkComboBox"]["fg_color"] = ["#FFFDF9", "#1B1815"]
    t["CTkComboBox"]["border_color"] = ["#D4C9BC", "#524942"]
    t["CTkComboBox"]["button_color"] = ["#C2410C", "#EA580C"]
    t["CTkComboBox"]["button_hover_color"] = ["#9A3412", "#C2410C"]
    t["CTkComboBox"]["text_color"] = ["#1C1917", "#FAF7F2"]
    t["CTkOptionMenu"]["fg_color"] = ["#C2410C", "#EA580C"]
    t["CTkOptionMenu"]["button_color"] = ["#9A3412", "#C2410C"]
    t["CTkOptionMenu"]["button_hover_color"] = ["#7C2D12", "#9A3412"]
    t["CTkOptionMenu"]["text_color"] = ["#FFFFFF", "#FAF7F2"]
    t["CTkCheckBox"]["fg_color"] = ["#C2410C", "#EA580C"]
    t["CTkCheckBox"]["hover_color"] = ["#9A3412", "#C2410C"]
    t["CTkCheckBox"]["border_color"] = ["#A89F96", "#6B6259"]
    t["CTkCheckBox"]["text_color"] = ["#1C1917", "#FAF7F2"]
    t["CTkSwitch"]["progress_color"] = ["#C2410C", "#EA580C"]
    t["CTkRadioButton"]["fg_color"] = ["#C2410C", "#EA580C"]
    t["CTkProgressBar"]["fg_color"] = ["#E5DDD2", "#3A332E"]
    t["CTkProgressBar"]["progress_color"] = ["#C2410C", "#EA580C"]
    t["CTkSegmentedButton"]["fg_color"] = ["#E8E0D5", "#2E2824"]
    t["CTkSegmentedButton"]["selected_color"] = ["#C2410C", "#EA580C"]
    t["CTkSegmentedButton"]["selected_hover_color"] = ["#9A3412", "#C2410C"]
    t["CTkSegmentedButton"]["unselected_color"] = ["#E8E0D5", "#2E2824"]
    t["CTkSegmentedButton"]["unselected_hover_color"] = ["#DBD1C3", "#3D3530"]
    t["CTkSegmentedButton"]["text_color"] = ["#1C1917", "#FAF7F2"]
    t["CTkTextbox"]["fg_color"] = ["#FFFDF9", "#1B1815"]
    t["CTkTextbox"]["border_color"] = ["#D4C9BC", "#524942"]
    t["CTkTextbox"]["text_color"] = ["#1C1917", "#FAF7F2"]
    t["CTkScrollbar"]["button_color"] = ["#C9BEB0", "#524942"]
    t["CTkScrollbar"]["button_hover_color"] = ["#B0A394", "#6E635A"]
    t["DropdownMenu"]["fg_color"] = ["#FFFDF9", "#231F1C"]
    t["DropdownMenu"]["hover_color"] = ["#F3E8D8", "#3B322C"]
    t["DropdownMenu"]["text_color"] = ["#1C1917", "#FAF7F2"]

ROLE_ALLOWED_VIEWS = {
    ROLE_ADMIN: ["dashboard", "radar", "quick_scan", "calendar", "period_reports", "new_shipment", "tracking", "operations", "voyages", "corporate", "cod", "claims", "analytics", "branches", "fleet", "admin"],
    ROLE_STAFF: ["dashboard", "radar", "quick_scan", "calendar", "period_reports", "new_shipment", "tracking", "operations", "voyages", "corporate", "cod", "claims", "analytics"],
    ROLE_COURIER: ["courier_panel", "cod", "tracking"],
}


def check_internet_tiles(timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection(("tile.openstreetmap.org", 443), timeout=timeout):
            return True
    except OSError:
        return False


def get_palette() -> Dict[str, str]:
    return PALETTE["Dark"] if ctk.get_appearance_mode() == "Dark" else PALETTE["Light"]


class CargoApp(ctk.CTk):
    def __init__(self, db_path: Optional[str] = None):
        global UI_FONT
        _apply_logistics_theme(UI_FONT)
        super().__init__()
        ctk.set_appearance_mode("Dark")
        avail_fonts = set(tkfont.families())
        for cand in ("Bahnschrift", "Trebuchet MS", "Candara", "DejaVu Sans"):
            if cand in avail_fonts:
                UI_FONT = cand
                break
        _apply_logistics_theme(UI_FONT)

        self.db = DatabaseManager(db_path) if db_path else DatabaseManager()
        self._primary_db = self.db
        self._demo_db: Optional[DatabaseManager] = None
        self.is_demo_mode: bool = False
        self.ent = EnterpriseManager(self.db)
        self.current_user: Optional[Dict[str, Any]] = None
        self.current_view = "dashboard"
        self.selected_op_kargo_id: Optional[int] = None
        self.selected_courier_kargo_id: Optional[int] = None
        self.selected_branch_id: Optional[int] = None
        self.selected_vehicle_id: Optional[int] = None
        self.selected_user_id: Optional[int] = None
        self.last_queried_tracking: Optional[str] = None
        self.op_only_delayed = False
        self._stop_city_map: Dict[str, str] = {}
        self._prefer_live_map = True
        self._map_online_cache: Optional[bool] = None
        self._notif_window: Optional[ctk.CTkToplevel] = None
        self._trk_render_seq: int = 0

        # Performans, yerel önbellek (LocalStorage), /api/health uyanık tutma & ekran yöneticileri
        self.assets = AssetManager()
        self.debouncer = Debouncer()
        self.bg_runner = BackgroundRunner(max_workers=3)
        self.fig_registry = FigureRegistry()
        self.win_mgr = WindowDisplayManager(self, self.debouncer)
        self.local_store = LocalTrackingStore(os.path.join(BASE_DIR, "assets", "recent_tracking_cache.json"), max_items=10)
        self.health_svc = HealthKeepAliveService(
            port=18741,
            tracking_lookup=lambda tn: self.db.get_tracking_bundle_cached(tn),
        )
        self._view_cache: Dict[str, ctk.CTkFrame] = {}
        self._view_meta: Dict[str, Tuple[int, str, str]] = {}
        self._badge_cache_ver: int = -1
        self._op_paginator: Optional[TablePaginator] = None
        self._op_filtered_rows: List[Dict[str, Any]] = []

        self._refresh_window_title()
        self.win_mgr.apply_initial_geometry(0.88)
        self.win_mgr.sync_theme_bg(get_palette()["bg"], is_dark=True)
        self._clock_tick_count = 0
        self._clock_after_id: Optional[str] = None
        self._health_ping_after_id: Optional[str] = None

        # Kapanışta son 5 günün otomatik SQLite yedeğini al
        self.protocol("WM_DELETE_WINDOW", self._on_app_close)

        # Klavye kısayolları (Rol tabanlı yetki kontrolü + Ctrl+K Komut Paleti + F11/Esc Tam Ekran)
        self.bind("<F2>", self._shortcut_new_shipment)
        self.bind("<F3>", self._shortcut_tracking)
        self.bind("<Control-f>", self._shortcut_search)
        self.bind("<Control-F>", self._shortcut_search)
        self.bind("<Control-k>", lambda _e: self._open_command_palette())
        self.bind("<Control-K>", lambda _e: self._open_command_palette())
        self.bind("<F11>", self.win_mgr.toggle_fullscreen)
        self.bind("<Escape>", self.win_mgr.exit_fullscreen)

        self.root_container = ctk.CTkFrame(self, fg_color="transparent")
        self.root_container.pack(fill="both", expand=True)
        # 0ms İlk Ekran: ağır arka plan servislerini beklemeden giriş + hızlı sorgulama ekranını anında bas
        self.show_login_screen()
        self._start_live_monitor()
        self.after(60, self._apply_app_icon)
        self.after(80, self._init_background_services)

    def _init_background_services(self) -> None:
        """Hafif /api/health (200 OK) servisini arka planda başlatır ve 10 dk'da bir sessiz ping planlar."""
        def _start() -> None:
            self.health_svc.start()
            self.health_svc.ping_health()

        self.bg_runner.submit(self, _start)
        self._schedule_health_ping()

    def _schedule_health_ping(self) -> None:
        """Uygulama açık olduğu sürece her 10 dakikada bir (600.000 ms) /api/health'e sessiz ping atar."""
        try:
            self._health_ping_after_id = self.after(600_000, self._run_health_ping_cycle)
        except Exception:
            pass

    def _run_health_ping_cycle(self) -> None:
        self.bg_runner.submit(self, self.health_svc.ping_health)
        self._schedule_health_ping()

    def _open_command_palette(self) -> None:
        from ops_tools_ui import open_command_palette
        open_command_palette(self)

    def _open_desi_calculator(self) -> None:
        from smart_ui import open_desi_calculator_dialog
        open_desi_calculator_dialog(self)

    def _open_change_password(self) -> None:
        from polish_ui import open_change_password_dialog
        open_change_password_dialog(self)

    def _open_lock_screen(self) -> None:
        from polish_ui import open_lock_screen_dialog
        open_lock_screen_dialog(self)

    def _apply_app_icon(self) -> None:
        try:
            res_dir = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
            ico = os.path.join(res_dir, "karagoz_logo.ico")
            if not os.path.exists(ico):
                from polish_core import generate_karagoz_icon
                ico = generate_karagoz_icon(os.path.dirname(os.path.abspath(__file__)))
            if os.path.exists(ico):
                self.iconbitmap(ico)
        except Exception:
            pass

    def _start_live_monitor(self) -> None:
        try:
            if hasattr(self, "live_clock_lbl") and self.live_clock_lbl.winfo_exists():
                self.live_clock_lbl.configure(text=f"🕒 {datetime.now():%d.%m.%Y %H:%M:%S}")
            self._clock_tick_count += 1
            if self.current_user and self._clock_tick_count % 60 == 0:
                self._update_delayed_badge()
            self._clock_after_id = self.after(1000, self._start_live_monitor)
        except Exception:
            pass

    def _on_app_close(self) -> None:
        for aid in (self._clock_after_id, self._health_ping_after_id):
            if aid:
                try:
                    self.after_cancel(aid)
                except Exception:
                    pass
        self.debouncer.cancel_all(self)
        self.fig_registry.close_all()
        try:
            self.health_svc.stop()
        except Exception:
            pass
        self.bg_runner.shutdown()
        try:
            self._primary_db.auto_backup_on_exit(keep_days=5)
        except Exception:
            pass
        for db_inst in (self._demo_db, self._primary_db):
            if db_inst is not None:
                try:
                    db_inst.close_all_connections()
                except Exception:
                    pass
        self.destroy()

    def _set_busy(self, text: str = "") -> None:
        try:
            if hasattr(self, "busy_lbl") and self.busy_lbl.winfo_exists():
                self.busy_lbl.configure(text=f"⏳ {text}" if text else "")
        except Exception:
            pass

    def run_async_export(self, status_text: str, work_fn: Any, on_done: Any, err_title: str = "İşlem Hatası") -> None:
        """PDF/Excel/CSV gibi ağır işlemleri arayüzü dondurmadan arka planda yürütür."""
        self._set_busy(status_text)

        def _on_err(exc: Exception) -> None:
            if isinstance(exc, PermissionError):
                messagebox.showerror("Dosya Açık", "Hedef dosya başka bir uygulamada açık. Kapatıp tekrar deneyiniz.")
            else:
                messagebox.showerror(err_title, f"İşlem tamamlanamadı:\n{exc}")

        self.bg_runner.submit(
            self,
            work_fn,
            on_success=on_done,
            on_error=_on_err,
            on_finally=lambda: self._set_busy(""),
        )

    def _invalidate_all_views(self) -> None:
        self.fig_registry.close_all()
        self.win_mgr.unregister_resize_listener("dashboard")
        self.win_mgr.unregister_resize_listener("auth")
        for fr in list(self._view_cache.values()):
            try:
                if fr.winfo_exists():
                    fr.destroy()
            except Exception:
                pass
        self._view_cache.clear()
        self._view_meta.clear()
        self._badge_cache_ver = -1

    def _shortcut_new_shipment(self, _e: Any = None) -> None:
        if not self.current_user:
            return
        if "new_shipment" in ROLE_ALLOWED_VIEWS.get(self.current_user["rol"], []):
            self.navigate("new_shipment")

    def _shortcut_tracking(self, _e: Any = None) -> None:
        if not self.current_user:
            return
        if "tracking" in ROLE_ALLOWED_VIEWS.get(self.current_user["rol"], []):
            self.navigate("tracking")

    def _shortcut_search(self, _e: Any = None) -> None:
        if not self.current_user:
            return
        role = self.current_user["rol"]
        search_map = {
            "operations": "op_search",
            "tracking": "trk_entry",
            "branches": "br_search",
            "fleet": "fl_search",
            "admin": "aud_search",
        }
        attr = search_map.get(self.current_view)
        if attr and hasattr(self, attr):
            wdg = getattr(self, attr)
            if wdg.winfo_exists():
                wdg.focus_set()
                return
        if "operations" in ROLE_ALLOWED_VIEWS.get(role, []):
            self.navigate("operations")
            if hasattr(self, "op_search") and self.op_search.winfo_exists():
                self.op_search.focus_set()
        elif "tracking" in ROLE_ALLOWED_VIEWS.get(role, []):
            self.navigate("tracking")
            if hasattr(self, "trk_entry") and self.trk_entry.winfo_exists():
                self.trk_entry.focus_set()

    # -------------------------------------------------------------------------
    # ORTAK UI YARDIMCILARI
    # -------------------------------------------------------------------------
    def palette(self) -> Dict[str, str]:
        return get_palette()

    def _refresh_window_title(self) -> None:
        self.ui_font = UI_FONT
        firma = self.db.get_settings().get("firma_adi", "KARAGÖZ EXPRESS")
        self.title(f"{firma} | Lojistik & Kargo Takip Sistemi")

    @staticmethod
    def _clear(widget: ctk.CTkBaseClass) -> None:
        for ch in widget.winfo_children():
            ch.destroy()

    @staticmethod
    def _card(parent: ctk.CTkBaseClass, radius: int = 14, border_color: Optional[str] = None) -> ctk.CTkFrame:
        pal = get_palette()
        return ctk.CTkFrame(parent, fg_color=pal["card"], corner_radius=radius, border_width=1, border_color=border_color or pal["border"])

    @staticmethod
    def _field(parent: ctk.CTkBaseClass, label: str, placeholder: str = "") -> ctk.CTkEntry:
        ctk.CTkLabel(parent, text=label, font=ctk.CTkFont(size=12, weight="bold"), anchor="w").pack(fill="x", padx=16, pady=(0, 3))
        ent = ctk.CTkEntry(parent, placeholder_text=placeholder, height=34)
        ent.pack(fill="x", padx=16, pady=(0, 8))
        return ent

    @staticmethod
    def _set_now(ent: ctk.CTkEntry) -> None:
        ent.delete(0, "end")
        ent.insert(0, datetime.now().strftime("%d.%m.%Y %H:%M"))

    def _style_treeview(self) -> None:
        pal = get_palette()
        st = ttk.Style()
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure("Treeview", background=pal["tree_bg"], fieldbackground=pal["tree_bg"], foreground=pal["tree_fg"], rowheight=31, borderwidth=0, font=(UI_FONT, 10))
        st.configure("Treeview.Heading", background=pal["tree_head_bg"], foreground=pal["tree_head_fg"], relief="flat", font=(UI_FONT, 10, "bold"), padding=(6, 7))
        st.map("Treeview", background=[("selected", pal["tree_sel"])], foreground=[("selected", "#FFFFFF")])

    def _build_treeview(self, parent: ctk.CTkBaseClass, columns: List[Tuple[str, str, int]], height: int = 10) -> ttk.Treeview:
        pal = get_palette()
        self._style_treeview()
        parent.grid_rowconfigure(0, weight=1)
        parent.grid_columnconfigure(0, weight=1)
        tree = ttk.Treeview(parent, columns=[c[0] for c in columns], show="headings", selectmode="browse", height=height)
        for cid, txt, wid in columns:
            tree.heading(cid, text=txt)
            tree.column(cid, width=wid, minwidth=70, anchor="w")
        tree.tag_configure("delayed", background=pal["row_delayed_bg"], foreground=pal["row_delayed_fg"])
        tree.tag_configure("delivered", background=pal["row_delivered_bg"], foreground=pal["row_delivered_fg"])
        tree.tag_configure("out", background=pal["row_out_bg"], foreground=pal["row_out_fg"])
        tree.tag_configure("even", background=pal["tree_bg"], foreground=pal["tree_fg"])
        tree.tag_configure("odd", background=pal["tree_alt"], foreground=pal["tree_fg"])
        vsb = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
        hsb = ttk.Scrollbar(parent, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
        tree.grid(row=0, column=0, sticky="nsew", padx=(8, 0), pady=(8, 0))
        vsb.grid(row=0, column=1, sticky="ns", padx=(0, 6), pady=(8, 0))
        hsb.grid(row=1, column=0, columnspan=2, sticky="ew", padx=8, pady=(0, 6))
        return tree

    def _get_vehicle_dropdown_options(self) -> List[str]:
        opts = []
        for v in self.db.get_all_vehicles():
            opts.append(f"{v['plaka']}  [{v['durum']} • {v['mevcut_yuk_kg']:.0f}/{v['max_agirlik_kg']:.0f} kg]")
        return opts or ["34 KRG 104"]

    @staticmethod
    def _extract_plate(combo_val: str) -> str:
        return combo_val.split("  [")[0].strip().upper()

    def _get_courier_names(self) -> List[str]:
        names = [c["ad_soyad"] for c in self.db.get_active_couriers() if c["aktif"]]
        for v in self.db.get_all_vehicles():
            if v["varsayilan_kurye"] and v["varsayilan_kurye"] not in names:
                names.append(v["varsayilan_kurye"])
        return names or ["Mehmet Kaya"]

    def _get_branch_names(self, include_genel: bool = False) -> List[str]:
        names = [b["sube_adi"] for b in self.db.get_all_branches(only_active=True)]
        if include_genel and "Genel Merkez" not in names:
            names.insert(0, "Genel Merkez")
        return names or ["Genel Merkez"]

    # -------------------------------------------------------------------------
    # GERÇEK GİRİŞ, KAYIT, ŞİFREMİ UNUTTUM & İZOLE DEMO MODU (AUTH_UI.PY)
    # -------------------------------------------------------------------------
    def show_login_screen(self) -> None:
        render_auth_screen(self)

    def _on_login_theme(self, value: str) -> None:
        is_dark = value == "Koyu Tema"
        ctk.set_appearance_mode("Dark" if is_dark else "Light")
        self.win_mgr.sync_theme_bg(get_palette()["bg"], is_dark=is_dark)
        self.show_login_screen()

    def _complete_login(self, user: Dict[str, Any], is_demo: bool = False) -> None:
        self.is_demo_mode = is_demo
        self.current_user = user
        self.db.log_audit(
            user,
            "Demo Modu Başlatıldı" if is_demo else "Giriş Yapıldı",
            f"{user['ad_soyad']} ({user['rol']}) {'izole demo oturumu' if is_demo else 'gerçek hesap'} ile giriş yaptı.",
        )
        self.build_main_shell()
        default_view = "courier_panel" if user["rol"] == ROLE_COURIER else "dashboard"
        self.navigate(default_view)

    def _handle_login(self) -> None:
        u, p = self.login_user_entry.get().strip(), self.login_pass_entry.get().strip()
        if not u or not p:
            self.login_error_lbl.configure(text="⚠  Lütfen kullanıcı adı/e-posta ve şifre alanlarını doldurunuz.")
            return
        user, err = self.db.authenticate_user(u, p)
        if not user:
            self.login_error_lbl.configure(text=f"⚠  {err}")
            return
        self._complete_login(user, is_demo=False)

    def enter_demo_mode(self) -> None:
        """Gerçek kullanıcı veritabanından tamamen izole kargo_takip_demo.db ile Demo Modunu açar."""
        try:
            if self._demo_db is None:
                self._demo_db = DatabaseManager(DEMO_DB_PATH)
            self.db = self._demo_db
            self.ent = EnterpriseManager(self._demo_db)
            demo_user = {
                "id": 1,
                "kullanici_adi": "demo_misafir",
                "ad_soyad": "Demo Modu (Önizleme)",
                "rol": ROLE_ADMIN,
                "bagli_sube": "81 İl Demo Ortamı",
                "eposta": "demo@karagozexpress.com.tr",
                "sehir": "İstanbul",
                "aktif": 1,
            }
            if len(self._demo_db.get_all_shipments()) < 15:
                from demo_data import load_rich_demo_data
                load_rich_demo_data(self._demo_db, demo_user)
            self._complete_login(demo_user, is_demo=True)
        except Exception as exc:
            self.db = self._primary_db
            self.ent = EnterpriseManager(self._primary_db)
            self.is_demo_mode = False
            messagebox.showerror("Demo Modu Hatası", f"Demo ortamı başlatılamadı:\n{exc}")

    def exit_demo_to_real_auth(self) -> None:
        """Demo oturumundan çıkıp gerçek kullanıcı veritabanı ile Giriş / Kayıt ekranına döner."""
        self.is_demo_mode = False
        self.current_user = None
        if self._demo_db is not None:
            try:
                self._demo_db.close_all_connections()
            except Exception:
                pass
        self.db = self._primary_db
        self.ent = EnterpriseManager(self._primary_db)
        self._refresh_window_title()
        self.show_login_screen()

    # -------------------------------------------------------------------------
    # ROL TABANLI ANA İSKELET (SIDEBAR + HEADER + CONTENT)
    # -------------------------------------------------------------------------
    def build_main_shell(self) -> None:
        self._invalidate_all_views()
        self._clear(self.root_container)
        self._refresh_window_title()
        pal = get_palette()
        role = self.current_user["rol"]
        firma = self.db.get_settings().get("firma_adi", "KARAGÖZ EXPRESS")
        self.root_container.configure(fg_color=pal["bg"])

        sidebar = ctk.CTkFrame(self.root_container, width=254, corner_radius=0, fg_color=pal["sidebar"], border_width=1, border_color=pal["border"])
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        ctk.CTkLabel(sidebar, text=f"🚚  {firma[:20]}", font=ctk.CTkFont(size=15, weight="bold"), text_color=pal["accent"], anchor="w").pack(fill="x", padx=18, pady=(20, 2))
        ctk.CTkLabel(sidebar, text="Kurumsal Lojistik Yönetimi", font=ctk.CTkFont(size=11), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=18, pady=(0, 12))

        role_badge_clr = "#EA580C" if role == ROLE_ADMIN else ("#0F766E" if role == ROLE_STAFF else "#B45309")
        uc = ctk.CTkFrame(sidebar, fg_color=pal["card_alt"], corner_radius=12, border_width=1, border_color=pal["border"])
        uc.pack(fill="x", padx=14, pady=(0, 14))
        ctk.CTkLabel(uc, text=f"👤  {self.current_user['ad_soyad']}", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").pack(fill="x", padx=12, pady=(8, 3))
        ctk.CTkLabel(uc, text=f"  {role}  ", font=ctk.CTkFont(size=10, weight="bold"), fg_color=role_badge_clr, text_color="#FFFFFF", corner_radius=6).pack(anchor="w", padx=12, pady=(0, 4))
        if self.current_user.get("bagli_sube"):
            ctk.CTkLabel(uc, text=self.current_user["bagli_sube"][:28], font=ctk.CTkFont(size=10), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=12, pady=(0, 8))

        # Alt sabit çubuğu ÖNCE pack et ki kısa ekranlarda veya DPI ölçeklemede 'Güvenli Çıkış' asla kesilmesin!
        bot = ctk.CTkFrame(sidebar, fg_color="transparent")
        bot.pack(side="bottom", fill="x", padx=12, pady=(6, 10))
        if role in (ROLE_ADMIN, ROLE_STAFF):
            ctk.CTkLabel(bot, text="DIŞA AKTARIM", font=ctk.CTkFont(size=10, weight="bold"), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=2, pady=(0, 4))
            exp_row = ctk.CTkFrame(bot, fg_color="transparent")
            exp_row.pack(fill="x", pady=(0, 8))
            exp_row.columnconfigure(0, weight=1, uniform="expb")
            exp_row.columnconfigure(1, weight=1, uniform="expb")
            ctk.CTkButton(exp_row, text="📗 Excel", height=32, corner_radius=9, fg_color="#0F766E", hover_color="#115E59",
                          font=ctk.CTkFont(size=11, weight="bold"), command=self._export_excel_dialog).grid(row=0, column=0, sticky="ew", padx=(0, 3))
            ctk.CTkButton(exp_row, text="📄 CSV", height=32, corner_radius=9, fg_color="#B45309", hover_color="#92400E",
                          font=ctk.CTkFont(size=11, weight="bold"), command=self._export_csv_dialog).grid(row=0, column=1, sticky="ew", padx=(3, 0))

        ctk.CTkLabel(bot, text="GÖRÜNÜM TEMASI", font=ctk.CTkFont(size=10, weight="bold"), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=2, pady=(0, 4))
        sw = ctk.CTkSegmentedButton(bot, values=["Koyu", "Açık"], command=self._on_main_theme_change)
        sw.set("Koyu" if ctk.get_appearance_mode() == "Dark" else "Açık")
        sw.pack(fill="x", pady=(0, 8))

        ctk.CTkButton(bot, text="🚪  Güvenli Çıkış", height=34, corner_radius=9, fg_color="transparent", border_width=1,
                      border_color=pal["danger"], text_color=pal["danger"], hover_color=pal["danger_bg"],
                      font=ctk.CTkFont(size=12, weight="bold"), command=self._logout).pack(fill="x")
        ctk.CTkLabel(bot, text="F2 Yeni • F3 Takip • Ctrl+K • F11 Tam Ekran", font=ctk.CTkFont(size=9), text_color=pal["text_muted"]).pack(pady=(5, 0))

        # Rol bazlı menü öğeleri (kaydırılabilir menü konteyneri — alt çubuktan kalan alanın tamamını alır)
        nav_catalog = [
            ("dashboard", "📊   Ana Panel"),
            ("radar", "🛰️   Canlı Filo Radarı"),
            ("quick_scan", "⚡   Hızlı Okut-Geç"),
            ("calendar", "📅   Lojistik Takvimi"),
            ("period_reports", "📑   Dönemsel Raporlar"),
            ("new_shipment", "📦   Yeni Kargo Oluştur"),
            ("courier_panel", "🛵   Zimmetli Kargolarım"),
            ("tracking", "🧭   Kargo Sorgulama & Rota"),
            ("operations", "🚚   Operasyon & Liste"),
            ("voyages", "📋   Sefer & Manifesto"),
            ("corporate", "🏛️   Kurumsal Cari"),
            ("cod", "💵   Kapıda Ödeme (COD)"),
            ("claims", "🛡️   Hasar, İade & Tazminat"),
            ("analytics", "📈   Analiz, SLA & Hedef"),
            ("branches", "🏢   Şube & Aktarma"),
            ("fleet", "🚛   Araç Filosu & Kurye"),
            ("admin", "⚙️   Admin Paneli"),
        ]
        allowed = ROLE_ALLOWED_VIEWS.get(role, ["tracking"])
        nav_scroll = ctk.CTkScrollableFrame(sidebar, fg_color="transparent")
        nav_scroll.pack(fill="both", expand=True, padx=6, pady=(0, 4))
        self.nav_buttons: Dict[str, ctk.CTkButton] = {}
        for key, lbl in nav_catalog:
            if key not in allowed:
                continue
            b = ctk.CTkButton(nav_scroll, text=lbl, anchor="w", height=34, corner_radius=9, font=ctk.CTkFont(size=12, weight="bold"),
                              fg_color="transparent", text_color=pal["text"], hover_color=pal["card_alt"], command=lambda k=key: self.navigate(k))
            b.pack(fill="x", padx=6, pady=2)
            self.nav_buttons[key] = b

        right = ctk.CTkFrame(self.root_container, fg_color=pal["bg"], corner_radius=0)
        right.pack(side="right", fill="both", expand=True)

        # Demo Modu aktifse üstte belirgin Demo Şeridi ve Gerçek Hesaba Geçiş butonu göster
        if self.is_demo_mode:
            demo_bar = ctk.CTkFrame(
                right, height=38, corner_radius=0,
                fg_color="#78350F" if ctk.get_appearance_mode() == "Dark" else "#FEF3C7",
                border_width=1, border_color=pal["warning"],
            )
            demo_bar.pack(fill="x")
            demo_bar.pack_propagate(False)
            demo_fg = "#FEF3C7" if ctk.get_appearance_mode() == "Dark" else "#78350F"
            ctk.CTkLabel(
                demo_bar, text="  🎮 DEMO MODU  ", font=ctk.CTkFont(size=10, weight="bold"),
                fg_color="#D97706", text_color="#FFFFFF", corner_radius=6,
            ).pack(side="left", padx=(16, 8), pady=7)
            ctk.CTkLabel(
                demo_bar,
                text="İzole örnek 81 il veritabanında önizleme oturumundasınız — gerçek hesaplarınız etkilenmez.",
                font=ctk.CTkFont(size=11, weight="bold"), text_color=demo_fg,
            ).pack(side="left")
            ctk.CTkButton(
                demo_bar, text="🔐 Gerçek Hesaba Geç", width=152, height=26, corner_radius=8,
                fg_color=pal["accent"], hover_color=pal["accent_hover"], text_color="#FFFFFF",
                font=ctk.CTkFont(size=11, weight="bold"), command=self.exit_demo_to_real_auth,
            ).pack(side="right", padx=14, pady=5)

        hdr = ctk.CTkFrame(right, height=64, corner_radius=0, fg_color=pal["surface"], border_width=1, border_color=pal["border"])
        hdr.pack(fill="x")
        hdr.pack_propagate(False)
        tw = ctk.CTkFrame(hdr, fg_color="transparent")
        tw.pack(side="left", padx=(14, 6), pady=8)
        self.header_title = ctk.CTkLabel(tw, text="", font=ctk.CTkFont(size=16, weight="bold"), anchor="w")
        self.header_title.pack(anchor="w")
        self.header_sub = ctk.CTkLabel(tw, text="", font=ctk.CTkFont(size=10), text_color=pal["text_muted"], anchor="w")
        self.header_sub.pack(anchor="w")

        hr = ctk.CTkFrame(hdr, fg_color="transparent")
        hr.pack(side="right", padx=8)
        self.busy_lbl = ctk.CTkLabel(hr, text="", font=ctk.CTkFont(size=10, weight="bold"), text_color=pal["accent"])
        self.busy_lbl.pack(side="left", padx=(0, 4))
        self.live_clock_lbl = ctk.CTkLabel(hr, text=f"🕒 {datetime.now():%d.%m.%Y %H:%M:%S}", font=ctk.CTkFont(size=10, weight="bold"), text_color=pal["text_muted"])
        self.live_clock_lbl.pack(side="left", padx=(0, 5))
        ctk.CTkButton(
            hr, text="⌘ Ara", width=56, height=30, corner_radius=15,
            fg_color=pal["card_alt"], text_color=pal["text"], border_width=1, border_color=pal["border"],
            hover_color=pal["border"], font=ctk.CTkFont(size=10, weight="bold"), command=self._open_command_palette,
        ).pack(side="left", padx=(0, 3))
        ctk.CTkButton(
            hr, text="📐 Desi", width=62, height=30, corner_radius=15,
            fg_color=pal["secondary"], hover_color=pal["secondary_hover"],
            font=ctk.CTkFont(size=10, weight="bold"), command=self._open_desi_calculator,
        ).pack(side="left", padx=(0, 3))
        if not self.is_demo_mode:
            ctk.CTkButton(
                hr, text="🔑 Şifre", width=60, height=30, corner_radius=15,
                fg_color=pal["card_alt"], text_color=pal["text"], border_width=1, border_color=pal["border"],
                hover_color=pal["border"], font=ctk.CTkFont(size=10, weight="bold"), command=self._open_change_password,
            ).pack(side="left", padx=(0, 3))
            ctk.CTkButton(
                hr, text="🔒 Kilitle", width=62, height=30, corner_radius=15,
                fg_color=pal["card_alt"], text_color=pal["accent"], border_width=1, border_color=pal["accent"],
                hover_color=pal["border"], font=ctk.CTkFont(size=10, weight="bold"), command=self._open_lock_screen,
            ).pack(side="left", padx=(0, 4))
        self.max_mode_btn = ctk.CTkButton(
            hr, text="🗖 Tam Pencere", width=96, height=30, corner_radius=15,
            fg_color=pal["card_alt"], text_color=pal["text"], border_width=1, border_color=pal["border"],
            hover_color=pal["border"], font=ctk.CTkFont(size=10, weight="bold"), command=self.win_mgr.toggle_maximized,
        )
        self.max_mode_btn.pack(side="left", padx=(0, 3))
        self.fs_mode_btn = ctk.CTkButton(
            hr, text="⛶ Tam Ekran", width=86, height=30, corner_radius=15,
            fg_color=pal["card_alt"], text_color=pal["secondary"], border_width=1, border_color=pal["secondary"],
            hover_color=pal["border"], font=ctk.CTkFont(size=10, weight="bold"), command=self.win_mgr.toggle_fullscreen,
        )
        self.fs_mode_btn.pack(side="left", padx=(0, 4))
        self.win_mgr.bind_buttons(self.max_mode_btn, self.fs_mode_btn)

        self.notif_bell_btn = ctk.CTkButton(
            hr, text="🔔 0", width=56, height=30, corner_radius=15,
            fg_color=pal["danger"], hover_color="#B91C1C",
            font=ctk.CTkFont(size=10, weight="bold"), command=self._open_notifications_center,
        )
        self.notif_bell_btn.pack(side="left", padx=(0, 3))
        self.delayed_alert_btn = ctk.CTkButton(hr, text="", height=30, corner_radius=15, font=ctk.CTkFont(size=10, weight="bold"), command=self._jump_to_delayed)
        if role in (ROLE_ADMIN, ROLE_STAFF):
            self.delayed_alert_btn.pack(side="left", padx=(0, 4))
        ctk.CTkButton(
            hr, text="↻", width=32, height=30, corner_radius=9, fg_color=pal["card_alt"], text_color=pal["text"],
            border_width=1, border_color=pal["border"], hover_color=pal["border"], font=ctk.CTkFont(size=12, weight="bold"),
            command=lambda: self.navigate(self.current_view, force=True),
        ).pack(side="left", padx=(0, 4))
        ctk.CTkButton(
            hr, text="🚪 Çıkış Yap", width=82, height=30, corner_radius=9,
            fg_color="transparent", border_width=1, border_color=pal["danger"],
            text_color=pal["danger"], hover_color=pal["danger_bg"],
            font=ctk.CTkFont(size=10, weight="bold"), command=self._logout,
        ).pack(side="left")

        self.view_host = ctk.CTkFrame(right, fg_color=pal["bg"], corner_radius=0)
        self.view_host.pack(fill="both", expand=True)
        self.content_area = self.view_host

    def _update_delayed_badge(self, force: bool = False) -> None:
        if not self.current_user:
            return
        cur_ver = self.db.data_version
        if not force and self._badge_cache_ver == cur_ver:
            return
        self._badge_cache_ver = cur_ver
        user_snap = dict(self.current_user)

        def _compute() -> Tuple[int, int]:
            from analytics import collect_system_notifications
            acnt = len(collect_system_notifications(self.db, user_snap))
            dcnt = 0 if user_snap["rol"] == ROLE_COURIER else self.db.get_dashboard_stats()["delayed_count"]
            return acnt, dcnt

        def _apply(res: Tuple[int, int]) -> None:
            if not self.current_user:
                return
            acnt, cnt = res
            pal = get_palette()
            if hasattr(self, "notif_bell_btn") and self.notif_bell_btn.winfo_exists():
                self.notif_bell_btn.configure(
                    text=f"🔔 {acnt}",
                    fg_color=pal["danger"] if acnt > 0 else pal["success"],
                    hover_color="#B91C1C" if acnt > 0 else "#047857",
                )
            if self.current_user["rol"] == ROLE_COURIER:
                return
            if hasattr(self, "delayed_alert_btn") and self.delayed_alert_btn.winfo_exists():
                if cnt > 0:
                    self.delayed_alert_btn.configure(text=f"⚠ {cnt} Gecikmiş", fg_color=pal["danger"], hover_color="#B91C1C", state="normal")
                else:
                    self.delayed_alert_btn.configure(text="✔ Gecikme Yok", fg_color=pal["success"], state="disabled")

        self.bg_runner.submit(self, _compute, on_success=_apply)

    def _open_notifications_center(self) -> None:
        """Gecikmiş gönderiler, yüksek riskli rotalar, teslim edilemeyenler ve bakım/kapasite uyarıları."""
        if self._notif_window and self._notif_window.winfo_exists():
            self._notif_window.focus_set()
            return
        pal = get_palette()
        from analytics import collect_system_notifications
        alerts = collect_system_notifications(self.db, self.current_user)
        win = ctk.CTkToplevel(self)
        self._notif_window = win
        win.title(f"Bildirim Merkezi ({len(alerts)} Aktif Uyarı)")
        win.geometry("760x540")
        win.configure(fg_color=pal["bg"])
        win.transient(self)

        top = ctk.CTkFrame(win, fg_color=pal["surface"], corner_radius=0, height=56)
        top.pack(fill="x")
        top.pack_propagate(False)
        ctk.CTkLabel(top, text=f"🔔  Sistem Bildirim Merkezi — {len(alerts)} Aktif Uyarı",
                     font=ctk.CTkFont(size=16, weight="bold"), text_color=pal["text"]).pack(side="left", padx=18, pady=12)
        ctk.CTkButton(top, text="Kapat", width=80, height=30, fg_color=pal["card_alt"], text_color=pal["text"], command=win.destroy).pack(side="right", padx=14)

        sc = ctk.CTkScrollableFrame(win, fg_color="transparent")
        sc.pack(fill="both", expand=True, padx=14, pady=12)

        if not alerts:
            ctk.CTkLabel(sc, text="✔  Şu anda sistemde kritik uyarı bulunmamaktadır.", font=ctk.CTkFont(size=14, weight="bold"), text_color=pal["success"]).pack(pady=40)
            return

        role_allowed = ROLE_ALLOWED_VIEWS.get(self.current_user["rol"], [])
        for al in alerts:
            is_crit = al["seviye"] == "Kritik"
            b_clr = pal["danger"] if is_crit else pal["warning"]
            card = ctk.CTkFrame(sc, fg_color=pal["danger_bg"] if is_crit else pal["card"], corner_radius=12, border_width=1, border_color=b_clr)
            card.pack(fill="x", pady=5)
            left = ctk.CTkFrame(card, fg_color="transparent")
            left.pack(side="left", fill="x", expand=True, padx=14, pady=10)
            ctk.CTkLabel(left, text=f"[{al['kategori'].upper()}]  {al['baslik']}", font=ctk.CTkFont(size=12, weight="bold"),
                         text_color=b_clr, anchor="w").pack(fill="x")
            ctk.CTkLabel(left, text=al["detay"], font=ctk.CTkFont(size=11), text_color=pal["text"], anchor="w", justify="left", wraplength=540).pack(fill="x", pady=(2, 0))

            if al["hedef"] == "tracking" and al["takip_no"]:
                ctk.CTkButton(card, text="İncele", width=78, height=30, fg_color=b_clr, text_color="#FFFFFF" if is_crit else "#0F172A",
                              command=lambda tn=al["takip_no"], w=win: (w.destroy(), self.open_tracking_for(tn))).pack(side="right", padx=12)
            elif al["hedef"] == "fleet" and "fleet" in role_allowed:
                ctk.CTkButton(card, text="Filo", width=78, height=30, fg_color=pal["accent"],
                              command=lambda w=win: (w.destroy(), self.navigate("fleet"))).pack(side="right", padx=12)
            elif al["hedef"] == "calendar" and "calendar" in role_allowed:
                ctk.CTkButton(card, text="Takvim", width=78, height=30, fg_color=pal["warning"], text_color="#0F172A",
                              command=lambda w=win: (w.destroy(), self.navigate("calendar"))).pack(side="right", padx=12)
            elif al["hedef"] == "analytics" and "analytics" in role_allowed:
                ctk.CTkButton(card, text="Hedefler", width=82, height=30, fg_color=pal["secondary"],
                              command=lambda w=win: (w.destroy(), self.navigate("analytics"))).pack(side="right", padx=12)

    def _jump_to_delayed(self) -> None:
        self.op_only_delayed = True
        self.navigate("operations")
        if hasattr(self, "op_status_filter") and self.op_status_filter.winfo_exists():
            self._filter_only_delayed()

    def _on_main_theme_change(self, value: str) -> None:
        is_dark = value == "Koyu"
        ctk.set_appearance_mode("Dark" if is_dark else "Light")
        self.win_mgr.sync_theme_bg(get_palette()["bg"], is_dark=is_dark)
        cur = self.current_view
        self.build_main_shell()
        self.navigate(cur, force=True)

    def _logout(self) -> None:
        if self.is_demo_mode:
            if messagebox.askyesno("Demo Modundan Çıkış", "Demo oturumundan çıkıp gerçek Giriş / Kayıt ekranına dönmek istiyor musunuz?"):
                self.exit_demo_to_real_auth()
            return
        if messagebox.askyesno("Çıkış Onayı", "Oturumu tamamen kapatıp giriş ekranına dönmek istiyor musunuz?"):
            self.db.log_audit(self.current_user, "Çıkış Yapıldı", f"{self.current_user['ad_soyad']} oturumu kapattı.")
            self.current_user = None
            self.show_login_screen()

    def navigate(self, view_name: str, force: bool = False) -> None:
        role = self.current_user["rol"]
        allowed = ROLE_ALLOWED_VIEWS.get(role, ["tracking"])
        if view_name not in allowed:
            messagebox.showwarning("Yetkisiz Erişim", "Mevcut kullanıcı rolünüz bu ekrana erişim yetkisine sahip değildir.")
            return

        self.current_view = view_name
        pal = get_palette()
        for k, b in self.nav_buttons.items():
            b.configure(fg_color=pal["accent"] if k == view_name else "transparent", text_color="#FFFFFF" if k == view_name else pal["text"])
        self._update_delayed_badge(force=force)

        def _lazy_radar() -> None:
            from polish_ui import render_live_radar_view
            render_live_radar_view(self.content_area, self)

        def _lazy_quick_scan() -> None:
            from ops_tools_ui import render_quick_scan_station
            render_quick_scan_station(self.content_area, self)

        def _lazy_calendar() -> None:
            from planning_reports_ui import render_calendar_view
            render_calendar_view(self.content_area, self)

        def _lazy_period_reports() -> None:
            from planning_reports_ui import render_period_reports_view
            render_period_reports_view(self.content_area, self)

        def _lazy_voyages() -> None:
            from enterprise_ui import render_voyages_view
            render_voyages_view(self, get_palette())

        def _lazy_corporate() -> None:
            from enterprise_ui import render_corporate_view
            render_corporate_view(self, get_palette())

        def _lazy_cod() -> None:
            from enterprise_ui import render_cod_view
            render_cod_view(self, get_palette())

        def _lazy_claims() -> None:
            from enterprise_ui import render_claims_view
            render_claims_view(self, get_palette())

        meta = {
            "dashboard": ("Ana Panel (Yönetici Özeti)", "Görsel lojistik özeti, anlık kargo metrikleri ve şehir yoğunluğu", self.render_dashboard),
            "radar": ("Türkiye Geneli Canlı Filo & 81 İl Radarı", "Gerçek 81 il sınırlı GeoJSON haritada tüm aktif kargo ve araçların anlık takibi", _lazy_radar),
            "quick_scan": ("Şube Hızlı Okut-Geç İstasyonu", "Seri Barkod/QR kabul-sevkiyat, tek tuşla toplu şube/araç güncelleme ve sesli onay", _lazy_quick_scan),
            "calendar": ("Lojistik Takvimi & Araç Bakım Planı", "Aylık ETA takvimi, sefer kalkışları ve yaklaşan muayene/sigorta/bakım hatırlatmaları", _lazy_calendar),
            "period_reports": ("Dönemsel & Bölgesel Rapor Merkezi", "Tarih aralığı, 7 coğrafi bölge ve ödeme türüne göre finansal & operasyonel raporlar", _lazy_period_reports),
            "new_shipment": ("Yeni Kargo Oluştur", "81 il Haversine mesafe, otomatik takip numarası, tarife ve araç kapasite kontrolü", self.render_new_shipment),
            "courier_panel": ("Kurye Teslimat Paneli", "Üzerinize zimmetli kargoları teslim kodu, dijital imza veya gerekçe ile sonuçlandırın", self.render_courier_panel),
            "tracking": ("Kargo Sorgulama & Rota Takibi", "Saliselik RAM önbellek, yerel geçmiş ön yükleme, 81 il haritası ve müşteri takip kartı", self.render_tracking),
            "operations": ("Operasyon & Kargo Listesi", "250ms arama, sayfalı hızlı liste, 4'lü etiket, KDV'li fatura ve müşteri takip kartı", self.render_operations),
            "voyages": ("Sefer ve Manifesto Yönetimi", "Aynı güzergâhtaki paketleri tek seferde birleştirme, toplu durum güncelleme ve PDF Manifesto", _lazy_voyages),
            "corporate": ("Kurumsal Müşteri Carisi", "E-ticaret anlaşmalı indirim oranları, aylık gönderi toplamı, tahsilat ve PDF Hesap Ekstresi", _lazy_corporate),
            "cod": ("Kapıda Ödeme (COD) Mutabakatı", "Kuryede → Şubede → Göndericiye Aktarıldı finansal takip ve nakit/kart mutabakatı", _lazy_cod),
            "claims": ("Hasar, İade ve Tazminat Yönetimi", "2. dağıtım planlama, tek tıkla iade kargosu ve fotoğraflı hasar/kayıp tazminat takibi", _lazy_claims),
            "analytics": ("Gecikme Tahmini, SLA, Net Kâr & KPI Hedefleri", "Risk skorlaması, şube/kurye hedefleri, hareketsiz kargo dedektörü ve kârlılık analizi", self.render_analytics),
            "branches": ("Şube ve Aktarma Merkezi Yönetimi", "81 il genelinde şube/aktarma merkezleri, adres, telefon ve günlük araç çıkış saatleri", self.render_branches),
            "fleet": ("Araç Filosu ve Kurye Yönetimi", "Plaka, araç tipi, ağırlık/desi kapasitesi, bakım durumu ve kurye performans özeti", self.render_fleet),
            "admin": ("Yönetici (Admin) Kontrol Paneli", "Kullanıcı/rol yönetimi, denetim kayıtları, ayarlar/tarifeler, yedekleme ve çöp kutusu", self.render_admin_panel),
        }
        title, sub, fn = meta[view_name]
        self.header_title.configure(text=title)
        self.header_sub.configure(text=sub)

        # Önbellek kontrolü: veri sürümü, tema ve kullanıcı değişmediyse ekranı sıfırdan çizme!
        for fr in self._view_cache.values():
            try:
                if fr.winfo_exists():
                    fr.pack_forget()
            except Exception:
                pass

        sig = (self.db.data_version, ctk.get_appearance_mode(), self.current_user["kullanici_adi"])
        cached = self._view_cache.get(view_name)
        if not force and cached is not None and cached.winfo_exists() and self._view_meta.get(view_name) == sig:
            self.content_area = cached
            cached.pack(fill="both", expand=True)
            return

        # Eski görünümün Matplotlib figürlerini bellekten temizle ve yeniden çiz
        self.fig_registry.close_group(view_name)
        if view_name == "dashboard":
            self.win_mgr.unregister_resize_listener("dashboard")
        if cached is not None:
            try:
                if cached.winfo_exists():
                    cached.destroy()
            except Exception:
                pass

        frame = ctk.CTkFrame(self.view_host, fg_color=pal["bg"], corner_radius=0)
        frame.pack(fill="both", expand=True)
        self._view_cache[view_name] = frame
        self._view_meta[view_name] = sig
        self.content_area = frame
        fn()

    # -------------------------------------------------------------------------
    # EKRAN 1: MODERN GÖRSEL ANA PANEL (DASHBOARD_MODERN.PY)
    # -------------------------------------------------------------------------
    def render_dashboard(self) -> None:
        from dashboard_modern import render_modern_dashboard
        render_modern_dashboard(self.content_area, self)

    # -------------------------------------------------------------------------
    # EKRAN 2: YENİ KARGO OLUŞTURMA (DİNAMİK TARİFE + ARAÇ KAPASİTE/BAKIM KONTROLÜ)
    # -------------------------------------------------------------------------
    def render_new_shipment(self) -> None:
        pal = get_palette()
        cfg = self.db.get_settings()
        scroll = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=18, pady=12)

        # Toplu Excel Gönderi Aktarım Çubuğu
        bulk_bar = self._card(scroll, radius=12)
        bulk_bar.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(bulk_bar, text="📊  Toplu Gönderi Girişi (Excel)", font=ctk.CTkFont(size=13, weight="bold"), text_color=pal["accent"]).pack(side="left", padx=14, pady=10)
        ctk.CTkButton(bulk_bar, text="📤  Excel'den Toplu Kargo Yükle", height=32, fg_color="#059669", hover_color="#047857",
                      font=ctk.CTkFont(size=12, weight="bold"), command=self._import_excel_dialog).pack(side="right", padx=(6, 14), pady=8)
        ctk.CTkButton(bulk_bar, text="📥  Excel Şablonu İndir (.xlsx)", height=32, fg_color=pal["card_alt"], text_color=pal["text"],
                      border_width=1, border_color=pal["border"], hover_color=pal["border"], command=self._download_excel_template).pack(side="right", padx=6, pady=8)

        grid = ctk.CTkFrame(scroll, fg_color="transparent")
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1, uniform="ns")
        grid.columnconfigure(1, weight=1, uniform="ns")

        # Gönderici (Kurumsal Cari Müşteri Otomatik İndirim Seçimli)
        sc = self._card(grid)
        sc.grid(row=0, column=0, padx=(0, 8), pady=(0, 12), sticky="nsew")
        ctk.CTkLabel(sc, text="📤  Gönderici Bilgileri", font=ctk.CTkFont(size=15, weight="bold"), text_color=pal["accent"], anchor="w").pack(fill="x", padx=16, pady=(14, 6))
        corps = self.ent.get_all_corporate_customers(only_active=True)
        self._ns_corp_map: Dict[str, Optional[Dict[str, Any]]] = {"Bireysel / Standart Müşteri (İndirimsiz)": None}
        for crp in corps:
            self._ns_corp_map[f"{crp['firma_adi']}  (%{crp['indirim_orani']:.0f} İndirim)"] = crp
        ctk.CTkLabel(sc, text="Kurumsal Cari Müşteri (Otomatik İndirimli Tarife)", font=ctk.CTkFont(size=11, weight="bold"), text_color=pal["secondary"], anchor="w").pack(fill="x", padx=16, pady=(0, 2))
        self.ns_corp_combo = ctk.CTkComboBox(sc, values=list(self._ns_corp_map.keys()), command=self._on_ns_corporate_select)
        self.ns_corp_combo.set("Bireysel / Standart Müşteri (İndirimsiz)")
        self.ns_corp_combo.pack(fill="x", padx=16, pady=(0, 8))
        self.ns_g_ad = self._field(sc, "Ad Soyad / Firma Adı *", "Örn. Atlas Teknoloji Ltd.")
        self.ns_g_tel = self._field(sc, "Telefon Numarası *", "Örn. 0532 123 45 67")
        gl = ctk.CTkFrame(sc, fg_color="transparent")
        gl.pack(fill="x", padx=16, pady=(0, 8))
        gl.columnconfigure(0, weight=1)
        gl.columnconfigure(1, weight=1)
        ctk.CTkLabel(gl, text="Çıkış İli *", font=ctk.CTkFont(size=12, weight="bold")).grid(row=0, column=0, sticky="w", padx=(0, 6))
        ctk.CTkLabel(gl, text="Çıkış İlçesi *", font=ctk.CTkFont(size=12, weight="bold")).grid(row=0, column=1, sticky="w", padx=(6, 0))
        self.ns_g_il = ctk.CTkComboBox(gl, values=TURKEY_SORTED_CITIES, command=lambda _v: self._recalc_preview())
        self.ns_g_il.set("İstanbul")
        self.ns_g_il.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(3, 0))
        self.ns_g_ilce = ctk.CTkEntry(gl, placeholder_text="Örn. Kadıköy")
        self.ns_g_ilce.insert(0, "Kadıköy")
        self.ns_g_ilce.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=(3, 0))
        self.ns_g_ilce.bind("<KeyRelease>", lambda _e: self._recalc_preview())
        self.ns_g_adres = self._field(sc, "Açık Adres *", "Mahalle, cadde, bina ve kapı no")

        # Alıcı
        rc = self._card(grid)
        rc.grid(row=0, column=1, padx=(8, 0), pady=(0, 12), sticky="nsew")
        ctk.CTkLabel(rc, text="📥  Alıcı Bilgileri", font=ctk.CTkFont(size=15, weight="bold"), text_color=pal["success"], anchor="w").pack(fill="x", padx=16, pady=(14, 8))
        self.ns_a_ad = self._field(rc, "Ad Soyad / Firma Adı *", "Örn. Ayşe Demir")
        self.ns_a_tel = self._field(rc, "Telefon Numarası *", "Örn. 0533 987 65 43")
        al = ctk.CTkFrame(rc, fg_color="transparent")
        al.pack(fill="x", padx=16, pady=(0, 8))
        al.columnconfigure(0, weight=1)
        al.columnconfigure(1, weight=1)
        ctk.CTkLabel(al, text="Varış İli *", font=ctk.CTkFont(size=12, weight="bold")).grid(row=0, column=0, sticky="w", padx=(0, 6))
        ctk.CTkLabel(al, text="Varış İlçesi *", font=ctk.CTkFont(size=12, weight="bold")).grid(row=0, column=1, sticky="w", padx=(6, 0))
        self.ns_a_il = ctk.CTkComboBox(al, values=TURKEY_SORTED_CITIES, command=lambda _v: self._recalc_preview())
        self.ns_a_il.set("Ankara")
        self.ns_a_il.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(3, 0))
        self.ns_a_ilce = ctk.CTkEntry(al, placeholder_text="Örn. Çankaya")
        self.ns_a_ilce.insert(0, "Çankaya")
        self.ns_a_ilce.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=(3, 0))
        self.ns_a_ilce.bind("<KeyRelease>", lambda _e: self._recalc_preview())
        self.ns_a_adres = self._field(rc, "Açık Adres *", "Mahalle, cadde, bina ve kapı no")

        # Paket & Ödeme
        pc = self._card(grid)
        pc.grid(row=1, column=0, padx=(0, 8), pady=(0, 12), sticky="nsew")
        ctk.CTkLabel(pc, text="📦  Paket, Özel Seçenekler ve Ödeme", font=ctk.CTkFont(size=15, weight="bold"), anchor="w").pack(fill="x", padx=16, pady=(14, 8))
        wd = ctk.CTkFrame(pc, fg_color="transparent")
        wd.pack(fill="x", padx=16, pady=(0, 8))
        wd.columnconfigure(0, weight=1)
        wd.columnconfigure(1, weight=1)
        ctk.CTkLabel(wd, text="Ağırlık (kg) *", font=ctk.CTkFont(size=12, weight="bold")).grid(row=0, column=0, sticky="w", padx=(0, 6))
        ctk.CTkLabel(wd, text="Desi *", font=ctk.CTkFont(size=12, weight="bold")).grid(row=0, column=1, sticky="w", padx=(6, 0))
        self.ns_agirlik = ctk.CTkEntry(wd)
        self.ns_agirlik.insert(0, "5.0")
        self.ns_agirlik.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(3, 0))
        self.ns_desi = ctk.CTkEntry(wd)
        self.ns_desi.insert(0, "6.0")
        self.ns_desi.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=(3, 0))
        self.ns_agirlik.bind("<KeyRelease>", lambda _e: self._recalc_preview())
        self.ns_desi.bind("<KeyRelease>", lambda _e: self._recalc_preview())

        calc = ctk.CTkFrame(pc, fg_color=pal["card_alt"], corner_radius=9)
        calc.pack(fill="x", padx=16, pady=(2, 10))
        ctk.CTkLabel(calc, text="Desi Hesapla (cm):", font=ctk.CTkFont(size=11)).pack(side="left", padx=(10, 6), pady=6)
        self.ns_en, self.ns_boy, self.ns_yuk = ctk.CTkEntry(calc, width=54, placeholder_text="En"), ctk.CTkEntry(calc, width=54, placeholder_text="Boy"), ctk.CTkEntry(calc, width=54, placeholder_text="Yük.")
        for e in (self.ns_en, self.ns_boy, self.ns_yuk):
            e.pack(side="left", padx=2, pady=6)
        ctk.CTkButton(calc, text="Hesapla", width=74, height=28, command=self._calc_desi_from_dims).pack(side="right", padx=8, pady=6)

        ctk.CTkLabel(pc, text="Özel Taşıma Etiketleri", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").pack(fill="x", padx=16, pady=(2, 4))
        cbg = ctk.CTkFrame(pc, fg_color="transparent")
        cbg.pack(fill="x", padx=16, pady=(0, 8))
        self.ns_fragile, self.ns_cold, self.ns_express, self.ns_sensitive = tk.BooleanVar(), tk.BooleanVar(), tk.BooleanVar(), tk.BooleanVar()
        for idx, (lbl, var) in enumerate([
            (f"Kırılabilir (+{float(cfg['kirilabilir_ucret']):.0f} ₺)", self.ns_fragile),
            (f"Soğuk Zincir (+{float(cfg['soguk_zincir_ucret']):.0f} ₺)", self.ns_cold),
            (f"Ekspres / Acil (+{float(cfg['ekspres_ucret']):.0f} ₺)", self.ns_express),
            (f"Hassas / Sıvı (+{float(cfg['hassas_ucret']):.0f} ₺)", self.ns_sensitive),
        ]):
            ctk.CTkCheckBox(cbg, text=lbl, variable=var, command=self._recalc_preview, font=ctk.CTkFont(size=12)).grid(row=idx // 2, column=idx % 2, sticky="w", padx=(0, 14), pady=4)

        pay_f = ctk.CTkFrame(pc, fg_color="transparent")
        pay_f.pack(fill="x", padx=16, pady=(4, 10))
        pay_f.columnconfigure(0, weight=1); pay_f.columnconfigure(1, weight=1)
        ctk.CTkLabel(pay_f, text="Ödeme Türü *", font=ctk.CTkFont(size=12, weight="bold")).grid(row=0, column=0, sticky="w", padx=(0, 6))
        ctk.CTkLabel(pay_f, text="Kapıda Ödeme Ürün Bedeli (₺)", font=ctk.CTkFont(size=11, weight="bold"), text_color=pal["accent"]).grid(row=0, column=1, sticky="w", padx=(6, 0))
        self.ns_odeme = ctk.CTkOptionMenu(pay_f, values=PAYMENT_TYPES, command=lambda _v: self._recalc_preview())
        self.ns_odeme.set(PAYMENT_TYPES[0])
        self.ns_odeme.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(3, 0))
        self.ns_cod_amount = ctk.CTkEntry(pay_f, placeholder_text="Sadece Kapıda Ödeme (örn. 1250)")
        self.ns_cod_amount.insert(0, "0")
        self.ns_cod_amount.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=(3, 0))
        self.ns_ozel_not = self._field(pc, "Özel Taşıma Notu", "Örn. Teslimattan önce alıcıyı arayınız")

        # Sevk Planı & Canlı Filo Seçimi
        plc = self._card(grid)
        plc.grid(row=1, column=1, padx=(8, 0), pady=(0, 12), sticky="nsew")
        ctk.CTkLabel(plc, text="🚛  Sevk Planı, Filo Atama ve Tarife Özeti", font=ctk.CTkFont(size=15, weight="bold"), anchor="w").pack(fill="x", padx=16, pady=(14, 8))

        tn_row = ctk.CTkFrame(plc, fg_color="transparent")
        tn_row.pack(fill="x", padx=16, pady=(0, 10))
        ctk.CTkLabel(tn_row, text="Otomatik Takip Numarası", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").pack(fill="x")
        tni = ctk.CTkFrame(tn_row, fg_color="transparent")
        tni.pack(fill="x", pady=(3, 0))
        self.ns_takip_no = ctk.CTkEntry(tni, font=ctk.CTkFont(size=13, weight="bold"))
        self.ns_takip_no.insert(0, self.db.generate_tracking_no())
        self.ns_takip_no.configure(state="readonly")
        self.ns_takip_no.pack(side="left", fill="x", expand=True, padx=(0, 8))
        ctk.CTkButton(tni, text="↻ Yeni Kod", width=96, command=self._regen_tracking_no).pack(side="right")

        veh_opts = self._get_vehicle_dropdown_options()
        cour_opts = self._get_courier_names()
        ctk.CTkLabel(plc, text="Atanacak Araç (Filo Durumu & Yük) *", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").pack(fill="x", padx=16)
        self.ns_plaka = ctk.CTkComboBox(plc, values=veh_opts, command=self._on_ns_vehicle_select)
        self.ns_plaka.set(veh_opts[0])
        self.ns_plaka.pack(fill="x", padx=16, pady=(3, 8))

        ctk.CTkLabel(plc, text="Sorumlu Kurye *", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").pack(fill="x", padx=16)
        self.ns_kurye = ctk.CTkComboBox(plc, values=cour_opts)
        self.ns_kurye.set(cour_opts[0])
        self.ns_kurye.pack(fill="x", padx=16, pady=(3, 8))

        dt_f = ctk.CTkFrame(plc, fg_color="transparent")
        dt_f.pack(fill="x", padx=16, pady=(0, 10))
        dt_f.columnconfigure(0, weight=1)
        dt_f.columnconfigure(1, weight=1)
        ctk.CTkLabel(dt_f, text="Planlanan Kalkış (GG.AA.YYYY SS:DD) *", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=0, sticky="w", padx=(0, 6))
        ctk.CTkLabel(dt_f, text="Tahmini Teslimat (GG.AA.YYYY SS:DD) *", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=1, sticky="w", padx=(6, 0))
        self.ns_kalkis = ctk.CTkEntry(dt_f)
        self.ns_kalkis.insert(0, (datetime.now() + timedelta(hours=2)).strftime("%d.%m.%Y %H:%M"))
        self.ns_kalkis.grid(row=1, column=0, sticky="ew", padx=(0, 6), pady=(3, 0))
        self.ns_kalkis.bind("<FocusOut>", lambda _e: self._auto_fill_eta())
        self.ns_eta = ctk.CTkEntry(dt_f)
        self.ns_eta.grid(row=1, column=1, sticky="ew", padx=(6, 0), pady=(3, 0))

        pbox = ctk.CTkFrame(plc, fg_color=pal["card_alt"], corner_radius=12, border_width=1, border_color=pal["border"])
        pbox.pack(fill="both", expand=True, padx=16, pady=(4, 14))
        self.ns_fee_title = ctk.CTkLabel(pbox, text="", font=ctk.CTkFont(size=17, weight="bold"), text_color=pal["success"], anchor="w")
        self.ns_fee_title.pack(fill="x", padx=14, pady=(10, 4))
        self.ns_fee_detail = ctk.CTkLabel(pbox, text="", font=ctk.CTkFont(size=11), text_color=pal["text_muted"], justify="left", anchor="w")
        self.ns_fee_detail.pack(fill="x", padx=14, pady=(0, 8))
        self.ns_route_preview = ctk.CTkLabel(pbox, text="", font=ctk.CTkFont(size=11, weight="bold"), justify="left", anchor="w", wraplength=520)
        self.ns_route_preview.pack(fill="x", padx=14, pady=(0, 12))

        acts = ctk.CTkFrame(scroll, fg_color="transparent")
        acts.pack(fill="x", pady=(4, 10))
        ctk.CTkButton(acts, text="✅  Kargoyu Kaydet & Oluştur", height=44, width=240, corner_radius=10, font=ctk.CTkFont(size=14, weight="bold"),
                      fg_color=pal["success"], hover_color="#047857", command=lambda: self._save_new_shipment(False)).pack(side="left", padx=(0, 10))
        ctk.CTkButton(acts, text="🧾  Kaydet ve PDF Etiket Oluştur", height=44, width=250, corner_radius=10, font=ctk.CTkFont(size=14, weight="bold"),
                      fg_color=pal["accent"], hover_color=pal["accent_hover"], command=lambda: self._save_new_shipment(True)).pack(side="left", padx=(0, 10))
        ctk.CTkButton(acts, text="🧹  Formu Temizle", height=44, width=150, corner_radius=10, fg_color=pal["card_alt"], text_color=pal["text"],
                      border_width=1, border_color=pal["border"], hover_color=pal["border"], command=lambda: self.navigate("new_shipment")).pack(side="right")

        self._on_ns_vehicle_select(veh_opts[0])
        self._recalc_preview()

    def _on_ns_vehicle_select(self, choice: str) -> None:
        v = self.db.get_vehicle_by_plate(self._extract_plate(choice))
        if v and v.get("varsayilan_kurye"):
            self.ns_kurye.set(v["varsayilan_kurye"])

    def _regen_tracking_no(self) -> None:
        self.ns_takip_no.configure(state="normal")
        self.ns_takip_no.delete(0, "end")
        self.ns_takip_no.insert(0, self.db.generate_tracking_no())
        self.ns_takip_no.configure(state="readonly")

    def _calc_desi_from_dims(self) -> None:
        try:
            en = parse_positive_float(self.ns_en.get(), "En")
            boy = parse_positive_float(self.ns_boy.get(), "Boy")
            yuk = parse_positive_float(self.ns_yuk.get(), "Yükseklik")
            self.ns_desi.delete(0, "end")
            self.ns_desi.insert(0, str(max(0.5, round((en * boy * yuk) / 3000.0, 2))))
            self._recalc_preview()
        except ValueError as exc:
            messagebox.showwarning("Desi Hesaplama Hatası", str(exc))

    def _auto_fill_eta(self) -> None:
        try:
            dep_iso = parse_dt_tr(self.ns_kalkis.get(), "Planlanan Kalkış")
        except ValueError:
            dep_iso = dt_to_iso(datetime.now() + timedelta(hours=2))
        eta = estimate_eta_iso(dep_iso, self.ns_g_il.get().strip(), self.ns_a_il.get().strip(), self.ns_express.get())
        self.ns_eta.delete(0, "end")
        self.ns_eta.insert(0, format_dt_tr(eta))

    def _on_ns_corporate_select(self, choice: str) -> None:
        crp = self._ns_corp_map.get(choice)
        if crp:
            for ent, val in [(self.ns_g_ad, crp["firma_adi"]), (self.ns_g_tel, crp["telefon"]),
                             (self.ns_g_ilce, crp["ilce"] or "Merkez"), (self.ns_g_adres, crp["adres"])]:
                ent.delete(0, "end"); ent.insert(0, val)
            if crp["il"] in TURKEY_CITIES:
                self.ns_g_il.set(crp["il"])
        self._recalc_preview()

    def _recalc_preview(self) -> None:
        o, d = self.ns_g_il.get().strip(), self.ns_a_il.get().strip()
        if o not in TURKEY_CITIES or d not in TURKEY_CITIES:
            return
        try:
            w = float(self.ns_agirlik.get().strip().replace(",", ".") or "0")
            ds = float(self.ns_desi.get().strip().replace(",", ".") or "0")
            if w <= 0 or ds <= 0:
                raise ValueError
        except ValueError:
            self.ns_fee_title.configure(text="Tahmini Ücret: Geçerli sayı giriniz")
            self.ns_fee_detail.configure(text="Ağırlık ve desi 0'dan büyük sayısal değer olmalıdır.")
            return
        cfg = self.db.get_settings()
        crp = self._ns_corp_map.get(self.ns_corp_combo.get()) if hasattr(self, "ns_corp_combo") else None
        disc_pct = float(crp["indirim_orani"]) if crp else 0.0
        fee = calculate_fee(o, d, w, ds, self.ns_odeme.get(), self.ns_fragile.get(), self.ns_cold.get(), self.ns_express.get(), self.ns_sensitive.get(), cfg, discount_pct=disc_pct)
        disc_badge = f"  (-%{disc_pct:.0f} Kurumsal İndirim!)" if disc_pct > 0 else ""
        self.ns_fee_title.configure(text=f"Otomatik Kargo Ücreti:  {format_tl(fee['toplam'])}{disc_badge}")
        disc_line = f" | İndirim (%{disc_pct:.0f}): -{format_tl(fee['indirim_tutari'])}" if disc_pct > 0 else ""
        self.ns_fee_detail.configure(
            text=f"Mesafe: {fee['mesafe_km']:.0f} km  •  Ücretlendirilen: {fee['ucretlendirilen_birim']} kg/desi{disc_line}\n"
                 f"Baz: {format_tl(fee['baz_ucret'])} + Ağırlık/Desi: {format_tl(fee['agirlik_ucreti'])} + "
                 f"Mesafe: {format_tl(fee['mesafe_ucreti'])} + Ek Hizmet: {format_tl(fee['ek_hizmet'])}"
        )
        self._auto_fill_eta()
        stops = build_route_stops(o, self.ns_g_ilce.get().strip() or "Merkez", d, self.ns_a_ilce.get().strip() or "Merkez",
                                  now_iso(), estimate_eta_iso(now_iso(), o, d, self.ns_express.get()))
        self.ns_route_preview.configure(text=f"İstikamet ({len(stops)} Durak):  " + "  →  ".join(s["sube_adi"] for s in stops))

    def _save_new_shipment(self, open_pdf: bool = False) -> None:
        try:
            fields = {
                "Gönderici Adı": self.ns_g_ad.get().strip(), "Gönderici Telefonu": self.ns_g_tel.get().strip(),
                "Çıkış İlçesi": self.ns_g_ilce.get().strip(), "Gönderici Açık Adresi": self.ns_g_adres.get().strip(),
                "Alıcı Adı": self.ns_a_ad.get().strip(), "Alıcı Telefonu": self.ns_a_tel.get().strip(),
                "Varış İlçesi": self.ns_a_ilce.get().strip(), "Alıcı Açık Adresi": self.ns_a_adres.get().strip(),
            }
            missing = [k for k, v in fields.items() if not v]
            g_il, a_il = self.ns_g_il.get().strip(), self.ns_a_il.get().strip()
            if g_il not in TURKEY_CITIES:
                missing.append("Geçerli Çıkış İli")
            if a_il not in TURKEY_CITIES:
                missing.append("Geçerli Varış İli")
            if missing:
                raise ValueError("Lütfen aşağıdaki zorunlu alanları doldurunuz:\n• " + "\n• ".join(missing))
            if sum(c.isdigit() for c in fields["Gönderici Telefonu"]) < 7 or sum(c.isdigit() for c in fields["Alıcı Telefonu"]) < 7:
                raise ValueError("Gönderici ve alıcı telefon numaraları en az 7 rakam içermelidir.")

            kg = parse_positive_float(self.ns_agirlik.get(), "Ağırlık (kg)")
            desi = parse_positive_float(self.ns_desi.get(), "Desi")
            dep_iso = parse_dt_tr(self.ns_kalkis.get(), "Planlanan Kalkış")
            eta_iso = parse_dt_tr(self.ns_eta.get(), "Tahmini Teslimat")
            if datetime.strptime(eta_iso, "%Y-%m-%d %H:%M") <= datetime.strptime(dep_iso, "%Y-%m-%d %H:%M"):
                raise ValueError("Tahmini teslimat zamanı, planlanan kalkış zamanından sonra olmalıdır.")

            plaka = self._extract_plate(self.ns_plaka.get())
            kurye = self.ns_kurye.get().strip()
            if not plaka or not kurye:
                raise ValueError("Araç plakası ve sorumlu kurye bilgisi boş bırakılamaz.")

            tags = [t for t, ok in [
                ("Kırılabilir", self.ns_fragile.get()), ("Soğuk Zincir", self.ns_cold.get()),
                ("Ekspres / Acil", self.ns_express.get()), ("Hassas / Sıvı", self.ns_sensitive.get()),
            ] if ok]
            odeme = self.ns_odeme.get()
            crp = self._ns_corp_map.get(self.ns_corp_combo.get()) if hasattr(self, "ns_corp_combo") else None
            disc_pct = float(crp["indirim_orani"]) if crp else 0.0
            cod_val = parse_positive_float(self.ns_cod_amount.get() or "0", "Kapıda Ödeme Ürün Bedeli", allow_zero=True) if odeme == "Kapıda Ödeme" else 0.0
            fee = calculate_fee(g_il, a_il, kg, desi, odeme, self.ns_fragile.get(), self.ns_cold.get(), self.ns_express.get(), self.ns_sensitive.get(), self.db.get_settings(), discount_pct=disc_pct)
            tn = self.ns_takip_no.get().strip()
            if self.db.get_shipment_by_tracking(tn):
                tn = self.db.generate_tracking_no()

            stops = build_route_stops(g_il, fields["Çıkış İlçesi"], a_il, fields["Varış İlçesi"], dep_iso, eta_iso, plaka, kurye)
            data = {
                "takip_no": tn, "gonderici_ad": fields["Gönderici Adı"], "gonderici_tel": fields["Gönderici Telefonu"],
                "gonderici_il": g_il, "gonderici_ilce": fields["Çıkış İlçesi"], "gonderici_adres": fields["Gönderici Açık Adresi"],
                "alici_ad": fields["Alıcı Adı"], "alici_tel": fields["Alıcı Telefonu"], "alici_il": a_il,
                "alici_ilce": fields["Varış İlçesi"], "alici_adres": fields["Alıcı Açık Adresi"],
                "agirlik": kg, "desi": desi, "mesafe_km": fee["mesafe_km"], "ozel_etiketler": ", ".join(tags),
                "ozel_not": self.ns_ozel_not.get().strip(), "odeme_turu": odeme, "ucret": fee["toplam"],
                "durum": "Kabul Edildi", "mevcut_il": g_il, "mevcut_sube": stops[0]["sube_adi"],
                "arac_plaka": plaka, "kurye_adi": kurye, "kalkis_zamani": dep_iso, "tahmini_teslimat": eta_iso,
                "kurumsal_musteri_id": crp["id"] if crp else None, "indirim_orani": disc_pct, "kapida_urun_bedeli": cod_val,
            }
            note = f"Gönderi kabul edildi ({stops[0]['sube_adi']}). Planlanan çıkış: {format_dt_tr(dep_iso)} | Araç: {plaka} | Kurye: {kurye}."
            k_id = self.db.create_shipment(self.current_user, data, stops, note)
            saved = self.db.get_shipment_by_id(k_id)
            self._update_delayed_badge()
            messagebox.showinfo(
                "Kargo Oluşturuldu",
                f"Yeni kargo başarıyla kaydedildi!\n\nTakip No: {tn}\nAlıcı Teslim Kodu (PIN): {saved['teslim_kodu']}\n"
                f"Güzergâh: {g_il} → {a_il}\nÜcret: {format_tl(fee['toplam'])} ({len(stops)} durak)",
            )
            if open_pdf and saved:
                self._generate_pdf_dialog(saved)
            self.open_tracking_for(tn)
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Kayıt / Kapasite Uyarısı", str(exc))
        except Exception as exc:
            messagebox.showerror("Kayıt Hatası", f"Kargo kaydedilirken hata oluştu:\n{exc}")

    def _download_excel_template(self) -> None:
        path = filedialog.asksaveasfilename(title="Toplu Kargo Excel Şablonunu Kaydet", defaultextension=".xlsx",
                                            initialfile="Toplu_Kargo_Sablonu.xlsx", filetypes=[("Excel", "*.xlsx")])
        if not path:
            return
        try:
            from reports import generate_bulk_import_template
            generate_bulk_import_template(path)
            messagebox.showinfo("Şablon İndirildi", f"Örnek satırları içeren toplu kargo Excel şablonu kaydedildi:\n{path}")
        except Exception as exc:
            messagebox.showerror("Hata", f"Şablon oluşturulamadı:\n{exc}")

    def _import_excel_dialog(self) -> None:
        path = filedialog.askopenfilename(title="Toplu Kargo Excel Dosyasını Seçiniz", filetypes=[("Excel Çalışma Kitabı", "*.xlsx")])
        if not path:
            return
        try:
            from reports import import_shipments_from_excel
            ok_cnt, tnums, errs = import_shipments_from_excel(self.db, self.current_user, path)
            self._update_delayed_badge()
            err_txt = ("\n\nAtlanan Satırlar:\n• " + "\n• ".join(errs[:8])) if errs else ""
            messagebox.showinfo(
                "Toplu Excel Aktarımı Tamamlandı",
                f"Başarıyla eklenen kargo sayısı: {ok_cnt}\nHatalı / atlanan satır sayısı: {len(errs)}{err_txt}",
            )
            if ok_cnt > 0:
                self.navigate("operations")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Aktarım Uyarısı", str(exc))
        except Exception as exc:
            messagebox.showerror("Aktarım Hatası", f"Excel dosyası okunamadı:\n{exc}")

    # -------------------------------------------------------------------------
    # EKRAN 3: KURYE TESLİMAT PANELİ (SADECE ZİMMETLİ KARGOLAR)
    # -------------------------------------------------------------------------
    def render_courier_panel(self) -> None:
        pal = get_palette()
        wrap = ctk.CTkFrame(self.content_area, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=18, pady=12)

        all_mine = self.db.get_courier_shipments(self.current_user["ad_soyad"], only_active=False)
        today = datetime.now().strftime("%Y-%m-%d")
        active_cnt = sum(1 for s in all_mine if s["durum"] != "Teslim Edildi")
        out_cnt = sum(1 for s in all_mine if s["durum"] == "Dağıtıma Çıktı")
        deliv_today = sum(1 for s in all_mine if s["durum"] == "Teslim Edildi" and (s.get("teslim_zamani") or "").startswith(today))
        fail_cnt = sum(1 for s in all_mine if s["durum"] == "Teslim Edilemedi")

        kpi = ctk.CTkFrame(wrap, fg_color="transparent")
        kpi.pack(fill="x", pady=(0, 10))
        for i in range(4):
            kpi.columnconfigure(i, weight=1, uniform="ckpi")
        for idx, (t, v, clr) in enumerate([
            ("Aktif Zimmetli Kargo", str(active_cnt), "#EA580C"),
            ("Şu An Dağıtımda", str(out_cnt), "#D97706"),
            ("Bugün Teslim Ettiklerim", str(deliv_today), "#16A34A"),
            ("Teslim Edilemeyen", str(fail_cnt), "#E11D48"),
        ]):
            c = self._card(kpi)
            c.grid(row=0, column=idx, padx=5, sticky="nsew")
            ctk.CTkLabel(c, text=t, font=ctk.CTkFont(size=11, weight="bold"), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=14, pady=(10, 2))
            ctk.CTkLabel(c, text=v, font=ctk.CTkFont(size=22, weight="bold"), text_color=clr, anchor="w").pack(fill="x", padx=14, pady=(0, 10))

        # Filtre ve Akıllı Dağıtım Sırası Satırı
        fbar = self._card(wrap, radius=12)
        fbar.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(fbar, text=f"🛵  Kurye Zimmet Listesi: {self.current_user['ad_soyad']}", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left", padx=14, pady=10)
        self.cour_smart_mode = False
        self.cour_smart_map: Dict[int, Dict[str, Any]] = {}
        self.cour_photo_path = ""
        ctk.CTkButton(
            fbar, text="🧠 Akıllı Dağıtım Sırası", height=32, width=178,
            fg_color=pal["accent"], hover_color=pal["accent_hover"], font=ctk.CTkFont(size=12, weight="bold"),
            command=self._toggle_smart_courier_order,
        ).pack(side="left", padx=(6, 8), pady=8)
        self.cour_smart_lbl = ctk.CTkLabel(fbar, text="", font=ctk.CTkFont(size=11, weight="bold"), text_color=pal["secondary"])
        self.cour_smart_lbl.pack(side="left", padx=4)
        self.cour_filter_var = tk.StringVar(value="Sadece Aktif")
        seg = ctk.CTkSegmentedButton(fbar, values=["Sadece Aktif", "Tümü"], variable=self.cour_filter_var, command=lambda _v: self._refresh_courier_table())
        seg.pack(side="right", padx=14, pady=8)

        # Zimmetli Kargolar Tablosu (Akıllı Dağıtım Sırası sütunu dahil)
        tcard = self._card(wrap, radius=12)
        tcard.pack(fill="both", expand=True, pady=(0, 8))
        self.cour_tree = self._build_treeview(tcard, [
            ("sira", "Öneri Sıra", 84), ("takip_no", "Takip No", 125), ("durum", "Durum", 130), ("alici", "Alıcı Adı", 145),
            ("tel", "Alıcı Tel", 118), ("il_ilce", "İl / İlçe", 125), ("adres", "Açık Teslimat Adresi", 215),
            ("odeme", "Ödeme & Tutar", 140), ("pin", "PIN", 64), ("etiket", "Öncelik / Etiket", 195),
        ], height=6)
        self.cour_tree.bind("<<TreeviewSelect>>", self._on_courier_select)

        # Teslimat Sonuçlandırma Paneli (PIN + Dijital İmza Canvas + İsteğe Bağlı Fotoğraf)
        bcard = self._card(wrap)
        bcard.pack(fill="x")
        top_b = ctk.CTkFrame(bcard, fg_color="transparent")
        top_b.pack(fill="x", padx=16, pady=(8, 2))
        self.cour_sel_lbl = ctk.CTkLabel(top_b, text="Teslimat İşlemi — Listeden zimmetli kargo seçiniz", font=ctk.CTkFont(size=13, weight="bold"), text_color=pal["accent"])
        self.cour_sel_lbl.pack(side="left")
        ctk.CTkButton(top_b, text="🧭 Rota & Detay", width=116, height=28, fg_color=pal["accent"], command=self._track_selected_courier).pack(side="right", padx=(6, 0))
        ctk.CTkButton(top_b, text="📄 Teslimat Tutanağı", width=144, height=28, fg_color="#0F766E", hover_color="#115E59", command=self._receipt_selected_courier).pack(side="right", padx=(6, 0))
        ctk.CTkButton(top_b, text="🖨️ PDF Etiket", width=104, height=28, fg_color="#B45309", hover_color="#92400E", command=self._pdf_selected_courier).pack(side="right")

        tabs = ctk.CTkTabview(bcard, height=215, fg_color=pal["card_alt"], corner_radius=10)
        tabs.pack(fill="x", padx=14, pady=(2, 10))
        tab_ok = tabs.add("✅ Teslim Edildi (PIN + Dijital İmza + Fotoğraf)")
        tab_fail = tabs.add("❌ Teslim Edilemedi Bildir")

        # Sekme 1: Sol Form (PIN + COD + Fotoğraf) + Sağ Canvas Dijital İmza
        ok_wrap = ctk.CTkFrame(tab_ok, fg_color="transparent")
        ok_wrap.pack(fill="both", expand=True, padx=6, pady=4)
        ok_left = ctk.CTkFrame(ok_wrap, fg_color="transparent")
        ok_left.pack(side="left", fill="both", expand=True, padx=(0, 8))
        for i in range(3):
            ok_left.columnconfigure(i, weight=1, uniform="cok")
        ctk.CTkLabel(ok_left, text="Teslim Alan Ad Soyad *", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=0, sticky="w", padx=4)
        ctk.CTkLabel(ok_left, text="4 Haneli Teslim Kodu (PIN) *", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=1, sticky="w", padx=4)
        ctk.CTkLabel(ok_left, text="Kapıda Ödeme (COD)", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=2, sticky="w", padx=4)
        self.cour_recv_name = ctk.CTkEntry(ok_left, placeholder_text="Teslim alanın adı soyadı")
        self.cour_pin_entry = ctk.CTkEntry(ok_left, placeholder_text="Örn. 4821")
        self.cour_cod_method = ctk.CTkComboBox(ok_left, values=["Nakit", "Kart"])
        self.cour_cod_method.set("Nakit")
        self.cour_recv_name.grid(row=1, column=0, sticky="ew", padx=4, pady=(2, 6))
        self.cour_pin_entry.grid(row=1, column=1, sticky="ew", padx=4, pady=(2, 6))
        self.cour_cod_method.grid(row=1, column=2, sticky="ew", padx=4, pady=(2, 6))

        ctk.CTkLabel(ok_left, text="Teslimat Notu (İsteğe Bağlı)", font=ctk.CTkFont(size=11, weight="bold")).grid(row=2, column=0, columnspan=2, sticky="w", padx=4)
        ctk.CTkLabel(ok_left, text="Teslimat Fotoğrafı (Opsiyonel)", font=ctk.CTkFont(size=11, weight="bold")).grid(row=2, column=2, sticky="w", padx=4)
        self.cour_ok_note = ctk.CTkEntry(ok_left, placeholder_text="Örn. Kapıda kimlik ve imza alındı")
        self.cour_ok_note.grid(row=3, column=0, columnspan=2, sticky="ew", padx=4, pady=(2, 6))
        ctk.CTkButton(ok_left, text="📷 Fotoğraf Ekle", height=30, fg_color=pal["secondary"], hover_color=pal["secondary_hover"], command=self._pick_courier_photo).grid(row=3, column=2, sticky="ew", padx=4, pady=(2, 6))

        act_row = ctk.CTkFrame(ok_left, fg_color="transparent")
        act_row.grid(row=4, column=0, columnspan=3, sticky="ew", padx=4, pady=(2, 0))
        self.cour_photo_lbl = ctk.CTkLabel(act_row, text="Fotoğraf: Seçilmedi (İsteğe bağlı)", font=ctk.CTkFont(size=10), text_color=pal["text_muted"])
        self.cour_photo_lbl.pack(side="left")
        ctk.CTkButton(act_row, text="✅  İmzalı Teslim Edildi Kaydet", height=34, width=215, fg_color=pal["success"], hover_color="#047857",
                      font=ctk.CTkFont(size=12, weight="bold"), command=self._submit_courier_delivered).pack(side="right")

        from smart_ui import SignaturePad
        self.cour_sig_pad = SignaturePad(ok_wrap, width=330, height=112, font_family=UI_FONT, fg_color=pal["card"], corner_radius=10, border_width=1, border_color=pal["border"])
        self.cour_sig_pad.pack(side="right", padx=(4, 0), pady=2)

        # Sekme 2: Teslim Edilemedi
        g2 = ctk.CTkFrame(tab_fail, fg_color="transparent")
        g2.pack(fill="x", padx=10, pady=8)
        for i in range(3):
            g2.columnconfigure(i, weight=1, uniform="cfail")
        ctk.CTkLabel(g2, text="Teslim Edilememe Gerekçesi *", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=0, sticky="w", padx=4)
        ctk.CTkLabel(g2, text="Ek Açıklama / İhbar Notu", font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=1, sticky="w", padx=4)
        self.cour_fail_reason = ctk.CTkComboBox(g2, values=DELIVERY_FAIL_REASONS)
        self.cour_fail_reason.set(DELIVERY_FAIL_REASONS[0])
        self.cour_fail_note = ctk.CTkEntry(g2, placeholder_text="Örn. Zile basıldı, telefon arandı ulaşılamadı")
        self.cour_fail_reason.grid(row=1, column=0, sticky="ew", padx=4, pady=4)
        self.cour_fail_note.grid(row=1, column=1, sticky="ew", padx=4, pady=4)
        ctk.CTkButton(g2, text="❌  Teslim Edilemedi Kaydet", height=34, fg_color=pal["danger"], hover_color="#B91C1C",
                      font=ctk.CTkFont(size=13, weight="bold"), command=self._submit_courier_failed).grid(row=1, column=2, sticky="ew", padx=4, pady=4)

        self._refresh_courier_table()

    def _toggle_smart_courier_order(self) -> None:
        self.cour_smart_mode = not getattr(self, "cour_smart_mode", False)
        if self.cour_smart_mode:
            self.cour_filter_var.set("Sadece Aktif")
            self.db.log_audit(self.current_user, "Akıllı Dağıtım Sırası", f"{self.current_user['ad_soyad']} için öncelik + ilçe/mahalle dağıtım sırası hesaplandı.")
        self._refresh_courier_table()

    def _pick_courier_photo(self) -> None:
        path = filedialog.askopenfilename(title="Teslimat Fotoğrafı Seçiniz", filetypes=[("Görseller", "*.png;*.jpg;*.jpeg;*.webp"), ("Tüm Dosyalar", "*.*")])
        if path:
            self.cour_photo_path = path
            self.cour_photo_lbl.configure(text=f"📷 Fotoğraf hazır: {os.path.basename(path)[:32]}", text_color="#16A34A")

    def _refresh_courier_table(self) -> None:
        for i in self.cour_tree.get_children():
            self.cour_tree.delete(i)
        only_act = self.cour_filter_var.get() == "Sadece Aktif"
        rows = self.db.get_courier_shipments(self.current_user["ad_soyad"], only_active=only_act)
        self.cour_smart_map = {}
        if getattr(self, "cour_smart_mode", False) and rows:
            from analytics import compute_smart_delivery_order
            plan = compute_smart_delivery_order(self.db, rows)
            rows = [it["shipment"] for it in plan]
            self.cour_smart_map = {it["shipment"]["id"]: it for it in plan}
            self.cour_smart_lbl.configure(text=f"✔ Akıllı sıra aktif ({len(plan)} durak: soğuk zincir, ekspres, risk & mahalle kümesi)")
        else:
            self.cour_smart_lbl.configure(text="")
        for idx, s in enumerate(rows):
            tag = "delayed" if is_shipment_delayed(s) else ("delivered" if s["durum"] == "Teslim Edildi" else ("out" if s["durum"] == "Dağıtıma Çıktı" else ("even" if idx % 2 == 0 else "odd")))
            sp = self.cour_smart_map.get(s["id"])
            sira_txt = f"#{sp['sira_no']} ({sp['oncelik_puani']}p)" if sp else "-"
            etiket_txt = sp["oncelik_gerekcesi"] if sp else (s["ozel_etiketler"] or "-")
            self.cour_tree.insert("", "end", iid=str(s["id"]), values=(
                sira_txt, s["takip_no"], s["durum"], s["alici_ad"], s["alici_tel"], f"{s['alici_il']} / {s['alici_ilce']}",
                s["alici_adres"], f"{s['odeme_turu']} ({format_tl(float(s['ucret']))})", s.get("teslim_kodu") or "-", etiket_txt,
            ), tags=(tag,))
        if rows:
            pick = str(self.selected_courier_kargo_id) if any(r["id"] == self.selected_courier_kargo_id for r in rows) else str(rows[0]["id"])
            self.cour_tree.selection_set(pick)
            self._load_courier_form(int(pick))
        else:
            self.selected_courier_kargo_id = None
            self.cour_sel_lbl.configure(text="Üzerinizde bu filtrede zimmetli kargo bulunmamaktadır.")

    def _on_courier_select(self, _e: Any) -> None:
        sel = self.cour_tree.selection()
        if sel:
            self._load_courier_form(int(sel[0]))

    def _load_courier_form(self, kargo_id: int) -> None:
        sh = self.db.get_shipment_by_id(kargo_id)
        if not sh:
            return
        self.selected_courier_kargo_id = kargo_id
        pin_hint = f"  |  Test PIN: {sh['teslim_kodu']}" if sh.get("teslim_kodu") else ""
        sig_hint = "  |  ✍ İmzalı" if sh.get("imza_yolu") else ""
        self.cour_sel_lbl.configure(text=f"Seçili: {sh['takip_no']}  •  Alıcı: {sh['alici_ad']} ({sh['alici_tel']})  •  {sh['durum']}{pin_hint}{sig_hint}")
        self.cour_recv_name.delete(0, "end")
        self.cour_recv_name.insert(0, sh["alici_ad"])
        self.cour_pin_entry.delete(0, "end")
        self.cour_ok_note.delete(0, "end")
        self.cour_fail_note.delete(0, "end")
        self.cour_photo_path = ""
        self.cour_photo_lbl.configure(text="Fotoğraf: Seçilmedi (İsteğe bağlı)", text_color=get_palette()["text_muted"])
        if hasattr(self, "cour_sig_pad"):
            self.cour_sig_pad.clear()

    def _submit_courier_delivered(self) -> None:
        if not self.selected_courier_kargo_id:
            messagebox.showwarning("Seçim Gerekli", "Lütfen listeden bir zimmetli kargo seçiniz.")
            return
        sh_pre = self.db.get_shipment_by_id(self.selected_courier_kargo_id)
        sig_path = ""
        if hasattr(self, "cour_sig_pad") and self.cour_sig_pad.has_signature() and sh_pre:
            sig_path = os.path.join(self.db.get_deliveries_dir(), f"imza_{sh_pre['takip_no']}_{int(datetime.now().timestamp())}.png")
            self.cour_sig_pad.save_png(sig_path)
        try:
            self.db.courier_complete_delivery(
                self.current_user, self.selected_courier_kargo_id, delivered=True,
                receiver_name=self.cour_recv_name.get(), delivery_code=self.cour_pin_entry.get(),
                note=self.cour_ok_note.get(), cod_method=self.cour_cod_method.get(),
                signature_path=sig_path, delivery_photo_path=getattr(self, "cour_photo_path", ""),
            )
            sh = self.db.get_shipment_by_id(self.selected_courier_kargo_id)
            proof_txt = " (Dijital imza PNG kaydedildi)" if sig_path else ""
            if sh and messagebox.askyesno(
                "Teslimat Doğrulandı",
                f"{sh['takip_no']} numaralı gönderi 4 haneli PIN doğrulamasıyla 'Teslim Edildi' olarak kaydedildi{proof_txt}.\n\nİmzalı PDF Teslimat Tutanağı oluşturmak ister misiniz?",
            ):
                self._generate_receipt_pdf_dialog(sh)
            self.navigate("courier_panel")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Teslimat Doğrulama Uyarısı", str(exc))

    def _submit_courier_failed(self) -> None:
        if not self.selected_courier_kargo_id:
            messagebox.showwarning("Seçim Gerekli", "Lütfen listeden bir zimmetli kargo seçiniz.")
            return
        try:
            self.db.courier_complete_delivery(
                self.current_user, self.selected_courier_kargo_id, delivered=False,
                fail_reason=self.cour_fail_reason.get(), note=self.cour_fail_note.get(),
            )
            messagebox.showinfo("Durum Güncellendi", "Kargo 'Teslim Edilemedi' olarak gerekçesiyle birlikte kaydedildi.")
            self.navigate("courier_panel")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Teslimat Uyarısı", str(exc))

    def _track_selected_courier(self) -> None:
        sh = self.db.get_shipment_by_id(self.selected_courier_kargo_id) if self.selected_courier_kargo_id else None
        if sh:
            self.open_tracking_for(sh["takip_no"])

    def _pdf_selected_courier(self) -> None:
        sh = self.db.get_shipment_by_id(self.selected_courier_kargo_id) if self.selected_courier_kargo_id else None
        if sh:
            self._generate_pdf_dialog(sh)

    def _receipt_selected_courier(self) -> None:
        sh = self.db.get_shipment_by_id(self.selected_courier_kargo_id) if self.selected_courier_kargo_id else None
        if not sh:
            messagebox.showwarning("Uyarı", "Lütfen listeden bir kargo seçiniz.")
            return
        if sh["durum"] != "Teslim Edildi":
            messagebox.showwarning("Teslimat Bekleniyor", "PDF Teslimat Tutanağı yalnızca 4 haneli teslim kodu doğrulamasıyla 'Teslim Edildi' olan gönderiler için oluşturulabilir.")
            return
        self._generate_receipt_pdf_dialog(sh)

    # -------------------------------------------------------------------------
    # EKRAN 4: KARGO SORGULAMA, ZAMAN ÇİZELGESİ VE TÜRKİYE ROTA HARİTASI
    # -------------------------------------------------------------------------
    def open_tracking_for(self, tracking_no: str) -> None:
        self.last_queried_tracking = tracking_no
        self.navigate("tracking")
        if hasattr(self, "trk_entry") and self.trk_entry.winfo_exists():
            if self.trk_entry.get().strip() != tracking_no:
                self._on_quick_select(tracking_no)

    def render_tracking(self) -> None:
        pal = get_palette()
        is_courier = self.current_user["rol"] == ROLE_COURIER
        visible_sh = self.db.get_courier_shipments(self.current_user["ad_soyad"]) if is_courier else self.db.get_all_shipments()
        all_tnums = [s["takip_no"] for s in visible_sh]

        sbar = self._card(self.content_area, radius=12)
        sbar.pack(fill="x", padx=18, pady=(14, 6))
        ctk.CTkLabel(sbar, text="Takip Numarası:", font=ctk.CTkFont(size=13, weight="bold")).pack(side="left", padx=(14, 8), pady=12)
        self.trk_entry = ctk.CTkEntry(sbar, width=215, height=36, placeholder_text="Örn. KRG-2026-100187")
        self.trk_entry.pack(side="left", padx=(0, 8), pady=12)
        self.trk_entry.bind("<Return>", lambda _e: self._run_tracking_query())
        self.trk_entry.bind("<KeyRelease>", lambda _e: self.debouncer.schedule(self, "trk_prefetch", 200, self._prefetch_tracking_input))

        ctk.CTkButton(sbar, text="🔍  Sorgula", width=102, height=36, fg_color=pal["accent"], hover_color=pal["accent_hover"],
                      font=ctk.CTkFont(size=13, weight="bold"), command=self._run_tracking_query).pack(side="left", padx=(0, 8), pady=12)
        ctk.CTkButton(sbar, text="📷  Barkod/QR Okut", width=148, height=36, fg_color="#0D9488", hover_color="#0F766E",
                      font=ctk.CTkFont(size=12, weight="bold"), command=self._scan_into_tracking).pack(side="left", padx=(0, 12), pady=12)

        ctk.CTkLabel(sbar, text="Hızlı Seçim:", font=ctk.CTkFont(size=12), text_color=pal["text_muted"]).pack(side="left", padx=(2, 6))
        self.trk_quick = ctk.CTkComboBox(sbar, values=all_tnums or ["Kayıt Yok"], width=175, height=36, command=self._on_quick_select)
        self.trk_quick.pack(side="left", padx=(0, 8), pady=12)

        ctk.CTkButton(sbar, text="🖨️  PDF Etiket", width=110, height=36, fg_color="#B45309", hover_color="#92400E",
                      font=ctk.CTkFont(size=12, weight="bold"), command=self._pdf_for_current_tracking).pack(side="right", padx=(5, 14), pady=12)
        ctk.CTkButton(sbar, text="🌐  Müşteri Kartı", width=124, height=36, fg_color="#0F766E", hover_color="#115E59",
                      font=ctk.CTkFont(size=12, weight="bold"), command=self._share_current_tracking).pack(side="right", padx=(5, 4), pady=12)
        if not is_courier:
            ctk.CTkButton(sbar, text="✏️  Operasyon", width=112, height=36, fg_color=pal["card_alt"], text_color=pal["text"],
                          border_width=1, border_color=pal["border"], hover_color=pal["border"], command=self._edit_tracking_in_ops).pack(side="right", padx=(5, 4), pady=12)

        # Son Sorgulananlar (Yerel Depo / LocalStorage + Prefetch Göstergesi)
        self.trk_recent_bar = ctk.CTkFrame(self.content_area, fg_color="transparent")
        self.trk_recent_bar.pack(fill="x", padx=20, pady=(0, 6))
        self._render_recent_tracking_chips()

        self.trk_body = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent")
        self.trk_body.pack(fill="both", expand=True, padx=18, pady=(0, 14))

        recent_saved = self.local_store.get_recent_numbers()
        saved_pick = next((r for r in recent_saved if r in all_tnums), "")
        default_tn = (
            self.last_queried_tracking
            if self.last_queried_tracking in all_tnums
            else (saved_pick or (all_tnums[0] if all_tnums else ""))
        )
        if default_tn:
            self.trk_entry.insert(0, default_tn)
            self.trk_quick.set(default_tn)
            self._display_tracking_details(default_tn)

    def _render_recent_tracking_chips(self) -> None:
        if not hasattr(self, "trk_recent_bar") or not self.trk_recent_bar.winfo_exists():
            return
        self._clear(self.trk_recent_bar)
        pal = get_palette()
        recents = self.local_store.get_recent_numbers()[:7]
        ctk.CTkLabel(
            self.trk_recent_bar, text="⚡ Son Aramalar (Önbellek):",
            font=ctk.CTkFont(size=11, weight="bold"), text_color=pal["text_muted"],
        ).pack(side="left", padx=(2, 8))
        if not recents:
            ctk.CTkLabel(
                self.trk_recent_bar, text="Henüz kayıtlı geçmiş yok — takip no yazdığınızda arka planda ön yüklenir.",
                font=ctk.CTkFont(size=10), text_color=pal["text_muted"],
            ).pack(side="left")
        else:
            for tn in recents:
                ctk.CTkButton(
                    self.trk_recent_bar, text=tn, height=24, width=10, corner_radius=12,
                    fg_color=pal["card_alt"], text_color=pal["text"], border_width=1, border_color=pal["border"],
                    hover_color=pal["accent"], font=ctk.CTkFont(size=10, weight="bold"),
                    command=lambda c=tn: self._on_quick_select(c),
                ).pack(side="left", padx=(0, 5))
        self.trk_prefetch_lbl = ctk.CTkLabel(
            self.trk_recent_bar, text="", font=ctk.CTkFont(size=10, weight="bold"), text_color=pal["secondary"],
        )
        self.trk_prefetch_lbl.pack(side="right", padx=4)

    def _prefetch_tracking_input(self) -> None:
        """Kullanıcı takip no yazarken/yapıştırırken Sorgula'ya basmadan önce RAM önbelleğine ön yükler."""
        if not hasattr(self, "trk_entry") or not self.trk_entry.winfo_exists():
            return
        code = self.trk_entry.get().strip().upper()
        if len(code) < 8:
            if hasattr(self, "trk_prefetch_lbl") and self.trk_prefetch_lbl.winfo_exists():
                self.trk_prefetch_lbl.configure(text="")
            return

        def _done(found: bool) -> None:
            if hasattr(self, "trk_prefetch_lbl") and self.trk_prefetch_lbl.winfo_exists():
                if found and self.trk_entry.get().strip().upper() == code:
                    self.trk_prefetch_lbl.configure(text=f"⚡ Ön yüklendi (RAM hazır): {code}")
                else:
                    self.trk_prefetch_lbl.configure(text="")

        self.bg_runner.submit(self, lambda: self.db.prefetch_tracking(code), on_success=_done)

    def _on_quick_select(self, choice: str) -> None:
        if choice and choice != "Kayıt Yok":
            self.trk_entry.delete(0, "end")
            self.trk_entry.insert(0, choice)
            self._display_tracking_details(choice)

    def _run_tracking_query(self) -> None:
        tn = self.trk_entry.get().strip()
        if not tn:
            messagebox.showwarning("Eksik Bilgi", "Lütfen sorgulamak istediğiniz takip numarasını giriniz.")
            return
        t0 = time.perf_counter()
        bundle = self.db.get_tracking_bundle_cached(tn)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if not bundle:
            messagebox.showwarning("Gönderi Bulunamadı", f"'{tn}' takip numarasına ait kargo kaydı bulunamadı.")
            return
        sh = bundle["shipment"]
        if self.current_user["rol"] == ROLE_COURIER and tr_lower(sh.get("kurye_adi")) != tr_lower(self.current_user["ad_soyad"]):
            messagebox.showwarning("Erişim Kısıtı", "Kurye hesabınızla yalnızca kendi üzerinize zimmetli kargoları görüntüleyebilirsiniz.")
            return
        self.local_store.record(sh["takip_no"], bundle)
        self._render_recent_tracking_chips()
        self._render_tracking_bundle(bundle, elapsed_ms=elapsed_ms, is_stale_cache=False)

    def _scan_into_tracking(self) -> None:
        from scanner import scan_barcode_or_qr
        code, msg = scan_barcode_or_qr()
        if not code:
            messagebox.showwarning("Kamera / Tarama Bilgisi", msg)
            return
        self.trk_entry.delete(0, "end")
        self.trk_entry.insert(0, code)
        self._run_tracking_query()

    def _advance_simulation_step(self, kargo_id: int, tracking_no: str) -> None:
        try:
            res_msg = self.db.advance_shipment_simulation(self.current_user, kargo_id)
            self._update_delayed_badge()
            self._display_tracking_details(tracking_no, force_fresh=True)
            messagebox.showinfo("Rota Simülasyonu İlerletildi", f"Kargo bir sonraki durağa taşındı:\n\n{res_msg}")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Simülasyon Bilgisi", str(exc))

    def _toggle_map_engine(self, tracking_no: str) -> None:
        self._prefer_live_map = not self._prefer_live_map
        self._display_tracking_details(tracking_no)

    def _pdf_for_current_tracking(self) -> None:
        sh = self.db.get_shipment_by_tracking(self.trk_entry.get().strip())
        if not sh:
            messagebox.showwarning("Uyarı", "Önce geçerli bir kargo sorgulayınız.")
            return
        self._generate_pdf_dialog(sh)

    def _share_current_tracking(self) -> None:
        sh = self.db.get_shipment_by_tracking(self.trk_entry.get().strip())
        if not sh:
            messagebox.showwarning("Uyarı", "Önce geçerli bir kargo sorgulayınız.")
            return
        from ops_tools_ui import open_customer_share_dialog
        open_customer_share_dialog(self, sh)

    def _edit_tracking_in_ops(self) -> None:
        sh = self.db.get_shipment_by_tracking(self.trk_entry.get().strip())
        if not sh:
            messagebox.showwarning("Uyarı", "Önce geçerli bir kargo sorgulayınız.")
            return
        self.selected_op_kargo_id = sh["id"]
        self.op_only_delayed = False
        self.navigate("operations")
        if hasattr(self, "op_tree") and self.op_tree.winfo_exists():
            self._load_op_form(sh["id"])

    def _display_tracking_details(self, tracking_no: str, force_fresh: bool = False) -> None:
        """
        Stale-While-Revalidate + 60sn RAM Önbellek akışı:
        1. RAM önbelleği sıcaksa (<0.2 ms) anında çiz.
        2. Yerel depoda (LocalStorage) son kayıt varsa 0ms'de hemen bas, arka planda sessizce doğrula ve
           yalnızca hareket/durum değiştiyse yenile.
        3. İlk kez sorgulanıyorsa UNIQUE INDEX ile çekip RAM & yerel depoya yaz.
        """
        tn = (tracking_no or "").strip().upper()
        if not tn:
            return

        # 1) RAM önbellek kontrolü (zorla yenileme istenmediyse)
        if not force_fresh:
            t0 = time.perf_counter()
            ram_hit = self.db._tracking_cache.get(tn, expected_version=self.db.data_version)
            if ram_hit is not None:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                bundle = {
                    "shipment": dict(ram_hit["shipment"]),
                    "stops": list(ram_hit["stops"]),
                    "history": list(ram_hit["history"]),
                    "source": "ram_cache",
                }
                if self.current_user["rol"] == ROLE_COURIER and tr_lower(bundle["shipment"].get("kurye_adi")) != tr_lower(self.current_user["ad_soyad"]):
                    return
                self.local_store.record(bundle["shipment"]["takip_no"], bundle)
                self._render_recent_tracking_chips()
                self._render_tracking_bundle(bundle, elapsed_ms=elapsed_ms, is_stale_cache=False)
                return

            # 2) Yerel depoda (LocalStorage) snapshot varsa 0ms göster + arka planda sessizce güncelle (SWR)
            snap = self.local_store.get_snapshot(tn)
            if snap and snap.get("shipment"):
                sh_snap = snap["shipment"]
                if self.current_user["rol"] != ROLE_COURIER or tr_lower(sh_snap.get("kurye_adi")) == tr_lower(self.current_user["ad_soyad"]):
                    self._render_tracking_bundle(snap, elapsed_ms=0.0, is_stale_cache=True)
                    seq_at_start = self._trk_render_seq
                    snap_sig = (sh_snap.get("durum"), sh_snap.get("guncelleme_zamani"), len(snap.get("history", [])))

                    def _revalidated(fresh_bundle: Optional[Dict[str, Any]]) -> None:
                        if not fresh_bundle or self._trk_render_seq != seq_at_start:
                            return
                        fsh = fresh_bundle["shipment"]
                        self.local_store.record(fsh["takip_no"], fresh_bundle)
                        fresh_sig = (fsh.get("durum"), fsh.get("guncelleme_zamani"), len(fresh_bundle.get("history", [])))
                        if fresh_sig != snap_sig:
                            self._render_tracking_bundle(fresh_bundle, elapsed_ms=0.5, is_stale_cache=False)
                        elif hasattr(self, "trk_perf_badge") and self.trk_perf_badge.winfo_exists():
                            self.trk_perf_badge.configure(text="⚡ 0ms Yerel Önbellek • ✔ Güncel Doğrulandı")

                    self.bg_runner.submit(self, lambda: self.db.get_tracking_bundle_cached(tn), on_success=_revalidated)
                    return

        # 3) Taze SQLite UNIQUE INDEX sorgusu
        t0 = time.perf_counter()
        bundle = self.db.get_tracking_bundle_cached(tn, force_refresh=force_fresh)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if not bundle:
            return
        sh = bundle["shipment"]
        if self.current_user["rol"] == ROLE_COURIER and tr_lower(sh.get("kurye_adi")) != tr_lower(self.current_user["ad_soyad"]):
            return
        self.local_store.record(sh["takip_no"], bundle)
        self._render_recent_tracking_chips()
        self._render_tracking_bundle(bundle, elapsed_ms=elapsed_ms, is_stale_cache=False)

    def _render_tracking_bundle(self, bundle: Dict[str, Any], elapsed_ms: float = 0.0, is_stale_cache: bool = False) -> None:
        self._trk_render_seq += 1
        render_seq = self._trk_render_seq
        self.fig_registry.close_group("tracking")
        self._clear(self.trk_body)
        pal = get_palette()
        sh = bundle["shipment"]
        stops = bundle.get("stops", [])
        history = bundle.get("history", [])
        self.last_queried_tracking = sh["takip_no"]
        rem_txt, delayed = get_delay_or_remaining_text(sh)
        progress = compute_progress(sh, stops)
        st_color = STATUS_COLORS.get(sh["durum"], pal["accent"])

        if delayed:
            wb = ctk.CTkFrame(self.trk_body, fg_color=pal["danger_bg"], corner_radius=12, border_width=1, border_color=pal["danger"])
            wb.pack(fill="x", pady=(0, 10))
            ctk.CTkLabel(wb, text=f"⚠️  GECİKME UYARISI: Tahmini teslimat ({format_dt_tr(sh['tahmini_teslimat'])}) aşıldı!  ({rem_txt})",
                         font=ctk.CTkFont(size=13, weight="bold"), text_color=pal["danger"]).pack(padx=16, pady=10, anchor="w")

        tc = self._card(self.trk_body)
        tc.pack(fill="x", pady=(0, 12))
        hdr = ctk.CTkFrame(tc, fg_color="transparent")
        hdr.pack(fill="x", padx=18, pady=(14, 8))
        ctk.CTkLabel(hdr, text=f"{sh['takip_no']}  •  {sh['gonderici_il']} ({sh['gonderici_ilce']})  →  {sh['alici_il']} ({sh['alici_ilce']})",
                     font=ctk.CTkFont(size=17, weight="bold")).pack(side="left")
        ctk.CTkLabel(hdr, text=f"  {sh['durum']}  ", font=ctk.CTkFont(size=12, weight="bold"),
                     fg_color=st_color, text_color="#FFFFFF", corner_radius=10, height=30).pack(side="right")

        src = bundle.get("source", "")
        if is_stale_cache:
            perf_txt = "⚡ 0ms Yerel Önbellek • Arka planda doğrulanıyor..."
        elif src == "ram_cache":
            perf_txt = f"⚡ RAM Önbellek (60s TTL) • {elapsed_ms:.2f} ms"
        else:
            perf_txt = f"⚡ UNIQUE INDEX Sorgusu • {elapsed_ms:.2f} ms"
        self.trk_perf_badge = ctk.CTkLabel(
            hdr, text=perf_txt, font=ctk.CTkFont(size=10, weight="bold"),
            text_color=pal["secondary"], padx=10,
        )
        self.trk_perf_badge.pack(side="right", padx=(0, 8))

        ig = ctk.CTkFrame(tc, fg_color="transparent")
        ig.pack(fill="x", padx=14, pady=(2, 10))
        for i in range(4):
            ig.columnconfigure(i, weight=1, uniform="ti")
        pin_line = f"  |  Teslim Kodu: {sh['teslim_kodu']}" if sh.get("teslim_kodu") else ""
        for idx, (lbl, body, clr) in enumerate([
            ("📍  MEVCUT KONUM & ŞUBE", f"{sh['mevcut_il']}\n{sh['mevcut_sube']}", pal["accent"]),
            ("🚛  ARAÇ, KURYE VE KALKIŞ", f"Plaka: {sh['arac_plaka'] or '-'}  |  Kurye: {sh['kurye_adi'] or '-'}\nKalkış: {format_dt_tr(sh['kalkis_zamani'])}", "#0D9488"),
            ("⏱️  TAHMİNİ TESLİMAT", f"{format_dt_tr(sh['tahmini_teslimat'])}\n{rem_txt}", pal["danger"] if delayed else pal["success"]),
            ("📦  PAKET, ÖDEME & PIN", f"{sh['agirlik']} kg / {sh['desi']} desi{pin_line}\n{sh['odeme_turu']} • {format_tl(float(sh['ucret']))}", "#D97706"),
        ]):
            bx = ctk.CTkFrame(ig, fg_color=pal["card_alt"], corner_radius=10, border_width=1, border_color=pal["border"])
            bx.grid(row=0, column=idx, padx=5, sticky="nsew")
            ctk.CTkLabel(bx, text=lbl, font=ctk.CTkFont(size=10, weight="bold"), text_color=clr, anchor="w").pack(fill="x", padx=12, pady=(8, 2))
            ctk.CTkLabel(bx, text=body, font=ctk.CTkFont(size=12), justify="left", anchor="w").pack(fill="x", padx=12, pady=(0, 9))

        pb = ctk.CTkFrame(tc, fg_color=pal["card_alt"], corner_radius=10)
        pb.pack(fill="x", padx=18, pady=(0, 12))
        extra = (f"  |  Özel: {sh['ozel_etiketler']}" if sh["ozel_etiketler"] else "") + (f"  |  Not: {sh['ozel_not']}" if sh["ozel_not"] else "")
        if sh.get("teslim_alan_ad"):
            extra += f"  |  Teslim Alan: {sh['teslim_alan_ad']}"
        if sh.get("teslim_edilememe_nedeni"):
            extra += f"  |  Teslim Edilememe Nedeni: {sh['teslim_edilememe_nedeni']}"
        ctk.CTkLabel(pb, text=f"Gönderici: {sh['gonderici_ad']} ({sh['gonderici_tel']})  •  Alıcı: {sh['alici_ad']} ({sh['alici_tel']}){extra}",
                     font=ctk.CTkFont(size=11), text_color=pal["text_muted"], anchor="w", justify="left", wraplength=1050).pack(fill="x", padx=12, pady=7)

        pc = self._card(self.trk_body)
        pc.pack(fill="x", pady=(0, 12))
        ph = ctk.CTkFrame(pc, fg_color="transparent")
        ph.pack(fill="x", padx=18, pady=(12, 6))
        ctk.CTkLabel(ph, text="🧭  İstikamet İlerleme Durumu ve Durak Zinciri", font=ctk.CTkFont(size=14, weight="bold")).pack(side="left")
        ctk.CTkLabel(ph, text=f"%{int(round(progress * 100))} Tamamlandı", font=ctk.CTkFont(size=13, weight="bold"),
                     text_color=pal["danger"] if sh["durum"] == "Teslim Edilemedi" else pal["success"]).pack(side="right")

        pbar = ctk.CTkProgressBar(pc, height=14, corner_radius=7, progress_color=pal["danger"] if sh["durum"] == "Teslim Edilemedi" else st_color)
        pbar.set(progress)
        pbar.pack(fill="x", padx=18, pady=(0, 10))

        cf = ctk.CTkFrame(pc, fg_color="transparent")
        cf.pack(fill="x", padx=14, pady=(0, 14))
        for i in range(len(stops)):
            cf.columnconfigure(i, weight=1, uniform="sc")
        for idx, st in enumerate(stops):
            ds = st["durak_durumu"]
            cbg, cfg, sym = ("#065F46", "#D1FAE5", "✔") if ds == "Tamamlandı" else ((pal["accent"], "#FFFFFF", "●") if ds == "Mevcut Konum" else (pal["card_alt"], pal["text_muted"], "○"))
            ch = ctk.CTkFrame(cf, fg_color=cbg, corner_radius=10, border_width=1, border_color=pal["border"])
            ch.grid(row=0, column=idx, padx=4, sticky="nsew")
            ctk.CTkLabel(ch, text=f"{sym} {st['sira_no']}. {st['il']}", font=ctk.CTkFont(size=11, weight="bold"), text_color=cfg).pack(padx=6, pady=(6, 1))
            short = st["sube_adi"].replace("Aktarma Merkezi", "Aktarma").replace("Şubesi", "Şb.")
            ctk.CTkLabel(ch, text=f"{short}\n{format_dt_tr(st['gerceklesen_zaman'] or st['planlanan_zaman'])}",
                         font=ctk.CTkFont(size=10), text_color=cfg, wraplength=150).pack(padx=6, pady=(0, 6))

        low = ctk.CTkFrame(self.trk_body, fg_color="transparent")
        low.pack(fill="both", expand=True)
        low.columnconfigure(0, weight=11, uniform="tl")
        low.columnconfigure(1, weight=10, uniform="tl")

        mc = self._card(low)
        mc.grid(row=0, column=0, padx=(0, 8), sticky="nsew")
        m_hdr = ctk.CTkFrame(mc, fg_color="transparent")
        m_hdr.pack(fill="x", padx=14, pady=(10, 4))

        mapview_mod = get_mapview_module()
        has_mapview = mapview_mod is not None
        if self._map_online_cache is None:
            self._map_online_cache = has_mapview and check_internet_tiles()
        use_live = bool(has_mapview and self._map_online_cache and self._prefer_live_map)

        mode_txt = "🌍 Canlı Harita (OpenStreetMap)" if use_live else "🗺️ Türkiye Koordinat Haritası"
        ctk.CTkLabel(m_hdr, text=mode_txt, font=ctk.CTkFont(size=13, weight="bold"), anchor="w").pack(side="left")

        if self.current_user["rol"] in (ROLE_ADMIN, ROLE_STAFF):
            sim_state = "disabled" if sh["durum"] == "Teslim Edildi" else "normal"
            ctk.CTkButton(
                m_hdr, text="⏩ Simülasyon İlerlet", width=150, height=28,
                fg_color="#059669" if sim_state == "normal" else pal["border"], hover_color="#047857",
                font=ctk.CTkFont(size=11, weight="bold"), state=sim_state,
                command=lambda kid=sh["id"], tn=sh["takip_no"]: self._advance_simulation_step(kid, tn),
            ).pack(side="right", padx=(6, 0))
        if sh["durum"] == "Teslim Edildi":
            ctk.CTkButton(
                m_hdr, text="📄 Tutanak", width=92, height=28, fg_color="#0F766E", hover_color="#115E59",
                font=ctk.CTkFont(size=11, weight="bold"), command=lambda s_obj=sh: self._generate_receipt_pdf_dialog(s_obj),
            ).pack(side="right", padx=(6, 0))
        if has_mapview and self._map_online_cache:
            ctk.CTkButton(
                m_hdr, text="Koordinat" if use_live else "Canlı Harita", width=86, height=28,
                fg_color=pal["card_alt"], text_color=pal["text"], border_width=1, border_color=pal["border"],
                font=ctk.CTkFont(size=11), command=lambda tn=sh["takip_no"]: self._toggle_map_engine(tn),
            ).pack(side="right", padx=(4, 0))

        # Ağır harita bileşenini geciktir (Lazy Render): önce metin ve zaman çizelgesi 0ms'de görünsün!
        map_holder = ctk.CTkFrame(mc, fg_color="transparent", height=390)
        map_holder.pack(fill="both", expand=True)
        map_loading = ctk.CTkLabel(
            map_holder, text="🗺️  Türkiye 81 İl rota haritası yükleniyor...",
            font=ctk.CTkFont(size=12, weight="bold"), text_color=pal["text_muted"],
        )
        map_loading.pack(expand=True, pady=120)

        def _mount_map_lazy() -> None:
            if self._trk_render_seq != render_seq or not map_holder.winfo_exists():
                return
            try:
                map_loading.destroy()
            except Exception:
                pass
            if use_live:
                try:
                    self._render_live_tkintermapview(map_holder, sh, stops)
                except Exception:
                    self._render_route_map(map_holder, sh, stops)
            else:
                self._render_route_map(map_holder, sh, stops)

        self.after(20, _mount_map_lazy)

        tabs = ctk.CTkTabview(low, fg_color=pal["card"], corner_radius=14, border_width=1, border_color=pal["border"], height=430)
        tabs.grid(row=0, column=1, padx=(8, 0), sticky="nsew")
        t1 = tabs.add("Hareket Çizelgesi")
        t2 = tabs.add("Durak Listesi")
        t3 = tabs.add("📩 Müşteri Bildirimleri")

        tl_sc = ctk.CTkScrollableFrame(t1, fg_color="transparent")
        tl_sc.pack(fill="both", expand=True)
        for idx, ev in enumerate(history):
            ec = STATUS_COLORS.get(ev["durum"], pal["accent"])
            is_last = idx == len(history) - 1
            card = ctk.CTkFrame(tl_sc, fg_color=pal["card_alt"], corner_radius=10, border_width=2 if is_last else 1, border_color=ec if is_last else pal["border"])
            card.pack(fill="x", padx=4, pady=5)
            hl = ctk.CTkFrame(card, fg_color="transparent")
            hl.pack(fill="x", padx=12, pady=(8, 2))
            ctk.CTkLabel(hl, text=f"●  {ev['durum']}", font=ctk.CTkFont(size=12, weight="bold"), text_color=ec).pack(side="left")
            ctk.CTkLabel(hl, text=format_dt_tr(ev["zaman"]), font=ctk.CTkFont(size=11, weight="bold"), text_color=pal["text_muted"]).pack(side="right")
            ctk.CTkLabel(card, text=f"{ev['il']}  —  {ev['sube']}", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").pack(fill="x", padx=12)
            meta = [x for x in [
                f"Araç: {ev['arac_plaka']}" if ev.get("arac_plaka") else "",
                f"Kurye: {ev['kurye_adi']}" if ev.get("kurye_adi") else "",
                f"Kalkış: {format_dt_tr(ev['kalkis_saati'])}" if ev.get("kalkis_saati") else "",
                f"Varış: {format_dt_tr(ev['varis_saati'])}" if ev.get("varis_saati") else "",
            ] if x]
            if meta:
                ctk.CTkLabel(card, text="  |  ".join(meta), font=ctk.CTkFont(size=11), text_color=pal["text_muted"], anchor="w", justify="left", wraplength=440).pack(fill="x", padx=12, pady=(2, 0))
            if ev.get("aciklama"):
                ctk.CTkLabel(card, text=ev["aciklama"], font=ctk.CTkFont(size=11), anchor="w", justify="left", wraplength=440).pack(fill="x", padx=12, pady=(3, 8))

        st_sc = ctk.CTkScrollableFrame(t2, fg_color="transparent")
        st_sc.pack(fill="both", expand=True)
        for st in stops:
            scard = ctk.CTkFrame(st_sc, fg_color=pal["card_alt"], corner_radius=10, border_width=1, border_color=pal["border"])
            scard.pack(fill="x", padx=4, pady=5)
            dc = pal["success"] if st["durak_durumu"] == "Tamamlandı" else (pal["accent"] if st["durak_durumu"] == "Mevcut Konum" else pal["text_muted"])
            ctk.CTkLabel(scard, text=f"{st['sira_no']}. {st['sube_adi']}  ({st['durak_tipi']})", font=ctk.CTkFont(size=12, weight="bold"), anchor="w").pack(fill="x", padx=12, pady=(8, 2))
            ctk.CTkLabel(scard, text=f"İl: {st['il']}  •  Durum: {st['durak_durumu']}\nPlanlanan: {format_dt_tr(st['planlanan_zaman'])}  |  Gerçekleşen: {format_dt_tr(st['gerceklesen_zaman'])}\nAraç: {st['arac_plaka'] or '-'}  |  Kurye: {st['kurye_adi'] or '-'}",
                         font=ctk.CTkFont(size=11), text_color=dc, anchor="w", justify="left").pack(fill="x", padx=12, pady=(0, 8))

        # Sekme 3: Bu kargo için otomatik oluşturulan Türkçe SMS & E-posta taslakları
        nt_sc = ctk.CTkScrollableFrame(t3, fg_color="transparent")
        nt_sc.pack(fill="both", expand=True)
        sh_notifs = self.db.get_customer_notifications(tracking_query=sh["takip_no"])
        if not sh_notifs:
            ctk.CTkLabel(nt_sc, text="Bu kargo için henüz müşteri bildirim taslağı yok.", text_color=pal["text_muted"]).pack(pady=24)
        for nf in sh_notifs:
            ncard = ctk.CTkFrame(nt_sc, fg_color=pal["card_alt"], corner_radius=10, border_width=1, border_color=pal["border"])
            ncard.pack(fill="x", padx=4, pady=5)
            nh = ctk.CTkFrame(ncard, fg_color="transparent")
            nh.pack(fill="x", padx=12, pady=(8, 2))
            k_clr = "#0D9488" if nf["kanal"] == "SMS" else "#D97706"
            ctk.CTkLabel(nh, text=f"[{nf['kanal']}]  {nf['konu']}", font=ctk.CTkFont(size=11, weight="bold"), text_color=k_clr).pack(side="left")
            ctk.CTkLabel(nh, text=format_dt_tr(nf["zaman"]), font=ctk.CTkFont(size=10), text_color=pal["text_muted"]).pack(side="right")
            ctk.CTkLabel(ncard, text=f"Alıcı: {nf['alici_ad']} ({nf['alici_iletisim']})\n{nf['mesaj']}",
                         font=ctk.CTkFont(size=11), anchor="w", justify="left", wraplength=440).pack(fill="x", padx=12, pady=(0, 8))

    def _render_live_tkintermapview(self, parent: ctk.CTkBaseClass, sh: Dict[str, Any], stops: List[Dict[str, Any]]) -> None:
        """İnternet ve tkintermapview varsa gerçek OpenStreetMap haritası üzerinde rota ve canlı konum çizer."""
        tmv = get_mapview_module()
        map_w = tmv.TkinterMapView(parent, corner_radius=10, height=390)
        map_w.pack(fill="both", expand=True, padx=10, pady=(4, 10))
        map_w.set_tile_server("https://a.tile.openstreetmap.org/{z}/{x}/{y}.png")

        coords: List[Tuple[float, float]] = []
        cur_idx = 0
        seen_cities: List[Tuple[str, float, float, str]] = []
        for st in stops:
            city = st["il"]
            if city not in TURKEY_CITIES:
                continue
            lat, lon, _, _ = TURKEY_CITIES[city]
            if seen_cities and seen_cities[-1][0] == city:
                if st["durak_durumu"] == "Mevcut Konum":
                    seen_cities[-1] = (city, lat, lon, "Mevcut Konum")
            else:
                seen_cities.append((city, lat, lon, st["durak_durumu"]))

        for i, (city, lat, lon, st_stat) in enumerate(seen_cities):
            coords.append((lat, lon))
            if st_stat == "Mevcut Konum":
                cur_idx = i
            lbl = f"★ {city} (Mevcut)" if st_stat == "Mevcut Konum" else (f"{city} (Çıkış)" if i == 0 else (f"{city} (Varış)" if i == len(seen_cities) - 1 else city))
            clr = "#EA580C" if st_stat == "Mevcut Konum" else ("#16A34A" if st_stat == "Tamamlandı" else "#D97706")
            map_w.set_marker(lat, lon, text=lbl, marker_color_circle=clr, marker_color_outside="#1C1917")

        if sh["durum"] == "Teslim Edildi":
            cur_idx = max(0, len(coords) - 1)
        if len(coords) >= 2:
            if cur_idx > 0:
                map_w.set_path(coords[:cur_idx + 1], color="#16A34A", width=5)
            if cur_idx < len(coords) - 1:
                map_w.set_path(coords[cur_idx:], color="#EA580C", width=4)
        if coords:
            avg_lat = sum(c[0] for c in coords) / len(coords)
            avg_lon = sum(c[1] for c in coords) / len(coords)
            map_w.set_position(avg_lat, avg_lon)
            map_w.set_zoom(6)

    def _render_route_map(self, parent: ctk.CTkBaseClass, sh: Dict[str, Any], stops: List[Dict[str, Any]]) -> None:
        _, Figure, FigureCanvasTkAgg, Line2D = ensure_matplotlib()
        from turkey_map import curved_arc_xy, draw_turkey_provinces_base
        pal = get_palette()
        is_dark = ctk.get_appearance_mode() == "Dark"
        self.fig_registry.close_group("tracking")
        fig = self.fig_registry.register("tracking", Figure(figsize=(6.3, 4.1), dpi=100, facecolor=pal["chart_bg"]))
        ax = fig.add_subplot(111)

        nodes: List[Dict[str, Any]] = []
        for st in stops:
            city = st["il"]
            if city not in TURKEY_CITIES:
                continue
            lat, lon, _, _ = TURKEY_CITIES[city]
            if nodes and nodes[-1]["il"] == city:
                if st["durak_durumu"] == "Mevcut Konum":
                    nodes[-1]["status"] = "Mevcut Konum"
                elif st["durak_durumu"] == "Tamamlandı" and nodes[-1]["status"] != "Mevcut Konum":
                    nodes[-1]["status"] = "Tamamlandı"
            else:
                nodes.append({"il": city, "lon": lon, "lat": lat, "status": st["durak_durumu"]})

        cur_i = 0
        for i, nd in enumerate(nodes):
            if nd["status"] == "Mevcut Konum":
                cur_i = i
                break
            if nd["status"] == "Tamamlandı":
                cur_i = i
        if sh["durum"] == "Teslim Edildi":
            cur_i = len(nodes) - 1

        hl_map: Dict[str, str] = {}
        for i, nd in enumerate(nodes):
            if i == 0:
                hl_map[nd["il"]] = "#14532D" if is_dark else "#BBF7D0"
            elif i == len(nodes) - 1:
                hl_map[nd["il"]] = "#7F1D1D" if is_dark else "#FECDD3"
            else:
                hl_map[nd["il"]] = "#453324" if is_dark else "#FDE68A"
        if nodes and 0 <= cur_i < len(nodes) and sh["durum"] != "Teslim Edildi":
            hl_map[nodes[cur_i]["il"]] = "#9A3412" if is_dark else "#FDBA74"
        draw_turkey_provinces_base(ax, pal, is_dark, highlight_cities=hl_map, show_hub_network=False)

        for i in range(len(nodes) - 1):
            n1, n2 = nodes[i], nodes[i + 1]
            done = i < cur_i or sh["durum"] == "Teslim Edildi"
            xs, ys = curved_arc_xy(n1["lon"], n1["lat"], n2["lon"], n2["lat"], bend=0.14)
            ax.plot(xs, ys, color="#16A34A" if done else "#EA580C", linewidth=3.0 if done else 2.2, linestyle="-" if done else "--", zorder=4)

        for i, nd in enumerate(nodes):
            is_o, is_d = (i == 0), (i == len(nodes) - 1)
            is_c = (i == cur_i and sh["durum"] != "Teslim Edildi")
            if is_c:
                ax.scatter(nd["lon"], nd["lat"], s=210, color="#EA580C", alpha=0.30, zorder=5)
                ax.scatter(nd["lon"], nd["lat"], s=90, color="#EA580C", edgecolors="#FFFFFF", linewidths=1.8, zorder=6)
            elif is_o:
                ax.scatter(nd["lon"], nd["lat"], s=85, color="#16A34A", edgecolors="#FFFFFF", linewidths=1.5, zorder=6)
            elif is_d:
                ax.scatter(nd["lon"], nd["lat"], s=95, color="#E11D48", marker="s", edgecolors="#FFFFFF", linewidths=1.5, zorder=6)
            else:
                ax.scatter(nd["lon"], nd["lat"], s=65, color="#16A34A" if i < cur_i else "#A89F96", edgecolors="#FFFFFF", linewidths=1.2, zorder=5)

            lbl = f"● {nd['il']} (Mevcut)" if is_c else (f"{nd['il']} (Çıkış)" if is_o and not is_d else (f"{nd['il']} (Varış)" if is_d and not is_o else nd["il"]))
            ax.text(nd["lon"], nd["lat"] + (0.35 if i % 2 == 0 else -0.45), lbl, fontsize=8.2,
                    fontweight="bold" if (is_c or is_o or is_d) else "normal", color=pal["text"], ha="center", va="center",
                    bbox=dict(boxstyle="round,pad=0.22", facecolor=pal["card"], edgecolor="#EA580C" if is_c else pal["border"], alpha=0.92), zorder=7)

        leg = ax.legend(handles=[
            Line2D([0], [0], color="#16A34A", lw=3, label="Tamamlanan Etap"),
            Line2D([0], [0], color="#EA580C", lw=2.2, ls="--", label="Kalan Etap"),
            Line2D([0], [0], marker="o", color="w", markerfacecolor="#EA580C", markersize=8, label="Mevcut Konum"),
        ], loc="lower left", fontsize=8, frameon=True, facecolor=pal["card"], edgecolor=pal["border"], labelcolor=pal["text"])
        leg.set_zorder(8)
        ax.set_xlim(25.3, 45.4)
        ax.set_ylim(35.2, 42.8)
        ax.set_xticks([])
        ax.set_yticks([])
        for sp in ax.spines.values():
            sp.set_color(pal["border"])

        fig.tight_layout(pad=0.6)
        cv = FigureCanvasTkAgg(fig, master=parent)
        cv.draw()
        cv.get_tk_widget().pack(fill="both", expand=True, padx=10, pady=(4, 10))

    # -------------------------------------------------------------------------
    # EKRAN 5: OPERASYON & KARGO LİSTESİ (ROL BAZLI SİLME KISITI + FİLO KONTROLÜ)
    # -------------------------------------------------------------------------
    def render_operations(self) -> None:
        pal = get_palette()
        is_admin = self.current_user["rol"] == ROLE_ADMIN
        wrap = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=16, pady=10)

        stats = self.db.get_dashboard_stats()
        if stats["delayed_count"] > 0:
            ab = ctk.CTkFrame(wrap, fg_color=pal["danger_bg"], corner_radius=10, border_width=1, border_color=pal["danger"])
            ab.pack(fill="x", pady=(0, 8))
            ctk.CTkLabel(ab, text=f"⚠️  DİKKAT: Tahmini teslimat süresini aşmış {stats['delayed_count']} gecikmiş kargo kırmızı ile vurgulanmıştır.",
                         font=ctk.CTkFont(size=12, weight="bold"), text_color=pal["danger"]).pack(side="left", padx=14, pady=8)
            ctk.CTkButton(ab, text="Sadece Gecikmişleri Göster", height=28, width=190, fg_color=pal["danger"], hover_color="#B91C1C",
                          command=self._filter_only_delayed).pack(side="right", padx=12, pady=6)

        self._op_smart_rows: Optional[List[Dict[str, Any]]] = None
        from smart_ui import build_smart_search_bar
        self.op_smart_bar = build_smart_search_bar(wrap, self, self._on_op_smart_results)

        fb = self._card(wrap, radius=12)
        fb.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(fb, text="🔎", font=ctk.CTkFont(size=15)).pack(side="left", padx=(12, 4), pady=10)
        self.op_search = ctk.CTkEntry(fb, width=250, height=34, placeholder_text="Takip no, gönderici, alıcı, il, şube veya plaka ara...")
        self.op_search.pack(side="left", padx=(0, 6), pady=10)
        self.op_search.bind("<KeyRelease>", lambda _e: self.debouncer.schedule(self, "op_search", 250, lambda: self._refresh_operations_table(reset_page=True)))
        ctk.CTkButton(fb, text="📷 QR", width=66, height=34, fg_color="#0D9488", hover_color="#0F766E",
                      font=ctk.CTkFont(size=12, weight="bold"), command=self._scan_into_operations).pack(side="left", padx=(0, 8), pady=10)

        self.op_status_filter = ctk.CTkComboBox(fb, values=["Tüm Durumlar", "⚠ Sadece Gecikmişler"] + STATUS_LIST, width=190, height=34, command=lambda _v: self._refresh_operations_table(reset_page=True))
        self.op_status_filter.set("⚠ Sadece Gecikmişler" if self.op_only_delayed else "Tüm Durumlar")
        self.op_only_delayed = False
        self.op_status_filter.pack(side="left", padx=(0, 8), pady=10)

        self.op_city_filter = ctk.CTkComboBox(fb, values=["Tüm İller"] + TURKEY_SORTED_CITIES, width=140, height=34, command=lambda _v: self._refresh_operations_table(reset_page=True))
        self.op_city_filter.set("Tüm İller")
        self.op_city_filter.pack(side="left", padx=(0, 8), pady=10)

        ctk.CTkButton(fb, text="Filtreyi Sıfırla", width=106, height=34, fg_color=pal["card_alt"], text_color=pal["text"],
                      border_width=1, border_color=pal["border"], hover_color=pal["border"], command=self._reset_op_filters).pack(side="left", padx=(0, 8), pady=10)
        self.op_count_lbl = ctk.CTkLabel(fb, text="", font=ctk.CTkFont(size=12, weight="bold"), text_color=pal["text_muted"])
        self.op_count_lbl.pack(side="right", padx=14)

        tcard = self._card(wrap, radius=12)
        tcard.pack(fill="both", expand=True, pady=(0, 10))
        tree_box = ctk.CTkFrame(tcard, fg_color="transparent")
        tree_box.pack(fill="both", expand=True)
        self.op_tree = self._build_treeview(tree_box, [
            ("takip_no", "Takip No", 130), ("durum", "Durum", 155), ("gecikme", "Zaman / Gecikme", 145),
            ("gonderici", "Gönderici", 155), ("alici", "Alıcı", 155), ("guzergah", "Güzergâh", 145),
            ("sube", "Mevcut Şube / Aktarma", 205), ("arac_kurye", "Plaka / Kurye", 160),
            ("eta", "Tahmini Teslimat", 125), ("ucret", "Ücret", 95),
        ], height=10)
        self.op_tree.configure(selectmode="extended")
        self.op_tree.bind("<<TreeviewSelect>>", self._on_op_select)
        self.op_tree.bind("<Double-1>", self._on_op_dblclick)
        self._op_paginator = TablePaginator(tcard, pal, self._render_operations_page, default_size=50)

        ec = self._card(wrap)
        ec.pack(fill="x")
        etop = ctk.CTkFrame(ec, fg_color="transparent")
        etop.pack(fill="x", padx=16, pady=(10, 6))
        self.op_sel_title = ctk.CTkLabel(etop, text="Operasyon Güncelleme — Tablodan kargo seçiniz (Çoklu seçim: Ctrl+Tık)", font=ctk.CTkFont(size=13, weight="bold"), text_color=pal["accent"])
        self.op_sel_title.pack(side="left")

        if is_admin:
            ctk.CTkButton(etop, text="🗑️ Sil", width=78, height=30, fg_color="transparent", border_width=1, border_color=pal["danger"],
                          text_color=pal["danger"], hover_color=pal["danger_bg"], command=self._delete_selected_shipment).pack(side="right", padx=(5, 0))
        ctk.CTkButton(etop, text="🏷️ 4'lü Toplu Etiket", width=124, height=30, fg_color="#0F766E", hover_color="#115E59", command=self._batch_labels_for_op).pack(side="right", padx=(4, 0))
        ctk.CTkButton(etop, text="🧾 KDV'li Fatura", width=106, height=30, fg_color="#7C3AED", hover_color="#6D28D9", command=self._invoice_for_selected_op).pack(side="right", padx=(4, 0))
        ctk.CTkButton(etop, text="🌐 Müşteri Kartı", width=108, height=30, fg_color="#0D9488", hover_color="#0F766E", command=self._share_selected_op).pack(side="right", padx=(4, 0))
        ctk.CTkButton(etop, text="🖨️ Tek Etiket", width=96, height=30, fg_color="#B45309", hover_color="#92400E", command=self._pdf_for_selected_op).pack(side="right", padx=(4, 0))
        ctk.CTkButton(etop, text="🧭 Rota", width=78, height=30, fg_color=pal["accent"], hover_color=pal["accent_hover"], command=self._track_selected_op).pack(side="right", padx=(4, 0))

        fg = ctk.CTkFrame(ec, fg_color="transparent")
        fg.pack(fill="x", padx=16, pady=(2, 12))
        for i in range(4):
            fg.columnconfigure(i, weight=1, uniform="opf")

        for col, txt in enumerate(["Yeni Durum *", "Bulunduğu İl *", "Şube / Aktarma Merkezi *", "Araç Plakası (Filo)"]):
            ctk.CTkLabel(fg, text=txt, font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=col, sticky="w", padx=4)
        self.op_durum = ctk.CTkComboBox(fg, values=STATUS_LIST)
        self.op_il = ctk.CTkComboBox(fg, values=TURKEY_SORTED_CITIES)
        self.op_sube = ctk.CTkComboBox(fg, values=self._get_branch_names(), command=self._on_op_branch_pick)
        self.op_plaka = ctk.CTkComboBox(fg, values=self._get_vehicle_dropdown_options())
        for col, wdg in enumerate((self.op_durum, self.op_il, self.op_sube, self.op_plaka)):
            wdg.grid(row=1, column=col, sticky="ew", padx=4, pady=(2, 8))

        for col, txt in enumerate(["Kurye Bilgisi", "Kalkış Saati (GG.AA.YYYY SS:DD)", "Varış Saati (GG.AA.YYYY SS:DD)", "Tahmini Teslimat *"]):
            ctk.CTkLabel(fg, text=txt, font=ctk.CTkFont(size=11, weight="bold")).grid(row=2, column=col, sticky="w", padx=4)
        self.op_kurye = ctk.CTkComboBox(fg, values=self._get_courier_names())
        self.op_kurye.grid(row=3, column=0, sticky="ew", padx=4, pady=(2, 8))

        kw = ctk.CTkFrame(fg, fg_color="transparent")
        kw.grid(row=3, column=1, sticky="ew", padx=4, pady=(2, 8))
        self.op_kalkis = ctk.CTkEntry(kw, placeholder_text="GG.AA.YYYY SS:DD")
        self.op_kalkis.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkButton(kw, text="Şimdi", width=52, height=28, command=lambda: self._set_now(self.op_kalkis)).pack(side="right")

        vw = ctk.CTkFrame(fg, fg_color="transparent")
        vw.grid(row=3, column=2, sticky="ew", padx=4, pady=(2, 8))
        self.op_varis = ctk.CTkEntry(vw, placeholder_text="GG.AA.YYYY SS:DD")
        self.op_varis.pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkButton(vw, text="Şimdi", width=52, height=28, command=lambda: self._set_now(self.op_varis)).pack(side="right")

        self.op_eta = ctk.CTkEntry(fg, placeholder_text="GG.AA.YYYY SS:DD")
        self.op_eta.grid(row=3, column=3, sticky="ew", padx=4, pady=(2, 8))

        self.op_not = ctk.CTkEntry(fg, placeholder_text="Hareket geçmişine eklenecek operasyon açıklaması (isteğe bağlı)...")
        self.op_not.grid(row=4, column=0, columnspan=3, sticky="ew", padx=4, pady=(2, 0))
        ctk.CTkButton(fg, text="💾  Güncelle & Geçmişe Ekle", height=34, font=ctk.CTkFont(size=13, weight="bold"),
                      fg_color=pal["success"], hover_color="#047857", command=self._save_operation_update).grid(row=4, column=3, sticky="ew", padx=4, pady=(2, 0))

        self._refresh_operations_table()

    def _filter_only_delayed(self) -> None:
        self.op_status_filter.set("⚠ Sadece Gecikmişler")
        self._refresh_operations_table(reset_page=True)

    def _on_op_smart_results(self, rows: List[Dict[str, Any]], summary_msg: str) -> None:
        self._op_smart_rows = rows if summary_msg else None
        self._refresh_operations_table(reset_page=True)

    def _reset_op_filters(self) -> None:
        self._op_smart_rows = None
        if hasattr(self, "op_smart_bar"):
            self.op_smart_bar["clear"]()
        self.op_search.delete(0, "end")
        self.op_status_filter.set("Tüm Durumlar")
        self.op_city_filter.set("Tüm İller")
        self._refresh_operations_table(reset_page=True)

    def _scan_into_operations(self) -> None:
        from scanner import scan_barcode_or_qr
        code, msg = scan_barcode_or_qr()
        if not code:
            messagebox.showwarning("Kamera / Tarama Bilgisi", msg)
            return
        self.op_search.delete(0, "end")
        self.op_search.insert(0, code)
        self._refresh_operations_table(reset_page=True)

    # -------------------------------------------------------------------------
    # YENİ EKRAN: GECİKME TAHMİNİ VE PERFORMANS ANALİZİ (ANALYTICS.PY)
    # -------------------------------------------------------------------------
    def render_analytics(self) -> None:
        pal = get_palette()
        tabs = ctk.CTkTabview(self.content_area, fg_color=pal["bg"], segmented_button_fg_color=pal["card"],
                              segmented_button_selected_color=pal["accent"], segmented_button_selected_hover_color=pal["accent_hover"])
        tabs.pack(fill="both", expand=True, padx=14, pady=(8, 12))
        tab_risk = tabs.add("🎯 Gecikme Tahmini & 60 Günlük Trend")
        tab_sla = tabs.add("🏆 Şube & Kurye Performans Karnesi (SLA)")
        tab_fin = tabs.add("💹 Gelir–Gider & Net Kâr")
        tab_kpi = tabs.add("🕵️ KPI Hedefleri & Hareketsiz Kargolar")

        # Tembel sekme yükleme (SLA, Net Kâr ve KPI Hedefleri yalnızca tıklandığında çizilir)
        loaded_tabs = {"risk": True, "sla": False, "fin": False, "kpi": False}

        def _on_an_tab_change() -> None:
            cur = tabs.get()
            if "SLA" in cur and not loaded_tabs["sla"]:
                loaded_tabs["sla"] = True
                from smart_ui import render_performance_scorecard_tab
                render_performance_scorecard_tab(tab_sla, self)
            elif "Net Kâr" in cur and not loaded_tabs["fin"]:
                loaded_tabs["fin"] = True
                from polish_ui import render_finance_profit_tab
                render_finance_profit_tab(tab_fin, self)
            elif "Hareketsiz" in cur and not loaded_tabs["kpi"]:
                loaded_tabs["kpi"] = True
                from planning_reports_ui import render_kpi_stale_tab
                render_kpi_stale_tab(tab_kpi, self)

        tabs.configure(command=_on_an_tab_change)
        self._an_tabs_widget = tabs
        self._an_tab_loader = _on_an_tab_change

        scroll = ctk.CTkScrollableFrame(tab_risk, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=4, pady=4)
        loading_lbl = ctk.CTkLabel(scroll, text="⏳  60 günlük performans ve gecikme riski hesaplanıyor...", font=ctk.CTkFont(size=13, weight="bold"), text_color=pal["accent"])
        loading_lbl.pack(pady=40)

        def _populate_risk(data: Dict[str, Any]) -> None:
            if not scroll.winfo_exists():
                return
            try:
                loading_lbl.destroy()
            except Exception:
                pass
            # 4 Analitik KPI Kartı
            kpi = ctk.CTkFrame(scroll, fg_color="transparent")
            kpi.pack(fill="x", pady=(0, 12))
            for i in range(4):
                kpi.columnconfigure(i, weight=1, uniform="akpi")
            for idx, (title, val, sub, clr) in enumerate([
                ("60 Gün Zamanında Oranı", f"%{data['on_time_rate']:.1f}", f"{data['delivered_count']} tamamlanan kargo", "#16A34A"),
                ("Ortalama Teslimat Süresi", f"{data['avg_delivery_hours']:.1f} saat", f"Ort. hat hızı: {data['avg_speed_kmh']} km/s", "#0D9488"),
                ("Yüksek Gecikme Riski", str(data["risk_summary"]["Yüksek"]), "Acil müdahale önerilen", "#E11D48"),
                ("Orta / Düşük Riskli", f"{data['risk_summary']['Orta']} / {data['risk_summary']['Düşük']}", "Aktif takip edilen kargolar", "#EA580C"),
            ]):
                c = self._card(kpi, border_color=clr if (idx == 2 and data["risk_summary"]["Yüksek"] > 0) else None)
                c.grid(row=0, column=idx, padx=5, sticky="nsew")
                ctk.CTkFrame(c, height=4, fg_color=clr, corner_radius=4).pack(fill="x", padx=12, pady=(10, 6))
                ctk.CTkLabel(c, text=title, font=ctk.CTkFont(size=11, weight="bold"), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=14)
                ctk.CTkLabel(c, text=val, font=ctk.CTkFont(size=22, weight="bold"), text_color=clr if idx == 2 else pal["text"], anchor="w").pack(fill="x", padx=14, pady=(4, 2))
                ctk.CTkLabel(c, text=sub, font=ctk.CTkFont(size=10), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=14, pady=(0, 10))

            # Gömülü 2 Matplotlib Grafiği (Lazy load + FigureRegistry ile bellek temizliği)
            _, Figure, FigureCanvasTkAgg, _ = ensure_matplotlib()
            cc = self._card(scroll)
            cc.pack(fill="x", padx=4, pady=(0, 12))
            fig = self.fig_registry.register("analytics", Figure(figsize=(11.4, 3.6), dpi=98, facecolor=pal["chart_bg"]))
            ax1, ax2 = fig.add_subplot(121), fig.add_subplot(122)
            for ax in (ax1, ax2):
                ax.set_facecolor(pal["chart_bg"])
                ax.tick_params(colors=pal["text"], labelsize=8.5)
                ax.spines["top"].set_visible(False)
                ax.spines["right"].set_visible(False)
                ax.spines["left"].set_color(pal["chart_grid"])
                ax.spines["bottom"].set_color(pal["chart_grid"])

            tr = data["trend_60d"]
            xs = list(range(len(tr)))
            on_v = [b["on_time"] for b in tr]
            lt_v = [b["late"] for b in tr]
            ax1.bar([x - 0.18 for x in xs], on_v, width=0.35, color="#16A34A", label="Zamanında")
            ax1.bar([x + 0.18 for x in xs], lt_v, width=0.35, color="#E11D48", label="Gecikmeli")
            ax1.set_xticks(xs)
            ax1.set_xticklabels([b["label"] for b in tr], rotation=18, ha="right", color=pal["text"], fontsize=8.5)
            ax1.set_title("Son 60 Günlük Teslimat Performans Trendi", color=pal["text"], fontsize=11, fontweight="bold", pad=8)
            ax1.grid(axis="y", linestyle="--", alpha=0.4, color=pal["chart_grid"])
            ax1.legend(facecolor=pal["card"], edgecolor=pal["border"], labelcolor=pal["text"], fontsize=8)

            r_lbls = ["Düşük Risk", "Orta Risk", "Yüksek Risk"]
            r_vals = [data["risk_summary"]["Düşük"], data["risk_summary"]["Orta"], data["risk_summary"]["Yüksek"]]
            r_clrs = ["#16A34A", "#EA580C", "#E11D48"]
            bars = ax2.bar(range(3), r_vals, color=r_clrs, width=0.52)
            ax2.set_xticks(range(3))
            ax2.set_xticklabels(r_lbls, color=pal["text"], fontsize=9.5, fontweight="bold")
            ax2.set_ylim(0, max(max(r_vals, default=1) + 1.5, 3))
            for b, v in zip(bars, r_vals):
                ax2.text(b.get_x() + b.get_width() / 2, b.get_height() + 0.12, str(v), ha="center", color=pal["text"], fontsize=10, fontweight="bold")
            ax2.set_title("Aktif Kargolar Gecikme Riski Dağılımı", color=pal["text"], fontsize=11, fontweight="bold", pad=8)
            ax2.grid(axis="y", linestyle="--", alpha=0.4, color=pal["chart_grid"])

            fig.tight_layout(pad=1.8)
            cv = FigureCanvasTkAgg(fig, master=cc)
            cv.draw()
            cv.get_tk_widget().pack(fill="both", expand=True, padx=10, pady=8)

            hdr_f = self._card(scroll, radius=12)
            hdr_f.pack(fill="x", padx=4, pady=(0, 8))
            ctk.CTkLabel(hdr_f, text="🎯  Aktif Gönderiler Gecikme Riski & Tahmini Gecikme Analizi (Çift tıkla takip et)",
                         font=ctk.CTkFont(size=13, weight="bold")).pack(side="left", padx=14, pady=10)
            self.an_risk_filter = ctk.CTkSegmentedButton(hdr_f, values=["Tümü", "Yüksek", "Orta", "Düşük"], command=lambda _v: self._refresh_analytics_table())
            self.an_risk_filter.set("Tümü")
            self.an_risk_filter.pack(side="right", padx=14, pady=8)

            tcard = self._card(scroll, radius=12)
            tcard.pack(fill="both", expand=True, padx=4, pady=(0, 8))
            self.an_tree = self._build_treeview(tcard, [
                ("takip", "Takip No", 125), ("risk", "Risk Seviyesi", 105), ("puan", "Risk Skoru", 82),
                ("gecikme", "Tahmini Gecikme", 130), ("guzergah", "Güzergâh", 145), ("durum", "Mevcut Durum", 145),
                ("mesafe", "Mesafe / Aktarma", 120), ("eta", "Planlanan ETA", 125), ("neden", "Analiz & Risk Gerekçeleri", 320),
            ], height=11)
            self.an_tree.bind("<Double-1>", self._on_analytics_dblclick)
            self._an_cached_preds = data["predictions"]
            self._refresh_analytics_table()

        def _compute_analytics() -> Dict[str, Any]:
            from analytics import compute_performance_metrics
            return compute_performance_metrics(self.db)

        self.bg_runner.submit(self, _compute_analytics, on_success=_populate_risk)

    def _refresh_analytics_table(self) -> None:
        for i in self.an_tree.get_children():
            self.an_tree.delete(i)
        rf = self.an_risk_filter.get()
        for idx, p in enumerate(self._an_cached_preds):
            if rf != "Tümü" and p["risk_seviyesi"] != rf:
                continue
            r_lvl = p["risk_seviyesi"]
            tag = "delayed" if r_lvl == "Yüksek" else ("out" if r_lvl == "Orta" else "delivered")
            badge = f"🔴 {r_lvl}" if r_lvl == "Yüksek" else (f"🟡 {r_lvl}" if r_lvl == "Orta" else f"🟢 {r_lvl}")
            self.an_tree.insert("", "end", iid=p["takip_no"], values=(
                p["takip_no"], badge, f"%{p['risk_puani']}", p["tahmini_gecikme_metin"],
                p["guzergah"], p["durum"], f"{p['mesafe_km']:.0f} km / {p['kalan_aktarma']} akt.",
                p["eta"], p["nedenler"],
            ), tags=(tag,))

    def _on_analytics_dblclick(self, _e: Any) -> None:
        sel = self.an_tree.selection()
        if sel:
            self.open_tracking_for(sel[0])

    def _refresh_operations_table(self, reset_page: bool = False) -> None:
        if not hasattr(self, "op_tree") or not self.op_tree.winfo_exists():
            return
        q = tr_lower(self.op_search.get().strip())
        sf, cf = self.op_status_filter.get(), self.op_city_filter.get()
        all_sh = self._op_smart_rows if self._op_smart_rows is not None else self.db.get_all_shipments()
        rows = []
        for s in all_sh:
            dl = is_shipment_delayed(s)
            if sf == "⚠ Sadece Gecikmişler" and not dl:
                continue
            if sf not in ("Tüm Durumlar", "⚠ Sadece Gecikmişler") and s["durum"] != sf:
                continue
            if cf != "Tüm İller" and cf not in (s["gonderici_il"], s["alici_il"], s["mevcut_il"]):
                continue
            if q and q not in tr_lower(" ".join([s["takip_no"], s["gonderici_ad"], s["alici_ad"], s["gonderici_il"],
                                                  s["alici_il"], s["mevcut_il"], s["mevcut_sube"], s["arac_plaka"], s["kurye_adi"], s["durum"]])):
                continue
            rows.append(s)

        self._op_filtered_rows = rows
        self.op_count_lbl.configure(text=f"Filtrelenen: {len(rows)} / {len(all_sh)} kargo")
        if reset_page and self._op_paginator:
            self._op_paginator.reset_page()
        self._render_operations_page()

    def _render_operations_page(self) -> None:
        if not hasattr(self, "op_tree") or not self.op_tree.winfo_exists():
            return
        for i in self.op_tree.get_children():
            self.op_tree.delete(i)
        page_rows = self._op_paginator.slice_rows(self._op_filtered_rows) if self._op_paginator else self._op_filtered_rows
        target = None
        for idx, s in enumerate(page_rows):
            rt, dl = get_delay_or_remaining_text(s)
            tag = "delayed" if dl else ("delivered" if s["durum"] == "Teslim Edildi" else ("out" if s["durum"] == "Dağıtıma Çıktı" else ("even" if idx % 2 == 0 else "odd")))
            rem_disp = f"⚠ {rt}" if dl else ("✔ Teslim Edildi" if s["durum"] == "Teslim Edildi" else rt)
            iid = str(s["id"])
            self.op_tree.insert("", "end", iid=iid, values=(
                s["takip_no"], s["durum"], rem_disp, s["gonderici_ad"], s["alici_ad"],
                f"{s['gonderici_il']} → {s['alici_il']}", s["mevcut_sube"],
                f"{s['arac_plaka'] or '-'} / {s['kurye_adi'] or '-'}", format_dt_tr(s["tahmini_teslimat"]), format_tl(float(s["ucret"])),
            ), tags=(tag,))
            if self.selected_op_kargo_id == s["id"]:
                target = iid
        pick = target or (str(page_rows[0]["id"]) if page_rows else None)
        if pick:
            self.op_tree.selection_set(pick)
            self.op_tree.see(pick)
            self._load_op_form(int(pick))

    def _on_op_select(self, _e: Any) -> None:
        sel = self.op_tree.selection()
        if sel:
            self._load_op_form(int(sel[0]))

    def _on_op_dblclick(self, _e: Any) -> None:
        sel = self.op_tree.selection()
        sh = self.db.get_shipment_by_id(int(sel[0])) if sel else None
        if sh:
            self.open_tracking_for(sh["takip_no"])

    def _on_op_branch_pick(self, branch_name: str) -> None:
        if branch_name in self._stop_city_map:
            self.op_il.set(self._stop_city_map[branch_name])

    def _load_op_form(self, kargo_id: int) -> None:
        sh = self.db.get_shipment_by_id(kargo_id)
        if not sh:
            return
        self.selected_op_kargo_id = kargo_id
        stops = self.db.get_shipment_stops(kargo_id)
        rt, dl = get_delay_or_remaining_text(sh)
        self.op_sel_title.configure(text=f"Seçili: {sh['takip_no']} ({sh['gonderici_il']} → {sh['alici_il']}) • {sh['agirlik']} kg/{sh['desi']} desi • {rt}{' [⚠ GECİKMİŞ]' if dl else ''}")

        self._stop_city_map = {st["sube_adi"]: st["il"] for st in stops}
        for b in self.db.get_all_branches(only_active=True):
            self._stop_city_map.setdefault(b["sube_adi"], b["il"])
        for c, h in HUB_NAMES.items():
            self._stop_city_map.setdefault(h, c)
        self.op_sube.configure(values=list(self._stop_city_map.keys()))

        veh_opts = self._get_vehicle_dropdown_options()
        self.op_plaka.configure(values=veh_opts)
        matched_v = next((o for o in veh_opts if self._extract_plate(o) == (sh["arac_plaka"] or "").upper()), sh["arac_plaka"] or veh_opts[0])
        self.op_plaka.set(matched_v)

        self.op_durum.set(sh["durum"])
        self.op_il.set(sh["mevcut_il"])
        self.op_sube.set(sh["mevcut_sube"])
        self.op_kurye.set(sh["kurye_adi"] or self._get_courier_names()[0])
        for ent, val in [(self.op_kalkis, sh["kalkis_zamani"]), (self.op_varis, sh["varis_zamani"]), (self.op_eta, sh["tahmini_teslimat"])]:
            ent.delete(0, "end")
            if val:
                ent.insert(0, format_dt_tr(val))
        self.op_not.delete(0, "end")

    def _save_operation_update(self) -> None:
        if not self.selected_op_kargo_id:
            messagebox.showwarning("Seçim Gerekli", "Lütfen güncellemek için tablodan bir kargo seçiniz.")
            return
        try:
            st, il, sb = self.op_durum.get().strip(), self.op_il.get().strip(), self.op_sube.get().strip()
            if st not in STATUS_LIST:
                raise ValueError("Lütfen geçerli bir kargo durumu seçiniz.")
            if il not in TURKEY_CITIES:
                raise ValueError("Lütfen geçerli bir il seçiniz.")
            if not sb:
                raise ValueError("Şube / Aktarma merkezi boş bırakılamaz.")
            k_iso = parse_dt_tr(self.op_kalkis.get(), "Kalkış Saati") if self.op_kalkis.get().strip() else ""
            v_iso = parse_dt_tr(self.op_varis.get(), "Varış Saati") if self.op_varis.get().strip() else ""
            e_iso = parse_dt_tr(self.op_eta.get(), "Tahmini Teslimat")
            if k_iso and v_iso and datetime.strptime(v_iso, "%Y-%m-%d %H:%M") < datetime.strptime(k_iso, "%Y-%m-%d %H:%M"):
                raise ValueError("Varış saati, kalkış saatinden erken olamaz.")

            plate = self._extract_plate(self.op_plaka.get())
            self.db.update_shipment_operation(
                self.current_user, self.selected_op_kargo_id, st, il, sb, plate,
                self.op_kurye.get().strip(), k_iso, v_iso, e_iso, self.op_not.get().strip(),
            )
            self._update_delayed_badge()
            self._refresh_operations_table()
            messagebox.showinfo("Operasyon Güncellendi", "Kargo durumu güncellendi, hareket geçmişi ve denetim kaydı oluşturuldu.")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Doğrulama / Kapasite Uyarısı", str(exc))
        except Exception as exc:
            messagebox.showerror("Güncelleme Hatası", f"İşlem sırasında hata oluştu:\n{exc}")

    def _track_selected_op(self) -> None:
        sh = self.db.get_shipment_by_id(self.selected_op_kargo_id) if self.selected_op_kargo_id else None
        if sh:
            self.open_tracking_for(sh["takip_no"])

    def _pdf_for_selected_op(self) -> None:
        sh = self.db.get_shipment_by_id(self.selected_op_kargo_id) if self.selected_op_kargo_id else None
        if not sh:
            messagebox.showwarning("Seçim Gerekli", "Lütfen PDF etiket oluşturmak için tablodan bir kargo seçiniz.")
            return
        self._generate_pdf_dialog(sh)

    def _share_selected_op(self) -> None:
        sh = self.db.get_shipment_by_id(self.selected_op_kargo_id) if self.selected_op_kargo_id else None
        if not sh:
            messagebox.showwarning("Seçim Gerekli", "Lütfen müşteri takip kartı oluşturmak için tablodan bir kargo seçiniz.")
            return
        from ops_tools_ui import open_customer_share_dialog
        open_customer_share_dialog(self, sh)

    def _invoice_for_selected_op(self) -> None:
        sh = self.db.get_shipment_by_id(self.selected_op_kargo_id) if self.selected_op_kargo_id else None
        if not sh:
            messagebox.showwarning("Seçim Gerekli", "Lütfen KDV'li fatura oluşturmak için tablodan bir kargo seçiniz.")
            return
        path = filedialog.asksaveasfilename(
            title="KDV'li Fatura PDF Kaydet",
            defaultextension=".pdf",
            initialfile=f"Fatura_{sh['takip_no']}.pdf",
            filetypes=[("PDF Dosyası", "*.pdf")],
        )
        if not path:
            return
        cfg = self.db.get_settings()

        def _work() -> None:
            from polish_core import generate_vat_invoice_pdf
            generate_vat_invoice_pdf(sh, path, cfg)

        def _done(_res: Any) -> None:
            self.db.log_audit(
                self.current_user,
                "PDF KDV'li Fatura",
                f"Operasyon ekranından %20 KDV'li PDF fatura oluşturuldu: {os.path.basename(path)}",
                tracking_no=sh["takip_no"],
            )
            if messagebox.askyesno("Fatura Oluşturuldu", f"KDV'li e-Arşiv PDF Fatura kaydedildi:\n{path}\n\nŞimdi açmak ister misiniz?"):
                from reports import open_file_os
                open_file_os(path)

        self.run_async_export("KDV'li fatura hazırlanıyor...", _work, _done, "Fatura Hatası")

    def _batch_labels_for_op(self) -> None:
        sel_iids = list(self.op_tree.selection())
        target_ids: List[int] = []
        if len(sel_iids) >= 2:
            target_ids = [int(i) for i in sel_iids]
        else:
            all_filtered_ids = [int(s["id"]) for s in self._op_filtered_rows] if self._op_filtered_rows else [int(i) for i in self.op_tree.get_children()]
            if not all_filtered_ids:
                messagebox.showwarning("Kayıt Yok", "Toplu etiket basılacak listelenmiş kargo bulunamadı.")
                return
            if len(sel_iids) == 1 and len(all_filtered_ids) > 1:
                use_all = messagebox.askyesnocancel(
                    "4'lü Toplu Etiket Seçimi",
                    f"Tabloda yalnızca 1 kargo seçili (Çoklu seçim için Ctrl+Tık kullanabilirsiniz).\n\n"
                    f"• EVET: Filtrelenen tüm {len(all_filtered_ids)} kargo için A4 4'lü etiket PDF oluştur\n"
                    f"• HAYIR: Sadece seçili 1 kargo için oluştur",
                )
                if use_all is None:
                    return
                target_ids = all_filtered_ids if use_all else [int(i) for i in sel_iids]
            else:
                target_ids = [int(i) for i in sel_iids] if sel_iids else all_filtered_ids

        shipments = [s for s in (self.db.get_shipment_by_id(kid) for kid in target_ids) if s]
        if not shipments:
            messagebox.showwarning("Kayıt Bulunamadı", "Seçili kargolar veritabanında bulunamadı.")
            return

        path = filedialog.asksaveasfilename(
            title="4'lü Toplu Kargo Etiketi (A4 PDF) Kaydet",
            defaultextension=".pdf",
            initialfile=f"Toplu_Etiket_{len(shipments)}_Adet_{datetime.now():%Y%m%d_%H%M}.pdf",
            filetypes=[("PDF Dosyası", "*.pdf")],
        )
        if not path:
            return
        cfg = self.db.get_settings()

        def _work() -> None:
            from polish_core import generate_batch_labels_pdf
            generate_batch_labels_pdf(shipments, path, cfg)

        def _done(_res: Any) -> None:
            self.db.log_audit(
                self.current_user,
                "Toplu PDF Etiket",
                f"{len(shipments)} kargo için A4 4'lü toplu etiket PDF oluşturuldu: {os.path.basename(path)}",
            )
            if messagebox.askyesno(
                "Toplu Etiket Oluşturuldu",
                f"{len(shipments)} gönderi için A4'e 4'lü kesim çizgili PDF kaydedildi:\n{path}\n\nŞimdi açmak ister misiniz?",
            ):
                from reports import open_file_os
                open_file_os(path)

        self.run_async_export(f"{len(shipments)} etiket hazırlanıyor...", _work, _done, "Toplu Etiket Hatası")

    def _delete_selected_shipment(self) -> None:
        if self.current_user["rol"] != ROLE_ADMIN:
            messagebox.showwarning("Yetkisiz İşlem", "Kayıt silme işlemi yalnızca Yönetici (Admin) tarafından yapılabilir.")
            return
        sh = self.db.get_shipment_by_id(self.selected_op_kargo_id) if self.selected_op_kargo_id else None
        if not sh:
            messagebox.showwarning("Uyarı", "Lütfen silmek için tablodan bir kargo seçiniz.")
            return
        if messagebox.askyesno(
            "Silme Onayı (Çöp Kutusu)",
            f"{sh['takip_no']} numaralı kargo silinip Çöp Kutusuna taşınsın mı?\n\n(Gerekirse Admin Paneli → Çöp Kutusu sekmesinden tek tıkla geri yükleyebilirsiniz.)",
        ):
            try:
                self.db.delete_shipment(self.current_user, sh["id"])
                self.selected_op_kargo_id = None
                self._update_delayed_badge()
                self._refresh_operations_table()
            except (ValueError, PermissionError) as exc:
                messagebox.showwarning("Uyarı", str(exc))

    # -------------------------------------------------------------------------
    # EKRAN 6: ŞUBE VE AKTARMA MERKEZİ YÖNETİMİ
    # -------------------------------------------------------------------------
    def render_branches(self) -> None:
        pal = get_palette()
        wrap = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=16, pady=10)

        fbar = self._card(wrap, radius=12)
        fbar.pack(fill="x", pady=(0, 8))
        self.br_search = ctk.CTkEntry(fbar, width=260, height=34, placeholder_text="Şube adı, il, ilçe veya telefon ara...")
        self.br_search.pack(side="left", padx=(12, 10), pady=10)
        self.br_search.bind("<KeyRelease>", lambda _e: self.debouncer.schedule(self, "br_search", 250, self._refresh_branches_table))
        self.br_type_filter = ctk.CTkComboBox(fbar, values=["Tüm Tipler"] + BRANCH_TYPES, width=160, height=34, command=lambda _v: self._refresh_branches_table())
        self.br_type_filter.set("Tüm Tipler")
        self.br_type_filter.pack(side="left", padx=(0, 10), pady=10)
        self.br_city_filter = ctk.CTkComboBox(fbar, values=["Tüm İller"] + TURKEY_SORTED_CITIES, width=150, height=34, command=lambda _v: self._refresh_branches_table())
        self.br_city_filter.set("Tüm İller")
        self.br_city_filter.pack(side="left", padx=(0, 10), pady=10)
        self.br_count_lbl = ctk.CTkLabel(fbar, text="", font=ctk.CTkFont(size=12, weight="bold"), text_color=pal["text_muted"])
        self.br_count_lbl.pack(side="right", padx=14)

        tcard = self._card(wrap, radius=12)
        tcard.pack(fill="both", expand=True, pady=(0, 10))
        self.br_tree = self._build_treeview(tcard, [
            ("ad", "Şube / Aktarma Merkezi Adı", 245), ("tip", "Tip", 130), ("il", "İl", 105),
            ("ilce", "İlçe", 110), ("tel", "Telefon", 130), ("saat", "Günlük Çıkış Saatleri", 185),
            ("adres", "Açık Adres", 260), ("durum", "Durum", 80),
        ], height=9)
        self.br_tree.bind("<<TreeviewSelect>>", self._on_branch_select)

        fc = self._card(wrap)
        fc.pack(fill="x")
        ft = ctk.CTkFrame(fc, fg_color="transparent")
        ft.pack(fill="x", padx=16, pady=(10, 4))
        self.br_form_lbl = ctk.CTkLabel(ft, text="Şube / Aktarma Merkezi Ekle veya Düzenle", font=ctk.CTkFont(size=14, weight="bold"), text_color=pal["accent"])
        self.br_form_lbl.pack(side="left")
        ctk.CTkButton(ft, text="🗑️ Sil", width=84, height=28, fg_color="transparent", border_width=1, border_color=pal["danger"], text_color=pal["danger"], command=self._delete_branch).pack(side="right", padx=(6, 0))
        ctk.CTkButton(ft, text="➕ Yeni Kayıt Modu", width=135, height=28, fg_color=pal["card_alt"], text_color=pal["text"], border_width=1, border_color=pal["border"], command=self._clear_branch_form).pack(side="right")

        fg = ctk.CTkFrame(fc, fg_color="transparent")
        fg.pack(fill="x", padx=16, pady=(2, 12))
        for i in range(4):
            fg.columnconfigure(i, weight=1, uniform="brf")
        for col, txt in enumerate(["Şube / Merkez Adı *", "Tip *", "İl *", "İlçe *"]):
            ctk.CTkLabel(fg, text=txt, font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=col, sticky="w", padx=4)
        self.br_name = ctk.CTkEntry(fg, placeholder_text="Örn. Konya Selçuklu Şubesi")
        self.br_type = ctk.CTkComboBox(fg, values=BRANCH_TYPES)
        self.br_type.set("Şube")
        self.br_il = ctk.CTkComboBox(fg, values=TURKEY_SORTED_CITIES)
        self.br_il.set("İstanbul")
        self.br_ilce = ctk.CTkEntry(fg, placeholder_text="Örn. Beşiktaş")
        for col, w in enumerate((self.br_name, self.br_type, self.br_il, self.br_ilce)):
            w.grid(row=1, column=col, sticky="ew", padx=4, pady=(2, 8))

        for col, txt in enumerate(["Telefon *", "Günlük Araç Çıkış Saatleri *", "Açık Adres *", "Durum & Kaydet"]):
            ctk.CTkLabel(fg, text=txt, font=ctk.CTkFont(size=11, weight="bold")).grid(row=2, column=col, sticky="w", padx=4)
        self.br_tel = ctk.CTkEntry(fg, placeholder_text="0212 000 00 00")
        self.br_hours = ctk.CTkEntry(fg, placeholder_text="08:30, 14:00, 19:30")
        self.br_addr = ctk.CTkEntry(fg, placeholder_text="Mahalle, cadde, no")
        self.br_tel.grid(row=3, column=0, sticky="ew", padx=4, pady=(2, 4))
        self.br_hours.grid(row=3, column=1, sticky="ew", padx=4, pady=(2, 4))
        self.br_addr.grid(row=3, column=2, sticky="ew", padx=4, pady=(2, 4))

        act = ctk.CTkFrame(fg, fg_color="transparent")
        act.grid(row=3, column=3, sticky="ew", padx=4, pady=(2, 4))
        self.br_active = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(act, text="Aktif", variable=self.br_active, width=62).pack(side="left", padx=(0, 6))
        ctk.CTkButton(act, text="💾 Kaydet", height=32, fg_color=pal["success"], hover_color="#047857", font=ctk.CTkFont(size=12, weight="bold"), command=self._save_branch).pack(side="right", fill="x", expand=True)

        self._refresh_branches_table()

    def _refresh_branches_table(self) -> None:
        for i in self.br_tree.get_children():
            self.br_tree.delete(i)
        q = tr_lower(self.br_search.get().strip())
        tf, cf = self.br_type_filter.get(), self.br_city_filter.get()
        all_b = self.db.get_all_branches()
        rows = [
            b for b in all_b
            if (tf == "Tüm Tipler" or b["tip"] == tf)
            and (cf == "Tüm İller" or b["il"] == cf)
            and (not q or q in tr_lower(f"{b['sube_adi']} {b['il']} {b['ilce']} {b['telefon']} {b['adres']}"))
        ]
        self.br_count_lbl.configure(text=f"Toplam: {len(rows)} şube/merkez")
        for idx, b in enumerate(rows):
            tag = "delayed" if not b["aktif"] else ("out" if b["tip"] == "Aktarma Merkezi" else ("even" if idx % 2 == 0 else "odd"))
            self.br_tree.insert("", "end", iid=str(b["id"]), values=(
                b["sube_adi"], b["tip"], b["il"], b["ilce"], b["telefon"], b["cikis_saatleri"], b["adres"], "Aktif" if b["aktif"] else "Pasif",
            ), tags=(tag,))

    def _on_branch_select(self, _e: Any) -> None:
        sel = self.br_tree.selection()
        if not sel:
            return
        bid = int(sel[0])
        b = next((x for x in self.db.get_all_branches() if x["id"] == bid), None)
        if not b:
            return
        self.selected_branch_id = bid
        self.br_form_lbl.configure(text=f"Düzenleniyor: {b['sube_adi']}")
        for ent, val in [(self.br_name, b["sube_adi"]), (self.br_ilce, b["ilce"]), (self.br_tel, b["telefon"]), (self.br_hours, b["cikis_saatleri"]), (self.br_addr, b["adres"])]:
            ent.delete(0, "end")
            ent.insert(0, val)
        self.br_type.set(b["tip"])
        self.br_il.set(b["il"])
        self.br_active.set(bool(b["aktif"]))

    def _clear_branch_form(self) -> None:
        self.selected_branch_id = None
        self.br_form_lbl.configure(text="Yeni Şube / Aktarma Merkezi Ekle")
        for ent in (self.br_name, self.br_ilce, self.br_tel, self.br_hours, self.br_addr):
            ent.delete(0, "end")
        self.br_active.set(True)

    def _save_branch(self) -> None:
        try:
            self.db.save_branch(
                self.current_user, self.br_name.get(), self.br_type.get(), self.br_il.get(),
                self.br_ilce.get(), self.br_addr.get(), self.br_tel.get(), self.br_hours.get(),
                1 if self.br_active.get() else 0, self.selected_branch_id,
            )
            self._clear_branch_form()
            self._refresh_branches_table()
            messagebox.showinfo("Başarılı", "Şube / Aktarma merkezi kaydedildi.")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Doğrulama Hatası", str(exc))

    def _delete_branch(self) -> None:
        if not self.selected_branch_id:
            messagebox.showwarning("Uyarı", "Lütfen silmek için listeden bir şube seçiniz.")
            return
        if messagebox.askyesno("Silme Onayı", "Seçili şube/aktarma merkezi silinsin mi?"):
            try:
                self.db.delete_branch(self.current_user, self.selected_branch_id)
                self._clear_branch_form()
                self._refresh_branches_table()
            except (ValueError, PermissionError) as exc:
                messagebox.showwarning("Uyarı", str(exc))

    # -------------------------------------------------------------------------
    # EKRAN 7: ARAÇ FİLOSU VE KURYE YÖNETİMİ
    # -------------------------------------------------------------------------
    def render_fleet(self) -> None:
        pal = get_palette()
        tabs = ctk.CTkTabview(self.content_area, fg_color=pal["bg"], corner_radius=12)
        tabs.pack(fill="both", expand=True, padx=18, pady=10)
        t_veh = tabs.add("🚛  Araç Filosu Yönetimi")
        t_cour = tabs.add("🛵  Kurye Zimmet ve Performans Özeti")

        # --- Sekme 1: Araç Filosu ---
        veh_scroll = ctk.CTkScrollableFrame(t_veh, fg_color="transparent")
        veh_scroll.pack(fill="both", expand=True)
        fbar = self._card(veh_scroll, radius=12)
        fbar.pack(fill="x", pady=(4, 8))
        self.fl_search = ctk.CTkEntry(fbar, width=250, height=34, placeholder_text="Plaka, araç tipi, şube veya kurye ara...")
        self.fl_search.pack(side="left", padx=(12, 10), pady=8)
        self.fl_search.bind("<KeyRelease>", lambda _e: self.debouncer.schedule(self, "fl_search", 250, self._refresh_fleet_table))
        self.fl_status_filter = ctk.CTkComboBox(fbar, values=["Tüm Durumlar"] + VEHICLE_STATUSES, width=165, height=34, command=lambda _v: self._refresh_fleet_table())
        self.fl_status_filter.set("Tüm Durumlar")
        self.fl_status_filter.pack(side="left", padx=(0, 10), pady=8)
        self.fl_info_lbl = ctk.CTkLabel(fbar, text="", font=ctk.CTkFont(size=12, weight="bold"), text_color=pal["text_muted"])
        self.fl_info_lbl.pack(side="right", padx=14)

        tcard = self._card(veh_scroll, radius=12)
        tcard.pack(fill="both", expand=True, pady=(0, 10))
        self.fl_tree = self._build_treeview(tcard, [
            ("plaka", "Plaka", 115), ("tip", "Araç Tipi", 160), ("durum", "Durum", 95),
            ("sube", "Bağlı Şube / Aktarma", 220), ("kg", "Yük / Maks. Ağırlık", 145),
            ("desi", "Yük / Maks. Desi", 140), ("doluluk", "Doluluk %", 85),
            ("kargo", "Aktif Kargo", 85), ("kurye", "Varsayılan Kurye", 140),
        ], height=9)
        self.fl_tree.bind("<<TreeviewSelect>>", self._on_vehicle_select)

        fc = self._card(veh_scroll)
        fc.pack(fill="x")
        ft = ctk.CTkFrame(fc, fg_color="transparent")
        ft.pack(fill="x", padx=16, pady=(10, 4))
        self.fl_form_lbl = ctk.CTkLabel(ft, text="Araç Ekle veya Güncelle (Bakımdaki araçlar kargoya atanamaz)", font=ctk.CTkFont(size=13, weight="bold"), text_color=pal["accent"])
        self.fl_form_lbl.pack(side="left")
        ctk.CTkButton(ft, text="🗑️ Sil", width=84, height=28, fg_color="transparent", border_width=1, border_color=pal["danger"], text_color=pal["danger"], command=self._delete_vehicle).pack(side="right", padx=(6, 0))
        ctk.CTkButton(ft, text="➕ Yeni Araç Modu", width=130, height=28, fg_color=pal["card_alt"], text_color=pal["text"], border_width=1, border_color=pal["border"], command=self._clear_vehicle_form).pack(side="right")

        fg = ctk.CTkFrame(fc, fg_color="transparent")
        fg.pack(fill="x", padx=16, pady=(2, 12))
        for i in range(4):
            fg.columnconfigure(i, weight=1, uniform="flf")
        for col, txt in enumerate(["Araç Plakası *", "Araç Tipi *", "Maks. Ağırlık (kg) *", "Maks. Desi Kapasitesi *"]):
            ctk.CTkLabel(fg, text=txt, font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=col, sticky="w", padx=4)
        self.fl_plaka = ctk.CTkEntry(fg, placeholder_text="34 ANL 999")
        self.fl_tip = ctk.CTkComboBox(fg, values=VEHICLE_TYPES)
        self.fl_tip.set(VEHICLE_TYPES[0])
        self.fl_max_kg = ctk.CTkEntry(fg, placeholder_text="1500")
        self.fl_max_desi = ctk.CTkEntry(fg, placeholder_text="1800")
        for col, w in enumerate((self.fl_plaka, self.fl_tip, self.fl_max_kg, self.fl_max_desi)):
            w.grid(row=1, column=col, sticky="ew", padx=4, pady=(2, 8))

        for col, txt in enumerate(["Bağlı Olduğu Şube *", "Araç Durumu *", "Varsayılan Kurye", "Notlar & Kaydet"]):
            ctk.CTkLabel(fg, text=txt, font=ctk.CTkFont(size=11, weight="bold")).grid(row=2, column=col, sticky="w", padx=4)
        br_opts = self._get_branch_names()
        self.fl_sube = ctk.CTkComboBox(fg, values=br_opts)
        self.fl_sube.set(br_opts[0])
        self.fl_durum = ctk.CTkComboBox(fg, values=VEHICLE_STATUSES)
        self.fl_durum.set("Müsait")
        self.fl_kurye = ctk.CTkComboBox(fg, values=[""] + self._get_courier_names())
        self.fl_kurye.set("")
        self.fl_sube.grid(row=3, column=0, sticky="ew", padx=4, pady=(2, 4))
        self.fl_durum.grid(row=3, column=1, sticky="ew", padx=4, pady=(2, 4))
        self.fl_kurye.grid(row=3, column=2, sticky="ew", padx=4, pady=(2, 4))

        nw = ctk.CTkFrame(fg, fg_color="transparent")
        nw.grid(row=3, column=3, sticky="ew", padx=4, pady=(2, 4))
        self.fl_not = ctk.CTkEntry(nw, placeholder_text="Bakım / araç notu")
        self.fl_not.pack(side="left", fill="x", expand=True, padx=(0, 6))
        ctk.CTkButton(nw, text="💾 Kaydet", width=95, height=32, fg_color=pal["success"], hover_color="#047857", font=ctk.CTkFont(size=12, weight="bold"), command=self._save_vehicle).pack(side="right")

        self._refresh_fleet_table()

        # --- Sekme 2: Kurye Zimmet ve Performans Özeti ---
        ccard = self._card(t_cour, radius=12)
        ccard.pack(fill="both", expand=True, pady=6)
        ct = self._build_treeview(ccard, [
            ("ad", "Kurye Ad Soyad", 180), ("user", "Kullanıcı Adı", 120), ("sube", "Bağlı Şube", 210),
            ("hesap", "Hesap Durumu", 105), ("aktif", "Aktif Zimmet", 105), ("dagitim", "Dağıtımda", 95),
            ("bugun", "Bugün Teslim", 105), ("toplam", "Toplam Teslim", 110), ("basarisiz", "Teslim Edilemeyen", 130),
        ], height=14)
        today = datetime.now().strftime("%Y-%m-%d")
        for idx, cu in enumerate(self.db.get_active_couriers()):
            mine = self.db.get_courier_shipments(cu["ad_soyad"])
            act_c = sum(1 for s in mine if s["durum"] != "Teslim Edildi")
            out_c = sum(1 for s in mine if s["durum"] == "Dağıtıma Çıktı")
            tod_c = sum(1 for s in mine if s["durum"] == "Teslim Edildi" and (s.get("teslim_zamani") or "").startswith(today))
            tot_c = sum(1 for s in mine if s["durum"] == "Teslim Edildi")
            fail_c = sum(1 for s in mine if s["durum"] == "Teslim Edilemedi")
            tag = "delayed" if not cu["aktif"] else ("even" if idx % 2 == 0 else "odd")
            ct.insert("", "end", values=(
                cu["ad_soyad"], cu["kullanici_adi"], cu["bagli_sube"] or "-", "Aktif" if cu["aktif"] else "Pasif",
                act_c, out_c, tod_c, tot_c, fail_c,
            ), tags=(tag,))

    def _refresh_fleet_table(self) -> None:
        for i in self.fl_tree.get_children():
            self.fl_tree.delete(i)
        q = tr_lower(self.fl_search.get().strip())
        sf = self.fl_status_filter.get()
        all_v = self.db.get_all_vehicles()
        rows = [
            v for v in all_v
            if (sf == "Tüm Durumlar" or v["durum"] == sf)
            and (not q or q in tr_lower(f"{v['plaka']} {v['arac_tipi']} {v['bagli_sube']} {v['varsayilan_kurye']}"))
        ]
        bkm = sum(1 for v in all_v if v["durum"] == "Bakımda")
        self.fl_info_lbl.configure(text=f"Filo: {len(all_v)} araç  •  Bakımda: {bkm}  •  Listelenen: {len(rows)}")
        for idx, v in enumerate(rows):
            tag = "delayed" if v["durum"] == "Bakımda" else ("delivered" if v["durum"] == "Müsait" else "out")
            self.fl_tree.insert("", "end", iid=str(v["id"]), values=(
                v["plaka"], v["arac_tipi"], v["durum"], v["bagli_sube"],
                f"{v['mevcut_yuk_kg']:.1f} / {v['max_agirlik_kg']:.0f} kg",
                f"{v['mevcut_yuk_desi']:.1f} / {v['max_desi']:.0f}",
                f"%{v['doluluk_yuzde']:.1f}", v["aktif_kargo_sayisi"], v["varsayilan_kurye"] or "-",
            ), tags=(tag,))

    def _on_vehicle_select(self, _e: Any) -> None:
        sel = self.fl_tree.selection()
        if not sel:
            return
        vid = int(sel[0])
        v = next((x for x in self.db.get_all_vehicles() if x["id"] == vid), None)
        if not v:
            return
        self.selected_vehicle_id = vid
        self.fl_form_lbl.configure(text=f"Düzenleniyor: {v['plaka']} ({v['durum']} • Mevcut Yük: {v['mevcut_yuk_kg']} kg / {v['mevcut_yuk_desi']} desi)")
        for ent, val in [(self.fl_plaka, v["plaka"]), (self.fl_max_kg, str(v["max_agirlik_kg"])), (self.fl_max_desi, str(v["max_desi"])), (self.fl_not, v["notlar"])]:
            ent.delete(0, "end")
            ent.insert(0, val)
        self.fl_tip.set(v["arac_tipi"])
        self.fl_sube.set(v["bagli_sube"])
        self.fl_durum.set(v["durum"])
        self.fl_kurye.set(v["varsayilan_kurye"] or "")

    def _clear_vehicle_form(self) -> None:
        self.selected_vehicle_id = None
        self.fl_form_lbl.configure(text="Yeni Araç Ekle")
        for ent in (self.fl_plaka, self.fl_max_kg, self.fl_max_desi, self.fl_not):
            ent.delete(0, "end")
        self.fl_durum.set("Müsait")
        self.fl_kurye.set("")

    def _save_vehicle(self) -> None:
        try:
            mkg = parse_positive_float(self.fl_max_kg.get(), "Maksimum Ağırlık (kg)")
            mds = parse_positive_float(self.fl_max_desi.get(), "Maksimum Desi")
            self.db.save_vehicle(
                self.current_user, self.fl_plaka.get(), self.fl_tip.get(), mkg, mds,
                self.fl_sube.get(), self.fl_durum.get(), self.fl_kurye.get(), self.fl_not.get(), self.selected_vehicle_id,
            )
            self._clear_vehicle_form()
            self._refresh_fleet_table()
            messagebox.showinfo("Başarılı", "Araç filosu kaydı güncellendi.")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Doğrulama Hatası", str(exc))

    def _delete_vehicle(self) -> None:
        if not self.selected_vehicle_id:
            messagebox.showwarning("Uyarı", "Lütfen silmek için listeden bir araç seçiniz.")
            return
        if messagebox.askyesno("Silme Onayı", "Seçili araç filodan kalıcı olarak silinsin mi?"):
            try:
                self.db.delete_vehicle(self.current_user, self.selected_vehicle_id)
                self._clear_vehicle_form()
                self._refresh_fleet_table()
            except (ValueError, PermissionError) as exc:
                messagebox.showwarning("Uyarı", str(exc))

    # -------------------------------------------------------------------------
    # EKRAN 8: ADMIN PANELİ (KULLANICILAR, DENETİM, AYARLAR/TARİFE, YEDEKLEME)
    # -------------------------------------------------------------------------
    def render_admin_panel(self) -> None:
        if self.current_user["rol"] != ROLE_ADMIN:
            messagebox.showwarning("Yetkisiz Erişim", "Admin Paneli yalnızca Yönetici yetkisine sahip kullanıcılar içindir.")
            return
        pal = get_palette()
        tabs = ctk.CTkTabview(self.content_area, fg_color=pal["bg"], corner_radius=12)
        tabs.pack(fill="both", expand=True, padx=18, pady=10)

        t_users = tabs.add("👥 Kullanıcı & Rol Yönetimi")
        t_audit = tabs.add("📜 Denetim Kayıtları")
        t_notifs = tabs.add("📩 Müşteri Bildirimleri")
        t_cfg = tabs.add("⚙️ Genel Ayarlar & Tarifeler")
        t_bk = tabs.add("💾 Veritabanı & Demo")
        t_trash = tabs.add("🗑️ Çöp Kutusu (Geri Al)")

        self._build_admin_users_tab(t_users)

        # Diğer Admin sekmeleri yalnızca seçildiklerinde tembel (lazy) olarak yüklenir
        admin_loaded = {"audit": False, "notifs": False, "cfg": False, "bk": False, "trash": False}

        def _on_admin_tab_change() -> None:
            cur = tabs.get()
            if "Denetim" in cur and not admin_loaded["audit"]:
                admin_loaded["audit"] = True
                self._build_admin_audit_tab(t_audit)
            elif "Bildirim" in cur and not admin_loaded["notifs"]:
                admin_loaded["notifs"] = True
                self._build_admin_notifs_tab(t_notifs)
            elif "Ayarlar" in cur and not admin_loaded["cfg"]:
                admin_loaded["cfg"] = True
                self._build_admin_settings_tab(t_cfg)
            elif "Veritabanı" in cur and not admin_loaded["bk"]:
                admin_loaded["bk"] = True
                self._build_admin_backup_tab(t_bk)
            elif "Çöp Kutusu" in cur and not admin_loaded["trash"]:
                admin_loaded["trash"] = True
                from polish_ui import render_trash_tab
                render_trash_tab(t_trash, self)

        tabs.configure(command=_on_admin_tab_change)
        self._admin_tabs_widget = tabs
        self._admin_tab_loader = _on_admin_tab_change

    # --- Admin Sekme 1: Kullanıcı & Rol Yönetimi ---
    def _build_admin_users_tab(self, parent: ctk.CTkBaseClass) -> None:
        pal = get_palette()
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.pack(fill="both", expand=True)
        tcard = self._card(scroll, radius=12)
        tcard.pack(fill="both", expand=True, pady=(4, 10))
        self.usr_tree = self._build_treeview(tcard, [
            ("id", "ID", 46), ("uname", "Kullanıcı Adı", 118), ("ad", "Ad Soyad", 155),
            ("eposta", "E-posta", 170), ("sehir", "Şehir", 95),
            ("rol", "Rol", 120), ("sube", "Bağlı Şube", 185), ("durum", "Durum", 80), ("tarih", "Kayıt Tarihi", 125),
        ], height=9)
        self.usr_tree.bind("<<TreeviewSelect>>", self._on_user_select)

        fc = self._card(scroll)
        fc.pack(fill="x")
        ft = ctk.CTkFrame(fc, fg_color="transparent")
        ft.pack(fill="x", padx=16, pady=(10, 4))
        self.usr_form_lbl = ctk.CTkLabel(ft, text="Yeni Kullanıcı Ekle veya Seçili Kullanıcıyı Düzenle", font=ctk.CTkFont(size=13, weight="bold"), text_color=pal["accent"])
        self.usr_form_lbl.pack(side="left")
        ctk.CTkButton(ft, text="🗑️ Kullanıcıyı Sil", width=130, height=28, fg_color="transparent", border_width=1, border_color=pal["danger"],
                      text_color=pal["danger"], hover_color=pal["danger_bg"], command=self._delete_user).pack(side="right", padx=(6, 0))
        ctk.CTkButton(ft, text="➕ Yeni Kullanıcı Modu", width=155, height=28, fg_color=pal["card_alt"], text_color=pal["text"],
                      border_width=1, border_color=pal["border"], command=self._clear_user_form).pack(side="right")

        fg = ctk.CTkFrame(fc, fg_color="transparent")
        fg.pack(fill="x", padx=16, pady=(2, 12))
        for i in range(4):
            fg.columnconfigure(i, weight=1, uniform="uf")
        for col, txt in enumerate(["Kullanıcı Adı *", "Ad Soyad *", "Rol *", "Bağlı Şube"]):
            ctk.CTkLabel(fg, text=txt, font=ctk.CTkFont(size=11, weight="bold")).grid(row=0, column=col, sticky="w", padx=4)
        self.usr_uname = ctk.CTkEntry(fg, placeholder_text="örn. personel2")
        self.usr_fname = ctk.CTkEntry(fg, placeholder_text="Ad Soyad")
        self.usr_role = ctk.CTkComboBox(fg, values=ROLE_LIST)
        self.usr_role.set(ROLE_STAFF)
        brs = self._get_branch_names(include_genel=True)
        self.usr_sube = ctk.CTkComboBox(fg, values=brs)
        self.usr_sube.set(brs[0])
        for col, w in enumerate((self.usr_uname, self.usr_fname, self.usr_role, self.usr_sube)):
            w.grid(row=1, column=col, sticky="ew", padx=4, pady=(2, 8))

        ctk.CTkLabel(fg, text="Şifre (Güncellemede boş bırakılırsa değişmez)", font=ctk.CTkFont(size=11, weight="bold")).grid(row=2, column=0, columnspan=2, sticky="w", padx=4)
        self.usr_pass = ctk.CTkEntry(fg, placeholder_text="En az 4 karakter (hashlib PBKDF2-SHA256 ile saklanır)", show="•")
        self.usr_pass.grid(row=3, column=0, columnspan=2, sticky="ew", padx=4, pady=(2, 4))

        self.usr_active = tk.BooleanVar(value=True)
        ctk.CTkCheckBox(fg, text="Hesap Aktif (Giriş Yapabilir)", variable=self.usr_active).grid(row=3, column=2, sticky="w", padx=10, pady=(2, 4))
        ctk.CTkButton(fg, text="💾  Kaydet / Güncelle", height=34, fg_color=pal["success"], hover_color="#047857",
                      font=ctk.CTkFont(size=13, weight="bold"), command=self._save_user).grid(row=3, column=3, sticky="ew", padx=4, pady=(2, 4))

        self._refresh_users_table()

    def _refresh_users_table(self) -> None:
        for i in self.usr_tree.get_children():
            self.usr_tree.delete(i)
        for idx, u in enumerate(self.db.get_all_users()):
            tag = "delayed" if not u["aktif"] else ("out" if u["rol"] == ROLE_ADMIN else ("even" if idx % 2 == 0 else "odd"))
            self.usr_tree.insert("", "end", iid=str(u["id"]), values=(
                u["id"], u["kullanici_adi"], u["ad_soyad"], u.get("eposta") or "-", u.get("sehir") or "-",
                u["rol"], u["bagli_sube"] or "-", "Aktif" if u["aktif"] else "Pasif", format_dt_tr(u["olusturma_zamani"]),
            ), tags=(tag,))

    def _on_user_select(self, _e: Any) -> None:
        sel = self.usr_tree.selection()
        if not sel:
            return
        uid = int(sel[0])
        u = next((x for x in self.db.get_all_users() if x["id"] == uid), None)
        if not u:
            return
        self.selected_user_id = uid
        self.usr_form_lbl.configure(text=f"Kullanıcı Düzenleniyor: {u['kullanici_adi']} ({u['rol']})")
        self.usr_uname.configure(state="normal")
        self.usr_uname.delete(0, "end")
        self.usr_uname.insert(0, u["kullanici_adi"])
        self.usr_uname.configure(state="readonly")
        self.usr_fname.delete(0, "end")
        self.usr_fname.insert(0, u["ad_soyad"])
        self.usr_role.set(u["rol"])
        self.usr_sube.set(u["bagli_sube"] or "Genel Merkez")
        self.usr_pass.delete(0, "end")
        self.usr_active.set(bool(u["aktif"]))

    def _clear_user_form(self) -> None:
        self.selected_user_id = None
        self.usr_form_lbl.configure(text="Yeni Kullanıcı Ekle")
        self.usr_uname.configure(state="normal")
        for ent in (self.usr_uname, self.usr_fname, self.usr_pass):
            ent.delete(0, "end")
        self.usr_role.set(ROLE_STAFF)
        self.usr_active.set(True)

    def _save_user(self) -> None:
        try:
            if self.selected_user_id:
                self.db.update_user(
                    self.current_user, self.selected_user_id, self.usr_fname.get(),
                    self.usr_role.get(), self.usr_sube.get(), 1 if self.usr_active.get() else 0, self.usr_pass.get(),
                )
                messagebox.showinfo("Kullanıcı Güncellendi", "Kullanıcı bilgileri güvenli şekilde güncellendi.")
            else:
                self.db.create_user(
                    self.current_user, self.usr_uname.get(), self.usr_pass.get(),
                    self.usr_fname.get(), self.usr_role.get(), self.usr_sube.get(),
                )
                messagebox.showinfo("Kullanıcı Eklendi", "Yeni kullanıcı oluşturuldu ve şifresi hashlib ile şifrelendi.")
            self._clear_user_form()
            self._refresh_users_table()
            self._refresh_audit_table()
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Kullanıcı Yönetimi Uyarısı", str(exc))

    def _delete_user(self) -> None:
        if not self.selected_user_id:
            messagebox.showwarning("Uyarı", "Lütfen silmek için listeden bir kullanıcı seçiniz.")
            return
        if messagebox.askyesno("Silme Onayı", "Seçili kullanıcı hesabı kalıcı olarak silinsin mi?"):
            try:
                self.db.delete_user(self.current_user, self.selected_user_id)
                self._clear_user_form()
                self._refresh_users_table()
                self._refresh_audit_table()
            except (ValueError, PermissionError) as exc:
                messagebox.showwarning("Güvenlik Kısıtı", str(exc))

    # --- Admin Sekme 2: Denetim Kayıtları (Audit Logs) ---
    def _build_admin_audit_tab(self, parent: ctk.CTkBaseClass) -> None:
        pal = get_palette()
        fbar = self._card(parent, radius=12)
        fbar.pack(fill="x", pady=(4, 8))
        users = ["Tümü"] + [u["kullanici_adi"] for u in self.db.get_all_users()] + ["sistem"]
        ctk.CTkLabel(fbar, text="Kullanıcı:", font=ctk.CTkFont(size=12, weight="bold")).pack(side="left", padx=(12, 6), pady=10)
        self.aud_user = ctk.CTkComboBox(fbar, values=users, width=140, height=34, command=lambda _v: self._refresh_audit_table())
        self.aud_user.set("Tümü")
        self.aud_user.pack(side="left", padx=(0, 10), pady=10)

        ctk.CTkLabel(fbar, text="İşlem Türü:", font=ctk.CTkFont(size=12, weight="bold")).pack(side="left", padx=(4, 6), pady=10)
        self.aud_action = ctk.CTkComboBox(fbar, values=["Tümü"] + AUDIT_ACTION_TYPES, width=215, height=34, command=lambda _v: self._refresh_audit_table())
        self.aud_action.set("Tümü")
        self.aud_action.pack(side="left", padx=(0, 10), pady=10)

        self.aud_search = ctk.CTkEntry(fbar, width=220, height=34, placeholder_text="Takip no veya detay ara...")
        self.aud_search.pack(side="left", padx=(0, 10), pady=10)
        self.aud_search.bind("<KeyRelease>", lambda _e: self.debouncer.schedule(self, "aud_search", 250, self._refresh_audit_table))

        ctk.CTkButton(fbar, text="Sıfırla", width=80, height=34, fg_color=pal["card_alt"], text_color=pal["text"], border_width=1, border_color=pal["border"], command=self._reset_audit_filters).pack(side="left")
        self.aud_cnt_lbl = ctk.CTkLabel(fbar, text="", font=ctk.CTkFont(size=12, weight="bold"), text_color=pal["text_muted"])
        self.aud_cnt_lbl.pack(side="right", padx=14)

        tcard = self._card(parent, radius=12)
        tcard.pack(fill="both", expand=True)
        self.aud_tree = self._build_treeview(tcard, [
            ("zaman", "Tarih-Saat", 135), ("user", "Kullanıcı", 110), ("rol", "Rol", 125),
            ("islem", "İşlem Türü", 205), ("takip", "Takip No", 135), ("detay", "İşlem Detayı", 460),
        ], height=16)
        self._refresh_audit_table()

    def _reset_audit_filters(self) -> None:
        self.aud_user.set("Tümü")
        self.aud_action.set("Tümü")
        self.aud_search.delete(0, "end")
        self._refresh_audit_table()

    def _refresh_audit_table(self) -> None:
        if not hasattr(self, "aud_tree") or not self.aud_tree.winfo_exists():
            return
        for i in self.aud_tree.get_children():
            self.aud_tree.delete(i)
        logs = self.db.get_audit_logs(self.aud_user.get(), self.aud_search.get(), self.aud_action.get())
        self.aud_cnt_lbl.configure(text=f"Kayıt: {len(logs)}")
        for idx, lg in enumerate(logs):
            tag = "delayed" if "Silindi" in lg["islem_turu"] or "Teslim Edilemedi" in lg["islem_turu"] else (
                "delivered" if "Teslim Edildi" in lg["islem_turu"] else ("even" if idx % 2 == 0 else "odd")
            )
            self.aud_tree.insert("", "end", values=(
                format_dt_tr(lg["zaman"]), lg["kullanici_adi"], lg["kullanici_rol"],
                lg["islem_turu"], lg["takip_no"] or "-", lg["detay"],
            ), tags=(tag,))

    # --- Admin Sekme 3: Genel Ayarlar & Tarife Yönetimi ---
    def _build_admin_notifs_tab(self, parent: ctk.CTkBaseClass) -> None:
        pal = get_palette()
        fbar = self._card(parent, radius=12)
        fbar.pack(fill="x", pady=(4, 8))
        ctk.CTkLabel(fbar, text="Kanal:", font=ctk.CTkFont(size=12, weight="bold")).pack(side="left", padx=(12, 6), pady=10)
        self.nt_channel = ctk.CTkComboBox(fbar, values=["Tümü", "SMS", "E-posta"], width=120, height=34, command=lambda _v: self._refresh_admin_notifs())
        self.nt_channel.set("Tümü")
        self.nt_channel.pack(side="left", padx=(0, 10), pady=10)
        self.nt_search = ctk.CTkEntry(fbar, width=280, height=34, placeholder_text="Takip no, alıcı adı veya mesaj içeriği ara...")
        self.nt_search.pack(side="left", padx=(0, 10), pady=10)
        self.nt_search.bind("<KeyRelease>", lambda _e: self.debouncer.schedule(self, "nt_search", 250, self._refresh_admin_notifs))
        self.nt_cnt_lbl = ctk.CTkLabel(fbar, text="", font=ctk.CTkFont(size=12, weight="bold"), text_color=pal["text_muted"])
        self.nt_cnt_lbl.pack(side="right", padx=14)

        tcard = self._card(parent, radius=12)
        tcard.pack(fill="both", expand=True, pady=(0, 8))
        self.nt_tree = self._build_treeview(tcard, [
            ("zaman", "Tarih-Saat", 130), ("takip", "Takip No", 125), ("kanal", "Kanal", 75),
            ("durum", "Tetikleyen Durum", 155), ("alici", "Alıcı", 150), ("iletisim", "Telefon / E-posta", 175), ("konu", "Konu", 260),
        ], height=11)
        self.nt_tree.bind("<<TreeviewSelect>>", self._on_admin_notif_select)

        pcard = self._card(parent, radius=12)
        pcard.pack(fill="x")
        ctk.CTkLabel(pcard, text="📩  Seçili Bildirim Taslağı Önizlemesi", font=ctk.CTkFont(size=12, weight="bold"), text_color=pal["accent"], anchor="w").pack(fill="x", padx=14, pady=(8, 4))
        self.nt_preview = ctk.CTkTextbox(pcard, height=110, font=ctk.CTkFont(size=12))
        self.nt_preview.pack(fill="x", padx=14, pady=(0, 10))
        self._nt_rows_map: Dict[str, Dict[str, Any]] = {}
        self._refresh_admin_notifs()

    def _refresh_admin_notifs(self) -> None:
        for i in self.nt_tree.get_children():
            self.nt_tree.delete(i)
        rows = self.db.get_customer_notifications(self.nt_search.get(), self.nt_channel.get())
        self.nt_cnt_lbl.configure(text=f"Kayıt: {len(rows)}")
        self._nt_rows_map = {}
        for idx, n in enumerate(rows):
            iid = str(n["id"])
            self._nt_rows_map[iid] = n
            tag = "out" if n["kanal"] == "SMS" else ("even" if idx % 2 == 0 else "odd")
            self.nt_tree.insert("", "end", iid=iid, values=(
                format_dt_tr(n["zaman"]), n["takip_no"], n["kanal"], n["durum_tetikleyici"],
                n["alici_ad"], n["alici_iletisim"], n["konu"],
            ), tags=(tag,))

    def _on_admin_notif_select(self, _e: Any) -> None:
        sel = self.nt_tree.selection()
        if not sel or sel[0] not in self._nt_rows_map:
            return
        n = self._nt_rows_map[sel[0]]
        self.nt_preview.configure(state="normal")
        self.nt_preview.delete("1.0", "end")
        self.nt_preview.insert("1.0", f"[{n['kanal']}] Kime: {n['alici_ad']} <{n['alici_iletisim']}>\nKonu: {n['konu']}\n\n{n['mesaj']}")
        self.nt_preview.configure(state="disabled")

    def _build_admin_settings_tab(self, parent: ctk.CTkBaseClass) -> None:
        pal = get_palette()
        cfg = self.db.get_settings()
        scroll = ctk.CTkScrollableFrame(parent, fg_color="transparent")
        scroll.pack(fill="both", expand=True, pady=6)

        grid = ctk.CTkFrame(scroll, fg_color="transparent")
        grid.pack(fill="x")
        grid.columnconfigure(0, weight=1, uniform="cfg")
        grid.columnconfigure(1, weight=1, uniform="cfg")

        c1 = self._card(grid)
        c1.grid(row=0, column=0, padx=(0, 8), sticky="nsew")
        ctk.CTkLabel(c1, text="🏢  Firma Kimliği ve Temel Ücret Tarifesi", font=ctk.CTkFont(size=14, weight="bold"), text_color=pal["accent"], anchor="w").pack(fill="x", padx=16, pady=(14, 8))
        self.cfg_entries: Dict[str, ctk.CTkEntry] = {}
        for key, lbl in [
            ("firma_adi", "Firma Adı (Uygulama ve PDF Etiket Başlığı) *"),
            ("firma_alt_baslik", "PDF Etiket Alt Başlığı"),
            ("baz_ucret", "Temel / Baz Taşıma Ücreti (₺) *"),
            ("kg_desi_birim_ucret", "Ağırlık / Desi Birim Ücreti (₺ / kg-desi) *"),
            ("km_birim_ucret", "Mesafe Birim Ücreti (₺ / km) *"),
            ("kdv_orani", "KDV Oranı (%) *"),
        ]:
            e = self._field(c1, lbl)
            e.insert(0, cfg.get(key, DEFAULT_SETTINGS[key]))
            self.cfg_entries[key] = e

        c2 = self._card(grid)
        c2.grid(row=0, column=1, padx=(8, 0), sticky="nsew")
        ctk.CTkLabel(c2, text="💎  Ek Hizmet ve Özel Taşıma Tarifeleri", font=ctk.CTkFont(size=14, weight="bold"), text_color=pal["success"], anchor="w").pack(fill="x", padx=16, pady=(14, 8))
        for key, lbl in [
            ("kirilabilir_ucret", "Kırılabilir Paket Ek Ücreti (₺) *"),
            ("soguk_zincir_ucret", "Soğuk Zincir Taşıma Ek Ücreti (₺) *"),
            ("ekspres_ucret", "Ekspres / Acil Teslimat Ek Ücreti (₺) *"),
            ("hassas_ucret", "Hassas / Sıvı Taşıma Ek Ücreti (₺) *"),
            ("kapida_odeme_ucret", "Kapıda Ödeme Tahsilat Bedeli (₺) *"),
            ("km_yakit_maliyet", "Araç Yakıt & Bakım Maliyeti (₺ / km) *"),
            ("kurye_teslim_maliyet", "Kurye Paket Dağıtım Maliyeti (₺ / paket) *"),
        ]:
            e = self._field(c2, lbl)
            e.insert(0, cfg.get(key, DEFAULT_SETTINGS[key]))
            self.cfg_entries[key] = e

        acts = ctk.CTkFrame(scroll, fg_color="transparent")
        acts.pack(fill="x", pady=(14, 6))
        ctk.CTkButton(acts, text="💾  Ayarları ve Tarifeleri Kaydet", height=42, width=260, fg_color=pal["success"], hover_color="#047857",
                      font=ctk.CTkFont(size=14, weight="bold"), command=self._save_system_settings).pack(side="left", padx=(0, 10))
        ctk.CTkButton(acts, text="↩️  Varsayılan Değerlere Dön", height=42, width=210, fg_color=pal["card_alt"], text_color=pal["text"],
                      border_width=1, border_color=pal["border"], command=self._reset_default_settings).pack(side="left")

    def _save_system_settings(self) -> None:
        try:
            updates = {k: ent.get().strip() for k, ent in self.cfg_entries.items()}
            self.db.save_settings(self.current_user, updates)
            self._refresh_window_title()
            self.build_main_shell()
            self.navigate("admin")
            messagebox.showinfo("Ayarlar Kaydedildi", "Firma adı ve kargo ücret tarifeleri güncellendi.\nYeni PDF etiketlerde ve kargo ücret hesaplamalarında anında geçerlidir.")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Ayar Doğrulama Hatası", str(exc))

    def _reset_default_settings(self) -> None:
        for k, ent in self.cfg_entries.items():
            ent.delete(0, "end")
            ent.insert(0, DEFAULT_SETTINGS[k])

    # --- Admin Sekme 4: SQLite Yedekleme & Geri Yükleme ---
    def _build_admin_backup_tab(self, parent: ctk.CTkBaseClass) -> None:
        pal = get_palette()
        info = self.db.get_db_summary()
        c = self._card(parent)
        c.pack(fill="x", padx=4, pady=8)

        ctk.CTkLabel(c, text="💾  SQLite Veritabanı Durumu ve Güvenlik Araçları", font=ctk.CTkFont(size=16, weight="bold"), text_color=pal["accent"], anchor="w").pack(fill="x", padx=20, pady=(18, 6))
        ctk.CTkLabel(c, text=f"Veritabanı Dosyası: {info['path']}   •   Boyut: {info['size_kb']} KB", font=ctk.CTkFont(size=12), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=20, pady=(0, 14))

        cg = ctk.CTkFrame(c, fg_color="transparent")
        cg.pack(fill="x", padx=16, pady=(0, 18))
        for i in range(6):
            cg.columnconfigure(i, weight=1, uniform="dbk")
        labels = [
            ("Kargolar", info["counts"]["kargolar"]), ("Hareketler", info["counts"]["hareket_gecmisi"]),
            ("Kullanıcılar", info["counts"]["kullanicilar"]), ("Şube/Aktarma", info["counts"]["subeler"]),
            ("Araç Filosu", info["counts"]["araclar"]), ("Denetim Kaydı", info["counts"]["denetim_kayitlari"]),
        ]
        for idx, (lbl, val) in enumerate(labels):
            bx = ctk.CTkFrame(cg, fg_color=pal["card_alt"], corner_radius=10, border_width=1, border_color=pal["border"])
            bx.grid(row=0, column=idx, padx=5, sticky="nsew")
            ctk.CTkLabel(bx, text=lbl, font=ctk.CTkFont(size=11, weight="bold"), text_color=pal["text_muted"]).pack(pady=(8, 2))
            ctk.CTkLabel(bx, text=str(val), font=ctk.CTkFont(size=20, weight="bold")).pack(pady=(0, 8))

        btn_row = ctk.CTkFrame(c, fg_color="transparent")
        btn_row.pack(fill="x", padx=20, pady=(0, 14))
        ctk.CTkButton(btn_row, text="💾  Tek Tıkla Veritabanını Yedekle (.db)", height=46, width=290, corner_radius=10,
                      fg_color=pal["success"], hover_color="#047857", font=ctk.CTkFont(size=14, weight="bold"), command=self._backup_db_dialog).pack(side="left", padx=(0, 14))
        ctk.CTkButton(btn_row, text="♻️  Yedekten Veritabanı Geri Yükle (.db)", height=46, width=290, corner_radius=10,
                      fg_color=pal["warning"], hover_color="#B45309", text_color="#0F172A", font=ctk.CTkFont(size=14, weight="bold"), command=self._restore_db_dialog).pack(side="left")

        ctk.CTkLabel(c, text="Not: Geri yükleme işleminden önce mevcut veritabanının otomatik bir güvenlik yedeği çalışma klasörüne alınır.",
                     font=ctk.CTkFont(size=11), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=20, pady=(0, 14))

        # Sunum & Demo Yönetimi + Otomatik Kapanış Yedekleri Kartı
        d_card = self._card(parent)
        d_card.pack(fill="x", padx=4, pady=6)
        ctk.CTkLabel(d_card, text="🚀  Sunum Demo Verisi ve Veritabanı Sıfırlama", font=ctk.CTkFont(size=15, weight="bold"), text_color=pal["accent"], anchor="w").pack(fill="x", padx=20, pady=(14, 4))
        ctk.CTkLabel(d_card, text="Tüm harita, gecikme tahmini, 60 günlük trend grafiği ve bildirim ekranlarını tek tıkla gerçekçi Türkiye verileriyle doldurun.",
                     font=ctk.CTkFont(size=11), text_color=pal["text_muted"], anchor="w").pack(fill="x", padx=20, pady=(0, 12))

        d_btns = ctk.CTkFrame(d_card, fg_color="transparent")
        d_btns.pack(fill="x", padx=20, pady=(0, 14))
        ctk.CTkButton(d_btns, text="🚀  Zengin Demo Verisi Yükle (60 Günlük Sunum)", height=44, width=330, corner_radius=10,
                      fg_color="#0F766E", hover_color="#115E59", font=ctk.CTkFont(size=13, weight="bold"), command=self._load_demo_data_dialog).pack(side="left", padx=(0, 14))
        ctk.CTkButton(d_btns, text="⚠️  Veritabanını Sıfırla (Temiz Başlangıç)", height=44, width=290, corner_radius=10,
                      fg_color=pal["danger"], hover_color="#B91C1C", font=ctk.CTkFont(size=13, weight="bold"), command=self._reset_db_dialog).pack(side="left")

        auto_bks = self.db.get_auto_backups_info()
        bk_summary = ", ".join(f"{name} ({sz} KB)" for name, sz in auto_bks[:5]) if auto_bks else "Henüz kapanış yedeği oluşmadı (uygulama kapatıldığında backups/ klasörüne otomatik alınır)."
        ctk.CTkLabel(d_card, text=f"📁  Otomatik Yedekler (backups/ — Son 5 Gün):  {bk_summary}",
                     font=ctk.CTkFont(size=11), text_color=pal["text_muted"], anchor="w", wraplength=1020, justify="left").pack(fill="x", padx=20, pady=(0, 14))

    def _load_demo_data_dialog(self) -> None:
        if not messagebox.askyesno(
            "Zengin Demo Verisi Yükleme Onayı",
            "Mevcut verilerin üzerine 60 günlük kapsamlı sunum verisi (34 kargo, 22 şube/aktarma, 15 araç, 7 kullanıcı, bildirimler) yüklenecektir.\n\nOnaylıyor musunuz?",
        ):
            return
        try:
            from demo_data import load_rich_demo_data
            res = load_rich_demo_data(self.db, self.current_user)
            refreshed = next((u for u in self.db.get_all_users() if u["kullanici_adi"].lower() == self.current_user["kullanici_adi"].lower()), None)
            if refreshed:
                self.current_user = refreshed
            self._update_delayed_badge()
            self.navigate("admin")
            messagebox.showinfo(
                "Zengin Demo Verisi Yüklendi",
                f"Sunum verileri başarıyla oluşturuldu!\n\n"
                f"• Kargo: {res['kargolar']} (Son 60 gün + aktif + gecikmiş + yüksek riskli)\n"
                f"• Şube / Aktarma: {res['subeler']} | Araç Filosu: {res['araclar']} | Kullanıcı: {res['kullanicilar']}\n"
                f"• Sefer / Manifesto: {res.get('seferler', 0)} | Kurumsal Cari: {res.get('kurumsal', 0)} | Hasar/Tazminat: {res.get('tazminat', 0)}\n"
                f"• Hazır Dijital İmza Kanıtı (deliveries/): {res.get('imzalar', 0)} adet",
            )
        except Exception as exc:
            messagebox.showerror("Demo Yükleme Hatası", str(exc))

    def _reset_db_dialog(self) -> None:
        if not messagebox.askyesno(
            "Veritabanı Sıfırlama Onayı",
            "DİKKAT: Tüm kargo, hareket, bildirim ve ekstra kayıtlar silinerek veritabanı temiz başlangıç durumuna döndürülecektir!\n\nDevam etmek istiyor musunuz?",
        ):
            return
        try:
            from demo_data import reset_database
            reset_database(self.db, self.current_user)
            refreshed = next((u for u in self.db.get_all_users() if u["kullanici_adi"].lower() == self.current_user["kullanici_adi"].lower()), None)
            if refreshed:
                self.current_user = refreshed
            self._update_delayed_badge()
            self.navigate("admin")
            messagebox.showinfo("Veritabanı Sıfırlandı", "Veritabanı temiz başlangıç durumuna başarıyla sıfırlandı.")
        except Exception as exc:
            messagebox.showerror("Sıfırlama Hatası", str(exc))

    def _backup_db_dialog(self) -> None:
        path = filedialog.asksaveasfilename(title="SQLite Veritabanı Yedekle", defaultextension=".db",
                                            initialfile=f"kargo_takip_yedek_{datetime.now():%Y%m%d_%H%M}.db", filetypes=[("SQLite Veritabanı", "*.db")])
        if not path:
            return
        try:
            self.db.backup_database(self.current_user, path)
            messagebox.showinfo("Yedekleme Tamamlandı", f"Veritabanı güvenli olarak yedeklendi:\n{path}")
            self.navigate("admin")
        except Exception as exc:
            messagebox.showerror("Yedekleme Hatası", f"Veritabanı yedeklenemedi:\n{exc}")

    def _restore_db_dialog(self) -> None:
        path = filedialog.askopenfilename(title="Geri Yüklenecek SQLite Yedeğini Seçiniz", filetypes=[("SQLite Veritabanı", "*.db"), ("Tüm Dosyalar", "*.*")])
        if not path:
            return
        if not messagebox.askyesno("Geri Yükleme Onayı", f"Mevcut veritabanı seçilen yedekle değiştirilecek:\n{path}\n\nDevam etmek istiyor musunuz?"):
            return
        try:
            auto_bk = self.db.restore_database(self.current_user, path)
            self._refresh_window_title()
            self.build_main_shell()
            self.navigate("admin")
            messagebox.showinfo("Geri Yükleme Başarılı", f"Veritabanı yedekten geri yüklendi!\n\nÖnceki verileriniz otomatik yedeklendi:\n{auto_bk}")
        except (ValueError, PermissionError) as exc:
            messagebox.showwarning("Geri Yükleme Uyarısı", str(exc))
        except Exception as exc:
            messagebox.showerror("Geri Yükleme Hatası", f"Veritabanı geri yüklenemedi:\n{exc}")

    # -------------------------------------------------------------------------
    # PDF, EXCEL VE CSV DIŞA AKTARIM DİYALOGLARI (ARAYÜZÜ DONDURMAYAN ASENKRON)
    # -------------------------------------------------------------------------
    def _generate_pdf_dialog(self, sh: Dict[str, Any]) -> None:
        path = filedialog.asksaveasfilename(title="PDF Kargo Etiketi Kaydet", defaultextension=".pdf",
                                            initialfile=f"Kargo_Etiketi_{sh['takip_no']}.pdf", filetypes=[("PDF Dosyası", "*.pdf")])
        if not path:
            return
        stops = self.db.get_shipment_stops(sh["id"])
        cfg = self.db.get_settings()

        def _work() -> None:
            from reports import generate_shipping_label_pdf
            generate_shipping_label_pdf(sh, stops, path, cfg)

        def _done(_res: Any) -> None:
            self.db.log_audit(self.current_user, "PDF Etiket Oluşturuldu", f"PDF kargo etiketi oluşturuldu: {os.path.basename(path)}", tracking_no=sh["takip_no"])
            if messagebox.askyesno("PDF Oluşturuldu", f"Barkod ve QR kodlu kargo etiketi kaydedildi:\n{path}\n\nŞimdi açmak ister misiniz?"):
                from reports import open_file_os
                open_file_os(path)

        self.run_async_export("PDF etiket hazırlanıyor...", _work, _done, "PDF Hatası")

    def _generate_receipt_pdf_dialog(self, sh: Dict[str, Any]) -> None:
        path = filedialog.asksaveasfilename(title="PDF Teslimat Tutanağı Kaydet", defaultextension=".pdf",
                                            initialfile=f"Teslimat_Tutanagi_{sh['takip_no']}.pdf", filetypes=[("PDF Dosyası", "*.pdf")])
        if not path:
            return
        stops = self.db.get_shipment_stops(sh["id"])
        hist = self.db.get_shipment_history(sh["id"])
        cfg = self.db.get_settings()

        def _work() -> None:
            from reports import generate_delivery_receipt_pdf
            generate_delivery_receipt_pdf(sh, stops, hist, path, cfg)

        def _done(_res: Any) -> None:
            self.db.log_audit(self.current_user, "PDF Teslimat Tutanağı", f"Teslimat tutanağı oluşturuldu: {os.path.basename(path)}", tracking_no=sh["takip_no"])
            if messagebox.askyesno("Tutanak Oluşturuldu", f"4 haneli PIN doğrulamalı PDF Teslimat Tutanağı kaydedildi:\n{path}\n\nŞimdi açmak ister misiniz?"):
                from reports import open_file_os
                open_file_os(path)

        self.run_async_export("Teslimat tutanağı hazırlanıyor...", _work, _done, "Tutanak Hatası")

    def _export_excel_dialog(self) -> None:
        path = filedialog.asksaveasfilename(title="Excel Olarak Dışa Aktar", defaultextension=".xlsx",
                                            initialfile=f"Kargo_Raporu_{datetime.now():%Y%m%d_%H%M}.xlsx", filetypes=[("Excel", "*.xlsx")])
        if not path:
            return

        def _work() -> None:
            from reports import export_to_excel
            export_to_excel(self.db, path)

        def _done(_res: Any) -> None:
            self.db.log_audit(self.current_user, "Veri Dışa Aktarıldı", f"Excel raporu oluşturuldu: {os.path.basename(path)}")
            messagebox.showinfo("Excel Aktarıldı", f"Kargolar, hareket geçmişi, duraklar, şubeler ve araç filosu Excel olarak kaydedildi:\n{path}")

        self.run_async_export("Excel raporu hazırlanıyor...", _work, _done, "Excel Hatası")

    def _export_csv_dialog(self) -> None:
        path = filedialog.asksaveasfilename(title="CSV Olarak Dışa Aktar", defaultextension=".csv",
                                            initialfile=f"Kargo_Raporu_{datetime.now():%Y%m%d_%H%M}.csv", filetypes=[("CSV", "*.csv")])
        if not path:
            return

        def _work() -> Tuple[str, str]:
            from reports import export_to_csv
            return export_to_csv(self.db, path)

        def _done(res: Tuple[str, str]) -> None:
            c1, c2 = res
            self.db.log_audit(self.current_user, "Veri Dışa Aktarıldı", f"CSV raporu oluşturuldu: {os.path.basename(path)}")
            messagebox.showinfo("CSV Aktarıldı", f"Veriler UTF-8 CSV olarak kaydedildi:\n• Kargolar: {c1}\n• Hareket Geçmişi: {c2}")

        self.run_async_export("CSV dışa aktarılıyor...", _work, _done, "CSV Hatası")
