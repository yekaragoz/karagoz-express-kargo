#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
scanner.py - OpenCV Tabanlı Kamerayla Barkod ve QR Kod Okuma Modülü.
Kamera veya kütüphane eksikliğinde çökmeden anlaşılır Türkçe uyarı döndürür.
"""

import re
import sys
import time
from typing import Optional, Tuple

TRACKING_PATTERN = re.compile(r"(?:KRG|ANL|IAD)-\d{4}-\d{5,8}", re.IGNORECASE)


def extract_tracking_from_payload(raw_text: str) -> str:
    """QR kod metninden ('TAKIP:KRG-...') veya ham barkoddan takip numarasını ayıklar."""
    cleaned = (raw_text or "").strip()
    if not cleaned:
        return ""
    match = TRACKING_PATTERN.search(cleaned)
    if match:
        return match.group(0).upper()
    for line in cleaned.splitlines():
        if line.upper().startswith("TAKIP:"):
            return line.split(":", 1)[1].strip().upper()
    return cleaned.splitlines()[0].strip()


def scan_barcode_or_qr(camera_index: int = 0, timeout_sec: int = 35) -> Tuple[Optional[str], str]:
    """
    Bilgisayar kamerasını açarak canlı QR kod veya 1D barkod okur.
    Dönüş: (okunan_takip_no veya None, bilgilendirme_mesaji)
    """
    try:
        import cv2
    except ImportError:
        return (
            None,
            "OpenCV kütüphanesi kurulu değil.\n"
            "Kamerayla barkod/QR okutmak için şu komutu çalıştırınız:\n\n"
            "pip install opencv-python",
        )

    # Opsiyonel pyzbar desteği (varsa ekstra 1D barkod türlerini de tanır)
    pyzbar_decode = None
    try:
        from pyzbar.pyzbar import decode as _pyzbar_decode
        pyzbar_decode = _pyzbar_decode
    except Exception:
        pyzbar_decode = None

    # Kamerayı güvenli şekilde başlat
    cap = None
    try:
        if sys.platform.startswith("win"):
            cap = cv2.VideoCapture(camera_index, cv2.CAP_DSHOW)
            if not cap or not cap.isOpened():
                if cap:
                    cap.release()
                cap = cv2.VideoCapture(camera_index)
        else:
            cap = cv2.VideoCapture(camera_index)

        if not cap or not cap.isOpened():
            return (
                None,
                "Bilgisayarda kullanılabilir bir kamera bulunamadı veya kamera başka bir uygulama tarafından kullanılıyor.\n"
                "Lütfen kamera bağlantısını/izinlerini kontrol edip tekrar deneyiniz.",
            )

        ok_test, _ = cap.read()
        if not ok_test:
            return (
                None,
                "Kamera açıldı ancak görüntü alınamadı.\n"
                "Kamera gizlilik ayarlarınızı kontrol edip tekrar deneyiniz.",
            )

        qr_detector = cv2.QRCodeDetector()
        barcode_detector = None
        if hasattr(cv2, "barcode") and hasattr(cv2.barcode, "BarcodeDetector"):
            try:
                barcode_detector = cv2.barcode.BarcodeDetector()
            except Exception:
                barcode_detector = None

        win_name = "Karagoz Express - Barkod & QR Tarayici (ESC / Q: Cikis)"
        start_t = time.time()

        while True:
            if time.time() - start_t > timeout_sec:
                return None, "Tarama süresi doldu (35 sn). Herhangi bir barkod veya QR kod okunamadı."

            ret, frame = cap.read()
            if not ret or frame is None:
                continue

            found_raw = ""

            # 1) OpenCV QR Okuyucu
            try:
                qr_data, pts, _ = qr_detector.detectAndDecode(frame)
                if qr_data:
                    found_raw = qr_data
            except Exception:
                pass

            # 2) OpenCV 1D Barkod Okuyucu (OpenCV 4.8+)
            if not found_raw and barcode_detector is not None:
                try:
                    res = barcode_detector.detectAndDecode(frame)
                    if isinstance(res, tuple):
                        # OpenCV sürümlerine göre (ok, decoded_info, ...) veya (decoded_info, ...)
                        for item in res:
                            if isinstance(item, str) and item.strip():
                                found_raw = item.strip()
                                break
                            if isinstance(item, (list, tuple)) and item and isinstance(item[0], str) and item[0].strip():
                                found_raw = item[0].strip()
                                break
                except Exception:
                    pass

            # 3) Opsiyonel PyZbar Okuyucu
            if not found_raw and pyzbar_decode is not None:
                try:
                    for obj in pyzbar_decode(frame):
                        txt = obj.data.decode("utf-8", errors="ignore").strip()
                        if txt:
                            found_raw = txt
                            break
                except Exception:
                    pass

            if found_raw:
                code = extract_tracking_from_payload(found_raw)
                return code, f"Başarıyla okundu: {code}"

            # Ekrana hedef çerçevesi ve Türkçe yönerge çiz
            h, w = frame.shape[:2]
            margin_x, margin_y = int(w * 0.2), int(h * 0.2)
            cv2.rectangle(frame, (margin_x, margin_y), (w - margin_x, h - margin_y), (16, 185, 129), 2)
            cv2.rectangle(frame, (0, 0), (w, 42), (15, 23, 42), -1)
            cv2.putText(
                frame,
                "Barkod veya QR Kodu Cerceveye Tutun | Cikis: ESC / Q",
                (14, 28),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.62,
                (248, 250, 252),
                2,
            )
            cv2.imshow(win_name, frame)

            key = cv2.waitKey(1) & 0xFF
            if key in (27, ord("q"), ord("Q")):
                return None, "Tarama kullanıcı tarafından iptal edildi."
            if cv2.getWindowProperty(win_name, cv2.WND_PROP_VISIBLE) < 1:
                return None, "Tarama penceresi kapatıldı."

    except Exception as exc:
        return None, f"Kamera tarama sırasında hata oluştu:\n{exc}"
    finally:
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass
