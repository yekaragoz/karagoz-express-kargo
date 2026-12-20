#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
build_exe.py - Karagöz Express Lojistik Tek Tıkla Windows .exe Paketleyici
Özel Obsidyen & Bakır ikonu üretir ve PyInstaller ile bağımsız masaüstü uygulaması derler.

Kullanım:
    pip install pyinstaller
    python build_exe.py
"""

import os
import shutil
import subprocess
import sys

from assets_manager import AssetManager
from polish_core import generate_karagoz_icon


def main() -> int:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    os.chdir(base_dir)

    print("=" * 68)
    print("  KARAGÖZ EXPRESS LOJİSTİK — WINDOWS .EXE PAKETLEME ARACI")
    print("=" * 68)

    # 1. Özel .ico, .png logosunu ve assets/ görsellerini oluştur/güncelle
    ico_path = generate_karagoz_icon(base_dir, force=True)
    png_path = os.path.join(base_dir, "karagoz_logo.png")
    assets_dir = AssetManager(base_dir).ensure_assets()
    print(f"[1/3] Özel uygulama logosu ve assets klasörü hazırlandı: {ico_path}")

    # 2. PyInstaller kontrolü
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("\n[UYARI] PyInstaller kurulu değil!")
        print("Kurmak için aşağıdaki komutu çalıştırıp tekrar deneyin:\n")
        print("    pip install pyinstaller")
        print("    python build_exe.py\n")
        return 1

    sep = ";" if os.name == "nt" else ":"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--clean",
        "--windowed",
        "--onedir",
        "--name", "KaragozExpress",
        "--icon", ico_path,
        "--add-data", f"{ico_path}{sep}.",
        "--add-data", f"{png_path}{sep}.",
        "--add-data", f"{assets_dir}{sep}assets",
        "--collect-all", "customtkinter",
        "--collect-all", "tkintermapview",
        "--collect-all", "matplotlib",
        "--hidden-import", "PIL._tkinter_finder",
        "--hidden-import", "openpyxl",
        "--hidden-import", "reportlab",
        "--hidden-import", "qrcode",
        "--hidden-import", "barcode",
        "--hidden-import", "cv2",
        "--hidden-import", "cities_tr",
        "--hidden-import", "turkey_map",
        "--hidden-import", "auth_ui",
        "--hidden-import", "fast_cache",
        "--hidden-import", "ops_tools_ui",
        "--hidden-import", "planning_reports_ui",
        "main.py",
    ]

    print("[2/3] PyInstaller derlemesi başlatılıyor (bu işlem 1-3 dakika sürebilir)...")
    res = subprocess.run(cmd, check=False)
    if res.returncode != 0:
        print(f"\n[HATA] Derleme başarısız oldu (çıkış kodu: {res.returncode}).")
        return res.returncode

    dist_dir = os.path.join(base_dir, "dist", "KaragozExpress")
    exe_path = os.path.join(dist_dir, "KaragozExpress.exe" if os.name == "nt" else "KaragozExpress")

    # Varsa mevcut kargo_takip.db dosyasını kopyalama isteğe bağlıdır; temiz ilk açılışta otomatik oluşur.
    print("\n[3/3] Derleme tamamlandı!")
    print(f"      Çalıştırılabilir Uygulama : {exe_path}")
    print(f"      Dağıtım Klasörü           : {dist_dir}")
    print("      Not: Uygulama ilk açıldığında veritabanını (kargo_takip.db) otomatik oluşturur.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
