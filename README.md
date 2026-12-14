# gida_withor

WiTHOR Public API'den araçların anlık konumunu çeken Frappe/ERPNext uygulaması.

- **Arac Konumu**: her takip cihazı (deviceUikey) için bir kayıt; harita görünümü `/desk/arac-konumu/view/map`
- **WiTHOR Ayarlari**: senkron aç/kapa, eski konum eşiği (varsayılan 300 sn), son hata ve X-Request-Id
- Zamanlayıcı: her dakika (`gida_withor.sync.scheduled_sync`)
- API anahtarı: `WITHOR_API_KEY` ortam değişkeni (koda/veritabanına yazılmaz)

Durum kuralları: `source=none` ya da lat/lng null → **Konum yok** (araç silinmez, son bilinen koordinat korunur);
`source=history` → **Eski**; `ageSeconds` eşik üstü ya da null → **Eski**; aksi halde **Canlı**.

Hatalar yutulmaz: code, message ve X-Request-Id Error Log'a ve ayarlar ekranına yazılır, mevcut kayıtlar silinmez.
Ağ hatası/5xx: üstel geri çekilmeyle 3 deneme; 401/403: yeniden deneme yok.

Testler (Frappe gerektirmez): `python -m unittest discover -s tests`
