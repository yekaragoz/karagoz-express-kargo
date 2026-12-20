/* Karagöz Express Lojistik — 10 Kurumsal Ekran Masaüstü Birebir Tasarım Modülü
 * Python CustomTkinter ekranlarıyla renk, yerleşim, grafik ve etkileşim olarak birebir uyumludur:
 * 1. Lojistik Takvimi & Araç Bakım Planı    6. Sefer ve Manifesto Yönetimi
 * 2. Dönemsel & Bölgesel Rapor Merkezi      7. Kurumsal Müşteri Carisi
 * 3. Yeni Kargo Oluştur                     8. Kapıda Ödeme (COD) Mutabakatı
 * 4. Kargo Sorgulama & Rota Takibi          9. Gecikme Tahmini, SLA, Net Kâr & KPI
 * 5. Operasyon & Kargo Listesi             10. Araç Filosu ve Kurye Yönetimi
 */
"use strict";

// ============================================================================
// ORTAK MASAÜSTÜ BİLEŞEN & SVG GRAFİK YARDIMCILARI
// ============================================================================
const DK_MONTHS = ["", "Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran", "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"];
const DK_WEEKDAYS = ["Pzt", "Sal", "Çar", "Per", "Cum", "Cmt", "Paz"];

function dkSel(id, optionsHtml, extraAttrs = "", wrapClass = "") {
  return `<div class="qs-sel-wrap ${wrapClass}"><select id="${id}" class="qs-select" ${extraAttrs}>${optionsHtml}</select><span class="qs-sel-cap" aria-hidden="true">▾</span></div>`;
}

function dkKpi(lbl, val, sub, barClr, valClr = null, isDanger = false) {
  return `<div class="dk-kpi${isDanger ? " dk-kpi-danger" : ""}">
    <div class="dk-kpi-bar" style="background:${barClr}"></div>
    <div class="dk-kpi-lbl">${esc(lbl)}</div>
    <div class="dk-kpi-val" style="color:${valClr || barClr}">${esc(val)}</div>
    ${sub ? `<div class="dk-kpi-sub">${esc(sub)}</div>` : ""}
  </div>`;
}

function fmtNowTr() {
  const d = new Date();
  const p = (n) => String(n).padStart(2, "0");
  return `${p(d.getDate())}.${p(d.getMonth() + 1)}.${d.getFullYear()} ${p(d.getHours())}:${p(d.getMinutes())}`;
}
function isoDateToTr(iso) {
  if (!iso || iso.length < 10) return "";
  const [y, m, d] = iso.slice(0, 10).split("-");
  return y && m && d ? `${d}.${m}.${y}` : iso;
}
function trDateToIso(tr) {
  const s = (tr || "").trim();
  if (!s) return "";
  if (/^\d{4}-\d{2}-\d{2}/.test(s)) return s.slice(0, 10);
  const m = s.match(/^(\d{1,2})[./-](\d{1,2})[./-](\d{4})/);
  if (m) return `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")}`;
  return s;
}
function trDtToIso(tr) {
  const s = (tr || "").trim();
  if (!s) return "";
  if (/^\d{4}-\d{2}-\d{2}/.test(s)) return s.replace("T", " ").slice(0, 16);
  const m = s.match(/^(\d{1,2})[./-](\d{1,2})[./-](\d{4})\s+(\d{1,2}):(\d{2})/);
  if (m) return `${m[3]}-${m[2].padStart(2, "0")}-${m[1].padStart(2, "0")} ${m[4].padStart(2, "0")}:${m[5]}`;
  return s;
}

function dkChartPalette() {
  const dark = document.documentElement.getAttribute("data-theme") === "dark";
  return {
    dark,
    bg: dark ? "#231F1C" : "#FFFFFF",
    grid: dark ? "rgba(168,159,150,0.18)" : "rgba(28,25,23,0.12)",
    axis: dark ? "#574D45" : "#C5BBB0",
    text: dark ? "#FAF7F2" : "#1C1917",
    muted: dark ? "#A89F96" : "#6B6259",
    legBg: dark ? "rgba(28,25,23,0.92)" : "rgba(255,255,255,0.95)",
  };
}

function svgGroupedDualBar(items, labelA, colorA, labelB, colorB, legendPos = "right") {
  if (!items || !items.length) return `<div class="muted" style="padding:50px;text-align:center">Grafik için veri bulunamadı.</div>`;
  const cp = dkChartPalette();
  const W = 540, H = 250, ml = 50, mr = 14, mt = 14, mb = 54;
  const cw = W - ml - mr, ch = H - mt - mb;
  const vals = items.flatMap((x) => [Number(x.a) || 0, Number(x.b) || 0, 0]);
  const maxV = Math.max(1, ...vals);
  const minV = Math.min(0, ...vals);
  const span = Math.max(1, maxV - minV);
  const yOf = (v) => mt + ((maxV - v) / span) * ch;
  const y0 = yOf(0);

  let svg = `<svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg">`;
  for (let i = 0; i <= 5; i++) {
    const v = minV + (span * i) / 5;
    const y = yOf(v);
    svg += `<line x1="${ml}" y1="${y.toFixed(1)}" x2="${W - mr}" y2="${y.toFixed(1)}" stroke="${cp.grid}" stroke-dasharray="3 3"/>`;
    svg += `<text x="${ml - 6}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="9.5" fill="${cp.muted}">${Math.round(v)}</text>`;
  }
  svg += `<line x1="${ml}" y1="${y0.toFixed(1)}" x2="${W - mr}" y2="${y0.toFixed(1)}" stroke="${cp.axis}" stroke-width="1.2"/>`;
  svg += `<line x1="${ml}" y1="${mt}" x2="${ml}" y2="${H - mb}" stroke="${cp.axis}" stroke-width="1"/>`;

  const step = cw / items.length;
  const bw = Math.min(22, Math.max(8, step * 0.32));
  items.forEach((it, idx) => {
    const cx = ml + idx * step + step / 2;
    const va = Number(it.a) || 0;
    const vb = Number(it.b) || 0;
    const ya = yOf(va), yb = yOf(vb);
    const ha = Math.max(1, Math.abs(y0 - ya)), hb = Math.max(1, Math.abs(y0 - yb));
    svg += `<rect x="${(cx - bw - 1.5).toFixed(1)}" y="${Math.min(ya, y0).toFixed(1)}" width="${bw.toFixed(1)}" height="${ha.toFixed(1)}" rx="2" fill="${colorA}"><title>${esc(it.label)} • ${esc(labelA)}: ${fmtNum(va, 0)}</title></rect>`;
    svg += `<rect x="${(cx + 1.5).toFixed(1)}" y="${Math.min(yb, y0).toFixed(1)}" width="${bw.toFixed(1)}" height="${hb.toFixed(1)}" rx="2" fill="${colorB}"><title>${esc(it.label)} • ${esc(labelB)}: ${fmtNum(vb, 0)}</title></rect>`;
    const shortLbl = it.label.length > 13 ? it.label.slice(0, 11) + "." : it.label;
    svg += `<text x="${cx.toFixed(1)}" y="${H - mb + 14}" text-anchor="end" transform="rotate(-24 ${cx.toFixed(1)} ${H - mb + 14})" font-size="9.5" fill="${cp.text}">${esc(shortLbl)}</text>`;
  });

  const lx = legendPos === "left" ? ml + 10 : W - mr - 112;
  svg += `<rect x="${lx}" y="${mt + 4}" width="104" height="36" rx="5" fill="${cp.legBg}" stroke="${cp.axis}" stroke-width="0.8"/>`;
  svg += `<rect x="${lx + 8}" y="${mt + 12}" width="12" height="7" rx="1.5" fill="${colorA}"/><text x="${lx + 25}" y="${mt + 19}" font-size="9.5" font-weight="700" fill="${cp.text}">${esc(labelA)}</text>`;
  svg += `<rect x="${lx + 8}" y="${mt + 25}" width="12" height="7" rx="1.5" fill="${colorB}"/><text x="${lx + 25}" y="${mt + 32}" font-size="9.5" font-weight="700" fill="${cp.text}">${esc(labelB)}</text>`;
  svg += `</svg>`;
  return svg;
}

function svgAreaLineChart(points) {
  if (!points || !points.length) return `<div class="muted" style="padding:50px;text-align:center">Trend verisi bulunamadı.</div>`;
  const cp = dkChartPalette();
  const W = 540, H = 250, ml = 50, mr = 18, mt = 14, mb = 54;
  const cw = W - ml - mr, ch = H - mt - mb;
  const maxV = Math.max(10, ...points.map((p) => Number(p.v) || 0)) * 1.08;
  const yOf = (v) => mt + ((maxV - v) / maxV) * ch;
  const xOf = (i) => (points.length === 1 ? ml + cw / 2 : ml + (i / (points.length - 1)) * cw);

  let svg = `<svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg">
    <defs><linearGradient id="tealAreaGrad" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#14B8A6" stop-opacity="0.34"/>
      <stop offset="100%" stop-color="#14B8A6" stop-opacity="0.02"/>
    </linearGradient></defs>`;
  for (let i = 0; i <= 5; i++) {
    const v = (maxV * i) / 5;
    const y = yOf(v);
    svg += `<line x1="${ml}" y1="${y.toFixed(1)}" x2="${W - mr}" y2="${y.toFixed(1)}" stroke="${cp.grid}" stroke-dasharray="3 3"/>`;
    svg += `<text x="${ml - 6}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="9.5" fill="${cp.muted}">${Math.round(v)}</text>`;
  }
  svg += `<line x1="${ml}" y1="${H - mb}" x2="${W - mr}" y2="${H - mb}" stroke="${cp.axis}" stroke-width="1"/>`;
  svg += `<line x1="${ml}" y1="${mt}" x2="${ml}" y2="${H - mb}" stroke="${cp.axis}" stroke-width="1"/>`;

  const pts = points.map((p, i) => [xOf(i), yOf(Number(p.v) || 0), p]);
  const lineD = pts.map(([x, y], i) => `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`).join(" ");
  const areaD = `${lineD} L${pts[pts.length - 1][0].toFixed(1)},${(H - mb).toFixed(1)} L${pts[0][0].toFixed(1)},${(H - mb).toFixed(1)} Z`;
  svg += `<path d="${areaD}" fill="url(#tealAreaGrad)"/>`;
  svg += `<path d="${lineD}" fill="none" stroke="#14B8A6" stroke-width="2.4" stroke-linejoin="round"/>`;

  const lblStep = Math.max(1, Math.ceil(points.length / 12));
  pts.forEach(([x, y, p], i) => {
    svg += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.6" fill="#14B8A6" stroke="${cp.bg}" stroke-width="1.2"><title>${esc(p.label)}: ${fmtTL(p.v)}</title></circle>`;
    if (i % lblStep === 0 || i === points.length - 1) {
      svg += `<text x="${x.toFixed(1)}" y="${H - mb + 14}" text-anchor="end" transform="rotate(-32 ${x.toFixed(1)} ${H - mb + 14})" font-size="9" fill="${cp.muted}">${esc(p.short || p.label)}</text>`;
    }
  });
  svg += `</svg>`;
  return svg;
}

function svgSingleColChart(items) {
  if (!items || !items.length) return `<div class="muted" style="padding:50px;text-align:center">Veri yok.</div>`;
  const cp = dkChartPalette();
  const W = 540, H = 250, ml = 42, mr = 16, mt = 20, mb = 44;
  const cw = W - ml - mr, ch = H - mt - mb;
  const maxV = Math.max(1, ...items.map((x) => Number(x.v) || 0)) * 1.15;
  const yOf = (v) => mt + ((maxV - v) / maxV) * ch;

  let svg = `<svg viewBox="0 0 ${W} ${H}" xmlns="http://www.w3.org/2000/svg">`;
  for (let i = 0; i <= 5; i++) {
    const v = (maxV * i) / 5;
    const y = yOf(v);
    svg += `<line x1="${ml}" y1="${y.toFixed(1)}" x2="${W - mr}" y2="${y.toFixed(1)}" stroke="${cp.grid}" stroke-dasharray="3 3"/>`;
    svg += `<text x="${ml - 6}" y="${(y + 3.5).toFixed(1)}" text-anchor="end" font-size="9.5" fill="${cp.muted}">${v.toFixed(1)}</text>`;
  }
  svg += `<line x1="${ml}" y1="${H - mb}" x2="${W - mr}" y2="${H - mb}" stroke="${cp.axis}" stroke-width="1"/>`;
  svg += `<line x1="${ml}" y1="${mt}" x2="${ml}" y2="${H - mb}" stroke="${cp.axis}" stroke-width="1"/>`;

  const step = cw / items.length;
  const bw = Math.min(72, step * 0.48);
  items.forEach((it, idx) => {
    const cx = ml + idx * step + step / 2;
    const v = Number(it.v) || 0;
    const y = yOf(v);
    const h = Math.max(2, H - mb - y);
    svg += `<rect x="${(cx - bw / 2).toFixed(1)}" y="${y.toFixed(1)}" width="${bw.toFixed(1)}" height="${h.toFixed(1)}" rx="3" fill="${it.color}"><title>${esc(it.label)}: ${v}</title></rect>`;
    svg += `<text x="${cx.toFixed(1)}" y="${(y - 5).toFixed(1)}" text-anchor="middle" font-size="11" font-weight="800" fill="${cp.text}">${v}</text>`;
    svg += `<text x="${cx.toFixed(1)}" y="${H - mb + 18}" text-anchor="middle" font-size="10.5" font-weight="700" fill="${cp.text}">${esc(it.label)}</text>`;
  });
  svg += `</svg>`;
  return svg;
}

