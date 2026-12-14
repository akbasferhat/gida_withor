frappe.ui.form.on("Arac Konumu", {
	refresh(frm) {
		frm.add_custom_button(__("Haritada Göster"), () =>
			frappe.set_route("arac-haritasi", { arac: frm.doc.name })
		);
		if (!frm.doc.vehicle && frm.doc.plate) {
			frm.add_custom_button(__("ERPNext Araç Kaydı Oluştur"), () => {
				frappe.new_doc("Vehicle", { license_plate: frm.doc.plate, model: frm.doc.vehicle_name });
			});
		}
	},
});
