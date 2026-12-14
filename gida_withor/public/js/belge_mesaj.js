// Panel: satış belgelerinde "Bayi Mesajları" — okuma ve yanıtlama
frappe.provide("gida_withor");

gida_withor.bayi_mesajlari = function (frm) {
	if (frm.is_new()) return;
	frappe.call({
		method: "gida_withor.portal.mesajlar",
		args: { doctype: frm.doctype, name: frm.doc.name },
		callback(r) {
			const ms = r.message || [];
			const son = ms[ms.length - 1];
			if (son && son.sender_type === "Bayi") {
				frm.dashboard.set_headline_alert(
					__("Bayiden yanıt bekleyen mesaj var: {0}", [frappe.utils.escape_html(son.message.slice(0, 80))]),
					"orange"
				);
			}
			frm.add_custom_button(__("Bayi Mesajları ({0})", [ms.length]), () => gida_withor.mesaj_penceresi(frm, ms));
		},
	});
};

gida_withor.mesaj_penceresi = function (frm, ms) {
	const esc = frappe.utils.escape_html;
	const html = ms.length
		? ms.map((x) => `<div style="margin:0 0 10px;${x.sender_type === "Firma" ? "text-align:right" : ""}">
				<div class="text-muted small">${x.sender_type === "Bayi" ? __("Bayi") : __("Firma")} · ${esc(x.sender_name || "")} · ${frappe.datetime.str_to_user(x.creation)}</div>
				<div style="display:inline-block;padding:6px 10px;border-radius:8px;white-space:pre-wrap;text-align:left;background:${x.sender_type === "Firma" ? "var(--blue-50)" : "var(--gray-100)"}">${esc(x.message)}</div>
			</div>`).join("")
		: `<div class="text-muted">${__("Henüz mesaj yok.")}</div>`;
	const d = new frappe.ui.Dialog({
		title: __("Bayi Mesajları · {0}", [frm.doc.name]),
		fields: [
			{ fieldtype: "HTML", fieldname: "liste", options: `<div style="max-height:50vh;overflow:auto">${html}</div>` },
			{ fieldtype: "Small Text", fieldname: "mesaj", label: __("Bayiye yanıt"), description: __("Bayi bu mesajı portalda belge sayfasında görür. Panel yorumları bayiye görünmez.") },
		],
		primary_action_label: __("Gönder"),
		primary_action(v) {
			if (!v.mesaj) return;
			frappe.call({
				method: "gida_withor.portal.mesaj_gonder",
				type: "POST",
				args: { doctype: frm.doctype, name: frm.doc.name, message: v.mesaj },
				freeze: true,
				callback() {
					d.hide();
					frappe.show_alert({ message: __("Mesaj gönderildi"), indicator: "green" });
					frm.reload_doc();
				},
			});
		},
	});
	d.show();
};

// Dosya her belge türü için ayrı yüklenebilir; olayları bir kez bağla
if (!gida_withor._mesaj_bagli) {
	gida_withor._mesaj_bagli = true;
	["Quotation", "Sales Order", "Sales Invoice", "Delivery Note"].forEach((dt) =>
		frappe.ui.form.on(dt, { refresh: (frm) => gida_withor.bayi_mesajlari(frm) })
	);
}
