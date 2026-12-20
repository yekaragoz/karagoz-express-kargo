/* Karagöz Express Lojistik — Web & Mobil PWA İstemcisi (Vanilla JS, sıfır harici bağımlılık)
 * - 0ms açılış: Takip kutusu sunucuyu beklemeden çizilir, /api/health 10 dk'da bir sessizce pinglenir
 * - localStorage son aramalar + Stale-While-Revalidate + yazarken (debounce) prefetch
 * - Rol bazlı 16 ekran, 81 il GeoJSON haritası yalnızca ihtiyaç olduğunda (lazy) yüklenir
 */
"use strict";

// ============================================================================
// 0. GENEL DURUM & YARDIMCILAR
// ============================================================================
const LS_TOKEN = "krg_token";
const LS_USER = "krg_user";
const LS_THEME = "krg_theme";
const LS_RECENT = "krg_recent_tracks_v2";
const LS_SNAPS = "krg_track_snaps_v2";
const HEALTH_INTERVAL_MS = 600000;

const S = {
  token: localStorage.getItem(LS_TOKEN) || "",
  user: null,
  allowed: [],
  isDemo: false,
  meta: null,
  page: "dashboard",
  prefetch: new Map(), // takip_no -> {ts, data}
  geo: null,
  geoPaths: null,
  geoRadarPaths: null,
  radar: null,
  opRows: [],
  opPage: 1,
  opSmart: null,
  navSeq: 0,
  maps: {},
};

const NAV_CATALOG = [
  ["dashboard", "📊", "Ana Panel", "81 İl Canlı Lojistik Operasyon Özeti"],
  ["courier_panel", "🛵", "Zimmetli Kargolarım", "Akıllı dağıtım sırası, 4 haneli PIN ve dijital imza"],
  ["tracking", "🧭", "Kargo Sorgulama & Rota", "RAM önbellekli takip, rota haritası ve hareket çizelgesi"],
  ["radar", "🛰️", "Canlı Filo Radarı", "Gerçek 81 il sınırlı GeoJSON haritada tüm aktif kargo ve araçların anlık takibi"],
  ["operations", "🚚", "Operasyon & Liste", "Filtreli liste, akıllı arama ve operasyon güncelleme"],
  ["new_shipment", "📦", "Yeni Kargo Oluştur", "Haversine mesafe, otomatik takip no ve canlı tarife"],
  ["quick_scan", "⚡", "Hızlı Okut-Geç", "Seri Barkod/QR kabul-sevkiyat, tek tuşla toplu şube/araç güncelleme ve sesli onay"],
  ["voyages", "📋", "Sefer & Manifesto", "Toplu araç yükleme ve PDF manifesto"],
  ["corporate", "🏛️", "Kurumsal Cari", "İndirimli tarife, tahsilat ve hesap ekstresi"],
  ["cod", "💵", "Kapıda Ödeme (COD)", "Kuryede → Şubede → Göndericiye mutabakat"],
  ["claims", "🛡️", "Hasar, İade & Tazminat", "2. dağıtım, iade kargosu ve tazminat talepleri"],
  ["analytics", "📈", "Analiz, SLA & Kâr", "Gecikme riski, performans karnesi ve kârlılık"],
  ["calendar", "📅", "Lojistik Takvimi", "Yaklaşan ETA, sefer ve araç bakım hatırlatmaları"],
  ["period_reports", "📑", "Dönemsel Raporlar", "Tarih / bölge / ödeme türüne göre rapor"],
  ["branches", "🏢", "Şube & Aktarma", "81 il şube ve aktarma merkezi yönetimi"],
  ["fleet", "🚛", "Araç Filosu & Kurye", "Kapasite, bakım durumu ve doluluk"],
  ["admin", "⚙️", "Admin Paneli", "Kullanıcılar, denetim, ayarlar, demo ve çöp kutusu"],
];

const $ = (id) => document.getElementById(id);
const esc = (v) =>
  String(v === null || v === undefined ? "" : v)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
const fmtTL = (n) =>
  (Number(n) || 0).toLocaleString("tr-TR", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + " ₺";
const fmtNum = (n, d = 1) => (Number(n) || 0).toLocaleString("tr-TR", { maximumFractionDigits: d });
const opts = (list, sel) =>
  (list || []).map((x) => `<option value="${esc(x)}"${x === sel ? " selected" : ""}>${esc(x)}</option>`).join("");
const nowLocalInput = () => {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 16);
};
const inputToIso = (v) => (v ? v.replace("T", " ").slice(0, 16) : "");
const debounceTimers = {};
function debounce(key, ms, fn) {
  clearTimeout(debounceTimers[key]);
  debounceTimers[key] = setTimeout(fn, ms);
}

function toast(msg, ms = 2600) {
  const t = $("toast");
  t.textContent = msg;
  t.classList.remove("hidden");
  clearTimeout(toast._t);
  toast._t = setTimeout(() => t.classList.add("hidden"), ms);
}

function openModal(title, html) {
  $("modal-title").textContent = title;
  $("modal-body").innerHTML = html;
  $("modal-wrap").classList.remove("hidden");
}
function closeModal() {
  if (typeof stopCameraQr === "function") stopCameraQr();
  $("modal-wrap").classList.add("hidden");
  $("modal-body").innerHTML = "";
}

async function api(path, { method = "GET", body = null, auth = true } = {}) {
  const headers = { Accept: "application/json" };
  if (body !== null) headers["Content-Type"] = "application/json";
  if (auth && S.token) headers.Authorization = `Bearer ${S.token}`;
  let res;
  try {
    res = await fetch(path, { method, headers, body: body !== null ? JSON.stringify(body) : undefined });
  } catch (_e) {
    throw new Error("Sunucuya ulaşılamadı. İnternet bağlantınızı kontrol ediniz.");
  }
  let data = null;
  try {
    data = await res.json();
  } catch (_e) {
    data = null;
  }
  if (!res.ok) {
    if (res.status === 401 && auth && S.token) {
      logout(true);
    }
    const detail = data && data.detail ? (typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail)) : `HTTP ${res.status}`;
    throw new Error(detail);
  }
  return data;
}

async function downloadFile(path) {
  try {
    toast("⏳ Dosya hazırlanıyor...");
    const res = await fetch(path, { headers: { Authorization: `Bearer ${S.token}` } });
    if (!res.ok) {
      let msg = `HTTP ${res.status}`;
      try {
        msg = (await res.json()).detail || msg;
      } catch (_e) {}
      throw new Error(msg);
    }
    const blob = await res.blob();
    const cd = res.headers.get("Content-Disposition") || "";
    const m = cd.match(/filename="([^"]+)"/);
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = m ? m[1] : "karagoz_express_dosya";
    document.body.appendChild(a);
    a.click();
    setTimeout(() => {
      URL.revokeObjectURL(a.href);
      a.remove();
    }, 1500);
    toast("✔ Dosya indirildi.");
  } catch (e) {
    toast("⚠ " + e.message, 4200);
  }
}

