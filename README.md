# 🚚 Karagöz Express Lojistik — 81 İl Kargo Takip & Kurumsal Yönetim Platformu

<p align="left">
  <a href="https://karagoz-express-kargo.onrender.com/"><img src="https://img.shields.io/badge/Canl%C4%B1%20Demo-karagoz--express--kargo.onrender.com-EA580C?style=for-the-badge&logo=render&logoColor=white" alt="Canlı Demo"/></a>
  <img src="https://img.shields.io/badge/Python-3.12+-0D9488?style=for-the-badge&logo=python&logoColor=white" alt="Python"/>
  <img src="https://img.shields.io/badge/FastAPI-Web%20%26%20PWA-16A34A?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI"/>
  <img src="https://img.shields.io/badge/CustomTkinter-Desktop%20GUI-D97706?style=for-the-badge" alt="CustomTkinter"/>
  <img src="https://img.shields.io/badge/SQLite-UNIQUE%20INDEX%20%2B%20WAL-443C36?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite"/>
  <img src="https://img.shields.io/badge/Docker-Render%20Ready-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker"/>
</p>

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/yekaragoz/karagoz-express-kargo)

**Canlı Uygulama:** https://karagoz-express-kargo.onrender.com/  
**Geliştirici:** Yusuf Efe Karagöz  
**Sürüm:** 5.0 — Çift Modlu Mimari (**Windows Masaüstü CustomTkinter** + **Web & Mobil PWA FastAPI**)

**Karagöz Express Lojistik**, Türkiye'nin **01 Adana'dan 81 Düzce'ye tamamını** gerçek enlem–boylam koordinatları, Haversine karayolu mesafe motoru ve gerçek **81 il idari sınırlı GeoJSON haritalarıyla** yöneten; hem yerel masaüstü hem de bulut Web/Mobil PWA olarak birebir aynı görsel kaliteyle çalışan uçtan uca kurumsal kargo takip ve lojistik yönetim sistemidir.

---

## ⚡ Saliselik Performans & Cold-Start Mimarisi

| Optimizasyon | Uygulama Detayı |
|---|---|
| **0ms İlk Ekran Açılışı** | Kullanıcı siteye girdiğinde sunucu yanıtını beklemeden takip sorgulama kutusu ve arayüz anında çizilir. |
| **3 Katmanlı 7/24 Keep-Alive** | Veritabanına dokunmayan `GET` / `HEAD /api/health` (`200 OK`) ucu; **UptimeRobot (5 dk)** + **GitHub Actions `keepalive.yml` (10 dk)** + **açık istemci pingi (10 dk)** ile sunucuyu sürekli uyanık tutar. |
| **SQLite `UNIQUE INDEX` + 60s RAM Önbellek** | `kargolar(takip_no)` ve `kargolar(UPPER(takip_no))` benzersiz indeksleri (~**0.5 ms**) + `fast_cache.py` 60 sn TTL bellek içi LRU önbelleği (**<0.05 ms**). Yazma işlemlerinde önbellek otomatik yenilenir. |
| **LocalStorage SWR & Debounced Prefetch** | Son aranan kargolar tarayıcıda önbelleklenir (0ms açılış + arka planda sessiz doğrulama). Takip numarası yazılırken/yapıştırılırken `Sorgula` butonuna basmadan önce arka planda ön yükleme başlar. |
| **Dinamik Tembel Yükleme (Lazy Load)** | 81 il GeoJSON haritası, PDF/barkod/QR raporlayıcılar (`reportlab`, `openpyxl`, `qrcode`, `matplotlib`) yalnızca ilgili sekme veya indirme istendiğinde yüklenir. |

---

## 🎨 Tasarım & Görsel Kimlik

