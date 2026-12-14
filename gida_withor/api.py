"""Araç Haritası sayfasının veri uçları."""

import frappe

FIELDS = [
	"name", "durum", "plate", "vehicle_name", "vehicle", "source",
	"location_timestamp", "age_seconds", "last_sync", "latitude", "longitude",
]


@frappe.whitelist()
def get_positions():
	# get_list kullanıcı izinlerine uyar
	rows = frappe.get_list("Arac Konumu", fields=FIELDS, order_by="plate asc", limit_page_length=0)
	s = frappe.get_single("WiTHOR Ayarlari")
	return {
		"vehicles": rows,
		"last_sync": s.last_sync,
		"last_error": s.last_error,
		"last_request_id": s.last_request_id,
		"server_now": frappe.utils.now(),
		"can_sync": "System Manager" in frappe.get_roles(),
	}


def has_app_permission():
	return frappe.session.user != "Guest" and frappe.get_cached_value("User", frappe.session.user, "user_type") == "System User"
