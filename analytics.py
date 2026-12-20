#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
analytics.py - Yerel Gecikme Riski Tahmini, 60 Günlük Performans Analizi,
Bildirim Merkezi, Akıllı Dağıtım Sırası, Doğal Türkçe Akıllı Arama
ve Şube/Kurye SLA Performans Karnesi Modülü (Dış API gerektirmez).
"""

import re
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from cities_tr import TURKEY_REGIONS, get_city_region
from database import (
    DEFAULT_SETTINGS,
    IN_TRANSIT_STATUSES,
    ROLE_COURIER,
    STATUS_LIST,
    TURKEY_CITIES,
    DatabaseManager,
    format_dt_tr,
    format_tl,
    get_delay_or_remaining_text,
    is_shipment_delayed,
    road_distance_km,
    tr_lower,
)


def _parse_iso(ts: Optional[str]) -> Optional[datetime]:
    if not ts:
        return None
    try:
        return datetime.strptime(ts[:16], "%Y-%m-%d %H:%M")
    except ValueError:
        return None


def _build_historical_baselines(shipments: List[Dict[str, Any]]) -> Dict[str, Any]:
    total_del, late_del = 0, 0
    total_hours, total_km = 0.0, 0.0
    corridor_delays: Dict[str, List[int]] = {}
    city_hours: Dict[str, List[float]] = {}
    for s in shipments:
        if s.get("durum") != "Teslim Edildi":
            continue
        start_dt = _parse_iso(s.get("kalkis_zamani")) or _parse_iso(s.get("olusturma_zamani"))
        end_dt, eta_dt = _parse_iso(s.get("teslim_zamani")), _parse_iso(s.get("tahmini_teslimat"))
        if not start_dt or not end_dt or end_dt <= start_dt:
            continue
        hrs = max(1.0, (end_dt - start_dt).total_seconds() / 3600.0)
        is_late = 1 if (eta_dt and end_dt > eta_dt) else 0
        total_del += 1
        late_del += is_late
        total_hours += hrs
        total_km += max(20.0, float(s.get("mesafe_km") or 100.0))
        corridor_delays.setdefault(f"{s['gonderici_il']}->{s['alici_il']}", []).append(is_late)
        city_hours.setdefault(s["alici_il"], []).append(hrs)
    avg_speed = max(16.0, min(55.0, (total_km / total_hours) if total_hours > 0 else 28.0))
    late_rate = (late_del / total_del) if total_del > 0 else 0.12
    return {
        "delivered_count": total_del, "late_delivered": late_del,
        "on_time_rate": round((1.0 - late_rate) * 100.0, 1) if total_del > 0 else 100.0,
        "avg_delivery_hours": round(total_hours / total_del, 1) if total_del > 0 else 0.0,
        "avg_speed_kmh": round(avg_speed, 1), "global_late_rate": late_rate,
        "corridor_delays": corridor_delays, "city_hours": city_hours,
    }


def predict_shipment_delay(shipment: Dict[str, Any], stops: List[Dict[str, Any]], baseline: Dict[str, Any]) -> Dict[str, Any]:
    now, eta_dt = datetime.now(), _parse_iso(shipment.get("tahmini_teslimat"))
    durum, total_dist = shipment.get("durum", "Kabul Edildi"), float(shipment.get("mesafe_km") or 100.0)
    rem_dist = 12.0 if durum in ("Varış Şubesinde", "Dağıtıma Çıktı", "Teslim Edilemedi") else road_distance_km(shipment["mevcut_il"], shipment["alici_il"])
    rem_stops = [st for st in stops if st.get("durak_durumu") == "Bekliyor"]
    rem_hubs = sum(1 for st in rem_stops if st.get("durak_tipi") == "Aktarma Merkezi")
    total_hubs = sum(1 for st in stops if st.get("durak_tipi") == "Aktarma Merkezi")
    est_rem_hours = (rem_dist / max(18.0, baseline["avg_speed_kmh"])) + (rem_hubs * 3.5) + (2.5 if durum != "Dağıtıma Çıktı" else 1.5) + (2.0 if durum == "Kabul Edildi" else 0.0)

    score, reasons, est_delay_hours = 10.0, [], 0.0
    if eta_dt and now > eta_dt:
        late_h = (now - eta_dt).total_seconds() / 3600.0
        est_delay_hours = round(late_h + max(1.0, est_rem_hours * 0.5), 1)
        score += 72.0
        reasons.append(f"ETA şimdiden +{late_h:.1f} saat aşıldı")
    elif eta_dt:
        hours_left = (eta_dt - now).total_seconds() / 3600.0
        shortfall = est_rem_hours - hours_left
        if shortfall > 0.5:
            est_delay_hours = round(shortfall, 1)
            score += min(55.0, 22.0 + shortfall * 4.5)
            reasons.append(f"Kalan süre ({hours_left:.1f}s) tahmini rota süresinden ({est_rem_hours:.1f}s) az")
        elif hours_left < est_rem_hours * 1.25:
            score += 22.0
            reasons.append("Teslimat penceresi dar")
    if durum == "Teslim Edilemedi":
        score += 42.0
        est_delay_hours = max(est_delay_hours, 14.0)
        reasons.append("Önceki teslimat başarısız")
    if total_dist >= 850:
        score += 14.0
        reasons.append(f"Uzun mesafe ({total_dist:.0f} km)")
    elif total_dist >= 450:
        score += 7.0
    if rem_hubs >= 3:
        score += 18.0
        reasons.append(f"{rem_hubs} bekleyen aktarma merkezi")
    elif rem_hubs >= 2:
        score += 10.0
        reasons.append(f"{rem_hubs} aktarma kaldı")
    c_hist = baseline["corridor_delays"].get(f"{shipment['gonderici_il']}->{shipment['alici_il']}")
    if c_hist:
        c_rate = sum(c_hist) / len(c_hist)
        if c_rate >= 0.35:
            score += 14.0
            reasons.append(f"Bu hatta geçmiş gecikme %{c_rate * 100:.0f}")
    elif baseline["global_late_rate"] >= 0.25:
        score += 6.0
    if "Soğuk Zincir" in (shipment.get("ozel_etiketler") or ""):
        score += 8.0
        reasons.append("Soğuk zincir hassas aktarımı")

    score = int(max(5, min(99, round(score))))
    if score >= 65:
        risk_level, est_delay_hours = "Yüksek", max(est_delay_hours, round(2.5 + (score - 65) * 0.25, 1))
    elif score >= 35:
        risk_level, est_delay_hours = "Orta", max(est_delay_hours, round(0.5 + (score - 35) * 0.12, 1))
    else:
        risk_level, est_delay_hours = "Düşük", 0.0
    return {
        "kargo_id": shipment["id"], "takip_no": shipment["takip_no"],
        "guzergah": f"{shipment['gonderici_il']} → {shipment['alici_il']}", "durum": durum,
        "mevcut_sube": shipment["mevcut_sube"], "mesafe_km": total_dist, "toplam_aktarma": total_hubs,
        "kalan_aktarma": rem_hubs, "risk_puani": score, "risk_seviyesi": risk_level,
        "tahmini_gecikme_saat": est_delay_hours,
        "tahmini_gecikme_metin": "Zamanında (0 saat)" if est_delay_hours <= 0 else f"+{est_delay_hours:.1f} saat",
        "eta": format_dt_tr(shipment.get("tahmini_teslimat")),
        "nedenler": "; ".join(reasons) if reasons else "Rota ve aktarma akışı normal seyrinde",
    }


def analyze_all_active_shipments(db: DatabaseManager) -> List[Dict[str, Any]]:
    all_sh = db.get_all_shipments()
    baseline = _build_historical_baselines(all_sh)
    results = [predict_shipment_delay(s, db.get_shipment_stops(s["id"]), baseline) for s in all_sh if s["durum"] != "Teslim Edildi"]
    results.sort(key=lambda x: (-x["risk_puani"], -x["tahmini_gecikme_saat"]))
    return results


def compute_performance_metrics(db: DatabaseManager) -> Dict[str, Any]:
    all_sh = db.get_all_shipments()
    baseline = _build_historical_baselines(all_sh)
    active_preds = analyze_all_active_shipments(db)
    risk_summary = {"Düşük": 0, "Orta": 0, "Yüksek": 0}
    for p in active_preds:
        risk_summary[p["risk_seviyesi"]] += 1
    now, buckets = datetime.now(), []
    for b_idx in range(5, -1, -1):
        end_d = now - timedelta(days=b_idx * 10)
        start_d = end_d - timedelta(days=10)
        on_time, late = 0, 0
        for s in all_sh:
            if s["durum"] != "Teslim Edildi":
                continue
            dt_del = _parse_iso(s.get("teslim_zamani"))
            if dt_del and start_d < dt_del <= end_d:
                eta_dt = _parse_iso(s.get("tahmini_teslimat"))
                if eta_dt and dt_del > eta_dt:
                    late += 1
                else:
                    on_time += 1
        buckets.append({"label": f"{start_d:%d.%m}-{end_d:%d.%m}", "on_time": on_time, "late": late})
    city_avg = sorted([(c, round(sum(v) / len(v), 1)) for c, v in baseline["city_hours"].items()], key=lambda x: -x[1])[:6]
    return {
        "delivered_count": baseline["delivered_count"], "late_delivered": baseline["late_delivered"],
        "on_time_rate": baseline["on_time_rate"], "avg_delivery_hours": baseline["avg_delivery_hours"],
        "avg_speed_kmh": baseline["avg_speed_kmh"], "risk_summary": risk_summary,
        "predictions": active_preds, "trend_60d": buckets, "city_avg_hours": city_avg,
    }


def collect_system_notifications(db: DatabaseManager, user: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    alerts: List[Dict[str, Any]] = []
    is_courier = bool(user and user.get("rol") == ROLE_COURIER)
    shipments = db.get_courier_shipments(user["ad_soyad"]) if is_courier else db.get_all_shipments()
    active_preds = {p["takip_no"]: p for p in analyze_all_active_shipments(db)}
    for s in shipments:
        if is_shipment_delayed(s):
            rt, _ = get_delay_or_remaining_text(s)
            alerts.append({"kategori": "Gecikmiş Gönderi", "seviye": "Kritik", "baslik": f"{s['takip_no']} ({s['gonderici_il']} → {s['alici_il']})", "detay": f"{rt} • Konum: {s['mevcut_sube']}", "takip_no": s["takip_no"], "hedef": "tracking"})
        if s["durum"] == "Teslim Edilemedi":
            alerts.append({"kategori": "Teslim Edilemedi", "seviye": "Kritik", "baslik": f"{s['takip_no']} — Alıcı: {s['alici_ad']}", "detay": f"Gerekçe: {s.get('teslim_edilememe_nedeni') or 'Alıcıya ulaşılamadı'} • {s['mevcut_sube']}", "takip_no": s["takip_no"], "hedef": "tracking"})
    for s in shipments:
        p = active_preds.get(s["takip_no"])
        if p and p["risk_seviyesi"] == "Yüksek" and not is_shipment_delayed(s) and s["durum"] != "Teslim Edilemedi":
            alerts.append({"kategori": "Yüksek Riskli Rota", "seviye": "Uyarı", "baslik": f"{p['takip_no']} — Risk: %{p['risk_puani']} ({p['tahmini_gecikme_metin']})", "detay": f"{p['guzergah']} • {p['nedenler']}", "takip_no": p["takip_no"], "hedef": "tracking"})
    if not is_courier:
        for v in db.get_all_vehicles():
            if v["durum"] == "Bakımda":
                alerts.append({"kategori": "Araç Bakım Uyarısı", "seviye": "Uyarı", "baslik": f"{v['plaka']} ({v['arac_tipi']}) — BAKIMDA", "detay": f"Şube: {v['bagli_sube']} • {v['notlar'] or 'Bakımda'}", "takip_no": "", "hedef": "fleet"})
            elif v["doluluk_yuzde"] >= 80.0:
                alerts.append({"kategori": "Araç Kapasite Uyarısı", "seviye": "Kritik" if v["doluluk_yuzde"] >= 95.0 else "Uyarı", "baslik": f"{v['plaka']} Doluluk: %{v['doluluk_yuzde']:.1f}", "detay": f"Yük: {v['mevcut_yuk_kg']:.0f}/{v['max_agirlik_kg']:.0f} kg • Desi: {v['mevcut_yuk_desi']:.0f}/{v['max_desi']:.0f}", "takip_no": "", "hedef": "fleet"})
        # Hareketsiz ("Takılı Kalmış") kargolar
        for st_sh in detect_stale_shipments(db, threshold_hours=24)[:6]:
            alerts.append({
                "kategori": "Hareketsiz Kargo",
                "seviye": st_sh["seviye"],
                "baslik": f"{st_sh['takip_no']} — {st_sh['hareketsiz_saat']:.0f} saattir hareketsiz!",
                "detay": f"{st_sh['guzergah']} • Son konum: {st_sh['mevcut_sube']} ({st_sh['durum']})",
                "takip_no": st_sh["takip_no"],
                "hedef": "tracking",
            })
        # Yaklaşan araç muayene / sigorta / bakım hatırlatmaları (<= 14 gün)
        for rem in db.get_upcoming_vehicle_reminders(within_days=14)[:6]:
            k_txt = f"{abs(rem['kalan_gun'])} gün GEÇTİ!" if rem["kalan_gun"] < 0 else (f"BUGÜN!" if rem["kalan_gun"] == 0 else f"{rem['kalan_gun']} gün kaldı")
            alerts.append({
                "kategori": "Araç Bakım/Muayene",
                "seviye": rem["seviye"],
                "baslik": f"{rem['plaka']} • {rem['tur']} ({k_txt})",
                "detay": f"Tarih: {rem['tarih_tr']} • Şube: {rem['bagli_sube']}",
                "takip_no": "",
                "hedef": "calendar",
            })
        # SLA hedefi altında kalan şube / kurye uyarıları
        kpi_eval = evaluate_kpi_targets(db)
        for row in kpi_eval["rows"]:
            if row["sla_durum"] == "Hedef Altında":
                alerts.append({
                    "kategori": "KPI Hedef Uyarısı",
                    "seviye": "Uyarı",
                    "baslik": f"{row['hedef_tipi']}: {row['hedef_adi']} — SLA %{row['gercek_sla']:.1f} (Hedef: %{row['hedef_sla']:.0f})",
                    "detay": f"Ciro Gerçekleşme: {format_tl(row['gercek_ciro'])} / {format_tl(row['hedef_ciro'])} (%{row['ciro_yuzde']:.0f})",
                    "takip_no": "",
                    "hedef": "analytics",
                })
    return alerts


# =============================================================================
# AKILLI DAĞITIM SIRASI ÖNERİCİSİ (KURYE EKRANI)
# =============================================================================
def _extract_neighborhood(address: str, district: str) -> str:
    m = re.search(r"([A-Za-zÇĞİÖŞÜçğıöşü0-9\-]+)\s*(?:Mah\.?|Mahallesi|Cad\.?|Bulvarı)", address or "", re.IGNORECASE)
    return tr_lower(m.group(1)) if m else tr_lower(district or "merkez")


def compute_smart_delivery_order(db: DatabaseManager, courier_shipments: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Kuryenin zimmetli aktif kargolarını soğuk zincir, ekspres, kırılabilir önceliği,
    gecikme riski ve ilçe-mahalle yakınlığına göre en verimli dağıtım sırasına dizer.
    """
    active = [s for s in courier_shipments if s["durum"] != "Teslim Edildi"]
    if not active:
        return []
    preds = {p["takip_no"]: p for p in analyze_all_active_shipments(db)}
    now = datetime.now()
    scored = []
    for s in active:
        tags = s.get("ozel_etiketler") or ""
        p = preds.get(s["takip_no"], {})
        pts = 10
        reasons: List[str] = []
        if "Soğuk Zincir" in tags:
            pts += 45; reasons.append("Soğuk Zincir (+45)")
        if "Ekspres" in tags:
            pts += 28; reasons.append("Ekspres (+28)")
        if "Kırılabilir" in tags or "Hassas" in tags:
            pts += 16; reasons.append("Kırılabilir/Hassas (+16)")
        if is_shipment_delayed(s):
            pts += 40; reasons.append("Gecikmiş (+40)")
        elif p.get("risk_seviyesi") == "Yüksek":
            pts += 30; reasons.append("Yüksek Risk (+30)")
        elif p.get("risk_seviyesi") == "Orta":
            pts += 15; reasons.append("Orta Risk (+15)")
        eta_dt = _parse_iso(s.get("tahmini_teslimat"))
        if eta_dt and 0 < (eta_dt - now).total_seconds() <= 14400:
            pts += 18; reasons.append("ETA < 4 Saat (+18)")
        if s["durum"] == "Teslim Edilemedi":
            pts += 12; reasons.append("2. Dağıtım Önceliği (+12)")
        ilce = (s.get("alici_ilce") or "Merkez").strip()
        mah = _extract_neighborhood(s.get("alici_adres", ""), ilce)
        scored.append({
            "shipment": s, "base_score": pts, "risk_seviyesi": p.get("risk_seviyesi", "Düşük"),
            "ilce_key": tr_lower(ilce), "mah_key": mah, "bolge_kumesi": f"{s['alici_il']}/{ilce} ({mah.title()})",
            "reasons": reasons or ["Standart Dağıtım"],
        })

    # Öncelik + ilçe-mahalle yakınlık kümelemesi ile açgözlü (greedy) rota sıralama
    remaining = sorted(scored, key=lambda x: (-x["base_score"], x["ilce_key"], x["mah_key"]))
    ordered: List[Dict[str, Any]] = []
    cur = remaining.pop(0)
    ordered.append(cur)
    while remaining:
        best_i, best_val = 0, -10**9
        for i, cand in enumerate(remaining):
            prox = 24 if (cand["ilce_key"] == cur["ilce_key"] and cand["mah_key"] == cur["mah_key"]) else (14 if cand["ilce_key"] == cur["ilce_key"] else 0)
            val = cand["base_score"] + prox
            if val > best_val:
                best_val, best_i = val, i
        nxt = remaining.pop(best_i)
        if nxt["ilce_key"] == cur["ilce_key"] and nxt["mah_key"] == cur["mah_key"]:
            nxt["reasons"].append("Aynı Mahalle Yakınlığı")
        elif nxt["ilce_key"] == cur["ilce_key"]:
            nxt["reasons"].append("Aynı İlçe Yakınlığı")
        ordered.append(nxt)
        cur = nxt

    for idx, item in enumerate(ordered, start=1):
        item["sira_no"] = idx
        item["oncelik_puani"] = item["base_score"]
        item["oncelik_gerekcesi"] = " • ".join(item["reasons"])
    return ordered


