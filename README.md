# 🚚 Karagöz Express Lojistik — 81 İl Kargo Takip & Kurumsal Yönetim Platformu

**Geliştirici:** Yusuf Efe Karagöz  
**Sürüm:** 5.0 (Masaüstü CustomTkinter + Web & Mobil PWA — FastAPI / Docker / Render)

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/yekaragoz/karagoz-express-kargo)

Türkiye'nin **01 Adana'dan 81 Düzce'ye tamamını** gerçek enlem–boylam koordinatları ve gerçek **81 il GeoJSON sınırlarıyla** yöneten; hem **Windows Masaüstü (CustomTkinter)** hem de **Web & Mobil PWA (FastAPI + Uvicorn)** olarak çalışan uçtan uca lojistik ve kargo yönetim sistemidir.

---

## ⚡ Saliselik Performans & Cold-Start Mimarisi

- **0ms İlk Ekran & `/api/health` Uyanık Tutma:** Açılışta sunucu yanıtı beklenmeden kargo takip sorgu kutusu ve arayüz anında ekrana basılır. Veritabanına dokunmayan `GET` / `HEAD /api/health` uç noktası (`200 OK`) hem frontend tarafından 10 dakikada bir hem de `.github/workflows/keepalive.yml` üzerinden sessizce pinglenir.
- **`UNIQUE INDEX` + 60 sn TTL Bellek İçi RAM Önbelleği (`fast_cache.py`):** `kargolar(takip_no)` ve `kargolar(UPPER(takip_no))` benzersiz indeksleri + 60 saniye TTL'li thread-safe LRU önbelleği sayesinde tekrarlanan takip sorguları SQLite'a gitmeden **<0.1 ms** içinde RAM'den yanıtlanır; veri yazıldığında otomatik geçersizleştirilir.
- **`localStorage` + Stale-While-Revalidate + Debounced Prefetch:** Son aranan takip numaraları ve özetleri cihazda saklanır; tekrar açılışta 0ms'de ekrana basılırken arka planda güncel durum doğrulanır. Takip numarası yazılırken/yapıştırılırken `Sorgula`'ya basmadan önce arka planda ön yükleme yapılır.
- **Dinamik Tembel Yükleme (Lazy Loading):** 81 il GeoJSON haritası, PDF/barkod/QR raporlayıcılar (`reportlab`, `openpyxl`, `qrcode`, `matplotlib`) yalnızca kullanıcı ilgili ekrana veya indirme işlemine tıkladığında dinamik yüklenir.

---

## 🧩 Modüller ve Özellikler

| Modül | Açıklama |
|---|---|
| **0ms Açık Kargo Takip & 81 İl Haritası** | Giriş yapmadan güvenli kargo durumu, ilerleme çubuğu, durak zinciri, zaman çizelgesi ve gerçek GeoJSON 81 il rota haritası |
| **3 Rollü Yetkilendirme & Güvenlik** | Yönetici, Şube Personeli ve Kurye rolleri; tuzlanmış `PBKDF2-HMAC-SHA256` parola, 5 hatalı giriş kilidi, güvenlik sorusuyla kurtarma, `HMAC-SHA256` token ve 3 rollü şifresiz **Vitrin Demo Modu** |
| **Canlı Filo Radarı & Rota Simülasyonu** | Tüm aktif kargoların 81 il haritasında canlı yoğunluğu, gecikme vurgusu ve duraklar arası adım adım simülasyon |
| **Operasyon, Akıllı Arama & Hızlı Okut-Geç** | Doğal Türkçe sorgular (*"Ankara çıkışlı gecikmiş kargolar"*, *"soğuk zincir"*), seri barkod kabul/sevkiyat istasyonu, 4'lü toplu etiket ve %20 KDV'li PDF fatura |
| **Kurye Paneli (Dijital İmza + PIN)** | Soğuk zincir/ekspres/ilçe öncelikli **Akıllı Dağıtım Sırası**, 4 haneli teslim kodu doğrulaması, HTML5/Canvas **Dijital İmza** ve imzalı PDF Teslimat Tutanağı |
| **Kurumsal Modüller** | Sefer & Manifesto (toplu güncelleme + PDF Manifesto), Kurumsal Müşteri Carisi (indirimli tarife + tahsilat + PDF Ekstre), Kapıda Ödeme (COD) Mutabakatı, 2. Dağıtım / Tek Tıkla İade / Hasar-Tazminat |
| **Yerel Analitik & Raporlama** | Gecikme riski tahmini, 60 günlük trend, Şube & Kurye SLA Performans Karnesi, Net Kâr analizi, KPI hedefleri, Hareketsiz Kargo Dedektörü, Yönetici Özeti PDF, Excel & CSV dışa aktarım |
| **Şube, Filo & Admin Paneli** | 81 il şube/aktarma ağı, araç kapasite/bakım koruması, muayene/sigorta takvimi, denetim kayıtları, müşteri SMS/e-posta taslakları, çöp kutusu (geri alma) ve otomatik SQLite yedekleme |

---

## 🚀 Kurulum ve Çalıştırma

### 1. Web & Mobil PWA Modu (Yerel)
```bash
pip install -r requirements-web.txt
python -m uvicorn web_app.server:app --host 0.0.0.0 --port 8000 --reload
```
Windows üzerinde tek tıkla başlatmak için `start_web.bat` dosyasını çalıştırabilirsiniz → `http://localhost:8000`

### 2. Masaüstü Modu (Windows CustomTkinter)
```bash
pip install -r requirements.txt
python main.py
```
Tek dosya klasör dağıtımı (`.exe`) oluşturmak için `build_exe.bat` dosyasını çalıştırabilirsiniz.

### 3. Render.com Bulut Deploy (Docker)
Depo kökündeki `Dockerfile` ve `render.yaml` ile Render üzerinde **Blueprint (New → Blueprint)** seçilerek tek tıkla ücretsiz olarak yayınlanabilir:
- **Health Check:** `/api/health` (`GET` ve `HEAD` — `200 OK`)
- **Bulut Vitrin Modu:** `RENDER` ortamında zengin 60 günlük 81 il demo verisi otomatik yüklenir ve her saat başı temiz başlangıç durumuna sıfırlanır.
- **Uyanık Tutma:** Frontend 10 dk ping + `.github/workflows/keepalive.yml` (isteğe bağlı olarak GitHub repo Variables altına `RENDER_HEALTH_URL` eklenebilir).