// ============================================================================
// 1. TEMA, TAM EKRAN, PWA YÜKLEME & /api/health UYANIK TUTMA
// ============================================================================
function applyTheme(t) {
  document.documentElement.setAttribute("data-theme", t);
  localStorage.setItem(LS_THEME, t);
  const lbl = t === "dark" ? "☀️ Açık Tema" : "🌙 Koyu Tema";
  ["portal-theme-btn", "theme-toggle-btn"].forEach((id) => {
    if ($(id)) $(id).textContent = lbl;
  });
  rerenderVisibleMaps();
}
function rerenderVisibleMaps() {
  Object.entries(S.maps || {}).forEach(([id, cfg]) => {
    const el = $(id);
    if (!el || !el.isConnected) return;
    if (cfg.kind === "route") renderRouteMap(el, cfg.stops, cfg.durum);
    else if (cfg.kind === "radar") renderRadarMap(el, cfg.points, cfg.selected, cfg.hubEdges);
  });
}
function toggleTheme() {
  applyTheme(document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark");
}
function toggleFullscreen() {
  if (!document.fullscreenElement) document.documentElement.requestFullscreen().catch(() => {});
  else document.exitFullscreen().catch(() => {});
}

let deferredInstall = null;
window.addEventListener("beforeinstallprompt", (e) => {
  e.preventDefault();
  deferredInstall = e;
  const b = $("install-btn-portal");
  if (b) {
    b.classList.remove("hidden");
    b.onclick = async () => {
      deferredInstall.prompt();
      await deferredInstall.userChoice.catch(() => {});
      deferredInstall = null;
      b.classList.add("hidden");
    };
  }
});

async function pingHealth() {
  const pill = $("srv-pill");
  const t0 = performance.now();
  try {
    const r = await fetch("/api/health", { cache: "no-store" });
    const ms = Math.round(performance.now() - t0);
    if (r.ok && pill) {
      pill.className = "srv-pill srv-ok";
      pill.textContent = `🟢 Sunucu aktif • ${ms} ms`;
    }
    return r.ok;
  } catch (_e) {
    if (pill) {
      pill.className = "srv-pill srv-wait";
      pill.textContent = "🟡 Sunucu uyanıyor...";
    }
    return false;
  }
}

// ============================================================================
// 2. 0ms AÇIK KARGO TAKİBİ (LOCALSTORAGE + SWR + PREFETCH)
// ============================================================================
function getRecent() {
  try {
    return JSON.parse(localStorage.getItem(LS_RECENT) || "[]");
  } catch (_e) {
    return [];
  }
}
function getSnaps() {
  try {
    return JSON.parse(localStorage.getItem(LS_SNAPS) || "{}");
  } catch (_e) {
    return {};
  }
}
function recordTrack(tn, data) {
  const key = String(tn).toUpperCase();
  const rec = [key, ...getRecent().filter((x) => x !== key)].slice(0, 8);
  const snaps = getSnaps();
  snaps[key] = { cached_at: Date.now(), data };
  Object.keys(snaps).forEach((k) => {
    if (!rec.includes(k)) delete snaps[k];
  });
  try {
    localStorage.setItem(LS_RECENT, JSON.stringify(rec));
    localStorage.setItem(LS_SNAPS, JSON.stringify(snaps));
  } catch (_e) {}
}

function renderPublicRecentChips() {
  const box = $("pub-recent-chips");
  if (!box) return;
  const rec = getRecent();
  box.innerHTML = rec.length
    ? `<span class="muted sm">Son Aramalar:</span>` +
      rec.map((tn) => `<button type="button" class="chip" onclick="pickPublicTrack('${esc(tn)}')">${esc(tn)}</button>`).join("")
    : `<span class="muted sm">Son aramalarınız bu cihazda saklanır ve sonraki açılışta 0ms'de yüklenir.</span>`;
}

async function loadPublicSamples() {
  try {
    const d = await api("/api/public/samples", { auth: false });
    const box = $("pub-sample-chips");
    if (!box || !d.samples || !d.samples.length) return;
    box.innerHTML =
      `<span class="muted sm">Örnek:</span>` +
      d.samples
        .slice(0, 4)
        .map((s) => `<button type="button" class="chip chip-sample" title="${esc(s.route)}" onclick="pickPublicTrack('${esc(s.takip_no)}')">${esc(s.takip_no)}</button>`)
        .join("");
  } catch (_e) {}
}

function schedulePublicPrefetch() {
  debounce("pub_prefetch", 220, async () => {
    const tn = ($("pub-track-input").value || "").trim().toUpperCase();
    const badge = $("pub-prefetch-badge");
    if (tn.length < 8) {
      badge.textContent = "";
      return;
    }
    const hit = S.prefetch.get(tn);
    if (hit && Date.now() - hit.ts < 60000) {
      badge.textContent = `⚡ Hazır (önbellek): ${tn}`;
      return;
    }
    try {
      const d = await api(`/api/public/track/${encodeURIComponent(tn)}`, { auth: false });
      S.prefetch.set(tn, { ts: Date.now(), data: d });
      if (($("pub-track-input").value || "").trim().toUpperCase() === tn) badge.textContent = `⚡ Ön yüklendi: ${tn}`;
    } catch (_e) {
      badge.textContent = "";
    }
  });
}

function pickPublicTrack(tn) {
  $("pub-track-input").value = tn;
  runPublicTrack(tn);
}

function handlePublicTrack(ev) {
  ev.preventDefault();
  runPublicTrack(($("pub-track-input").value || "").trim().toUpperCase());
}

async function runPublicTrack(tn) {
  const out = $("pub-track-result");
  if (!tn) {
    toast("⚠ Lütfen bir takip numarası giriniz.");
    return;
  }
  out.classList.remove("hidden");
  const t0 = performance.now();
  const pre = S.prefetch.get(tn);
  if (pre && Date.now() - pre.ts < 60000) {
    renderPublicResult(pre.data, `⚡ Tarayıcı önbelleği • ${Math.round(performance.now() - t0)} ms`);
    recordTrack(tn, pre.data);
    renderPublicRecentChips();
    return;
  }
  const snap = getSnaps()[tn];
  if (snap && snap.data) {
    renderPublicResult(snap.data, "⚡ 0ms yerel önbellek • arka planda doğrulanıyor...");
  } else {
    out.innerHTML = `<div class="muted">⏳ Sorgulanıyor...</div>`;
  }
  try {
    const d = await api(`/api/public/track/${encodeURIComponent(tn)}`, { auth: false });
    S.prefetch.set(tn, { ts: Date.now(), data: d });
    recordTrack(tn, d);
    renderPublicRecentChips();
    const changed = !snap || !snap.data || snap.data.guncelleme_zamani !== d.guncelleme_zamani || snap.data.history.length !== d.history.length;
    if (changed || !snap) {
      const srcTxt = d.source === "ram_cache" ? "RAM önbellek" : "UNIQUE INDEX";
      renderPublicResult(d, `⚡ ${srcTxt} • sunucu ${d.elapsed_ms} ms • toplam ${Math.round(performance.now() - t0)} ms`);
    } else {
      const b = $("pub-src-badge");
      if (b) b.textContent = "⚡ 0ms yerel önbellek • ✔ güncel doğrulandı";
    }
  } catch (e) {
    if (!snap) out.innerHTML = `<div class="err-msg">⚠ ${esc(e.message)}</div>`;
  }
}

function renderPublicResult(d, srcTxt) {
  const out = $("pub-track-result");
  const stops = (d.stops || [])
    .map((st) => {
      const cls = st.durak_durumu === "Tamamlandı" ? "done" : st.durak_durumu === "Mevcut Konum" ? "cur" : "";
      const ic = cls === "done" ? "✔" : cls === "cur" ? "●" : "○";
      return `<div class="stop-box ${cls}"><b>${ic} ${esc(st.sira_no)}. ${esc(st.il)}</b><div class="muted sm">${esc(st.sube_adi)}</div><div class="sm">${esc(st.zaman_tr)}</div></div>`;
    })
    .join("");
  const hist = (d.history || [])
    .slice()
    .reverse()
    .map((h) => `<div class="tl-item"><div class="tl-time">${esc(h.zaman_tr)}</div><div><b>${esc(h.durum)}</b> — ${esc(h.il)} / ${esc(h.sube)}<div class="muted sm">${esc(h.aciklama)}</div></div></div>`)
    .join("");
  out.innerHTML = `
    ${d.is_delayed ? `<div class="card" style="background:var(--danger-bg);border-color:var(--danger);padding:10px 14px;margin-bottom:10px"><b style="color:var(--danger)">⚠ Gecikme: ${esc(d.delay_text)}</b></div>` : ""}
    <div class="row-between">
      <div><h3 style="font-size:20px">${esc(d.takip_no)}</h3><div class="muted">${esc(d.gonderici_il)} (${esc(d.gonderici_ilce)}) → ${esc(d.alici_il)} (${esc(d.alici_ilce)}) • ${fmtNum(d.mesafe_km, 0)} km</div></div>
      <div class="row gap wrap"><span class="badge" style="background:${esc(d.status_color)}">${esc(d.durum)}</span><span id="pub-src-badge" class="prefetch-hint">${esc(srcTxt)}</span></div>
    </div>
    <div class="kpi-grid mt10">
      ${kpi("📍 Mevcut Konum", d.mevcut_il, d.mevcut_sube, "#EA580C", "icon_transit.png")}
      ${kpi("⏱️ Tahmini Teslimat", d.eta_tr, d.delay_text, d.is_delayed ? "var(--danger)" : "var(--success)", d.is_delayed ? "icon_delayed.png" : "icon_delivered.png")}
      ${kpi("📦 Paket", `${fmtNum(d.agirlik)} kg / ${fmtNum(d.desi)} desi`, d.ozel_etiketler || "Standart gönderi", "var(--amber)", "icon_total.png")}
    </div>
    <div class="row-between"><b>🧭 İstikamet İlerlemesi</b><b style="color:var(--success)">%${esc(d.progress_pct)}</b></div>
    <div class="pbar-track"><div class="pbar-fill" style="width:${Number(d.progress_pct) || 0}%"></div></div>
    <div class="stops-grid">${stops}</div>
    <div id="pub-map" class="map-stage mt10"><div class="muted" style="padding:40px;text-align:center">🗺️ 81 il rota haritası yükleniyor...</div></div>
    <h4 class="mt14 mb6">🕒 Hareket Geçmişi</h4>
    <div>${hist || '<div class="muted">Kayıt yok.</div>'}</div>
  `;
  setTimeout(() => renderRouteMap($("pub-map"), d.stops, d.durum), 20);
}

// ============================================================================
// 3. LAZY 81 İL GEOJSON HARİTA MOTORU (SVG, SIFIR KÜTÜPHANE)
// ============================================================================
const MAP_W = 1000;
const MAP_H = 440;
const LON0 = 25.4;
const LON1 = 45.0;
const LAT0 = 35.6;
const LAT1 = 42.3;
const projX = (lon) => ((lon - LON0) / (LON1 - LON0)) * MAP_W;
const projY = (lat) => ((LAT1 - lat) / (LAT1 - LAT0)) * MAP_H;

async function loadGeo() {
  if (S.geoPaths) return S.geoPaths;
  if (!S.geo) {
    const r = await fetch("/assets/turkey_provinces.geojson");
    S.geo = await r.json();
  }
  S.geoPaths = S.geo.features.map((f) => {
    const polys = f.geometry.type === "MultiPolygon" ? f.geometry.coordinates : [f.geometry.coordinates];
    let d = "";
    polys.forEach((poly) =>
      poly.forEach((ring) => {
        ring.forEach(([x, y], i) => {
          d += `${i === 0 ? "M" : "L"}${projX(x).toFixed(1)},${projY(y).toFixed(1)}`;
        });
        d += "Z";
      })
    );
    return { name: f.properties.name, plaka: f.properties.plaka, bolge: f.properties.bolge, d };
  });
  return S.geoPaths;
}

function mapColors() {
  const dark = document.documentElement.getAttribute("data-theme") === "dark";
  return {
    land: dark ? "#342E29" : "#EAE2D6",
    border: dark ? "#6B6259" : "#A89F96",
    text: dark ? "#FAF7F2" : "#1C1917",
    labelBg: dark ? "#231F1C" : "#FFFFFF",
  };
}

async function renderRouteMap(container, stops, durum) {
  if (!container || !container.isConnected) return;
  if (container.id) S.maps[container.id] = { kind: "route", stops, durum };
  try {
    const paths = await loadGeo();
    if (!container.isConnected) return;
    const dark = document.documentElement.getAttribute("data-theme") === "dark";
    const c = mapColors();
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
    if (durum === "Teslim Edildi") cur = nodes.length - 1;
    const hl = {};
    nodes.forEach((n, i) => {
      if (i === 0) hl[n.il] = dark ? "#14532D" : "#BBF7D0";
      else if (i === nodes.length - 1) hl[n.il] = dark ? "#7F1D1D" : "#FECDD3";
      else hl[n.il] = dark ? "#5B3A1F" : "#FDE68A";
    });
    let svg = `<svg viewBox="0 0 ${MAP_W} ${MAP_H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Rota haritası">`;
    paths.forEach((p) => {
      svg += `<path d="${p.d}" fill="${hl[p.name] || c.land}" stroke="${c.border}" stroke-width="0.65"><title>${esc(p.plaka)} ${esc(p.name)} (${esc(p.bolge)})</title></path>`;
    });
    for (let i = 0; i < nodes.length - 1; i++) {
      const a = nodes[i];
      const b = nodes[i + 1];
      const x1 = projX(a.lon), y1 = projY(a.lat), x2 = projX(b.lon), y2 = projY(b.lat);
      const mx = (x1 + x2) / 2 - (y2 - y1) * 0.15, my = (y1 + y2) / 2 + (x2 - x1) * 0.15;
      const done = i < cur || durum === "Teslim Edildi";
      svg += `<path d="M${x1},${y1} Q${mx},${my} ${x2},${y2}" fill="none" stroke="${done ? "#16A34A" : "#EA580C"}" stroke-width="${done ? 4 : 3}" ${done ? "" : 'stroke-dasharray="9 6"'} stroke-linecap="round"/>`;
    }
    const placed = [];
    nodes.forEach((n, i) => {
      const x = projX(n.lon), y = projY(n.lat);
      const isCur = i === cur && durum !== "Teslim Edildi";
      const fill = isCur ? "#EA580C" : i === 0 ? "#16A34A" : i === nodes.length - 1 ? "#E11D48" : i < cur ? "#16A34A" : "#78716C";
      if (isCur) svg += `<circle cx="${x}" cy="${y}" r="17" fill="#EA580C" opacity="0.28"><animate attributeName="r" values="12;22;12" dur="1.8s" repeatCount="indefinite"/></circle>`;
      svg += `<circle cx="${x}" cy="${y}" r="${isCur ? 8 : 6}" fill="${fill}" stroke="#fff" stroke-width="2"/>`;
      const lbl = isCur ? `● ${n.il} (Mevcut)` : i === 0 ? `${n.il} (Çıkış)` : i === nodes.length - 1 ? `${n.il} (Varış)` : n.il;
      const bw = Math.max(58, lbl.length * 7.6 + 14);
      const bh = 22;
      let lx = Math.max(bw / 2 + 6, Math.min(MAP_W - bw / 2 - 6, x));
      let ly = y + (i % 2 === 0 ? -24 : 26);
      for (let tries = 0; tries < 6; tries++) {
        const clash = placed.some((b) => Math.abs(lx - b.x) < (bw + b.w) / 2 + 4 && Math.abs(ly - b.y) < bh + 4);
        if (!clash) break;
        ly += tries % 2 === 0 ? 26 : -52;
        if (ly < 16) ly = y + 30 + tries * 14;
        if (ly > MAP_H - 16) ly = y - 28 - tries * 14;
      }
      placed.push({ x: lx, y: ly, w: bw, h: bh });
      const rx = (lx - bw / 2).toFixed(1), ry = (ly - bh / 2).toFixed(1);
      const pillBorder = isCur ? "#EA580C" : c.border;
      svg += `<rect x="${rx}" y="${ry}" width="${bw.toFixed(1)}" height="${bh}" rx="6" fill="${c.labelBg}" fill-opacity="0.94" stroke="${pillBorder}" stroke-width="${isCur ? 1.8 : 1}"/>`;
      svg += `<text x="${lx.toFixed(1)}" y="${(ly + 4.5).toFixed(1)}" text-anchor="middle" font-size="12" font-weight="700" fill="${c.text}">${esc(lbl)}</text>`;
    });
    svg += `</svg>`;
    container.innerHTML =
      svg +
      `<div class="map-legend" style="padding:0 10px 8px"><span>🟢 Tamamlanan etap</span><span>🟠 Kalan etap (kesikli)</span><span>● Mevcut konum</span><span>Gerçek 81 il GeoJSON sınırları</span></div>`;
  } catch (_e) {
    container.innerHTML = `<div class="muted" style="padding:30px;text-align:center">Harita yüklenemedi.</div>`;
  }
}

const RMAP_W = 860;
const RMAP_H = 580;
const RLON0 = 25.4;
const RLON1 = 45.2;
const RLAT0 = 35.3;
const RLAT1 = 42.65;
const rProjX = (lon) => ((lon - RLON0) / (RLON1 - RLON0)) * RMAP_W;
const rProjY = (lat) => ((RLAT1 - lat) / (RLAT1 - RLAT0)) * RMAP_H;

async function loadGeoRadar() {
  if (S.geoRadarPaths) return S.geoRadarPaths;
  if (!S.geo) {
    const r = await fetch("/assets/turkey_provinces.geojson");
    S.geo = await r.json();
  }
  S.geoRadarPaths = S.geo.features.map((f) => {
    const polys = f.geometry.type === "MultiPolygon" ? f.geometry.coordinates : [f.geometry.coordinates];
    let d = "";
    polys.forEach((poly) =>
      poly.forEach((ring) => {
        ring.forEach(([x, y], i) => {
          d += `${i === 0 ? "M" : "L"}${rProjX(x).toFixed(1)},${rProjY(y).toFixed(1)}`;
        });
        d += "Z";
      })
    );
    return { name: f.properties.name, plaka: f.properties.plaka, bolge: f.properties.bolge, d };
  });
  return S.geoRadarPaths;
}

function curvedRadarArcPath(lon1, lat1, lon2, lat2, bend = 0.14) {
  const dx = lon2 - lon1;
  const dy = lat2 - lat1;
  const dist = Math.hypot(dx, dy);
  const x1 = rProjX(lon1);
  const y1 = rProjY(lat1);
  const x2 = rProjX(lon2);
  const y2 = rProjY(lat2);
  if (dist < 0.01) return `M${x1.toFixed(1)},${y1.toFixed(1)} L${x2.toFixed(1)},${y2.toFixed(1)}`;
  let nx = -dy / dist;
  let ny = dx / dist;
  if (ny < 0) {
    nx = -nx;
    ny = -ny;
  }
  const cx = (lon1 + lon2) / 2 + nx * dist * bend;
  const cy = (lat1 + lat2) / 2 + ny * dist * bend;
  return `M${x1.toFixed(1)},${y1.toFixed(1)} Q${rProjX(cx).toFixed(1)},${rProjY(cy).toFixed(1)} ${x2.toFixed(1)},${y2.toFixed(1)}`;
}

function radarPinColor(p) {
  if (p.is_delayed || p.durum === "Teslim Edilemedi") return "#E11D48";
  if ((p.ozel_etiketler || "").includes("Soğuk Zincir")) return "#0EA5E9";
  if (p.durum === "Dağıtıma Çıktı") return "#F59E0B";
  return "#EA580C";
}

async function renderRadarMap(container, points, selected = null, hubEdges = []) {
  if (!container || !container.isConnected) return;
  if (container.id) S.maps[container.id] = { kind: "radar", points, selected, hubEdges };
  const paths = await loadGeoRadar();
  if (!container.isConnected) return;
  const dark = document.documentElement.getAttribute("data-theme") === "dark";
  const seaBg = dark ? "#131C26" : "#D8E8F4";
  const landBase = dark ? "#2B2521" : "#EFE7DA";
  const landWarm = dark ? "#3C2D22" : "#F6DEC7";
  const landHot = dark ? "#52321E" : "#F2C6A0";
  const borderClr = dark ? "#574D45" : "#B8ABA0";
  const seaTxt = dark ? "#3E5469" : "#7A9BB5";
  const netClr = dark ? "#786B61" : "#9A8B7E";
  const hlEdge = dark ? "#FFFFFF" : "#1C1917";
  const hubTxt = dark ? "#FAF7F2" : "#1C1917";
  const hubStroke = dark ? "#141210" : "#FFFFFF";

  const activeCounts = {};
  (points || []).forEach((p) => {
    activeCounts[p.mevcut_il] = (activeCounts[p.mevcut_il] || 0) + 1;
  });

  const hl = {};
  if (selected) {
    hl[selected.gonderici_il] = dark ? "#16A34A" : "#86EFAC";
    hl[selected.alici_il] = dark ? "#E11D48" : "#FDA4AF";
    hl[selected.mevcut_il] = dark ? "#EA580C" : "#FDBA74";
  }

  let svg = `<svg viewBox="0 0 ${RMAP_W} ${RMAP_H}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Gerçek 81 İl Canlı Operasyon Radarı">`;
  svg += `<rect width="${RMAP_W}" height="${RMAP_H}" fill="${seaBg}"/>`;

  // Deniz filigran isimleri (turkey_map.py ile birebir koordinat)
  svg += `<text x="${rProjX(34.5).toFixed(1)}" y="${rProjY(42.32).toFixed(1)}" text-anchor="middle" font-size="11.5" font-weight="700" letter-spacing="1.2" fill="${seaTxt}" opacity="0.74">KARADENİZ</text>`;
  svg += `<text x="${rProjX(32.5).toFixed(1)}" y="${rProjY(35.62).toFixed(1)}" text-anchor="middle" font-size="11.5" font-weight="700" letter-spacing="1.2" fill="${seaTxt}" opacity="0.74">AKDENİZ</text>`;
  svg += `<text x="${rProjX(25.95).toFixed(1)}" y="${rProjY(39.45).toFixed(1)}" text-anchor="middle" font-size="11" font-weight="700" letter-spacing="1.2" fill="${seaTxt}" opacity="0.74">EGE</text>`;

  // 81 İl çokgenleri (önce normal iller, sonra seçili kargonun vurgulanan illeri)
  const hlPaths = [];
  paths.forEach((p) => {
    const n = activeCounts[p.name] || 0;
    if (hl[p.name]) {
      hlPaths.push({ p, n, fc: hl[p.name] });
    } else {
      const fc = n >= 3 ? landHot : n >= 1 ? landWarm : landBase;
      svg += `<path d="${p.d}" fill="${fc}" stroke="${borderClr}" stroke-width="0.75"><title>${esc(p.plaka)} ${esc(p.name)} • ${n} aktif kargo</title></path>`;
    }
  });
  hlPaths.forEach(({ p, n, fc }) => {
    svg += `<path d="${p.d}" fill="${fc}" stroke="${hlEdge}" stroke-width="1.8" stroke-linejoin="round"><title>${esc(p.plaka)} ${esc(p.name)} • ${n} aktif kargo</title></path>`;
  });

  // Aktarma merkezi omurga ağı (noktalı çizgiler)
  (hubEdges || []).forEach(([la1, lo1, la2, lo2]) => {
    svg += `<line x1="${rProjX(lo1).toFixed(1)}" y1="${rProjY(la1).toFixed(1)}" x2="${rProjX(lo2).toFixed(1)}" y2="${rProjY(la2).toFixed(1)}" stroke="${netClr}" stroke-width="0.95" stroke-dasharray="2.5 4" opacity="0.45"/>`;
  });

  // Kargo konumlarını spiral dağıtım ile hesapla (polish_ui.py birebir)
  const citySeen = {};
  const plotted = (points || []).map((p) => {
    const cnt = citySeen[p.mevcut_il] || 0;
    citySeen[p.mevcut_il] = cnt + 1;
    let lon = p.lon;
    let lat = p.lat;
    if (cnt > 0) {
      const ang = cnt * 1.15;
      lon += 0.24 * Math.cos(ang);
      lat += 0.16 * Math.sin(ang);
    }
    return { p, lon, lat, x: rProjX(lon), y: rProjY(lat), isSel: !!(selected && selected.id === p.id) };
  });

  // Seçili olmayan kargoların arka plan ince rota yayları
  plotted.forEach(({ p, isSel }) => {
    if (isSel || !p.origin_coords || !p.dest_coords) return;
    const dPath = curvedRadarArcPath(p.origin_coords[1], p.origin_coords[0], p.dest_coords[1], p.dest_coords[0], 0.10);
    svg += `<path d="${dPath}" fill="none" stroke="#EA580C" stroke-width="0.85" opacity="0.22"/>`;
  });

  // 10 ana aktarma merkez ismi (polish_ui.py ile birebir liste ve konum)
  const hubs = ["İstanbul", "Ankara", "İzmir", "Antalya", "Adana", "Samsun", "Trabzon", "Diyarbakır", "Erzurum", "Van"];
  const cm = (S.meta && S.meta.cities_meta) || {};
  hubs.forEach((h) => {
    const m = cm[h];
    if (!m) return;
    const hx = rProjX(m.lon).toFixed(1);
    const hy = rProjY(m.lat - 0.34).toFixed(1);
    svg += `<text x="${hx}" y="${hy}" text-anchor="middle" font-size="11.5" font-weight="700" fill="${hubTxt}" opacity="0.88" stroke="${hubStroke}" stroke-width="2.4" paint-order="stroke">${esc(h)}</text>`;
  });

  // Seçili kargonun canlı yeşil/turkuaz rota yayları ve uç noktaları
  const selPlotted = plotted.find((it) => it.isSel);
  if (selPlotted && selPlotted.p.origin_coords && selPlotted.p.dest_coords) {
    const sp = selPlotted.p;
    const [ola, olo] = sp.origin_coords;
    const [dla, dlo] = sp.dest_coords;
    const d1 = curvedRadarArcPath(olo, ola, selPlotted.lon, selPlotted.lat, 0.14);
    const d2 = curvedRadarArcPath(selPlotted.lon, selPlotted.lat, dlo, dla, 0.14);
    svg += `<path d="${d1}" fill="none" stroke="#16A34A" stroke-width="3.2" stroke-linecap="round"/>`;
    svg += `<path d="${d2}" fill="none" stroke="#14B8A6" stroke-width="3.0" stroke-dasharray="10 7" stroke-linecap="round"/>`;
    svg += `<circle cx="${rProjX(olo).toFixed(1)}" cy="${rProjY(ola).toFixed(1)}" r="5.5" fill="#16A34A" stroke="#FFFFFF" stroke-width="1.6"/>`;
    svg += `<circle cx="${rProjX(dlo).toFixed(1)}" cy="${rProjY(dla).toFixed(1)}" r="5.5" fill="#E11D48" stroke="#FFFFFF" stroke-width="1.6"/>`;
  }

  // Kargo işaretçi noktaları ve halkaları (seçili olan en üstte çizilir)
  const ordered = plotted.slice().sort((a, b) => (a.isSel ? 1 : 0) - (b.isSel ? 1 : 0));
  ordered.forEach(({ p, x, y, isSel }) => {
    const clr = radarPinColor(p);
    if (isSel) {
      svg += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="13.5" fill="none" stroke="#14B8A6" stroke-width="2.8"/>`;
    } else if (clr === "#E11D48") {
      svg += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="10.2" fill="none" stroke="#E11D48" stroke-width="1.7" opacity="0.72"/>`;
    }
    svg += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${isSel ? 7.2 : 5.8}" fill="${clr}" stroke="#FFFFFF" stroke-width="1.5" style="cursor:pointer" onclick="selectRadarShipment(${p.id}, true)"><title>${esc(p.takip_no)} • ${esc(p.durum)} • ${esc(p.gonderici_il)} → ${esc(p.alici_il)} • ${esc(p.arac_plaka || "-")}</title></circle>`;
  });

  svg += `</svg>`;
  container.innerHTML =
    svg +
    `<div class="radar-legend">
      <span><i class="rleg-dot" style="background:#E11D48"></i>Gecikmiş / Başarısız</span>
      <span><i class="rleg-dot" style="background:#F59E0B"></i>Dağıtımda</span>
      <span><i class="rleg-dot" style="background:#0EA5E9"></i>Soğuk Zincir</span>
      <span><i class="rleg-dot" style="background:#EA580C"></i>Yolda / Aktarma</span>
    </div>`;
}

// ============================================================================
// 4. KİMLİK DOĞRULAMA (GİRİŞ / KAYIT / ŞİFREMİ UNUTTUM / DEMO)
// ============================================================================
function switchAuthTab(tab) {
  $("atab-login").classList.toggle("active", tab === "login");
  $("atab-reg").classList.toggle("active", tab === "register");
  $("login-form").classList.toggle("hidden", tab !== "login");
  $("register-form").classList.toggle("hidden", tab !== "register");
}

async function handleLogin(ev) {
  ev.preventDefault();
  $("login-err").textContent = "";
  try {
    const d = await api("/api/auth/login", {
      method: "POST",
      auth: false,
      body: { identifier: $("login-ident").value.trim(), password: $("login-pass").value },
    });
    onAuthSuccess(d);
  } catch (e) {
    $("login-err").textContent = "⚠ " + e.message;
  }
}

async function demoLogin(role) {
  try {
    toast("⏳ Vitrin demo oturumu açılıyor...");
    const d = await api("/api/auth/demo", { method: "POST", auth: false, body: { role } });
    onAuthSuccess(d);
  } catch (e) {
    toast("⚠ " + e.message, 4000);
  }
}

async function handleRegister(ev) {
  ev.preventDefault();
  $("reg-err").textContent = "";
  try {
    const d = await api("/api/auth/register", {
      method: "POST",
      auth: false,
      body: {
        full_name: $("reg-fname").value,
        username: $("reg-uname").value,
        email: $("reg-email").value,
        phone: $("reg-phone").value,
        city: $("reg-city").value,
        branch: $("reg-branch").value,
        role_choice: $("reg-role").value,
        security_question: $("reg-sq").value,
        security_answer: $("reg-sa").value,
        password: $("reg-pw1").value,
        password_confirm: $("reg-pw2").value,
      },
    });
    toast(`✔ Hoş geldiniz ${d.user.ad_soyad} (${d.user.rol})`);
    onAuthSuccess(d);
  } catch (e) {
    $("reg-err").textContent = "⚠ " + e.message;
  }
}

function openForgotModal() {
  openModal(
    "🔑 Şifre Sıfırlama (Güvenlik Sorusu)",
    `<label>Kullanıcı Adı veya E-posta *</label>
     <div class="row gap"><input id="fg-ident" type="text" placeholder="kullanıcı adı veya e-posta"/><button class="btn btn-primary" onclick="forgotLookup()">Soru Getir</button></div>
     <div id="fg-q" class="card mt10" style="padding:10px">Güvenlik sorunuz burada görünecek...</div>
     <div id="fg-step2" class="hidden">
       <label>Güvenlik Cevabı *</label><input id="fg-ans" type="text"/>
       <div class="form-grid-2"><div><label>Yeni Şifre *</label><input id="fg-pw1" type="password"/></div><div><label>Yeni Şifre Tekrar *</label><input id="fg-pw2" type="password"/></div></div>
       <button class="btn btn-success btn-full mt10" onclick="forgotReset()">🔐 Şifreyi Sıfırla</button>
     </div>
     <div id="fg-err" class="err-msg"></div>`
  );
}
async function forgotLookup() {
  $("fg-err").textContent = "";
  try {
    const d = await api("/api/auth/forgot/question", { method: "POST", auth: false, body: { identifier: $("fg-ident").value } });
    $("fg-q").innerHTML = `❓ <b>${esc(d.question)}</b>`;
    $("fg-step2").classList.remove("hidden");
  } catch (e) {
    $("fg-err").textContent = "⚠ " + e.message;
  }
}
async function forgotReset() {
  $("fg-err").textContent = "";
  try {
    const d = await api("/api/auth/forgot/reset", {
      method: "POST",
      auth: false,
      body: { identifier: $("fg-ident").value, answer: $("fg-ans").value, new_password: $("fg-pw1").value, confirm_password: $("fg-pw2").value },
    });
    closeModal();
    toast(`✔ '${d.username}' şifresi güncellendi. Yeni şifrenizle giriş yapabilirsiniz.`, 4200);
  } catch (e) {
    $("fg-err").textContent = "⚠ " + e.message;
  }
}

function onAuthSuccess(d) {
  S.token = d.token;
  S.user = d.user;
  S.allowed = d.allowed_views || ["tracking"];
  S.isDemo = !!d.is_demo;
  localStorage.setItem(LS_TOKEN, d.token);
  localStorage.setItem(LS_USER, JSON.stringify({ user: d.user, allowed: S.allowed, is_demo: S.isDemo }));
  enterShell();
}

function logout(expired = false) {
  S.token = "";
  S.user = null;
  localStorage.removeItem(LS_TOKEN);
  localStorage.removeItem(LS_USER);
  $("app-view").classList.add("hidden");
  $("portal-view").classList.remove("hidden");
  closeModal();
  if (expired) toast("⚠ Oturum süresi doldu, lütfen tekrar giriş yapınız.", 4000);
}

// ============================================================================
// 5. ANA KABUK & NAVİGASYON
// ============================================================================
function enterShell() {
  $("portal-view").classList.add("hidden");
  $("app-view").classList.remove("hidden");
  $("sb-user").textContent = `${S.user.ad_soyad} • ${S.user.bagli_sube || ""}`;
  $("sb-role-badge").textContent = S.user.rol;
  if (S.meta) $("sb-firma").textContent = S.meta.firma_adi;
  $("demo-banner").classList.toggle("hidden", !S.isDemo);
  $("sb-export-row").classList.toggle("hidden", S.user.rol === "Kurye");
  $("sb-nav").innerHTML = NAV_CATALOG.filter(([k]) => S.allowed.includes(k))
    .map(([k, ic, lbl]) => `<button class="nav-item" data-page="${k}" onclick="goPage('${k}')"><span>${ic}</span>${esc(lbl)}</button>`)
    .join("");
  renderBottomNav();
  goPage(S.user.rol === "Kurye" ? "courier_panel" : "dashboard");
  refreshNotifCount();
}

function renderBottomNav() {
  const nav = $("bottom-nav");
  if (!nav) return;
  const items =
    S.user.rol === "Kurye"
      ? [
          ["courier_panel", "🛵", "Zimmet"],
          ["cod", "💵", "COD"],
          ["tracking", "🧭", "Takip"],
        ]
      : [
          ["dashboard", "📊", "Panel"],
          ["tracking", "🧭", "Takip"],
          ["operations", "🚚", "Liste"],
          ["radar", "🛰️", "Radar"],
        ];
  nav.style.gridTemplateColumns = `repeat(${items.length + 1}, 1fr)`;
  nav.innerHTML =
    items.map(([p, ic, lbl]) => `<button class="bnav-btn" data-page="${p}" onclick="goPage('${p}')"><span>${ic}</span>${esc(lbl)}</button>`).join("") +
    `<button class="bnav-btn" onclick="openDrawer()"><span>☰</span>Tümü</button>`;
}

function openDrawer() {
  $("sidebar").classList.add("open");
  $("drawer-backdrop").classList.remove("hidden");
}
function closeDrawer() {
  $("sidebar").classList.remove("open");
  $("drawer-backdrop").classList.add("hidden");
}

function goPage(page) {
  if (!S.allowed.includes(page)) {
    toast("⚠ Bu ekrana erişim yetkiniz bulunmamaktadır.");
    return;
  }
  const seq = ++S.navSeq;
  S.page = page;
  closeDrawer();
  const meta = NAV_CATALOG.find((x) => x[0] === page);
  $("page-title").textContent = meta ? `${meta[1]} ${meta[2]}` : page;
  $("page-sub").textContent = meta ? meta[3] : "";
  document.querySelectorAll(".nav-item, .bnav-btn").forEach((b) => b.classList.toggle("active", b.dataset.page === page));
  const root = $("page-root");
  const slot = document.createElement("div");
  slot.className = "page-slot";
  slot.innerHTML = `<div class="muted" style="padding:40px;text-align:center">⏳ Yükleniyor...</div>`;
  root.replaceChildren(slot);
  const fn = PAGES[page];
  if (fn) {
    Promise.resolve(fn(slot, () => S.navSeq !== seq || !slot.isConnected)).catch((e) => {
      if (S.navSeq === seq && slot.isConnected) {
        slot.innerHTML = `<div class="card"><div class="err-msg">⚠ ${esc(e.message)}</div></div>`;
      }
    });
  }
  window.scrollTo(0, 0);
}
function reloadCurrentPage() {
  goPage(S.page);
  refreshNotifCount();
}
function openTrackingFor(tn) {
  S.pendingTrack = tn;
  closeModal();
  goPage("tracking");
}

async function refreshNotifCount() {
  try {
    const d = await api("/api/notifications");
    $("notif-cnt").textContent = d.count;
    $("notif-btn").style.background = d.count ? "var(--danger)" : "var(--success)";
    S.lastAlerts = d.alerts;
  } catch (_e) {}
}
async function openNotifications() {
  await refreshNotifCount();
  const al = S.lastAlerts || [];
  openModal(
    `🔔 Bildirim Merkezi (${al.length})`,
    al.length
      ? al
          .map(
            (a) => `<div class="card mb6" style="padding:11px;border-color:${a.seviye === "Kritik" ? "var(--danger)" : "var(--amber)"}">
              <div class="row-between"><b style="color:${a.seviye === "Kritik" ? "var(--danger)" : "var(--amber)"}">[${esc(a.kategori)}] ${esc(a.baslik)}</b>
              ${a.takip_no ? `<button class="btn btn-sm btn-primary" onclick="openTrackingFor('${esc(a.takip_no)}')">İncele</button>` : ""}</div>
              <div class="sm mt6">${esc(a.detay)}</div></div>`
          )
          .join("")
      : `<div class="muted">✔ Kritik uyarı bulunmuyor.</div>`
  );
}

// ============================================================================
// 6. DESİ & FİYAT HESAPLAYICI (GİRİŞSİZ DE ÇALIŞIR)
// ============================================================================
function openDesiCalculator() {
  const cities = S.meta ? S.meta.cities_sorted : ["İstanbul", "Ankara"];
  const pays = S.meta ? S.meta.payment_types : ["Gönderici Ödemeli"];
  openModal(
    "📐 Desi & Fiyat Hesaplayıcı",
    `<div class="form-grid-2"><div><label>Çıkış İli</label><select id="dc-o">${opts(cities, "İstanbul")}</select></div><div><label>Varış İli</label><select id="dc-d">${opts(cities, "Ankara")}</select></div></div>
     <div class="form-grid-4"><div><label>En (cm)</label><input id="dc-w" type="number" value="30"/></div><div><label>Boy (cm)</label><input id="dc-l" type="number" value="25"/></div><div><label>Yükseklik (cm)</label><input id="dc-h" type="number" value="20"/></div><div><label>Ağırlık (kg)</label><input id="dc-kg" type="number" step="0.1" value="2.5"/></div></div>
     <label>Ödeme Türü</label><select id="dc-pay">${opts(pays)}</select>
     <div class="row gap wrap mt10">
       <label class="inline-chk"><input id="dc-fr" type="checkbox"/> Kırılabilir</label>
       <label class="inline-chk"><input id="dc-cc" type="checkbox"/> Soğuk Zincir</label>
       <label class="inline-chk"><input id="dc-ex" type="checkbox"/> Ekspres</label>
       <label class="inline-chk"><input id="dc-se" type="checkbox"/> Hassas</label>
     </div>
     <button class="btn btn-primary btn-full mt10" onclick="runDesiCalc()">Hesapla</button>
     <div id="dc-out" class="mt10"></div>`
  );
}
async function runDesiCalc() {
  try {
    const d = await api("/api/calculator/desi", {
      method: "POST",
      auth: false,
      body: {
        origin: $("dc-o").value,
        dest: $("dc-d").value,
        width_cm: +$("dc-w").value,
        length_cm: +$("dc-l").value,
        height_cm: +$("dc-h").value,
        weight_kg: +$("dc-kg").value,
        payment_type: $("dc-pay").value,
        fragile: $("dc-fr").checked,
        cold_chain: $("dc-cc").checked,
        express: $("dc-ex").checked,
        sensitive: $("dc-se").checked,
      },
    });
    $("dc-out").innerHTML = `<div class="kpi-grid">
      ${kpi("Desi", fmtNum(d.desi, 2), `Ücretlenen: ${fmtNum(d.ucretlendirilen_birim, 2)}`, "#EA580C", "icon_total.png")}
      ${kpi("Mesafe", `${fmtNum(d.mesafe_km, 0)} km`, `[${d.origin_plate}] → [${d.dest_plate}]`, "var(--teal)", "icon_transit.png")}
      ${kpi("Tahmini Ücret", d.toplam_tr, `Teslim: ~${d.estimated_hours} saat`, "var(--success)", "icon_revenue.png")}</div>`;
  } catch (e) {
    $("dc-out").innerHTML = `<div class="err-msg">⚠ ${esc(e.message)}</div>`;
  }
}

// ============================================================================
// 7. EKRANLAR
// ============================================================================
const statusBadge = (s) => `<span class="badge" style="background:${esc(s.status_color || "#EA580C")}">${esc(s.durum)}</span>`;
const barRows = (pairs, color = "var(--accent)") => {
  const mx = Math.max(1, ...pairs.map((p) => Number(p[1]) || 0));
  return pairs
    .map(
      ([lbl, val, clr]) =>
        `<div class="bar-row"><span title="${esc(lbl)}">${esc(lbl)}</span><div class="bar-track"><div class="bar-fill" style="width:${((Number(val) || 0) / mx) * 100}%;background:${clr || color}"></div></div><b>${esc(typeof val === "number" ? fmtNum(val) : val)}</b></div>`
    )
    .join("");
};
const kpi = (lbl, val, sub, clr = "var(--accent)", icon = "") =>
  `<div class="kpi-card" style="border-top-color:${clr}"><div class="kpi-head">${icon ? `<img src="/assets/${esc(icon)}" class="kpi-icon" alt="" loading="lazy"/>` : ""}<div><div class="kpi-lbl">${esc(lbl)}</div><div class="kpi-val">${esc(val)}</div></div></div><div class="kpi-sub">${esc(sub)}</div></div>`;
const pageBanner = (tag, title, sub, illus, actionsHtml = "", borderClr = "var(--accent)") =>
  `<div class="page-banner" style="border-left-color:${borderClr}"><div><span class="tag-copper">${esc(tag)}</span><h2>${esc(title)}</h2><p class="muted sm">${esc(sub)}</p>${actionsHtml ? `<div class="row gap wrap mt10">${actionsHtml}</div>` : ""}</div><img src="/assets/${esc(illus)}" class="banner-illus" alt="" loading="lazy"/></div>`;
const COL_PALETTE = ["#EA580C", "#D97706", "#0D9488", "#16A34A", "#CA8A04", "#B45309", "#0F766E", "#C2410C"];
const colChart = (pairs, customColors = null) => {
  if (!pairs || !pairs.length) return `<div class="muted">Veri yok.</div>`;
  const mx = Math.max(1, ...pairs.map((p) => Number(p[1]) || 0));
  const bars = pairs
    .map(([lbl, val, clr], i) => {
      const pct = Math.max(4, Math.round(((Number(val) || 0) / mx) * 100));
      const c = clr || (customColors && customColors[i]) || COL_PALETTE[i % COL_PALETTE.length];
      return `<div class="col-item" title="${esc(lbl)}: ${esc(val)}"><span class="col-val">${esc(typeof val === "number" ? fmtNum(val) : val)}</span><div class="col-bar" style="height:${pct}%;background:${c}"></div></div>`;
    })
    .join("");
  const lbls = pairs.map(([lbl]) => `<div class="col-lbl" title="${esc(lbl)}">${esc(lbl)}</div>`).join("");
  return `<div class="col-chart">${bars}</div><div class="col-lbls">${lbls}</div>`;
};
const isStaff = () => S.user && (S.user.rol === "Yönetici" || S.user.rol === "Şube Personeli");
const isAdmin = () => S.user && S.user.rol === "Yönetici";

const PAGES = {};

// --- 7.1 ANA PANEL ---
PAGES.dashboard = async (root) => {
  const d = await api("/api/dashboard");
  if (!root.isConnected) return;
  const st = S.meta ? S.meta.statuses : Object.keys(d.status_counts);
  const colors = S.meta ? S.meta.status_colors : {};
  root.innerHTML = `
    <div class="card track-hero" style="margin-bottom:16px">
      <div class="track-hero-head">
        <div><span class="tag-copper">🚚 KARAGÖZ EXPRESS LOJİSTİK • CANLI OPERASYON MERKEZİ</span>
        <h1>Hoş geldiniz, ${esc(S.user.ad_soyad)}</h1>
        <p class="muted">${d.total} toplam gönderi • ${d.in_transit} yolda/aktarmada • ${d.out_for_delivery} dağıtımda • ${d.branch_count} aktif şube & ${d.active_vehicles}/${d.total_vehicles} hazır araç</p>
        <div class="row gap wrap mt10">
          <button class="btn btn-primary" onclick="goPage('new_shipment')">📦 Yeni Kargo</button>
          <button class="btn btn-teal" onclick="goPage('radar')">🛰️ Canlı Filo Radarı</button>
          <button class="btn btn-ghost" onclick="goPage('tracking')">🧭 Kargo Sorgula</button>
          <button class="btn btn-ghost" onclick="downloadFile('/api/reports/executive.pdf')">📄 Yönetici Özeti PDF</button>
        </div></div>
        <img src="/assets/hero_truck.png" class="hero-illus desktop-only" alt="Karagöz Express Filo"/>
      </div>
    </div>
    <div class="kpi-grid">
      ${kpi("Toplam Kargo", d.total, "Kayıtlı tüm gönderiler", "#EA580C", "icon_total.png")}
      ${kpi("Yolda / Aktarmada", d.in_transit, "Şube & aktarma hattında", "#D97706", "icon_transit.png")}
      ${kpi("Dağıtımda", d.out_for_delivery, "Kurye teslimatında", "#0D9488", "icon_delivery.png")}
      ${kpi("Bugün Teslim", d.delivered_today, "Bugün tamamlanan", "#16A34A", "icon_delivered.png")}
      ${kpi("Gecikmiş Gönderi", d.delayed_count, "Tahmini süreyi aşan", "#E11D48", "icon_delayed.png")}
      ${kpi("Toplam Gelir", d.total_revenue_tr, "Toplam taşıma cirosu", "#B45309", "icon_revenue.png")}
    </div>
    <div class="grid-2">
      <div class="card"><div class="row-between mb12"><h3>📊 Durum Bazlı Kargo Dağılımı</h3><span class="sm" style="color:var(--teal);font-weight:700">Canlı Veri</span></div>${barRows(st.map((s) => [s.replace("Çıkış Şubesinden Yola Çıktı", "Yola Çıktı").replace("Aktarma Merkezinde", "Aktarmada"), d.status_counts[s] || 0, colors[s]]))}</div>
      <div class="card"><div class="row-between mb12"><h3>🏙️ Şehir Bazlı Kargo Yoğunluğu (Çıkış + Varış)</h3><span class="sm" style="color:var(--teal);font-weight:700">SQLite İndeksli</span></div>${colChart(d.top_cities.slice(0, 8).map((c) => [c[0], c[1]]))}</div>
    </div>
    <div class="showcase-duo">
      <div class="card showcase-item">
        <img src="/assets/illus_route.png" class="showcase-img" alt="Türkiye Rota Ağı" loading="lazy"/>
        <div>
          <h3 style="color:var(--accent);font-size:15px">Türkiye Geneli Aktarma & Filo Ağı</h3>
          <p class="muted sm mt6">${d.branch_count} aktif şube ve aktarma merkezi üzerinden ${d.active_vehicles} aktif araçla kesintisiz 81 il sevkiyat takibi.</p>
          <button class="btn btn-sm btn-primary mt10" onclick="goPage('radar')">Canlı Radarı Aç →</button>
        </div>
      </div>
      <div class="card showcase-item">
        <img src="/assets/illus_package.png" class="showcase-img" alt="Dijital İmza ve Etiket" loading="lazy"/>
        <div>
          <h3 style="color:var(--teal);font-size:15px">Dijital İmza, 4'lü Etiket & KDV'li Fatura</h3>
          <p class="muted sm mt6">QR/Barkod doğrulama, 4 haneli teslimat PIN'i, toplu PDF etiket ve kurumsal finansal raporlar tek ekranda.</p>
          <button class="btn btn-sm btn-teal mt10" onclick="goPage('operations')">Operasyon & Liste →</button>
        </div>
      </div>
    </div>
    <div class="grid-2 mt14">
      <div class="card"><h3 class="mb12" style="color:var(--danger)">⚠️ Gecikmiş & Öncelikli Kargolar</h3>
        ${d.delayed_list.length ? d.delayed_list.map((s) => `<div class="row-between card mb6" style="padding:10px;background:var(--danger-bg)"><div><b>${esc(s.takip_no)}</b> • ${esc(s.gonderici_il)} → ${esc(s.alici_il)}<div class="sm muted">${esc(s.mevcut_sube)} • ${esc(s.delay_text)}</div></div><button class="btn btn-sm btn-danger" onclick="openTrackingFor('${esc(s.takip_no)}')">İncele</button></div>`).join("") : '<div class="muted">✔ Tüm kargolar zamanında.</div>'}
      </div>
      <div class="card"><h3 class="mb12">🕒 Son Lojistik Hareketleri</h3>
        ${d.recent_history.map((h) => `<div class="row-between card mb6" style="padding:10px"><div><b>${esc(h.takip_no)}</b> • ${esc(h.durum)}<div class="sm muted">${esc(h.zaman_tr)} • ${esc(h.il)} - ${esc(h.sube)}</div></div><button class="btn btn-sm btn-primary" onclick="openTrackingFor('${esc(h.takip_no)}')">Takip</button></div>`).join("")}
      </div>
    </div>
    <div class="muted sm mt10">⚡ RAM önbellek: ${d.cache_stats.hits} isabet / ${d.cache_stats.misses} ıska • TTL ${d.cache_stats.ttl_s}s</div>`;
};

// --- 7.2 KARGO SORGULAMA & ROTA ---
PAGES.tracking = async (root) => {
  root.innerHTML = `
    ${pageBanner("🧭 ANLIK KONUM & 81 İL ROTA SİMÜLASYONU", "Kargo Sorgulama & Canlı Rota Takibi", "60 saniyelik RAM önbelleği, UNIQUE INDEX sorgusu, yazarken ön yükleme ve gerçek GeoJSON 81 il haritasıyla anlık takip.", "illus_tracking.png")}
    <div class="card mb12">
      <form class="track-search-row" style="margin-top:0" onsubmit="event.preventDefault();runAuthTrack($('trk-in').value)">
        <input id="trk-in" class="track-input" placeholder="Takip numarası (yazarken ön yüklenir)" autocomplete="off" oninput="scheduleAuthPrefetch()"/>
        <button class="btn btn-primary btn-lg" type="submit">🔍 Sorgula</button>
      </form>
      <div class="chip-bar"><span id="trk-pre" class="prefetch-hint"></span><div id="trk-chips" class="chips-group"></div></div>
    </div>
    <div id="trk-out"></div>`;
  const rec = getRecent();
  $("trk-chips").innerHTML = rec.map((tn) => `<button class="chip" onclick="runAuthTrack('${esc(tn)}')">${esc(tn)}</button>`).join("");
  let initial = S.pendingTrack || rec[0];
  S.pendingTrack = null;
  if (!initial) {
    const l = await api("/api/shipments");
    initial = l.items[0] ? l.items[0].takip_no : "";
  }
  if (initial) runAuthTrack(initial);
};

function scheduleAuthPrefetch() {
  debounce("auth_prefetch", 220, async () => {
    const tn = ($("trk-in").value || "").trim().toUpperCase();
    if (tn.length < 8) return;
    try {
      const d = await api(`/api/shipments/track/${encodeURIComponent(tn)}`);
      S.prefetch.set("A:" + tn, { ts: Date.now(), data: d });
      if ($("trk-pre")) $("trk-pre").textContent = `⚡ Ön yüklendi: ${tn}`;
    } catch (_e) {}
  });
}

async function runAuthTrack(tn, force = false) {
  tn = (tn || "").trim().toUpperCase();
  if (!tn) return;
  if ($("trk-in")) $("trk-in").value = tn;
  const out = $("trk-out");
  const t0 = performance.now();
  let d;
  const pre = S.prefetch.get("A:" + tn);
  if (!force && pre && Date.now() - pre.ts < 60000) {
    d = pre.data;
    d._src = `⚡ Tarayıcı önbelleği • ${Math.round(performance.now() - t0)} ms`;
  } else {
    out.innerHTML = `<div class="muted">⏳ Sorgulanıyor...</div>`;
    try {
      d = await api(`/api/shipments/track/${encodeURIComponent(tn)}${force ? "?force=true" : ""}`);
      S.prefetch.set("A:" + tn, { ts: Date.now(), data: d });
      d._src = `⚡ ${d.source === "ram_cache" ? "RAM önbellek" : "UNIQUE INDEX"} • sunucu ${d.elapsed_ms} ms`;
    } catch (e) {
      out.innerHTML = `<div class="card"><div class="err-msg">⚠ ${esc(e.message)}</div></div>`;
      return;
    }
  }
  const sh = d.shipment;
  const rec = [tn, ...getRecent().filter((x) => x !== tn)].slice(0, 8);
  try {
    localStorage.setItem(LS_RECENT, JSON.stringify(rec));
  } catch (_e) {}
  const stops = d.stops
    .map((st) => {
      const cls = st.durak_durumu === "Tamamlandı" ? "done" : st.durak_durumu === "Mevcut Konum" ? "cur" : "";
      return `<div class="stop-box ${cls}"><b>${cls === "done" ? "✔" : cls === "cur" ? "●" : "○"} ${esc(st.sira_no)}. ${esc(st.il)}</b><div class="sm muted">${esc(st.sube_adi)}</div><div class="sm">${esc(st.gerceklesen_tr !== "-" ? st.gerceklesen_tr : st.planlanan_tr)}</div><div class="sm muted">${esc(st.arac_plaka || "")}</div></div>`;
    })
    .join("");
  const hist = d.history
    .slice()
    .reverse()
    .map((h) => `<div class="tl-item"><div class="tl-time">${esc(h.zaman_tr)}</div><div><b>${esc(h.durum)}</b> — ${esc(h.il)} / ${esc(h.sube)}<div class="sm muted">${esc([h.arac_plaka && "Araç: " + h.arac_plaka, h.kurye_adi && "Kurye: " + h.kurye_adi].filter(Boolean).join(" • "))}</div><div class="sm">${esc(h.aciklama)}</div></div></div>`)
    .join("");
  const notifs = d.notifications
    .map((n) => `<div class="card mb6" style="padding:10px"><div class="row-between"><b style="color:${n.kanal === "SMS" ? "var(--teal)" : "var(--amber)"}">[${esc(n.kanal)}] ${esc(n.konu)}</b><span class="sm muted">${esc(n.zaman_tr)}</span></div><div class="sm mt6">${esc(n.mesaj)}</div></div>`)
    .join("");
  out.innerHTML = `
    ${sh.is_delayed ? `<div class="card mb12" style="background:var(--danger-bg);border-color:var(--danger)"><b style="color:var(--danger)">⚠ GECİKME: Tahmini teslimat (${esc(sh.eta_tr)}) aşıldı — ${esc(sh.delay_text)}</b></div>` : ""}
    <div class="card mb12">
      <div class="row-between"><div><h2>${esc(sh.takip_no)}</h2><div class="muted">${esc(sh.gonderici_il)} (${esc(sh.gonderici_ilce)}) → ${esc(sh.alici_il)} (${esc(sh.alici_ilce)}) • ${fmtNum(sh.mesafe_km, 0)} km</div></div>
      <div class="row gap wrap">${statusBadge(sh)}<span class="prefetch-hint">${esc(d._src)}</span></div></div>
      <div class="kpi-grid mt10">
        ${kpi("📍 Mevcut Konum", sh.mevcut_il, sh.mevcut_sube, "#EA580C", "icon_transit.png")}
        ${kpi("🚛 Araç / Kurye", sh.arac_plaka || "-", `${sh.kurye_adi || "-"} • Kalkış ${sh.kalkis_tr}`, "var(--teal)", "icon_delivery.png")}
        ${kpi("⏱️ Tahmini Teslimat", sh.eta_tr, sh.delay_text, sh.is_delayed ? "var(--danger)" : "var(--success)", sh.is_delayed ? "icon_delayed.png" : "icon_delivered.png")}
        ${kpi("📦 Paket & Ödeme", `${fmtNum(sh.agirlik)} kg / ${fmtNum(sh.desi)} ds`, `${sh.odeme_turu} • ${sh.ucret_tr}${sh.teslim_kodu && isStaff() ? " • PIN " + sh.teslim_kodu : ""}`, "var(--amber)", "icon_total.png")}
      </div>
      <div class="sm muted">Gönderici: ${esc(sh.gonderici_ad)} (${esc(sh.gonderici_tel)}) • Alıcı: ${esc(sh.alici_ad)} (${esc(sh.alici_tel)}) ${sh.ozel_etiketler ? "• Özel: " + esc(sh.ozel_etiketler) : ""} ${sh.teslim_alan_ad ? "• Teslim Alan: " + esc(sh.teslim_alan_ad) : ""}</div>
      <div class="row gap wrap mt10">
        <button class="btn btn-sm btn-amber" onclick="downloadFile('/api/shipments/${sh.id}/label.pdf')">🖨️ PDF Etiket</button>
        ${sh.durum === "Teslim Edildi" ? `<button class="btn btn-sm btn-teal" onclick="downloadFile('/api/shipments/${sh.id}/receipt.pdf')">📄 Teslimat Tutanağı</button>` : ""}
        ${isStaff() ? `<button class="btn btn-sm btn-ghost" onclick="downloadFile('/api/shipments/${sh.id}/invoice.pdf')">🧾 KDV'li Fatura</button>
          <button class="btn btn-sm btn-ghost" onclick="openOpModal(${sh.id})">✏️ Operasyon Güncelle</button>
          ${sh.durum !== "Teslim Edildi" ? `<button class="btn btn-sm btn-success" onclick="simulateStep(${sh.id},'${esc(sh.takip_no)}')">⏩ Simülasyon İlerlet</button>` : ""}` : ""}
        <button class="btn btn-sm btn-ghost" onclick="runAuthTrack('${esc(sh.takip_no)}',true)">↻ Taze Veri</button>
      </div>
    </div>
    <div class="card mb12">
      <div class="row-between"><h3>🧭 İstikamet İlerlemesi & Durak Zinciri</h3><b style="color:var(--success)">%${esc(sh.progress_pct)}</b></div>
      <div class="pbar-track"><div class="pbar-fill" style="width:${Number(sh.progress_pct) || 0}%"></div></div>
      <div class="stops-grid">${stops}</div>
    </div>
    <div class="grid-2">
      <div class="card"><h3 class="mb12">🗺️ Türkiye 81 İl Rota Haritası</h3><div id="trk-map" class="map-stage"><div class="muted" style="padding:40px;text-align:center">🗺️ Harita yükleniyor...</div></div></div>
      <div class="card"><div class="subtabs"><button class="subtab active" onclick="trkTab(this,'trk-h')">Hareket Çizelgesi</button><button class="subtab" onclick="trkTab(this,'trk-n')">📩 Müşteri Bildirimleri (${d.notifications.length})</button></div>
        <div id="trk-h" style="max-height:440px;overflow:auto">${hist}</div><div id="trk-n" class="hidden" style="max-height:440px;overflow:auto">${notifs || '<div class="muted">Bildirim yok.</div>'}</div></div>
    </div>`;
  setTimeout(() => renderRouteMap($("trk-map"), d.stops, sh.durum), 20);
}
function trkTab(btn, id) {
  btn.parentElement.querySelectorAll(".subtab").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  ["trk-h", "trk-n"].forEach((x) => $(x).classList.toggle("hidden", x !== id));
}
async function simulateStep(id, tn) {
  try {
    const r = await api(`/api/shipments/${id}/simulate`, { method: "POST" });
    toast("⏩ " + r.message, 4200);
    S.prefetch.delete("A:" + tn);
    runAuthTrack(tn, true);
  } catch (e) {
    toast("⚠ " + e.message, 4000);
  }
}

// --- 7.3 CANLI FİLO RADARI (Masaüstü polish_ui.py ile birebir tasarım) ---
const RADAR_FILTERS = ["Tümü", "Gecikmiş", "Soğuk Zincir", "Dağıtımda", "Yolda / Aktarma"];

PAGES.radar = async (root) => {
  $("page-title").textContent = "Türkiye Geneli Canlı Filo & 81 İl Radarı";
  const d = await api("/api/radar");
  if (!root.isConnected) return;
  S.radar = {
    all: d.points || [],
    filtered: d.points || [],
    selected: null,
    mode: "Tümü",
    hubEdges: d.hub_edges || [],
    counts: d,
  };
  root.innerHTML = `
    <div class="radar-top-bar">
      <div class="radar-top-info">
        <div class="radar-top-title">🛰️ Türkiye Geneli Canlı Filo & Kargo Radarı</div>
        <div class="radar-top-stats">
          Aktif Gönderi: <b>${d.active_count}</b>
          <span class="rsep">•</span>
          <span class="rdot" style="background:#E11D48"></span> Gecikmiş: <b>${d.delayed_count}</b>
          <span class="rsep">•</span>
          ❄️ Soğuk Zincir: <b>${d.cold_count || 0}</b>
          <span class="rsep">•</span>
          <span class="rdot" style="background:#F59E0B"></span> Dağıtımda: <b>${d.out_count || 0}</b>
          <span class="rsep">•</span>
          🚛 Seferde Araç: <b>${d.active_vehicles || 0}</b>
        </div>
      </div>
      <div class="radar-seg" id="radar-seg">
        ${RADAR_FILTERS.map((f) => `<button type="button" class="radar-seg-btn${f === "Tümü" ? " active" : ""}" data-mode="${esc(f)}" onclick="setRadarFilter('${esc(f)}')">${esc(f)}</button>`).join("")}
      </div>
    </div>
    <div class="radar-grid">
      <div class="radar-map-card">
        <div id="radar-map-title" class="radar-map-title">Gerçek 81 İl Canlı Operasyon Radarı — ${d.active_count} Aktif Kargo (Tıklayarak İnceleyin)</div>
        <div id="radar-map" class="radar-map-stage"><div class="muted" style="padding:80px 20px;text-align:center">🛰️ 81 il haritası yükleniyor...</div></div>
      </div>
      <div class="radar-right-col">
        <div class="radar-tbl-wrap">
          <table class="radar-tbl">
            <thead>
              <tr><th>Takip No</th><th>Mevcut İl</th><th>Durum</th><th>Plaka</th><th>Zaman</th></tr>
            </thead>
            <tbody id="radar-tbody"></tbody>
          </table>
        </div>
        <div id="radar-det" class="radar-det-card">
          <div class="radar-det-title">📍 Haritadan veya listeden kargo seçiniz</div>
          <div class="radar-det-body">Aktif gönderilerin canlı konumu, araç doluluğu ve gecikme bilgisi burada görüntülenir.</div>
        </div>
      </div>
    </div>`;
  setRadarFilter("Tümü");
};

function setRadarFilter(mode) {
  const st = S.radar;
  if (!st) return;
  st.mode = mode;
  document.querySelectorAll("#radar-seg .radar-seg-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.mode === mode);
  });
  st.filtered = st.all.filter((s) => {
    if (mode === "Gecikmiş") return s.is_delayed || s.durum === "Teslim Edilemedi";
    if (mode === "Soğuk Zincir") return (s.ozel_etiketler || "").includes("Soğuk Zincir");
    if (mode === "Dağıtımda") return s.durum === "Dağıtıma Çıktı";
    if (mode === "Yolda / Aktarma") return ["Çıkış Şubesinden Yola Çıktı", "Aktarma Merkezinde", "Varış Şubesinde"].includes(s.durum);
    return true;
  });
  const titleEl = $("radar-map-title");
  if (titleEl) {
    titleEl.textContent = `Gerçek 81 İl Canlı Operasyon Radarı — ${st.filtered.length} Aktif Kargo (Tıklayarak İnceleyin)`;
  }
  renderRadarTable();
  if (st.filtered.length) {
    selectRadarShipment(st.filtered[0].id, false);
  } else {
    st.selected = null;
    const det = $("radar-det");
    if (det) {
      det.innerHTML = `
        <div class="radar-det-title">Bu filtrede aktif kargo bulunamadı</div>
        <div class="radar-det-body">Diğer radar filtrelerini deneyebilirsiniz.</div>`;
    }
    renderRadarMap($("radar-map"), [], null, st.hubEdges);
  }
}