- **Copper & Obsidian Teması:** Koyu (`#141210` / `#EA580C` / `#0D9488`) ve Açık (`#F5F1EB` / `#C2410C` / `#0F766E`) temalar arasında tek tıkla geçiş; tüm SVG haritalar ve grafikler tema değişiminde anında yeniden çizilir.
- **23 Yerel Lojistik PNG Görseli:** `assets_manager.py` ile dış bağlantıya bağımlı olmadan üretilen yüksek çözünürlüklü hero illüstrasyonları, KPI ikonları ve vitrin kartları.
- **Masaüstü ↔ Web 1:1 Görsel Bütünlük:** Canlı Filo Radarı, Hızlı Okut-Geç, Aylık Lojistik Takvimi, Dönemsel Grafik Raporları, Operasyon/Sefer/Cari/COD/Filo alt düzenleme panelleri ve Admin Paneli masaüstü sürümüyle birebir aynı yerleşime sahiptir.
- **PWA & Mobil Uyum:** `manifest.json` + `sw.js` Service Worker ile telefon ve masaüstüne uygulama olarak yüklenebilir; mobilde rol bazlı alt gezinme çubuğu ve parmakla çizilebilir HTML5 Canvas dijital imza destekler.

---

## 🧩 Tüm Modüller ve Özellikler

| Modül | Öne Çıkan Yetenekler |
|---|---|
| **0ms Açık Kargo Takip Portalı** | Giriş gerektirmeden takip no sorgulama, ilerleme çubuğu, durak zinciri, hareket zaman çizelgesi, 81 il GeoJSON rota haritası ve Desi/Fiyat Hesaplayıcı |
| **Ana Panel (Dashboard)** | Hero banner, 6 PNG ikonlu canlı KPI kartı, durum & şehir yoğunluk grafikleri, 2'li vitrin kartları, gecikmiş gönderi uyarıları ve son hareketler |
| **Canlı Filo & 81 İl Radarı** | 81 il gerçek GeoJSON haritası, `Tümü / Gecikmiş / Soğuk Zincir / Dağıtımda / Yolda` filtreleri, çıkış/mevcut/varış il vurguları, kavisli rota yayları, tıklanabilir pinler ve KDV'li PDF Fatura |
| **Şube Hızlı Okut-Geç İstasyonu** | 4 canlı sayaç kartı, hedef operasyon profili, Web Audio API sesli onay (bip), kamera QR/barkod tarayıcı, hızlı test çipleri ve 8 sütunlu canlı okutma tablosu |
| **Lojistik Takvimi & Bakım Planı** | 42 hücreli etkileşimli aylık ajanda (`📦` ETA, `🚛` Sefer, `🔧` Muayene/Sigorta/Bakım rozetleri), günlük görev listesi ve araç bakım tarih planlayıcı |
| **Dönemsel & Bölgesel Rapor Merkezi** | Tarih aralığı, 7 coğrafi bölge & ödeme türü filtreleri, 6 finansal KPI, gömülü SVG bölge ciro/net kâr ve günlük ciro trend grafikleri + Dönemsel PDF & Excel çıktısı |
| **Yeni Kargo Oluştur** | 81 il Haversine mesafe & otomatik tarife hesaplama, kurumsal indirim, satır içi desi hesaplayıcı, araç bakım/kapasite koruması, Excel şablon indir & toplu kargo içe aktar |
| **Kargo Sorgulama & Rota Simülasyonu** | Hızlı seçim, barkod/QR okutma, tek tıkla `Simülasyon İlerlet`, çevrimdışı QR'lı Müşteri Takip Kartı (`.html`), PDF Etiket, Teslimat Tutanağı ve müşteri SMS/e-posta taslakları |
| **Operasyon & Kargo Listesi** | Doğal Türkçe **Akıllı Arama** (*"Ankara çıkışlı gecikmiş kargolar"*, *"soğuk zincir paketler"*), 250ms anlık filtreleme, sayfalı renk kodlu tablo, 4'lü toplu etiket, %20 KDV'li fatura ve satır içi alt güncelleme paneli |
| **Sefer & Manifesto Yönetimi** | Aynı güzergâhtaki paketleri tek seferde birleştirme, kapasite kontrolü, sefer içi paket ekle/çıkar, tek tıkla araçtaki tüm kargoları toplu güncelleme ve PDF Sefer Manifestosu |
| **Kurumsal Müşteri Carisi** | E-ticaret firmalarına özel indirim oranı (%0–60), aylık gönderi hacmi, cari borç/alacak hareket ekstresi, tahsilat girişi ve PDF Hesap Ekstresi |
| **Kapıda Ödeme (COD) Mutabakatı** | Nakit/kart tahsilatların `Bekliyor → Kuryede → Şubede → Göndericiye Aktarıldı` aşamalarıyla finansal açık sıfırlama takibi |
| **Hasar, İade & Tazminat** | Teslim edilemeyen gönderiler için 2. dağıtım planlama, tek tıkla göndericiye iade kargosu oluşturma ve tazminat karar süreci |
| **Analiz, SLA, Net Kâr & KPI** | Yerel gecikme riski skorlaması (Düşük/Orta/Yüksek), 60 günlük trend & risk dağılım SVG grafikleri, Şube/Kurye SLA Karnesi, KDV/yakıt/kurye bazlı Net Kâr, Hareketsiz Kargo Dedektörü ve Yönetici Özet PDF |
| **Kurye Teslimat Paneli** | Öncelik puanlı **Akıllı Dağıtım Sırası**, 4 haneli teslim PIN doğrulaması, fare/dokunmatik **Dijital İmza** ve imzalı PDF Teslimat Tutanağı |
| **Şube & Araç Filosu Yönetimi** | 81 il şube/aktarma ağı, araç doluluk/kapasite/bakım yönetimi ve kurye zimmet özeti |
| **Yönetici (Admin) Paneli *(Yalnızca Local)*** | Kullanıcı/rol yönetimi, denetim kayıtları, bildirim geçmişi, genel ayarlar/tarifeler, KPI hedefleri, SQLite `.db` yedekleme, zengin demo verisi & çöp kutusu (geri alma) |

