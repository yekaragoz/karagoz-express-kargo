#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
enterprise.py - Kurumsal Lojistik Modülleri:
1. Sefer ve Manifesto Yönetimi (Toplu Araç Yükleme, Tek Tıkla Toplu Durum Güncelleme, PDF Sefer Manifestosu)
2. Kurumsal Müşteri Carisi (Özel İndirim, Aylık Gönderi, Borç Bakiyesi, Tahsilat, PDF Hesap Ekstresi)
3. Kapıda Ödeme (COD) Mutabakatı (Kuryede -> Şubede -> Göndericiye Aktarıldı)
4. Hasar, İade ve Tazminat Yönetimi (2. Dağıtım, Tek Tıkla İade Kargosu, Fotoğraflı Tazminat Talepleri)
"""

import os
import random
import shutil
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from database import (
    DEFAULT_SETTINGS,
    ROLE_ADMIN,
    ROLE_COURIER,
    ROLE_STAFF,
    TURKEY_CITIES,
    DatabaseManager,
    build_route_stops,
    calculate_fee,
    dt_to_iso,
    estimate_eta_iso,
    format_dt_tr,
    format_tl,
    now_iso,
    tr_lower,
)

VOYAGE_STATUSES = ["Planlandı", "Yola Çıktı", "Aktarma Merkezinde", "Varış Şubesinde", "Tamamlandı"]
CORP_PAYMENT_METHODS = ["Havale/EFT", "Nakit", "Kredi Kartı", "Çek / Senet"]
COD_STAGES = ["Bekliyor", "Kuryede", "Şubede", "Göndericiye Aktarıldı"]
COD_METHODS = ["Nakit", "Kart", "Belirtilmedi"]
CLAIM_TYPES = ["Hasarlı Paket", "Kayıp Paket", "Eksik İçerik"]
CLAIM_STATUSES = ["İnceleniyor", "Onaylandı", "Reddedildi"]


def create_sample_claim_photo(dest_path: str, title: str, subtitle: str) -> str:
    """Demo hasar/kayıp tazminat kayıtları için örnek kanıt görseli oluşturur."""
    from PIL import Image, ImageDraw
    os.makedirs(os.path.dirname(dest_path), exist_ok=True)
    img = Image.new("RGB", (640, 380), (35, 31, 28))
    dr = ImageDraw.Draw(img)
    dr.rectangle([0, 0, 640, 68], fill=(234, 88, 12))
    dr.rectangle([28, 92, 612, 344], fill=(46, 40, 36), outline=(234, 88, 12), width=3)
    dr.rectangle([190, 130, 450, 295], fill=(168, 130, 92), outline=(250, 247, 242), width=2)
    dr.line([(190, 130), (450, 295)], fill=(225, 29, 72), width=5)
    dr.line([(450, 130), (190, 295)], fill=(225, 29, 72), width=5)
    dr.text((20, 24), "KARAGOZ EXPRESS — HASAR / TESPIT KANIT GORSELI", fill=(255, 255, 255))
    dr.text((44, 104), title.encode("ascii", "replace").decode("ascii"), fill=(253, 186, 116))
    dr.text((44, 314), subtitle.encode("ascii", "replace").decode("ascii"), fill=(230, 224, 216))
    img.save(dest_path, format="PNG")
    return dest_path


class EnterpriseManager:
    """Sefer/Manifesto, Kurumsal Cari, COD Mutabakat ve Hasar/İade iş mantığı yöneticisi."""

    def __init__(self, db: DatabaseManager):
        self.db = db
        self.photos_dir = os.path.join(os.path.dirname(os.path.abspath(db.db_path)), "claim_photos")

    # =========================================================================
    # 1. SEFER VE MANİFESTO YÖNETİMİ
    # =========================================================================
    def generate_voyage_no(self) -> str:
        yr = datetime.now().year
        with self.db._connect() as conn:
            for _ in range(50):
                code = f"SFR-{yr}-{random.randint(1000, 9999)}"
                if not conn.execute("SELECT 1 FROM seferler WHERE sefer_no=?", (code,)).fetchone():
                    return code
        return f"SFR-{yr}-{int(datetime.now().timestamp()) % 10000}"

    def get_all_voyages(self) -> List[Dict[str, Any]]:
        with self.db._connect() as conn:
            voyages = [dict(r) for r in conn.execute("SELECT * FROM seferler ORDER BY guncelleme_zamani DESC, id DESC")]
            for v in voyages:
                agg = conn.execute(
                    """SELECT COUNT(k.id) AS cnt, COALESCE(SUM(k.agirlik), 0) AS kg,
                       COALESCE(SUM(k.desi), 0) AS ds, COALESCE(SUM(k.kapida_urun_bedeli), 0) AS cod
                       FROM sefer_kargolari sk JOIN kargolar k ON k.id=sk.kargo_id WHERE sk.sefer_id=?""",
                    (v["id"],),
                ).fetchone()
                v["kargo_sayisi"] = int(agg["cnt"])
                v["toplam_kg"] = round(float(agg["kg"]), 2)
                v["toplam_desi"] = round(float(agg["ds"]), 2)
                v["toplam_cod"] = round(float(agg["cod"]), 2)
        return voyages

    def get_voyage_by_id(self, sefer_id: int) -> Optional[Dict[str, Any]]:
        with self.db._connect() as conn:
            r = conn.execute("SELECT * FROM seferler WHERE id=?", (sefer_id,)).fetchone()
            return dict(r) if r else None

    def get_voyage_shipments(self, sefer_id: int) -> List[Dict[str, Any]]:
        with self.db._connect() as conn:
            return [dict(r) for r in conn.execute(
                """SELECT k.* FROM sefer_kargolari sk JOIN kargolar k ON k.id=sk.kargo_id
                   WHERE sk.sefer_id=? ORDER BY k.alici_il ASC, k.takip_no ASC""",
                (sefer_id,),
            )]

    def get_available_shipments_for_voyage(self, sefer_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """Teslim edilmemiş ve henüz bu sefere eklenmemiş aktif kargoları listeler."""
        with self.db._connect() as conn:
            if sefer_id:
                rows = conn.execute(
                    """SELECT * FROM kargolar WHERE durum NOT IN ('Teslim Edildi')
                       AND id NOT IN (SELECT kargo_id FROM sefer_kargolari WHERE sefer_id=?)
                       ORDER BY gonderici_il ASC, alici_il ASC, id DESC""",
                    (sefer_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT * FROM kargolar WHERE durum NOT IN ('Teslim Edildi')
                       ORDER BY gonderici_il ASC, alici_il ASC, id DESC"""
                ).fetchall()
            return [dict(r) for r in rows]

    def _validate_voyage_vehicle_capacity(self, plate: str, extra_kargo_ids: List[int]) -> None:
        veh = self.db.get_vehicle_by_plate(plate)
        if not veh:
            raise ValueError(f"'{plate}' plakalı araç filoda bulunamadı.")
        if veh["durum"] == "Bakımda":
            raise ValueError(f"SEFER OLUŞTURMA ENGELLENDİ!\n\n'{plate}' plakalı araç şu anda 'Bakımda' durumundadır.")
        with self.db._connect() as conn:
            cur_rows = conn.execute(
                "SELECT id, agirlik, desi FROM kargolar WHERE UPPER(arac_plaka)=UPPER(?) AND durum != 'Teslim Edildi'",
                (plate,),
            ).fetchall()
            existing_ids = {r["id"] for r in cur_rows}
            tot_kg = sum(float(r["agirlik"]) for r in cur_rows)
            tot_ds = sum(float(r["desi"]) for r in cur_rows)
            for kid in extra_kargo_ids:
                if kid not in existing_ids:
                    sh = conn.execute("SELECT agirlik, desi FROM kargolar WHERE id=?", (kid,)).fetchone()
                    if sh:
                        tot_kg += float(sh["agirlik"])
                        tot_ds += float(sh["desi"])
        if tot_kg > veh["max_agirlik_kg"] or tot_ds > veh["max_desi"]:
            raise ValueError(
                f"ARAÇ KAPASİTESİ AŞILDI!\n\nAraç: {plate} ({veh['arac_tipi']})\n"
                f"• Planlanan Toplam Yük: {tot_kg:.1f} kg / {tot_ds:.1f} desi\n"
                f"• Maksimum Kapasite: {veh['max_agirlik_kg']:.0f} kg / {veh['max_desi']:.0f} desi"
            )

    def create_voyage(
        self, actor: Dict[str, Any], plaka: str, surucu: str, cikis_il: str, cikis_sube: str,
        hedef_il: str, hedef_sube: str, kalkis_iso: str, kargo_ids: List[int], notlar: str = "",
    ) -> Tuple[int, str]:
        if actor.get("rol") not in (ROLE_ADMIN, ROLE_STAFF):
            raise PermissionError("Sefer oluşturma yetkiniz bulunmamaktadır.")
        p_clean = plaka.strip().upper()
        if not p_clean or not cikis_sube.strip() or not hedef_sube.strip():
            raise ValueError("Araç plakası, çıkış ve hedef şube/aktarma alanları zorunludur.")
        if cikis_il not in TURKEY_CITIES or hedef_il not in TURKEY_CITIES:
            raise ValueError("Geçerli çıkış ve hedef ili seçiniz.")
        if not kargo_ids:
            raise ValueError("Sefer manifestosuna eklemek için en az bir kargo seçiniz.")

        self._validate_voyage_vehicle_capacity(p_clean, kargo_ids)
        sefer_no = self.generate_voyage_no()
        now = now_iso()
        with self.db._connect() as conn:
            cur = conn.execute(
                """INSERT INTO seferler (sefer_no, arac_plaka, surucu_kurye, cikis_il, cikis_sube, hedef_il, hedef_sube,
                   durum, kalkis_zamani, varis_zamani, notlar, olusturan_kullanici, olusturma_zamani, guncelleme_zamani)
                   VALUES (?, ?, ?, ?, ?, ?, ?, 'Planlandı', ?, '', ?, ?, ?, ?)""",
                (sefer_no, p_clean, surucu.strip(), cikis_il, cikis_sube.strip(), hedef_il, hedef_sube.strip(),
                 kalkis_iso, notlar.strip(), actor["kullanici_adi"], now, now),
            )
            sefer_id = int(cur.lastrowid)
            for kid in kargo_ids:
                conn.execute("INSERT OR IGNORE INTO sefer_kargolari (sefer_id, kargo_id, eklenme_zamani) VALUES (?, ?, ?)", (sefer_id, kid, now))
                conn.execute(
                    "UPDATE kargolar SET arac_plaka=?, kurye_adi=CASE WHEN ?!='' THEN ? ELSE kurye_adi END, kalkis_zamani=?, guncelleme_zamani=? WHERE id=?",
                    (p_clean, surucu.strip(), surucu.strip(), kalkis_iso, now, kid),
                )
        self.db.log_audit(actor, "Sefer ve Manifesto İşlemi", f"Yeni sefer: {sefer_no} | Araç: {p_clean} | {len(kargo_ids)} kargo ({cikis_il} -> {hedef_il})")
        return sefer_id, sefer_no

    def add_shipments_to_voyage(self, actor: Dict[str, Any], sefer_id: int, kargo_ids: List[int]) -> int:
        if actor.get("rol") not in (ROLE_ADMIN, ROLE_STAFF):
            raise PermissionError("Sefere kargo ekleme yetkiniz yok.")
        voy = self.get_voyage_by_id(sefer_id)
        if not voy:
            raise ValueError("Sefer bulunamadı.")
        if not kargo_ids:
            raise ValueError("Eklemek için en az bir kargo seçiniz.")
        self._validate_voyage_vehicle_capacity(voy["arac_plaka"], kargo_ids)
        now = now_iso()
        added = 0
        with self.db._connect() as conn:
            for kid in kargo_ids:
                c = conn.execute("INSERT OR IGNORE INTO sefer_kargolari (sefer_id, kargo_id, eklenme_zamani) VALUES (?, ?, ?)", (sefer_id, kid, now))
                if c.rowcount > 0:
                    added += 1
                    conn.execute("UPDATE kargolar SET arac_plaka=?, kurye_adi=?, guncelleme_zamani=? WHERE id=?",
                                 (voy["arac_plaka"], voy["surucu_kurye"] or "", now, kid))
            conn.execute("UPDATE seferler SET guncelleme_zamani=? WHERE id=?", (now, sefer_id))
        self.db.log_audit(actor, "Sefer ve Manifesto İşlemi", f"{voy['sefer_no']} seferine {added} kargo eklendi.")
        return added

    def remove_shipment_from_voyage(self, actor: Dict[str, Any], sefer_id: int, kargo_id: int) -> None:
        if actor.get("rol") not in (ROLE_ADMIN, ROLE_STAFF):
            raise PermissionError("Seferden kargo çıkarma yetkiniz yok.")
        voy = self.get_voyage_by_id(sefer_id)
        if not voy:
            raise ValueError("Sefer bulunamadı.")
        with self.db._connect() as conn:
            conn.execute("DELETE FROM sefer_kargolari WHERE sefer_id=? AND kargo_id=?", (sefer_id, kargo_id))
            conn.execute("UPDATE seferler SET guncelleme_zamani=? WHERE id=?", (now_iso(), sefer_id))
        self.db.log_audit(actor, "Sefer ve Manifesto İşlemi", f"{voy['sefer_no']} seferinden kargo (#{kargo_id}) çıkarıldı.")

    def bulk_update_voyage_status(
        self, actor: Dict[str, Any], sefer_id: int, new_voyage_status: str,
        current_city: str, current_branch: str, event_iso: str, note: str = "",
    ) -> int:
        """Sefer yola çıktığında / aktarmaya ulaştığında araçtaki TÜM kargoları tek tıkla günceller."""
        if actor.get("rol") not in (ROLE_ADMIN, ROLE_STAFF):
            raise PermissionError("Toplu sefer güncelleme yetkiniz bulunmamaktadır.")
        voy = self.get_voyage_by_id(sefer_id)
        if not voy:
            raise ValueError("Güncellenecek sefer bulunamadı.")
        if new_voyage_status not in VOYAGE_STATUSES:
            raise ValueError("Geçersiz sefer durumu.")
        if current_city not in TURKEY_CITIES or not current_branch.strip():
            raise ValueError("Geçerli konum ili ve şube/aktarma merkezi seçiniz.")

        cargo_status_map = {
            "Planlandı": "Kabul Edildi",
            "Yola Çıktı": "Çıkış Şubesinden Yola Çıktı",
            "Aktarma Merkezinde": "Aktarma Merkezinde",
            "Varış Şubesinde": "Varış Şubesinde",
            "Tamamlandı": "Varış Şubesinde",
        }
        mapped_status = cargo_status_map[new_voyage_status]
        now = now_iso()
        ev_time = event_iso or now
        shipments = self.get_voyage_shipments(sefer_id)
        updated_ids: List[int] = []

        with self.db._connect() as conn:
            dep_val = ev_time if new_voyage_status == "Yola Çıktı" else voy["kalkis_zamani"]
            arr_val = ev_time if new_voyage_status in ("Aktarma Merkezinde", "Varış Şubesinde", "Tamamlandı") else voy["varis_zamani"]
            conn.execute(
                "UPDATE seferler SET durum=?, kalkis_zamani=?, varis_zamani=?, guncelleme_zamani=? WHERE id=?",
                (new_voyage_status, dep_val, arr_val, now, sefer_id),
            )
            if new_voyage_status == "Yola Çıktı":
                conn.execute("UPDATE araclar SET durum='Seferde' WHERE UPPER(plaka)=UPPER(?) AND durum != 'Bakımda'", (voy["arac_plaka"],))
            elif new_voyage_status == "Tamamlandı":
                conn.execute("UPDATE araclar SET durum='Müsait' WHERE UPPER(plaka)=UPPER(?) AND durum != 'Bakımda'", (voy["arac_plaka"],))

            for sh in shipments:
                if sh["durum"] == "Teslim Edildi":
                    continue
                k_dep = ev_time if new_voyage_status == "Yola Çıktı" else (sh["kalkis_zamani"] or ev_time)
                k_arr = ev_time if new_voyage_status in ("Aktarma Merkezinde", "Varış Şubesinde", "Tamamlandı") else ""
                desc = note.strip() or f"[Sefer {voy['sefer_no']}] Araç ({voy['arac_plaka']}) {new_voyage_status} — {current_branch.strip()} ({current_city})."
                conn.execute(
                    """UPDATE kargolar SET durum=?, mevcut_il=?, mevcut_sube=?, arac_plaka=?, kurye_adi=?,
                       kalkis_zamani=?, varis_zamani=?, guncelleme_zamani=? WHERE id=?""",
                    (mapped_status, current_city, current_branch.strip(), voy["arac_plaka"],
                     voy["surucu_kurye"] or sh["kurye_adi"], k_dep, k_arr, now, sh["id"]),
                )
                self.db._sync_stops(conn, sh["id"], mapped_status, current_city, current_branch.strip(),
                                    voy["arac_plaka"], voy["surucu_kurye"] or sh["kurye_adi"], ev_time)
                conn.execute(
                    """INSERT INTO hareket_gecmisi (kargo_id, takip_no, zaman, durum, il, sube, arac_plaka, kurye_adi, kalkis_saati, varis_saati, aciklama)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (sh["id"], sh["takip_no"], ev_time, mapped_status, current_city, current_branch.strip(),
                     voy["arac_plaka"], voy["surucu_kurye"] or sh["kurye_adi"], k_dep, k_arr, desc),
                )
                updated_ids.append(sh["id"])

        for kid in updated_ids:
            self.db.create_customer_notifications(actor, kid, mapped_status, note)
        self.db.log_audit(
            actor, "Toplu Sefer Güncellemesi",
            f"Sefer {voy['sefer_no']} ({voy['arac_plaka']}) -> {new_voyage_status} | Konum: {current_branch} ({current_city}) | {len(updated_ids)} kargo toplu güncellendi.",
        )
        return len(updated_ids)

    def delete_voyage(self, actor: Dict[str, Any], sefer_id: int) -> None:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Sefer silme işlemi yalnızca Yönetici yetkisiyle yapılabilir.")
        voy = self.get_voyage_by_id(sefer_id)
        if not voy:
            raise ValueError("Silinecek sefer bulunamadı.")
        with self.db._connect() as conn:
            conn.execute("DELETE FROM seferler WHERE id=?", (sefer_id,))
        self.db.log_audit(actor, "Sefer ve Manifesto İşlemi", f"Sefer silindi: {voy['sefer_no']}")

    def generate_manifest_pdf(self, sefer_id: int, filepath: str) -> None:
        """Şoföre teslim edilecek barkod/QR özetli resmi PDF Sefer Manifestosu üretir."""
        from reportlab.graphics.barcode import code128
        from reportlab.lib import colors as rl_colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import mm
        from reportlab.pdfgen import canvas as pdf_canvas
        import reports as rep

        rep._ensure_pdf_fonts()
        voy = self.get_voyage_by_id(sefer_id)
        if not voy:
            raise ValueError("Sefer bulunamadı.")
        shipments = self.get_voyage_shipments(sefer_id)
        veh = self.db.get_vehicle_by_plate(voy["arac_plaka"])
        cfg = self.db.get_settings()
        firma = cfg.get("firma_adi", DEFAULT_SETTINGS["firma_adi"]).strip() or DEFAULT_SETTINGS["firma_adi"]

        tot_kg = round(sum(float(s["agirlik"]) for s in shipments), 2)
        tot_ds = round(sum(float(s["desi"]) for s in shipments), 2)
        tot_cod = round(sum(float(s.get("kapida_urun_bedeli") or 0) for s in shipments if s["odeme_turu"] == "Kapıda Ödeme"), 2)

        c = pdf_canvas.Canvas(filepath, pagesize=A4)
        w, h = A4
        m = 14 * mm

        # Üst Obsidyen & Bakır Kurumsal Bant
        c.setFillColor(rl_colors.HexColor("#1C1917"))
        c.roundRect(m, h - 35 * mm, w - 2 * m, 23 * mm, 4 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.HexColor("#EA580C"))
        c.rect(m, h - 35 * mm, 4 * mm, 23 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.white); c.setFont(rep.PDF_BOLD, 15)
        c.drawString(m + 8 * mm, h - 21.5 * mm, f"{firma[:30]} — SEFER MANİFESTOSU")
        c.setFillColor(rl_colors.HexColor("#FDBA74")); c.setFont(rep.PDF_REG, 9)
        c.drawString(m + 8 * mm, h - 28.5 * mm, "ARAÇ YÜKLEME, SEVK VE ŞOFÖR TESLİM MANİFESTO BELGESİ")
        c.setFillColor(rl_colors.white); c.setFont(rep.PDF_BOLD, 13)
        c.drawRightString(w - m - 6 * mm, h - 21.5 * mm, voy["sefer_no"])
        c.setFillColor(rl_colors.HexColor("#D6CFC7")); c.setFont(rep.PDF_REG, 8.5)
        c.drawRightString(w - m - 6 * mm, h - 28.5 * mm, f"Durum: {voy['durum']}  |  Tarih: {format_dt_tr(now_iso())}")

        # Araç, Sürücü, Barkod & QR Özet Kutusu
        y_top, box_h = h - 41 * mm, 38 * mm
        c.setFillColor(rl_colors.HexColor("#FBF7F0")); c.setStrokeColor(rl_colors.HexColor("#DED6CA"))
        c.roundRect(m, y_top - box_h, w - 2 * m, box_h, 3 * mm, fill=1, stroke=1)
        code128.Code128(voy["sefer_no"], barHeight=14 * mm, barWidth=0.45 * mm).drawOn(c, m + 5 * mm, y_top - 19 * mm)
        c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(rep.PDF_BOLD, 8.8)
        c.drawString(m + 6 * mm, y_top - 25.5 * mm, f"SEFER: {voy['sefer_no']}  |  PLAKA: {voy['arac_plaka']}")
        c.setFont(rep.PDF_REG, 8.4)
        c.drawString(m + 6 * mm, y_top - 32 * mm, f"Şoför / Kurye: {voy['surucu_kurye'] or '-'}  |  Kalkış: {format_dt_tr(voy['kalkis_zamani'])}")

        c.setFont(rep.PDF_BOLD, 9.2); c.setFillColor(rl_colors.HexColor("#C2410C"))
        c.drawString(m + 82 * mm, y_top - 10 * mm, f"HAT: {voy['cikis_il'].upper()} → {voy['hedef_il'].upper()}")
        c.setFont(rep.PDF_REG, 8.2); c.setFillColor(rl_colors.HexColor("#1C1917"))
        c.drawString(m + 82 * mm, y_top - 16.5 * mm, f"Çıkış: {voy['cikis_sube'][:34]}")
        c.drawString(m + 82 * mm, y_top - 22.5 * mm, f"Hedef: {voy['hedef_sube'][:34]}")
        cap_txt = f" / {veh['max_agirlik_kg']:.0f} kg" if veh else ""
        c.setFont(rep.PDF_BOLD, 8.4)
        c.drawString(m + 82 * mm, y_top - 29.5 * mm, f"Paket: {len(shipments)}  |  Yük: {tot_kg:.1f} kg{cap_txt}  |  {tot_ds:.1f} desi")
        c.drawString(m + 82 * mm, y_top - 35 * mm, f"Toplam Kapıda Ödeme (COD): {format_tl(tot_cod)}")

        qr_txt = f"MANIFESTO:{voy['sefer_no']}\nPLAKA:{voy['arac_plaka']}\nPAKET:{len(shipments)}\nKG:{tot_kg}\nHAT:{voy['cikis_il']}->{voy['hedef_il']}"
        c.drawImage(rep._make_qr_reader(qr_txt), w - m - 32 * mm, y_top - box_h + 4 * mm, width=29 * mm, height=29 * mm)

        # Araçtaki Kargo Listesi Tablosu
        yt = y_top - box_h - 8 * mm
        c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(rep.PDF_BOLD, 10)
        c.drawString(m, yt, f"ARAÇTAKİ GÖNDERİLER VE BARKOD ÖZET LİSTESİ ({len(shipments)} PAKET)")
        yt -= 5 * mm
        c.setFillColor(rl_colors.HexColor("#292524"))
        c.rect(m, yt - 7 * mm, w - 2 * m, 7 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.HexColor("#FDBA74")); c.setFont(rep.PDF_BOLD, 8)
        for x_off, lbl in [(2, "#"), (9, "Takip No"), (40, "Alıcı"), (78, "Varış"), (106, "Kg/Desi"), (126, "Ödeme / COD"), (158, "Durum")]:
            c.drawString(m + x_off * mm, yt - 5 * mm, lbl)

        ry = yt - 13 * mm
        c.setFont(rep.PDF_REG, 7.8)
        for idx, s in enumerate(shipments[:22], start=1):
            c.setFillColor(rl_colors.HexColor("#FBF7F0") if idx % 2 == 0 else rl_colors.white)
            c.rect(m, ry - 1.5 * mm, w - 2 * m, 6.4 * mm, fill=1, stroke=0)
            c.setFillColor(rl_colors.HexColor("#1C1917"))
            c.drawString(m + 2 * mm, ry + 0.5 * mm, str(idx))
            c.setFont(rep.PDF_BOLD, 7.6); c.drawString(m + 9 * mm, ry + 0.5 * mm, s["takip_no"])
            c.setFont(rep.PDF_REG, 7.6)
            c.drawString(m + 40 * mm, ry + 0.5 * mm, s["alici_ad"][:21])
            c.drawString(m + 78 * mm, ry + 0.5 * mm, f"{s['alici_il']}/{s['alici_ilce']}"[:16])
            c.drawString(m + 106 * mm, ry + 0.5 * mm, f"{s['agirlik']}/{s['desi']}")
            cod_s = f"COD {format_tl(float(s.get('kapida_urun_bedeli') or 0))}" if s["odeme_turu"] == "Kapıda Ödeme" else s["odeme_turu"][:15]
            c.drawString(m + 126 * mm, ry + 0.5 * mm, cod_s[:19])
            c.drawString(m + 158 * mm, ry + 0.5 * mm, s["durum"][:16])
            ry -= 6.4 * mm

        # Toplam Özet Şeridi + İmza Blokları
        c.setFillColor(rl_colors.HexColor("#FFEDD5")); c.setStrokeColor(rl_colors.HexColor("#EA580C"))
        c.roundRect(m, 54 * mm, w - 2 * m, 11 * mm, 2.5 * mm, fill=1, stroke=1)
        c.setFillColor(rl_colors.HexColor("#9A3412")); c.setFont(rep.PDF_BOLD, 8.8)
        c.drawString(m + 4 * mm, 58 * mm, f"TOPLAM: {len(shipments)} Paket  |  Ağırlık: {tot_kg:.2f} kg  |  Desi: {tot_ds:.2f}  |  Kapıda Tahsil Edilecek COD: {format_tl(tot_cod)}")

        sig_y, sig_h, sig_w = 22 * mm, 26 * mm, (w - 2 * m - 6 * mm) / 2
        for idx, (title, person) in enumerate([("SEVK YETKİLİSİ / ŞUBE AMİRİ", voy["olusturan_kullanici"]), ("TESLİM ALAN ŞOFÖR / KURYE", voy["surucu_kurye"] or "-")]):
            sx = m + idx * (sig_w + 6 * mm)
            c.setStrokeColor(rl_colors.HexColor("#A89F96")); c.setFillColor(rl_colors.white)
            c.roundRect(sx, sig_y, sig_w, sig_h, 2.5 * mm, fill=1, stroke=1)
            c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(rep.PDF_BOLD, 8.5)
            c.drawCentredString(sx + sig_w / 2, sig_y + sig_h - 6 * mm, title)
            c.setFont(rep.PDF_REG, 8)
            c.drawString(sx + 4 * mm, sig_y + 12 * mm, f"Ad Soyad: {person[:32]}")
            c.drawString(sx + 4 * mm, sig_y + 5 * mm, "Tarih / İmza:")
        c.setFillColor(rl_colors.HexColor("#6B6259")); c.setFont(rep.PDF_REG, 7.5)
        c.drawCentredString(w / 2, 12 * mm, f"{firma} — Resmi Sefer & Araç Yükleme Manifestosu")
        c.save()

    # =========================================================================
    # 2. KURUMSAL MÜŞTERİ CARİSİ
    # =========================================================================
    def get_all_corporate_customers(self, only_active: bool = False) -> List[Dict[str, Any]]:
        month_pfx = datetime.now().strftime("%Y-%m")
        q = "SELECT * FROM kurumsal_musteriler" + (" WHERE aktif=1" if only_active else "") + " ORDER BY firma_adi ASC"
        with self.db._connect() as conn:
            rows = [dict(r) for r in conn.execute(q)]
            for c in rows:
                mid = c["id"]
                m_agg = conn.execute(
                    "SELECT COUNT(*) AS cnt, COALESCE(SUM(ucret), 0) AS tot FROM kargolar WHERE kurumsal_musteri_id=? AND olusturma_zamani LIKE ?",
                    (mid, f"{month_pfx}%"),
                ).fetchone()
                all_cnt = conn.execute("SELECT COUNT(*) FROM kargolar WHERE kurumsal_musteri_id=?", (mid,)).fetchone()[0]
                borc = conn.execute("SELECT COALESCE(SUM(tutar), 0) FROM cari_hareketler WHERE musteri_id=? AND islem_turu LIKE 'Borç%'", (mid,)).fetchone()[0]
                tahsil = conn.execute("SELECT COALESCE(SUM(tutar), 0) FROM cari_hareketler WHERE musteri_id=? AND islem_turu='Tahsilat'", (mid,)).fetchone()[0]
                c["aylik_gonderi_sayisi"] = int(m_agg["cnt"])
                c["aylik_gonderi_tutari"] = round(float(m_agg["tot"]), 2)
                c["toplam_gonderi"] = int(all_cnt)
                c["toplam_borc"] = round(float(borc), 2)
                c["toplam_tahsilat"] = round(float(tahsil), 2)
                c["bakiye"] = round(float(borc) - float(tahsil), 2)
        return rows

    def get_corporate_customer_by_id(self, musteri_id: int) -> Optional[Dict[str, Any]]:
        return next((c for c in self.get_all_corporate_customers() if c["id"] == musteri_id), None)

    def save_corporate_customer(
        self, actor: Dict[str, Any], firma_adi: str, vergi_no: str, yetkili_ad: str, telefon: str,
        eposta: str, il: str, ilce: str, adres: str, indirim_orani: float, kredi_limiti: float,
        notlar: str = "", aktif: int = 1, musteri_id: Optional[int] = None,
    ) -> int:
        if actor.get("rol") not in (ROLE_ADMIN, ROLE_STAFF):
            raise PermissionError("Kurumsal müşteri kaydı için Yönetici veya Şube Personeli yetkisi gereklidir.")
        if not firma_adi.strip() or not yetkili_ad.strip() or not telefon.strip() or il not in TURKEY_CITIES or not adres.strip():
            raise ValueError("Firma adı, yetkili, telefon, il ve adres alanları zorunludur.")
        if indirim_orani < 0 or indirim_orani > 60:
            raise ValueError("Özel indirim oranı %0 ile %60 arasında olmalıdır.")
        try:
            with self.db._connect() as conn:
                if musteri_id:
                    conn.execute(
                        """UPDATE kurumsal_musteriler SET firma_adi=?, vergi_no=?, yetkili_ad=?, telefon=?, eposta=?,
                           il=?, ilce=?, adres=?, indirim_orani=?, kredi_limiti=?, notlar=?, aktif=? WHERE id=?""",
                        (firma_adi.strip(), vergi_no.strip(), yetkili_ad.strip(), telefon.strip(), eposta.strip(),
                         il, ilce.strip(), adres.strip(), round(indirim_orani, 1), round(kredi_limiti, 2), notlar.strip(), aktif, musteri_id),
                    )
                    cid = musteri_id
                else:
                    cur = conn.execute(
                        """INSERT INTO kurumsal_musteriler (firma_adi, vergi_no, yetkili_ad, telefon, eposta, il, ilce, adres,
                           indirim_orani, kredi_limiti, notlar, aktif, olusturma_zamani) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (firma_adi.strip(), vergi_no.strip(), yetkili_ad.strip(), telefon.strip(), eposta.strip(),
                         il, ilce.strip(), adres.strip(), round(indirim_orani, 1), round(kredi_limiti, 2), notlar.strip(), aktif, now_iso()),
                    )
                    cid = int(cur.lastrowid)
        except Exception as exc:
            if "UNIQUE" in str(exc):
                raise ValueError(f"'{firma_adi.strip()}' adlı kurumsal müşteri zaten kayıtlı.")
            raise
        self.db.log_audit(actor, "Kurumsal Cari İşlemi", f"{'Güncellendi' if musteri_id else 'Eklendi'}: {firma_adi.strip()} (İndirim: %{indirim_orani:.1f})")
        return cid

    def delete_corporate_customer(self, actor: Dict[str, Any], musteri_id: int) -> None:
        if actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Kurumsal müşteri silme işlemi yalnızca Yönetici yetkisiyle yapılabilir.")
        cust = self.get_corporate_customer_by_id(musteri_id)
        if not cust:
            raise ValueError("Silinecek kurumsal müşteri bulunamadı.")
        ledger = self.get_corporate_ledger(musteri_id)
        with self.db._connect() as conn:
            conn.execute("UPDATE kargolar SET kurumsal_musteri_id=NULL WHERE kurumsal_musteri_id=?", (musteri_id,))
            conn.execute("DELETE FROM kurumsal_musteriler WHERE id=?", (musteri_id,))
        self.db.archive_to_trash(
            actor, "Kurumsal Müşteri", f"{cust['firma_adi']} (%{cust['indirim_orani']:.0f} indirim • {cust['il']})",
            "", {"customer": cust, "ledger": ledger},
        )
        self.db.log_audit(actor, "Kurumsal Cari İşlemi", f"Kurumsal müşteri çöp kutusuna taşındı: {cust['firma_adi']}")

    def record_corporate_payment(self, actor: Dict[str, Any], musteri_id: int, tutar: float, odeme_yontemi: str, aciklama: str = "") -> None:
        if actor.get("rol") not in (ROLE_ADMIN, ROLE_STAFF):
            raise PermissionError("Tahsilat girişi için Yönetici veya Şube Personeli yetkisi gereklidir.")
        cust = self.get_corporate_customer_by_id(musteri_id)
        if not cust:
            raise ValueError("Kurumsal müşteri bulunamadı.")
        if tutar <= 0:
            raise ValueError("Tahsilat tutarı 0'dan büyük olmalıdır.")
        with self.db._connect() as conn:
            conn.execute(
                """INSERT INTO cari_hareketler (musteri_id, zaman, islem_turu, takip_no, odeme_yontemi, tutar, aciklama, kullanici_adi)
                   VALUES (?, ?, 'Tahsilat', '', ?, ?, ?, ?)""",
                (musteri_id, now_iso(), odeme_yontemi, round(tutar, 2), aciklama.strip() or f"{odeme_yontemi} ile cari tahsilat", actor["kullanici_adi"]),
            )
        self.db.log_audit(actor, "Kurumsal Tahsilat", f"{cust['firma_adi']} | {format_tl(tutar)} ({odeme_yontemi}) {aciklama.strip()}".strip())

    def get_corporate_ledger(self, musteri_id: int) -> List[Dict[str, Any]]:
        with self.db._connect() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM cari_hareketler WHERE musteri_id=? ORDER BY zaman DESC, id DESC", (musteri_id,))]

    def generate_corporate_statement_pdf(self, musteri_id: int, filepath: str) -> None:
        """Kurumsal müşteri için resmi PDF Cari Hesap Ekstresi oluşturur."""
        from reportlab.lib import colors as rl_colors
        from reportlab.lib.pagesizes import A4
        from reportlab.lib.units import mm
        from reportlab.pdfgen import canvas as pdf_canvas
        import reports as rep

        rep._ensure_pdf_fonts()
        cust = self.get_corporate_customer_by_id(musteri_id)
        if not cust:
            raise ValueError("Kurumsal müşteri bulunamadı.")
        ledger = self.get_corporate_ledger(musteri_id)
        cfg = self.db.get_settings()
        firma = cfg.get("firma_adi", DEFAULT_SETTINGS["firma_adi"]).strip() or DEFAULT_SETTINGS["firma_adi"]

        c = pdf_canvas.Canvas(filepath, pagesize=A4)
        w, h = A4
        m = 14 * mm

        # Başlık Bandı
        c.setFillColor(rl_colors.HexColor("#1C1917"))
        c.roundRect(m, h - 34 * mm, w - 2 * m, 22 * mm, 4 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.HexColor("#EA580C"))
        c.rect(m, h - 34 * mm, 4 * mm, 22 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.white); c.setFont(rep.PDF_BOLD, 15)
        c.drawString(m + 8 * mm, h - 21 * mm, f"{firma[:30]} — CARİ HESAP EKSTRESİ")
        c.setFillColor(rl_colors.HexColor("#FDBA74")); c.setFont(rep.PDF_REG, 9)
        c.drawString(m + 8 * mm, h - 28 * mm, "KURUMSAL MÜŞTERİ FATURALAMA, İNDİRİM VE TAHSİLAT ÖZETİ")
        c.setFillColor(rl_colors.white); c.setFont(rep.PDF_REG, 8.5)
        c.drawRightString(w - m - 6 * mm, h - 24 * mm, f"Ekstre Tarihi: {format_dt_tr(now_iso())}")

        # Müşteri Profil & Bakiye Özet Kutuları
        y_top, box_h = h - 40 * mm, 36 * mm
        c.setFillColor(rl_colors.HexColor("#FBF7F0")); c.setStrokeColor(rl_colors.HexColor("#DED6CA"))
        c.roundRect(m, y_top - box_h, w - 2 * m, box_h, 3 * mm, fill=1, stroke=1)
        c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(rep.PDF_BOLD, 11)
        c.drawString(m + 5 * mm, y_top - 8.5 * mm, cust["firma_adi"][:44])
        c.setFont(rep.PDF_REG, 8.6)
        c.drawString(m + 5 * mm, y_top - 15 * mm, f"Yetkili: {cust['yetkili_ad']}  |  Tel: {cust['telefon']}  |  VKN: {cust['vergi_no'] or '-'}")
        c.drawString(m + 5 * mm, y_top - 21 * mm, f"Adres: {cust['il']}/{cust['ilce']} — {cust['adres'][:52]}")
        c.setFillColor(rl_colors.HexColor("#C2410C")); c.setFont(rep.PDF_BOLD, 8.8)
        c.drawString(m + 5 * mm, y_top - 28 * mm, f"Anlaşmalı İndirim Oranı: %{cust['indirim_orani']:.1f}  |  Bu Ay Gönderi: {cust['aylik_gonderi_sayisi']} adet ({format_tl(cust['aylik_gonderi_tutari'])})")
        c.setFillColor(rl_colors.HexColor("#0F766E"))
        c.drawString(m + 5 * mm, y_top - 33.5 * mm, f"Toplam Borç: {format_tl(cust['toplam_borc'])}   |   Toplam Tahsilat: {format_tl(cust['toplam_tahsilat'])}   |   NET BAKİYE: {format_tl(cust['bakiye'])}")

        # Cari Hareketler Tablosu
        yt = y_top - box_h - 8 * mm
        c.setFillColor(rl_colors.HexColor("#1C1917")); c.setFont(rep.PDF_BOLD, 10)
        c.drawString(m, yt, f"CARİ HESAP HAREKETLERİ ({len(ledger)} KAYIT)")
        yt -= 5 * mm
        c.setFillColor(rl_colors.HexColor("#292524"))
        c.rect(m, yt - 7 * mm, w - 2 * m, 7 * mm, fill=1, stroke=0)
        c.setFillColor(rl_colors.HexColor("#FDBA74")); c.setFont(rep.PDF_BOLD, 8)
        for x_off, lbl in [(2, "Tarih-Saat"), (33, "İşlem Türü"), (62, "Takip No"), (92, "Yöntem"), (116, "Tutar"), (140, "Açıklama")]:
            c.drawString(m + x_off * mm, yt - 5 * mm, lbl)

        ry = yt - 13 * mm
        c.setFont(rep.PDF_REG, 7.8)
        for idx, mv in enumerate(ledger[:26]):
            c.setFillColor(rl_colors.HexColor("#FBF7F0") if idx % 2 == 0 else rl_colors.white)
            c.rect(m, ry - 1.5 * mm, w - 2 * m, 6.2 * mm, fill=1, stroke=0)
            is_pay = mv["islem_turu"] == "Tahsilat"
            c.setFillColor(rl_colors.HexColor("#15803D") if is_pay else rl_colors.HexColor("#1C1917"))
            c.drawString(m + 2 * mm, ry + 0.5 * mm, format_dt_tr(mv["zaman"]))
            c.drawString(m + 33 * mm, ry + 0.5 * mm, mv["islem_turu"])
            c.drawString(m + 62 * mm, ry + 0.5 * mm, mv["takip_no"] or "-")
            c.drawString(m + 92 * mm, ry + 0.5 * mm, mv["odeme_yontemi"][:13])
            sign = "-" if is_pay else "+"
            c.setFont(rep.PDF_BOLD, 7.8); c.drawString(m + 116 * mm, ry + 0.5 * mm, f"{sign}{format_tl(float(mv['tutar']))}")
            c.setFont(rep.PDF_REG, 7.6); c.drawString(m + 140 * mm, ry + 0.5 * mm, (mv["aciklama"] or "-")[:27])
            ry -= 6.2 * mm

        c.setFillColor(rl_colors.HexColor("#FFEDD5")); c.setStrokeColor(rl_colors.HexColor("#EA580C"))
        c.roundRect(m, 22 * mm, w - 2 * m, 12 * mm, 2.5 * mm, fill=1, stroke=1)
        c.setFillColor(rl_colors.HexColor("#9A3412")); c.setFont(rep.PDF_BOLD, 9.5)
        c.drawString(m + 5 * mm, 26.5 * mm, f"GÜNCEL BORÇ BAKİYESİ: {format_tl(cust['bakiye'])}   (Kredi Limiti: {format_tl(float(cust['kredi_limiti']))})")
        c.setFillColor(rl_colors.HexColor("#6B6259")); c.setFont(rep.PDF_REG, 7.5)
        c.drawCentredString(w / 2, 12 * mm, f"{firma} — Elektronik Kurumsal Cari Hesap Ekstresi")
        c.save()

    # =========================================================================
    # 3. KAPIDA ÖDEME (COD) MUTABAKATI
    # =========================================================================
    def sync_cod_records(self) -> None:
        """Tüm Kapıda Ödeme kargolarının cod_mutabakat tablosunda karşılığı olmasını garanti eder."""
        now = now_iso()
        with self.db._connect() as conn:
            missing = conn.execute(
                "SELECT * FROM kargolar WHERE odeme_turu='Kapıda Ödeme' AND id NOT IN (SELECT kargo_id FROM cod_mutabakat)"
            ).fetchall()
            for s in missing:
                urun_bed = float(s["kapida_urun_bedeli"] or 0.0)
                if urun_bed <= 0:
                    urun_bed = round(float(s["ucret"]) * 3.5 + 450.0, 2)
                    conn.execute("UPDATE kargolar SET kapida_urun_bedeli=? WHERE id=?", (urun_bed, s["id"]))
                st = "Kuryede" if s["durum"] == "Teslim Edildi" else "Bekliyor"
                mth = "Nakit" if st == "Kuryede" else "Belirtilmedi"
                conn.execute(
                    """INSERT OR IGNORE INTO cod_mutabakat
                       (kargo_id, takip_no, gonderici_ad, alici_ad, kurye_adi, sube_adi, urun_bedeli, kargo_ucreti,
                        tahsil_yontemi, durum, kurye_tahsil_zamani, guncelleme_zamani)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (s["id"], s["takip_no"], s["gonderici_ad"], s["alici_ad"], s["kurye_adi"], s["mevcut_sube"],
                     urun_bed, float(s["ucret"]), mth, st, s["teslim_zamani"] if st == "Kuryede" else "", now),
                )

    def get_cod_records(
        self, stage_filter: str = "Tümü", method_filter: str = "Tümü", query: str = "", courier_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        self.sync_cod_records()
        with self.db._connect() as conn:
            rows = [dict(r) for r in conn.execute(
                """SELECT c.*, k.durum AS kargo_durumu, k.alici_il, k.gonderici_il
                   FROM cod_mutabakat c JOIN kargolar k ON k.id=c.kargo_id
                   ORDER BY CASE c.durum WHEN 'Kuryede' THEN 1 WHEN 'Şubede' THEN 2 WHEN 'Bekliyor' THEN 3 ELSE 4 END, c.guncelleme_zamani DESC"""
            )]
        q = tr_lower(query.strip())
        res = []
        for r in rows:
            if courier_name and tr_lower(r["kurye_adi"]) != tr_lower(courier_name):
                continue
            if stage_filter != "Tümü" and r["durum"] != stage_filter:
                continue
            if method_filter != "Tümü" and r["tahsil_yontemi"] != method_filter:
                continue
            if q and q not in tr_lower(f"{r['takip_no']} {r['gonderici_ad']} {r['alici_ad']} {r['kurye_adi']} {r['sube_adi']} {r['referans_not']}"):
                continue
            res.append(r)
        return res

    def get_cod_summary(self, courier_name: Optional[str] = None) -> Dict[str, Any]:
        rows = self.get_cod_records(courier_name=courier_name)
        sums = {st: 0.0 for st in COD_STAGES}
        cnts = {st: 0 for st in COD_STAGES}
        nakit, kart = 0.0, 0.0
        for r in rows:
            amt = float(r["urun_bedeli"])
            sums[r["durum"]] = round(sums.get(r["durum"], 0.0) + amt, 2)
            cnts[r["durum"]] = cnts.get(r["durum"], 0) + 1
            if r["tahsil_yontemi"] == "Nakit" and r["durum"] != "Bekliyor":
                nakit += amt
            elif r["tahsil_yontemi"] == "Kart" and r["durum"] != "Bekliyor":
                kart += amt
        return {
            "toplam_kayit": len(rows), "tutarlar": sums, "sayilar": cnts,
            "finansal_acik": round(sums["Kuryede"] + sums["Şubede"], 2),
            "nakit_toplam": round(nakit, 2), "kart_toplam": round(kart, 2),
        }

    def update_cod_stage(
        self, actor: Dict[str, Any], cod_id: int, new_stage: str, method: str,
        urun_bedeli: Optional[float] = None, ref_note: str = "",
    ) -> None:
        if new_stage not in COD_STAGES:
            raise ValueError("Geçersiz mutabakat aşaması.")
        with self.db._connect() as conn:
            row = conn.execute("SELECT * FROM cod_mutabakat WHERE id=?", (cod_id,)).fetchone()
            if not row:
                raise ValueError("COD mutabakat kaydı bulunamadı.")
            role = actor.get("rol")
            if new_stage == "Göndericiye Aktarıldı" and role != ROLE_ADMIN:
                raise PermissionError("Göndericiye aktarım onayı yalnızca Yönetici (Admin) yetkisiyle yapılabilir.")
            if new_stage == "Şubede" and role not in (ROLE_ADMIN, ROLE_STAFF):
                raise PermissionError("Şube kasa tesellümü yalnızca Şube Personeli veya Yönetici tarafından onaylanabilir.")
            if role == ROLE_COURIER:
                if tr_lower(row["kurye_adi"]) != tr_lower(actor["ad_soyad"]):
                    raise PermissionError("Yalnızca kendi zimmetinizdeki COD kayıtlarını güncelleyebilirsiniz.")
                if new_stage != "Kuryede":
                    raise PermissionError("Kurye rolü yalnızca tahsilatı 'Kuryede' (Nakit/Kart) olarak işleyebilir.")

            if new_stage != "Bekliyor" and method not in ("Nakit", "Kart"):
                raise ValueError("Tahsilat aşaması için ödeme yöntemini 'Nakit' veya 'Kart' olarak seçiniz.")

            now = now_iso()
            amt = round(float(urun_bedeli), 2) if (urun_bedeli is not None and urun_bedeli > 0) else float(row["urun_bedeli"])
            k_ts = row["kurye_tahsil_zamani"] or (now if new_stage in ("Kuryede", "Şubede", "Göndericiye Aktarıldı") else "")
            s_ts = row["sube_teslim_zamani"] or (now if new_stage in ("Şubede", "Göndericiye Aktarıldı") else "")
            g_ts = row["gonderici_aktarim_zamani"] or (now if new_stage == "Göndericiye Aktarıldı" else "")
            conn.execute(
                """UPDATE cod_mutabakat SET durum=?, tahsil_yontemi=?, urun_bedeli=?, kurye_tahsil_zamani=?,
                   sube_teslim_zamani=?, gonderici_aktarim_zamani=?, referans_not=?, guncelleme_zamani=? WHERE id=?""",
                (new_stage, method, amt, k_ts, s_ts, g_ts, ref_note.strip() or row["referans_not"], now, cod_id),
            )
            conn.execute("UPDATE kargolar SET kapida_urun_bedeli=? WHERE id=?", (amt, row["kargo_id"]))
        self.db.log_audit(
            actor, "Kapıda Ödeme Mutabakatı",
            f"{row['takip_no']} | {row['durum']} -> {new_stage} | {format_tl(amt)} ({method}) {ref_note.strip()}".strip(),
            tracking_no=row["takip_no"],
        )

    # =========================================================================
    # 4. HASAR, İADE VE TAZMİNAT YÖNETİMİ
    # =========================================================================
    def get_undelivered_shipments(self) -> List[Dict[str, Any]]:
        with self.db._connect() as conn:
            rows = [dict(r) for r in conn.execute("SELECT * FROM kargolar WHERE durum='Teslim Edilemedi' ORDER BY guncelleme_zamani DESC")]
            for r in rows:
                ret = conn.execute("SELECT takip_no FROM kargolar WHERE iade_kaynak_takip_no=?", (r["takip_no"],)).fetchone()
                r["iade_takip_no"] = ret["takip_no"] if ret else ""
            return rows

    def schedule_second_delivery(
        self, actor: Dict[str, Any], kargo_id: int, new_eta_iso: str, plate: str, courier: str, note: str = ""
    ) -> None:
        if actor.get("rol") not in (ROLE_ADMIN, ROLE_STAFF):
            raise PermissionError("2. dağıtım planlama için Yönetici veya Şube Personeli yetkisi gereklidir.")
        sh = self.db.get_shipment_by_id(kargo_id)
        if not sh:
            raise ValueError("Kargo bulunamadı.")
        p_clean = plate.strip().upper() or sh["arac_plaka"]
        c_clean = courier.strip() or sh["kurye_adi"]
        self.db.validate_vehicle_assignment(p_clean, float(sh["agirlik"]), float(sh["desi"]), "Dağıtıma Çıktı", exclude_kargo_id=kargo_id)
        now = now_iso()
        desc = f"2. Dağıtım Planlandı: Yeni hedef {format_dt_tr(new_eta_iso)} | Kurye: {c_clean} ({p_clean}). {note.strip()}".strip()
        with self.db._connect() as conn:
            conn.execute(
                """UPDATE kargolar SET durum='Dağıtıma Çıktı', arac_plaka=?, kurye_adi=?, tahmini_teslimat=?,
                   teslim_edilememe_nedeni='', guncelleme_zamani=? WHERE id=?""",
                (p_clean, c_clean, new_eta_iso, now, kargo_id),
            )
            self.db._sync_stops(conn, kargo_id, "Dağıtıma Çıktı", sh["alici_il"], sh["mevcut_sube"], p_clean, c_clean, now)
            conn.execute(
                """INSERT INTO hareket_gecmisi (kargo_id, takip_no, zaman, durum, il, sube, arac_plaka, kurye_adi, kalkis_saati, varis_saati, aciklama)
                   VALUES (?, ?, ?, 'Dağıtıma Çıktı', ?, ?, ?, ?, ?, '', ?)""",
                (kargo_id, sh["takip_no"], now, sh["mevcut_il"], sh["mevcut_sube"], p_clean, c_clean, now, desc),
            )
        self.db.create_customer_notifications(actor, kargo_id, "Dağıtıma Çıktı", desc)
        self.db.log_audit(actor, "İkinci Dağıtım Planlandı", desc, tracking_no=sh["takip_no"])

    def create_return_shipment(self, actor: Dict[str, Any], kargo_id: int, note: str = "") -> str:
        """Teslim edilemeyen kargo için tek tıkla ters istikamette göndericiye iade kargosu oluşturur."""
        if actor.get("rol") not in (ROLE_ADMIN, ROLE_STAFF):
            raise PermissionError("İade kargosu oluşturma için Yönetici veya Şube Personeli yetkisi gereklidir.")
        orig = self.db.get_shipment_by_id(kargo_id)
        if not orig:
            raise ValueError("Kaynak kargo bulunamadı.")
        with self.db._connect() as conn:
            existing = conn.execute("SELECT takip_no FROM kargolar WHERE iade_kaynak_takip_no=?", (orig["takip_no"],)).fetchone()
            if existing:
                raise ValueError(f"Bu gönderi için zaten '{existing['takip_no']}' numaralı iade kargosu oluşturulmuştur.")

        yr = datetime.now().year
        ret_tn = f"IAD-{yr}-{random.randint(100000, 999999)}"
        dep_iso = dt_to_iso(datetime.now() + timedelta(hours=2))
        eta_iso = estimate_eta_iso(dep_iso, orig["alici_il"], orig["gonderici_il"])
        fee = calculate_fee(orig["alici_il"], orig["gonderici_il"], float(orig["agirlik"]), float(orig["desi"]), "Gönderici Ödemeli", tariffs=self.db.get_settings())
        avail_v = next((v for v in self.db.get_all_vehicles() if v["durum"] != "Bakımda" and v["max_agirlik_kg"] >= float(orig["agirlik"])), None)
        plate = avail_v["plaka"] if avail_v else orig["arac_plaka"]
        courier = (avail_v["varsayilan_kurye"] if avail_v and avail_v["varsayilan_kurye"] else orig["kurye_adi"])
        stops = build_route_stops(orig["alici_il"], orig["alici_ilce"], orig["gonderici_il"], orig["gonderici_ilce"], dep_iso, eta_iso, plate, courier)
        ret_note = f"Kaynak {orig['takip_no']} teslim edilemediği için iade edildi. {note.strip()}".strip()
        data = {
            "takip_no": ret_tn,
            "gonderici_ad": orig["alici_ad"], "gonderici_tel": orig["alici_tel"], "gonderici_il": orig["alici_il"],
            "gonderici_ilce": orig["alici_ilce"], "gonderici_adres": orig["alici_adres"],
            "alici_ad": orig["gonderici_ad"], "alici_tel": orig["gonderici_tel"], "alici_il": orig["gonderici_il"],
            "alici_ilce": orig["gonderici_ilce"], "alici_adres": orig["gonderici_adres"],
            "agirlik": orig["agirlik"], "desi": orig["desi"], "mesafe_km": fee["mesafe_km"],
            "ozel_etiketler": "İade Gönderisi", "ozel_not": ret_note, "odeme_turu": "Gönderici Ödemeli",
            "ucret": fee["toplam"], "durum": "Kabul Edildi", "mevcut_il": orig["alici_il"],
            "mevcut_sube": stops[0]["sube_adi"], "arac_plaka": plate, "kurye_adi": courier,
            "kalkis_zamani": dep_iso, "tahmini_teslimat": eta_iso,
            "kurumsal_musteri_id": orig.get("kurumsal_musteri_id"), "iade_kaynak_takip_no": orig["takip_no"],
        }
        self.db.create_shipment(actor, data, stops, f"İade kargosu oluşturuldu (Kaynak: {orig['takip_no']}).")
        with self.db._connect() as conn:
            conn.execute(
                """INSERT INTO hareket_gecmisi (kargo_id, takip_no, zaman, durum, il, sube, arac_plaka, kurye_adi, kalkis_saati, varis_saati, aciklama)
                   VALUES (?, ?, ?, 'Teslim Edilemedi', ?, ?, ?, ?, '', '', ?)""",
                (kargo_id, orig["takip_no"], now_iso(), orig["mevcut_il"], orig["mevcut_sube"], plate, courier,
                 f"Göndericiye iade süreci başlatıldı. Yeni İade Takip No: {ret_tn}"),
            )
        self.db.log_audit(actor, "İade Kargosu Oluşturuldu", f"Kaynak: {orig['takip_no']} -> Yeni İade: {ret_tn} ({orig['alici_il']} -> {orig['gonderici_il']})", tracking_no=ret_tn)
        return ret_tn

    def get_all_claims(self, status_filter: str = "Tümü", query: str = "") -> List[Dict[str, Any]]:
        with self.db._connect() as conn:
            rows = [dict(r) for r in conn.execute(
                """SELECT h.*, k.gonderici_ad, k.alici_ad, k.gonderici_il, k.alici_il, k.durum AS kargo_durumu
                   FROM hasar_tazminat h JOIN kargolar k ON k.id=h.kargo_id ORDER BY h.guncelleme_zamani DESC, h.id DESC"""
            )]
        q = tr_lower(query.strip())
        return [
            r for r in rows
            if (status_filter == "Tümü" or r["durum"] == status_filter)
            and (not q or q in tr_lower(f"{r['talep_no']} {r['takip_no']} {r['talep_turu']} {r['gonderici_ad']} {r['alici_ad']} {r['aciklama']}"))
        ]

    def _store_claim_photo(self, talep_no: str, source_path: str) -> str:
        if not source_path or not os.path.exists(source_path):
            return ""
        os.makedirs(self.photos_dir, exist_ok=True)
        ext = os.path.splitext(source_path)[1].lower() or ".png"
        dest = os.path.join(self.photos_dir, f"{talep_no}_{int(datetime.now().timestamp())}{ext}")
        shutil.copy2(source_path, dest)
        return dest

    def create_damage_claim(
        self, actor: Dict[str, Any], kargo_id: int, talep_turu: str, talep_tutari: float,
        aciklama: str, source_photo_path: str = "",
    ) -> str:
        if actor.get("rol") not in (ROLE_ADMIN, ROLE_STAFF):
            raise PermissionError("Hasar/tazminat talebi açma yetkiniz bulunmamaktadır.")
        sh = self.db.get_shipment_by_id(kargo_id)
        if not sh:
            raise ValueError("Seçilen kargo bulunamadı.")
        if talep_turu not in CLAIM_TYPES:
            raise ValueError("Geçerli talep türü seçiniz.")
        if not aciklama.strip():
            raise ValueError("Hasar/kayıp açıklaması boş bırakılamaz.")
        talep_no = f"TZ-{datetime.now().year}-{random.randint(1000, 9999)}"
        stored_photo = self._store_claim_photo(talep_no, source_photo_path)
        now = now_iso()
        with self.db._connect() as conn:
            conn.execute(
                """INSERT INTO hasar_tazminat (talep_no, kargo_id, takip_no, talep_turu, durum, talep_tutari, onaylanan_tutar,
                   foto_yolu, aciklama, karar_notu, olusturan_kullanici, olusturma_zamani, guncelleme_zamani)
                   VALUES (?, ?, ?, ?, 'İnceleniyor', ?, 0, ?, ?, '', ?, ?, ?)""",
                (talep_no, kargo_id, sh["takip_no"], talep_turu, round(max(0.0, talep_tutari), 2),
                 stored_photo, aciklama.strip(), actor["kullanici_adi"], now, now),
            )
        self.db.log_audit(actor, "Hasar / Tazminat İşlemi", f"Yeni talep: {talep_no} ({talep_turu}, Talep: {format_tl(talep_tutari)})", tracking_no=sh["takip_no"])
        return talep_no

    def update_damage_claim(
        self, actor: Dict[str, Any], claim_id: int, new_status: str, approved_amount: float,
        decision_note: str, new_photo_path: str = "",
    ) -> None:
        if new_status not in CLAIM_STATUSES:
            raise ValueError("Geçersiz tazminat durumu.")
        if new_status in ("Onaylandı", "Reddedildi") and actor.get("rol") != ROLE_ADMIN:
            raise PermissionError("Tazminat talebini 'Onaylandı' veya 'Reddedildi' olarak sonuçlandırma yetkisi yalnızca Yöneticiye aittir.")
        with self.db._connect() as conn:
            row = conn.execute("SELECT * FROM hasar_tazminat WHERE id=?", (claim_id,)).fetchone()
            if not row:
                raise ValueError("Tazminat kaydı bulunamadı.")
            photo = self._store_claim_photo(row["talep_no"], new_photo_path) if new_photo_path else row["foto_yolu"]
            appr = round(max(0.0, approved_amount), 2) if new_status == "Onaylandı" else (0.0 if new_status == "Reddedildi" else float(row["onaylanan_tutar"]))
            conn.execute(
                "UPDATE hasar_tazminat SET durum=?, onaylanan_tutar=?, karar_notu=?, foto_yolu=?, guncelleme_zamani=? WHERE id=?",
                (new_status, appr, decision_note.strip(), photo, now_iso(), claim_id),
            )
        self.db.log_audit(
            actor, "Hasar / Tazminat İşlemi",
            f"Talep {row['talep_no']} -> {new_status} | Onaylanan: {format_tl(appr)} {decision_note.strip()}".strip(),
            tracking_no=row["takip_no"],
        )