// ============================================================================
// MASAÜSTÜ BİREBİR 81 İL ROTA HARİTASI (renderRouteMap YÜKSELTMESİ)
// ============================================================================
window.renderRouteMap = async function (container, stops, durum) {
  if (!container || !container.isConnected) return;
  if (container.id) S.maps[container.id] = { kind: "route", stops, durum };
  try {
    const paths = await loadGeoRadar();
    if (!container.isConnected) return;
    const dark = document.documentElement.getAttribute("data-theme") === "dark";
    const seaBg = dark ? "#131C26" : "#D8E8F4";
    const landBase = dark ? "#2B2521" : "#EFE7DA";
    const borderClr = dark ? "#574D45" : "#B8ABA0";
    const seaTxt = dark ? "#3E5469" : "#7A9BB5";
    const hlEdge = dark ? "#FFFFFF" : "#1C1917";
    const pillBg = dark ? "#1C1917" : "#FFFFFF";
    const pillTxt = dark ? "#FAF7F2" : "#1C1917";

    const nodes = [];
    (stops || []).forEach((st) => {
      const meta = S.meta && S.meta.cities_meta ? S.meta.cities_meta[st.il] : null;
      const coords = st.coords || (meta ? [meta.lat, meta.lon] : null);
      if (!coords) return;
      const last = nodes[nodes.length - 1];
      if (last && last.il === st.il) {
        if (st.durak_durumu === "Mevcut Konum") last.status = "Mevcut Konum";
        return;
      }
      nodes.push({ il: st.il, lat: coords[0], lon: coords[1], status: st.durak_durumu });
    });
    let cur = 0;
    nodes.forEach((n, i) => {
      if (n.status === "Tamamlandı" || n.status === "Mevcut Konum") cur = i;
    });
    if (durum === "Teslim Edildi") cur = Math.max(0, nodes.length - 1);

    const hl = {};
    nodes.forEach((n, i) => {
      if (i === 0) hl[n.il] = dark ? "#16A34A" : "#86EFAC";
      else if (i === nodes.length - 1) hl[n.il] = dark ? "#9F1239" : "#FDA4AF";
      else hl[n.il] = dark ? "#52321E" : "#FDE68A";
    });
    if (nodes[cur] && durum !== "Teslim Edildi") {
      hl[nodes[cur].il] = dark ? "#EA580C" : "#FDBA74";
    }

    let svg = `<svg viewBox="0 0 ${RMAP_W} ${RMAP_H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Türkiye 81 İl Rota Haritası">`;
    svg += `<rect width="${RMAP_W}" height="${RMAP_H}" fill="${seaBg}"/>`;
    svg += `<text x="${rProjX(34.5).toFixed(1)}" y="${rProjY(42.32).toFixed(1)}" text-anchor="middle" font-size="11.5" font-weight="700" letter-spacing="1.2" fill="${seaTxt}" opacity="0.74">KARADENİZ</text>`;
    svg += `<text x="${rProjX(32.5).toFixed(1)}" y="${rProjY(35.62).toFixed(1)}" text-anchor="middle" font-size="11.5" font-weight="700" letter-spacing="1.2" fill="${seaTxt}" opacity="0.74">AKDENİZ</text>`;
    svg += `<text x="${rProjX(25.95).toFixed(1)}" y="${rProjY(39.45).toFixed(1)}" text-anchor="middle" font-size="11" font-weight="700" letter-spacing="1.2" fill="${seaTxt}" opacity="0.74">EGE</text>`;

    const hlPaths = [];
    paths.forEach((p) => {
      if (hl[p.name]) hlPaths.push({ p, fc: hl[p.name] });
      else svg += `<path d="${p.d}" fill="${landBase}" stroke="${borderClr}" stroke-width="0.75"><title>${esc(p.plaka)} ${esc(p.name)}</title></path>`;
    });
    hlPaths.forEach(({ p, fc }) => {
      svg += `<path d="${p.d}" fill="${fc}" stroke="${hlEdge}" stroke-width="1.8" stroke-linejoin="round"><title>${esc(p.plaka)} ${esc(p.name)}</title></path>`;
    });

    for (let i = 0; i < nodes.length - 1; i++) {
      const a = nodes[i], b = nodes[i + 1];
      const done = i < cur || durum === "Teslim Edildi";
      const dPath = curvedRadarArcPath(a.lon, a.lat, b.lon, b.lat, 0.12);
      svg += `<path d="${dPath}" fill="none" stroke="${done ? "#16A34A" : "#EA580C"}" stroke-width="${done ? 3.5 : 3}" ${done ? "" : 'stroke-dasharray="9 6"'} stroke-linecap="round"/>`;
    }

    const placed = [];
    nodes.forEach((n, i) => {
      const x = rProjX(n.lon), y = rProjY(n.lat);
      const isCur = i === cur && durum !== "Teslim Edildi";
      const fill = isCur ? "#EA580C" : i === 0 ? "#16A34A" : i === nodes.length - 1 ? "#E11D48" : i < cur ? "#16A34A" : "#78716C";
      if (isCur) {
        svg += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="15" fill="none" stroke="#FFFFFF" stroke-width="2.2" opacity="0.85"/>`;
      }
      svg += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${isCur ? 7.5 : 5.5}" fill="${fill}" stroke="#FFFFFF" stroke-width="1.8"/>`;
      const lbl = isCur ? `• ${n.il} (Mevcut)` : i === nodes.length - 1 ? `${n.il} (Varış)` : i === 0 ? `${n.il} (Çıkış)` : n.il;
      const bw = Math.max(54, lbl.length * 7.2 + 14), bh = 21;
      let lx = Math.max(bw / 2 + 8, Math.min(RMAP_W - bw / 2 - 8, x));
      let ly = y + (isCur ? -24 : i % 2 === 0 ? -22 : 24);
      for (let t = 0; t < 6; t++) {
        const clash = placed.some((b) => Math.abs(lx - b.x) < (bw + b.w) / 2 + 4 && Math.abs(ly - b.y) < bh + 4);
        if (!clash) break;
        ly += t % 2 === 0 ? 25 : -50;
        if (ly < 18) ly = y + 26 + t * 12;
        if (ly > RMAP_H - 18) ly = y - 26 - t * 12;
      }
      placed.push({ x: lx, y: ly, w: bw, h: bh });
      svg += `<rect x="${(lx - bw / 2).toFixed(1)}" y="${(ly - bh / 2).toFixed(1)}" width="${bw.toFixed(1)}" height="${bh}" rx="5" fill="${pillBg}" fill-opacity="0.92" stroke="${isCur ? "#EA580C" : borderClr}" stroke-width="${isCur ? 1.5 : 0.9}"/>`;
      svg += `<text x="${lx.toFixed(1)}" y="${(ly + 4).toFixed(1)}" text-anchor="middle" font-size="11" font-weight="700" fill="${pillTxt}">${esc(lbl)}</text>`;
    });
    svg += `</svg>`;
    container.innerHTML =
      svg +
      `<div class="radar-legend" style="grid-template-columns:1fr;gap:3px">
        <span><i style="display:inline-block;width:16px;height:3px;background:#16A34A;border-radius:2px"></i>Tamamlanan Etap</span>
        <span><i style="display:inline-block;width:16px;border-top:2.5px dashed #EA580C"></i>Kalan Etap</span>
        <span><i class="rleg-dot" style="background:#EA580C"></i>Mevcut Konum</span>
      </div>`;
  } catch (_e) {
    container.innerHTML = `<div class="muted" style="padding:30px;text-align:center">Harita yüklenemedi.</div>`;
  }
};

// Tema değişince aktif SVG grafiklerini de yeniden çiz
const _origRerenderMaps = rerenderVisibleMaps;
window.rerenderVisibleMaps = function () {
  _origRerenderMaps();
  if (S.page === "period_reports" && S.prLast) renderPeriodCharts(S.prLast);
  if (S.page === "analytics" && S.an) anRender(S.anCurTab || "risk");
};

// ============================================================================
// 1. LOJİSTİK TAKVİMİ & ARAÇ BAKIM PLANI (Screenshot 1)
// ============================================================================
PAGES.calendar = async (root) => {
  $("page-title").textContent = "Lojistik Takvimi & Araç Bakım Planı";
  $("page-sub").textContent = "Aylık ETA takvimi, sefer kalkışları ve yaklaşan muayene/sigorta/bakım hatırlatmaları";
  const d = await api("/api/calendar");
  if (!root.isConnected) return;
  const now = new Date();
  const todayIso = now.toISOString().slice(0, 10);

  const evMap = {};
  (d.eta_events || []).forEach((s) => {
    (evMap[s.date] = evMap[s.date] || []).push({
      kind: "eta",
      tur: "📦 Kargo ETA",
      ref: s.takip_no,
      detay: `${s.gonderici_il} → ${s.alici_il} (${s.alici_ad})`,
      durum: s.durum,
    });
  });
  (d.voyages || []).forEach((vg) => {
    const dt = (vg.kalkis_zamani || vg.olusturma_zamani || "").slice(0, 10);
    if (dt.length === 10) {
      (evMap[dt] = evMap[dt] || []).push({
        kind: "voy",
        tur: "🚛 Sefer",
        ref: vg.sefer_no,
        detay: `${vg.cikis_il} → ${vg.hedef_il} (${vg.arac_plaka})`,
        durum: vg.durum,
      });
    }
  });
  (d.vehicles || []).forEach((v) => {
    [
      ["muayene_tarihi", "🔧 Muayene"],
      ["sigorta_bitis", "🛡️ Sigorta"],
      ["sonraki_bakim_tarihi", "🔧 Bakım"],
    ].forEach(([col, lbl]) => {
      const dt = (v[col] || "").slice(0, 10);
      if (dt.length === 10) {
        (evMap[dt] = evMap[dt] || []).push({
          kind: "mnt",
          tur: lbl,
          ref: v.plaka,
          detay: `${v.arac_tipi} • ${v.bagli_sube}`,
          durum: v.durum,
        });
      }
    });
  });

  S.cal = {
    year: now.getFullYear(),
    month: now.getMonth() + 1,
    selectedIso: todayIso,
    todayIso,
    evMap,
    vehicles: d.vehicles || [],
  };

  const remCnt = (d.vehicle_reminders || []).length;
  const critCnt = d.crit_count || 0;
  const vehOptions = S.cal.vehicles.map((v) => `<option value="${v.id}">${esc(v.plaka)} (${esc(v.arac_tipi)})</option>`).join("");

  root.innerHTML = `
    <div class="dk-alert-bar" style="${critCnt > 0 ? "" : "border-color:var(--border);background:var(--card);color:var(--accent)"}">
      <span>📅 &nbsp;Lojistik Ajanda &amp; Filo Bakım Takibi &nbsp;•&nbsp; Önümüzdeki 30 günde ${remCnt} araç bakım/muayene/sigorta kaydı (${critCnt} kritik)</span>
    </div>
    <div class="split-13-9">
      <div class="dk-card" style="margin-bottom:0">
        <div class="cal-hdr">
          <div id="cal-month-lbl" class="cal-month"></div>
          <div class="row gap">
            <button class="btn btn-sm btn-ghost" onclick="calShift(-1)">◀ Önceki</button>
            <button class="btn btn-sm btn-primary" onclick="calGoToday()">Bugün</button>
            <button class="btn btn-sm btn-ghost" onclick="calShift(1)">Sonraki ▶</button>
          </div>
        </div>
        <div class="cal-weekdays">${DK_WEEKDAYS.map((w) => `<div>${w}</div>`).join("")}</div>
        <div id="cal-grid" class="cal-grid"></div>
        <div class="cal-leg">📦 Tahmini Teslimat (ETA) &nbsp;•&nbsp; 🚛 Sefer Kalkışı &nbsp;•&nbsp; 🔧 Araç Muayene / Sigorta / Bakım</div>
      </div>

      <div style="display:flex;flex-direction:column;gap:10px;min-width:0">
        <div class="dk-card" style="margin-bottom:0;flex:1;display:flex;flex-direction:column">
          <div id="cal-day-ttl" style="font-size:13.5px;font-weight:800;color:var(--accent);margin-bottom:8px"></div>
          <div class="dk-tbl-wrap" style="max-height:310px;flex:1">
            <table class="dk-tbl">
              <thead><tr><th>Tür</th><th>Takip / Plaka</th><th>Açıklama / Güzergâh</th><th>Durum</th></tr></thead>
              <tbody id="cal-day-body"></tbody>
            </table>
          </div>
        </div>

        <div class="dk-card" style="margin-bottom:0">
          <div style="font-size:13px;font-weight:800;color:var(--teal);margin-bottom:6px">🔧 &nbsp;Araç Muayene, Sigorta &amp; Bakım Tarih Planlayıcı</div>
          <label>Araç Seçiniz</label>
          ${dkSel("cal-veh-sel", vehOptions || '<option value="">Araç Yok</option>', 'onchange="calLoadVehDates()"')}
          <div class="form-grid-2 mt6">
            <div><label>TÜVTÜRK Muayene (GG.AA.YYYY)</label><input id="cal-muay" placeholder="GG.AA.YYYY"/></div>
            <div><label>Sigorta Bitiş (GG.AA.YYYY)</label><input id="cal-sig" placeholder="GG.AA.YYYY"/></div>
            <div><label>Sonraki Periyodik Bakım (GG.AA.YYYY)</label><input id="cal-bak" placeholder="GG.AA.YYYY"/></div>
            <div style="display:flex;align-items:flex-end"><button class="btn btn-success btn-full" onclick="calSaveMaint()">💾 Tarihleri Kaydet</button></div>
          </div>
        </div>
      </div>
    </div>`;

  calDrawMonth();
  calLoadVehDates();
};

function calDrawMonth() {
  const st = S.cal;
  if (!st || !$("cal-grid")) return;
  $("cal-month-lbl").textContent = `📅 ${DK_MONTHS[st.month]} ${st.year}`;
  const first = new Date(st.year, st.month - 1, 1);
  const startDow = (first.getDay() + 6) % 7; // Pzt=0
  const startDate = new Date(st.year, st.month - 1, 1 - startDow);
  const p2 = (n) => String(n).padStart(2, "0");

  let html = "";
  for (let i = 0; i < 42; i++) {
    const dt = new Date(startDate.getFullYear(), startDate.getMonth(), startDate.getDate() + i);
    const iso = `${dt.getFullYear()}-${p2(dt.getMonth() + 1)}-${p2(dt.getDate())}`;
    const inMo = dt.getMonth() + 1 === st.month;
    const evs = st.evMap[iso] || [];
    const nEta = evs.filter((e) => e.kind === "eta").length;
    const nVoy = evs.filter((e) => e.kind === "voy").length;
    const nMnt = evs.filter((e) => e.kind === "mnt").length;
    const badges = [nEta ? `📦${nEta}` : "", nVoy ? `🚛${nVoy}` : "", nMnt ? `🔧${nMnt}` : ""].filter(Boolean).join(" ");
    const cls = ["cal-cell", !inMo ? "off" : "", nMnt > 0 ? "has-mnt" : "", iso === st.todayIso ? "today" : "", iso === st.selectedIso ? "sel" : ""].filter(Boolean).join(" ");
    html += `<button type="button" class="${cls}" onclick="calSelectDay('${iso}')"><span class="cal-day-num">${dt.getDate()}</span><span class="cal-badges">${badges || "&nbsp;"}</span></button>`;
  }
  $("cal-grid").innerHTML = html;
  calShowDayDetails(st.selectedIso);
}
function calSelectDay(iso) {
  if (!S.cal) return;
  S.cal.selectedIso = iso;
  calDrawMonth();
}
function calShift(delta) {
  if (!S.cal) return;
  let m = S.cal.month + delta, y = S.cal.year;
  if (m < 1) { m = 12; y--; } else if (m > 12) { m = 1; y++; }
  S.cal.year = y;
  S.cal.month = m;
  S.cal.selectedIso = `${y}-${String(m).padStart(2, "0")}-01`;
  calDrawMonth();
}
function calGoToday() {
  if (!S.cal) return;
  const n = new Date();
  S.cal.year = n.getFullYear();
  S.cal.month = n.getMonth() + 1;
  S.cal.selectedIso = S.cal.todayIso;
  calDrawMonth();
}
function calShowDayDetails(iso) {
  const st = S.cal;
  if (!st || !$("cal-day-body")) return;
  const items = st.evMap[iso] || [];
  $("cal-day-ttl").textContent = `📌 ${isoDateToTr(iso)} Günü Görev ve Kargoları (${items.length} kayıt)`;
  $("cal-day-body").innerHTML =
    items
      .map((it) => {
        const cls = it.kind === "mnt" ? "dk-row-delayed" : it.kind === "voy" ? "dk-row-olive" : it.durum === "Teslim Edildi" ? "dk-row-green" : "";
        const dbl = it.kind === "eta" ? `ondblclick="openTrackingFor('${esc(it.ref)}')" onclick="openTrackingFor('${esc(it.ref)}')"` : "";
        return `<tr class="${cls}" ${dbl}><td>${esc(it.tur)}</td><td><b>${esc(it.ref)}</b></td><td>${esc(it.detay)}</td><td>${esc(it.durum)}</td></tr>`;
      })
      .join("") || `<tr><td colspan="4" class="muted" style="text-align:center;padding:24px">Bu gün için planlı kayıt yok.</td></tr>`;
}
function calLoadVehDates() {
  const st = S.cal;
  if (!st || !$("cal-veh-sel")) return;
  const v = st.vehicles.find((x) => String(x.id) === $("cal-veh-sel").value);
  if (!v) return;
  $("cal-muay").value = isoDateToTr(v.muayene_tarihi || "");
  $("cal-sig").value = isoDateToTr(v.sigorta_bitis || "");
  $("cal-bak").value = isoDateToTr(v.sonraki_bakim_tarihi || "");
}
async function calSaveMaint() {
  const vid = $("cal-veh-sel").value;
  if (!vid) return;
  try {
    await api(`/api/fleet/${vid}/maintenance`, {
      method: "PUT",
      body: {
        muayene_tarihi: trDateToIso($("cal-muay").value),
        sigorta_tarihi: trDateToIso($("cal-sig").value),
        sonraki_bakim_tarihi: trDateToIso($("cal-bak").value),
      },
    });
    toast("✔ Araç bakım/muayene/sigorta tarihleri takvime işlendi.");
    goPage("calendar");
  } catch (e) {
    toast("⚠ " + e.message, 4000);
  }
}

// ============================================================================
// 2. DÖNEMSEL & BÖLGESEL RAPOR MERKEZİ (Screenshot 2)
// ============================================================================
PAGES.period_reports = async (root) => {
  $("page-title").textContent = "Dönemsel & Bölgesel Rapor Merkezi";
  $("page-sub").textContent = "Tarih aralığı, 7 coğrafi bölge ve ödeme türüne göre finansal & operasyonel raporlar";
  const today = new Date().toISOString().slice(0, 10);
  const past60 = new Date(Date.now() - 60 * 864e5).toISOString().slice(0, 10);
  root.innerHTML = `
    <div class="dk-card">
      <div class="row gap wrap" style="margin-bottom:8px">
        <span class="sm" style="font-weight:700">Başlangıç:</span>
        <input id="pr-s" type="text" value="${isoDateToTr(past60)}" style="width:118px"/>
        <span class="sm" style="font-weight:700">Bitiş:</span>
        <input id="pr-e" type="text" value="${isoDateToTr(today)}" style="width:118px"/>
        <span class="sm" style="font-weight:700">Bölge:</span>
        <div style="width:180px">${dkSel("pr-r", `<option>Tüm Bölgeler</option>${opts(S.meta.regions)}`, 'onchange="runPeriod()"')}</div>
        <span class="sm" style="font-weight:700">Ödeme:</span>
        <div style="width:165px">${dkSel("pr-p", `<option>Tümü</option>${opts(S.meta.payment_types)}`, 'onchange="runPeriod()"')}</div>
        <div style="margin-left:auto"><button class="btn btn-primary" onclick="runPeriod()">▼ Raporla</button></div>
      </div>
      <div class="row-between">
        <div class="row gap wrap">
          <button class="btn btn-sm btn-ghost" onclick="prPreset(7)">Son 7 Gün</button>
          <button class="btn btn-sm btn-ghost" onclick="prPreset(30)">Son 30 Gün</button>
          <button class="btn btn-sm btn-ghost" onclick="prPreset(60)">Son 60 Gün</button>
          <button class="btn btn-sm btn-ghost" onclick="prPreset(3650)">Tüm Zamanlar</button>
        </div>
        <div class="row gap wrap">
          <button class="btn btn-sm btn-purple" onclick="prExport('pdf')">📄 Dönemsel PDF Raporu</button>
          <button class="btn btn-sm btn-teal" onclick="prExport('xlsx')">📗 Excel Çıktısı</button>
        </div>
      </div>
    </div>
    <div id="pr-out"><div class="muted" style="padding:30px;text-align:center">⏳ Rapor hesaplanıyor...</div></div>`;
  runPeriod();
};

function prPreset(days) {
  const today = new Date().toISOString().slice(0, 10);
  const start = days >= 3650 ? "2020-01-01" : new Date(Date.now() - days * 864e5).toISOString().slice(0, 10);
  $("pr-s").value = isoDateToTr(start);
  $("pr-e").value = isoDateToTr(today);
  runPeriod();
}
function prQueryParams() {
  return new URLSearchParams({
    start_date: trDateToIso($("pr-s").value),
    end_date: trDateToIso($("pr-e").value),
    region: $("pr-r").value,
    payment: $("pr-p").value,
  });
}
function prExport(kind) {
  downloadFile(`/api/reports/period.${kind}?${prQueryParams()}`);
}
function renderPeriodCharts(d) {
  const c1 = $("pr-chart-reg"), c2 = $("pr-chart-day");
  if (c1) {
    c1.innerHTML = svgGroupedDualBar(
      (d.regions || []).map((r) => ({ label: r.bolge, a: r.ciro, b: r.net_kar })),
      "Brüt Ciro", "#EA580C", "Net Kâr", "#16A34A", "right"
    );
  }
  if (c2) {
    c2.innerHTML = svgAreaLineChart(
      (d.daily_trend || []).map((t) => ({ label: t.tarih, short: (t.tarih || "").slice(5), v: t.ciro }))
    );
  }
}
window.runPeriod = async function () {
  const d = await api(`/api/reports/period?${prQueryParams()}`);
  if (!$("pr-out")) return;
  S.prLast = d;
  const kdvOran = Math.round(d.kdv_orani || 20);
  $("pr-out").innerHTML = `
    <div class="dk-kpi-grid dk-kpi-6">
      ${dkKpi("Dönem Gönderi", d.toplam_gonderi, `${d.teslim_edilen} teslim edildi`, "#EA580C")}
      ${dkKpi("Brüt Ciro", fmtTL(d.brut_ciro), `Matrah: ${fmtTL(d.matrah_toplam)}`, "#0D9488")}
      ${dkKpi(`%${kdvOran} KDV`, fmtTL(d.kdv_toplam), `Maliyet: ${fmtTL(d.maliyet_toplam)}`, "#8B5CF6")}
      ${dkKpi("Tahmini Net Kâr", fmtTL(d.net_kar), `Net Marj: %${fmtNum(d.kar_marji)}`, "#16A34A", d.net_kar >= 0 ? "#16A34A" : "#E11D48")}
      ${dkKpi("Zamanında SLA", `%${fmtNum(d.sla_yuzde)}`, `${d.gecikmis_sayisi} aktif gecikmiş`, "#F59E0B")}
      ${dkKpi("İade / Hasar", `%${fmtNum(d.iade_orani)}`, `${d.hasar_sayisi} hasar kaydı`, "#E11D48")}
    </div>
    <div class="grid-2 mb12">
      <div class="svg-chart-card"><div class="svg-chart-title">7 Coğrafi Bölge Bazlı Ciro ve Net Kâr (TL)</div><div id="pr-chart-reg" class="svg-chart-box"></div></div>
      <div class="svg-chart-card"><div class="svg-chart-title">Dönemsel Günlük Ciro Trendi (TL)</div><div id="pr-chart-day" class="svg-chart-box"></div></div>
    </div>
    <div class="dk-tbl-wrap" style="max-height:320px">
      <table class="dk-tbl">
        <thead><tr><th>Takip No</th><th>Tarih</th><th>Güzergâh</th><th>Varış Bölgesi</th><th>Durum</th><th>Ödeme</th><th>Ücret</th></tr></thead>
        <tbody>
          ${(d.shipments || [])
            .map(
              (s) => `<tr class="${s.is_delayed ? "dk-row-delayed" : s.durum === "Teslim Edildi" ? "" : ""}" onclick="openTrackingFor('${esc(s.takip_no)}')">
                <td><b>${esc(s.takip_no)}</b></td>
                <td>${esc(s.olusturma_tr || s.olusturma_zamani || "-")}</td>
                <td>${esc(s.gonderici_il)} → ${esc(s.alici_il)}</td>
                <td>${esc(s.varis_bolge || "-")}</td>
                <td>${esc(s.durum)}</td>
                <td>${esc(s.odeme_turu)}</td>
                <td><b>${esc(s.ucret_tr || fmtTL(s.ucret))}</b></td>
              </tr>`
            )
            .join("") || `<tr><td colspan="7" class="muted" style="text-align:center;padding:20px">Seçili filtrelerde gönderi bulunamadı.</td></tr>`}
        </tbody>
      </table>
    </div>`;
  renderPeriodCharts(d);
};

// ============================================================================
// 3. YENİ KARGO OLUŞTUR (Screenshots 3 & 4)
// ============================================================================
PAGES.new_shipment = async (root) => {
  $("page-title").textContent = "Yeni Kargo Oluştur";
  $("page-sub").textContent = "81 il Haversine mesafe, otomatik takip numarası, tarife ve araç kapasite kontrolü";
  const [fl, corp, nxt] = await Promise.all([
    api("/api/fleet"),
    api("/api/corporate").catch(() => ({ items: [] })),
    api("/api/shipments/next-tracking"),
  ]);
  if (!root.isConnected) return;
  const c = S.meta.cities_sorted;
  S.corpList = corp.items || [];
  S.nsVehs = fl.vehicles || [];
  const vehOptsHtml =
    `<option value="">— Araç Seçilmedi —</option>` +
    S.nsVehs
      .map(
        (v) =>
          `<option value="${esc(v.plaka)}">${esc(v.plaka)} [${esc(v.durum)} • ${Math.round(v.mevcut_agirlik_kg || 0)}/${Math.round(v.max_agirlik_kg || 0)} kg]</option>`
      )
      .join("");

  root.innerHTML = `
    <div class="ns-excel-bar">
      <b style="color:var(--accent)">📥 &nbsp;Toplu Gönderi Girişi (Excel)</b>
      <div class="row gap wrap">
        <button class="btn btn-sm btn-ghost" onclick="downloadFile('/api/shipments/excel-template')">⬇ Excel Şablonu İndir (.xlsx)</button>
        <button class="btn btn-sm btn-success" onclick="$('ns-xls-file').click()">⬆ Excel'den Toplu Kargo Yükle</button>
        <input id="ns-xls-file" type="file" accept=".xlsx" class="hidden" onchange="nsImportExcel(this)"/>
      </div>
    </div>

    <div class="grid-2">
      <div class="dk-card" style="margin-bottom:0">
        <div class="ns-sec-title" style="color:var(--accent)">📤 Gönderici Bilgileri</div>
        <label style="color:var(--teal)">Kurumsal Cari Müşteri (Otomatik İndirimli Tarife)</label>
        ${dkSel(
          "ns-corp",
          `<option value="">Bireysel / Standart Müşteri (İndirimsiz)</option>` +
            S.corpList.map((x) => `<option value="${x.id}">${esc(x.firma_adi)} (%${fmtNum(x.indirim_orani)} indirim)</option>`).join(""),
          'onchange="nsApplyCorp()"'
        )}
        <label>Ad Soyad / Firma Adı *</label>
        <input id="ns-gad" placeholder="Örn. Atlas Teknoloji Ltd."/>
        <label>Telefon Numarası *</label>
        <input id="ns-gtel" type="tel" placeholder="Örn. 0532 123 45 67"/>
        <div class="form-grid-2">
          <div><label>Çıkış İli *</label>${dkSel("ns-gil", opts(c, "İstanbul"), 'onchange="nsFee()"')}</div>
          <div><label>Çıkış İlçesi *</label><input id="ns-gilce" value="Kadıköy"/></div>
        </div>
        <label>Açık Adres *</label>
        <input id="ns-gadr" placeholder="Mahalle, cadde, bina ve kapı no"/>
      </div>

      <div class="dk-card" style="margin-bottom:0">
        <div class="ns-sec-title" style="color:var(--success)">📥 Alıcı Bilgileri</div>
        <label>Ad Soyad / Firma Adı *</label>
        <input id="ns-aad" placeholder="Örn. Ayşe Demir"/>
        <label>Telefon Numarası *</label>
        <input id="ns-atel" type="tel" placeholder="Örn. 0533 987 65 43"/>
        <div class="form-grid-2">
          <div><label>Varış İli *</label>${dkSel("ns-ail", opts(c, "Ankara"), 'onchange="nsFee()"')}</div>
          <div><label>Varış İlçesi *</label><input id="ns-ailce" value="Çankaya"/></div>
        </div>
        <label>Açık Adres *</label>
        <input id="ns-aadr" placeholder="Mahalle, cadde, bina ve kapı no"/>
      </div>
    </div>

    <div class="grid-2 mt10">
      <div class="dk-card" style="margin-bottom:0">
        <div class="ns-sec-title">📦 Paket, Özel Seçenekler ve Ödeme</div>
        <div class="form-grid-2">
          <div><label>Ağırlık (kg) *</label><input id="ns-kg" type="number" step="0.1" value="5.0" oninput="debounce('nsf',220,nsFee)"/></div>
          <div><label>Desi *</label><input id="ns-ds" type="number" step="0.1" value="6.0" oninput="debounce('nsf',220,nsFee)"/></div>
        </div>
        <div class="ns-desi-row">
          <span class="sm muted" style="font-weight:700">Desi Hesapla (cm):</span>
          <input id="ns-en" type="number" placeholder="En"/>
          <input id="ns-boy" type="number" placeholder="Boy"/>
          <input id="ns-yuk" type="number" placeholder="Yük."/>
          <button type="button" class="btn btn-sm btn-primary" style="margin-left:auto" onclick="nsCalcDesiInline()">Hesapla</button>
        </div>
        <label class="mt10">Özel Taşıma Etiketleri</label>
        <div class="ns-tags-grid">
          <label class="inline-chk"><input id="ns-fr" type="checkbox" onchange="nsFee()"/> Kırılabilir (+45 ₺)</label>
          <label class="inline-chk"><input id="ns-cc" type="checkbox" onchange="nsFee()"/> Soğuk Zincir (+120 ₺)</label>
          <label class="inline-chk"><input id="ns-ex" type="checkbox" onchange="nsFee()"/> Ekspres / Acil (+90 ₺)</label>
          <label class="inline-chk"><input id="ns-se" type="checkbox" onchange="nsFee()"/> Hassas / Sıvı (+35 ₺)</label>
        </div>
        <div class="form-grid-2">
          <div><label>Ödeme Türü *</label>${dkSel("ns-pay", opts(S.meta.payment_types, "Gönderici Ödemeli"), 'onchange="nsFee()"', "ns-pay-orange")}</div>
          <div><label style="color:var(--accent)">Kapıda Ödeme Ürün Bedeli (₺)</label><input id="ns-cod" type="number" value="0"/></div>
        </div>
        <label>Özel Taşıma Notu</label>
        <input id="ns-not" placeholder="Örn. Teslimattan önce alıcıyı arayınız"/>
      </div>

      <div class="dk-card" style="margin-bottom:0">
        <div class="ns-sec-title">🚛 Sevk Planı, Filo Atama ve Tarife Özeti</div>
        <label>Otomatik Takip Numarası</label>
        <div class="row gap">
          <input id="ns-tn" value="${esc(nxt.takip_no)}" style="font-weight:800;flex:1"/>
          <button type="button" class="btn btn-primary" onclick="nsNextTracking()">↻ Yeni Kod</button>
        </div>
        <label>Atanacak Araç (Filo Durumu &amp; Yük) *</label>
        ${dkSel("ns-pl", vehOptsHtml, 'onchange="nsSyncCourier()"')}
        <label>Sorumlu Kurye *</label>
        ${dkSel("ns-ky", `<option value="">— Seçiniz —</option>${opts((fl.couriers || []).map((x) => x.ad_soyad))}`)}
        <div class="form-grid-2">
          <div><label>Planlanan Kalkış (GG.AA.YYYY SS:DD) *</label><input id="ns-dep" value="${fmtNowTr()}"/></div>
          <div><label>Tahmini Teslimat (GG.AA.YYYY SS:DD) *</label><input id="ns-eta" value=""/></div>
        </div>
        <div id="ns-fee-box" class="ns-fee-box">
          <div class="ns-fee-total">Otomatik Kargo Ücreti: Hesaplanıyor...</div>
        </div>
      </div>
    </div>

    <div id="ns-err" class="err-msg"></div>
    <div class="row-between mt10">
      <div class="row gap wrap">
        <button class="btn btn-success btn-lg" onclick="createShipment(false)">☑ Kargoyu Kaydet &amp; Oluştur</button>
        <button class="btn btn-primary btn-lg" onclick="createShipment(true)">📄 Kaydet ve PDF Etiket Oluştur</button>
      </div>
      <button class="btn btn-ghost" onclick="goPage('new_shipment')">🧹 Formu Temizle</button>
    </div>`;

  // İlk müsait aracı otomatik seç
  const firstAvail = S.nsVehs.find((v) => v.durum !== "Bakımda");
  if (firstAvail && $("ns-pl")) {
    $("ns-pl").value = firstAvail.plaka;
    nsSyncCourier();
  }
  if ($("ns-ky") && !$("ns-ky").value && (fl.couriers || []).length) {
    $("ns-ky").value = fl.couriers[0].ad_soyad;
  }
  nsFee();
};

function nsApplyCorp() {
  const cid = $("ns-corp") ? $("ns-corp").value : "";
  const c = (S.corpList || []).find((x) => String(x.id) === cid);
  if (c) {
    $("ns-gad").value = c.firma_adi || "";
    $("ns-gtel").value = c.telefon || "";
    if (c.il) $("ns-gil").value = c.il;
    $("ns-gilce").value = c.ilce || "Merkez";
    $("ns-gadr").value = c.adres || "";
  }
  nsFee();
}
function nsSyncCourier() {
  const pl = $("ns-pl") ? $("ns-pl").value : "";
  const v = (S.nsVehs || []).find((x) => x.plaka === pl);
  if (v && v.varsayilan_kurye && $("ns-ky")) $("ns-ky").value = v.varsayilan_kurye;
}
function nsCalcDesiInline() {
  const en = +$("ns-en").value || 0, boy = +$("ns-boy").value || 0, yuk = +$("ns-yuk").value || 0;
  if (en <= 0 || boy <= 0 || yuk <= 0) return toast("⚠ En, Boy ve Yükseklik (cm) değerlerini giriniz.");
  const ds = Math.max(0.5, (en * boy * yuk) / 3000);
  $("ns-ds").value = ds.toFixed(1);
  nsFee();
}
async function nsNextTracking() {
  try {
    const r = await api("/api/shipments/next-tracking");
    if ($("ns-tn")) $("ns-tn").value = r.takip_no;
  } catch (e) {
    toast("⚠ " + e.message);
  }
}
async function nsImportExcel(input) {
  const f = input.files && input.files[0];
  if (!f) return;
  input.value = "";
  const fd = new FormData();
  fd.append("file", f);
  try {
    toast("⏳ Excel kargoları aktarılıyor...");
    const res = await fetch("/api/shipments/import-excel", { method: "POST", headers: { Authorization: `Bearer ${S.token}` }, body: fd });
    const d = await res.json();
    if (!res.ok) throw new Error(d.detail || "Aktarım başarısız");
    toast(`✔ ${d.imported} kargo Excel'den başarıyla oluşturuldu.`, 4200);
    goPage("operations");
  } catch (e) {
    toast("⚠ " + e.message, 4500);
  }
}
window.nsFee = async function () {
  if (!$("ns-fee-box")) return;
  try {
    const cid = $("ns-corp") ? $("ns-corp").value : "";
    const corp = (S.corpList || []).find((x) => String(x.id) === cid);
    const kg = Math.max(0.1, +$("ns-kg").value || 1);
    const ds = Math.max(0.5, +$("ns-ds").value || 1);
    const r = await api("/api/calculator/desi", {
      method: "POST",
      auth: false,
      body: {
        origin: $("ns-gil").value,
        dest: $("ns-ail").value,
        width_cm: Math.cbrt(ds * 3000),
        length_cm: Math.cbrt(ds * 3000),
        height_cm: Math.cbrt(ds * 3000),
        weight_kg: kg,
        payment_type: $("ns-pay").value,
        fragile: $("ns-fr").checked,
        cold_chain: $("ns-cc").checked,
        express: $("ns-ex").checked,
        sensitive: $("ns-se").checked,
        discount_pct: corp ? corp.indirim_orani : 0,
      },
    });
    if ($("ns-dep") && r.dep_tr) $("ns-dep").value = r.dep_tr;
    if ($("ns-eta") && r.eta_tr) $("ns-eta").value = r.eta_tr;
    const stops = r.stops_preview || [];
    $("ns-fee-box").innerHTML = `
      <div class="ns-fee-total">Otomatik Kargo Ücreti: ${esc(r.toplam_tr)}</div>
      <div class="sm muted mt6">Mesafe: ${fmtNum(r.mesafe_km, 0)} km &nbsp;•&nbsp; Ücretlendirilen: ${fmtNum(Math.max(kg, ds), 1)} kg/desi${(r.indirim_tutari || 0) > 0 ? ` &nbsp;•&nbsp; İndirim: -${fmtTL(r.indirim_tutari)}` : ""}</div>
      <div class="sm muted">Baz: ${fmtTL(r.baz_ucret)} + Ağırlık/Desi: ${fmtTL(r.agirlik_ucreti)} + Mesafe: ${fmtTL(r.mesafe_ucreti)} + Ek Hizmet: ${fmtTL(r.ek_hizmet)}</div>
      ${stops.length ? `<div class="sm mt6"><b>İstikamet (${stops.length} Durak):</b> ${esc(stops.join(" → "))}</div>` : ""}`;
  } catch (_e) {}
};
window.createShipment = async function (alsoPdf = false) {
  $("ns-err").textContent = "";
  try {
    const r = await api("/api/shipments", {
      method: "POST",
      body: {
        takip_no: $("ns-tn") ? $("ns-tn").value.trim() : "",
        gonderici_ad: $("ns-gad").value,
        gonderici_tel: $("ns-gtel").value,
        gonderici_il: $("ns-gil").value,
        gonderici_ilce: $("ns-gilce").value,
        gonderici_adres: $("ns-gadr").value,
        alici_ad: $("ns-aad").value,
        alici_tel: $("ns-atel").value,
        alici_il: $("ns-ail").value,
        alici_ilce: $("ns-ailce").value,
        alici_adres: $("ns-aadr").value,
        agirlik: +$("ns-kg").value,
        desi: +$("ns-ds").value,
        odeme_turu: $("ns-pay").value,
        kapida_urun_bedeli: +$("ns-cod").value || 0,
        fragile: $("ns-fr").checked,
        cold_chain: $("ns-cc").checked,
        express: $("ns-ex").checked,
        sensitive: $("ns-se").checked,
        ozel_not: $("ns-not").value,
        arac_plaka: $("ns-pl").value,
        kurye_adi: $("ns-ky").value,
        kurumsal_musteri_id: $("ns-corp").value ? +$("ns-corp").value : null,
      },
    });
    if (alsoPdf) downloadFile(`/api/shipments/${r.id}/label.pdf`);
    openModal(
      "✔ Kargo Oluşturuldu",
      `<h2>${esc(r.takip_no)}</h2><p class="muted mt6">${esc(r.shipment.gonderici_il)} → ${esc(r.shipment.alici_il)} • ${esc(r.shipment.ucret_tr)} • ETA ${esc(r.shipment.eta_tr)}</p>
       <div class="row gap wrap mt14"><button class="btn btn-amber" onclick="downloadFile('/api/shipments/${r.id}/label.pdf')">🖨️ PDF Etiket</button><button class="btn btn-primary" onclick="openTrackingFor('${esc(r.takip_no)}')">🧭 Takibe Git</button><button class="btn btn-ghost" onclick="closeModal();goPage('new_shipment')">➕ Yeni Kargo</button></div>`
    );
  } catch (e) {
    $("ns-err").textContent = "⚠ " + e.message;
  }
};

// ============================================================================
// 4. KARGO SORGULAMA & ROTA TAKİBİ (Screenshots 5 & 6)
// ============================================================================
PAGES.tracking = async (root) => {
  $("page-title").textContent = "Kargo Sorgulama & Rota Takibi";
  $("page-sub").textContent = "Saliselik RAM önbellek, yerel geçmiş ön yükleme, 81 il haritası ve müşteri takip kartı";
  const l = await api("/api/shipments");
  if (!root.isConnected) return;
  const allShipments = l.items || [];
  const rec = getRecent();
  let initial = S.pendingTrack || rec[0] || (allShipments[0] ? allShipments[0].takip_no : "");
  S.pendingTrack = null;

  root.innerHTML = `
    <div class="trk-bar">
      <div class="trk-bar-row">
        <span class="sm" style="font-weight:700">Takip No:</span>
        <input id="trk-in" style="width:168px;font-weight:700;padding:7px 10px" value="${esc(initial)}" placeholder="KRG-2026-..." autocomplete="off" oninput="scheduleAuthPrefetch()" onkeydown="if(event.key==='Enter'){event.preventDefault();runAuthTrack(this.value);}"/>
        <button class="btn btn-sm btn-primary" onclick="runAuthTrack($('trk-in').value)">🔍 Sorgula</button>
        <button class="btn btn-sm btn-teal" onclick="openCameraQrModal()">📷 Barkod/QR</button>
        <span class="sm muted" style="font-weight:700">Hızlı Seçim:</span>
        <div style="width:162px">${dkSel("trk-quick", allShipments.slice(0, 40).map((s) => `<option value="${esc(s.takip_no)}"${s.takip_no === initial ? " selected" : ""}>${esc(s.takip_no)}</option>`).join(""), 'onchange="runAuthTrack(this.value)"')}</div>
        <button id="trk-btn-card" class="btn btn-sm btn-teal" onclick="if(S.curTrackId)downloadFile('/api/shipments/'+S.curTrackId+'/tracking-card.html')">🌐 Müşteri Kartı</button>
        <button id="trk-btn-lbl" class="btn btn-sm btn-amber" onclick="if(S.curTrackId)downloadFile('/api/shipments/'+S.curTrackId+'/label.pdf')">🖨️ PDF Etiket</button>
      </div>
      <div class="chip-bar" style="margin-top:8px">
        <span class="sm muted" style="font-weight:700">⚡ Son Aramalar (Önbellek):</span>
        <div id="trk-chips" class="chips-group">${rec.map((tn) => `<button class="dk-chip" onclick="runAuthTrack('${esc(tn)}')">${esc(tn)}</button>`).join("")}</div>
        <span id="trk-pre" class="prefetch-hint"></span>
      </div>
    </div>
    <div id="trk-out"></div>`;

  if (initial) runAuthTrack(initial);
};

window.runAuthTrack = async function (tn, force = false) {
  tn = (tn || "").trim().toUpperCase();
  if (!tn) return;
  if ($("trk-in")) $("trk-in").value = tn;
  if ($("trk-quick")) $("trk-quick").value = tn;
  const out = $("trk-out");
  if (!out) return;
  const t0 = performance.now();
  let d;
  const pre = S.prefetch.get("A:" + tn);
  if (!force && pre && Date.now() - pre.ts < 60000) {
    d = pre.data;
    d._src = `⚡ Tarayıcı önbelleği • ${Math.round(performance.now() - t0)} ms`;
  } else {
    out.innerHTML = `<div class="muted" style="padding:30px;text-align:center">⏳ Sorgulanıyor...</div>`;
    try {
      d = await api(`/api/shipments/track/${encodeURIComponent(tn)}${force ? "?force=true" : ""}`);
      S.prefetch.set("A:" + tn, { ts: Date.now(), data: d });
      d._src = `⚡ ${d.source === "ram_cache" ? "RAM önbellek" : "UNIQUE INDEX"} • ${d.elapsed_ms} ms`;
    } catch (e) {
      out.innerHTML = `<div class="dk-card"><div class="err-msg">⚠ ${esc(e.message)}</div></div>`;
      return;
    }
  }
  const sh = d.shipment;
  S.curTrackId = sh.id;
  const rec = [tn, ...getRecent().filter((x) => x !== tn)].slice(0, 8);
  try { localStorage.setItem(LS_RECENT, JSON.stringify(rec)); } catch (_e) {}
  if ($("trk-chips")) {
    $("trk-chips").innerHTML = rec.map((x) => `<button class="dk-chip" onclick="runAuthTrack('${esc(x)}')">${esc(x)}</button>`).join("");
  }

  const stopsHtml = (d.stops || [])
    .map((st) => {
      const isCur = st.durak_durumu === "Mevcut Konum";
      const isDone = st.durak_durumu === "Tamamlandı";
      const ic = isCur ? "●" : isDone ? "✔" : "○";
      const tm = st.gerceklesen_tr && st.gerceklesen_tr !== "-" ? st.gerceklesen_tr : st.planlanan_tr;
      return `<div class="trk-stop ${isCur ? "cur" : isDone ? "done" : ""}">
        <div style="font-size:13px;font-weight:800">${ic} ${st.sira_no}. ${esc(st.il)}</div>
        <div class="sm muted mt6">${esc(st.sube_adi)}</div>
        <div class="sm">${esc(tm || "-")}</div>
      </div>`;
    })
    .join("");

  const histCards = (d.history || [])
    .slice()
    .reverse()
    .map(
      (h) => `<div class="trk-ev-card">
        <div class="row-between">
          <b style="color:var(--accent)">● ${esc(h.durum)}</b>
          <span class="sm muted">${esc(h.zaman_tr)}</span>
        </div>
        <div style="font-weight:800;margin-top:4px">${esc(h.il)} — ${esc(h.sube)}</div>
        <div class="sm muted mt6">Araç: ${esc(h.arac_plaka || "-")} &nbsp;|&nbsp; Kurye: ${esc(h.kurye_adi || "-")} &nbsp;|&nbsp; Kalkış: ${esc(sh.kalkis_tr || "-")}</div>
        <div class="sm mt6">${esc(h.aciklama)}</div>
      </div>`
    )
    .join("");

  const durakTable = `<div class="dk-tbl-wrap"><table class="dk-tbl">
    <thead><tr><th>#</th><th>İl</th><th>Şube / Aktarma</th><th>Durum</th><th>Zaman</th></tr></thead>
    <tbody>${(d.stops || []).map((st) => `<tr class="${st.durak_durumu === "Mevcut Konum" ? "dk-row-sel" : st.durak_durumu === "Tamamlandı" ? "dk-row-green" : ""}"><td>${st.sira_no}</td><td><b>${esc(st.il)}</b></td><td>${esc(st.sube_adi)}</td><td>${esc(st.durak_durumu)}</td><td>${esc(st.gerceklesen_tr !== "-" ? st.gerceklesen_tr : st.planlanan_tr)}</td></tr>`).join("")}</tbody>
  </table></div>`;

  const notifsHtml = (d.notifications || [])
    .map(
      (n) => `<div class="trk-ev-card" style="border-color:var(--border)">
        <div class="row-between"><b style="color:${n.kanal === "SMS" ? "var(--teal)" : "var(--amber)"}">[${esc(n.kanal)}] ${esc(n.konu)}</b><span class="sm muted">${esc(n.zaman_tr)}</span></div>
        <div class="sm mt6">${esc(n.mesaj)}</div>
      </div>`
    )
    .join("");

  out.innerHTML = `
    ${sh.is_delayed ? `<div class="dk-alert-bar"><span>⚠ GECİKME UYARISI: Tahmini teslimat (${esc(sh.eta_tr)}) aşıldı — ${esc(sh.delay_text)}</span><span class="prefetch-hint" style="color:inherit">${esc(d._src)}</span></div>` : ""}
    <div class="trk-stops-row">${stopsHtml}</div>
    <div class="split-11-10">
      <div class="dk-card" style="margin-bottom:0;display:flex;flex-direction:column">
        <div class="row-between mb6">
          <b style="font-size:13.5px">🗺️ &nbsp;Türkiye Koordinat Haritası</b>
          <div class="row gap">
            ${isStaff() && sh.durum !== "Teslim Edildi" ? `<button class="btn btn-sm btn-success" onclick="simulateStep(${sh.id},'${esc(sh.takip_no)}')">▶ Simülasyon İlerlet</button>` : ""}
            ${sh.durum === "Teslim Edildi" ? `<button class="btn btn-sm btn-teal" onclick="downloadFile('/api/shipments/${sh.id}/receipt.pdf')">📄 Tutanak</button>` : ""}
          </div>
        </div>
        <div id="trk-map" class="radar-map-stage" style="min-height:360px"><div class="muted" style="padding:60px;text-align:center">🗺️ Harita yükleniyor...</div></div>
      </div>

      <div class="dk-card" style="margin-bottom:0;display:flex;flex-direction:column">
        <div class="dk-subtabs-wrap" style="margin-bottom:10px">
          <div class="dk-subtabs">
            <button class="dk-subtab active" onclick="trkTabNew(this,'trk-h')">Hareket Çizelgesi</button>
            <button class="dk-subtab" onclick="trkTabNew(this,'trk-d')">Durak Listesi</button>
            <button class="dk-subtab" onclick="trkTabNew(this,'trk-n')">📩 Müşteri Bildirimleri (${(d.notifications || []).length})</button>
          </div>
        </div>
        <div id="trk-h" style="max-height:420px;overflow:auto">${histCards || '<div class="muted">Hareket kaydı yok.</div>'}</div>
        <div id="trk-d" class="hidden" style="max-height:420px;overflow:auto">${durakTable}</div>
        <div id="trk-n" class="hidden" style="max-height:420px;overflow:auto">${notifsHtml || '<div class="muted">Bildirim kaydı yok.</div>'}</div>
      </div>
    </div>`;

  setTimeout(() => renderRouteMap($("trk-map"), d.stops, sh.durum), 20);
};
function trkTabNew(btn, id) {
  btn.parentElement.querySelectorAll(".dk-subtab").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  ["trk-h", "trk-d", "trk-n"].forEach((x) => $(x).classList.toggle("hidden", x !== id));
}

// ============================================================================
// 5. OPERASYON & KARGO LİSTESİ (Screenshots 7 & 8)
// ============================================================================
PAGES.operations = async (root) => {
  $("page-title").textContent = "Operasyon & Kargo Listesi";
  $("page-sub").textContent = "250ms arama, sayfalı hızlı liste, 4'lü etiket, KDV'li fatura ve müşteri takip kartı";
  const [br, fl] = await Promise.all([api("/api/branches"), api("/api/fleet")]);
  if (!root.isConnected) return;
  S.opBranches = (br.items || []).map((b) => b.sube_adi);
  S.opVehs = fl.vehicles || [];
  S.opCouriers = (fl.couriers || []).map((c) => c.ad_soyad);
  S.opSmart = null;
  S.opPageSize = 50;
  S.opSelId = null;

  const examples = [
    "Ankara çıkışlı gecikmiş kargolar",
    "kapıda ödemesi bekleyen gönderiler",
    "soğuk zincir paketler",
    "bu hafta en çok teslimat yapan kurye",
    "teslim edilemeyen kargolar",
  ];
  const vehOpts =
    `<option value="">— Araç Yok —</option>` +
    S.opVehs
      .map((v) => `<option value="${esc(v.plaka)}">${esc(v.plaka)} [${esc(v.durum)} • ${Math.round(v.mevcut_agirlik_kg || 0)}/${Math.round(v.max_agirlik_kg || 0)} kg]</option>`)
      .join("");

  root.innerHTML = `
    <div id="op-delay-banner" class="dk-alert-bar hidden">
      <span id="op-delay-txt">⚠ DİKKAT: Gecikmiş kargolar kırmızı ile vurgulanmıştır.</span>
      <button id="op-delay-btn" class="btn btn-sm btn-danger" onclick="opToggleDelayedOnly()">Sadece Gecikmişleri Göster</button>
    </div>

    <div class="op-smart-card">
      <div class="row gap wrap">
        <b style="color:var(--accent);font-size:12.5px;white-space:nowrap">🧠 Akıllı Arama:</b>
        <input id="smart-q" style="flex:1;min-width:220px" placeholder='Örn: "Ankara çıkışlı gecikmiş kargolar", "kapıda ödemesi bekleyen gönderiler", "bu hafta en çok teslimat yapan kurye"' onkeydown="if(event.key==='Enter')runSmartSearch()"/>
        <button class="btn btn-primary btn-sm" onclick="runSmartSearch()">Akıllı Filtrele</button>
        <button class="btn btn-slate btn-sm" onclick="resetOps()">Temizle</button>
      </div>
      <div class="chip-bar" style="margin-top:8px">
        <span class="sm muted" style="font-weight:700">Hızlı Örnekler:</span>
        ${examples.map((ex) => `<button class="dk-chip" onclick="$('smart-q').value='${esc(ex)}';runSmartSearch()">${esc(ex)}</button>`).join("")}
      </div>
      <div id="smart-info" class="sm mt6" style="color:var(--teal);font-weight:700"></div>
    </div>

    <div class="dk-filter-bar">
      <input id="op-q" style="flex:1;min-width:190px" placeholder="🔎 Takip no, gönderici, alıcı, il, şube veya plaka..." oninput="debounce('opq',250,loadOps)"/>
      <button class="btn btn-teal btn-sm" onclick="openCameraQrModal()">📷 QR</button>
      <div style="width:170px">${dkSel("op-st", `<option value="Tümü">Tüm Durumlar</option>${opts(S.meta.statuses)}`, 'onchange="loadOps()"')}</div>
      <div style="width:145px">${dkSel("op-city", `<option value="Tümü">Tüm İller</option>${opts(S.meta.cities_sorted)}`, 'onchange="loadOps()"')}</div>
      <button class="btn btn-ghost btn-sm" onclick="resetOps()">Filtreyi Sıfırla</button>
      <input id="op-del" type="checkbox" class="hidden"/>
      <span id="op-top-cnt" class="sm muted" style="margin-left:auto;font-weight:700"></span>
    </div>

    <div class="dk-tbl-wrap" style="max-height:330px">
      <table class="dk-tbl">
        <thead>
          <tr><th>Takip No</th><th>Durum</th><th>Zaman / Gecikme</th><th>Gönderici</th><th>Alıcı</th><th>Güzergâh</th><th>Mevcut Şube / Aktarma</th><th>Plaka / Kurye</th><th>Tahmini Teslimat</th><th>Ücret</th></tr>
        </thead>
        <tbody id="op-body"></tbody>
      </table>
    </div>

    <div class="op-pager-bar">
      <span id="op-count" class="muted" style="font-weight:700"></span>
      <div class="row gap wrap">
        <span class="sm muted">Sayfa boyutu:</span>
        <div style="width:82px">${dkSel("op-psize", `<option value="25">25</option><option value="50" selected>50</option><option value="100">100</option>`, 'onchange="S.opPageSize=+this.value;S.opPage=1;renderOpsPage()"')}</div>
        <div id="op-pager" class="row gap"></div>
      </div>
    </div>

    <div class="op-edit-card">
      <div class="op-edit-hdr">
        <b id="op-sel-hdr" style="color:var(--accent);font-size:13px">Düzenlemek için listeden bir kargo seçiniz</b>
        <div class="row gap wrap">
          <button class="btn btn-sm btn-primary" onclick="if(S.opSelId)downloadFile('/api/shipments/'+S.opSelId+'/label.pdf')">🖨️ Tek Etiket</button>
          <button class="btn btn-sm btn-teal" onclick="if(S.opSelId)downloadFile('/api/shipments/'+S.opSelId+'/tracking-card.html')">🌐 Müşteri Kartı</button>
          <button class="btn btn-sm btn-purple" onclick="if(S.opSelId)downloadFile('/api/shipments/'+S.opSelId+'/invoice.pdf')">🧾 KDV'li Fatura</button>
          <button class="btn btn-sm btn-teal" onclick="batchLabels()">🏷️ 4'lü Toplu Etiket</button>
          ${isAdmin() ? `<button class="btn btn-sm btn-danger" onclick="opDeleteSelected()">🗑️ Sil</button>` : ""}
        </div>
      </div>
      <div class="form-grid-4">
        <div><label>Yeni Durum *</label>${dkSel("oe-st", opts(S.meta.statuses))}</div>
        <div><label>Bulunduğu İl *</label>${dkSel("oe-il", opts(S.meta.cities_sorted))}</div>
        <div><label>Şube / Aktarma Merkezi *</label>${dkSel("oe-sb", opts(S.opBranches))}</div>
        <div><label>Araç Plakası (Filo)</label>${dkSel("oe-pl", vehOpts)}</div>
      </div>
      <div class="form-grid-4 mt6">
        <div><label>Kurye Bilgisi</label>${dkSel("oe-ky", `<option value="">— Seçiniz —</option>${opts(S.opCouriers)}`)}</div>
        <div><label>Kalkış Saati (GG.AA.YYYY SS:DD)</label><div class="op-dt-row"><input id="oe-dep"/><button type="button" class="btn btn-sm btn-primary" onclick="$('oe-dep').value=fmtNowTr()">Şimdi</button></div></div>
        <div><label>Varış Saati (GG.AA.YYYY SS:DD)</label><div class="op-dt-row"><input id="oe-arr"/><button type="button" class="btn btn-sm btn-primary" onclick="$('oe-arr').value=fmtNowTr()">Şimdi</button></div></div>
        <div><label>Tahmini Teslimat *</label><input id="oe-eta"/></div>
      </div>
      <div class="row gap mt10">
        <input id="oe-not" style="flex:1" placeholder="Operasyon güncelleme açıklaması (hareket geçmişine otomatik eklenir)..."/>
        <button class="btn btn-success" onclick="opSaveInline()">💾 Güncelle &amp; Geçmişe Ekle</button>
      </div>
      <div id="oe-err" class="err-msg"></div>
    </div>`;

  await loadOps();
};

function opToggleDelayedOnly() {
  const cb = $("op-del");
  if (!cb) return;
  cb.checked = !cb.checked;
  $("op-delay-btn").textContent = cb.checked ? "Tüm Kargoları Göster" : "Sadece Gecikmişleri Göster";
  loadOps();
}
window.renderOpsPage = function () {
  const rowsAll = S.opRows || [];
  const delCnt = rowsAll.filter((x) => x.is_delayed).length;
  if ($("op-delay-banner")) {
    $("op-delay-banner").classList.toggle("hidden", delCnt === 0 && !($("op-del") && $("op-del").checked));
    $("op-delay-txt").textContent = `⚠ DİKKAT: Tahmini teslimat süresini aşmış ${delCnt} gecikmiş kargo kırmızı ile vurgulanmıştır.`;
  }
  if ($("op-top-cnt")) $("op-top-cnt").textContent = `Filtrelenen: ${rowsAll.length} kargo`;

  const size = S.opPageSize || 50;
  const pages = Math.max(1, Math.ceil(rowsAll.length / size));
  S.opPage = Math.min(Math.max(1, S.opPage || 1), pages);
  const start = (S.opPage - 1) * size;
  const rows = rowsAll.slice(start, start + size);
  $("op-count").textContent = rowsAll.length ? `Gösterilen: ${start + 1}–${start + rows.length} / Toplam ${rowsAll.length} kargo` : "0 kargo";
  $("op-pager").innerHTML = `
    <button class="btn btn-sm btn-ghost" onclick="S.opPage=1;renderOpsPage()">⏮</button>
    <button class="btn btn-sm btn-ghost" onclick="S.opPage--;renderOpsPage()">◀</button>
    <span class="sm" style="font-weight:700;padding:0 6px">Sayfa ${S.opPage} / ${pages}</span>
    <button class="btn btn-sm btn-ghost" onclick="S.opPage++;renderOpsPage()">▶</button>
    <button class="btn btn-sm btn-ghost" onclick="S.opPage=${pages};renderOpsPage()">⏭</button>`;

  $("op-body").innerHTML =
    rows
      .map((s) => {
        const cls = [
          s.is_delayed ? "dk-row-delayed" : s.durum === "Dağıtıma Çıktı" ? "dk-row-olive" : s.durum === "Teslim Edildi" ? "dk-row-green" : "",
          s.id === S.opSelId ? "dk-row-sel" : "",
        ]
          .filter(Boolean)
          .join(" ");
        return `<tr data-opid="${s.id}" class="${cls}" onclick="opSelectRow(${s.id})" ondblclick="openTrackingFor('${esc(s.takip_no)}')">
          <td><b>${esc(s.takip_no)}</b></td>
          <td>${esc(s.durum)}</td>
          <td>${s.is_delayed ? "⚠ " : ""}${esc(s.delay_text)}</td>
          <td>${esc(s.gonderici_ad)}</td>
          <td>${esc(s.alici_ad)}</td>
          <td>${esc(s.gonderici_il)} → ${esc(s.alici_il)}</td>
          <td>${esc(s.mevcut_sube)}</td>
          <td>${esc(s.arac_plaka || "-")} / ${esc(s.kurye_adi || "-")}</td>
          <td>${esc(s.eta_tr)}</td>
          <td><b>${esc(s.ucret_tr)}</b></td>
        </tr>`;
      })
      .join("") || `<tr><td colspan="10" class="muted" style="text-align:center;padding:24px">Kayıt bulunamadı.</td></tr>`;

  if (rows.length && !rows.some((r) => r.id === S.opSelId)) opSelectRow(rows[0].id);
};
function opSelectRow(id) {
  const sh = (S.opRows || []).find((x) => x.id === id);
  if (!sh) return;
  S.opSelId = id;
  S.opSelObj = sh;
  document.querySelectorAll("#op-body tr").forEach((tr) => tr.classList.toggle("dk-row-sel", Number(tr.dataset.opid) === id));
  $("op-sel-hdr").textContent = `Seçili: ${sh.takip_no} (${sh.gonderici_il} → ${sh.alici_il}) • ${fmtNum(sh.agirlik)} kg/${fmtNum(sh.desi)} desi • ${sh.delay_text}`;
  $("oe-st").value = sh.durum;
  $("oe-il").value = sh.mevcut_il;
  if (![...$("oe-sb").options].some((o) => o.value === sh.mevcut_sube)) {
    $("oe-sb").insertAdjacentHTML("afterbegin", `<option value="${esc(sh.mevcut_sube)}">${esc(sh.mevcut_sube)}</option>`);
  }
  $("oe-sb").value = sh.mevcut_sube;
  $("oe-pl").value = sh.arac_plaka || "";
  $("oe-ky").value = sh.kurye_adi || "";
  $("oe-dep").value = sh.kalkis_tr && sh.kalkis_tr !== "-" ? sh.kalkis_tr : "";
  $("oe-arr").value = sh.varis_tr && sh.varis_tr !== "-" ? sh.varis_tr : "";
  $("oe-eta").value = sh.eta_tr && sh.eta_tr !== "-" ? sh.eta_tr : "";
  $("oe-not").value = "";
  $("oe-err").textContent = "";
}
async function opSaveInline() {
  if (!S.opSelId || !S.opSelObj) return toast("⚠ Önce listeden bir kargo seçiniz.");
  $("oe-err").textContent = "";
  try {
    await api(`/api/shipments/${S.opSelId}/operation`, {
      method: "PUT",
      body: {
        durum: $("oe-st").value,
        mevcut_il: $("oe-il").value,
        mevcut_sube: $("oe-sb").value,
        arac_plaka: $("oe-pl").value,
        kurye_adi: $("oe-ky").value,
        kalkis_zamani: trDtToIso($("oe-dep").value),
        varis_zamani: trDtToIso($("oe-arr").value),
        tahmini_teslimat: trDtToIso($("oe-eta").value),
        aciklama: $("oe-not").value,
      },
    });
    S.prefetch.delete("A:" + S.opSelObj.takip_no);
    toast(`✔ ${S.opSelObj.takip_no} güncellendi ve hareket geçmişine eklendi.`);
    await loadOps();
    refreshNotifCount();
  } catch (e) {
    $("oe-err").textContent = "⚠ " + e.message;
  }
}
async function opDeleteSelected() {
  if (!S.opSelObj) return;
  await deleteShipment(S.opSelObj.id, S.opSelObj.takip_no);
  S.opSelId = null;
}

// ============================================================================
// 6. SEFER VE MANİFESTO YÖNETİMİ (Screenshot 9)
// ============================================================================
PAGES.voyages = async (root) => {
  $("page-title").textContent = "Sefer ve Manifesto Yönetimi";
  $("page-sub").textContent = "Aynı güzergâhtaki paketleri tek seferde birleştirme, toplu durum güncelleme ve PDF Manifesto";
  const [d, br, fl] = await Promise.all([api("/api/voyages"), api("/api/branches"), api("/api/fleet")]);
  if (!root.isConnected) return;
  S.voyData = d;
  S.voyAvail = d.available || [];
  S.voyBranches = (br.items || []).map((b) => b.sube_adi);
  S.voyFleet = fl;
  S.voySelId = d.items[0] ? d.items[0].id : null;
  S.voyPkgSelId = null;

  root.innerHTML = `
    <div class="dk-subtabs-wrap">
      <div class="dk-subtabs">
        <button class="dk-subtab active" onclick="voyTab(this,'list')">🚛 Aktif Seferler &amp; Toplu Durum Güncelleme</button>
        <button class="dk-subtab" onclick="voyTab(this,'create')">＋ Yeni Sefer Oluştur &amp; Paket Yükle</button>
      </div>
    </div>
    <div id="voy-list-pane">
      <div class="dk-tbl-wrap mb12" style="max-height:240px">
        <table class="dk-tbl">
          <thead><tr><th>Sefer No</th><th>Sefer Durumu</th><th>Araç Plakası</th><th>Şoför / Kurye</th><th>Hat (Çıkış → Hedef)</th><th>Paket</th><th>Toplam Kg</th><th>Toplam Desi</th><th>Toplam COD</th><th>Kalkış</th><th>Son Varış</th></tr></thead>
          <tbody id="voy-tbody">
            ${(d.items || [])
              .map(
                (v) => `<tr data-vid="${v.id}" class="${v.id === S.voySelId ? "dk-row-sel" : v.durum === "Tamamlandı" ? "dk-row-green" : "dk-row-olive"}" onclick="voySelect(${v.id})">
                  <td><b>${esc(v.sefer_no)}</b></td><td>${esc(v.durum)}</td><td>${esc(v.arac_plaka)}</td><td>${esc(v.surucu_kurye || "-")}</td>
                  <td>${esc(v.cikis_il)} → ${esc(v.hedef_il)}</td><td>${v.kargo_sayisi}</td><td>${fmtNum(v.toplam_kg)}</td><td>${fmtNum(v.toplam_desi)}</td>
                  <td>${fmtTL(v.toplam_cod)}</td><td>${esc(v.kalkis_tr || "-")}</td><td>${esc(v.varis_tr && v.varis_tr !== "-" ? v.varis_tr : "-")}</td>
                </tr>`
              )
              .join("") || `<tr><td colspan="11" class="muted" style="text-align:center;padding:24px">Kayıtlı sefer bulunmuyor.</td></tr>`}
          </tbody>
        </table>
      </div>
      <div class="split-11-10">
        <div class="dk-card" style="margin-bottom:0;display:flex;flex-direction:column">
          <div class="row-between mb6">
            <b id="voy-pkg-hdr" style="color:var(--accent);font-size:13px">Sefer Paketleri</b>
            <button class="btn btn-sm btn-amber" onclick="if(S.voySelId)downloadFile('/api/voyages/'+S.voySelId+'/manifest.pdf')">📄 PDF Sefer Manifestosu</button>
          </div>
          <div class="dk-tbl-wrap" style="max-height:230px;flex:1">
            <table class="dk-tbl">
              <thead><tr><th>Takip No</th><th>Alıcı</th><th>Varış İl</th><th>Kg / Desi</th><th>Mevcut Durum</th></tr></thead>
              <tbody id="voy-pkg-body"></tbody>
            </table>
          </div>
          <div class="row gap mt10">
            <div style="flex:1">${dkSel("voy-add-sel", (S.voyAvail || []).map((s) => `<option value="${s.id}">${esc(s.takip_no)} (${esc(s.gonderici_il)}→${esc(s.alici_il)}, ${fmtNum(s.agirlik)}kg)</option>`).join("") || '<option value="">Eklenebilir kargo yok</option>')}</div>
            <button class="btn btn-sm btn-success" onclick="voyAddPkg()">＋ Ekle</button>
            <button class="btn btn-sm btn-ghost" onclick="voyRemovePkg()">− Çıkar</button>
          </div>
        </div>

        <div class="dk-card" style="margin-bottom:0">
          <div class="row-between mb6">
            <b style="color:var(--accent);font-size:13px">⚡ &nbsp;Tek Tıkla Toplu Sefer &amp; Paket Güncelleme</b>
            ${isAdmin() ? `<button class="btn btn-sm btn-danger" onclick="if(S.voySelId)delVoyage(S.voySelId)">🗑️ Seferi Sil</button>` : ""}
          </div>
          <div class="form-grid-2">
            <div><label>Yeni Sefer Durumu *</label>${dkSel("vb-st", opts(S.meta.voyage_statuses, "Yola Çıktı"))}</div>
            <div><label>Güncel Konum İli *</label>${dkSel("vb-il", opts(S.meta.cities_sorted, "Ankara"))}</div>
            <div><label>Bulunduğu Şube / Aktarma Merkezi *</label>${dkSel("vb-sb", opts(S.voyBranches))}</div>
            <div><label>İşlem Tarih-Saati *</label><div class="op-dt-row"><input id="vb-dt" value="${fmtNowTr()}"/><button type="button" class="btn btn-sm btn-primary" onclick="$('vb-dt').value=fmtNowTr()">Şimdi</button></div></div>
          </div>
          <label>Toplu Hareket Notu</label>
          <input id="vb-not" placeholder="Örn. Hat aracı aktarma peronuna yanaştı, tüm koliler okutuldu"/>
          <div class="form-grid-2 mt10">
            <button class="btn btn-primary" onclick="voyBulkApply('Yola Çıktı')">🚛 Yola Çıktı (Toplu)</button>
            <button class="btn btn-teal" onclick="voyBulkApply('Aktarma Merkezinde')">🏭 Aktarmaya Ulaştı (Toplu)</button>
          </div>
          <button class="btn btn-success btn-full mt6" onclick="voyBulkApply()">💾 Seçili Durumu Araçtaki Tüm Kargolara Uygula</button>
        </div>
      </div>
    </div>

    <div id="voy-create-pane" class="hidden dk-card">
      <div class="form-grid-3">
        <div><label>Araç Plakası *</label>${dkSel("vc-pl", (fl.vehicles || []).filter((v) => v.durum !== "Bakımda").map((v) => `<option value="${esc(v.plaka)}">${esc(v.plaka)} • ${esc(v.arac_tipi)} (${fmtNum(v.max_agirlik_kg, 0)} kg)</option>`).join(""))}</div>
        <div><label>Şoför / Kurye</label>${dkSel("vc-dr", `<option value="">— Seçiniz —</option>${opts((fl.couriers || []).map((c) => c.ad_soyad))}`)}</div>
        <div><label>Planlanan Kalkış</label><input id="vc-dt" value="${fmtNowTr()}"/></div>
        <div><label>Çıkış İli *</label>${dkSel("vc-ci", opts(S.meta.cities_sorted, "İstanbul"))}</div>
        <div><label>Çıkış Şube *</label>${dkSel("vc-cs", opts(S.voyBranches))}</div>
        <div><label>Hedef İl *</label>${dkSel("vc-hi", opts(S.meta.cities_sorted, "Ankara"))}</div>
        <div><label>Hedef Şube / Aktarma *</label>${dkSel("vc-hs", opts(S.voyBranches))}</div>
        <div style="grid-column:span 2"><label>Sefer Notu</label><input id="vc-not" placeholder="Hat sefer açıklaması..."/></div>
      </div>
      <label class="mt10">Sefere Yüklenecek Kargolar *</label>
      <div class="dk-tbl-wrap" style="max-height:220px;padding:8px">
        ${(S.voyAvail || []).map((s) => `<label class="inline-chk" style="display:flex;padding:4px 6px"><input type="checkbox" class="vc-k" value="${s.id}"/> <b>${esc(s.takip_no)}</b> &nbsp;•&nbsp; ${esc(s.gonderici_il)} → ${esc(s.alici_il)} &nbsp;•&nbsp; ${fmtNum(s.agirlik)} kg / ${fmtNum(s.desi)} desi</label>`).join("") || '<div class="muted">Sefere eklenebilir aktif kargo bulunmuyor.</div>'}
      </div>
      <div id="vc-err" class="err-msg"></div>
      <button class="btn btn-success mt10" onclick="voyCreateInline()">📋 Seferi Oluştur &amp; Paketleri Yükle</button>
    </div>`;

  if (S.voySelId) voySelect(S.voySelId);
};

function voyTab(btn, k) {
  btn.parentElement.querySelectorAll(".dk-subtab").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  $("voy-list-pane").classList.toggle("hidden", k !== "list");
  $("voy-create-pane").classList.toggle("hidden", k !== "create");
}
async function voySelect(vid) {
  S.voySelId = vid;
  S.voyPkgSelId = null;
  document.querySelectorAll("#voy-tbody tr").forEach((tr) => tr.classList.toggle("dk-row-sel", Number(tr.dataset.vid) === vid));
  const v = (S.voyData.items || []).find((x) => x.id === vid);
  if (v) {
    $("voy-pkg-hdr").textContent = `${v.sefer_no} (${v.arac_plaka}) • ${v.kargo_sayisi} paket • ${fmtNum(v.toplam_kg)} kg`;
    $("vb-il").value = v.hedef_il || "Ankara";
    if ([...$("vb-sb").options].some((o) => o.value === v.hedef_sube)) $("vb-sb").value = v.hedef_sube;
  }
  const r = await api(`/api/voyages/${vid}/shipments`);
  $("voy-pkg-body").innerHTML =
    (r.items || [])
      .map(
        (s) => `<tr data-pkid="${s.id}" onclick="S.voyPkgSelId=${s.id};document.querySelectorAll('#voy-pkg-body tr').forEach(x=>x.classList.toggle('dk-row-sel',+x.dataset.pkid===${s.id}))" ondblclick="openTrackingFor('${esc(s.takip_no)}')">
          <td><b>${esc(s.takip_no)}</b></td><td>${esc(s.alici_ad)}</td><td>${esc(s.alici_il)}/${esc(s.alici_ilce)}</td>
          <td>${fmtNum(s.agirlik)}/${fmtNum(s.desi)}</td><td>${esc(s.durum)}</td>
        </tr>`
      )
      .join("") || `<tr><td colspan="5" class="muted" style="text-align:center;padding:18px">Bu seferde paket yok.</td></tr>`;
}
async function voyAddPkg() {
  const kid = +($("voy-add-sel") ? $("voy-add-sel").value : 0);
  if (!S.voySelId || !kid) return toast("⚠ Sefere eklenecek kargo seçiniz.");
  try {
    await api(`/api/voyages/${S.voySelId}/shipments`, { method: "POST", body: { kargo_ids: [kid] } });
    toast("✔ Paket sefere eklendi.");
    goPage("voyages");
  } catch (e) {
    toast("⚠ " + e.message, 4000);
  }
}
async function voyRemovePkg() {
  if (!S.voySelId || !S.voyPkgSelId) return toast("⚠ Çıkarmak için sol listeden bir paket seçiniz.");
  try {
    await api(`/api/voyages/${S.voySelId}/shipments/${S.voyPkgSelId}`, { method: "DELETE" });
    toast("✔ Paket seferden çıkarıldı.");
    goPage("voyages");
  } catch (e) {
    toast("⚠ " + e.message, 4000);
  }
}
async function voyBulkApply(overrideStatus = null) {
  if (!S.voySelId) return;
  const st = overrideStatus || $("vb-st").value;
  try {
    const r = await api(`/api/voyages/${S.voySelId}/status`, {
      method: "POST",
      body: {
        durum: st,
        current_city: $("vb-il").value,
        current_branch: $("vb-sb").value,
        event_iso: trDtToIso($("vb-dt").value),
        note: $("vb-not").value,
      },
    });
    toast(`✔ ${r.updated_count} kargo '${st}' olarak toplu güncellendi.`, 3600);
    goPage("voyages");
  } catch (e) {
    toast("⚠ " + e.message, 4000);
  }
}
async function voyCreateInline() {
  $("vc-err").textContent = "";
  const ids = [...document.querySelectorAll(".vc-k:checked")].map((c) => +c.value);
  try {
    const r = await api("/api/voyages", {
      method: "POST",
      body: {
        arac_plaka: $("vc-pl").value,
        surucu_kurye: $("vc-dr").value,
        cikis_il: $("vc-ci").value,
        cikis_sube: $("vc-cs").value,
        hedef_il: $("vc-hi").value,
        hedef_sube: $("vc-hs").value,
        kalkis_zamani: trDtToIso($("vc-dt").value),
        kargo_ids: ids,
        notlar: $("vc-not").value,
      },
    });
    toast(`✔ ${r.sefer_no} seferi oluşturuldu.`);
    goPage("voyages");
  } catch (e) {
    $("vc-err").textContent = "⚠ " + e.message;
  }
}

// ============================================================================
// 7. KURUMSAL MÜŞTERİ CARİSİ (Screenshot 10)
// ============================================================================
PAGES.corporate = async (root) => {
  $("page-title").textContent = "Kurumsal Müşteri Carisi";
  $("page-sub").textContent = "E-ticaret anlaşmalı indirim oranları, aylık gönderi toplamı, tahsilat ve PDF Hesap Ekstresi";
  const d = await api("/api/corporate");
  if (!root.isConnected) return;
  S.corpList = d.items || [];
  S.corpSelId = S.corpList[0] ? S.corpList[0].id : null;
  const totMo = S.corpList.reduce((a, c) => a + (c.aylik_gonderi_sayisi || 0), 0);
  const totBal = S.corpList.reduce((a, c) => a + (Number(c.bakiye) || 0), 0);
  const totPaid = S.corpList.reduce((a, c) => a + (Number(c.toplam_tahsilat) || 0), 0);

  root.innerHTML = `
    <div class="dk-kpi-grid dk-kpi-4">
      ${dkKpi("Kurumsal Müşteri", S.corpList.length, "", "#EA580C", "var(--text)")}
      ${dkKpi("Bu Ay Kurumsal Gönderi", `${totMo} adet`, "", "#0D9488", "var(--text)")}
      ${dkKpi("Toplam Alacak Bakiyesi", fmtTL(totBal), "", "#E11D48", "#E11D48")}
      ${dkKpi("Toplam Yapılan Tahsilat", fmtTL(totPaid), "", "#16A34A", "var(--text)")}
    </div>
    <div class="dk-subtabs-wrap">
      <div class="dk-subtabs">
        <button class="dk-subtab active" onclick="corpTab(this,'list')">🏢 Cari Hesaplar, Tahsilat &amp; Ekstre</button>
        <button class="dk-subtab" onclick="corpTab(this,'form')">＋ Kurumsal Müşteri Ekle / Düzenle</button>
      </div>
    </div>
    <div id="corp-list-pane">
      <div class="dk-filter-bar">
        <input id="corp-q" style="width:280px" placeholder="Firma adı, yetkili, VKN veya il ara..." oninput="renderCorpTable()"/>
        <span id="corp-cnt" class="sm muted" style="margin-left:auto;font-weight:700">Listelenen: ${S.corpList.length} firma</span>
      </div>
      <div class="dk-tbl-wrap mb12" style="max-height:235px">
        <table class="dk-tbl">
          <thead><tr><th>Firma Adı</th><th>Yetkili</th><th>İl</th><th>İndirim %</th><th>Bu Ay Adet</th><th>Bu Ay Tutar</th><th>Toplam Borç</th><th>Tahsilat</th><th>Borç Bakiyesi</th><th>Durum</th></tr></thead>
          <tbody id="corp-tbody"></tbody>
        </table>
      </div>
      <div class="split-13-8">
        <div class="dk-card" style="margin-bottom:0;display:flex;flex-direction:column">
          <div class="row-between mb6">
            <b id="corp-led-hdr" style="color:var(--accent);font-size:13px">Cari Hesap Hareketleri</b>
            <button class="btn btn-sm btn-amber" onclick="if(S.corpSelId)downloadFile('/api/corporate/'+S.corpSelId+'/statement.pdf')">📄 PDF Hesap Ekstresi</button>
          </div>
          <div class="dk-tbl-wrap" style="max-height:230px;flex:1">
            <table class="dk-tbl">
              <thead><tr><th>Tarih-Saat</th><th>İşlem Türü</th><th>Takip No</th><th>Yöntem</th><th>Tutar</th><th>Açıklama</th></tr></thead>
              <tbody id="corp-led-body"></tbody>
            </table>
          </div>
        </div>
        <div class="dk-card" style="margin-bottom:0">
          <b style="color:var(--success);font-size:13.5px">💵 &nbsp;Tahsilat Girişi (Ödeme Al)</b>
          <label>Tahsilat Tutarı (₺) *</label>
          <input id="cp-t" type="number" step="0.01" placeholder="Örn. 2500.00"/>
          <label>Ödeme Yöntemi *</label>
          ${dkSel("cp-y", opts(S.meta.corp_payment_methods, "Havale/EFT"))}
          <label>Dekont / Makbuz Açıklaması</label>
          <input id="cp-a" placeholder="Örn. Aralık dönemi havale tahsilatı"/>
          <div id="cpy-err" class="err-msg"></div>
          <button class="btn btn-success btn-full mt10" onclick="corpSavePayInline()">💾 Tahsilatı Kaydet</button>
        </div>
      </div>
    </div>

    <div id="corp-form-pane" class="hidden dk-card">
      <div class="row-between mb6">
        <b style="color:var(--accent);font-size:14px">🏛️ Kurumsal Müşteri Ekle veya Seçili Firmayı Güncelle</b>
        <div class="row gap">
          <button class="btn btn-sm btn-ghost" onclick="corpResetForm()">＋ Yeni Firma</button>
          ${isAdmin() ? `<button class="btn btn-sm btn-danger" onclick="if(S.corpSelId)delCorp(S.corpSelId)">🗑️ Seçiliyi Sil</button>` : ""}
        </div>
      </div>
      <input id="cf-id" type="hidden" value=""/>
      <div class="form-grid-4">
        <div><label>Firma Adı *</label><input id="cf-fa"/></div>
        <div><label>Vergi No (VKN)</label><input id="cf-vn"/></div>
        <div><label>Yetkili Ad Soyad *</label><input id="cf-ya"/></div>
        <div><label>Telefon *</label><input id="cf-tel"/></div>
        <div><label>E-posta</label><input id="cf-ep"/></div>
        <div><label>İl *</label>${dkSel("cf-il", opts(S.meta.cities_sorted, "İstanbul"))}</div>
        <div><label>İndirim Oranı % (0–60)</label><input id="cf-ind" type="number" value="10"/></div>
        <div><label>Kredi Limiti (₺)</label><input id="cf-kl" type="number" value="50000"/></div>
      </div>
      <label>Açık Adres *</label>
      <input id="cf-adr"/>
      <div id="cf-err" class="err-msg"></div>
      <button class="btn btn-success mt10" onclick="corpSaveFormInline()">💾 Kurumsal Müşteriyi Kaydet</button>
    </div>`;

  renderCorpTable();
  if (S.corpSelId) corpSelect(S.corpSelId);
};

function corpTab(btn, k) {
  btn.parentElement.querySelectorAll(".dk-subtab").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  $("corp-list-pane").classList.toggle("hidden", k !== "list");
  $("corp-form-pane").classList.toggle("hidden", k !== "form");
  if (k === "form" && S.corpSelId) corpPopulateForm(S.corpSelId);
}
function renderCorpTable() {
  const q = ($("corp-q") ? $("corp-q").value : "").trim().toLowerCase();
  const rows = (S.corpList || []).filter((c) => !q || `${c.firma_adi} ${c.yetkili_ad} ${c.vergi_no} ${c.il}`.toLowerCase().includes(q));
  if ($("corp-cnt")) $("corp-cnt").textContent = `Listelenen: ${rows.length} firma`;
  $("corp-tbody").innerHTML =
    rows
      .map(
        (c) => `<tr data-cid="${c.id}" class="${c.id === S.corpSelId ? "dk-row-sel" : ""}" onclick="corpSelect(${c.id})">
          <td><b>${esc(c.firma_adi)}</b></td><td>${esc(c.yetkili_ad)}</td><td>${esc(c.il)}</td>
          <td>%${fmtNum(c.indirim_orani)}</td><td>${c.aylik_gonderi_sayisi}</td><td>${fmtTL(c.aylik_gonderi_tutari)}</td>
          <td>${fmtTL(c.toplam_borc)}</td><td>${fmtTL(c.toplam_tahsilat)}</td><td><b>${fmtTL(c.bakiye)}</b></td>
          <td>${c.aktif ? "Aktif" : "Pasif"}</td>
        </tr>`
      )
      .join("") || `<tr><td colspan="10" class="muted" style="text-align:center;padding:20px">Firma bulunamadı.</td></tr>`;
}
async function corpSelect(id) {
  S.corpSelId = id;
  document.querySelectorAll("#corp-tbody tr").forEach((tr) => tr.classList.toggle("dk-row-sel", Number(tr.dataset.cid) === id));
  const c = (S.corpList || []).find((x) => x.id === id);
  if (c && $("corp-led-hdr")) {
    $("corp-led-hdr").textContent = `${c.firma_adi} • İndirim: %${fmtNum(c.indirim_orani)} • Güncel Bakiye: ${fmtTL(c.bakiye)}`;
  }
  const r = await api(`/api/corporate/${id}/ledger`);
  $("corp-led-body").innerHTML =
    (r.items || [])
      .map(
        (m) => `<tr class="${m.islem_turu === "Tahsilat" ? "dk-row-green" : ""}">
          <td>${esc(m.zaman_tr)}</td><td>${esc(m.islem_turu)}</td><td>${esc(m.takip_no || "-")}</td>
          <td>${esc(m.odeme_yontemi || "Cari Hesap")}</td>
          <td><b>${m.islem_turu === "Tahsilat" ? "-" : "+"}${fmtTL(m.tutar)}</b></td>
          <td>${esc(m.aciklama)}</td>
        </tr>`
      )
      .join("") || `<tr><td colspan="6" class="muted" style="text-align:center;padding:18px">Cari hareket bulunmuyor.</td></tr>`;
}
async function corpSavePayInline() {
  if (!S.corpSelId) return toast("⚠ Önce bir firma seçiniz.");
  $("cpy-err").textContent = "";
  try {
    await api(`/api/corporate/${S.corpSelId}/payment`, {
      method: "POST",
      body: { tutar: +$("cp-t").value, odeme_yontemi: $("cp-y").value, aciklama: $("cp-a").value },
    });
    toast("✔ Tahsilat kaydedildi ve bakiye güncellendi.");
    goPage("corporate");
  } catch (e) {
    $("cpy-err").textContent = "⚠ " + e.message;
  }
}
function corpPopulateForm(id) {
  const c = (S.corpList || []).find((x) => x.id === id);
  if (!c) return;
  $("cf-id").value = c.id;
  $("cf-fa").value = c.firma_adi || "";
  $("cf-vn").value = c.vergi_no || "";
  $("cf-ya").value = c.yetkili_ad || "";
  $("cf-tel").value = c.telefon || "";
  $("cf-ep").value = c.eposta || "";
  $("cf-il").value = c.il || "İstanbul";
  $("cf-ind").value = c.indirim_orani ?? 10;
  $("cf-kl").value = c.kredi_limiti ?? 50000;
  $("cf-adr").value = c.adres || "";
}
function corpResetForm() {
  ["cf-id", "cf-fa", "cf-vn", "cf-ya", "cf-tel", "cf-ep", "cf-adr"].forEach((k) => ($(k).value = ""));
  $("cf-ind").value = 10;
  $("cf-kl").value = 50000;
}
async function corpSaveFormInline() {
  $("cf-err").textContent = "";
  const id = $("cf-id").value ? +$("cf-id").value : null;
  try {
    await api("/api/corporate", {
      method: "POST",
      body: {
        id,
        firma_adi: $("cf-fa").value,
        vergi_no: $("cf-vn").value,
        yetkili_ad: $("cf-ya").value,
        telefon: $("cf-tel").value,
        eposta: $("cf-ep").value,
        il: $("cf-il").value,
        adres: $("cf-adr").value,
        indirim_orani: +$("cf-ind").value,
        kredi_limiti: +$("cf-kl").value,
      },
    });
    toast("✔ Kurumsal müşteri kaydedildi.");
    goPage("corporate");
  } catch (e) {
    $("cf-err").textContent = "⚠ " + e.message;
  }
}

// ============================================================================
// 8. KAPIDA ÖDEME (COD) MUTABAKATI (Screenshot 11)
// ============================================================================
PAGES.cod = async (root) => {
  $("page-title").textContent = "Kapıda Ödeme (COD) Mutabakatı";
  $("page-sub").textContent = "Kuryede → Şubede → Göndericiye Aktarıldı finansal takip ve nakit/kart mutabakatı";
  const d = await api("/api/cod");
  if (!root.isConnected) return;
  S.codAll = d.items || [];
  S.codSelId = S.codAll[0] ? S.codAll[0].id : null;
  const s = d.summary;

  root.innerHTML = `
    <div class="dk-kpi-grid dk-kpi-5">
      ${dkKpi("Bekliyor (Teslim Edilmedi)", fmtTL(s.tutarlar["Bekliyor"]), `${s.sayilar["Bekliyor"]} gönderi`, "#6B6259", "var(--text)")}
      ${dkKpi("Kuryede (Tahsil Edildi)", fmtTL(s.tutarlar["Kuryede"]), `${s.sayilar["Kuryede"]} paket zimmette`, "#EA580C", "#EA580C")}
      ${dkKpi("Şubede (Kasa Tesellüm)", fmtTL(s.tutarlar["Şubede"]), `${s.sayilar["Şubede"]} aktarım bekliyor`, "#F59E0B", "var(--text)")}
      ${dkKpi("Göndericiye Aktarıldı", fmtTL(s.tutarlar["Göndericiye Aktarıldı"]), `${s.sayilar["Göndericiye Aktarıldı"]} tamamlandı`, "#16A34A", "var(--text)")}
      ${dkKpi("⚠ Finansal Açık (Kurye+Şube)", fmtTL(s.finansal_acik), `Nakit: ${fmtTL(s.nakit_toplam)} • Kart: ${fmtTL(s.kart_toplam)}`, "#E11D48", "#E11D48", true)}
    </div>

    <div class="dk-filter-bar">
      <input id="cod-q" style="width:240px" placeholder="Takip no, gönderici, alıcı veya kurye ara..." oninput="renderCodTable()"/>
      <div style="width:170px">${dkSel("cod-f-st", `<option value="Tümü">Tümü</option>${opts(S.meta.cod_stages)}`, 'onchange="renderCodTable()"')}</div>
      <div style="width:140px">${dkSel("cod-f-m", `<option value="Tümü">Tümü</option>${opts(S.meta.cod_methods)}`, 'onchange="renderCodTable()"')}</div>
      <span id="cod-cnt" class="sm muted" style="margin-left:auto;font-weight:700">Kayıt: ${S.codAll.length}</span>
    </div>

    <div class="dk-tbl-wrap mb12" style="max-height:290px">
      <table class="dk-tbl">
        <thead><tr><th>Takip No</th><th>Mutabakat Aşaması</th><th>Tahsilat Yöntemi</th><th>Ürün Bedeli</th><th>Kargo Ücreti</th><th>Kurye</th><th>Gönderici</th><th>Alıcı</th><th>Kargo Durumu</th><th>Referans / Dekont</th></tr></thead>
        <tbody id="cod-tbody"></tbody>
      </table>
    </div>

    <div class="dk-card" style="margin-bottom:0">
      <b id="cod-sel-hdr" style="color:var(--accent);font-size:13px">İşlem yapmak için listeden bir COD kaydı seçiniz</b>
      <div id="cod-sel-ts" class="sm muted mt6"></div>
      <div class="form-grid-4 mt6">
        <div><label>Mutabakat Aşaması *</label>${dkSel("cu-st", opts(S.meta.cod_stages))}</div>
        <div><label>Tahsilat Yöntemi *</label>${dkSel("cu-m", opts(S.meta.cod_methods))}</div>
        <div><label>Tahsil Edilecek Ürün Bedeli (₺)</label><input id="cu-amt" type="number" step="0.01"/></div>
        <div><label>Dekont / IBAN / Kasa Ref Notu</label><input id="cu-n" placeholder="Slip / dekont notu..."/></div>
      </div>
      <div id="cu-err" class="err-msg"></div>
      <div class="row-between mt10">
        <div class="row gap wrap">
          <button class="btn btn-sm btn-primary" onclick="codQuickStage('Kuryede')">🛵 1. Kuryede Tahsil Edildi</button>
          <button class="btn btn-sm btn-amber" onclick="codQuickStage('Şubede')">🏢 2. Şubede Teslim Alındı</button>
          ${isAdmin() ? `<button class="btn btn-sm btn-success" onclick="codQuickStage('Göndericiye Aktarıldı')">🏦 3. Göndericiye Aktarıldı (Admin)</button>` : ""}
        </div>
        <button class="btn btn-sm btn-teal" onclick="codQuickStage()">💾 Seçili Değerle Kaydet</button>
      </div>
    </div>`;

  renderCodTable();
  if (S.codSelId) codSelect(S.codSelId);
};

function renderCodTable() {
  const q = ($("cod-q") ? $("cod-q").value : "").trim().toLowerCase();
  const st = $("cod-f-st") ? $("cod-f-st").value : "Tümü";
  const m = $("cod-f-m") ? $("cod-f-m").value : "Tümü";
  const rows = (S.codAll || []).filter((r) => {
    if (st !== "Tümü" && r.durum !== st) return false;
    if (m !== "Tümü" && r.tahsil_yontemi !== m) return false;
    if (q && !`${r.takip_no} ${r.gonderici_ad} ${r.alici_ad} ${r.kurye_adi}`.toLowerCase().includes(q)) return false;
    return true;
  });
  if ($("cod-cnt")) $("cod-cnt").textContent = `Kayıt: ${rows.length}`;
  $("cod-tbody").innerHTML =
    rows
      .map((r) => {
        const cls = [
          r.durum === "Kuryede" ? "dk-row-delayed" : r.durum === "Şubede" ? "dk-row-olive" : r.durum === "Göndericiye Aktarıldı" ? "dk-row-green" : "",
          r.id === S.codSelId ? "dk-row-sel" : "",
        ]
          .filter(Boolean)
          .join(" ");
        return `<tr data-codid="${r.id}" class="${cls}" onclick="codSelect(${r.id})">
          <td><b>${esc(r.takip_no)}</b></td><td>${esc(r.durum)}</td><td>${esc(r.tahsil_yontemi)}</td>
          <td><b>${fmtTL(r.urun_bedeli)}</b></td><td>${fmtTL(r.kargo_ucreti || 0)}</td>
          <td>${esc(r.kurye_adi || "-")}</td><td>${esc(r.gonderici_ad)}</td><td>${esc(r.alici_ad)}</td>
          <td>${esc(r.kargo_durumu)}</td><td>${esc(r.referans_notu || "-")}</td>
        </tr>`;
      })
      .join("") || `<tr><td colspan="10" class="muted" style="text-align:center;padding:20px">COD kaydı bulunamadı.</td></tr>`;
}
function codSelect(id) {
  const r = (S.codAll || []).find((x) => x.id === id);
  if (!r) return;
  S.codSelId = id;
  document.querySelectorAll("#cod-tbody tr").forEach((tr) => tr.classList.toggle("dk-row-sel", Number(tr.dataset.codid) === id));
  $("cod-sel-hdr").textContent = `Seçili COD: ${r.takip_no} • Gönderici: ${r.gonderici_ad} • Ürün Bedeli: ${fmtTL(r.urun_bedeli)} (${r.durum})`;
  $("cod-sel-ts").textContent = `Kurye Tahsilat: ${r.kurye_tahsil_zamani || "-"}  |  Şube Tesellüm: ${r.sube_teslim_zamani || "-"}  |  Gönderici Aktarım: ${r.gonderici_aktarim_zamani || "-"}`;
  $("cu-st").value = r.durum;
  $("cu-m").value = r.tahsil_yontemi || "Nakit";
  $("cu-amt").value = Number(r.urun_bedeli || 0).toFixed(2);
  $("cu-n").value = r.referans_notu || "";
  $("cu-err").textContent = "";
}
async function codQuickStage(overrideStage = null) {
  if (!S.codSelId) return toast("⚠ Önce bir COD kaydı seçiniz.");
  $("cu-err").textContent = "";
  const stage = overrideStage || $("cu-st").value;
  try {
    await api(`/api/cod/${S.codSelId}`, {
      method: "PUT",
      body: {
        new_stage: stage,
        method: $("cu-m").value === "Belirtilmedi" ? "Nakit" : $("cu-m").value,
        urun_bedeli: +$("cu-amt").value,
        ref_note: $("cu-n").value,
      },
    });
    toast(`✔ COD aşaması '${stage}' olarak güncellendi.`);
    goPage("cod");
  } catch (e) {
    $("cu-err").textContent = "⚠ " + e.message;
  }
}

// ============================================================================
// 9. GECİKME TAHMİNİ, SLA, NET KÂR & KPI HEDEFLERİ (Screenshots 12 & 13)
// ============================================================================
PAGES.analytics = async (root) => {
  $("page-title").textContent = "Gecikme Tahmini, SLA, Net Kâr & KPI Hedefleri";
  $("page-sub").textContent = "Risk skorlaması, şube/kurye hedefleri, hareketsiz kargo dedektörü ve kârlılık analizi";
  const d = await api("/api/analytics/overview");
  if (!root.isConnected) return;
  S.an = d;
  S.anRiskFilter = "Tümü";
  S.anCurTab = "risk";
  root.innerHTML = `
    <div class="dk-subtabs-wrap">
      <div class="dk-subtabs">
        <button class="dk-subtab active" onclick="anTabNew(this,'risk')">🎯 Gecikme Tahmini &amp; 60 Günlük Trend</button>
        <button class="dk-subtab" onclick="anTabNew(this,'sla')">🏆 Şube &amp; Kurye Performans Karnesi (SLA)</button>
        <button class="dk-subtab" onclick="anTabNew(this,'fin')">💹 Gelir–Gider &amp; Net Kâr</button>
        <button class="dk-subtab" onclick="anTabNew(this,'kpi')">🕵️ KPI Hedefleri &amp; Hareketsiz Kargolar</button>
      </div>
    </div>
    <div id="an-body"></div>`;
  anRender("risk");
};
function anTabNew(btn, k) {
  btn.parentElement.querySelectorAll(".dk-subtab").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  S.anCurTab = k;
  anRender(k);
}
window.anRender = function (k) {
  const d = S.an;
  const body = $("an-body");
  if (!d || !body) return;
  if (k === "risk") {
    const p = d.performance;
    body.innerHTML = `
      <div class="dk-kpi-grid dk-kpi-4">
        ${dkKpi("60 Gün Zamanında Oranı", `%${fmtNum(p.on_time_rate)}`, `${p.delivered_count} tamamlanan kargo`, "#16A34A", "var(--text)")}
        ${dkKpi("Ortalama Teslimat Süresi", `${fmtNum(p.avg_delivery_hours)} saat`, `Ort. hat hızı: ${fmtNum(p.avg_speed_kmh)} km/s`, "#0D9488", "var(--text)")}
        ${dkKpi("Yüksek Gecikme Riski", p.risk_summary["Yüksek"], "Acil müdahale önerilen", "#E11D48", "#E11D48", true)}
        ${dkKpi("Orta / Düşük Riskli", `${p.risk_summary["Orta"]} / ${p.risk_summary["Düşük"]}`, "Aktif takip edilen kargolar", "#EA580C", "var(--text)")}
      </div>
      <div class="dk-card">
        <div class="grid-2">
          <div><div class="svg-chart-title">Son 60 Günlük Teslimat Performans Trendi</div><div class="svg-chart-box">${svgGroupedDualBar(
            (p.trend_60d || []).map((b) => ({ label: b.label, a: b.on_time, b: b.late })),
            "Zamanında", "#16A34A", "Gecikmeli", "#E11D48", "left"
          )}</div></div>
          <div><div class="svg-chart-title">Aktif Kargolar Gecikme Riski Dağılımı</div><div class="svg-chart-box">${svgSingleColChart([
            { label: "Düşük Risk", v: p.risk_summary["Düşük"], color: "#16A34A" },
            { label: "Orta Risk", v: p.risk_summary["Orta"], color: "#EA580C" },
            { label: "Yüksek Risk", v: p.risk_summary["Yüksek"], color: "#E11D48" },
          ])}</div></div>
        </div>
      </div>
      <div class="dk-card" style="margin-bottom:0">
        <div class="row-between mb6">
          <b style="font-size:13px">🎯 &nbsp;Aktif Gönderiler Gecikme Riski &amp; Tahmini Gecikme Analizi (Tıkla takip et)</b>
          <div class="radar-seg" id="an-risk-seg">
            ${["Tümü", "Yüksek", "Orta", "Düşük"].map((f) => `<button type="button" class="radar-seg-btn${f === (S.anRiskFilter || "Tümü") ? " active" : ""}" onclick="anFilterRisk('${f}')">${f}</button>`).join("")}
          </div>
        </div>
        <div class="dk-tbl-wrap" style="max-height:300px">
          <table class="dk-tbl">
            <thead><tr><th>Takip No</th><th>Risk Seviyesi</th><th>Risk Skoru</th><th>Tahmini Gecikme</th><th>Güzergâh</th><th>Mevcut Durum</th><th>Mesafe / Aktarma</th><th>Planlanan ETA</th><th>Analiz &amp; Risk Gerekçeleri</th></tr></thead>
            <tbody id="an-risk-tbody"></tbody>
          </table>
        </div>
      </div>`;
    anFilterRisk(S.anRiskFilter || "Tümü");
  } else if (k === "sla") {
    const sc = d.scorecards;
    const tbl = (rows, key) => `<div class="dk-tbl-wrap mb12" style="max-height:260px"><table class="dk-tbl"><thead><tr><th>${key === "sube_adi" ? "Şube" : "Kurye"}</th><th>Not</th><th>Puan</th><th>SLA %</th><th>Ort. Saat</th><th>Teslim</th><th>Gecikmeli</th><th>İade %</th><th>Hasar %</th><th>İmzalı</th></tr></thead><tbody>${rows.map((r) => `<tr class="${r.sla_yuzde >= 90 ? "dk-row-green" : r.sla_yuzde < 75 ? "dk-row-delayed" : ""}"><td><b>${esc(r[key])}</b></td><td><span class="badge">${esc(r.karne_notu)}</span></td><td>${fmtNum(r.performans_puani)}</td><td><b>%${fmtNum(r.sla_yuzde)}</b></td><td>${fmtNum(r.ort_teslim_saat)}</td><td>${r.teslim_edilen}</td><td>${r.gecikmeli_teslim}</td><td>%${fmtNum(r.iade_orani)}</td><td>%${fmtNum(r.hasar_orani)}</td><td>${r.imzali_teslim}</td></tr>`).join("")}</tbody></table></div>`;
    body.innerHTML = `
      <div class="row-between mb6">
        <div class="dk-kpi-grid dk-kpi-4" style="flex:1;margin-bottom:0">
          ${dkKpi("Genel SLA", `%${fmtNum(sc.summary.genel_sla)}`, `${sc.summary.teslim_edilen} teslim`, "#16A34A")}
          ${dkKpi("En İyi Şube", sc.summary.en_iyi_sube || "-", "Performans lideri", "#0D9488", "var(--text)")}
          ${dkKpi("En İyi Kurye", sc.summary.en_iyi_kurye || "-", "Performans lideri", "#F59E0B", "var(--text)")}
          ${dkKpi("İmzalı Teslim", sc.summary.imzali_teslim_sayisi, "Dijital imza kanıtı", "#EA580C", "var(--text)")}
        </div>
      </div>
      <div class="row-between mt10 mb6"><h3>🏢 Şube Performans Karnesi</h3><button class="btn btn-sm btn-amber" onclick="downloadFile('/api/reports/executive.pdf')">📄 Yönetici Özet PDF Raporu</button></div>
      ${tbl(sc.branches, "sube_adi")}
      <h3 class="mb6">🛵 Kurye Performans Karnesi</h3>${tbl(sc.couriers, "kurye_adi")}`;
  } else if (k === "fin") {
    const f = d.profitability;
    body.innerHTML = `
      <div class="dk-kpi-grid dk-kpi-5">
        ${dkKpi("Brüt Kargo Geliri", fmtTL(f.brut_gelir), `${f.gonderi_sayisi} gönderi (KDV dahil)`, "#EA580C")}
        ${dkKpi(`KDV Matrahı / %${Math.round(f.kdv_orani)}`, fmtTL(f.matrah_toplam), `KDV: ${fmtTL(f.kdv_toplam)}`, "#0D9488")}
        ${dkKpi("Toplam Maliyet", fmtTL(f.toplam_maliyet), "Yakıt + Kurye + Tazminat", "#E11D48")}
        ${dkKpi("Tahmini Net Kâr", fmtTL(f.net_kar), "Matrah − Operasyonel Gider", "#16A34A", f.net_kar >= 0 ? "#16A34A" : "#E11D48")}
        ${dkKpi("Net Kâr Marjı", `%${fmtNum(f.kar_marji)}`, "Net Kâr / KDV Hariç Gelir", "#D97706")}
      </div>
      <div class="grid-2">
        <div class="svg-chart-card"><div class="svg-chart-title">Gelir–Gider Kalemleri ve Net Kâr (₺)</div><div class="svg-chart-box">${svgSingleColChart([
          { label: "Net Gelir", v: Math.round(f.matrah_toplam), color: "#0D9488" },
          { label: "Yakıt/Hat", v: Math.round(f.yakit_toplam), color: "#D97706" },
          { label: "Kurye Dağ.", v: Math.round(f.dagitim_toplam), color: "#EA580C" },
          { label: "Tazminat", v: Math.round(f.tazminat_toplam), color: "#E11D48" },
          { label: "Net Kâr", v: Math.round(Math.max(0, f.net_kar)), color: "#16A34A" },
        ])}</div></div>
        <div class="dk-card" style="margin-bottom:0"><div class="svg-chart-title" style="text-align:left;margin-bottom:8px">🛣️ Hat Bazlı Net Kârlılık (₺)</div>${barRows((f.routes || []).slice(0, 10).map((r) => [r.hat, Math.round(r.net_kar), r.net_kar >= 0 ? "var(--success)" : "var(--danger)"]))}</div>
      </div>`;
  } else {
    const kp = d.kpi_eval;
    body.innerHTML = `
      <div class="dk-kpi-grid dk-kpi-4">
        ${dkKpi("Hedefte", kp.hedefte_sayisi, "KPI hedefi tutturan", "#16A34A")}
        ${dkKpi("Hedef Altında", kp.hedef_alti_sayisi, "İyileştirme önerilen", "#E11D48")}
        ${dkKpi("Hareketsiz Kargo", (d.stale || []).length, "24 saat+ hareketsiz", "#F59E0B")}
        ${dkKpi("Toplam Hedef", (kp.rows || []).length, "Şube & kurye KPI", "#0D9488")}
      </div>
      <div class="dk-card"><b style="color:var(--danger);font-size:13.5px">🕵️ Hareketsiz ('Takılı Kalmış') Kargo Dedektörü</b>
        <div class="dk-tbl-wrap mt6" style="max-height:240px"><table class="dk-tbl"><thead><tr><th>Takip No</th><th>Hareketsiz Süre</th><th>Risk</th><th>Durum</th><th>Güzergâh</th><th>Son Tarama Şubesi</th><th>Son Hareket</th></tr></thead><tbody>
        ${(d.stale || []).map((s) => `<tr class="${s.seviye === "Kritik" ? "dk-row-delayed" : "dk-row-olive"}" onclick="openTrackingFor('${esc(s.takip_no)}')"><td><b>${esc(s.takip_no)}</b></td><td><b>${fmtNum(s.hareketsiz_saat)} saat</b></td><td>${esc(s.seviye)}</td><td>${esc(s.durum)}</td><td>${esc(s.guzergah)}</td><td>${esc(s.mevcut_sube)}</td><td>${esc(s.son_hareket)}</td></tr>`).join("") || '<tr><td colspan="7" class="muted" style="text-align:center;padding:18px">Hareketsiz kargo bulunmuyor.</td></tr>'}
        </tbody></table></div></div>
      <div class="dk-card" style="margin-bottom:0"><b style="color:var(--accent);font-size:13.5px">🎯 Aylık Şube &amp; Kurye KPI Hedef Gerçekleşme</b>
        <div class="dk-tbl-wrap mt6" style="max-height:240px"><table class="dk-tbl"><thead><tr><th>Tip</th><th>Hedef Adı</th><th>SLA Hedef / Gerçek</th><th>SLA Durumu</th><th>Ciro Hedef / Gerçek</th><th>Gerçekleşme %</th></tr></thead><tbody>
        ${(kp.rows || []).map((r) => `<tr class="${r.sla_durum === "Hedefte" ? "dk-row-green" : "dk-row-delayed"}"><td>${esc(r.hedef_tipi)}</td><td><b>${esc(r.hedef_adi)}</b></td><td>%${fmtNum(r.hedef_sla)} / %${fmtNum(r.gercek_sla)}</td><td><b>${esc(r.sla_durum)}</b></td><td>${fmtTL(r.hedef_ciro)} / ${fmtTL(r.gercek_ciro)}</td><td><b>%${fmtNum(r.ciro_yuzde)}</b></td></tr>`).join("") || '<tr><td colspan="6" class="muted" style="text-align:center;padding:18px">KPI hedefi tanımlı değil (Admin → KPI).</td></tr>'}
        </tbody></table></div></div>`;
  }
};
function anFilterRisk(mode) {
  S.anRiskFilter = mode;
  document.querySelectorAll("#an-risk-seg .radar-seg-btn").forEach((b) => b.classList.toggle("active", b.textContent.trim() === mode));
  const preds = (S.an && S.an.performance && S.an.performance.predictions) || [];
  const rows = mode === "Tümü" ? preds : preds.filter((x) => x.risk_seviyesi === mode);
  if (!$("an-risk-tbody")) return;
  $("an-risk-tbody").innerHTML =
    rows
      .map(
        (x) => `<tr class="${x.risk_seviyesi === "Yüksek" ? "dk-row-delayed" : x.risk_seviyesi === "Orta" ? "dk-row-olive" : ""}" onclick="openTrackingFor('${esc(x.takip_no)}')">
          <td><b>${esc(x.takip_no)}</b></td>
          <td><b>● ${esc(x.risk_seviyesi)}</b></td>
          <td>%${x.risk_puani}</td>
          <td>${esc(x.tahmini_gecikme_metin)}</td>
          <td>${esc(x.guzergah)}</td>
          <td>${esc(x.durum)}</td>
          <td>${Math.round(x.mesafe_km || 0)} km / ${x.kalan_aktarma} akt.</td>
          <td>${esc(x.eta || "-")}</td>
          <td>${esc(x.nedenler)}</td>
        </tr>`
      )
      .join("") || `<tr><td colspan="9" class="muted" style="text-align:center;padding:20px">Bu risk seviyesinde aktif gönderi yok.</td></tr>`;
}

// ============================================================================
// 10. ARAÇ FİLOSU VE KURYE YÖNETİMİ (Screenshot 14)
// ============================================================================
PAGES.fleet = async (root) => {
  $("page-title").textContent = "Araç Filosu ve Kurye Yönetimi";
  $("page-sub").textContent = "Plaka, araç tipi, ağırlık/desi kapasitesi, bakım durumu ve kurye performans özeti";
  const [d, br] = await Promise.all([api("/api/fleet"), api("/api/branches")]);
  if (!root.isConnected) return;
  S.flList = d.vehicles || [];
  S.flCouriers = d.couriers || [];
  S.flCourierStats = d.courier_summary || [];
  S.flBranches = (br.items || []).map((b) => b.sube_adi);
  S.flSelId = null;

  const bkm = S.flList.filter((v) => v.durum === "Bakımda").length;
  root.innerHTML = `
    <div class="dk-subtabs-wrap">
      <div class="dk-subtabs">
        <button class="dk-subtab active" onclick="flTab(this,'veh')">🚛 Araç Filosu Yönetimi</button>
        <button class="dk-subtab" onclick="flTab(this,'cour')">🛵 Kurye Zimmet ve Performans Özeti</button>
      </div>
    </div>

    <div id="fl-veh-pane">
      <div class="dk-filter-bar">
        <input id="fl-q" style="width:260px" placeholder="Plaka, araç tipi, şube veya kurye ara..." oninput="renderFleetTable()"/>
        <div style="width:165px">${dkSel("fl-f-st", `<option value="Tümü">Tüm Durumlar</option>${opts(S.meta.vehicle_statuses)}`, 'onchange="renderFleetTable()"')}</div>
        <span id="fl-cnt" class="sm muted" style="margin-left:auto;font-weight:700">Filo: ${S.flList.length} araç • Bakımda: ${bkm} • Listelenen: ${S.flList.length}</span>
      </div>

      <div class="dk-tbl-wrap mb12" style="max-height:320px">
        <table class="dk-tbl">
          <thead><tr><th>Plaka</th><th>Araç Tipi</th><th>Durum</th><th>Bağlı Şube / Aktarma</th><th>Yük / Maks. Ağırlık</th><th>Yük / Maks. Desi</th><th>Doluluk %</th><th>Aktif Kargo</th><th>Varsayılan Kurye</th></tr></thead>
          <tbody id="fl-tbody"></tbody>
        </table>
      </div>

      <div class="dk-card" style="margin-bottom:0">
        <div class="row-between mb6">
          <b style="color:var(--accent);font-size:13.5px">Araç Ekle veya Güncelle (Bakımdaki araçlar kargoya atanamaz)</b>
          <div class="row gap">
            <button class="btn btn-sm btn-ghost" onclick="flResetForm()">＋ Yeni Araç Modu</button>
            ${isAdmin() ? `<button class="btn btn-sm btn-danger" onclick="if(S.flSelId)delVehicle(S.flSelId)">🗑️ Sil</button>` : ""}
          </div>
        </div>
        <input id="vf-id" type="hidden" value=""/>
        <div class="form-grid-4">
          <div><label>Araç Plakası *</label><input id="vf-p" placeholder="34 KRG 999"/></div>
          <div><label>Araç Tipi *</label>${dkSel("vf-t", opts(S.meta.vehicle_types, "Panelvan"))}</div>
          <div><label>Maks. Ağırlık (kg) *</label><input id="vf-kg" type="number" value="1500"/></div>
          <div><label>Maks. Desi Kapasitesi *</label><input id="vf-ds" type="number" value="1800"/></div>
          <div><label>Bağlı Olduğu Şube *</label>${dkSel("vf-sb", opts(S.flBranches))}</div>
          <div><label>Araç Durumu *</label>${dkSel("vf-st", opts(S.meta.vehicle_statuses, "Müsait"))}</div>
          <div><label>Varsayılan Kurye</label>${dkSel("vf-ky", `<option value=""></option>${opts(S.flCouriers.map((c) => c.ad_soyad))}`)}</div>
          <div>
            <label>Notlar &amp; Kaydet</label>
            <div class="row gap"><input id="vf-n" style="flex:1" placeholder="Bakım / araç notu"/><button class="btn btn-success" onclick="flSaveInline()">💾 Kaydet</button></div>
          </div>
        </div>
        <div id="vf-err" class="err-msg"></div>
      </div>
    </div>

    <div id="fl-cour-pane" class="hidden dk-card">
      <h3 class="mb12">🛵 Aktif Kurye Zimmet ve Teslimat Özeti</h3>
      <div class="dk-tbl-wrap">
        <table class="dk-tbl">
          <thead><tr><th>Kurye Ad Soyad</th><th>Kullanıcı Adı</th><th>Bağlı Şube</th><th>Zimmetli Araçlar</th><th>Aktif Kargo</th><th>Aktif Yük (kg)</th><th>Gecikmiş</th><th>Teslim Edilen</th></tr></thead>
          <tbody>
            ${S.flCourierStats
              .map(
                (c) => `<tr class="${c.gecikmis > 0 ? "dk-row-delayed" : c.aktif_kargo > 0 ? "dk-row-olive" : "dk-row-green"}">
                  <td><b>${esc(c.ad_soyad)}</b></td><td>${esc(c.kullanici_adi)}</td><td>${esc(c.bagli_sube)}</td>
                  <td>${esc(c.araclar)}</td><td><b>${c.aktif_kargo}</b></td><td>${fmtNum(c.aktif_kg)} kg</td>
                  <td>${c.gecikmis}</td><td><b>${c.teslim_edilen}</b></td>
                </tr>`
              )
              .join("") || `<tr><td colspan="8" class="muted" style="text-align:center;padding:20px">Aktif kurye kaydı yok.</td></tr>`}
          </tbody>
        </table>
      </div>
    </div>`;

  renderFleetTable();
};

function flTab(btn, k) {
  btn.parentElement.querySelectorAll(".dk-subtab").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  $("fl-veh-pane").classList.toggle("hidden", k !== "veh");
  $("fl-cour-pane").classList.toggle("hidden", k !== "cour");
}
function renderFleetTable() {
  const q = ($("fl-q") ? $("fl-q").value : "").trim().toLowerCase();
  const st = $("fl-f-st") ? $("fl-f-st").value : "Tümü";
  const rows = (S.flList || []).filter((v) => {
    if (st !== "Tümü" && v.durum !== st) return false;
    if (q && !`${v.plaka} ${v.arac_tipi} ${v.bagli_sube} ${v.varsayilan_kurye}`.toLowerCase().includes(q)) return false;
    return true;
  });
  const bkm = (S.flList || []).filter((v) => v.durum === "Bakımda").length;
  if ($("fl-cnt")) $("fl-cnt").textContent = `Filo: ${(S.flList || []).length} araç • Bakımda: ${bkm} • Listelenen: ${rows.length}`;
  $("fl-tbody").innerHTML =
    rows
      .map((v) => {
        const cls = [
          v.durum === "Müsait" ? "dk-row-green" : v.durum === "Seferde" ? "dk-row-olive" : "dk-row-delayed",
          v.id === S.flSelId ? "dk-row-sel" : "",
        ]
          .filter(Boolean)
          .join(" ");
        return `<tr data-vid="${v.id}" class="${cls}" onclick="flSelect(${v.id})">
          <td><b>${esc(v.plaka)}</b></td><td>${esc(v.arac_tipi)}</td><td>${esc(v.durum)}</td>
          <td>${esc(v.bagli_sube)}</td>
          <td>${fmtNum(v.mevcut_agirlik_kg || 0)} / ${Math.round(v.max_agirlik_kg || 0)} kg</td>
          <td>${fmtNum(v.mevcut_desi || 0)} / ${Math.round(v.max_desi || 0)} desi</td>
          <td>%${fmtNum(v.doluluk_yuzde || 0)}</td>
          <td>${v.aktif_kargo_sayisi || 0}</td>
          <td>${esc(v.varsayilan_kurye || "-")}</td>
        </tr>`;
      })
      .join("") || `<tr><td colspan="9" class="muted" style="text-align:center;padding:20px">Araç bulunamadı.</td></tr>`;
}
function flSelect(id) {
  const v = (S.flList || []).find((x) => x.id === id);
  if (!v) return;
  S.flSelId = id;
  document.querySelectorAll("#fl-tbody tr").forEach((tr) => tr.classList.toggle("dk-row-sel", Number(tr.dataset.vid) === id));
  $("vf-id").value = v.id;
  $("vf-p").value = v.plaka || "";
  $("vf-t").value = v.arac_tipi || "Panelvan";
  $("vf-kg").value = v.max_agirlik_kg || 1500;
  $("vf-ds").value = v.max_desi || 1800;
  if ([...$("vf-sb").options].some((o) => o.value === v.bagli_sube)) $("vf-sb").value = v.bagli_sube;
  $("vf-st").value = v.durum || "Müsait";
  $("vf-ky").value = v.varsayilan_kurye || "";
  $("vf-n").value = v.notlar || "";
  $("vf-err").textContent = "";
}
function flResetForm() {
  S.flSelId = null;
  document.querySelectorAll("#fl-tbody tr").forEach((tr) => tr.classList.remove("dk-row-sel"));
  $("vf-id").value = "";
  $("vf-p").value = "";
  $("vf-t").value = "Panelvan";
  $("vf-kg").value = 1500;
  $("vf-ds").value = 1800;
  $("vf-st").value = "Müsait";
  $("vf-ky").value = "";
  $("vf-n").value = "";
  $("vf-err").textContent = "";
}
async function flSaveInline() {
  $("vf-err").textContent = "";
  const id = $("vf-id").value ? +$("vf-id").value : null;
  try {
    await api("/api/fleet", {
      method: "POST",
      body: {
        id,
        plaka: $("vf-p").value,
        arac_tipi: $("vf-t").value,
        max_agirlik_kg: +$("vf-kg").value,
        max_desi: +$("vf-ds").value,
        bagli_sube: $("vf-sb").value,
        durum: $("vf-st").value,
        varsayilan_kurye: $("vf-ky").value,
        notlar: $("vf-n").value,
      },
    });
    toast("✔ Araç bilgisi kaydedildi.");
    goPage("fleet");
  } catch (e) {
    $("vf-err").textContent = "⚠ " + e.message;
  }
}

// ============================================================================
// 11. YÖNETİCİ (ADMİN) KONTROL PANELİ — YALNIZCA LOCALDE AÇIK (Screenshot 15)
// ============================================================================
PAGES.admin = async (root) => {
  $("page-title").textContent = "Yönetici (Admin) Kontrol Paneli";
  $("page-sub").textContent = "Kullanıcı/rol yönetimi, denetim kayıtları, ayarlar/tarifeler, yedekleme ve çöp kutusu";
  const d = await api("/api/admin/overview");
  if (!root.isConnected) return;
  S.adm = d;
  S.admTab = S.admTab || "users";
  S.admSelUid = null;

  const tabs = [
    ["users", "👥 Kullanıcı & Rol Yönetimi"],
    ["audit", "📋 Denetim Kayıtları"],
    ["notifs", "📩 Müşteri Bildirimleri"],
    ["settings", "⚙️ Genel Ayarlar & Tarifeler"],
    ["db", "💾 Veritabanı & Demo"],
    ["trash", "🗑️ Çöp Kutusu (Geri Al)"],
  ];
  root.innerHTML = `
    <div class="dk-subtabs-wrap">
      <div class="dk-subtabs">
        ${tabs.map(([k, l]) => `<button class="dk-subtab${k === S.admTab ? " active" : ""}" onclick="admTabNew(this,'${k}')">${l}</button>`).join("")}
      </div>
    </div>
    <div id="adm-body"></div>`;
  admRender(S.admTab);
};

function admTabNew(btn, k) {
  btn.parentElement.querySelectorAll(".dk-subtab").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  S.admTab = k;
  admRender(k);
}

window.admRender = async function (k) {
  const d = S.adm;
  const b = $("adm-body");
  if (!d || !b) return;

  if (k === "users") {
    const branches = d.branches || ["Genel Merkez"];
    b.innerHTML = `
      <div class="dk-tbl-wrap mb12" style="max-height:330px">
        <table class="dk-tbl">
          <thead>
            <tr><th>ID</th><th>Kullanıcı Adı</th><th>Ad Soyad</th><th>E-posta</th><th>Şehir</th><th>Rol</th><th>Bağlı Şube</th><th>Durum</th><th>Kayıt Tarihi</th></tr>
          </thead>
          <tbody id="adm-u-tbody">
            ${(d.users || [])
              .map((u) => {
                const cls = !u.aktif ? "dk-row-delayed" : u.rol === "Yönetici" ? "dk-row-olive" : "";
                return `<tr data-uid="${u.id}" class="${cls}" onclick="admSelectUser(${u.id})">
                  <td>${u.id}</td>
                  <td><b>${esc(u.kullanici_adi)}</b></td>
                  <td>${esc(u.ad_soyad)}</td>
                  <td>${esc(u.eposta || "-")}</td>
                  <td>${esc(u.sehir || "İstanbul")}</td>
                  <td>${esc(u.rol)}</td>
                  <td>${esc(u.bagli_sube || "Genel Merkez")}</td>
                  <td>${u.aktif ? "Aktif" : "Pasif"}</td>
                  <td>${esc(u.kayit_tr || u.olusturma_zamani || "-")}</td>
                </tr>`;
              })
              .join("")}
          </tbody>
        </table>
      </div>

      <div class="dk-card" style="margin-bottom:0">
        <div class="row-between mb6">
          <b id="adm-u-hdr" style="color:var(--accent);font-size:13.5px">Yeni Kullanıcı Ekle veya Seçili Kullanıcıyı Düzenle</b>
          <div class="row gap">
            <button class="btn btn-sm btn-ghost" onclick="admResetUserForm()">＋ Yeni Kullanıcı Modu</button>
            <button class="btn btn-sm btn-danger" onclick="admDeleteSelectedUser()">🗑️ Kullanıcıyı Sil</button>
          </div>
        </div>
        <input id="au-id" type="hidden" value=""/>
        <div class="form-grid-4">
          <div><label>Kullanıcı Adı *</label><input id="au-u" placeholder="örn. personel2"/></div>
          <div><label>Ad Soyad *</label><input id="au-n" placeholder="Ad Soyad"/></div>
          <div><label>Rol *</label>${dkSel("au-r", opts(S.meta.roles, "Şube Personeli"))}</div>
          <div><label>Bağlı Şube</label>${dkSel("au-sb", opts(branches, "Genel Merkez"))}</div>
        </div>
        <div class="adm-user-row2 mt6">
          <div>
            <label>Şifre (Güncellemede boş bırakılırsa değişmez)</label>
            <input id="au-p" type="password" placeholder="En az 4 karakter (hashlib PBKDF2-SHA256 ile saklanır)"/>
          </div>
          <label class="inline-chk dk-chk-orange" style="align-self:end;padding-bottom:8px">
            <input id="au-ak" type="checkbox" checked/> <b>Hesap Aktif (Giriş Yapabilir)</b>
          </label>
          <div style="align-self:end">
            <button class="btn btn-success btn-full" onclick="admSaveUserInline()">💾 Kaydet / Güncelle</button>
          </div>
        </div>
        <div id="au-err" class="err-msg"></div>
      </div>`;
  } else if (k === "audit") {
    b.innerHTML = `
      <div class="dk-filter-bar">
        <input id="au-fu" style="width:170px" placeholder="Kullanıcı adı..."/>
        <input id="au-ft" style="width:170px" placeholder="Takip numarası..."/>
        <div style="width:220px">${dkSel("au-fa", `<option value="">Tüm İşlemler</option>${opts(S.meta.audit_action_types)}`)}</div>
        <button class="btn btn-sm btn-primary" onclick="admLoadAudit()">🔍 Filtrele</button>
        <button class="btn btn-sm btn-ghost" onclick="$('au-fu').value='';$('au-ft').value='';$('au-fa').value='';admLoadAudit()">Sıfırla</button>
        <span id="au-cnt" class="sm muted" style="margin-left:auto;font-weight:700"></span>
      </div>
      <div id="au-out"></div>`;
    admLoadAudit();
  } else if (k === "notifs") {
    b.innerHTML = `
      <div class="dk-filter-bar">
        <input id="anf-q" style="width:230px" placeholder="Takip no veya alıcı ara..." onkeydown="if(event.key==='Enter')admLoadNotifs()"/>
        <div style="width:140px">${dkSel("anf-c", `<option value="Tümü">Tümü</option><option value="SMS">SMS</option><option value="E-posta">E-posta</option>`, 'onchange="admLoadNotifs()"')}</div>
        <button class="btn btn-sm btn-primary" onclick="admLoadNotifs()">🔍 Filtrele</button>
        <span id="anf-cnt" class="sm muted" style="margin-left:auto;font-weight:700"></span>
      </div>
      <div id="anf-out"></div>`;
    admLoadNotifs();
  } else if (k === "settings") {
    const st = d.settings || {};
    const keys = [
      ["firma_adi", "Firma Adı (PDF & Etiket)"], ["firma_alt_baslik", "Firma Alt Başlığı"], ["kdv_orani", "KDV Oranı (%)"],
      ["baz_ucret", "Baz Ücret (₺)"], ["kg_desi_birim_ucret", "Kg/Desi Birim Ücreti (₺)"], ["km_birim_ucret", "Km Birim Ücreti (₺)"],
      ["kirilabilir_ucret", "Kırılabilir Ek Ücret (₺)"], ["soguk_zincir_ucret", "Soğuk Zincir Ek Ücret (₺)"], ["ekspres_ucret", "Ekspres Ek Ücret (₺)"],
      ["hassas_ucret", "Hassas / Sıvı Ek Ücret (₺)"], ["kapida_odeme_ucret", "Kapıda Ödeme Hizmet Bedeli (₺)"],
      ["km_yakit_maliyet", "Km Yakıt/Hat Maliyeti (₺)"], ["kurye_teslim_maliyet", "Kurye Teslimat Maliyeti (₺)"],
    ];
    b.innerHTML = `
      <div class="dk-card">
        <b style="color:var(--accent);font-size:13.5px">⚙️ Genel Firma Bilgileri, Tarife ve Maliyet Parametreleri</b>
        <div class="form-grid-3 mt6">${keys.map(([k2, l]) => `<div><label>${l}</label><input class="set-in" data-k="${k2}" value="${esc(st[k2] || "")}"/></div>`).join("")}</div>
        <div id="set-err" class="err-msg"></div>
        <button class="btn btn-success mt10" onclick="saveSettings()">💾 Ayarları &amp; Tarifeleri Kaydet</button>
      </div>
      <div class="dk-card" style="margin-bottom:0">
        <b style="color:var(--teal);font-size:13.5px">🎯 Aylık Şube &amp; Kurye KPI Hedefleri</b>
        <div class="form-grid-4 mt6">
          <div><label>Hedef Tipi</label>${dkSel("kp-t", `<option>Şube</option><option>Kurye</option>`)}</div>
          <div><label>Şube / Kurye Adı</label><input id="kp-a" placeholder="Örn. Ankara Çankaya Şubesi"/></div>
          <div><label>SLA Hedef (%)</label><input id="kp-s" type="number" value="92"/></div>
          <div><label>Aylık Ciro Hedef (₺)</label><div class="row gap"><input id="kp-c" type="number" value="25000" style="flex:1"/><button class="btn btn-sm btn-success" onclick="saveKpi()">＋ Ekle</button></div></div>
        </div>
        <div id="kp-err" class="err-msg"></div>
        <div class="dk-tbl-wrap mt6" style="max-height:210px">
          <table class="dk-tbl">
            <thead><tr><th>Tip</th><th>Hedef Adı</th><th>SLA Hedef %</th><th>Aylık Ciro Hedef</th><th>Hareketsiz Eşik</th><th>İşlem</th></tr></thead>
            <tbody>
              ${(d.kpi_targets || []).map((t) => `<tr><td>${esc(t.hedef_tipi)}</td><td><b>${esc(t.hedef_adi)}</b></td><td>%${fmtNum(t.sla_hedef_yuzde)}</td><td>${fmtTL(t.aylik_ciro_hedef)}</td><td>${esc(t.hareketsiz_esik_saat)} saat</td><td><button class="btn btn-sm btn-danger" onclick="delKpi(${t.id})">🗑️</button></td></tr>`).join("") || '<tr><td colspan="6" class="muted" style="text-align:center;padding:16px">KPI hedefi tanımlı değil.</td></tr>'}
            </tbody>
          </table>
        </div>
      </div>`;
  } else if (k === "db") {
    const s = d.db_summary || { counts: {}, size_kb: 0 };
    const cs = d.cache_stats || { size: 0, hits: 0, ttl_s: 60 };
    b.innerHTML = `
      <div class="dk-kpi-grid dk-kpi-6">
        ${dkKpi("Kargolar", s.counts.kargolar ?? 0, "Kayıtlı gönderi", "#EA580C")}
        ${dkKpi("Şubeler", s.counts.subeler ?? 0, "81 il şube/aktarma", "#0D9488")}
        ${dkKpi("Araçlar", s.counts.araclar ?? 0, "Kayıtlı filo", "#F59E0B")}
        ${dkKpi("Kullanıcılar", s.counts.kullanicilar ?? 0, "Sistem hesapları", "#16A34A")}
        ${dkKpi("SQLite Boyutu", `${fmtNum(s.size_kb)} KB`, "WAL + UNIQUE INDEX", "#8B5CF6")}
        ${dkKpi("RAM Önbellek", `${cs.size} kayıt`, `${cs.hits} isabet • ${cs.ttl_s}s TTL`, "#0EA5E9")}
      </div>
      <div class="dk-card" style="margin-bottom:0">
        <b style="color:var(--accent);font-size:14px">💾 Veritabanı Yedekleme, Zengin Demo Verisi ve Sıfırlama</b>
        <p class="muted sm mt6 mb12">Yerel SQLite veritabanının tam yedeğini alabilir, sunum için 81 ilden gerçekçi 60 günlük demo verisi yükleyebilir veya veritabanını temizleyebilirsiniz.</p>
        <div class="row gap wrap">
          <button class="btn btn-teal" onclick="admDemo('load')">📦 Zengin Demo Verisi Yükle (81 İl)</button>
          <button class="btn btn-amber" onclick="downloadFile('/api/admin/backup.db')">💾 SQLite Yedeği İndir (.db)</button>
          <button class="btn btn-success" onclick="downloadFile('/api/export/excel')">📗 Excel Yedek (.xlsx)</button>
          <button class="btn btn-danger" onclick="admDemo('reset')">⚠️ Veritabanını Sıfırla</button>
        </div>
      </div>`;
  } else if (k === "trash") {
    b.innerHTML = `
      <div class="dk-tbl-wrap" style="max-height:430px">
        <table class="dk-tbl">
          <thead><tr><th>Tür</th><th>Kayıt Başlığı</th><th>Silen Kullanıcı</th><th>Silme Zamanı</th><th>İşlemler</th></tr></thead>
          <tbody>
            ${(d.trash || []).map((t) => `<tr><td><b>${esc(t.kayit_turu)}</b></td><td>${esc(t.kayit_baslik)}</td><td>${esc(t.silen_kullanici)}</td><td>${esc(t.silme_zamani)}</td>
              <td><div class="row gap"><button class="btn btn-sm btn-success" onclick="trashAct(${t.id},'restore')">↩️ Geri Al</button><button class="btn btn-sm btn-danger" onclick="trashAct(${t.id},'purge')">✖ Kalıcı Sil</button></div></td></tr>`).join("") || '<tr><td colspan="5" class="muted" style="text-align:center;padding:28px">Çöp kutusu boş.</td></tr>'}
          </tbody>
        </table>
      </div>`;
  }
};

function admSelectUser(uid) {
  const u = (S.adm && S.adm.users ? S.adm.users : []).find((x) => x.id === uid);
  if (!u) return;
  S.admSelUid = uid;
  document.querySelectorAll("#adm-u-tbody tr").forEach((tr) => tr.classList.toggle("dk-row-sel", Number(tr.dataset.uid) === uid));
  $("adm-u-hdr").textContent = `Seçili Kullanıcıyı Düzenle: ${u.kullanici_adi} (${u.ad_soyad})`;
  $("au-id").value = u.id;
  $("au-u").value = u.kullanici_adi;
  $("au-u").disabled = true;
  $("au-n").value = u.ad_soyad || "";
  $("au-r").value = u.rol || "Şube Personeli";
  if (![...$("au-sb").options].some((o) => o.value === u.bagli_sube)) {
    $("au-sb").insertAdjacentHTML("afterbegin", `<option value="${esc(u.bagli_sube || "Genel Merkez")}">${esc(u.bagli_sube || "Genel Merkez")}</option>`);
  }
  $("au-sb").value = u.bagli_sube || "Genel Merkez";
  $("au-p").value = "";
  $("au-ak").checked = !!u.aktif;
  $("au-err").textContent = "";
}
function admResetUserForm() {
  S.admSelUid = null;
  document.querySelectorAll("#adm-u-tbody tr").forEach((tr) => tr.classList.remove("dk-row-sel"));
  $("adm-u-hdr").textContent = "Yeni Kullanıcı Ekle veya Seçili Kullanıcıyı Düzenle";
  $("au-id").value = "";
  $("au-u").value = "";
  $("au-u").disabled = false;
  $("au-n").value = "";
  $("au-r").value = "Şube Personeli";
  $("au-sb").value = "Genel Merkez";
  $("au-p").value = "";
  $("au-ak").checked = true;
  $("au-err").textContent = "";
}
async function admSaveUserInline() {
  $("au-err").textContent = "";
  const id = $("au-id").value ? +$("au-id").value : null;
  try {
    if (id) {
      await api(`/api/admin/users/${id}`, {
        method: "PUT",
        body: { ad_soyad: $("au-n").value, rol: $("au-r").value, bagli_sube: $("au-sb").value, aktif: $("au-ak").checked ? 1 : 0, yeni_sifre: $("au-p").value },
      });
      toast("✔ Kullanıcı güncellendi.");
    } else {
      await api("/api/admin/users", {
        method: "POST",
        body: { kullanici_adi: $("au-u").value, sifre: $("au-p").value, ad_soyad: $("au-n").value, rol: $("au-r").value, bagli_sube: $("au-sb").value },
      });
      toast("✔ Yeni kullanıcı oluşturuldu.");
    }
    goPage("admin");
  } catch (e) {
    $("au-err").textContent = "⚠ " + e.message;
  }
}
async function admDeleteSelectedUser() {
  if (!S.admSelUid) return toast("⚠ Silmek için tablodan bir kullanıcı seçiniz.");
  await delUser(S.admSelUid);
}
async function admLoadAudit() {
  const p = new URLSearchParams({ user_filter: $("au-fu").value, tracking_query: $("au-ft").value, action_filter: $("au-fa").value });
  const r = await api(`/api/admin/audit?${p}`);
  if ($("au-cnt")) $("au-cnt").textContent = `Kayıt: ${(r.items || []).length}`;
  $("au-out").innerHTML = `<div class="dk-tbl-wrap" style="max-height:410px"><table class="dk-tbl">
    <thead><tr><th>Zaman</th><th>Kullanıcı</th><th>Rol</th><th>İşlem Türü</th><th>Takip No</th><th>Detay</th></tr></thead>
    <tbody>${(r.items || []).map((a) => `<tr><td>${esc(a.zaman_tr)}</td><td><b>${esc(a.kullanici_adi)}</b></td><td>${esc(a.kullanici_rol)}</td><td>${esc(a.islem_turu)}</td><td>${esc(a.takip_no || "-")}</td><td style="white-space:normal">${esc(a.detay)}</td></tr>`).join("") || '<tr><td colspan="6" class="muted" style="text-align:center;padding:22px">Denetim kaydı bulunamadı.</td></tr>'}</tbody>
  </table></div>`;
}
async function admLoadNotifs() {
  const p = new URLSearchParams({ q: $("anf-q").value, channel: $("anf-c").value });
  const r = await api(`/api/admin/notifications?${p}`);
  if ($("anf-cnt")) $("anf-cnt").textContent = `Kayıt: ${(r.items || []).length}`;
  $("anf-out").innerHTML = `<div class="dk-tbl-wrap" style="max-height:410px"><table class="dk-tbl">
    <thead><tr><th>Zaman</th><th>Kanal</th><th>Takip No</th><th>Alıcı &amp; İletişim</th><th>Konu</th><th>Mesaj Taslağı</th></tr></thead>
    <tbody>${(r.items || []).map((n) => `<tr><td>${esc(n.zaman_tr)}</td><td><span class="badge" style="background:${n.kanal === "SMS" ? "var(--teal)" : "var(--amber)"}">${esc(n.kanal)}</span></td><td><b>${esc(n.takip_no)}</b></td><td>${esc(n.alici_ad)} (${esc(n.alici_iletisim)})</td><td>${esc(n.konu)}</td><td style="white-space:normal">${esc((n.mesaj || "").slice(0, 180))}</td></tr>`).join("") || '<tr><td colspan="6" class="muted" style="text-align:center;padding:22px">Müşteri bildirimi bulunamadı.</td></tr>'}</tbody>
  </table></div>`;
}
