#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
perf_manager.py - Karagöz Express Performans, Bellek Yönetimi, Sayfalama ve Pencere/Ekran Yöneticisi
1. Debouncer: Arama kutularında 250ms gecikmeli (debounced) sorgu tetikleme
2. BackgroundRunner: PDF, Excel, Analiz ve Bildirim gibi ağır işleri arayüzü dondurmadan yürütme
3. FigureRegistry: Eski Matplotlib Figure nesnelerini bellekten (plt.close) temizleme
4. TablePaginator: Büyük kargo tabloları için hızlı sayfalama çubuğu (25 / 50 / 100 / Tümü)
5. WindowDisplayManager: Ekran çözünürlüğünün %88'ine otomatik ortalanan açılış,
   Tam Pencere Modu (görev çubuğu görünür maximized) ve F11 / Esc destekli gerçek Tam Ekran Modu.
"""

import ctypes
import sys
import tkinter as tk
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Callable, Dict, List, Optional, Tuple

import customtkinter as ctk


class Debouncer:
    """Tkinter `after` tabanlı gecikmeli tetikleyici (varsayılan 250ms)."""

    def __init__(self) -> None:
        self._jobs: Dict[str, str] = {}

    def schedule(self, root: Any, key: str, delay_ms: int, callback: Callable[[], None]) -> None:
        old = self._jobs.pop(key, None)
        if old is not None:
            try:
                root.after_cancel(old)
            except Exception:
                pass

        def _run() -> None:
            self._jobs.pop(key, None)
            try:
                if root.winfo_exists():
                    callback()
            except Exception:
                pass

        try:
            self._jobs[key] = root.after(max(10, int(delay_ms)), _run)
        except Exception:
            pass

    def cancel(self, root: Any, key: str) -> None:
        old = self._jobs.pop(key, None)
        if old is not None:
            try:
                root.after_cancel(old)
            except Exception:
                pass

    def cancel_all(self, root: Any) -> None:
        for job_id in list(self._jobs.values()):
            try:
                root.after_cancel(job_id)
            except Exception:
                pass
        self._jobs.clear()


class BackgroundRunner:
    """Ağır I/O, PDF, Excel ve analiz hesaplamalarını UI iş parçacığını dondurmadan yürütür."""

    def __init__(self, max_workers: int = 3) -> None:
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="krg_worker")
        self._closed = False

    def submit(
        self,
        root: Any,
        fn: Callable[[], Any],
        on_success: Optional[Callable[[Any], None]] = None,
        on_error: Optional[Callable[[Exception], None]] = None,
        on_finally: Optional[Callable[[], None]] = None,
    ) -> None:
        if self._closed:
            return

        def _task() -> None:
            res = None
            err: Optional[Exception] = None
            try:
                res = fn()
            except Exception as exc:
                err = exc

            def _deliver() -> None:
                try:
                    if not root.winfo_exists():
                        return
                except Exception:
                    return
                try:
                    if err is not None:
                        if on_error:
                            on_error(err)
                    elif on_success:
                        on_success(res)
                finally:
                    if on_finally:
                        try:
                            on_finally()
                        except Exception:
                            pass

            try:
                root.after(0, _deliver)
            except Exception:
                pass

        try:
            self._pool.submit(_task)
        except RuntimeError:
            pass

    def shutdown(self) -> None:
        self._closed = True
        try:
            self._pool.shutdown(wait=True, cancel_futures=True)
        except Exception:
            pass


class FigureRegistry:
    """Görünüm bazlı Matplotlib Figure nesnelerini izler ve eski figürleri bellekten temizler."""

    def __init__(self) -> None:
        self._groups: Dict[str, List[Any]] = {}

    def register(self, group: str, fig: Any) -> Any:
        self._groups.setdefault(group, []).append(fig)
        return fig

    def close_group(self, group: str) -> int:
        figs = self._groups.pop(group, [])
        plt_mod = sys.modules.get("matplotlib.pyplot")
        closed = 0
        for fig in figs:
            try:
                fig.clf()
                if plt_mod is not None:
                    plt_mod.close(fig)
                closed += 1
            except Exception:
                pass
        return closed

    def close_all(self) -> int:
        total = 0
        for g in list(self._groups.keys()):
            total += self.close_group(g)
        return total

    def active_count(self) -> int:
        return sum(len(v) for v in self._groups.values())


class TablePaginator:
    """Büyük kargo/kayıt tabloları için yüksek hızlı sayfalama kontrolcüsü ve arayüz çubuğu."""

    PAGE_SIZE_CHOICES = ["25", "50", "100", "Tümü"]

    def __init__(self, parent: Any, palette: Dict[str, str], on_page_change: Callable[[], None], default_size: int = 50) -> None:
        self.on_page_change = on_page_change
        self.page_size: int = default_size
        self.current_page: int = 1
        self.total_items: int = 0
        self.total_pages: int = 1

        self.frame = ctk.CTkFrame(parent, fg_color=palette["card_alt"], corner_radius=9, border_width=1, border_color=palette["border"])
        self.frame.pack(fill="x", padx=8, pady=(0, 6))

        self.info_lbl = ctk.CTkLabel(
            self.frame, text="0 kayıt", font=ctk.CTkFont(size=11, weight="bold"), text_color=palette["text_muted"]
        )
        self.info_lbl.pack(side="left", padx=12, pady=5)

        right = ctk.CTkFrame(self.frame, fg_color="transparent")
        right.pack(side="right", padx=8, pady=4)

        ctk.CTkLabel(right, text="Sayfa boyutu:", font=ctk.CTkFont(size=11), text_color=palette["text_muted"]).pack(side="left", padx=(0, 4))
        self.size_cb = ctk.CTkComboBox(
            right, values=self.PAGE_SIZE_CHOICES, width=78, height=26,
            font=ctk.CTkFont(size=11), command=self._on_size_pick,
        )
        self.size_cb.set(str(default_size) if str(default_size) in self.PAGE_SIZE_CHOICES else "50")
        self.size_cb.pack(side="left", padx=(0, 10))

        btn_kw = dict(width=30, height=26, corner_radius=6, fg_color=palette["card"], text_color=palette["text"],
                      border_width=1, border_color=palette["border"], hover_color=palette["border"], font=ctk.CTkFont(size=11, weight="bold"))
        self.btn_first = ctk.CTkButton(right, text="⏮", command=lambda: self.go_to(1), **btn_kw)
        self.btn_prev = ctk.CTkButton(right, text="◀", command=lambda: self.go_to(self.current_page - 1), **btn_kw)
        self.page_lbl = ctk.CTkLabel(right, text="Sayfa 1 / 1", width=88, font=ctk.CTkFont(size=11, weight="bold"), text_color=palette["text"])
        self.btn_next = ctk.CTkButton(right, text="▶", command=lambda: self.go_to(self.current_page + 1), **btn_kw)
        self.btn_last = ctk.CTkButton(right, text="⏭", command=lambda: self.go_to(self.total_pages), **btn_kw)

        for w in (self.btn_first, self.btn_prev, self.page_lbl, self.btn_next, self.btn_last):
            w.pack(side="left", padx=2)

    def _on_size_pick(self, val: str) -> None:
        self.page_size = 0 if val == "Tümü" else int(val)
        self.current_page = 1
        self.on_page_change()

    def reset_page(self) -> None:
        self.current_page = 1

    def go_to(self, page: int) -> None:
        p = max(1, min(self.total_pages, int(page)))
        if p != self.current_page:
            self.current_page = p
            self.on_page_change()

    def slice_rows(self, rows: List[Any]) -> List[Any]:
        self.total_items = len(rows)
        if self.page_size <= 0 or self.total_items == 0:
            self.total_pages = 1
            self.current_page = 1
            start_i, end_i = 0, self.total_items
            page_rows = rows
        else:
            self.total_pages = max(1, (self.total_items + self.page_size - 1) // self.page_size)
            self.current_page = max(1, min(self.current_page, self.total_pages))
            start_i = (self.current_page - 1) * self.page_size
            end_i = min(self.total_items, start_i + self.page_size)
            page_rows = rows[start_i:end_i]

        if self.total_items == 0:
            self.info_lbl.configure(text="Kayıt bulunamadı")
        else:
            self.info_lbl.configure(text=f"Gösterilen: {start_i + 1}–{end_i}  /  Toplam {self.total_items} kargo")
        self.page_lbl.configure(text=f"Sayfa {self.current_page} / {self.total_pages}")

        prev_st = "normal" if self.current_page > 1 else "disabled"
        next_st = "normal" if self.current_page < self.total_pages else "disabled"
        self.btn_first.configure(state=prev_st)
        self.btn_prev.configure(state=prev_st)
        self.btn_next.configure(state=next_st)
        self.btn_last.configure(state=next_st)
        return page_rows


class WindowDisplayManager:
    """
    Ekran çözünürlüğüne göre ~%88 oranında ortalanmış başlangıç penceresi,
    Tam Pencere Modu (görev çubuğu görünür maximized) ve F11 / Esc gerçek Tam Ekran Modu yöneticisi.
    """

    def __init__(self, win: Any, debouncer: Debouncer) -> None:
        self.win = win
        self.debouncer = debouncer
        self.is_fullscreen: bool = False
        self.is_maximized: bool = False
        self._was_maximized_before_fs: bool = False
        self._normal_geometry: str = "1280x760+60+40"
        self._last_size: Tuple[int, int] = (0, 0)
        self._max_btn: Optional[ctk.CTkButton] = None
        self._fs_btn: Optional[ctk.CTkButton] = None
        self._resize_listeners: Dict[str, Callable[[int, int], None]] = {}
        self._win_brush: Optional[int] = None

        self.win.bind("<Configure>", self._on_configure, add="+")

    def _get_hwnd(self) -> Optional[int]:
        if sys.platform != "win32":
            return None
        try:
            self.win.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.win.winfo_id())
            return hwnd or self.win.winfo_id()
        except Exception:
            return None

    def sync_theme_bg(self, bg_hex: str, is_dark: bool = True) -> None:
        """Tk kök arka planı ve Windows Win32 pencere fırçasını tema rengine eşitleyerek beyazlamayı önler."""
        try:
            tk.Tk.configure(self.win, bg=bg_hex)
            self.win.configure(fg_color=bg_hex)
        except Exception:
            pass
        if sys.platform != "win32":
            return
        try:
            hx = bg_hex.lstrip("#")
            if len(hx) == 6:
                r, g, b = int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16)
                bgr = (b << 16) | (g << 8) | r
                hwnd = self._get_hwnd()
                if hwnd:
                    new_brush = ctypes.windll.gdi32.CreateSolidBrush(bgr)
                    old_brush = self._win_brush
                    self._win_brush = new_brush
                    ctypes.windll.user32.SetClassLongPtrW(hwnd, -10, new_brush)  # GCLP_HBRBACKGROUND
                    if old_brush:
                        ctypes.windll.gdi32.DeleteObject(old_brush)
                    # Windows 10/11 koyu başlık çubuğu uyumu (DWMWA_USE_IMMERSIVE_DARK_MODE = 20)
                    dark_val = ctypes.c_int(1 if is_dark else 0)
                    ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark_val), ctypes.sizeof(dark_val))
        except Exception:
            pass

    def _with_frozen_redraw(self, action: Callable[[], None]) -> None:
        """Windows WM_SETREDRAW ile tam ekran/büyütme geçişini tek temiz karede çizer (beyazlama yok)."""
        hwnd = self._get_hwnd()
        if hwnd:
            try:
                ctypes.windll.user32.SendMessageW(hwnd, 0x000B, 0, 0)  # WM_SETREDRAW = 0
            except Exception:
                hwnd = None
        try:
            action()
            self.win.update_idletasks()
        finally:
            if hwnd:
                try:
                    ctypes.windll.user32.SendMessageW(hwnd, 0x000B, 1, 0)  # WM_SETREDRAW = 1
                    ctypes.windll.user32.RedrawWindow(hwnd, None, None, 0x0185)  # ERASE|FRAME|INVALIDATE|ALLCHILDREN
                except Exception:
                    pass

    def compute_initial_geometry(self, ratio: float = 0.88) -> Tuple[int, int, int, int, int, int]:
        """Ekran çözünürlüğünü algılar ve pencereyi ~%88 boyuta ortalar."""
        sw = max(800, int(self.win.winfo_screenwidth()))
        sh = max(600, int(self.win.winfo_screenheight()))
        target_w = max(980, min(int(sw * ratio), sw - 36))
        target_h = max(640, min(int(sh * ratio), sh - 72))
        if target_w > sw - 20:
            target_w = max(800, sw - 20)
        if target_h > sh - 48:
            target_h = max(560, sh - 48)
        pos_x = max(0, (sw - target_w) // 2)
        pos_y = max(0, (sh - target_h - 24) // 2)
        min_w = min(1024, max(800, sw - 48))
        min_h = min(640, max(540, sh - 80))
        return target_w, target_h, pos_x, pos_y, min_w, min_h

    def apply_initial_geometry(self, ratio: float = 0.88) -> str:
        w, h, x, y, min_w, min_h = self.compute_initial_geometry(ratio)
        self._normal_geometry = f"{w}x{h}+{x}+{y}"
        self.win.minsize(min_w, min_h)
        self.win.geometry(self._normal_geometry)
        self._last_size = (w, h)
        return self._normal_geometry

    def bind_buttons(self, max_btn: Optional[ctk.CTkButton], fs_btn: Optional[ctk.CTkButton]) -> None:
        self._max_btn = max_btn
        self._fs_btn = fs_btn
        self._sync_button_states()

    def register_resize_listener(self, key: str, callback: Callable[[int, int], None]) -> None:
        self._resize_listeners[key] = callback

    def unregister_resize_listener(self, key: str) -> None:
        self._resize_listeners.pop(key, None)

    def _capture_normal_geometry(self) -> None:
        if not self.is_fullscreen and not self.is_maximized:
            try:
                g = self.win.geometry()
                if g and not g.startswith("1x1"):
                    self._normal_geometry = g
            except Exception:
                pass

    def _set_maximized_native(self, flag: bool) -> None:
        try:
            self.win.state("zoomed" if flag else "normal")
        except Exception:
            try:
                self.win.attributes("-zoomed", flag)
            except Exception:
                if flag:
                    sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
                    self.win.geometry(f"{sw}x{max(600, sh - 48)}+0+0")
                else:
                    self.win.geometry(self._normal_geometry)

    def toggle_maximized(self, _event: Any = None) -> None:
        """Tam Pencere Modu: Görev çubuğu görünür halde pencereyi beyazlama olmadan ekrana yayar veya döndürür."""
        if self.is_fullscreen:
            def _fs_to_max() -> None:
                self.is_fullscreen = False
                self.is_maximized = True
                try:
                    self.win.attributes("-fullscreen", False)
                except Exception:
                    pass
                self._set_maximized_native(True)

            self._with_frozen_redraw(_fs_to_max)
            self._sync_button_states()
            self._trigger_resize_soon()
            return

        if not self.is_maximized:
            self._capture_normal_geometry()
            self.is_maximized = True
            self._with_frozen_redraw(lambda: self._set_maximized_native(True))
        else:
            self.is_maximized = False

            def _restore() -> None:
                self._set_maximized_native(False)
                try:
                    self.win.geometry(self._normal_geometry)
                except Exception:
                    pass

            self._with_frozen_redraw(_restore)
        self._sync_button_states()
        self._trigger_resize_soon()

    def toggle_fullscreen(self, _event: Any = None) -> None:
        """Gerçek Tam Ekran Modu (F11): Windows DPI ölçeklendirmesinde beyazlama olmadan monitörün %100'ünü kaplar."""
        if not self.is_fullscreen:
            self._capture_normal_geometry()
            self._was_maximized_before_fs = self.is_maximized
            self.is_fullscreen = True
            self.is_maximized = False
            sw = int(self.win.winfo_screenwidth())
            sh = int(self.win.winfo_screenheight())

            def _enter_fs() -> None:
                try:
                    self._set_maximized_native(True)
                    self.win.attributes("-fullscreen", True)
                    self.win.geometry(f"{sw}x{sh}+0+0")
                except Exception:
                    self._set_maximized_native(True)

            self._with_frozen_redraw(_enter_fs)
        else:
            self.exit_fullscreen()
            return
        self._sync_button_states()
        self._trigger_resize_soon()

    def exit_fullscreen(self, _event: Any = None) -> None:
        """Esc tuşuyla gerçek Tam Ekran Modundan beyazlama olmadan çıkar ve önceki boyuta döner."""
        if not self.is_fullscreen:
            return
        self.is_fullscreen = False

        def _leave_fs() -> None:
            try:
                self.win.attributes("-fullscreen", False)
            except Exception:
                pass
            if self._was_maximized_before_fs:
                self.is_maximized = True
                self._set_maximized_native(True)
            else:
                self.is_maximized = False
                self._set_maximized_native(False)
                try:
                    self.win.geometry(self._normal_geometry)
                except Exception:
                    pass

        self._with_frozen_redraw(_leave_fs)
        self._sync_button_states()
        self._trigger_resize_soon()

    def _sync_button_states(self) -> None:
        try:
            if self._max_btn and self._max_btn.winfo_exists():
                self._max_btn.configure(text="🗗 Normal" if self.is_maximized else "🗖 Tam Pencere")
            if self._fs_btn and self._fs_btn.winfo_exists():
                self._fs_btn.configure(text="✕ Çık (Esc)" if self.is_fullscreen else "⛶ Tam Ekran")
        except Exception:
            pass

    def _on_configure(self, event: Any) -> None:
        if event.widget is not self.win:
            return
        w, h = int(event.width), int(event.height)
        if w < 200 or h < 200:
            return
        # Kullanıcı pencere başlık çubuğundan elle büyütüp/küçültürse durumu senkronize et
        if not self.is_fullscreen:
            try:
                st = self.win.state()
                now_max = (st == "zoomed")
                if now_max != self.is_maximized:
                    self.is_maximized = now_max
                    self._sync_button_states()
            except Exception:
                pass
        if abs(w - self._last_size[0]) >= 28 or abs(h - self._last_size[1]) >= 28:
            self._last_size = (w, h)
            self._trigger_resize_soon()

    def _trigger_resize_soon(self) -> None:
        def _notify() -> None:
            try:
                w, h = self.win.winfo_width(), self.win.winfo_height()
            except Exception:
                return
            for cb in list(self._resize_listeners.values()):
                try:
                    cb(w, h)
                except Exception:
                    pass

        self.debouncer.schedule(self.win, "__window_resize__", 180, _notify)