function renderRadarTable() {
  const st = S.radar;
  const tb = $("radar-tbody");
  if (!st || !tb) return;
  const selId = st.selected ? st.selected.id : null;
  tb.innerHTML =
    st.filtered
      .map((s) => {
        const cls = [
          s.is_delayed ? "radar-row-delayed" : s.durum === "Dağıtıma Çıktı" ? "radar-row-out" : "",
          s.id === selId ? "radar-row-sel" : "",
        ]
          .filter(Boolean)
          .join(" ");
        return `<tr data-rid="${s.id}" class="${cls}" onclick="selectRadarShipment(${s.id}, false)" ondblclick="openTrackingFor('${esc(s.takip_no)}')">
          <td title="${esc(s.takip_no)}"><b>${esc(s.takip_no)}</b></td>
          <td title="${esc(s.mevcut_il)}">${esc(s.mevcut_il)}</td>
          <td title="${esc(s.durum)}">${esc(s.durum)}</td>
          <td title="${esc(s.arac_plaka || "-")}">${esc(s.arac_plaka || "-")}</td>
          <td title="${esc(s.delay_text || "-")}">${esc(s.delay_text || "-")}</td>
        </tr>`;
      })
      .join("") || `<tr><td colspan="5" class="muted" style="text-align:center;padding:24px">Bu filtrede kargo yok.</td></tr>`;
}

