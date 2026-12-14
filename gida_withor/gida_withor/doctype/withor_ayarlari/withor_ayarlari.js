frappe.ui.form.on("WiTHOR Ayarlari", {
	refresh(frm) {
		frm.add_custom_button(__("Şimdi Senkronize Et"), () => {
			frappe.call({
				method: "gida_withor.sync.sync_now",
				freeze: true,
				freeze_message: __("WiTHOR'dan konumlar çekiliyor..."),
			}).then((r) => {
				const m = r.message || {};
				if (m.ok) {
					frappe.show_alert({ message: `${m.devices} cihaz güncellendi`, indicator: "green" });
				} else {
					frappe.msgprint({
						title: __("WiTHOR hatası"),
						indicator: "red",
						message: `<b>${m.code || ""}</b>: ${m.message || ""}<br>X-Request-Id: ${m.request_id || "-"}`,
					});
				}
				frm.reload_doc();
			});
		});
		frm.add_custom_button(__("Haritada Göster"), () => frappe.set_route("List", "Arac Konumu", "Map"));
	},
});