---

## 🔒 Güvenlik ve Rol Tabanlı Yetkilendirme (RBAC)

- **3 Rol:** `Yönetici`, `Şube Personeli`, `Kurye` (her rol yalnızca yetkili olduğu ekran ve API uçlarına erişebilir).
- **Kriptografik Kimlik Doğrulama:** Kullanıcı başına özel tuzlu `PBKDF2-HMAC-SHA256` şifre saklama, art arda 5 hatalı girişte geçici kilitleme, güvenlik sorusuyla şifre sıfırlama ve imzalı `HMAC-SHA256` oturum tokenları.
- **Bulut Vitrin Demo Modu:** Canlı Render ortamında şifre paylaşmadan 3 rolde de tek tıkla inceleme yapılabilir; demo verisi saat başı otomatik temizlenir ve kritik sistem ayarları kilitlidir.
- **Local-Only Admin Paneli Koruması:** Canlı deploy ortamında (`RENDER=true` veya `KRG_HIDE_ADMIN=1`) **`⚙️ Admin Paneli` sol menüde tamamen gizlenir** ve tüm `/api/admin/*` uçları sunucu tarafında `403 Forbidden` döndürür. Yalnızca yerel kurulumda (`localhost`) aktiftir.

---

## 🗂️ Proje Yapısı