function selectRadarShipment(id, fromMap = false) {
  const st = S.radar;
  if (!st) return;
  const sh = st.filtered.find((x) => x.id === id) || st.all.find((x) => x.id === id);
  if (!sh) return;
  st.selected = sh;

  document.querySelectorAll("#radar-tbody tr").forEach((tr) => {
    const match = Number(tr.dataset.rid) === sh.id;
    tr.classList.toggle("radar-row-sel", match);
    if (match && fromMap) tr.scrollIntoView({ block: "nearest", behavior: "smooth" });
  });

  const vehTxt = sh.arac_plaka
    ? sh.arac_tipi
      ? `${sh.arac_plaka} (${sh.arac_tipi} • Doluluk %${sh.arac_doluluk ?? 0})`
      : sh.arac_plaka
    : "-";

  const det = $("radar-det");
  if (det) {
    det.innerHTML = `
      <div class="radar-det-title" style="color:${sh.is_delayed ? "var(--danger)" : "var(--accent)"}">📦 ${esc(sh.takip_no)} &nbsp;•&nbsp; ${esc(sh.gonderici_il)} → ${esc(sh.alici_il)}</div>
      <div class="radar-det-body">
        <div>Durum: <b>${esc(sh.durum)}</b> &nbsp;|&nbsp; Zaman: <b>${esc(sh.delay_text)}</b></div>
        <div>Mevcut Konum: ${esc(sh.mevcut_il)} — ${esc(sh.mevcut_sube)}</div>
        <div>Araç: ${esc(vehTxt)} &nbsp;|&nbsp; Kurye: ${esc(sh.kurye_adi || "-")}</div>
        <div>Alıcı: ${esc(sh.alici_ad)} (${esc(sh.alici_tel)}) &nbsp;|&nbsp; Etiket: ${esc(sh.ozel_etiketler || "Standart")}</div>
        <div>ETA: ${esc(sh.eta_tr)} &nbsp;|&nbsp; Ücret: <b>${esc(sh.ucret_tr)}</b></div>
      </div>
      <div class="radar-det-btns">
        <button class="btn btn-primary" onclick="openTrackingFor('${esc(sh.takip_no)}')">🧭 Rota & Simülasyona Git</button>
        <button class="btn btn-teal" onclick="downloadFile('/api/shipments/${sh.id}/invoice.pdf')">🧾 KDV'li Fatura PDF</button>
      </div>`;
  }
  renderRadarMap($("radar-map"), st.filtered, sh, st.hubEdges);
}

