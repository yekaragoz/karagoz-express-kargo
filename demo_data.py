#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
demo_data.py - Karagöz Express Sunum ve Test İçin 60 Günlük Zengin Demo Verisi
(Dijital İmza PNG, Teslimat Fotoğrafı, SLA Performans, Kurumsal Cari, Sefer/Manifesto,
COD Mutabakat ve Hasar/Tazminat Dahil) ve Veritabanı Sıfırlama Modülü.
"""

import os
import random
from datetime import datetime, timedelta
from typing import Any, Dict, List, Tuple

from database import (
    DEFAULT_REGIONAL_HUBS,
    ROLE_ADMIN,
    ROLE_COURIER,
    ROLE_STAFF,
    SECURITY_QUESTIONS,
    DatabaseManager,
    build_route_stops,
    calculate_fee,
    dt_to_iso,
    hash_password,
)
from enterprise import EnterpriseManager, create_sample_claim_photo
from reports import create_sample_delivery_photo_png, create_sample_signature_png

ALL_TABLES_DELETE_ORDER = (
    "kpi_hedefleri", "cop_kutusu", "hasar_tazminat", "cod_mutabakat", "cari_hareketler", "kurumsal_musteriler",
    "sefer_kargolari", "seferler", "musteri_bildirimleri", "hareket_gecmisi",
    "kargo_duraklari", "kargolar", "araclar", "subeler", "denetim_kayitlari", "kullanicilar",
)


def reset_database(db: DatabaseManager, actor: Dict[str, Any]) -> None:
    if actor.get("rol") != ROLE_ADMIN:
        raise PermissionError("Veritabanı sıfırlama işlemi yalnızca Yönetici yetkisiyle yapılabilir.")
    with db._connect() as conn:
        for tbl in ALL_TABLES_DELETE_ORDER:
            conn.execute(f"DELETE FROM {tbl}")
    db.seed_initial_data()
    db.log_audit(actor, "Veritabanı Sıfırlandı", "Tüm kayıtlar temizlendi ve Karagöz Express başlangıç verileri yeniden oluşturuldu.")


def load_rich_demo_data(db: DatabaseManager, actor: Dict[str, Any]) -> Dict[str, int]:
    if actor.get("rol") != ROLE_ADMIN:
        raise PermissionError("Demo verisi yükleme işlemi yalnızca Yönetici yetkisiyle yapılabilir.")

    with db._connect() as conn:
        for tbl in ALL_TABLES_DELETE_ORDER:
            conn.execute(f"DELETE FROM {tbl}")

    now = datetime.now().replace(second=0, microsecond=0)
    ts, yr = dt_to_iso(now), now.year
    deliv_dir = db.get_deliveries_dir()

    with db._connect() as conn:
        # 1. Kullanıcılar (Yönetici: Yusuf Efe Karagöz — Tuzlanmış PBKDF2 + E-posta + Güvenlik Sorusu)
        q_city = SECURITY_QUESTIONS[1]
        conn.executemany(
            """INSERT INTO kullanicilar
               (kullanici_adi, sifre_hash, ad_soyad, rol, bagli_sube, eposta, telefon, sehir, guvenlik_sorusu, guvenlik_cevabi_hash, aktif, olusturma_zamani)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)""",
            [
                ("admin", hash_password("1234"), "Yusuf Efe Karagöz", ROLE_ADMIN, "Genel Merkez", "admin@karagozexpress.com.tr", "0532 100 00 01", "İstanbul", q_city, hash_password("istanbul"), ts),
                ("personel", hash_password("1234"), "Zeynep Aktaş", ROLE_STAFF, "İstanbul Kadıköy Şubesi", "zeynep@karagozexpress.com.tr", "0532 100 00 02", "İstanbul", q_city, hash_password("istanbul"), ts),
                ("personel2", hash_password("1234"), "Elif Demirci", ROLE_STAFF, "Ankara Çankaya Şubesi", "elif@karagozexpress.com.tr", "0532 100 00 03", "Ankara", q_city, hash_password("ankara"), ts),
                ("kurye", hash_password("1234"), "Mehmet Kaya", ROLE_COURIER, "Ankara Çankaya Şubesi", "mehmet@karagozexpress.com.tr", "0532 100 00 04", "Ankara", q_city, hash_password("ankara"), ts),
                ("kurye2", hash_password("1234"), "Caner Arslan", ROLE_COURIER, "Diyarbakır Kayapınar Şubesi", "caner@karagozexpress.com.tr", "0532 100 00 05", "Diyarbakır", q_city, hash_password("diyarbakır"), ts),
                ("kurye3", hash_password("1234"), "Hakan Çelik", ROLE_COURIER, "İzmir Bornova Şubesi", "hakan@karagozexpress.com.tr", "0532 100 00 06", "İzmir", q_city, hash_password("izmir"), ts),
                ("kurye4", hash_password("1234"), "Serkan Aydın", ROLE_COURIER, "İstanbul Kadıköy Şubesi", "serkan@karagozexpress.com.tr", "0532 100 00 07", "İstanbul", q_city, hash_password("istanbul"), ts),
            ],
        )

        # 2. 7 Coğrafi Bölgeden 30 Şube ve Aktarma Merkezi (81 İl Ağı)
        branches = DEFAULT_REGIONAL_HUBS + [
            ("İstanbul Kadıköy Şubesi", "Şube", "İstanbul", "Kadıköy", "Osmanağa Mah. Söğütlüçeşme Cad. No:74", "0216 449 12 34", "09:30, 14:30, 18:30"),
            ("İstanbul Beşiktaş Şubesi", "Şube", "İstanbul", "Beşiktaş", "Barbaros Bulvarı No:58", "0212 261 44 10", "09:00, 14:00, 18:30"),
            ("Ankara Çankaya Şubesi", "Şube", "Ankara", "Çankaya", "Kızılay Mah. Mithatpaşa Cad. No:38", "0312 431 22 10", "09:00, 14:00, 18:00"),
            ("İzmir Bornova Şubesi", "Şube", "İzmir", "Bornova", "Kazımdirik Mah. Mustafa Kemal Cad. No:52", "0232 343 55 18", "09:30, 15:00, 18:30"),
            ("Bursa Nilüfer Şubesi", "Şube", "Bursa", "Nilüfer", "İhsaniye Mah. FSM Bulvarı No:29", "0224 249 77 40", "09:00, 14:30, 18:00"),
            ("Antalya Muratpaşa Şubesi", "Şube", "Antalya", "Muratpaşa", "Fener Mah. Tekelioğlu Cad. No:63", "0242 324 88 90", "09:30, 15:00, 18:30"),
            ("Konya Selçuklu Şubesi", "Şube", "Konya", "Selçuklu", "Feritpaşa Mah. Nalçacı Cad. No:41", "0332 236 71 20", "09:00, 14:30, 18:00"),
            ("Trabzon Ortahisar Şubesi", "Şube", "Trabzon", "Ortahisar", "Uzun Sokak No:92", "0462 321 66 40", "09:00, 15:00, 18:00"),
            ("Diyarbakır Kayapınar Şubesi", "Şube", "Diyarbakır", "Kayapınar", "Fırat Mah. Mahabad Bulvarı No:18", "0412 251 44 60", "09:00, 14:00, 17:30"),
            ("Erzurum Yakutiye Şubesi", "Şube", "Erzurum", "Yakutiye", "Cumhuriyet Cad. No:77", "0442 233 19 80", "09:00, 14:30, 17:30"),
            ("Edirne Merkez Şubesi", "Şube", "Edirne", "Merkez", "Talatpaşa Cad. No:44", "0284 212 34 56", "09:00, 15:00, 18:00"),
            ("Denizli Pamukkale Şubesi", "Şube", "Denizli", "Pamukkale", "İstiklal Cad. No:68", "0258 265 40 12", "09:30, 14:30, 18:00"),
            ("Hatay Antakya Şubesi", "Şube", "Hatay", "Antakya", "Atatürk Cad. No:105", "0326 214 55 30", "09:00, 14:00, 17:30"),
            ("Rize Merkez Şubesi", "Şube", "Rize", "Merkez", "Cumhuriyet Cad. No:82", "0464 213 28 90", "09:00, 14:30, 17:30"),
            ("Nevşehir Kapadokya Şubesi", "Şube", "Nevşehir", "Merkez", "Lale Cad. No:19", "0384 213 61 44", "09:00, 14:30, 18:00"),
            ("Van İpekyolu Şubesi", "Şube", "Van", "İpekyolu", "Kazım Karabekir Cad. No:130", "0432 216 49 70", "09:00, 14:00, 17:30"),
            ("Mardin Artuklu Şubesi", "Şube", "Mardin", "Artuklu", "Vali Ozan Cad. No:52", "0482 212 73 18", "09:00, 14:00, 17:30"),
            ("Düzce Merkez Şubesi", "Şube", "Düzce", "Merkez", "İstanbul Cad. No:26", "0380 514 82 60", "09:30, 15:00, 18:30"),
        ]
        conn.executemany("INSERT INTO subeler (sube_adi, tip, il, ilce, adres, telefon, cikis_saatleri, aktif, olusturma_zamani) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)", [(*b, ts) for b in branches])

        # 3. 15 Filo Aracı
        fleet = [
            ("06 KRG 418", "Panelvan", 1200.0, 1500.0, "Ankara Çankaya Şubesi", "Seferde", "Mehmet Kaya", "Ankara şehir içi dağıtım"),
            ("34 KRG 104", "Panelvan", 1400.0, 1800.0, "İstanbul Kadıköy Şubesi", "Seferde", "Serkan Aydın", "Marmara hızlı dağıtım"),
            ("35 LOJ 802", "Frigorifik (Soğuk Zincir)", 4500.0, 5000.0, "İzmir Ege Aktarma Merkezi", "Seferde", "Hakan Çelik", "+2/+8°C soğutuculu hat aracı"),
            ("16 TRK 554", "Kamyonet", 3500.0, 4200.0, "Bursa Güney Marmara Aktarma Merkezi", "Seferde", "Murat Yılmaz", "Güney Marmara-Akdeniz hattı"),
            ("27 KRG 609", "Tır / Çekici", 18000.0, 22000.0, "Gaziantep Güneydoğu Aktarma Merkezi", "Seferde", "Volkan Koç", "Güneydoğu-Ege uzun yol"),
            ("01 EXP 912", "Tır / Çekici", 16000.0, 20000.0, "Adana Çukurova Aktarma Merkezi", "Seferde", "Kemal Doğan", "Çukurova-Doğu Anadolu"),
            ("55 EXP 219", "Kamyonet", 3200.0, 3800.0, "Samsun Karadeniz Aktarma Merkezi", "Müsait", "Emre Şahin", "Karadeniz-İç Anadolu"),
            ("21 KRG 508", "Panelvan", 1100.0, 1400.0, "Diyarbakır Kayapınar Şubesi", "Seferde", "Caner Arslan", "Diyarbakır dağıtım"),
            ("41 KRG 220", "Kamyonet", 2800.0, 3400.0, "İstanbul Marmara Aktarma Merkezi", "Müsait", "Serkan Aydın", "Kocaeli-Ege ekspres"),
            ("38 LOJ 445", "Kamyonet", 100.0, 120.0, "Kayseri Orta Anadolu Aktarma Merkezi", "Seferde", "Burak Öztürk", "Yüksek doluluk uyarı testi aracı"),
            ("07 KRG 336", "Panelvan", 1300.0, 1600.0, "Antalya Muratpaşa Şubesi", "Müsait", "Onur Yıldız", "Akdeniz kıyı dağıtımı"),
            ("61 TRK 773", "Kamyonet", 3000.0, 3500.0, "Trabzon Doğu Karadeniz Aktarma Merkezi", "Seferde", "Selim Aksoy", "Doğu Karadeniz hattı"),
            ("34 MOT 112", "Motosiklet", 25.0, 30.0, "İstanbul Kadıköy Şubesi", "Müsait", "Mehmet Kaya", "Hızlı evrak (Düşük kapasite testi)"),
            ("34 BKM 901", "Panelvan", 1200.0, 1500.0, "İstanbul Kadıköy Şubesi", "Bakımda", "", "Fren ve şanzıman periyodik bakımda"),
            ("06 BKM 404", "Kamyonet", 3000.0, 3600.0, "Ankara İç Anadolu Aktarma Merkezi", "Bakımda", "", "Ağır bakım ve muayene sürecinde"),
        ]
        conn.executemany("INSERT INTO araclar (plaka, arac_tipi, max_agirlik_kg, max_desi, bagli_sube, durum, varsayilan_kurye, notlar, olusturma_zamani) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [(*f, ts) for f in fleet])
        # Takvim ve hatırlatma testleri için araç muayene, sigorta ve bakım tarihlerini doldur
        for idx_v, (plk, *_) in enumerate(fleet):
            m_d = (now + timedelta(days=4 if idx_v == 0 else (9 if idx_v == 3 else 18 + idx_v * 6))).strftime("%Y-%m-%d")
            s_d = (now + timedelta(days=7 if idx_v == 1 else (25 + idx_v * 8))).strftime("%Y-%m-%d")
            b_d = (now + timedelta(days=2 if idx_v == 2 else (14 + idx_v * 5))).strftime("%Y-%m-%d")
            conn.execute("UPDATE araclar SET muayene_tarihi=?, sigorta_bitis=?, sonraki_bakim_tarihi=? WHERE plaka=?", (m_d, s_d, b_d, plk))
        # Aylık Şube & Kurye KPI hedefleri
        conn.executemany(
            "INSERT OR IGNORE INTO kpi_hedefleri (hedef_tipi, hedef_adi, sla_hedef_yuzde, aylik_ciro_hedef, hareketsiz_esik_saat, guncelleme_zamani) VALUES (?, ?, ?, ?, ?, ?)",
            [
                ("Şube", "İstanbul Kadıköy Şubesi", 90.0, 6500.0, 24, ts),
                ("Şube", "Ankara Çankaya Şubesi", 92.0, 5800.0, 24, ts),
                ("Şube", "İzmir Bornova Şubesi", 88.0, 4800.0, 24, ts),
                ("Şube", "Diyarbakır Kayapınar Şubesi", 85.0, 3800.0, 24, ts),
                ("Kurye", "Mehmet Kaya", 90.0, 4200.0, 24, ts),
                ("Kurye", "Serkan Aydın", 88.0, 3600.0, 24, ts),
                ("Kurye", "Hakan Çelik", 90.0, 3500.0, 24, ts),
            ],
        )

        # 4. Kurumsal E-Ticaret Müşterileri
        corp_rows = [
            ("TeknoMart Elektronik A.Ş.", "8120456910", "Cem Kaya", "0216 445 12 80", "lojistik@teknomart.com.tr", "İstanbul", "Kadıköy", "Caferağa Mah. Moda Cad. No:48/3", 15.0, 150000.0, "Aylık yüksek hacimli elektronik sevkiyatı"),
            ("ModaLife Tekstil A.Ş.", "6140982311", "Seda Yılmaz", "0212 518 22 44", "sevkiyat@modalife.com.tr", "İstanbul", "Beşiktaş", "Barbaros Bulvarı No:95", 20.0, 200000.0, "E-ticaret tekstil & kapıda ödeme anlaşması"),
            ("Ege Biyoteknoloji Lab.", "3250741892", "Dr. Kerem Aksoy", "0232 388 41 19", "operasyon@egebiyo.com.tr", "İzmir", "Bornova", "Kazımdirik Mah. Sanayi Cad. No:14", 12.0, 120000.0, "Soğuk zincir laboratuvar gönderileri"),
            ("Uludağ Otomotiv Yedek Parça", "7410852963", "Hakan Öztürk", "0224 452 33 90", "depo@uludagoto.com.tr", "Bursa", "Nilüfer", "OSB 4. Cad. No:21", 18.0, 180000.0, "B2B bayi yedek parça lojistiği"),
        ]
        corp_map: Dict[str, Tuple[int, float]] = {}
        for row in corp_rows:
            cur = conn.execute("INSERT INTO kurumsal_musteriler (firma_adi, vergi_no, yetkili_ad, telefon, eposta, il, ilce, adres, indirim_orani, kredi_limiti, notlar, aktif, olusturma_zamani) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?)", (*row, ts))
            corp_map[row[0]] = (cur.lastrowid, row[8])

    cfg, rng = db.get_settings(), random.Random(42)

    # 5. Son 60 Günde Teslim Edilmiş 22 Gerçekçi Gönderi (İlk 10'u SON 7 GÜNDE + Dijital İmzalı!)
    hist_routes = [
        ("İstanbul", "Kadıköy", "Ankara", "Çankaya", "06 KRG 418", "Mehmet Kaya", 1),
        ("İzmir", "Bornova", "Ankara", "Çankaya", "06 KRG 418", "Mehmet Kaya", 2),
        ("Bursa", "Nilüfer", "Ankara", "Çankaya", "06 KRG 418", "Mehmet Kaya", 3),
        ("Adana", "Seyhan", "Ankara", "Çankaya", "06 KRG 418", "Mehmet Kaya", 4),
        ("Samsun", "İlkadım", "Ankara", "Çankaya", "06 KRG 418", "Mehmet Kaya", 5),
        ("İzmir", "Bornova", "İstanbul", "Beşiktaş", "34 KRG 104", "Serkan Aydın", 1),
        ("Ankara", "Çankaya", "İstanbul", "Kadıköy", "34 KRG 104", "Serkan Aydın", 3),
        ("Konya", "Selçuklu", "İstanbul", "Kadıköy", "34 KRG 104", "Serkan Aydın", 5),
        ("Antalya", "Muratpaşa", "İzmir", "Bornova", "35 LOJ 802", "Hakan Çelik", 2),
        ("Bursa", "Nilüfer", "İzmir", "Bornova", "35 LOJ 802", "Hakan Çelik", 4),
        ("Ankara", "Çankaya", "Antalya", "Muratpaşa", "07 KRG 336", "Onur Yıldız", 12),
        ("Bursa", "Nilüfer", "Konya", "Selçuklu", "16 TRK 554", "Emre Şahin", 16),
        ("Gaziantep", "Şahinbey", "Ankara", "Çankaya", "27 KRG 609", "Mehmet Kaya", 21),
        ("Trabzon", "Ortahisar", "Ankara", "Çankaya", "61 TRK 773", "Mehmet Kaya", 25),
        ("Kayseri", "Melikgazi", "Bursa", "Nilüfer", "38 LOJ 445", "Murat Yılmaz", 29),
        ("Diyarbakır", "Kayapınar", "İstanbul", "Kadıköy", "21 KRG 508", "Caner Arslan", 34),
        ("Erzurum", "Yakutiye", "İzmir", "Bornova", "01 EXP 912", "Hakan Çelik", 38),
        ("Kocaeli", "Gebze", "Antalya", "Muratpaşa", "41 KRG 220", "Onur Yıldız", 42),
        ("Eskişehir", "Tepebaşı", "Diyarbakır", "Kayapınar", "21 KRG 508", "Caner Arslan", 46),
        ("Mersin", "Yenişehir", "Samsun", "İlkadım", "01 EXP 912", "Emre Şahin", 50),
        ("Malatya", "Battalgazi", "İstanbul", "Kadıköy", "27 KRG 609", "Serkan Aydın", 54),
        ("Şanlıurfa", "Haliliye", "İzmir", "Bornova", "27 KRG 609", "Hakan Çelik", 57),
        ("Edirne", "Merkez", "Van", "İpekyolu", "34 KRG 104", "Serkan Aydın", 14),
        ("Rize", "Merkez", "Muğla", "Bodrum", "61 TRK 773", "Hakan Çelik", 19),
        ("Hatay", "Antakya", "Sinop", "Merkez", "01 EXP 912", "Emre Şahin", 27),
        ("Nevşehir", "Merkez", "Kars", "Merkez", "38 LOJ 445", "Kemal Doğan", 35),
    ]
    senders = ["TeknoMart Elektronik A.Ş.", "ModaLife Tekstil A.Ş.", "Ege Biyoteknoloji Lab.", "Uludağ Otomotiv Yedek Parça", "Başkent Savunma", "Çukurova Gıda", "Palandöken Yapı", "Akdeniz Otomotiv"]
    receivers = ["Dr. Aylin Yılmaz", "Kaan Demir", "Merve Şahin", "Burak Kaya", "Deniz Arslan", "Selin Koç", "Emrah Yıldız", "Gamze Çelik"]

    total_created, sig_count = 0, 0
    hist_cod_ids: List[int] = []
    for idx, (o_il, o_ilce, d_il, d_ilce, plate, courier, days_ago) in enumerate(hist_routes):
        deliv_dt = now - timedelta(days=days_ago, hours=rng.randint(1, 5))
        transit_h = rng.randint(16, 48)
        dep_dt, cr_dt = deliv_dt - timedelta(hours=transit_h), deliv_dt - timedelta(hours=transit_h + 2)
        was_late = idx in (6, 11, 15, 19)  # Gerçekçi SLA dağılımı (~%82 genel SLA)
        eta_dt = deliv_dt - timedelta(hours=rng.randint(2, 6)) if was_late else deliv_dt + timedelta(hours=rng.randint(2, 8))
        kg = round(rng.uniform(2.0, 24.0), 1)
        desi = round(kg * rng.uniform(1.0, 1.3), 1)
        pay = ["Gönderici Ödemeli", "Alıcı Ödemeli", "Kapıda Ödeme"][idx % 3]
        tags = ["", "Kırılabilir", "Ekspres / Acil", "Soğuk Zincir"][idx % 4]
        snd_name = senders[idx % len(senders)]
        cid, disc = corp_map.get(snd_name, (None, 0.0))
        fee = calculate_fee(o_il, d_il, kg, desi, pay, "Kırılabilir" in tags, "Soğuk Zincir" in tags, "Ekspres" in tags, False, cfg, discount_pct=disc)
        cod_val = round(rng.uniform(1100.0, 4600.0), 2) if pay == "Kapıda Ödeme" else 0.0
        stops = build_route_stops(o_il, o_ilce, d_il, d_ilce, dt_to_iso(dep_dt), dt_to_iso(eta_dt), plate, courier)
        for s_i, st in enumerate(stops):
            st["durak_durumu"] = "Tamamlandı"
            st["gerceklesen_zaman"] = dt_to_iso(dep_dt + timedelta(hours=int(transit_h * (s_i / max(1, len(stops) - 1)))))
            st["arac_plaka"], st["kurye_adi"] = plate, courier

        tn, pin, rec_name = f"KRG-{yr}-{200100 + idx * 17}", str(1100 + idx * 137)[-4:], receivers[idx % len(receivers)]
        sig_path, photo_path = "", ""
        if idx < 12:
            sig_path = create_sample_signature_png(os.path.join(deliv_dir, f"imza_{tn}.png"), rec_name)
            sig_count += 1
        if idx < 4:
            photo_path = create_sample_delivery_photo_png(os.path.join(deliv_dir, f"foto_{tn}.png"), tn, rec_name)

        events: List[Tuple] = [
            (dt_to_iso(cr_dt), "Kabul Edildi", o_il, stops[0]["sube_adi"], plate, courier, dt_to_iso(dep_dt), "", "Gönderi çıkış şubesinde kabul edildi."),
            (dt_to_iso(dep_dt), "Çıkış Şubesinden Yola Çıktı", o_il, stops[0]["sube_adi"], plate, courier, dt_to_iso(dep_dt), "", f"Hat aracı ({plate}) ile sevk edildi."),
            (stops[-1]["gerceklesen_zaman"], "Varış Şubesinde", d_il, stops[-1]["sube_adi"], plate, courier, dt_to_iso(dep_dt), dt_to_iso(deliv_dt - timedelta(hours=3)), "Varış şubesine ulaştı."),
            (dt_to_iso(deliv_dt - timedelta(hours=2)), "Dağıtıma Çıktı", d_il, stops[-1]["sube_adi"], plate, courier, dt_to_iso(deliv_dt - timedelta(hours=2)), "", f"Kurye {courier} dağıtıma çıkardı."),
            (dt_to_iso(deliv_dt), "Teslim Edildi", d_il, stops[-1]["sube_adi"], plate, courier, dt_to_iso(deliv_dt - timedelta(hours=2)), dt_to_iso(deliv_dt), f"Alıcı ({rec_name}) tarafından PIN ({pin}) ve dijital imza ile teslim alındı."),
        ]
        k_id = db._insert_full_record(
            {"takip_no": tn, "gonderici_ad": snd_name, "gonderici_tel": "0216 444 10 20", "gonderici_il": o_il, "gonderici_ilce": o_ilce, "gonderici_adres": f"{o_ilce} Sanayi Cad. No:{10 + idx}",
             "alici_ad": rec_name, "alici_tel": f"0532 500 {10 + idx:02d} {20 + idx:02d}", "alici_il": d_il, "alici_ilce": d_ilce, "alici_adres": f"{d_ilce} Atatürk Bulvarı No:{30 + idx}",
             "agirlik": kg, "desi": desi, "mesafe_km": fee["mesafe_km"], "ozel_etiketler": tags, "ozel_not": "60 günlük arşiv SLA gönderisi.",
             "odeme_turu": pay, "ucret": fee["toplam"], "durum": "Teslim Edildi", "mevcut_il": d_il, "mevcut_sube": stops[-1]["sube_adi"],
             "arac_plaka": plate, "kurye_adi": courier, "kalkis_zamani": dt_to_iso(dep_dt), "varis_zamani": dt_to_iso(deliv_dt),
             "tahmini_teslimat": dt_to_iso(eta_dt), "teslim_zamani": dt_to_iso(deliv_dt), "teslim_kodu": pin,
             "teslim_alan_ad": rec_name, "teslim_edilememe_nedeni": "", "olusturma_zamani": dt_to_iso(cr_dt), "guncelleme_zamani": dt_to_iso(deliv_dt),
             "kurumsal_musteri_id": cid, "indirim_orani": disc, "kapida_urun_bedeli": cod_val, "imza_yolu": sig_path, "teslim_foto_yolu": photo_path},
            stops, events,
        )
        if cid:
            with db._connect() as conn:
                conn.execute("INSERT INTO cari_hareketler (musteri_id, zaman, islem_turu, takip_no, odeme_yontemi, tutar, aciklama, kullanici_adi) VALUES (?, ?, 'Borç (Kargo)', ?, 'Cari Hesap', ?, ?, ?)",
                             (cid, dt_to_iso(cr_dt), tn, fee["toplam"], f"{o_il} -> {d_il} kurumsal gönderi (%{disc:.0f} indirim)", actor["kullanici_adi"]))
        if pay == "Kapıda Ödeme":
            hist_cod_ids.append(k_id)
        if idx < 4:
            db.create_customer_notifications(actor, k_id, "Teslim Edildi")
        total_created += 1

    # 6. Aktif Sunum Kargoları (Kurye Akıllı Dağıtım Sırası + Ankara Çıkışlı Gecikmiş + Soğuk Zincir + Yüksek Risk + İade)
    active_samples = [
        # Mehmet Kaya (Ankara) zimmetli 5 dağıtım paketi -> Akıllı Dağıtım Sırası için harika çeşitlilik!
        (f"KRG-{yr}-300101", ("TeknoMart Elektronik A.Ş.", "0216 445 12 80", "İstanbul", "Kadıköy", "Moda Cad. No:48"), ("Dr. Selin Karaca", "0532 614 88 21", "Ankara", "Çankaya", "Kızılay Mah. Atatürk Bulvarı No:112/9"), 4.2, 6.0, "Kırılabilir", "Hassas monitör, dik taşıyınız.", "Gönderici Ödemeli", "06 KRG 418", "Mehmet Kaya", -22, 5, "out_for_delivery", "4821"),
        (f"KRG-{yr}-300102", ("ModaLife Tekstil A.Ş.", "0212 518 22 44", "İstanbul", "Beşiktaş", "Barbaros Bulvarı No:95"), ("Mert Yalçın", "0535 772 19 40", "Ankara", "Çankaya", "Bahçelievler Mah. 7. Cad. No:42/5"), 3.4, 5.0, "", "Kapıda kimlik ve teslim kodu kontrol ediniz.", "Kapıda Ödeme", "06 KRG 418", "Mehmet Kaya", -18, 6, "out_for_delivery", "7394"),
        (f"KRG-{yr}-300103", ("Ege Biyoteknoloji Lab.", "0232 388 41 19", "İzmir", "Bornova", "Sanayi Cad. No:19"), ("Başkent Göz Kliniği", "0312 418 77 12", "Ankara", "Çankaya", "Kızılay Mah. Tunalı Cad. No:88/4"), 6.0, 8.0, "Soğuk Zincir, Kırılabilir", "+2/+8°C öncelikli klinik soğuk zincir paketi.", "Alıcı Ödemeli", "06 KRG 418", "Mehmet Kaya", -26, 2, "out_for_delivery", "2590"),
        (f"KRG-{yr}-300104", ("Uludağ Otomotiv Yedek Parça", "0224 452 33 90", "Bursa", "Nilüfer", "OSB 4. Cad. No:21"), ("Ostim Makina Ltd.", "0312 385 11 40", "Ankara", "Yenimahalle", "Ostim Mah. 100. Yıl Blv. No:24"), 9.5, 11.0, "Ekspres / Acil", "Acil üretim hattı yedek parçası.", "Gönderici Ödemeli", "06 KRG 418", "Mehmet Kaya", -20, 3, "out_for_delivery", "6641"),
        (f"KRG-{yr}-300105", ("TeknoMart Elektronik A.Ş.", "0216 445 12 80", "İstanbul", "Kadıköy", "Moda Cad. No:48"), ("Anadolu Eczanesi", "0312 419 20 30", "Ankara", "Çankaya", "Bahçelievler Mah. 3. Cad. No:18"), 2.1, 3.0, "Soğuk Zincir", "Isı sensörlü medikal serum.", "Kapıda Ödeme", "06 KRG 418", "Mehmet Kaya", -30, -2, "out_for_delivery", "9215"),
        # Yüksek Riskli / Soğuk Zincir / Yüksek Araç Doluluğu
        (f"KRG-{yr}-300201", ("Ege Biyoteknoloji Lab.", "0232 388 41 19", "İzmir", "Bornova", "Kazımdirik Mah. No:14"), ("Doğu Sağlık Kompleksi", "0442 231 44 09", "Erzurum", "Yakutiye", "Cumhuriyet Cad. No:62"), 12.5, 16.0, "Soğuk Zincir, Kırılabilir", "+2/+8°C ısı kontrollü numune.", "Alıcı Ödemeli", "35 LOJ 802", "Hakan Çelik", -10, 6, "hub_mid", "6150"),
        (f"KRG-{yr}-300202", ("TeknoMart Elektronik A.Ş.", "0216 445 12 80", "İstanbul", "Kadıköy", "OSB 2. Cad. No:9"), ("Van Enerji Sistemleri", "0432 216 55 30", "Van", "İpekyolu", "Kazım Karabekir Cad. No:104"), 28.0, 32.0, "Kırılabilir", "Acil jeneratör kontrol kartı.", "Gönderici Ödemeli", "34 KRG 104", "Serkan Aydın", -8, 7, "departed", "8814"),
        (f"KRG-{yr}-300250", ("Orta Anadolu Mobilya", "0352 321 11 45", "Kayseri", "Melikgazi", "OSB 12. Cad. No:5"), ("Marmara İç Mimarlık", "0212 244 81 90", "İstanbul", "Beşiktaş", "Levent Cad. No:31"), 88.0, 96.0, "", "Paletli özel mobilya parçaları.", "Gönderici Ödemeli", "38 LOJ 445", "Burak Öztürk", -12, 24, "hub_mid", "4410"),
        # Gecikmiş Gönderiler (Ankara çıkışlı gecikmiş dahil -> Akıllı Arama örneği için!)
        (f"KRG-{yr}-300301", ("Fıstıkçıoğlu Gıda Sanayi", "0342 337 19 25", "Gaziantep", "Şahinbey", "Karataş Mah. No:17"), ("Kordon Gurme Market", "0232 464 52 11", "İzmir", "Konak", "Alsancak Kıbrıs Şehitleri No:73"), 24.0, 28.0, "Hassas / Sıvı", "Serin alanda muhafaza ediniz.", "Alıcı Ödemeli", "27 KRG 609", "Volkan Koç", -64, -15, "hub_delayed", "8842"),
        (f"KRG-{yr}-300302", ("Karadeniz Çay & Gıda", "0462 321 88 10", "Trabzon", "Ortahisar", "İnönü Cad. No:22"), ("Akdeniz Otelcilik A.Ş.", "0242 316 44 20", "Antalya", "Muratpaşa", "Lara Turizm Yolu No:45"), 19.5, 22.0, "", "Otel mutfak tedarik paketi.", "Alıcı Ödemeli", "61 TRK 773", "Selim Aksoy", -58, -9, "hub_delayed", "3726"),
        (f"KRG-{yr}-300303", ("Başkent Savunma Mühendislik", "0312 278 65 00", "Ankara", "Çankaya", "Kızılay Mah. Atatürk Blv. No:40"), ("Akdeniz Elektronik A.Ş.", "0242 311 55 80", "Antalya", "Muratpaşa", "Lara Cad. No:112"), 15.0, 18.0, "Kırılabilir", "Ankara çıkışlı acil teknik ekipman.", "Gönderici Ödemeli", "07 KRG 336", "Onur Yıldız", -54, -8, "hub_delayed", "5190"),
        # Teslim Edilemedi
        (f"KRG-{yr}-300401", ("Porsuk Seramik ve Tasarım", "0222 230 47 88", "Eskişehir", "Tepebaşı", "İsmet İnönü Cad. No:39"), ("Dicle Mimarlık Ofisi", "0412 228 91 33", "Diyarbakır", "Kayapınar", "Mahabad Bulvarı No:24/6"), 9.8, 13.0, "Kırılabilir", "El yapımı seramik numunesi.", "Kapıda Ödeme", "21 KRG 508", "Caner Arslan", -52, -5, "failed_delayed", "6420"),
        (f"KRG-{yr}-300402", ("ModaLife Tekstil A.Ş.", "0212 518 22 44", "Bursa", "Nilüfer", "OSB 3. Cad. No:11"), ("Adana Konfeksiyon Ltd.", "0322 458 19 66", "Adana", "Seyhan", "Atatürk Cad. No:91"), 14.0, 17.5, "", "Numune kumaş kartelası.", "Gönderici Ödemeli", "01 EXP 912", "Kemal Doğan", -36, 4, "failed_ontime", "5503"),
        # Normal Yolda / Varış Şubesinde / Kabul Edildi
        (f"KRG-{yr}-300501", ("Uludağ Otomotiv Yedek Parça", "0224 452 33 90", "Bursa", "Nilüfer", "OSB 4. Cad. No:21"), ("Akdeniz Servis Hizmetleri", "0242 311 29 64", "Antalya", "Muratpaşa", "Lara Cad. No:84/B"), 16.0, 18.5, "", "Fatura paket dışındaki poşettedir.", "Kapıda Ödeme", "16 TRK 554", "Murat Yılmaz", -6, 26, "departed", "2940"),
        (f"KRG-{yr}-300502", ("Çukurova Tarım Makineleri", "0322 428 90 14", "Adana", "Seyhan", "Ordu Cad. No:31"), ("Palandöken İnşaat A.Ş.", "0442 234 55 82", "Erzurum", "Yakutiye", "Cumhuriyet Cad. No:105"), 32.5, 35.0, "", "Şantiye deposuna teslim edilecek.", "Gönderici Ödemeli", "01 EXP 912", "Kemal Doğan", -30, 10, "arrived_dest", "3319"),
        (f"KRG-{yr}-300503", ("TeknoMart Elektronik A.Ş.", "0216 445 12 80", "Kocaeli", "Gebze", "Güzeller OSB No:12"), ("Bodrum Marina Yatçılık", "0252 316 84 15", "Muğla", "Bodrum", "Neyzen Tevfik Cad. No:156"), 14.0, 16.0, "Kırılabilir, Ekspres / Acil", "Simülasyon sunumu için hazır gönderi.", "Gönderici Ödemeli", "41 KRG 220", "Serkan Aydın", 2, 30, "accepted", "1589"),
        (f"KRG-{yr}-300504", ("Samsun Lojistik Tedarik", "0362 435 18 76", "Samsun", "İlkadım", "Gazi Cad. No:44"), ("Konya Selçuklu Medikal", "0332 351 62 49", "Konya", "Selçuklu", "Nalçacı Cad. No:88/A"), 7.5, 9.5, "Ekspres / Acil", "Öncelikli medikal malzeme.", "Gönderici Ödemeli", "55 EXP 219", "Emre Şahin", -4, 24, "accepted", "9142"),
        # 81 İl Çok Bölgeli Hat Örnekleri (Trakya -> Güneydoğu, Karadeniz -> Ege, Akdeniz -> Doğu)
        (f"KRG-{yr}-300505", ("Trakya Tarım Ekipmanları", "0284 212 34 56", "Edirne", "Merkez", "Talatpaşa Cad. No:44"), ("Mezopotamya Tekstil Ltd.", "0482 212 73 18", "Mardin", "Artuklu", "Vali Ozan Cad. No:52"), 18.0, 21.0, "Kırılabilir", "81 il uzun hat sevkiyatı (Edirne -> Mardin).", "Alıcı Ödemeli", "34 KRG 104", "Serkan Aydın", -14, 34, "hub_mid", "7412"),
        (f"KRG-{yr}-300506", ("Kaçkar Organik Çay", "0464 213 28 90", "Rize", "Merkez", "Cumhuriyet Cad. No:82"), ("Pamukkale Doğal Ürünler", "0258 265 40 12", "Denizli", "Pamukkale", "İstiklal Cad. No:68"), 11.5, 14.0, "Hassas / Sıvı", "Karadeniz -> Ege direkt aktarma hattı.", "Gönderici Ödemeli", "61 TRK 773", "Selim Aksoy", -10, 28, "departed", "6083"),
        (f"KRG-{yr}-300507", ("Batı Karadeniz Otomasyon", "0380 514 82 60", "Düzce", "Merkez", "İstanbul Cad. No:26"), ("Zap Enerji Mühendislik", "0438 211 45 20", "Hakkari", "Merkez", "Bulvar Cad. No:19"), 15.5, 19.0, "Ekspres / Acil", "81 Düzce -> 30 Hakkari ekspres gönderi.", "Gönderici Ödemeli", "01 EXP 912", "Kemal Doğan", -8, 38, "hub_mid", "8351"),
    ]

    active_ids: Dict[str, int] = {}
    cod_active_prices = {f"KRG-{yr}-300102": 1890.0, f"KRG-{yr}-300105": 1450.0, f"KRG-{yr}-300401": 2450.0, f"KRG-{yr}-300501": 3650.0}
    for spec in active_samples:
        k_id = db._insert_seeded_shipment(now, cfg, spec, actor=actor)
        tn, snd_name = spec[0], spec[1][0]
        active_ids[tn] = k_id
        with db._connect() as conn:
            if snd_name in corp_map:
                cid, disc = corp_map[snd_name]
                sh_row = conn.execute("SELECT ucret, olusturma_zamani, gonderici_il, alici_il FROM kargolar WHERE id=?", (k_id,)).fetchone()
                disc_fee = round(float(sh_row["ucret"]) * (1.0 - disc / 100.0), 2)
                conn.execute("UPDATE kargolar SET kurumsal_musteri_id=?, indirim_orani=?, ucret=? WHERE id=?", (cid, disc, disc_fee, k_id))
                conn.execute("INSERT INTO cari_hareketler (musteri_id, zaman, islem_turu, takip_no, odeme_yontemi, tutar, aciklama, kullanici_adi) VALUES (?, ?, 'Borç (Kargo)', ?, 'Cari Hesap', ?, ?, ?)",
                             (cid, sh_row["olusturma_zamani"], tn, disc_fee, f"{sh_row['gonderici_il']} -> {sh_row['alici_il']} kurumsal gönderi (%{disc:.0f} indirim)", actor["kullanici_adi"]))
            if tn in cod_active_prices:
                conn.execute("UPDATE kargolar SET kapida_urun_bedeli=? WHERE id=?", (cod_active_prices[tn], k_id))
                conn.execute("UPDATE cod_mutabakat SET urun_bedeli=? WHERE kargo_id=?", (cod_active_prices[tn], k_id))
        total_created += 1

    # Hareketsiz ("Takılı Kalmış") Kargo Dedektörü için 2 aktif gönderinin son hareketini 32-52 saat öncesine çek
    with db._connect() as conn:
        for stale_tn, stale_h in ((f"KRG-{yr}-300301", 52), (f"KRG-{yr}-300302", 34)):
            kid_st = active_ids.get(stale_tn)
            if kid_st:
                old_iso = dt_to_iso(now - timedelta(hours=stale_h))
                conn.execute("UPDATE kargolar SET guncelleme_zamani=? WHERE id=?", (old_iso, kid_st))
                conn.execute("UPDATE hareket_gecmisi SET zaman=? WHERE kargo_id=? AND zaman > ?", (old_iso, kid_st, old_iso))

    # 7. Kurumsal Kısmi Tahsilatlar
    with db._connect() as conn:
        for fname, (cid, _) in corp_map.items():
            total_debt = float(conn.execute("SELECT COALESCE(SUM(tutar),0) FROM cari_hareketler WHERE musteri_id=? AND islem_turu LIKE 'Borç%'", (cid,)).fetchone()[0])
            if total_debt > 400:
                conn.execute("INSERT INTO cari_hareketler (musteri_id, zaman, islem_turu, takip_no, odeme_yontemi, tutar, aciklama, kullanici_adi) VALUES (?, ?, 'Tahsilat', '', 'Havale/EFT', ?, ?, ?)",
                             (cid, dt_to_iso(now - timedelta(days=3)), round(total_debt * 0.45, 2), f"{fname} aylık cari ara tahsilatı (Dekont #EFT-{cid}09)", actor["kullanici_adi"]))

    # 8. Sefer ve Manifesto Kayıtları
    ent = EnterpriseManager(db)
    voyage_specs = [
        (f"SFR-{yr}-1001", "34 KRG 104", "Serkan Aydın", "İstanbul", "İstanbul Marmara Aktarma Merkezi", "Van", "Van Doğu Aktarma Merkezi", "Yola Çıktı", -6, 0, [f"KRG-{yr}-300202", f"KRG-{yr}-300503"], "Marmara çıkışlı doğu ana hat seferi."),
        (f"SFR-{yr}-1002", "35 LOJ 802", "Hakan Çelik", "İzmir", "İzmir Ege Aktarma Merkezi", "Erzurum", "Erzurum Doğu Anadolu Aktarma Merkezi", "Aktarma Merkezinde", -10, -1, [f"KRG-{yr}-300201", f"KRG-{yr}-300501"], "+2/+8°C frigorifik araç ısı kontrolü doğrulandı."),
        (f"SFR-{yr}-1003", "06 KRG 418", "Mehmet Kaya", "Ankara", "Ankara İç Anadolu Aktarma Merkezi", "Ankara", "Ankara Çankaya Şubesi", "Planlandı", 1, 0, [f"KRG-{yr}-300101", f"KRG-{yr}-300102", f"KRG-{yr}-300103", f"KRG-{yr}-300104", f"KRG-{yr}-300105"], "Ankara öncelikli dağıtım manifestosu."),
    ]
    with db._connect() as conn:
        for v_no, plaka, surucu, c_il, c_sube, h_il, h_sube, dur, dep_h, arr_h, tns, notlar in voyage_specs:
            cur = conn.execute(
                "INSERT INTO seferler (sefer_no, arac_plaka, surucu_kurye, cikis_il, cikis_sube, hedef_il, hedef_sube, durum, kalkis_zamani, varis_zamani, notlar, olusturan_kullanici, olusturma_zamani, guncelleme_zamani) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (v_no, plaka, surucu, c_il, c_sube, h_il, h_sube, dur, dt_to_iso(now + timedelta(hours=dep_h)), dt_to_iso(now + timedelta(hours=arr_h)) if arr_h else "", notlar, actor["kullanici_adi"], ts, ts),
            )
            for tn in tns:
                if tn in active_ids:
                    conn.execute("INSERT OR IGNORE INTO sefer_kargolari (sefer_id, kargo_id, eklenme_zamani) VALUES (?, ?, ?)", (cur.lastrowid, active_ids[tn], ts))

    # 9. COD Mutabakat Aşamaları
    ent.sync_cod_records()
    cod_stage_plan = [
        ("Kuryede", "Nakit", "Kurye alıcıdan nakit tahsil etti; akşam kasa teslimi bekleniyor."),
        ("Kuryede", "Kart", "Mobil POS ile tahsil edildi; slipten mutabakat bekleniyor."),
        ("Şubede", "Nakit", "Şube kasasına teslim edildi; gönderici EFT sırasına alındı."),
        ("Şubede", "Kart", "POS gün sonu alındı; gönderici hak ediş transferi onay bekliyor."),
        ("Göndericiye Aktarıldı", "Nakit", "Gönderici IBAN hesabına havale edildi (Dekont #COD-8412)."),
        ("Göndericiye Aktarıldı", "Kart", "POS tahsilatı kesintisiz göndericiye aktarıldı (Dekont #COD-8499)."),
    ]
    with db._connect() as conn:
        for i, kid in enumerate(hist_cod_ids):
            st, method, ref = cod_stage_plan[i % len(cod_stage_plan)]
            t_kur = dt_to_iso(now - timedelta(days=max(1, i), hours=6))
            t_sub = dt_to_iso(now - timedelta(days=max(1, i), hours=3)) if st in ("Şubede", "Göndericiye Aktarıldı") else ""
            t_gon = dt_to_iso(now - timedelta(days=max(1, i), hours=1)) if st == "Göndericiye Aktarıldı" else ""
            conn.execute("UPDATE cod_mutabakat SET durum=?, tahsil_yontemi=?, kurye_tahsil_zamani=?, sube_teslim_zamani=?, gonderici_aktarim_zamani=?, referans_not=?, guncelleme_zamani=? WHERE kargo_id=?", (st, method, t_kur, t_sub, t_gon, ref, ts, kid))

    # 10. Fotoğraflı Hasar / Kayıp Tazminat Talepleri
    claim_specs = [
        (f"TZ-{yr}-5001", f"KRG-{yr}-300401", "Hasarlı Paket", "İnceleniyor", 2850.0, 0.0, "Kırılabilir seramik kolisinin dış köşesinde aktarma esnasında ezilme tespit edildi.", "Ekspertiz ve şube kamera kaydı inceleniyor."),
        (f"TZ-{yr}-5002", f"KRG-{yr}-300301", "Hasarlı Paket", "Onaylandı", 4200.0, 3900.0, "Sıvı sızıntısı ve ambalaj yırtılması nedeniyle 2 koli ürün hasar gördü.", "Fatura bedeli üzerinden 3.900 TL tazminat ödemesi onaylandı."),
        (f"TZ-{yr}-5003", f"KRG-{yr}-300402", "Eksik İçerik", "Reddedildi", 1500.0, 0.0, "Gönderici 1 adet kartela eksik olduğunu bildirdi.", "Çıkış ve varış tartımları eşleştiği ve güvenlik bandı sağlam olduğu için reddedildi."),
    ]
    with db._connect() as conn:
        for tno, tn, ctype, st, req_amt, appr_amt, desc, note in claim_specs:
            kid = active_ids.get(tn)
            if not kid:
                continue
            photo_path = os.path.join(ent.photos_dir, f"{tno}_kanit.png")
            create_sample_claim_photo(photo_path, f"{tno} | {tn} ({ctype})", f"Durum: {st} | Talep: {req_amt:,.2f} TL")
            conn.execute(
                "INSERT INTO hasar_tazminat (talep_no, kargo_id, takip_no, talep_turu, durum, talep_tutari, onaylanan_tutar, foto_yolu, aciklama, karar_notu, olusturan_kullanici, olusturma_zamani, guncelleme_zamani) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (tno, kid, tn, ctype, st, req_amt, appr_amt, photo_path, desc, note, actor["kullanici_adi"], ts, ts),
            )

    # 11. Çöp Kutusu (Geri Al) Demo Örneği
    db.archive_to_trash(
        actor, "Şube", "Eskişehir Odunpazarı Geçici Şubesi (Eskişehir/Odunpazarı)", "",
        {"branch": {"sube_adi": "Eskişehir Odunpazarı Geçici Şubesi", "tip": "Şube", "il": "Eskişehir", "ilce": "Odunpazarı",
                    "adres": "İstiklal Mah. Adalar Cad. No:14", "telefon": "0222 230 11 22", "cikis_saatleri": "09:30, 16:00", "aktif": 1, "olusturma_zamani": ts}},
    )

    db.log_audit(actor, "Demo Verisi Yüklendi", f"60 günlük Karagöz Express sunum verisi: {total_created} kargo, {sig_count} dijital imza, {len(branches)} şube, {len(fleet)} araç, 4 kurumsal cari, 3 sefer, 3 tazminat.")
    return {"kargolar": total_created, "subeler": len(branches), "araclar": len(fleet), "kullanicilar": 7, "seferler": len(voyage_specs), "kurumsal": len(corp_map), "tazminat": len(claim_specs), "imzalar": sig_count}