```text
kargo_takip_sistemi/
├── main.py                  # Masaüstü uygulaması giriş noktası (CustomTkinter)
├── ui.py                    # Masaüstü ana kabuk, tema & ekran yönlendirme
├── auth_ui.py               # Masaüstü giriş/kayıt/0ms takip ekranı
├── dashboard_modern.py      # Masaüstü modern ana panel ve Matplotlib grafikleri
├── ops_tools_ui.py          # Hızlı Okut-Geç, Ctrl+K Komut Paleti & Müşteri Kartı
├── planning_reports_ui.py   # Lojistik Takvimi, KPI/Hareketsiz & Dönemsel Raporlar
├── polish_ui.py             # Canlı 81 İl Filo Radarı, Net Kâr & Çöp Kutusu
├── polish_core.py           # KDV'li PDF Fatura, 4'lü Toplu Etiket & Kârlılık motoru
├── smart_ui.py              # Kurye Dijital İmza, Akıllı Dağıtım & Desi Hesaplayıcı
├── enterprise.py            # Sefer/Manifesto, Kurumsal Cari, COD & Hasar/İade motoru
├── enterprise_ui.py         # Kurumsal modüller masaüstü arayüzü
├── analytics.py             # Yerel gecikme tahmini, SLA karnesi, Akıllı Arama & raporlar
├── database.py              # SQLite WAL, UNIQUE INDEX, RBAC, PBKDF2 & CRUD katmanı
├── fast_cache.py            # 60 sn TTL RAM önbelleği, yerel takip geçmişi & health servisi
├── cities_tr.py             # 01 Adana–81 Düzce koordinat, bölge, aktarma & Haversine
├── turkey_map.py            # Gerçek 81 il GeoJSON Matplotlib harita motoru
├── assets_manager.py        # 23 yerel PNG lojistik illüstrasyonu & ikon üreticisi
├── reports.py               # PDF Etiket, İmzalı Tutanak, Yönetici Özeti & Excel/CSV
├── demo_data.py             # 81 il gerçekçi 60 günlük demo veri üreticisi
├── scanner.py               # OpenCV masaüstü kamera barkod/QR okuyucu
├── web_app/
│   ├── server.py            # FastAPI REST API + 0ms health + RBAC + PDF/Excel uçları
│   └── static/
│       ├── index.html       # 0ms Portal + PWA ana kabuk
│       ├── style.css        # Copper & Obsidian Koyu/Açık tema + 1:1 masaüstü stilleri
│       ├── app.js           # Çekirdek PWA istemci, SWR/prefetch, Radar & Hızlı Okut-Geç
│       ├── desktop_pages.js # 11 kurumsal ekran + 81 il SVG rota haritası & SVG grafikler
│       └── sw.js            # Offline-ready PWA Service Worker
├── assets/                  # 23 yerel PNG görsel + turkey_provinces.geojson
├── Dockerfile               # Render / Docker üretim imajı (Python 3.12-slim)
├── render.yaml              # Tek tıkla Render Blueprint tanımı (KRG_HIDE_ADMIN=1)
├── requirements-web.txt     # Web/Docker bağımlılıkları
├── requirements.txt         # Tam masaüstü + web bağımlılıkları
├── start_web.bat            # Windows tek tıkla yerel web başlatıcı
├── build_exe.bat            # PyInstaller Windows .exe paketleyici
└── .github/workflows/
    └── keepalive.yml        # 10 dakikalık otomatik Render keep-alive iş akışı
```

---

## 🚀 Kurulum ve Çalıştırma

### 1. Web & Mobil PWA (Yerel — Admin Paneli Açık)
```bash
git clone https://github.com/yekaragoz/karagoz-express-kargo.git
cd karagoz-express-kargo
pip install -r requirements-web.txt
python -m uvicorn web_app.server:app --host 127.0.0.1 --port 8000 --reload
```
Windows üzerinde tek tıkla başlatmak için `start_web.bat` dosyasını çalıştırabilirsiniz → `http://127.0.0.1:8000`

### 2. Windows Masaüstü Uygulaması (CustomTkinter)
```bash
pip install -r requirements.txt
python main.py
```
Windows dağıtım paketi (`.exe`) oluşturmak için `build_exe.bat` dosyasını çalıştırabilirsiniz.

### 3. Docker ile Çalıştırma
```bash
docker build -t karagoz-express-kargo .
docker run -p 8000:8000 -e KRG_ENABLE_DEMO=1 -e KRG_HIDE_ADMIN=1 karagoz-express-kargo
```

### 4. Render.com Tek Tıkla Deploy
[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/yekaragoz/karagoz-express-kargo)

---

## ⚙️ Ortam Değişkenleri

| Değişken | Varsayılan | Açıklama |
|---|---|---|
| `KRG_SECRET_KEY` | Otomatik üretilir | HMAC-SHA256 oturum imzalama anahtarı |
| `KRG_ENABLE_DEMO` | `0` (`render.yaml`: `1`) | 3 rollü şifresiz Vitrin Demo girişini açar |
| `KRG_HIDE_ADMIN` | `0` (`render.yaml`: `1`) | `1` iken Admin Panelini gizler ve `/api/admin/*` uçlarını `403` ile kapatır (`RENDER` ortamında otomatik aktiftir) |
| `KRG_DB_PATH` | `kargo_takip.db` | Özel SQLite veritabanı dosya yolu |
| `KRG_CORS_ORIGINS` | `*` | İzin verilen CORS kaynakları (virgülle ayrılmış) |

---

## 👤 Geliştirici

**Yusuf Efe Karagöz** — [github.com/yekaragoz](https://github.com/yekaragoz)