// --- 7.4 OPERASYON & LİSTE ---
PAGES.operations = async (root) => {
  const cities = S.meta.cities_sorted;
  root.innerHTML = `
    ${pageBanner("🚚 OPERASYON YÖNETİMİ & AKILLI ARAMA", "Operasyon & Kargo Listesi", "Doğal Türkçe akıllı arama, anlık filtreleme, 4'lü toplu barkod etiketi, %20 KDV'li fatura ve tek tıkla durum güncelleme.", "illus_package.png", `<button class="btn btn-sm btn-primary" onclick="goPage('new_shipment')">📦 Yeni Kargo</button><button class="btn btn-sm btn-teal" onclick="batchLabels()">🏷️ 4'lü Toplu Etiket</button>`, "var(--teal)")}
    <div class="card mb12">
      <div class="row gap wrap">
        <input id="smart-q" style="flex:1;min-width:240px" placeholder="🤖 Akıllı Arama: 'Ankara çıkışlı gecikmiş kargolar', 'kapıda ödemesi bekleyen', 'soğuk zincir'..." onkeydown="if(event.key==='Enter')runSmartSearch()"/>
        <button class="btn btn-teal" onclick="runSmartSearch()">Akıllı Ara</button>
      </div>
      <div id="smart-info" class="sm mt6" style="color:var(--teal)"></div>
      <div class="row gap wrap mt10">
        <input id="op-q" style="flex:1;min-width:200px" placeholder="🔎 Takip no, gönderici, alıcı, il, şube, plaka..." oninput="debounce('opq',250,loadOps)"/>
        <select id="op-st" style="width:200px" onchange="loadOps()"><option value="Tümü">Tüm Durumlar</option>${opts(S.meta.statuses)}</select>
        <select id="op-city" style="width:160px" onchange="loadOps()"><option value="Tümü">Tüm İller</option>${opts(cities)}</select>
        <label class="inline-chk"><input id="op-del" type="checkbox" onchange="loadOps()"/> Sadece gecikmiş</label>
        <button class="btn btn-ghost btn-sm" onclick="resetOps()">Sıfırla</button>
        <button class="btn btn-teal btn-sm" onclick="batchLabels()">🏷️ 4'lü Toplu Etiket</button>
      </div>
    </div>
    <div class="row-between mb6"><b id="op-count" class="muted"></b><div id="op-pager" class="row gap"></div></div>
    <div class="tbl-wrap"><table><thead><tr><th><input type="checkbox" onchange="document.querySelectorAll('.op-chk').forEach(c=>c.checked=this.checked)"/></th><th>Takip No</th><th>Durum</th><th>Zaman / Gecikme</th><th>Güzergâh</th><th>Mevcut Şube</th><th>Plaka / Kurye</th><th>ETA</th><th>Ücret</th><th>İşlem</th></tr></thead><tbody id="op-body"></tbody></table></div>`;
  S.opSmart = null;
  await loadOps();
};
function resetOps() {
  ["op-q", "smart-q"].forEach((id) => ($(id).value = ""));
  $("op-st").value = "Tümü";
  $("op-city").value = "Tümü";
  $("op-del").checked = false;
  $("smart-info").textContent = "";
  S.opSmart = null;
  loadOps();
}
async function loadOps() {
  if (S.opSmart) {
    S.opRows = S.opSmart;
  } else {
    const p = new URLSearchParams({ q: $("op-q").value, status: $("op-st").value, city: $("op-city").value, delayed_only: $("op-del").checked });
    const d = await api(`/api/shipments?${p}`);
    S.opRows = d.items;
  }
  S.opPage = 1;
  renderOpsPage();
}
function renderOpsPage() {
  const size = 50;
  const pages = Math.max(1, Math.ceil(S.opRows.length / size));
  S.opPage = Math.min(Math.max(1, S.opPage), pages);
  const rows = S.opRows.slice((S.opPage - 1) * size, S.opPage * size);
  $("op-count").textContent = `${S.opRows.length} kayıt • Sayfa ${S.opPage}/${pages}`;
  $("op-pager").innerHTML = `<button class="btn btn-sm btn-ghost" onclick="S.opPage--;renderOpsPage()">‹ Önceki</button><button class="btn btn-sm btn-ghost" onclick="S.opPage++;renderOpsPage()">Sonraki ›</button>`;
  $("op-body").innerHTML =
    rows
      .map(
        (s) => `<tr class="${s.is_delayed ? "row-delayed" : s.durum === "Teslim Edildi" ? "row-delivered" : ""}">
        <td><input type="checkbox" class="op-chk" value="${s.id}"/></td>
        <td><b>${esc(s.takip_no)}</b></td><td>${statusBadge(s)}</td><td>${esc(s.delay_text)}</td>
        <td>${esc(s.gonderici_il)} → ${esc(s.alici_il)}</td><td>${esc(s.mevcut_sube)}</td>
        <td>${esc(s.arac_plaka || "-")}<div class="sm muted">${esc(s.kurye_adi || "-")}</div></td><td>${esc(s.eta_tr)}</td><td>${esc(s.ucret_tr)}</td>
        <td><div class="ops-actions">
          <button class="btn btn-sm btn-primary" title="Rota & Takip" onclick="openTrackingFor('${esc(s.takip_no)}')">🧭</button>
          <button class="btn btn-sm btn-ghost" title="Operasyon Güncelle" onclick="openOpModal(${s.id})">✏️</button>
          <button class="btn btn-sm btn-amber" title="PDF Etiket" onclick="downloadFile('/api/shipments/${s.id}/label.pdf')">🖨️</button>
          ${isAdmin() ? `<button class="btn btn-sm btn-danger" title="Çöp Kutusuna Taşı" onclick="deleteShipment(${s.id},'${esc(s.takip_no)}')">🗑️</button>` : ""}
        </div></td></tr>`
      )
      .join("") || `<tr><td colspan="10" class="muted">Kayıt bulunamadı.</td></tr>`;
}
async function runSmartSearch() {
  const q = $("smart-q").value.trim();
  if (!q) {
    S.opSmart = null;
    $("smart-info").textContent = "";
    return loadOps();
  }
  try {
    const d = await api("/api/shipments/smart-search", { method: "POST", body: { query: q } });
    S.opSmart = d.items;
    $("smart-info").textContent = `🤖 ${d.summary || ""} ${d.applied_filters && d.applied_filters.length ? "• Filtreler: " + d.applied_filters.join(", ") : ""} ${d.insight ? "• " + d.insight : ""}`;
    loadOps();
  } catch (e) {
    toast("⚠ " + e.message);
  }
}
function batchLabels() {
  const ids = [...document.querySelectorAll(".op-chk:checked")].map((c) => c.value);
  const list = ids.length ? ids : S.opRows.slice(0, 12).map((s) => s.id);
  downloadFile(`/api/shipments/batch-labels.pdf?ids=${list.join(",")}`);
}
async function deleteShipment(id, tn) {
  if (!confirm(`${tn} kargosu çöp kutusuna taşınsın mı?`)) return;
  try {
    await api(`/api/shipments/${id}`, { method: "DELETE" });
    toast("🗑️ Kargo çöp kutusuna taşındı.");
    loadOps();
  } catch (e) {
    toast("⚠ " + e.message);
  }
}
async function openOpModal(id) {
  const row = (S.opRows || []).find((x) => x.id === id);
  let sh = row;
  if (!sh) {
    const l = await api("/api/shipments");
    sh = l.items.find((x) => x.id === id);
  }
  if (!sh) return toast("⚠ Kargo bulunamadı.");
  const [br, fl] = await Promise.all([api("/api/branches"), api("/api/fleet")]);
  const branches = br.items.map((b) => b.sube_adi);
  if (!branches.includes(sh.mevcut_sube)) branches.unshift(sh.mevcut_sube);
  const plates = ["", ...fl.vehicles.map((v) => v.plaka)];
  const couriers = ["", ...fl.couriers.map((c) => c.ad_soyad)];
  openModal(
    `✏️ Operasyon Güncelle — ${sh.takip_no}`,
    `<div class="form-grid-2">
      <div><label>Yeni Durum *</label><select id="om-st">${opts(S.meta.statuses, sh.durum)}</select></div>
      <div><label>Bulunduğu İl *</label><select id="om-il">${opts(S.meta.cities_sorted, sh.mevcut_il)}</select></div>
      <div><label>Şube / Aktarma *</label><select id="om-sb">${opts(branches, sh.mevcut_sube)}</select></div>
      <div><label>Araç Plakası</label><select id="om-pl">${opts(plates, sh.arac_plaka)}</select></div>
      <div><label>Kurye</label><select id="om-ky">${opts(couriers, sh.kurye_adi)}</select></div>
      <div><label>Varış Saati</label><input id="om-vr" type="datetime-local" value="${nowLocalInput()}"/></div>
    </div>
    <label>Açıklama (hareket geçmişine eklenir)</label><input id="om-not" type="text" placeholder="Operasyon notu..."/>
    <div id="om-err" class="err-msg"></div>
    <button class="btn btn-success btn-full mt10" onclick="saveOp(${sh.id},'${esc(sh.takip_no)}')">💾 Güncelle & Geçmişe Ekle</button>`
  );
}
async function saveOp(id, tn) {
  try {
    await api(`/api/shipments/${id}/operation`, {
      method: "PUT",
      body: {
        durum: $("om-st").value,
        mevcut_il: $("om-il").value,
        mevcut_sube: $("om-sb").value,
        arac_plaka: $("om-pl").value,
        kurye_adi: $("om-ky").value,
        varis_zamani: inputToIso($("om-vr").value),
        aciklama: $("om-not").value,
      },
    });
    closeModal();
    S.prefetch.delete("A:" + tn);
    toast("✔ Operasyon güncellendi ve müşteri bildirimi oluşturuldu.");
    if (S.page === "operations") loadOps();
    else if (S.page === "tracking") runAuthTrack(tn, true);
    refreshNotifCount();
  } catch (e) {
    $("om-err").textContent = "⚠ " + e.message;
  }
}

// --- 7.5 YENİ KARGO OLUŞTUR ---
PAGES.new_shipment = async (root) => {
  const [fl, corp] = await Promise.all([api("/api/fleet"), api("/api/corporate").catch(() => ({ items: [] }))]);
  if (!root.isConnected) return;
  const c = S.meta.cities_sorted;
  S.corpList = corp.items;
  root.innerHTML = `
    ${pageBanner("📦 81 İL HAVERSİNE MESAFE & TARİFE MOTORU", "Yeni Kargo Kaydı Oluştur", "Otomatik takip numarası, kurumsal müşteri indirimi, araç kapasite/bakım koruması ve aktarma rota planı anında hesaplanır.", "hero_truck.png")}
    <div class="grid-2">
      <div class="card"><h3 class="mb12">📤 Gönderici Bilgileri</h3>
        <div class="form-grid-2"><div><label>Ad Soyad *</label><input id="ns-gad"/></div><div><label>Telefon *</label><input id="ns-gtel" type="tel"/></div>
        <div><label>İl *</label><select id="ns-gil" onchange="nsFee()">${opts(c, "İstanbul")}</select></div><div><label>İlçe</label><input id="ns-gilce" value="Merkez"/></div></div>
        <label>Açık Adres *</label><input id="ns-gadr"/>
        <label>Kurumsal Müşteri (İndirimli Tarife)</label><select id="ns-corp" onchange="nsFee()"><option value="">— Bireysel —</option>${corp.items.map((x) => `<option value="${x.id}">${esc(x.firma_adi)} (%${fmtNum(x.indirim_orani)})</option>`).join("")}</select>
      </div>
      <div class="card"><h3 class="mb12">📥 Alıcı Bilgileri</h3>
        <div class="form-grid-2"><div><label>Ad Soyad *</label><input id="ns-aad"/></div><div><label>Telefon *</label><input id="ns-atel" type="tel"/></div>
        <div><label>İl *</label><select id="ns-ail" onchange="nsFee()">${opts(c, "Ankara")}</select></div><div><label>İlçe</label><input id="ns-ailce" value="Merkez"/></div></div>
        <label>Açık Adres *</label><input id="ns-aadr"/>
      </div>
    </div>
    <div class="card mt14"><h3 class="mb12">📦 Paket, Ödeme & Araç</h3>
      <div class="form-grid-4">
        <div><label>Ağırlık (kg) *</label><input id="ns-kg" type="number" step="0.1" value="2.5" oninput="debounce('nsf',250,nsFee)"/></div>
        <div><label>Desi *</label><input id="ns-ds" type="number" step="0.1" value="3" oninput="debounce('nsf',250,nsFee)"/></div>
        <div><label>Ödeme Türü</label><select id="ns-pay" onchange="nsFee()">${opts(S.meta.payment_types)}</select></div>
        <div><label>Kapıda Ürün Bedeli (₺)</label><input id="ns-cod" type="number" value="0"/></div>
        <div><label>Araç Plakası</label><select id="ns-pl"><option value="">— Sonra atanacak —</option>${fl.vehicles.filter((v) => v.durum !== "Bakımda").map((v) => `<option value="${esc(v.plaka)}">${esc(v.plaka)} (${fmtNum(v.mevcut_yuk_kg, 0)}/${fmtNum(v.max_agirlik_kg, 0)} kg)</option>`).join("")}</select></div>
        <div><label>Kurye</label><select id="ns-ky"><option value="">— Araç varsayılanı —</option>${opts(fl.couriers.map((x) => x.ad_soyad))}</select></div>
        <div style="grid-column:span 2"><label>Özel Not</label><input id="ns-not" placeholder="Örn. Hafta içi teslim"/></div>
      </div>
      <div class="row gap wrap mt10">
        ${[["fr", "Kırılabilir"], ["cc", "Soğuk Zincir"], ["ex", "Ekspres"], ["se", "Hassas"]].map(([k, l]) => `<label class="inline-chk"><input id="ns-${k}" type="checkbox" onchange="nsFee()"/> ${l}</label>`).join("")}
      </div>
      <div id="ns-fee" class="mt10"></div>
      <div id="ns-err" class="err-msg"></div>
      <button class="btn btn-primary btn-lg mt10" onclick="nsSave()">📦 Kargoyu Kaydet & Takip No Üret</button>
    </div>`;
  nsFee();
};
async function nsFee() {
  try {
    const corpId = $("ns-corp").value;
    const corp = (S.corpList || []).find((x) => String(x.id) === corpId);
    const ds = Math.max(0.5, +$("ns-ds").value || 0.5);
    const side = Math.cbrt(ds * 3000);
    const d = await api("/api/calculator/desi", {
      method: "POST",
      auth: false,
      body: {
        origin: $("ns-gil").value,
        dest: $("ns-ail").value,
        width_cm: side,
        length_cm: side,
        height_cm: side,
        weight_kg: +$("ns-kg").value || 0.1,
        payment_type: $("ns-pay").value,
        fragile: $("ns-fr").checked,
        cold_chain: $("ns-cc").checked,
        express: $("ns-ex").checked,
        sensitive: $("ns-se").checked,
        discount_pct: corp ? corp.indirim_orani : 0,
      },
    });
    $("ns-fee").innerHTML = `<div class="kpi-grid">${kpi("Mesafe (Haversine)", fmtNum(d.mesafe_km, 0) + " km", `[${d.origin_plate}] → [${d.dest_plate}]`, "var(--teal)", "icon_transit.png")}${kpi("Ücretlenen Birim", fmtNum(d.ucretlendirilen_birim, 2), "max(kg, desi)", "var(--amber)", "icon_total.png")}${kpi("Tahmini Teslim", "~" + d.estimated_hours + " saat", d.indirim_orani ? `%${fmtNum(d.indirim_orani)} kurumsal indirim` : "Standart tarife", "#EA580C", "icon_delivery.png")}${kpi("Toplam Ücret", d.toplam_tr, `Ara toplam ${fmtTL(d.ara_toplam)}`, "var(--success)", "icon_revenue.png")}</div>`;
  } catch (_e) {}
}
async function nsSave() {
  $("ns-err").textContent = "";
  try {
    const r = await api("/api/shipments", {
      method: "POST",
      body: {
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
    openModal(
      "✔ Kargo Oluşturuldu",
      `<h2>${esc(r.takip_no)}</h2><p class="muted mt6">${esc(r.shipment.gonderici_il)} → ${esc(r.shipment.alici_il)} • ${esc(r.shipment.ucret_tr)} • ETA ${esc(r.shipment.eta_tr)}</p>
       <div class="row gap wrap mt14"><button class="btn btn-amber" onclick="downloadFile('/api/shipments/${r.id}/label.pdf')">🖨️ PDF Etiket</button><button class="btn btn-primary" onclick="openTrackingFor('${esc(r.takip_no)}')">🧭 Takibe Git</button><button class="btn btn-ghost" onclick="closeModal();goPage('new_shipment')">➕ Yeni Kargo</button></div>`
    );
  } catch (e) {
    $("ns-err").textContent = "⚠ " + e.message;
  }
}

// --- 7.6 HIZLI OKUT-GEÇ (Masaüstü ops_tools_ui.py ile birebir tasarım) ---
function playScanBeep(ok = true) {
  const sw = $("qs-sound");
  if (sw && !sw.checked) return;
  try {
    const AC = window.AudioContext || window.webkitAudioContext;
    if (!AC) return;
    if (!S._audioCtx) S._audioCtx = new AC();
    const ctx = S._audioCtx;
    if (ctx.state === "suspended") ctx.resume().catch(() => {});
    const tone = (freq, start, dur) => {
      const osc = ctx.createOscillator();
      const gain = ctx.createGain();
      osc.type = ok ? "sine" : "sawtooth";
      osc.frequency.setValueAtTime(freq, ctx.currentTime + start);
      gain.gain.setValueAtTime(0.08, ctx.currentTime + start);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + start + dur);
      osc.connect(gain);
      gain.connect(ctx.destination);
      osc.start(ctx.currentTime + start);
      osc.stop(ctx.currentTime + start + dur + 0.01);
    };
    if (ok) {
      tone(980, 0, 0.065);
      tone(1320, 0.075, 0.085);
    } else {
      tone(320, 0, 0.18);
    }
  } catch (_e) {}
}

PAGES.quick_scan = async (root) => {
  $("page-title").textContent = "Şube Hızlı Okut-Geç İstasyonu";
  const [br, fl, sh] = await Promise.all([api("/api/branches"), api("/api/fleet"), api("/api/shipments")]);
  if (!root.isConnected) return;
  const branches = (br.items || []).map((b) => b.sube_adi);
  const vehOpts = (fl.vehicles || []).map((v) => ({
    val: v.plaka,
    lbl: `${v.plaka} — ${v.arac_tipi} (${v.durum})`,
  }));
  const couriers = (fl.couriers || []).map((c) => c.ad_soyad);
  const activeTests = (sh.items || []).filter((x) => x.durum !== "Teslim Edildi").slice(0, 6);

  S.qsState = { ok: 0, err: 0, kg: 0, desi: 0 };

  root.innerHTML = `
    <div class="qs-kpi-row">
      <div class="qs-kpi-card">
        <div class="qs-kpi-bar" style="background:#16A34A"></div>
        <div class="qs-kpi-lbl">Başarılı Okutma</div>
        <div id="qs-s-ok" class="qs-kpi-val" style="color:#16A34A">0</div>
      </div>
      <div class="qs-kpi-card">
        <div class="qs-kpi-bar" style="background:#E11D48"></div>
        <div class="qs-kpi-lbl">Hatalı / Engellenen</div>
        <div id="qs-s-err" class="qs-kpi-val" style="color:#E11D48">0</div>
      </div>
      <div class="qs-kpi-card">
        <div class="qs-kpi-bar" style="background:#EA580C"></div>
        <div class="qs-kpi-lbl">Toplam İşlenen Ağırlık</div>
        <div id="qs-s-kg" class="qs-kpi-val" style="color:#EA580C">0.0 kg</div>
      </div>
      <div class="qs-kpi-card">
        <div class="qs-kpi-bar" style="background:#0D9488"></div>
        <div class="qs-kpi-lbl">Toplam İşlenen Desi</div>
        <div id="qs-s-desi" class="qs-kpi-val" style="color:#0D9488">0.0 desi</div>
      </div>
    </div>

    <div class="qs-card">
      <div class="qs-card-hdr">
        <div class="qs-card-title">⚙️ &nbsp;İstasyon Hedef Profili (Okutulan her kargoya otomatik uygulanır)</div>
        <label class="qs-switch-wrap">
          <input id="qs-sound" type="checkbox" checked />
          <span class="qs-switch-track"><span class="qs-switch-thumb"></span></span>
          <span class="qs-switch-lbl">🔊 Sesli Onay (Bip)</span>
        </label>
      </div>
      <div class="qs-profile-grid">
        <div>
          <label>Uygulanacak Durum *</label>
          <div class="qs-sel-wrap"><select id="qs-st" class="qs-select">${opts(S.meta.statuses, "Aktarma Merkezinde")}</select><span class="qs-sel-cap" aria-hidden="true">▾</span></div>
        </div>
        <div>
          <label>Bulunduğu İl (81 İl) *</label>
          <div class="qs-sel-wrap"><select id="qs-il" class="qs-select">${opts(S.meta.cities_sorted, "İstanbul")}</select><span class="qs-sel-cap" aria-hidden="true">▾</span></div>
        </div>
        <div>
          <label>Şube / Aktarma Merkezi *</label>
          <div class="qs-sel-wrap"><select id="qs-sb" class="qs-select">${opts(branches, branches[0] || "")}</select><span class="qs-sel-cap" aria-hidden="true">▾</span></div>
        </div>
        <div>
          <label>Atanacak Araç Plakası</label>
          <div class="qs-sel-wrap">
            <select id="qs-veh" class="qs-select">
              <option value="">(Mevcut Aracı Koru)</option>
              ${vehOpts.map((v) => `<option value="${esc(v.val)}">${esc(v.lbl)}</option>`).join("")}
            </select>
            <span class="qs-sel-cap" aria-hidden="true">▾</span>
          </div>
        </div>
        <div>
          <label>Kurye / Sorumlu</label>
          <div class="qs-sel-wrap">
            <select id="qs-cour" class="qs-select">
              <option value="">(Mevcut Kuryeyi Koru)</option>
              ${opts(couriers)}
            </select>
            <span class="qs-sel-cap" aria-hidden="true">▾</span>
          </div>
        </div>
        <div class="qs-note-span">
          <label>Seri Tarama Açıklama Notu</label>
          <input id="qs-note" type="text" value="Hızlı Okut-Geç İstasyonu ile seri tarama yapıldı." placeholder="Örn. Gece aktarma bandından seri taramayla kabul edildi" />
        </div>
      </div>
    </div>

    <div class="qs-scan-card">
      <div class="qs-scan-title">⚡ &nbsp;Barkod / QR Okutun veya Takip Numarasını Yazıp ENTER'a Basın</div>
      <div class="qs-scan-row">
        <input id="qs-in" class="qs-scan-input" placeholder="KRG-2026-XXXXXX okutun ve ENTER basın..." autocomplete="off" onkeydown="if(event.key==='Enter'){event.preventDefault();qsScan();}" />
        <button type="button" class="btn qs-btn-scan" onclick="qsScan()">⚡ Okut &amp; Güncelle</button>
        <button type="button" class="btn qs-btn-cam" onclick="openCameraQrModal()">📷 Kamera QR</button>
      </div>
      <div id="qs-banner" class="qs-banner">Hazır — Barkod okuyucu veya klavyeden takip numarası bekleniyor.</div>
      ${
        activeTests.length
          ? `<div class="qs-chips-row"><span class="qs-chips-lbl">Hızlı Test Kargoları:</span>${activeTests
              .map((t) => `<button type="button" class="qs-chip" onclick="qsScan('${esc(t.takip_no)}')">${esc(t.takip_no)}</button>`)
              .join("")}</div>`
          : ""
      }
    </div>

    <div class="qs-tbl-card">
      <table class="qs-tbl">
        <thead>
          <tr>
            <th>Saat</th>
            <th>Takip No</th>
            <th>Sonuç</th>
            <th>Önceki Durum</th>
            <th>Yeni Durum</th>
            <th>Şube / İl</th>
            <th>Araç Plaka</th>
            <th>Detay</th>
          </tr>
        </thead>
        <tbody id="qs-log"></tbody>
      </table>
    </div>`;

  setTimeout(() => {
    if ($("qs-in")) $("qs-in").focus();
  }, 50);
};

function _updateQsStats() {
  const st = S.qsState || { ok: 0, err: 0, kg: 0, desi: 0 };
  if ($("qs-s-ok")) $("qs-s-ok").textContent = String(st.ok);
  if ($("qs-s-err")) $("qs-s-err").textContent = String(st.err);
  if ($("qs-s-kg")) $("qs-s-kg").textContent = `${st.kg.toFixed(1)} kg`;
  if ($("qs-s-desi")) $("qs-s-desi").textContent = `${st.desi.toFixed(1)} desi`;
}

async function qsScan(rawCode = null) {
  const inp = $("qs-in");
  const code = (rawCode !== null ? String(rawCode) : inp ? inp.value : "").trim().toUpperCase();
  if (inp) inp.value = "";
  if (!code) return;

  const nowT = new Date().toLocaleTimeString("tr-TR", { hour12: false });
  const newSt = $("qs-st") ? $("qs-st").value : "Aktarma Merkezinde";
  const newIl = $("qs-il") ? $("qs-il").value : "İstanbul";
  const newSb = $("qs-sb") ? $("qs-sb").value : "";
  const plate = $("qs-veh") ? $("qs-veh").value : "";
  const courier = $("qs-cour") ? $("qs-cour").value : "";
  const note = $("qs-note") ? $("qs-note").value.trim() : "";
  const banner = $("qs-banner");
  const log = $("qs-log");

  try {
    const r = await api("/api/quick-scan", {
      method: "POST",
      body: {
        tracking_no: code,
        durum: newSt,
        mevcut_il: newIl,
        mevcut_sube: newSb,
        arac_plaka: plate,
        kurye_adi: courier,
        aciklama: note || "Hızlı Okut-Geç İstasyonu ile seri tarama yapıldı.",
      },
    });
    const sh = r.shipment;
    const oldSt = r.old_status || "-";
    S.qsState.ok += 1;
    S.qsState.kg += Number(sh.agirlik) || 0;
    S.qsState.desi += Number(sh.desi) || 0;
    _updateQsStats();
    S.prefetch.delete("A:" + code);
    playScanBeep(true);
    if (banner) {
      banner.style.color = "var(--success)";
      banner.textContent = `✔  ${code} başarıyla güncellendi: ${oldSt} → ${sh.durum} (${sh.mevcut_sube})`;
    }
    if (log) {
      log.insertAdjacentHTML(
        "afterbegin",
        `<tr class="row-delivered">
          <td>${esc(nowT)}</td>
          <td><b>${esc(code)}</b></td>
          <td><b>✔ Güncellendi</b></td>
          <td>${esc(oldSt)}</td>
          <td>${esc(sh.durum)}</td>
          <td>${esc(sh.mevcut_il)} / ${esc(sh.mevcut_sube)}</td>
          <td>${esc(sh.arac_plaka || "-")}</td>
          <td>${fmtNum(sh.agirlik)} kg / ${fmtNum(sh.desi)} desi</td>
        </tr>`
      );
    }
    refreshNotifCount();
  } catch (e) {
    S.qsState.err += 1;
    _updateQsStats();
    playScanBeep(false);
    const msg = e.message || "İşlem başarısız";
    const notFound = msg.toLowerCase().includes("bulunamad");
    if (banner) {
      banner.style.color = "var(--danger)";
      banner.textContent = notFound ? `❌  '${code}' takip numaralı gönderi bulunamadı!` : `⚠️  ${code} engellendi: ${msg}`;
    }
    if (log) {
      log.insertAdjacentHTML(
        "afterbegin",
        `<tr class="row-delayed">
          <td>${esc(nowT)}</td>
          <td><b>${esc(code)}</b></td>
          <td><b>${notFound ? "❌ Bulunamadı" : "⚠ Engellendi"}</b></td>
          <td>-</td>
          <td>${notFound ? "-" : esc(newSt)}</td>
          <td>${notFound ? "-" : esc(newIl + " / " + newSb)}</td>
          <td>${notFound ? "-" : esc(plate || "-")}</td>
          <td>${esc(msg)}</td>
        </tr>`
      );
    }
  }
  if (inp) inp.focus();
}

function stopCameraQr() {
  if (S._qrTimer) {
    clearInterval(S._qrTimer);
    S._qrTimer = null;
  }
  if (S._qrStream) {
    S._qrStream.getTracks().forEach((t) => t.stop());
    S._qrStream = null;
  }
}

async function openCameraQrModal() {
  stopCameraQr();
  openModal(
    "📷 Kamera Barkod / QR Okuyucu",
    `<div id="qr-cam-box" class="card" style="padding:10px;text-align:center">
       <video id="qr-video" autoplay playsinline muted style="width:100%;max-height:290px;border-radius:10px;background:#000;display:none"></video>
       <div id="qr-cam-status" class="muted sm" style="padding:18px 8px">📷 Kamera başlatılıyor...</div>
     </div>
     <div class="row gap mt10">
       <input id="qr-manual" type="text" placeholder="Veya barkod/QR metnini buraya yapıştırın..." onkeydown="if(event.key==='Enter'){const v=this.value.trim();stopCameraQr();closeModal();if(v)qsScan(v);}" />
       <button class="btn btn-success" onclick="const v=$('qr-manual').value.trim();stopCameraQr();closeModal();if(v)qsScan(v);">Okut</button>
     </div>`
  );
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
    $("qr-cam-status").innerHTML = "⚠️ Bu tarayıcıda kamera erişimi desteklenmiyor veya HTTPS gerekiyor. Aşağıdan manuel takip numarası girebilirsiniz.";
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
    S._qrStream = stream;
    const vid = $("qr-video");
    if (!vid) {
      stopCameraQr();
      return;
    }
    vid.srcObject = stream;
    vid.style.display = "block";
    if ("BarcodeDetector" in window) {
      const detector = new window.BarcodeDetector({ formats: ["qr_code", "code_128", "code_39", "ean_13"] });
      $("qr-cam-status").textContent = "✔ Kamera hazır — Kargo etiketi üzerindeki QR veya barkodu kameraya tutun.";
      S._qrTimer = setInterval(async () => {
        if (!vid.isConnected || vid.readyState < 2) return;
        try {
          const codes = await detector.detect(vid);
          if (codes && codes.length) {
            const raw = String(codes[0].rawValue || "");
            const m = raw.match(/(?:KRG|ANL)-[A-Z0-9-]+/i);
            const found = (m ? m[0] : raw.split("|")[0]).trim().toUpperCase();
            if (found) {
              stopCameraQr();
              closeModal();
              qsScan(found);
            }
          }
        } catch (_e) {}
      }, 320);
    } else {
      $("qr-cam-status").textContent = "📷 Kamera açıldı; bu tarayıcı yerel BarcodeDetector desteklemediği için barkodu okuyucuyla veya alttaki kutudan girebilirsiniz.";
    }
  } catch (_err) {
    if ($("qr-cam-status")) {
      $("qr-cam-status").innerHTML = "⚠️ Kamera bulunamadı veya erişim izni verilmedi. Fiziksel barkod okuyucuyla doğrudan okutabilir ya da aşağıya takip no yazabilirsiniz.";
    }
  }
}

// --- 7.7 KURYE PANELİ ---
PAGES.courier_panel = async (root) => {
  root.innerHTML = `
    ${pageBanner("🛵 DİJİTAL İMZA, 4 HANELİ PIN & AKILLI DAĞITIM", "Kurye Teslimat & Zimmet Paneli", "Soğuk zincir, ekspres ve ilçe yakınlığına göre akıllı dağıtım sırası oluşturun; alıcı imzası ve PIN ile teslimatı doğrulayın.", "illus_courier.png", `<button class="btn btn-sm btn-teal" onclick="S.cpSmart=!S.cpSmart;loadCourier()">🧠 Akıllı Dağıtım Sırası</button>`, "var(--success)")}
    <div class="card mb12"><div class="row-between"><h3>🛵 Zimmetli Kargolarım</h3>
      <div class="row gap wrap"><label class="inline-chk"><input id="cp-all" type="checkbox" onchange="loadCourier()"/> Teslim edilenleri de göster</label>
      <button id="cp-smart" class="btn btn-sm btn-teal" onclick="S.cpSmart=!S.cpSmart;loadCourier()">🧠 Akıllı Dağıtım Sırası</button></div></div>
      <div id="cp-info" class="sm mt6" style="color:var(--teal)"></div></div>
    <div class="grid-2"><div id="cp-list"></div><div id="cp-detail" class="card"><div class="muted">Detay ve teslimat onayı için listeden bir kargo seçiniz.</div></div></div>`;
  await loadCourier();
};
async function loadCourier() {
  const d = await api(`/api/courier/shipments?only_active=${!$("cp-all").checked}&smart=${!!S.cpSmart}`);
  S.cpRows = d.items;
  $("cp-info").textContent = d.smart ? `🧠 Akıllı sıra aktif: soğuk zincir, ekspres, gecikme riski ve ilçe yakınlığına göre ${d.items.length} durak sıralandı.` : "";
  $("cp-list").innerHTML =
    d.items
      .map(
        (s) => `<div class="card mb6" style="padding:11px;cursor:pointer;${s.is_delayed ? "border-color:var(--danger)" : ""}" onclick="cpSelect(${s.id})">
        <div class="row-between"><b>${s.sira_no ? "#" + s.sira_no + " • " : ""}${esc(s.takip_no)}</b>${statusBadge(s)}</div>
        <div class="sm">${esc(s.alici_ad)} • ${esc(s.alici_tel)}</div><div class="sm muted">${esc(s.alici_il)} / ${esc(s.alici_ilce)} — ${esc(s.alici_adres)}</div>
        <div class="sm muted">${esc(s.odeme_turu)} • ${esc(s.ucret_tr)} ${s.oncelik_gerekcesi ? "• " + esc(s.oncelik_gerekcesi) : ""}</div></div>`
      )
      .join("") || `<div class="card muted">Üzerinizde zimmetli kargo bulunmuyor.</div>`;
}
function cpSelect(id) {
  const s = S.cpRows.find((x) => x.id === id);
  if (!s) return;
  const done = s.durum === "Teslim Edildi";
  $("cp-detail").innerHTML = `
    <div class="row-between"><h3>${esc(s.takip_no)}</h3>${statusBadge(s)}</div>
    <div class="sm muted mt6">Alıcı: <b>${esc(s.alici_ad)}</b> (${esc(s.alici_tel)}) • ${esc(s.alici_adres)}</div>
    <div class="row gap wrap mt10"><button class="btn btn-sm btn-primary" onclick="openTrackingFor('${esc(s.takip_no)}')">🧭 Rota</button><button class="btn btn-sm btn-amber" onclick="downloadFile('/api/shipments/${s.id}/label.pdf')">🖨️ Etiket</button>${done ? `<button class="btn btn-sm btn-teal" onclick="downloadFile('/api/shipments/${s.id}/receipt.pdf')">📄 İmzalı Tutanak</button>` : ""}</div>
    ${done ? '<div class="muted mt10">✔ Bu kargo teslim edilmiştir.</div>' : `
    <h4 class="mt14">✅ Teslim Edildi (4 Haneli PIN + Dijital İmza)</h4>
    <div class="form-grid-3"><div><label>Teslim Alan *</label><input id="cp-rn" value="${esc(s.alici_ad)}"/></div><div><label>Teslim Kodu (PIN) *</label><input id="cp-pin" maxlength="4" inputmode="numeric" placeholder="4 hane"/></div>
    <div><label>COD Tahsilat</label><select id="cp-cod">${opts(["Nakit", "Kart"])}</select></div></div>
    <label>Alıcı İmzası (parmak / fare ile)</label><canvas id="cp-sig" class="sig-canvas" width="420" height="140"></canvas>
    <div class="row gap mt6"><button class="btn btn-sm btn-ghost" onclick="sigClear()">Temizle</button></div>
    <label>Not</label><input id="cp-note"/>
    <button class="btn btn-success btn-full mt10" onclick="cpComplete(${s.id},true)">✅ İmzalı Teslim Edildi Kaydet</button>
    <h4 class="mt14">❌ Teslim Edilemedi</h4>
    <div class="form-grid-2"><div><label>Gerekçe *</label><select id="cp-fr">${opts(S.meta.fail_reasons)}</select></div><div><label>Açıklama</label><input id="cp-fn"/></div></div>
    <button class="btn btn-danger btn-full mt10" onclick="cpComplete(${s.id},false)">❌ Teslim Edilemedi Kaydet</button>
    <div id="cp-err" class="err-msg"></div>`}`;
  if (!done) initSignature($("cp-sig"));
}
function initSignature(cv) {
  const ctx = cv.getContext("2d");
  ctx.lineWidth = 2.6;
  ctx.lineCap = "round";
  ctx.strokeStyle = "#1C1917";
  cv._dirty = false;
  let drawing = false;
  const pos = (e) => {
    const r = cv.getBoundingClientRect();
    const p = e.touches ? e.touches[0] : e;
    return [((p.clientX - r.left) / r.width) * cv.width, ((p.clientY - r.top) / r.height) * cv.height];
  };
  const start = (e) => {
    drawing = true;
    const [x, y] = pos(e);
    ctx.beginPath();
    ctx.moveTo(x, y);
    e.preventDefault();
  };
  const move = (e) => {
    if (!drawing) return;
    const [x, y] = pos(e);
    ctx.lineTo(x, y);
    ctx.stroke();
    cv._dirty = true;
    e.preventDefault();
  };
  const end = () => (drawing = false);
  cv.addEventListener("mousedown", start);
  cv.addEventListener("mousemove", move);
  window.addEventListener("mouseup", end);
  cv.addEventListener("touchstart", start, { passive: false });
  cv.addEventListener("touchmove", move, { passive: false });
  cv.addEventListener("touchend", end);
}
function sigClear() {
  const cv = $("cp-sig");
  cv.getContext("2d").clearRect(0, 0, cv.width, cv.height);
  cv._dirty = false;
}
async function cpComplete(id, delivered) {
  $("cp-err").textContent = "";
  const cv = $("cp-sig");
  let sig = "";
  if (delivered && cv && cv._dirty) {
    const tmp = document.createElement("canvas");
    tmp.width = cv.width;
    tmp.height = cv.height;
    const t = tmp.getContext("2d");
    t.fillStyle = "#fff";
    t.fillRect(0, 0, tmp.width, tmp.height);
    t.drawImage(cv, 0, 0);
    sig = tmp.toDataURL("image/png");
  }
  try {
    await api(`/api/courier/${id}/complete`, {
      method: "POST",
      body: delivered
        ? { delivered: true, receiver_name: $("cp-rn").value, delivery_code: $("cp-pin").value, cod_method: $("cp-cod").value, note: $("cp-note").value, signature_data_url: sig }
        : { delivered: false, fail_reason: $("cp-fr").value, note: $("cp-fn").value },
    });
    toast(delivered ? "✔ Teslimat PIN ile doğrulandı ve imza kaydedildi." : "Kargo 'Teslim Edilemedi' olarak kaydedildi.", 3800);
    await loadCourier();
    $("cp-detail").innerHTML = `<div class="muted">İşlem tamamlandı. Yeni bir kargo seçiniz.</div>`;
  } catch (e) {
    $("cp-err").textContent = "⚠ " + e.message;
  }
}

// --- 7.8 SEFER & MANİFESTO ---
PAGES.voyages = async (root) => {
  const d = await api("/api/voyages");
  if (!root.isConnected) return;
  root.innerHTML = `
    ${pageBanner("📋 TOPLU ARAÇ YÜKLEME & PDF SEFER MANİFESTOSU", "Sefer ve Manifesto Yönetimi", "Aynı güzergâha giden paketleri tek sefer altında birleştirin, tek tıkla araçtaki tüm kargoları güncelleyin ve resmi şoför manifestosu alın.", "illus_voyage.png", `<button class="btn btn-sm btn-primary" onclick="openVoyageCreate()">➕ Yeni Sefer Oluştur</button>`)}
    <div class="kpi-grid">${kpi("Toplam Sefer", d.items.length, "Planlı & yoldaki seferler", "#EA580C", "icon_transit.png")}${kpi("Yüklenebilir Kargo", d.available.length, "Sefere eklenmeyi bekleyen", "var(--teal)", "icon_total.png")}${kpi("Seferdeki Paket", d.items.reduce((a, v) => a + v.kargo_sayisi, 0), "Manifestoya bağlı toplam", "var(--amber)", "icon_delivery.png")}</div>
    <div class="row-between mb12"><b class="muted">${d.items.length} sefer • ${d.available.length} sefere eklenebilir aktif kargo</b><button class="btn btn-primary" onclick="openVoyageCreate()">➕ Yeni Sefer Oluştur</button></div>
    <div class="tbl-wrap"><table><thead><tr><th>Sefer No</th><th>Araç / Şoför</th><th>Hat</th><th>Durum</th><th>Paket</th><th>Yük</th><th>COD</th><th>Kalkış</th><th>İşlem</th></tr></thead><tbody>
    ${d.items.map((v) => `<tr><td><b>${esc(v.sefer_no)}</b></td><td>${esc(v.arac_plaka)}<div class="sm muted">${esc(v.surucu_kurye || "-")}</div></td><td>${esc(v.cikis_il)} → ${esc(v.hedef_il)}</td><td><span class="badge">${esc(v.durum)}</span></td><td>${v.kargo_sayisi}</td><td>${fmtNum(v.toplam_kg)} kg / ${fmtNum(v.toplam_desi)} ds</td><td>${fmtTL(v.toplam_cod)}</td><td>${esc(v.kalkis_tr)}</td>
      <td><div class="row gap"><button class="btn btn-sm btn-teal" onclick="openVoyageStatus(${v.id},'${esc(v.sefer_no)}','${esc(v.hedef_il)}','${esc(v.hedef_sube)}')">🔄 Toplu Durum</button><button class="btn btn-sm btn-amber" onclick="downloadFile('/api/voyages/${v.id}/manifest.pdf')">📄 Manifesto</button>${isAdmin() ? `<button class="btn btn-sm btn-danger" onclick="delVoyage(${v.id})">🗑️</button>` : ""}</div></td></tr>`).join("") || '<tr><td colspan="9" class="muted">Sefer yok.</td></tr>'}
    </tbody></table></div>`;
  S.voyAvail = d.available;
};
async function openVoyageCreate() {
  const [fl, br] = await Promise.all([api("/api/fleet"), api("/api/branches")]);
  const bn = br.items.map((b) => b.sube_adi);
  openModal(
    "📋 Yeni Sefer & Manifesto",
    `<div class="form-grid-2">
      <div><label>Araç *</label><select id="vc-pl">${fl.vehicles.filter((v) => v.durum !== "Bakımda").map((v) => `<option value="${esc(v.plaka)}">${esc(v.plaka)} • ${esc(v.arac_tipi)} (${fmtNum(v.max_agirlik_kg, 0)} kg)</option>`).join("")}</select></div>
      <div><label>Şoför / Kurye</label><select id="vc-dr"><option value=""></option>${opts(fl.couriers.map((c) => c.ad_soyad))}</select></div>
      <div><label>Çıkış İli</label><select id="vc-ci">${opts(S.meta.cities_sorted, "İstanbul")}</select></div>
      <div><label>Çıkış Şube</label><select id="vc-cs">${opts(bn)}</select></div>
      <div><label>Hedef İl</label><select id="vc-hi">${opts(S.meta.cities_sorted, "Ankara")}</select></div>
      <div><label>Hedef Şube / Aktarma</label><select id="vc-hs">${opts(bn)}</select></div>
    </div>
    <label>Kalkış</label><input id="vc-dt" type="datetime-local" value="${nowLocalInput()}"/>
    <label>Sefere Yüklenecek Kargolar *</label>
    <div style="max-height:220px;overflow:auto;border:1px solid var(--border);border-radius:10px;padding:8px">${(S.voyAvail || []).map((s) => `<label class="inline-chk" style="display:flex;margin:4px 0"><input type="checkbox" class="vc-k" value="${s.id}"/> ${esc(s.takip_no)} • ${esc(s.gonderici_il)} → ${esc(s.alici_il)} • ${fmtNum(s.agirlik)} kg</label>`).join("")}</div>
    <div id="vc-err" class="err-msg"></div>
    <button class="btn btn-primary btn-full mt10" onclick="saveVoyage()">📋 Seferi Oluştur (Kapasite Kontrollü)</button>`
  );
}
async function saveVoyage() {
  try {
    const ids = [...document.querySelectorAll(".vc-k:checked")].map((c) => +c.value);
    const r = await api("/api/voyages", {
      method: "POST",
      body: { arac_plaka: $("vc-pl").value, surucu_kurye: $("vc-dr").value, cikis_il: $("vc-ci").value, cikis_sube: $("vc-cs").value, hedef_il: $("vc-hi").value, hedef_sube: $("vc-hs").value, kalkis_zamani: inputToIso($("vc-dt").value), kargo_ids: ids },
    });
    closeModal();
    toast(`✔ ${r.sefer_no} seferi oluşturuldu.`);
    goPage("voyages");
  } catch (e) {
    $("vc-err").textContent = "⚠ " + e.message;
  }
}
async function openVoyageStatus(id, no, hil, hsb) {
  const br = await api("/api/branches");
  openModal(
    `🔄 Toplu Sefer Güncelle — ${no}`,
    `<div class="form-grid-2"><div><label>Sefer Durumu</label><select id="vs-st">${opts(S.meta.voyage_statuses, "Yola Çıktı")}</select></div>
     <div><label>Konum İli</label><select id="vs-il">${opts(S.meta.cities_sorted, hil)}</select></div></div>
     <label>Şube / Aktarma</label><select id="vs-sb">${opts(br.items.map((b) => b.sube_adi), hsb)}</select>
     <label>Not</label><input id="vs-not"/>
     <div id="vs-err" class="err-msg"></div>
     <button class="btn btn-teal btn-full mt10" onclick="saveVoyageStatus(${id})">Araçtaki TÜM kargoları güncelle</button>`
  );
}
async function saveVoyageStatus(id) {
  try {
    const r = await api(`/api/voyages/${id}/status`, { method: "POST", body: { durum: $("vs-st").value, current_city: $("vs-il").value, current_branch: $("vs-sb").value, note: $("vs-not").value } });
    closeModal();
    toast(`✔ ${r.updated_count} kargo toplu güncellendi.`);
    goPage("voyages");
  } catch (e) {
    $("vs-err").textContent = "⚠ " + e.message;
  }
}
async function delVoyage(id) {
  if (!confirm("Sefer silinsin mi?")) return;
  try {
    await api(`/api/voyages/${id}`, { method: "DELETE" });
    goPage("voyages");
  } catch (e) {
    toast("⚠ " + e.message);
  }
}

// --- 7.9 KURUMSAL CARİ ---
PAGES.corporate = async (root) => {
  const d = await api("/api/corporate");
  if (!root.isConnected) return;
  S.corpList = d.items;
  const totBal = d.items.reduce((a, c) => a + c.bakiye, 0);
  const totMo = d.items.reduce((a, c) => a + c.aylik_gonderi_sayisi, 0);
  root.innerHTML = `
    ${pageBanner("🏛️ E-TİCARET İNDİRİMLİ TARİFE & CARİ HESAP", "Kurumsal Müşteri Carisi", "Anlaşmalı şirketlerin özel indirim oranlarını, aylık gönderi hacmini, tahsilatlarını ve resmi PDF hesap ekstrelerini yönetin.", "illus_corporate.png", `<button class="btn btn-sm btn-primary" onclick="openCorpForm()">➕ Yeni Kurumsal Müşteri</button>`, "var(--amber)")}
    <div class="kpi-grid">${kpi("Kurumsal Müşteri", d.items.length, "Anlaşmalı aktif firmalar", "#EA580C", "icon_total.png")}${kpi("Bu Ay Gönderi", totMo, "Kurumsal sözleşmeli paket", "var(--teal)", "icon_delivery.png")}${kpi("Toplam Net Bakiye", fmtTL(totBal), "Tahsil edilecek cari alacak", totBal > 0 ? "var(--danger)" : "var(--success)", "icon_revenue.png")}</div>
    <div class="row-between mb12"><b class="muted">${d.items.length} kurumsal müşteri • Toplam bakiye ${fmtTL(totBal)}</b><button class="btn btn-primary" onclick="openCorpForm()">➕ Yeni Kurumsal Müşteri</button></div>
    <div class="tbl-wrap"><table><thead><tr><th>Firma</th><th>Yetkili</th><th>İndirim</th><th>Bu Ay</th><th>Toplam Gönderi</th><th>Borç</th><th>Tahsilat</th><th>Bakiye</th><th>İşlem</th></tr></thead><tbody>
    ${d.items.map((c) => `<tr><td><b>${esc(c.firma_adi)}</b><div class="sm muted">${esc(c.il)} • VKN ${esc(c.vergi_no || "-")}</div></td><td>${esc(c.yetkili_ad)}<div class="sm muted">${esc(c.telefon)}</div></td><td>%${fmtNum(c.indirim_orani)}</td><td>${c.aylik_gonderi_sayisi} (${fmtTL(c.aylik_gonderi_tutari)})</td><td>${c.toplam_gonderi}</td><td>${fmtTL(c.toplam_borc)}</td><td>${fmtTL(c.toplam_tahsilat)}</td><td><b style="color:${c.bakiye > 0 ? "var(--danger)" : "var(--success)"}">${fmtTL(c.bakiye)}</b></td>
      <td><div class="row gap"><button class="btn btn-sm btn-success" onclick="openCorpPay(${c.id})">💰</button><button class="btn btn-sm btn-ghost" onclick="openCorpLedger(${c.id})">📒</button><button class="btn btn-sm btn-amber" onclick="downloadFile('/api/corporate/${c.id}/statement.pdf')">📄</button><button class="btn btn-sm btn-ghost" onclick="openCorpForm(${c.id})">✏️</button>${isAdmin() ? `<button class="btn btn-sm btn-danger" onclick="delCorp(${c.id})">🗑️</button>` : ""}</div></td></tr>`).join("") || '<tr><td colspan="9" class="muted">Kayıt yok.</td></tr>'}
    </tbody></table></div>`;
};
function openCorpForm(id) {
  const c = (S.corpList || []).find((x) => x.id === id) || {};
  openModal(
    id ? "✏️ Kurumsal Müşteri Düzenle" : "➕ Yeni Kurumsal Müşteri",
    `<div class="form-grid-2">
      <div><label>Firma Adı *</label><input id="cf-fa" value="${esc(c.firma_adi || "")}"/></div><div><label>Vergi No</label><input id="cf-vn" value="${esc(c.vergi_no || "")}"/></div>
      <div><label>Yetkili *</label><input id="cf-ya" value="${esc(c.yetkili_ad || "")}"/></div><div><label>Telefon *</label><input id="cf-tel" value="${esc(c.telefon || "")}"/></div>
      <div><label>E-posta</label><input id="cf-ep" value="${esc(c.eposta || "")}"/></div><div><label>İl *</label><select id="cf-il">${opts(S.meta.cities_sorted, c.il || "İstanbul")}</select></div>
      <div><label>İndirim % (0-60)</label><input id="cf-ind" type="number" value="${esc(c.indirim_orani ?? 10)}"/></div><div><label>Kredi Limiti ₺</label><input id="cf-kl" type="number" value="${esc(c.kredi_limiti ?? 50000)}"/></div>
    </div>
    <label>Adres *</label><input id="cf-adr" value="${esc(c.adres || "")}"/>
    <div id="cf-err" class="err-msg"></div>
    <button class="btn btn-primary btn-full mt10" onclick="saveCorp(${id || "null"})">💾 Kaydet</button>`
  );
}
async function saveCorp(id) {
  try {
    await api("/api/corporate", {
      method: "POST",
      body: { id, firma_adi: $("cf-fa").value, vergi_no: $("cf-vn").value, yetkili_ad: $("cf-ya").value, telefon: $("cf-tel").value, eposta: $("cf-ep").value, il: $("cf-il").value, adres: $("cf-adr").value, indirim_orani: +$("cf-ind").value, kredi_limiti: +$("cf-kl").value },
    });
    closeModal();
    goPage("corporate");
  } catch (e) {
    $("cf-err").textContent = "⚠ " + e.message;
  }
}
function openCorpPay(id) {
  openModal(
    "💰 Tahsilat Girişi",
    `<div class="form-grid-2"><div><label>Tutar ₺ *</label><input id="cp-t" type="number"/></div><div><label>Yöntem</label><select id="cp-y">${opts(S.meta.corp_payment_methods)}</select></div></div>
     <label>Açıklama</label><input id="cp-a"/><div id="cpy-err" class="err-msg"></div>
     <button class="btn btn-success btn-full mt10" onclick="saveCorpPay(${id})">Tahsilatı Kaydet</button>`
  );
}
async function saveCorpPay(id) {
  try {
    await api(`/api/corporate/${id}/payment`, { method: "POST", body: { tutar: +$("cp-t").value, odeme_yontemi: $("cp-y").value, aciklama: $("cp-a").value } });
    closeModal();
    toast("✔ Tahsilat kaydedildi.");
    goPage("corporate");
  } catch (e) {
    $("cpy-err").textContent = "⚠ " + e.message;
  }
}
async function openCorpLedger(id) {
  const d = await api(`/api/corporate/${id}/ledger`);
  openModal(
    "📒 Cari Hesap Hareketleri",
    `<div class="tbl-wrap"><table><thead><tr><th>Tarih</th><th>İşlem</th><th>Takip</th><th>Tutar</th><th>Açıklama</th></tr></thead><tbody>${d.items.map((m) => `<tr><td>${esc(m.zaman_tr)}</td><td>${esc(m.islem_turu)}</td><td>${esc(m.takip_no || "-")}</td><td style="color:${m.islem_turu === "Tahsilat" ? "var(--success)" : "var(--text)"}">${m.islem_turu === "Tahsilat" ? "-" : "+"}${fmtTL(m.tutar)}</td><td class="sm">${esc(m.aciklama)}</td></tr>`).join("")}</tbody></table></div>`
  );
}
async function delCorp(id) {
  if (!confirm("Kurumsal müşteri çöp kutusuna taşınsın mı?")) return;
  try {
    await api(`/api/corporate/${id}`, { method: "DELETE" });
    goPage("corporate");
  } catch (e) {
    toast("⚠ " + e.message);
  }
}

// --- 7.10 KAPIDA ÖDEME (COD) ---
PAGES.cod = async (root) => {
  const d = await api("/api/cod");
  if (!root.isConnected) return;
  const s = d.summary;
  root.innerHTML = `
    ${pageBanner("💵 NAKİT / KART TAHSİLAT & FİNANSAL MUTABAKAT", "Kapıda Ödeme (COD) Mutabakatı", "Kuryenin alıcıdan tahsil ettiği ürün bedellerini Kuryede → Şubede → Göndericiye Aktarıldı aşamalarıyla sıfır açıkla takip edin.", "illus_cod.png", "", "var(--teal)")}
    <div class="kpi-grid">${kpi("Bekliyor", fmtTL(s.tutarlar["Bekliyor"]), s.sayilar["Bekliyor"] + " kayıt", "var(--muted)", "icon_total.png")}${kpi("Kuryede", fmtTL(s.tutarlar["Kuryede"]), s.sayilar["Kuryede"] + " kayıt", "var(--amber)", "icon_delivery.png")}${kpi("Şubede", fmtTL(s.tutarlar["Şubede"]), s.sayilar["Şubede"] + " kayıt", "var(--teal)", "icon_transit.png")}${kpi("Göndericiye Aktarıldı", fmtTL(s.tutarlar["Göndericiye Aktarıldı"]), s.sayilar["Göndericiye Aktarıldı"] + " kayıt", "var(--success)", "icon_delivered.png")}${kpi("Finansal Açık", fmtTL(s.finansal_acik), `Nakit ${fmtTL(s.nakit_toplam)} • Kart ${fmtTL(s.kart_toplam)}`, "var(--danger)", "icon_revenue.png")}</div>
    <div class="tbl-wrap"><table><thead><tr><th>Takip No</th><th>Gönderici → Alıcı</th><th>Kurye / Şube</th><th>Ürün Bedeli</th><th>Yöntem</th><th>Aşama</th><th>İşlem</th></tr></thead><tbody>
    ${d.items.map((r) => `<tr><td><b>${esc(r.takip_no)}</b><div class="sm muted">${esc(r.kargo_durumu)}</div></td><td>${esc(r.gonderici_ad)} → ${esc(r.alici_ad)}</td><td>${esc(r.kurye_adi || "-")}<div class="sm muted">${esc(r.sube_adi || "")}</div></td><td><b>${fmtTL(r.urun_bedeli)}</b></td><td>${esc(r.tahsil_yontemi)}</td><td><span class="badge" style="background:${r.durum === "Göndericiye Aktarıldı" ? "var(--success)" : r.durum === "Bekliyor" ? "#6B6259" : "var(--amber)"}">${esc(r.durum)}</span></td>
      <td><button class="btn btn-sm btn-teal" onclick="openCodUpdate(${r.id},'${esc(r.durum)}','${esc(r.tahsil_yontemi)}')">🔄 Aşama</button></td></tr>`).join("") || '<tr><td colspan="7" class="muted">Kayıt yok.</td></tr>'}
    </tbody></table></div>`;
};
function openCodUpdate(id, stage, method) {
  openModal(
    "💵 COD Mutabakat Aşaması",
    `<div class="form-grid-2"><div><label>Yeni Aşama</label><select id="cu-st">${opts(S.meta.cod_stages, stage)}</select></div><div><label>Yöntem</label><select id="cu-m">${opts(["Nakit", "Kart"], method)}</select></div></div>
     <label>Referans Notu</label><input id="cu-n"/><div id="cu-err" class="err-msg"></div>
     <button class="btn btn-teal btn-full mt10" onclick="saveCod(${id})">Kaydet</button>`
  );
}
async function saveCod(id) {
  try {
    await api(`/api/cod/${id}`, { method: "PUT", body: { new_stage: $("cu-st").value, method: $("cu-m").value, ref_note: $("cu-n").value } });
    closeModal();
    goPage("cod");
  } catch (e) {
    $("cu-err").textContent = "⚠ " + e.message;
  }
}

// --- 7.11 HASAR, İADE & TAZMİNAT ---
PAGES.claims = async (root) => {
  const d = await api("/api/claims");
  if (!root.isConnected) return;
  root.innerHTML = `
    ${pageBanner("🛡️ 2. DAĞITIM, TEK TIKLA İADE & TAZMİNAT", "Hasar, İade ve Tazminat Yönetimi", "Teslim edilemeyen paketler için 2. dağıtım planlayın, tek tıkla göndericiye iade kargosu oluşturun ve hasar taleplerini sonuçlandırın.", "illus_claims.png", `<button class="btn btn-sm btn-primary" onclick="openClaimCreate()">➕ Yeni Tazminat Talebi</button>`, "var(--danger)")}
    <div class="kpi-grid">${kpi("Teslim Edilemeyen", d.undelivered.length, "2. dağıtım veya iade bekleyen", "var(--danger)", "icon_delayed.png")}${kpi("Toplam Tazminat Talebi", d.claims.length, "İncelenen & sonuçlanan", "var(--amber)", "icon_total.png")}${kpi("Onaylanan Tazminat", fmtTL(d.claims.reduce((a, c) => a + (Number(c.onaylanan_tutar) || 0), 0)), "Toplam onaylı tazminat", "var(--teal)", "icon_revenue.png")}</div>
    <div class="card mb12"><h3 class="mb12">📭 Teslim Edilemeyen Kargolar (${d.undelivered.length})</h3>
      <div class="tbl-wrap"><table><thead><tr><th>Takip</th><th>Alıcı</th><th>Gerekçe</th><th>İade</th><th>İşlem</th></tr></thead><tbody>
      ${d.undelivered.map((u) => `<tr><td><b>${esc(u.takip_no)}</b></td><td>${esc(u.alici_ad)} • ${esc(u.alici_il)}</td><td>${esc(u.teslim_edilememe_nedeni || "-")}</td><td>${esc(u.iade_takip_no || "-")}</td><td><div class="row gap"><button class="btn btn-sm btn-teal" onclick="secondDelivery(${u.id})">🔁 2. Dağıtım</button>${u.iade_takip_no ? "" : `<button class="btn btn-sm btn-amber" onclick="createReturn(${u.id})">↩️ İade Kargosu</button>`}</div></td></tr>`).join("") || '<tr><td colspan="5" class="muted">Teslim edilemeyen kargo yok.</td></tr>'}
      </tbody></table></div></div>
    <div class="card"><div class="row-between mb12"><h3>🛡️ Hasar / Kayıp Tazminat Talepleri</h3><button class="btn btn-primary btn-sm" onclick="openClaimCreate()">➕ Yeni Talep</button></div>
      <div class="tbl-wrap"><table><thead><tr><th>Talep No</th><th>Takip</th><th>Tür</th><th>Talep</th><th>Onaylanan</th><th>Durum</th><th>Açıklama</th><th>İşlem</th></tr></thead><tbody>
      ${d.claims.map((c) => `<tr><td><b>${esc(c.talep_no)}</b></td><td>${esc(c.takip_no)}</td><td>${esc(c.talep_turu)}</td><td>${fmtTL(c.talep_tutari)}</td><td>${fmtTL(c.onaylanan_tutar)}</td><td><span class="badge" style="background:${c.durum === "Onaylandı" ? "var(--success)" : c.durum === "Reddedildi" ? "var(--danger)" : "var(--amber)"}">${esc(c.durum)}</span></td><td class="sm">${esc(c.aciklama)}</td><td><button class="btn btn-sm btn-ghost" onclick="openClaimUpdate(${c.id},'${esc(c.durum)}',${Number(c.talep_tutari) || 0})">⚖️ Karar</button></td></tr>`).join("") || '<tr><td colspan="8" class="muted">Talep yok.</td></tr>'}
      </tbody></table></div></div>`;
};
async function secondDelivery(id) {
  try {
    await api(`/api/claims/second-delivery/${id}`, { method: "POST", body: {} });
    toast("✔ 2. dağıtım planlandı (18 saat içinde).");
    goPage("claims");
  } catch (e) {
    toast("⚠ " + e.message, 4000);
  }
}
async function createReturn(id) {
  if (!confirm("Göndericiye iade kargosu oluşturulsun mu?")) return;
  try {
    const r = await api(`/api/claims/return/${id}`, { method: "POST", body: {} });
    toast(`✔ İade kargosu: ${r.return_tracking_no}`, 4000);
    goPage("claims");
  } catch (e) {
    toast("⚠ " + e.message, 4000);
  }
}
async function openClaimCreate() {
  const l = await api("/api/shipments");
  openModal(
    "➕ Yeni Hasar / Tazminat Talebi",
    `<label>Kargo *</label><select id="cc-k">${l.items.map((s) => `<option value="${s.id}">${esc(s.takip_no)} • ${esc(s.gonderici_il)} → ${esc(s.alici_il)}</option>`).join("")}</select>
     <div class="form-grid-2"><div><label>Tür</label><select id="cc-t">${opts(S.meta.claim_types)}</select></div><div><label>Talep Tutarı ₺</label><input id="cc-a" type="number" value="0"/></div></div>
     <label>Açıklama *</label><textarea id="cc-d" rows="3"></textarea><div id="cc-err" class="err-msg"></div>
     <button class="btn btn-primary btn-full mt10" onclick="saveClaim()">Talep Oluştur</button>`
  );
}
async function saveClaim() {
  try {
    await api("/api/claims", { method: "POST", body: { kargo_id: +$("cc-k").value, talep_turu: $("cc-t").value, talep_tutari: +$("cc-a").value, aciklama: $("cc-d").value } });
    closeModal();
    goPage("claims");
  } catch (e) {
    $("cc-err").textContent = "⚠ " + e.message;
  }
}
function openClaimUpdate(id, st, amt) {
  openModal(
    "⚖️ Tazminat Kararı",
    `<div class="form-grid-2"><div><label>Durum</label><select id="cu2-s">${opts(S.meta.claim_statuses, st)}</select></div><div><label>Onaylanan Tutar ₺</label><input id="cu2-a" type="number" value="${amt}"/></div></div>
     <label>Karar Notu</label><input id="cu2-n"/><div id="cu2-err" class="err-msg"></div>
     <button class="btn btn-primary btn-full mt10" onclick="saveClaimUpdate(${id})">Kaydet</button>`
  );
}
async function saveClaimUpdate(id) {
  try {
    await api(`/api/claims/${id}`, { method: "PUT", body: { new_status: $("cu2-s").value, approved_amount: +$("cu2-a").value, decision_note: $("cu2-n").value } });
    closeModal();
    goPage("claims");
  } catch (e) {
    $("cu2-err").textContent = "⚠ " + e.message;
  }
}

// --- 7.12 ANALİZ, SLA & KÂR ---
PAGES.analytics = async (root) => {
  const d = await api("/api/analytics/overview");
  if (!root.isConnected) return;
  S.an = d;
  const p = d.performance;
  root.innerHTML = `
    ${pageBanner("📈 YEREL AI GECİKME TAHMİNİ, SLA & KÂRLILIK", "Analiz, SLA Karnesi ve Net Kâr Merkezi", "Mesafe, aktarma sayısı ve geçmiş teslim sürelerine göre gecikme riski skorlaması, şube/kurye performans karnesi ve hat kârlılığı.", "illus_analytics.png", `<button class="btn btn-sm btn-amber" onclick="downloadFile('/api/reports/executive.pdf')">📄 Yönetici Özeti PDF</button>`)}
    <div class="row-between mb12"><div class="subtabs" style="margin:0">
      <button class="subtab active" onclick="anTab(this,'risk')">🎯 Gecikme Riski</button><button class="subtab" onclick="anTab(this,'sla')">🏆 SLA Karnesi</button>
      <button class="subtab" onclick="anTab(this,'fin')">💹 Net Kâr</button><button class="subtab" onclick="anTab(this,'kpi')">🕵️ KPI & Hareketsiz</button></div>
      <button class="btn btn-amber btn-sm" onclick="downloadFile('/api/reports/executive.pdf')">📄 Yönetici Özeti PDF</button></div>
    <div class="kpi-grid">${kpi("60 Gün Zamanında", "%" + fmtNum(p.on_time_rate), p.delivered_count + " teslim", "var(--success)", "icon_delivered.png")}${kpi("Ort. Teslim", fmtNum(p.avg_delivery_hours) + " saat", "Hat hızı " + fmtNum(p.avg_speed_kmh) + " km/s", "var(--teal)", "icon_transit.png")}${kpi("Yüksek Risk", p.risk_summary["Yüksek"], "Acil müdahale önerilen", "var(--danger)", "icon_delayed.png")}${kpi("Orta / Düşük", `${p.risk_summary["Orta"]} / ${p.risk_summary["Düşük"]}`, "Aktif takip edilen kargolar", "#EA580C", "icon_total.png")}</div>
    <div id="an-body"></div>`;
  anRender("risk");
};
function anTab(btn, k) {
  btn.parentElement.querySelectorAll(".subtab").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  anRender(k);
}
function anRender(k) {
  const d = S.an;
  const body = $("an-body");
  if (k === "risk") {
    const p = d.performance;
    body.innerHTML = `<div class="grid-2 mb12"><div class="card"><h3 class="mb12">📈 60 Günlük Trend (Zamanında / Gecikmeli)</h3>${p.trend_60d.map((b) => `<div class="bar-row"><span>${esc(b.label)}</span><div class="bar-track" style="display:flex"><div class="bar-fill" style="width:${(b.on_time / Math.max(1, b.on_time + b.late)) * 100}%;background:var(--success);border-radius:0"></div><div class="bar-fill" style="width:${(b.late / Math.max(1, b.on_time + b.late)) * 100}%;background:var(--danger);border-radius:0"></div></div><b>${b.on_time}/${b.late}</b></div>`).join("")}</div>
      <div class="card"><h3 class="mb12">🎯 Aktif Kargolar Risk Dağılımı</h3>${colChart([["Düşük Risk", p.risk_summary["Düşük"], "#16A34A"], ["Orta Risk", p.risk_summary["Orta"], "#EA580C"], ["Yüksek Risk", p.risk_summary["Yüksek"], "#E11D48"]])}</div></div>
      <div class="tbl-wrap"><table><thead><tr><th>Takip</th><th>Risk</th><th>Skor</th><th>Tahmini Gecikme</th><th>Güzergâh</th><th>Durum</th><th>Aktarma</th><th>Gerekçe</th></tr></thead><tbody>
      ${p.predictions.map((x) => `<tr class="${x.risk_seviyesi === "Yüksek" ? "row-delayed" : ""}"><td><a href="#" onclick="openTrackingFor('${esc(x.takip_no)}');return false"><b>${esc(x.takip_no)}</b></a></td><td><span class="badge" style="background:${x.risk_seviyesi === "Yüksek" ? "var(--danger)" : x.risk_seviyesi === "Orta" ? "var(--accent)" : "var(--success)"}">${esc(x.risk_seviyesi)}</span></td><td>${x.risk_puani}</td><td>${esc(x.tahmini_gecikme_metin)}</td><td>${esc(x.guzergah)}</td><td>${esc(x.durum)}</td><td>${x.kalan_aktarma}/${x.toplam_aktarma}</td><td class="sm">${esc(x.nedenler)}</td></tr>`).join("")}
      </tbody></table></div>`;
  } else if (k === "sla") {
    const sc = d.scorecards;
    const tbl = (rows, key) => `<div class="tbl-wrap mb12"><table><thead><tr><th>${key === "sube_adi" ? "Şube" : "Kurye"}</th><th>Not</th><th>Puan</th><th>SLA %</th><th>Ort. Saat</th><th>Teslim</th><th>Gecikmeli</th><th>İade %</th><th>Hasar %</th><th>İmzalı</th></tr></thead><tbody>${rows.map((r) => `<tr><td><b>${esc(r[key])}</b></td><td><span class="badge">${esc(r.karne_notu)}</span></td><td>${fmtNum(r.performans_puani)}</td><td>%${fmtNum(r.sla_yuzde)}</td><td>${fmtNum(r.ort_teslim_saat)}</td><td>${r.teslim_edilen}</td><td>${r.gecikmeli_teslim}</td><td>%${fmtNum(r.iade_orani)}</td><td>%${fmtNum(r.hasar_orani)}</td><td>${r.imzali_teslim}</td></tr>`).join("")}</tbody></table></div>`;
    body.innerHTML = `<div class="kpi-grid">${kpi("Genel SLA", "%" + fmtNum(sc.summary.genel_sla), sc.summary.teslim_edilen + " teslim", "var(--success)", "icon_delivered.png")}${kpi("En İyi Şube", sc.summary.en_iyi_sube || "-", "Performans lideri", "var(--teal)", "icon_transit.png")}${kpi("En İyi Kurye", sc.summary.en_iyi_kurye || "-", "Performans lideri", "var(--amber)", "icon_delivery.png")}${kpi("İmzalı Teslim", sc.summary.imzali_teslim_sayisi, "Dijital imza kanıtı", "#EA580C", "icon_total.png")}</div>
      <h3 class="mb6">🏢 Şube Karnesi</h3>${tbl(sc.branches, "sube_adi")}<h3 class="mb6">🛵 Kurye Karnesi</h3>${tbl(sc.couriers, "kurye_adi")}`;
  } else if (k === "fin") {
    const f = d.profitability;
    body.innerHTML = `<div class="kpi-grid">${kpi("Brüt Gelir", fmtTL(f.brut_gelir), f.gonderi_sayisi + " gönderi", "#EA580C", "icon_revenue.png")}${kpi("KDV", fmtTL(f.kdv_toplam), "%" + fmtNum(f.kdv_orani), "var(--muted)", "icon_total.png")}${kpi("Toplam Maliyet", fmtTL(f.toplam_maliyet), `Yakıt ${fmtTL(f.yakit_toplam)} • Dağıtım ${fmtTL(f.dagitim_toplam)}`, "var(--danger)", "icon_delayed.png")}${kpi("Net Kâr", fmtTL(f.net_kar), "Marj %" + fmtNum(f.kar_marji), "var(--success)", "icon_revenue.png")}</div>
      <div class="card"><h3 class="mb12">🛣️ Hat Bazlı Kârlılık</h3>${barRows(f.routes.slice(0, 14).map((r) => [r.hat, Math.round(r.net_kar), r.net_kar >= 0 ? "var(--success)" : "var(--danger)"]))}</div>`;
  } else {
    const kp = d.kpi_eval;
    body.innerHTML = `<div class="kpi-grid">${kpi("Hedefte", kp.hedefte_sayisi, "KPI hedefi tutturan", "var(--success)", "icon_delivered.png")}${kpi("Hedef Altı", kp.hedef_alti_sayisi, "İyileştirme gerekli", "var(--danger)", "icon_delayed.png")}${kpi("Hareketsiz Kargo", d.stale.length, "24 saat+ hareketsiz", "var(--amber)", "icon_transit.png")}</div>
      <div class="tbl-wrap mb12"><table><thead><tr><th>Tip</th><th>Hedef</th><th>SLA Hedef / Gerçek</th><th>Durum</th><th>Ciro Hedef / Gerçek</th><th>%</th></tr></thead><tbody>${kp.rows.map((r) => `<tr><td>${esc(r.hedef_tipi)}</td><td><b>${esc(r.hedef_adi)}</b></td><td>%${fmtNum(r.hedef_sla)} / %${fmtNum(r.gercek_sla)}</td><td>${esc(r.sla_durum)}</td><td>${fmtTL(r.hedef_ciro)} / ${fmtTL(r.gercek_ciro)}</td><td>%${fmtNum(r.ciro_yuzde)}</td></tr>`).join("") || '<tr><td colspan="6" class="muted">KPI hedefi tanımlı değil (Admin Paneli → KPI).</td></tr>'}</tbody></table></div>
      <h3 class="mb6">🕵️ Hareketsiz Kargo Dedektörü</h3><div class="tbl-wrap"><table><thead><tr><th>Takip</th><th>Güzergâh</th><th>Konum</th><th>Son Hareket</th><th>Hareketsiz</th><th>Seviye</th></tr></thead><tbody>${d.stale.map((s) => `<tr class="${s.seviye === "Kritik" ? "row-delayed" : ""}"><td><b>${esc(s.takip_no)}</b></td><td>${esc(s.guzergah)}</td><td>${esc(s.mevcut_sube)}</td><td>${esc(s.son_hareket)}</td><td>${fmtNum(s.hareketsiz_saat)} saat</td><td>${esc(s.seviye)}</td></tr>`).join("") || '<tr><td colspan="6" class="muted">Hareketsiz kargo yok.</td></tr>'}</tbody></table></div>`;
  }
}

// --- 7.13 LOJİSTİK TAKVİMİ ---
PAGES.calendar = async (root) => {
  const d = await api("/api/calendar");
  if (!root.isConnected) return;
  const byDay = {};
  d.upcoming_etas.forEach((s) => {
    const k = (s.tahmini_teslimat || "").slice(0, 10);
    (byDay[k] = byDay[k] || []).push(s);
  });
  const days = Object.keys(byDay).sort();
  root.innerHTML = `${pageBanner("📅 ETA PLANLAMA & ARAÇ BAKIM TAKVİMİ", "Lojistik Takvimi & Bakım Hatırlatmaları", "Günlük tahmini teslimat yoğunluğunu, sefer kalkışlarını ve yaklaşan araç muayene, trafik sigortası ve periyodik bakım tarihlerini takip edin.", "illus_calendar.png", "", "var(--amber)")}
    <div class="grid-2">
    <div class="card"><h3 class="mb12">📅 Yaklaşan Teslimatlar (ETA)</h3><div style="max-height:560px;overflow:auto">${days.map((k) => `<div class="mb12"><b style="color:var(--accent)">${esc(k.split("-").reverse().join("."))}</b> <span class="muted sm">(${byDay[k].length} kargo)</span>${byDay[k].map((s) => `<div class="row-between card mt6" style="padding:8px"><div><b>${esc(s.takip_no)}</b> • ${esc(s.gonderici_il)} → ${esc(s.alici_il)}<div class="sm muted">${esc(s.durum)} • ${esc(s.delay_text)}</div></div><button class="btn btn-sm btn-primary" onclick="openTrackingFor('${esc(s.takip_no)}')">Aç</button></div>`).join("")}</div>`).join("") || '<div class="muted">Yaklaşan teslimat yok.</div>'}</div></div>
    <div><div class="card mb12"><h3 class="mb12">🔧 Araç Bakım / Muayene / Sigorta</h3>${d.vehicle_reminders.map((r) => `<div class="card mb6" style="padding:9px;border-color:${r.kalan_gun < 0 ? "var(--danger)" : r.kalan_gun <= 7 ? "var(--amber)" : "var(--border)"}"><b>${esc(r.plaka)}</b> • ${esc(r.tur)} <span class="sm muted">(${esc(r.arac_tipi)})</span><div class="sm">${esc(r.tarih_tr)} • ${r.kalan_gun < 0 ? Math.abs(r.kalan_gun) + " gün GECİKTİ" : r.kalan_gun + " gün kaldı"}</div></div>`).join("") || '<div class="muted">Yaklaşan hatırlatma yok.</div>'}</div>
    <div class="card"><h3 class="mb12">📋 Seferler</h3>${d.voyages.map((v) => `<div class="card mb6" style="padding:9px"><b>${esc(v.sefer_no)}</b> • ${esc(v.arac_plaka)} • ${esc(v.cikis_il)} → ${esc(v.hedef_il)}<div class="sm muted">${esc(v.durum)} • ${v.kargo_sayisi} paket</div></div>`).join("") || '<div class="muted">Sefer yok.</div>'}</div></div></div>`;
};

// --- 7.14 DÖNEMSEL RAPORLAR ---
PAGES.period_reports = async (root) => {
  const today = new Date().toISOString().slice(0, 10);
  const past = new Date(Date.now() - 30 * 864e5).toISOString().slice(0, 10);
  root.innerHTML = `${pageBanner("📑 7 BÖLGE & TARİH ARALIĞI FİNANSAL RAPORLAMA", "Dönemsel ve Bölgesel Rapor Merkezi", "İstediğiniz tarih aralığı, 7 coğrafi bölge ve ödeme türüne göre ciro, KDV, maliyet, net kâr ve SLA raporlarını anında oluşturun.", "illus_analytics.png", `<button class="btn btn-sm btn-teal" onclick="downloadFile('/api/export/excel')">📗 Excel İndir</button><button class="btn btn-sm btn-amber" onclick="downloadFile('/api/reports/executive.pdf')">📄 Yönetici PDF</button>`)}
    <div class="card mb12"><div class="form-grid-4">
      <div><label>Başlangıç</label><input id="pr-s" type="date" value="${past}"/></div><div><label>Bitiş</label><input id="pr-e" type="date" value="${today}"/></div>
      <div><label>Bölge</label><select id="pr-r"><option>Tüm Bölgeler</option>${opts(S.meta.regions)}</select></div>
      <div><label>Ödeme</label><select id="pr-p"><option>Tümü</option>${opts(S.meta.payment_types)}</select></div></div>
      <button class="btn btn-primary mt10" onclick="runPeriod()">📑 Raporu Oluştur</button></div><div id="pr-out"></div>`;
  runPeriod();
};
async function runPeriod() {
  const p = new URLSearchParams({ start_date: $("pr-s").value, end_date: $("pr-e").value, region: $("pr-r").value, payment: $("pr-p").value });
  const d = await api(`/api/reports/period?${p}`);
  $("pr-out").innerHTML = `<div class="kpi-grid">${kpi("Gönderi", d.toplam_gonderi, d.teslim_edilen + " teslim", "#EA580C", "icon_total.png")}${kpi("SLA", "%" + fmtNum(d.sla_yuzde), d.gecikmis_sayisi + " gecikmiş", "var(--success)", "icon_delivered.png")}${kpi("Brüt Ciro", fmtTL(d.brut_ciro), "KDV " + fmtTL(d.kdv_toplam), "var(--teal)", "icon_revenue.png")}${kpi("Net Kâr", fmtTL(d.net_kar), "Marj %" + fmtNum(d.kar_marji), "var(--amber)", "icon_revenue.png")}${kpi("İade / Hasar", "%" + fmtNum(d.iade_orani), d.hasar_sayisi + " hasar talebi", "var(--danger)", "icon_delayed.png")}</div>
    <div class="grid-2"><div class="card"><h3 class="mb12">🗺️ Bölge Bazlı Ciro (₺)</h3>${colChart(d.regions.map((r) => [r.bolge, Math.round(r.ciro)]))}</div>
    <div class="card"><h3 class="mb12">📆 Günlük Gönderi</h3><div style="max-height:360px;overflow:auto">${barRows(d.daily_trend.map((t) => [t.tarih, t.adet]))}</div></div></div>`;
}

// --- 7.15 ŞUBE & AKTARMA ---
PAGES.branches = async (root) => {
  const d = await api("/api/branches");
  if (!root.isConnected) return;
  S.brList = d.items;
  const hubs = d.items.filter((b) => b.tip === "Aktarma Merkezi").length;
  root.innerHTML = `${pageBanner("🏢 81 İL ŞUBE & BÖLGESEL AKTARMA AĞI", "Şube ve Aktarma Merkezi Yönetimi", "Türkiye genelindeki şube ve aktarma merkezlerini şehir, ilçe, adres, telefon ve günlük araç çıkış saatleriyle yönetin.", "illus_branches.png", `<button class="btn btn-sm btn-primary" onclick="openBranchForm()">➕ Yeni Şube / Aktarma</button>`)}
    <div class="kpi-grid">${kpi("Toplam Merkez", d.items.length, "Kayıtlı şube & aktarma", "#EA580C", "icon_total.png")}${kpi("Aktarma Merkezi", hubs, "Bölgesel ana dağıtım hub'ı", "var(--teal)", "icon_transit.png")}${kpi("Aktif Şube", d.items.filter((b) => b.aktif).length, "Hizmet veren birim", "var(--success)", "icon_delivered.png")}</div>
    <div class="row-between mb12"><b class="muted">${d.items.length} şube / aktarma merkezi</b><button class="btn btn-primary" onclick="openBranchForm()">➕ Yeni Şube</button></div>
    <div class="tbl-wrap"><table><thead><tr><th>Ad</th><th>Tip</th><th>İl / İlçe</th><th>Telefon</th><th>Çıkış Saatleri</th><th>Aktif</th><th>İşlem</th></tr></thead><tbody>
    ${d.items.map((b) => `<tr><td><b>${esc(b.sube_adi)}</b><div class="sm muted">${esc(b.adres)}</div></td><td>${esc(b.tip)}</td><td>${esc(b.il)} / ${esc(b.ilce)}</td><td>${esc(b.telefon)}</td><td>${esc(b.cikis_saatleri)}</td><td>${b.aktif ? "✔" : "✖"}</td><td><div class="row gap"><button class="btn btn-sm btn-ghost" onclick="openBranchForm(${b.id})">✏️</button><button class="btn btn-sm btn-danger" onclick="delBranch(${b.id})">🗑️</button></div></td></tr>`).join("")}</tbody></table></div>`;
};
function openBranchForm(id) {
  const b = (S.brList || []).find((x) => x.id === id) || {};
  openModal(
    id ? "✏️ Şube Düzenle" : "➕ Yeni Şube / Aktarma",
    `<div class="form-grid-2"><div><label>Ad *</label><input id="bf-a" value="${esc(b.sube_adi || "")}"/></div><div><label>Tip</label><select id="bf-t">${opts(S.meta.branch_types, b.tip)}</select></div>
     <div><label>İl *</label><select id="bf-il">${opts(S.meta.cities_sorted, b.il || "İstanbul")}</select></div><div><label>İlçe</label><input id="bf-ic" value="${esc(b.ilce || "Merkez")}"/></div>
     <div><label>Telefon *</label><input id="bf-tel" value="${esc(b.telefon || "")}"/></div><div><label>Çıkış Saatleri (SS:DD, ...)</label><input id="bf-cs" value="${esc(b.cikis_saatleri || "09:00, 14:00, 19:00")}"/></div></div>
     <label>Adres *</label><input id="bf-adr" value="${esc(b.adres || "")}"/>
     <label class="inline-chk mt10"><input id="bf-ak" type="checkbox" ${b.aktif === 0 ? "" : "checked"}/> Aktif</label>
     <div id="bf-err" class="err-msg"></div><button class="btn btn-primary btn-full mt10" onclick="saveBranch(${id || "null"})">💾 Kaydet</button>`
  );
}
async function saveBranch(id) {
  try {
    await api("/api/branches", { method: "POST", body: { id, sube_adi: $("bf-a").value, tip: $("bf-t").value, il: $("bf-il").value, ilce: $("bf-ic").value, adres: $("bf-adr").value, telefon: $("bf-tel").value, cikis_saatleri: $("bf-cs").value, aktif: $("bf-ak").checked ? 1 : 0 } });
    closeModal();
    goPage("branches");
  } catch (e) {
    $("bf-err").textContent = "⚠ " + e.message;
  }
}
async function delBranch(id) {
  if (!confirm("Şube çöp kutusuna taşınsın mı?")) return;
  try {
    await api(`/api/branches/${id}`, { method: "DELETE" });
    goPage("branches");
  } catch (e) {
    toast("⚠ " + e.message, 4000);
  }
}

// --- 7.16 ARAÇ FİLOSU ---
PAGES.fleet = async (root) => {
  const d = await api("/api/fleet");
  if (!root.isConnected) return;
  S.flList = d.vehicles;
  const bkm = d.vehicles.filter((v) => v.durum === "Bakımda").length;
  const sfr = d.vehicles.filter((v) => v.durum === "Seferde").length;
  root.innerHTML = `${pageBanner("🚛 KAPASİTE KORUMALI ARAÇ FİLOSU & KURYE YÖNETİMİ", "Araç Filosu ve Kurye Yönetimi", "Plaka, araç tipi, maksimum ağırlık/desi kapasitesi, bakım durumu ve kurye atamalarını gerçek zamanlı doluluk göstergesiyle izleyin.", "illus_fleet.png", `<button class="btn btn-sm btn-primary" onclick="openVehicleForm()">➕ Yeni Araç</button>`, "var(--teal)")}
    <div class="kpi-grid">${kpi("Toplam Araç", d.vehicles.length, `${sfr} seferde • ${d.vehicles.length - bkm - sfr} müsait`, "var(--teal)", "icon_transit.png")}${kpi("Bakımda", bkm, "Yükleme otomatik engelli", "var(--danger)", "icon_delayed.png")}${kpi("Aktif Kurye", d.couriers.length, "Saha dağıtım ekibi", "var(--success)", "icon_delivery.png")}</div>
    <div class="row-between mb12"><b class="muted">${d.vehicles.length} araç • ${bkm} bakımda • ${d.couriers.length} aktif kurye</b><button class="btn btn-primary" onclick="openVehicleForm()">➕ Yeni Araç</button></div>
    <div class="tbl-wrap"><table><thead><tr><th>Plaka</th><th>Tip</th><th>Şube</th><th>Durum</th><th>Kapasite</th><th>Doluluk</th><th>Kurye</th><th>Muayene / Sigorta / Bakım</th><th>İşlem</th></tr></thead><tbody>
    ${d.vehicles.map((v) => `<tr><td><b>${esc(v.plaka)}</b></td><td>${esc(v.arac_tipi)}</td><td>${esc(v.bagli_sube)}</td><td><span class="badge" style="background:${v.durum === "Bakımda" ? "var(--danger)" : v.durum === "Seferde" ? "var(--amber)" : "var(--success)"}">${esc(v.durum)}</span></td><td>${fmtNum(v.max_agirlik_kg, 0)} kg / ${fmtNum(v.max_desi, 0)} ds</td><td><div class="bar-track" style="width:90px"><div class="bar-fill" style="width:${Math.min(100, v.doluluk_yuzde)}%;background:${v.doluluk_yuzde > 85 ? "var(--danger)" : "var(--teal)"}"></div></div><span class="sm">%${fmtNum(v.doluluk_yuzde)} • ${v.aktif_kargo_sayisi} kargo</span></td><td>${esc(v.varsayilan_kurye || "-")}</td><td class="sm">${esc(v.muayene_tarihi || "-")} / ${esc(v.sigorta_bitis || "-")} / ${esc(v.sonraki_bakim_tarihi || "-")}</td>
      <td><div class="row gap"><button class="btn btn-sm btn-ghost" onclick="openVehicleForm(${v.id})">✏️</button><button class="btn btn-sm btn-teal" onclick="openMaint(${v.id})">🔧</button><button class="btn btn-sm btn-danger" onclick="delVehicle(${v.id})">🗑️</button></div></td></tr>`).join("")}</tbody></table></div>`;
};
async function openVehicleForm(id) {
  const v = (S.flList || []).find((x) => x.id === id) || {};
  const [br, fl] = await Promise.all([api("/api/branches"), api("/api/fleet")]);
  openModal(
    id ? `✏️ Araç Düzenle — ${v.plaka}` : "➕ Yeni Araç",
    `<div class="form-grid-2"><div><label>Plaka *</label><input id="vf-p" value="${esc(v.plaka || "")}"/></div><div><label>Tip</label><select id="vf-t">${opts(S.meta.vehicle_types, v.arac_tipi)}</select></div>
     <div><label>Maks. Ağırlık (kg) *</label><input id="vf-kg" type="number" value="${esc(v.max_agirlik_kg || 1500)}"/></div><div><label>Maks. Desi *</label><input id="vf-ds" type="number" value="${esc(v.max_desi || 2000)}"/></div>
     <div><label>Bağlı Şube</label><select id="vf-sb">${opts(br.items.map((b) => b.sube_adi), v.bagli_sube)}</select></div><div><label>Durum</label><select id="vf-st">${opts(S.meta.vehicle_statuses, v.durum)}</select></div>
     <div><label>Varsayılan Kurye</label><select id="vf-ky"><option value=""></option>${opts(fl.couriers.map((c) => c.ad_soyad), v.varsayilan_kurye)}</select></div><div><label>Not</label><input id="vf-n" value="${esc(v.notlar || "")}"/></div></div>
     <div id="vf-err" class="err-msg"></div><button class="btn btn-primary btn-full mt10" onclick="saveVehicle(${id || "null"})">💾 Kaydet</button>`
  );
}
async function saveVehicle(id) {
  try {
    await api("/api/fleet", { method: "POST", body: { id, plaka: $("vf-p").value, arac_tipi: $("vf-t").value, max_agirlik_kg: +$("vf-kg").value, max_desi: +$("vf-ds").value, bagli_sube: $("vf-sb").value, durum: $("vf-st").value, varsayilan_kurye: $("vf-ky").value, notlar: $("vf-n").value } });
    closeModal();
    goPage("fleet");
  } catch (e) {
    $("vf-err").textContent = "⚠ " + e.message;
  }
}
function openMaint(id) {
  const v = (S.flList || []).find((x) => x.id === id) || {};
  openModal(
    `🔧 Bakım / Muayene — ${v.plaka}`,
    `<div class="form-grid-3"><div><label>Muayene</label><input id="mt-m" type="date" value="${esc(v.muayene_tarihi || "")}"/></div><div><label>Sigorta Bitiş</label><input id="mt-s" type="date" value="${esc(v.sigorta_bitis || "")}"/></div><div><label>Sonraki Bakım</label><input id="mt-b" type="date" value="${esc(v.sonraki_bakim_tarihi || "")}"/></div></div>
     <div id="mt-err" class="err-msg"></div><button class="btn btn-teal btn-full mt10" onclick="saveMaint(${id})">Kaydet</button>`
  );
}
async function saveMaint(id) {
  try {
    await api(`/api/fleet/${id}/maintenance`, { method: "PUT", body: { muayene_tarihi: $("mt-m").value, sigorta_tarihi: $("mt-s").value, sonraki_bakim_tarihi: $("mt-b").value } });
    closeModal();
    goPage("fleet");
  } catch (e) {
    $("mt-err").textContent = "⚠ " + e.message;
  }
}
async function delVehicle(id) {
  if (!confirm("Araç çöp kutusuna taşınsın mı?")) return;
  try {
    await api(`/api/fleet/${id}`, { method: "DELETE" });
    goPage("fleet");
  } catch (e) {
    toast("⚠ " + e.message, 4000);
  }
}

// --- 7.17 ADMİN PANELİ ---
PAGES.admin = async (root) => {
  const d = await api("/api/admin/overview");
  if (!root.isConnected) return;
  S.adm = d;
  root.innerHTML = `${pageBanner("⚙️ YETKİ, DENETİM, TARİFE & VERİTABANI KONTROLÜ", "Yönetici (Admin) Kontrol Paneli", "Kullanıcı/rol yönetimi, işlem denetim kayıtları, müşteri bildirimleri, fiyat tarifeleri, KPI hedefleri, demo verisi ve çöp kutusu.", "illus_admin.png", "", "var(--danger)")}
    <div class="subtabs">
    ${[["users", "👥 Kullanıcılar"], ["audit", "📋 Denetim"], ["notifs", "📩 Bildirimler"], ["settings", "⚙️ Ayarlar & Tarifeler"], ["kpi", "🎯 KPI Hedefleri"], ["db", "💾 Veritabanı & Demo"], ["trash", "🗑️ Çöp Kutusu"]].map(([k, l], i) => `<button class="subtab${i === 0 ? " active" : ""}" onclick="admTab(this,'${k}')">${l}</button>`).join("")}
    </div><div id="adm-body"></div>`;
  admRender("users");
};
function admTab(btn, k) {
  btn.parentElement.querySelectorAll(".subtab").forEach((b) => b.classList.remove("active"));
  btn.classList.add("active");
  admRender(k);
}
async function admRender(k) {
  const d = S.adm;
  const b = $("adm-body");
  if (k === "users") {
    b.innerHTML = `<div class="row-between mb12"><b class="muted">${d.users.length} kullanıcı</b><button class="btn btn-primary btn-sm" onclick="openUserForm()">➕ Yeni Kullanıcı</button></div>
      <div class="tbl-wrap"><table><thead><tr><th>Kullanıcı</th><th>Ad Soyad</th><th>Rol</th><th>Şube</th><th>E-posta</th><th>Aktif</th><th>İşlem</th></tr></thead><tbody>${d.users.map((u) => `<tr><td><b>${esc(u.kullanici_adi)}</b></td><td>${esc(u.ad_soyad)}</td><td><span class="badge">${esc(u.rol)}</span></td><td>${esc(u.bagli_sube)}</td><td>${esc(u.eposta || "-")}</td><td>${u.aktif ? "✔" : "✖"}</td><td><div class="row gap"><button class="btn btn-sm btn-ghost" onclick="openUserForm(${u.id})">✏️</button><button class="btn btn-sm btn-danger" onclick="delUser(${u.id})">🗑️</button></div></td></tr>`).join("")}</tbody></table></div>`;
  } else if (k === "audit") {
    b.innerHTML = `<div class="row gap wrap mb12"><input id="au-u" style="width:180px" placeholder="Kullanıcı"/><input id="au-t" style="width:180px" placeholder="Takip no"/><select id="au-a" style="width:220px"><option value="">Tüm İşlemler</option>${opts(S.meta.audit_action_types)}</select><button class="btn btn-primary btn-sm" onclick="loadAudit()">Filtrele</button></div><div id="au-out"></div>`;
    loadAudit();
  } else if (k === "notifs") {
    const r = await api("/api/admin/notifications");
    b.innerHTML = `<div class="tbl-wrap"><table><thead><tr><th>Zaman</th><th>Kanal</th><th>Takip</th><th>Alıcı</th><th>Konu</th><th>Mesaj</th></tr></thead><tbody>${r.items.map((n) => `<tr><td>${esc(n.zaman_tr)}</td><td>${esc(n.kanal)}</td><td>${esc(n.takip_no)}</td><td>${esc(n.alici_ad)}<div class="sm muted">${esc(n.alici_iletisim)}</div></td><td>${esc(n.konu)}</td><td class="sm">${esc((n.mesaj || "").slice(0, 160))}</td></tr>`).join("")}</tbody></table></div>`;
  } else if (k === "settings") {
    const st = d.settings;
    const keys = [["firma_adi", "Firma Adı (PDF)"], ["firma_alt_baslik", "Alt Başlık"], ["baz_ucret", "Baz Ücret ₺"], ["kg_desi_birim_ucret", "Kg/Desi Birim ₺"], ["km_birim_ucret", "Km Birim ₺"], ["kirilabilir_ucret", "Kırılabilir ₺"], ["soguk_zincir_ucret", "Soğuk Zincir ₺"], ["ekspres_ucret", "Ekspres ₺"], ["hassas_ucret", "Hassas ₺"], ["kapida_odeme_ucret", "Kapıda Ödeme ₺"], ["km_yakit_maliyet", "Km Yakıt Maliyeti ₺"], ["kurye_teslim_maliyet", "Kurye Teslim Maliyeti ₺"], ["kdv_orani", "KDV %"]];
    b.innerHTML = `<div class="card"><div class="form-grid-3">${keys.map(([k2, l]) => `<div><label>${l}</label><input class="set-in" data-k="${k2}" value="${esc(st[k2] || "")}"/></div>`).join("")}</div><div id="set-err" class="err-msg"></div><button class="btn btn-primary mt10" onclick="saveSettings()">💾 Ayarları Kaydet</button></div>`;
  } else if (k === "kpi") {
    b.innerHTML = `<div class="card mb12"><div class="form-grid-4"><div><label>Tip</label><select id="kp-t"><option>Şube</option><option>Kurye</option></select></div><div><label>Hedef Adı (şube/kurye)</label><input id="kp-a"/></div><div><label>SLA Hedef %</label><input id="kp-s" type="number" value="92"/></div><div><label>Aylık Ciro Hedef ₺</label><input id="kp-c" type="number" value="25000"/></div></div><div id="kp-err" class="err-msg"></div><button class="btn btn-primary btn-sm mt10" onclick="saveKpi()">➕ Hedef Kaydet</button></div>
      <div class="tbl-wrap"><table><thead><tr><th>Tip</th><th>Hedef</th><th>SLA %</th><th>Ciro</th><th>Hareketsiz Eşik</th><th></th></tr></thead><tbody>${d.kpi_targets.map((t) => `<tr><td>${esc(t.hedef_tipi)}</td><td><b>${esc(t.hedef_adi)}</b></td><td>%${fmtNum(t.sla_hedef_yuzde)}</td><td>${fmtTL(t.aylik_ciro_hedef)}</td><td>${esc(t.hareketsiz_esik_saat)} saat</td><td><button class="btn btn-sm btn-danger" onclick="delKpi(${t.id})">🗑️</button></td></tr>`).join("")}</tbody></table></div>`;
  } else if (k === "db") {
    const s = d.db_summary;
    b.innerHTML = `<div class="kpi-grid">${Object.entries(s.counts).map(([t, c]) => kpi(t, c, "kayıt", "var(--teal)")).join("")}${kpi("DB Boyutu", fmtNum(s.size_kb) + " KB", "SQLite (WAL)")}${kpi("RAM Önbellek", d.cache_stats.size + " kayıt", `${d.cache_stats.hits} isabet • TTL ${d.cache_stats.ttl_s}s`, "var(--amber)")}</div>
      <div class="card"><h3 class="mb12">🎮 Demo Verisi & Sıfırlama</h3><p class="muted sm mb12">Zengin demo: 81 ilin farklı bölgelerinden kargolar, şubeler, araçlar, seferler, cari, COD, tazminat ve imza kanıtları.</p>
      <div class="row gap wrap"><button class="btn btn-teal" onclick="admDemo('load')">📦 Zengin Demo Verisi Yükle</button><button class="btn btn-danger" onclick="admDemo('reset')">⚠️ Veritabanını Sıfırla</button>
      <button class="btn btn-ghost" onclick="downloadFile('/api/export/excel')">📗 Excel Yedek</button></div></div>`;
  } else if (k === "trash") {
    b.innerHTML = `<div class="tbl-wrap"><table><thead><tr><th>Tür</th><th>Kayıt</th><th>Silen</th><th>Zaman</th><th>İşlem</th></tr></thead><tbody>${d.trash.map((t) => `<tr><td>${esc(t.kayit_turu)}</td><td>${esc(t.kayit_baslik)}</td><td>${esc(t.silen_kullanici)}</td><td>${esc(t.silme_zamani)}</td><td><div class="row gap"><button class="btn btn-sm btn-success" onclick="trashAct(${t.id},'restore')">↩️ Geri Al</button><button class="btn btn-sm btn-danger" onclick="trashAct(${t.id},'purge')">✖ Kalıcı Sil</button></div></td></tr>`).join("") || '<tr><td colspan="5" class="muted">Çöp kutusu boş.</td></tr>'}</tbody></table></div>`;
  }
}
async function loadAudit() {
  const p = new URLSearchParams({ user_filter: $("au-u").value, tracking_query: $("au-t").value, action_filter: $("au-a").value });
  const r = await api(`/api/admin/audit?${p}`);
  $("au-out").innerHTML = `<div class="tbl-wrap"><table><thead><tr><th>Zaman</th><th>Kullanıcı</th><th>Rol</th><th>İşlem</th><th>Takip</th><th>Detay</th></tr></thead><tbody>${r.items.map((a) => `<tr><td>${esc(a.zaman_tr)}</td><td>${esc(a.kullanici_adi)}</td><td>${esc(a.kullanici_rol)}</td><td>${esc(a.islem_turu)}</td><td>${esc(a.takip_no || "-")}</td><td class="sm">${esc(a.detay)}</td></tr>`).join("")}</tbody></table></div>`;
}
function openUserForm(id) {
  const u = (S.adm.users || []).find((x) => x.id === id) || {};
  openModal(
    id ? `✏️ Kullanıcı — ${u.kullanici_adi}` : "➕ Yeni Kullanıcı",
    `<div class="form-grid-2">${id ? "" : `<div><label>Kullanıcı Adı *</label><input id="uf-u"/></div><div><label>Şifre *</label><input id="uf-p" type="password"/></div>`}
     <div><label>Ad Soyad *</label><input id="uf-n" value="${esc(u.ad_soyad || "")}"/></div><div><label>Rol</label><select id="uf-r">${opts(S.meta.roles, u.rol || "Şube Personeli")}</select></div>
     <div><label>Şube</label><input id="uf-s" value="${esc(u.bagli_sube || "Genel Merkez")}"/></div>
     ${id ? `<div><label>Yeni Şifre (opsiyonel)</label><input id="uf-np" type="password"/></div><div><label class="inline-chk mt10"><input id="uf-a" type="checkbox" ${u.aktif ? "checked" : ""}/> Aktif</label></div>` : ""}</div>
     <div id="uf-err" class="err-msg"></div><button class="btn btn-primary btn-full mt10" onclick="saveUser(${id || "null"})">💾 Kaydet</button>`
  );
}
async function saveUser(id) {
  try {
    if (id) await api(`/api/admin/users/${id}`, { method: "PUT", body: { ad_soyad: $("uf-n").value, rol: $("uf-r").value, bagli_sube: $("uf-s").value, aktif: $("uf-a").checked ? 1 : 0, yeni_sifre: $("uf-np").value } });
    else await api("/api/admin/users", { method: "POST", body: { kullanici_adi: $("uf-u").value, sifre: $("uf-p").value, ad_soyad: $("uf-n").value, rol: $("uf-r").value, bagli_sube: $("uf-s").value } });
    closeModal();
    goPage("admin");
  } catch (e) {
    $("uf-err").textContent = "⚠ " + e.message;
  }
}
async function delUser(id) {
  if (!confirm("Kullanıcı silinsin mi?")) return;
  try {
    await api(`/api/admin/users/${id}`, { method: "DELETE" });
    goPage("admin");
  } catch (e) {
    toast("⚠ " + e.message, 4000);
  }
}
async function saveSettings() {
  const body = {};
  document.querySelectorAll(".set-in").forEach((i) => (body[i.dataset.k] = i.value));
  try {
    await api("/api/admin/settings", { method: "PUT", body });
    toast("✔ Ayarlar & tarifeler kaydedildi.");
  } catch (e) {
    $("set-err").textContent = "⚠ " + e.message;
  }
}
async function saveKpi() {
  try {
    await api("/api/admin/kpi-targets", { method: "POST", body: { hedef_tipi: $("kp-t").value, hedef_adi: $("kp-a").value, sla_hedef_yuzde: +$("kp-s").value, aylik_ciro_hedef: +$("kp-c").value } });
    goPage("admin");
  } catch (e) {
    $("kp-err").textContent = "⚠ " + e.message;
  }
}
async function delKpi(id) {
  try {
    await api(`/api/admin/kpi-targets/${id}`, { method: "DELETE" });
    goPage("admin");
  } catch (e) {
    toast("⚠ " + e.message);
  }
}
async function admDemo(kind) {
  if (!confirm(kind === "load" ? "Zengin demo verisi yüklensin mi?" : "DİKKAT: Tüm kargo kayıtları silinip veritabanı sıfırlansın mı?")) return;
  try {
    toast("⏳ İşleniyor...");
    await api(`/api/admin/demo/${kind}`, { method: "POST" });
    S.prefetch.clear();
    toast(kind === "load" ? "✔ Zengin demo verisi yüklendi." : "✔ Veritabanı sıfırlandı.", 3800);
    goPage("admin");
  } catch (e) {
    toast("⚠ " + e.message, 4000);
  }
}
async function trashAct(id, act) {
  try {
    if (act === "restore") await api(`/api/admin/trash/${id}/restore`, { method: "POST" });
    else await api(`/api/admin/trash/${id}`, { method: "DELETE" });
    goPage("admin");
  } catch (e) {
    toast("⚠ " + e.message, 4000);
  }
}

// ============================================================================
// 8. BAŞLATMA (0ms İLK EKRAN — SUNUCU BEKLENMEDEN)
// ============================================================================
async function loadMeta() {
  try {
    S.meta = await api("/api/meta/constants", { auth: false });
    $("reg-city").innerHTML = opts(S.meta.cities_sorted, "İstanbul");
    $("reg-sq").innerHTML = opts(S.meta.security_questions);
    const demoBox = document.querySelector(".demo-box");
    if (demoBox) demoBox.classList.toggle("hidden", !S.meta.demo_enabled);
    if (S.meta.demo_enabled) loadPublicSamples();
  } catch (_e) {
    setTimeout(loadMeta, 4000);
  }
}

async function restoreSession() {
  if (!S.token) return;
  try {
    const me = await api("/api/auth/me");
    S.user = me.user;
    S.allowed = me.allowed_views;
    S.isDemo = me.is_demo;
    enterShell();
  } catch (_e) {
    logout(false);
  }
}

(function boot() {
  window.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      if ($("modal-wrap") && !$("modal-wrap").classList.contains("hidden")) closeModal();
      else closeDrawer();
    }
  });
  applyTheme(localStorage.getItem(LS_THEME) || "dark");
  renderPublicRecentChips();
  // 0ms: Son sorgulanan kargonun önbellekteki durumu anında gösterilir, arka planda doğrulanır (SWR)
  const last = getRecent()[0];
  if (last && getSnaps()[last]) {
    $("pub-track-input").value = last;
    runPublicTrack(last);
  }
  pingHealth();
  setInterval(pingHealth, HEALTH_INTERVAL_MS);
  loadMeta().then(restoreSession);
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => navigator.serviceWorker.register("/sw.js").catch(() => {}));
  }
})();
