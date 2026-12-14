// Bayi portalı: belge sayfalarına karşılıklı mesajlaşma kutusu
(function () {
	const YOLLAR = { orders: "Sales Order", quotations: "Quotation", invoices: "Sales Invoice", shipments: "Delivery Note" };
	const m = location.pathname.match(/^\/(orders|quotations|invoices|shipments)\/([^/?#]+)\/?$/);
	if (!m || typeof frappe === "undefined" || frappe.session?.user === "Guest") return;
	const doctype = YOLLAR[m[1]];
	const name = decodeURIComponent(m[2]);
	const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
	const zaman = (s) => {
		try {
			return new Date(s.replace(" ", "T")).toLocaleString("tr-TR", { dateStyle: "short", timeStyle: "short" });
		} catch (e) {
			return s;
		}
	};

	function kur() {
		// Yalnızca belge gerçekten açıldıysa (izin/hata sayfasında değil)
		if (!document.querySelector(".indicator-container, .order-items, .order-item-table")) return;
		const hedef = document.querySelector(".page_content") || document.querySelector("main") || document.body;
		const kutu = document.createElement("div");
		kutu.className = "gw-mesaj mt-5";
		kutu.innerHTML = `
			<style>
				.gw-mesaj h6{font-weight:600;margin-bottom:12px}
				.gw-liste{display:flex;flex-direction:column;gap:8px;margin-bottom:12px}
				.gw-m{max-width:80%;padding:8px 12px;border-radius:10px;background:var(--gray-100,#f3f4f6)}
				.gw-m.bayi{align-self:flex-end;background:var(--blue-50,#eff6ff)}
				.gw-m .ust{font-size:11px;color:var(--text-muted,#6b7280);margin-bottom:2px}
				.gw-m .icerik{white-space:pre-wrap;word-break:break-word}
				.gw-bos{color:var(--text-muted,#6b7280);font-size:13px}
			</style>
			<h6>Mesajlar</h6>
			<div class="gw-liste"><div class="gw-bos">Yükleniyor…</div></div>
			<textarea class="form-control gw-metin" rows="3" maxlength="2000" placeholder="Bu belgeyle ilgili mesajınızı yazın"></textarea>
			<div class="mt-2 text-right"><button class="btn btn-primary btn-sm gw-gonder">Gönder</button></div>`;
		hedef.appendChild(kutu);
		const liste = kutu.querySelector(".gw-liste");
		const metin = kutu.querySelector(".gw-metin");
		const btn = kutu.querySelector(".gw-gonder");

		function yukle() {
			frappe.call({
				method: "gida_withor.portal.mesajlar",
				args: { doctype, name },
				callback(r) {
					const ms = r.message || [];
					liste.innerHTML = ms.length
						? ms.map((x) => `<div class="gw-m ${x.sender_type === "Bayi" ? "bayi" : ""}">
							<div class="ust">${x.sender_type === "Bayi" ? esc(x.sender_name) : "Albayrak Gıda"} · ${esc(zaman(x.creation))}</div>
							<div class="icerik">${esc(x.message)}</div></div>`).join("")
						: '<div class="gw-bos">Henüz mesaj yok. Sorunuzu buradan iletebilirsiniz.</div>';
				},
			});
		}

		btn.addEventListener("click", () => {
			const v = metin.value.trim();
			if (!v) return;
			btn.disabled = true;
			frappe.call({
				method: "gida_withor.portal.mesaj_gonder",
				type: "POST",
				args: { doctype, name, message: v },
				callback() {
					metin.value = "";
					yukle();
				},
				always() {
					btn.disabled = false;
				},
			});
		});
		yukle();
	}

	if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", kur);
	else kur();
})();