# =============================================================================
# DOĞAL TÜRKÇE YEREL AKILLI ARAMA MOTORU
# =============================================================================
def parse_and_execute_smart_search(db: DatabaseManager, raw_query: str, base_shipments: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """
    'Ankara çıkışlı gecikmiş kargolar', 'kapıda ödemesi bekleyen gönderiler',
    'soğuk zincir paketler', 'bu hafta en çok teslimat yapan kurye' gibi
    doğal Türkçe sorguları yerel olarak çözümleyip kayıtları anında filtreler.
    """
    shipments = list(base_shipments) if base_shipments is not None else db.get_all_shipments()
    q_raw = (raw_query or "").strip()
    if not q_raw:
        return {"shipments": shipments, "summary": "", "applied_filters": [], "insight": ""}

    q = tr_lower(q_raw)
    now = datetime.now()
    applied: List[str] = []
    filtered = list(shipments)
    insight = ""

    # 1) Zaman Penceresi
    time_label = ""
    if "bugün" in q:
        today_s = now.strftime("%Y-%m-%d")
        filtered = [s for s in filtered if (s.get("teslim_zamani") or s.get("guncelleme_zamani") or s.get("olusturma_zamani") or "").startswith(today_s)]
        applied.append("Zaman: Bugün"); time_label = "Bugün"
    elif "dün" in q:
        yest_s = (now - timedelta(days=1)).strftime("%Y-%m-%d")
        filtered = [s for s in filtered if (s.get("teslim_zamani") or s.get("guncelleme_zamani") or "").startswith(yest_s)]
        applied.append("Zaman: Dün"); time_label = "Dün"
    elif "bu hafta" in q or "son 7 gün" in q or "haftalık" in q:
        cut = now - timedelta(days=7)
        filtered = [s for s in filtered if (_parse_iso(s.get("teslim_zamani")) or _parse_iso(s.get("guncelleme_zamani")) or _parse_iso(s.get("olusturma_zamani")) or datetime.min) >= cut]
        applied.append("Zaman: Son 7 Gün"); time_label = "Bu hafta"
    elif "bu ay" in q or "son 30 gün" in q or "aylık" in q:
        cut = now - timedelta(days=30)
        filtered = [s for s in filtered if (_parse_iso(s.get("teslim_zamani")) or _parse_iso(s.get("guncelleme_zamani")) or _parse_iso(s.get("olusturma_zamani")) or datetime.min) >= cut]
        applied.append("Zaman: Son 30 Gün"); time_label = "Bu ay"

    # 2) Analitik / Soru Tipi Sorgular ("en çok teslimat yapan kurye", "en yoğun şube", "en pahalı/ağır")
    if ("en çok" in q or "lider" in q or "en iyi" in q) and "kurye" in q:
        deliv = [s for s in filtered if s["durum"] == "Teslim Edildi" and (s.get("kurye_adi") or "").strip()]
        if not deliv and time_label:
            deliv = [s for s in shipments if s["durum"] == "Teslim Edildi" and (s.get("kurye_adi") or "").strip()]
            time_label = "Tüm zamanlarda"
        counts: Dict[str, List[Dict[str, Any]]] = {}
        for s in deliv:
            counts.setdefault(s["kurye_adi"], []).append(s)
        if counts:
            ranking = sorted(counts.items(), key=lambda kv: -len(kv[1]))
            top_name, top_list = ranking[0]
            on_time = sum(1 for s in top_list if not (_parse_iso(s.get("tahmini_teslimat")) and _parse_iso(s.get("teslim_zamani")) and _parse_iso(s["teslim_zamani"]) > _parse_iso(s["tahmini_teslimat"])))
            sla = (on_time / len(top_list)) * 100.0
            runner = f" | 2. {ranking[1][0]} ({len(ranking[1][1])})" if len(ranking) > 1 else ""
            insight = f"🏆 {time_label or 'Genel'} en çok teslimat yapan kurye: {top_name} ({len(top_list)} teslimat, SLA %{sla:.1f}){runner}"
            return {"shipments": top_list, "summary": insight, "applied_filters": applied + [f"Kurye Lideri: {top_name}"], "insight": insight}
        return {"shipments": [], "summary": "Seçilen dönemde teslim edilmiş kurye kaydı bulunamadı.", "applied_filters": applied, "insight": "Seçilen dönemde teslimat kaydı yok."}

    if ("en çok" in q or "en yoğun" in q) and ("şube" in q or "il" in q or "şehir" in q):
        key_field = "mevcut_sube" if "şube" in q else "gonderici_il"
        grp: Dict[str, List[Dict[str, Any]]] = {}
        for s in filtered:
            grp.setdefault(s[key_field], []).append(s)
        if grp:
            top_k, top_v = max(grp.items(), key=lambda kv: len(kv[1]))
            insight = f"🏆 En yoğun {'şube' if key_field == 'mevcut_sube' else 'çıkış ili'}: {top_k} ({len(top_v)} gönderi)"
            return {"shipments": top_v, "summary": insight, "applied_filters": applied + [top_k], "insight": insight}

    # 3) Şehir Niyeti (Çıkış / Varış / Genel)
    matched_cities = [c for c in TURKEY_CITIES if re.search(rf"\b{re.escape(tr_lower(c))}", q)]
    if matched_cities:
        origin_cue = any(w in q for w in ("çıkış", "çıkışlı", "gönderilen", "kalkış", "'dan", "'den", "dan ", "den ", "tan ", "ten "))
        dest_cue = any(w in q for w in ("varış", "varışlı", "giden", "hedef", "alıcı"))
        if origin_cue and not dest_cue:
            filtered = [s for s in filtered if s["gonderici_il"] in matched_cities]
            applied.append(f"Çıkış İli: {', '.join(matched_cities)}")
        elif dest_cue and not origin_cue:
            filtered = [s for s in filtered if s["alici_il"] in matched_cities]
            applied.append(f"Varış İli: {', '.join(matched_cities)}")
        elif len(matched_cities) >= 2:
            # İki şehir geçiyorsa sıra ile çıkış -> varış kabul et
            pos = sorted(matched_cities, key=lambda c: q.find(tr_lower(c)))
            filtered = [s for s in filtered if s["gonderici_il"] == pos[0] and s["alici_il"] == pos[1]]
            applied.append(f"Rota: {pos[0]} → {pos[1]}")
        else:
            c0 = matched_cities[0]
            filtered = [s for s in filtered if c0 in (s["gonderici_il"], s["alici_il"], s["mevcut_il"])]
            applied.append(f"Şehir: {c0}")

    # 4) Gecikme & Risk Niyeti
    if any(w in q for w in ("gecikmiş", "geciken", "gecikme", "süresi geçmiş")):
        filtered = [s for s in filtered if is_shipment_delayed(s)]
        applied.append("Durum: Gecikmiş")
    if "yüksek risk" in q or "riskli" in q:
        hi = {p["takip_no"] for p in analyze_all_active_shipments(db) if p["risk_seviyesi"] == "Yüksek"}
        filtered = [s for s in filtered if s["takip_no"] in hi]
        applied.append("Risk: Yüksek")

    # 5) Ödeme & Kapıda Ödeme (COD) Niyeti
    if any(w in q for w in ("kapıda", "cod", "kapida")):
        filtered = [s for s in filtered if s["odeme_turu"] == "Kapıda Ödeme"]
        if any(w in q for w in ("bekleyen", "açık", "tahsil", "ödenmemiş", "kuryede", "şubede")):
            with db._connect() as conn:
                open_cod_ids = {r["kargo_id"] for r in conn.execute("SELECT kargo_id FROM cod_mutabakat WHERE durum != 'Göndericiye Aktarıldı'")}
            filtered = [s for s in filtered if s["id"] in open_cod_ids or s["durum"] != "Teslim Edildi"]
            applied.append("Kapıda Ödeme (Mutabakatı Bekleyen)")
        else:
            applied.append("Ödeme: Kapıda Ödeme")
    elif "alıcı ödemeli" in q:
        filtered = [s for s in filtered if s["odeme_turu"] == "Alıcı Ödemeli"]
        applied.append("Ödeme: Alıcı Ödemeli")
    elif "gönderici ödemeli" in q:
        filtered = [s for s in filtered if s["odeme_turu"] == "Gönderici Ödemeli"]
        applied.append("Ödeme: Gönderici Ödemeli")

    # 6) Özel Etiket & İade / İmza Niyeti
    for kw, tag_lbl in [("soğuk", "Soğuk Zincir"), ("frigorifik", "Soğuk Zincir"), ("kırılabilir", "Kırılabilir"), ("ekspres", "Ekspres"), ("acil", "Ekspres"), ("hassas", "Hassas"), ("sıvı", "Sıvı")]:
        if kw in q:
            filtered = [s for s in filtered if tag_lbl in (s.get("ozel_etiketler") or "")]
            if f"Etiket: {tag_lbl}" not in applied:
                applied.append(f"Etiket: {tag_lbl}")
    if "iade" in q:
        filtered = [s for s in filtered if (s.get("iade_kaynak_takip_no") or "") or "İade" in (s.get("ozel_etiketler") or "")]
        applied.append("Tür: İade Kargoları")
    if "imzalı" in q or "imza" in q:
        filtered = [s for s in filtered if bool(s.get("imza_yolu"))]
        applied.append("Kanıt: Dijital İmzalı")

    # 7) Kargo Durumu Niyeti
    if "teslim edilemedi" in q or "teslim edilemeyen" in q or "başarısız" in q:
        filtered = [s for s in filtered if s["durum"] == "Teslim Edilemedi"]
        applied.append("Durum: Teslim Edilemedi")
    elif "teslim edildi" in q or "teslim edilen" in q:
        filtered = [s for s in filtered if s["durum"] == "Teslim Edildi"]
        applied.append("Durum: Teslim Edildi")
    elif "dağıtımda" in q or "dağıtıma" in q:
        filtered = [s for s in filtered if s["durum"] == "Dağıtıma Çıktı"]
        applied.append("Durum: Dağıtıma Çıktı")
    elif "aktarma" in q:
        filtered = [s for s in filtered if s["durum"] == "Aktarma Merkezinde"]
        applied.append("Durum: Aktarma Merkezinde")
    elif "yolda" in q or "seferde" in q:
        filtered = [s for s in filtered if s["durum"] in IN_TRANSIT_STATUSES]
        applied.append("Durum: Yolda / Aktarmada")

    # 8) Sıralama Niyeti ("en ağır", "en pahalı", "en yüksek ücretli")
    if "en ağır" in q:
        filtered.sort(key=lambda s: -float(s["agirlik"]))
        applied.append("Sıralama: En Ağır")
    elif "en pahalı" in q or "en yüksek ücret" in q:
        filtered.sort(key=lambda s: -float(s["ucret"]))
        applied.append("Sıralama: En Yüksek Ücret")

    # 9) Yapısal niyet yakalanmadıysa klasik çok alanlı Türkçe arama uygula
    if not applied:
        filtered = [
            s for s in shipments
            if q in tr_lower(f"{s['takip_no']} {s['gonderici_ad']} {s['alici_ad']} {s['gonderici_il']} {s['alici_il']} {s['mevcut_sube']} {s['arac_plaka']} {s['kurye_adi']} {s['durum']} {s['ozel_etiketler']} {s['ozel_not']}")
        ]
        applied.append(f"Metin Arama: '{q_raw}'")

    tot_fee = sum(float(s["ucret"]) for s in filtered)
    summary = f"🔎 {' + '.join(applied)}  →  {len(filtered)} kayıt bulundu (Toplam Ücret: {format_tl(tot_fee)})"
    return {"shipments": filtered, "summary": summary, "applied_filters": applied, "insight": insight}


# =============================================================================
# ŞUBE VE KURYE PERFORMANS KARNESİ (SLA, ORT. SÜRE, İADE & HASAR ORANLARI)
# =============================================================================
def _grade_from_score(score: float) -> str:
    return "A+" if score >= 92 else "A" if score >= 82 else "B" if score >= 70 else "C" if score >= 55 else "D"


def compute_branch_courier_scorecards(db: DatabaseManager) -> Dict[str, Any]:
    """Her şubenin ve kuryenin SLA %, ortalama teslim süresi, iade ve hasar oranlarını hesaplar."""
    shipments = db.get_all_shipments()
    with db._connect() as conn:
        claim_kargo_ids = {r["kargo_id"] for r in conn.execute("SELECT kargo_id FROM hasar_tazminat")}
        return_sources = {r["iade_kaynak_takip_no"] for r in conn.execute("SELECT iade_kaynak_takip_no FROM kargolar WHERE iade_kaynak_takip_no != ''")}

    def _agg_bucket() -> Dict[str, Any]:
        return {"toplam": 0, "teslim": 0, "zamaninda": 0, "gecikmeli": 0, "saatler": [], "iade": 0, "hasar": 0, "imzali": 0}

    branch_map: Dict[str, Dict[str, Any]] = {}
    courier_map: Dict[str, Dict[str, Any]] = {}

    for s in shipments:
        # Şube eşleştirme: aktif/varış şubesini kullan
        b_name = (s.get("mevcut_sube") or f"{s['alici_il']} Şubesi").strip()
        c_name = (s.get("kurye_adi") or "").strip()
        is_ret = bool(s.get("iade_kaynak_takip_no") or s["takip_no"] in return_sources or s["durum"] == "Teslim Edilemedi")
        is_dmg = s["id"] in claim_kargo_ids
        is_del = s["durum"] == "Teslim Edildi"
        is_signed = bool(s.get("imza_yolu"))
        start_dt = _parse_iso(s.get("kalkis_zamani")) or _parse_iso(s.get("olusturma_zamani"))
        end_dt, eta_dt = _parse_iso(s.get("teslim_zamani")), _parse_iso(s.get("tahmini_teslimat"))
        hrs = max(1.0, (end_dt - start_dt).total_seconds() / 3600.0) if (is_del and start_dt and end_dt and end_dt > start_dt) else None
        on_time = bool(is_del and (not eta_dt or not end_dt or end_dt <= eta_dt))

        for target_map, key in [(branch_map, b_name), (courier_map, c_name)]:
            if not key:
                continue
            b = target_map.setdefault(key, _agg_bucket())
            b["toplam"] += 1
            if is_del:
                b["teslim"] += 1
                if on_time:
                    b["zamaninda"] += 1
                else:
                    b["gecikmeli"] += 1
                if hrs is not None:
                    b["saatler"].append(hrs)
                if is_signed:
                    b["imzali"] += 1
            if is_ret:
                b["iade"] += 1
            if is_dmg:
                b["hasar"] += 1

    def _finalize(raw_map: Dict[str, Dict[str, Any]], name_key: str) -> List[Dict[str, Any]]:
        rows = []
        for name, d in raw_map.items():
            sla = round((d["zamaninda"] / d["teslim"]) * 100.0, 1) if d["teslim"] > 0 else 0.0
            avg_h = round(sum(d["saatler"]) / len(d["saatler"]), 1) if d["saatler"] else 0.0
            ret_r = round((d["iade"] / d["toplam"]) * 100.0, 1) if d["toplam"] > 0 else 0.0
            dmg_r = round((d["hasar"] / d["toplam"]) * 100.0, 1) if d["toplam"] > 0 else 0.0
            comp = max(0.0, min(100.0, (sla if d["teslim"] > 0 else 65.0) - ret_r * 0.65 - dmg_r * 0.85))
            rows.append({
                name_key: name, "toplam_gonderi": d["toplam"], "teslim_edilen": d["teslim"],
                "zamaninda_teslim": d["zamaninda"], "gecikmeli_teslim": d["gecikmeli"],
                "sla_yuzde": sla, "ort_teslim_saat": avg_h, "iade_sayisi": d["iade"],
                "iade_orani": ret_r, "hasar_sayisi": d["hasar"], "hasar_orani": dmg_r,
                "imzali_teslim": d["imzali"], "performans_puani": round(comp, 1),
                "karne_notu": _grade_from_score(comp),
            })
        rows.sort(key=lambda r: (-r["performans_puani"], -r["teslim_edilen"], r[name_key]))
        return rows

    branches = _finalize(branch_map, "sube_adi")
    couriers = _finalize(courier_map, "kurye_adi")
    tot_sh = len(shipments)
    tot_del = sum(1 for s in shipments if s["durum"] == "Teslim Edildi")
    tot_ot = sum(c["zamaninda_teslim"] for c in couriers)
    all_h = [h for d in courier_map.values() for h in d["saatler"]]
    tot_ret = sum(1 for s in shipments if s.get("iade_kaynak_takip_no") or s["takip_no"] in return_sources or s["durum"] == "Teslim Edilemedi")
    tot_dmg = len(claim_kargo_ids)
    tot_signed = sum(1 for s in shipments if s.get("imza_yolu"))
    return {
        "branches": branches, "couriers": couriers,
        "summary": {
            "toplam_gonderi": tot_sh, "teslim_edilen": tot_del,
            "genel_sla": round((tot_ot / tot_del) * 100.0, 1) if tot_del > 0 else 0.0,
            "genel_ort_saat": round(sum(all_h) / len(all_h), 1) if all_h else 0.0,
            "genel_iade_orani": round((tot_ret / tot_sh) * 100.0, 1) if tot_sh > 0 else 0.0,
            "genel_hasar_orani": round((tot_dmg / tot_sh) * 100.0, 1) if tot_sh > 0 else 0.0,
            "imzali_teslim_sayisi": tot_signed,
            "en_iyi_sube": branches[0]["sube_adi"] if branches else "-",
            "en_iyi_kurye": couriers[0]["kurye_adi"] if couriers else "-",
        },
    }


# =============================================================================
# HAREKETSİZ ("TAKILI KALMIŞ") KARGO DEDEKTÖRÜ & KPI HEDEF DEĞERLENDİRİCİ
# =============================================================================
def detect_stale_shipments(db: DatabaseManager, threshold_hours: int = 24) -> List[Dict[str, Any]]:
    """Son N saattir hiçbir yeni tarama/hareket görmeyen aktif kargoları tespit eder."""
    now = datetime.now()
    shipments = db.get_all_shipments()
    with db._connect() as conn:
        last_ev_map: Dict[int, str] = {
            int(r["kargo_id"]): str(r["max_z"] or "")
            for r in conn.execute("SELECT kargo_id, MAX(zaman) AS max_z FROM hareket_gecmisi GROUP BY kargo_id")
        }
    stale: List[Dict[str, Any]] = []
    for s in shipments:
        if s["durum"] == "Teslim Edildi":
            continue
        last_iso = last_ev_map.get(int(s["id"])) or s.get("guncelleme_zamani") or s.get("olusturma_zamani") or ""
        last_dt = _parse_iso(last_iso)
        if not last_dt:
            continue
        idle_h = (now - last_dt).total_seconds() / 3600.0
        if idle_h >= float(threshold_hours):
            stale.append({
                "kargo_id": s["id"],
                "takip_no": s["takip_no"],
                "guzergah": f"{s['gonderici_il']} -> {s['alici_il']}",
                "durum": s["durum"],
                "mevcut_il": s["mevcut_il"],
                "mevcut_sube": s["mevcut_sube"],
                "arac_plaka": s.get("arac_plaka") or "-",
                "kurye_adi": s.get("kurye_adi") or "-",
                "son_hareket": format_dt_tr(last_iso),
                "hareketsiz_saat": round(idle_h, 1),
                "seviye": "Kritik" if idle_h >= max(48, threshold_hours * 2) else "Uyarı",
            })
    stale.sort(key=lambda x: -x["hareketsiz_saat"])
    return stale


def evaluate_kpi_targets(db: DatabaseManager) -> Dict[str, Any]:
    """Tanımlı şube/kurye SLA ve ciro hedeflerini canlı verilerle karşılaştırır."""
    targets = db.get_kpi_targets()
    sc = compute_branch_courier_scorecards(db)
    b_map = {r["sube_adi"]: r for r in sc["branches"]}
    c_map = {r["kurye_adi"]: r for r in sc["couriers"]}
    shipments = db.get_all_shipments()
    cutoff_30 = (datetime.now() - timedelta(days=30)).strftime("%Y-%m-%d %H:%M")

    b_rev: Dict[str, float] = {}
    c_rev: Dict[str, float] = {}
    for s in shipments:
        if (s.get("olusturma_zamani") or "") >= cutoff_30:
            sb = s.get("mevcut_sube") or ""
            cr = s.get("kurye_adi") or ""
            u = float(s.get("ucret") or 0.0)
            if sb:
                b_rev[sb] = b_rev.get(sb, 0.0) + u
            if cr:
                c_rev[cr] = c_rev.get(cr, 0.0) + u

    rows: List[Dict[str, Any]] = []
    for t in targets:
        htip, had = t["hedef_tipi"], t["hedef_adi"]
        perf = b_map.get(had) if htip == "Şube" else c_map.get(had)
        actual_sla = float(perf["sla_yuzde"]) if perf else 100.0
        delivered_cnt = int(perf["teslim_edilen"]) if perf else 0
        actual_rev = round(b_rev.get(had, 0.0) if htip == "Şube" else c_rev.get(had, 0.0), 2)
        t_sla = float(t["sla_hedef_yuzde"])
        t_rev = float(t["aylik_ciro_hedef"])
        rev_pct = round((actual_rev / t_rev * 100.0), 1) if t_rev > 0 else 100.0
        sla_ok = delivered_cnt == 0 or actual_sla >= t_sla
        rows.append({
            "id": t["id"],
            "hedef_tipi": htip,
            "hedef_adi": had,
            "hedef_sla": t_sla,
            "gercek_sla": actual_sla,
            "teslim_sayisi": delivered_cnt,
            "sla_durum": "Hedefte" if sla_ok else "Hedef Altında",
            "hedef_ciro": t_rev,
            "gercek_ciro": actual_rev,
            "ciro_yuzde": rev_pct,
            "hareketsiz_esik_saat": int(t.get("hareketsiz_esik_saat") or 24),
        })
    return {
        "rows": rows,
        "hedefte_sayisi": sum(1 for r in rows if r["sla_durum"] == "Hedefte"),
        "hedef_alti_sayisi": sum(1 for r in rows if r["sla_durum"] == "Hedef Altında"),
    }


# =============================================================================
# TARİH ARALIĞI & BÖLGE FİLTRELİ DÖNEMSEL RAPOR MERKEZİ
# =============================================================================
def compute_period_report(
    db: DatabaseManager,
    start_date_iso: str,
    end_date_iso: str,
    region_filter: str = "Tüm Bölgeler",
    payment_filter: str = "Tümü",
) -> Dict[str, Any]:
    """Tarih aralığı, 7 coğrafi bölge ve ödeme türüne göre dönemsel finans & operasyon raporu hesaplar."""
    cfg = db.get_settings()
    vat_rate = float(cfg.get("kdv_orani", DEFAULT_SETTINGS["kdv_orani"]))
    km_cost = float(cfg.get("km_yakit_maliyet", DEFAULT_SETTINGS["km_yakit_maliyet"]))
    cour_cost = float(cfg.get("kurye_teslim_maliyet", DEFAULT_SETTINGS["kurye_teslim_maliyet"]))

    all_sh = db.get_all_shipments()
    with db._connect() as conn:
        claim_map: Dict[int, float] = {
            int(r["kargo_id"]): float(r["amt"])
            for r in conn.execute("SELECT kargo_id, COALESCE(SUM(onaylanan_tutar), 0) AS amt FROM hasar_tazminat WHERE durum='Onaylandı' GROUP BY kargo_id")
        }
        claim_ids = {int(r[0]) for r in conn.execute("SELECT DISTINCT kargo_id FROM hasar_tazminat")}

    filtered: List[Dict[str, Any]] = []
    for s in all_sh:
        dt_part = (s.get("olusturma_zamani") or "")[:10]
        if start_date_iso and dt_part < start_date_iso:
            continue
        if end_date_iso and dt_part > end_date_iso:
            continue
        o_reg = get_city_region(s["gonderici_il"])
        d_reg = get_city_region(s["alici_il"])
        if region_filter and region_filter != "Tüm Bölgeler" and region_filter not in (o_reg, d_reg):
            continue
        if payment_filter and payment_filter != "Tümü" and s["odeme_turu"] != payment_filter:
            continue
        filtered.append(s)

    brut_tot = matrah_tot = kdv_tot = maliyet_tot = 0.0
    delivered = on_time = delayed = failed_ret = damaged = 0
    region_stats: Dict[str, Dict[str, Any]] = {r: {"bolge": r, "adet": 0, "ciro": 0.0, "net_kar": 0.0} for r in TURKEY_REGIONS}
    status_counts = {st: 0 for st in STATUS_LIST}
    day_trend: Dict[str, Dict[str, Any]] = {}

    for s in filtered:
        brut = float(s.get("ucret") or 0.0)
        matrah = brut / (1.0 + vat_rate / 100.0) if vat_rate > 0 else brut
        kdv = brut - matrah
        unit = max(float(s.get("agirlik") or 1.0), float(s.get("desi") or 1.0))
        yakit = float(s.get("mesafe_km") or 20.0) * km_cost * min(1.0, max(0.025, unit / 450.0))
        tags = s.get("ozel_etiketler") or ""
        dagitim = cour_cost * (1.35 if "Soğuk Zincir" in tags else (1.20 if "Ekspres" in tags else 1.0))
        tazm = claim_map.get(int(s["id"]), 0.0)
        cost = yakit + dagitim + tazm
        net = matrah - cost

        brut_tot += brut; matrah_tot += matrah; kdv_tot += kdv; maliyet_tot += cost
        status_counts[s["durum"]] = status_counts.get(s["durum"], 0) + 1
        if s["durum"] == "Teslim Edildi":
            delivered += 1
            t_dt, e_dt = _parse_iso(s.get("teslim_zamani")), _parse_iso(s.get("tahmini_teslimat"))
            if not e_dt or not t_dt or t_dt <= e_dt:
                on_time += 1
        if is_shipment_delayed(s):
            delayed += 1
        if s["durum"] == "Teslim Edilemedi" or s.get("iade_kaynak_takip_no"):
            failed_ret += 1
        if int(s["id"]) in claim_ids:
            damaged += 1

        reg = get_city_region(s["alici_il"])
        rb = region_stats[reg]
        rb["adet"] += 1
        rb["ciro"] += brut
        rb["net_kar"] += net

        day_k = (s.get("olusturma_zamani") or "")[:10]
        dbk = day_trend.setdefault(day_k, {"tarih": day_k, "adet": 0, "ciro": 0.0})
        dbk["adet"] += 1
        dbk["ciro"] += brut

    net_kar = matrah_tot - maliyet_tot
    marj = (net_kar / matrah_tot * 100.0) if matrah_tot > 0 else 0.0
    sla = (on_time / delivered * 100.0) if delivered > 0 else 0.0
    iade_pct = (failed_ret / len(filtered) * 100.0) if filtered else 0.0

    return {
        "start_date": start_date_iso,
        "end_date": end_date_iso,
        "region_filter": region_filter,
        "payment_filter": payment_filter,
        "toplam_gonderi": len(filtered),
        "teslim_edilen": delivered,
        "gecikmis_sayisi": delayed,
        "hasar_sayisi": damaged,
        "sla_yuzde": round(sla, 1),
        "iade_orani": round(iade_pct, 1),
        "brut_ciro": round(brut_tot, 2),
        "matrah_toplam": round(matrah_tot, 2),
        "kdv_toplam": round(kdv_tot, 2),
        "maliyet_toplam": round(maliyet_tot, 2),
        "net_kar": round(net_kar, 2),
        "kar_marji": round(marj, 1),
        "regions": sorted(region_stats.values(), key=lambda x: (-x["ciro"], -x["adet"])),
        "status_counts": status_counts,
        "daily_trend": sorted(day_trend.values(), key=lambda x: x["tarih"]),
        "shipments": filtered,
    }
