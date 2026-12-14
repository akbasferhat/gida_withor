app_name = "gida_withor"
app_title = "Gida Withor"
app_publisher = "Ferhat Akbaş"
app_description = "WiTHOR araç takip konumlarını ERPNext'e aktarır ve haritada gösterir"
app_email = "info@witteh.com"
app_license = "MIT"

required_apps = ["frappe/erpnext"]

# Her dakika WiTHOR'dan anlık konumları çek (Frappe zamanlayıcısının en kısa aralığı)
scheduler_events = {
	"cron": {
		"* * * * *": ["gida_withor.sync.scheduled_sync"],
	},
}

# /desk uygulama ızgarasında "Operasyon" kutucuğu (karşılama sayfası)
add_to_apps_screen = [
	{
		"name": "gida_withor",
		"logo": "/assets/gida_withor/images/operasyon.svg",
		"title": "Operasyon",
		"route": "/desk/operasyon",
		"has_permission": "gida_withor.api.has_app_permission",
	}
]

# Bayi portalı: belge eklerini göster (ERPNext v16 order.html bunu doldurmuyor) + mesajlaşma
update_website_context = ["gida_withor.portal.update_website_context"]
web_include_js = ["/assets/gida_withor/js/portal_mesaj.js"]
doctype_js = {
	"Quotation": "public/js/belge_mesaj.js",
	"Sales Order": "public/js/belge_mesaj.js",
	"Sales Invoice": "public/js/belge_mesaj.js",
	"Delivery Note": "public/js/belge_mesaj.js",
}
