frappe.listview_settings["Arac Konumu"] = {
	add_fields: ["durum"],
	get_indicator(doc) {
		const colors = { "Canlı": "green", "Eski": "orange", "Konum yok": "gray" };
		return [__(doc.durum), colors[doc.durum] || "gray", "durum,=," + doc.durum];
	},
};
