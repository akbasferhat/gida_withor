// Araç Haritası: WiTHOR konumları, otomatik yenileme, zoom/konum korunur
const YENILEME_SN = 30;
const RENK = { "Canlı": "#16a34a", "Eski": "#d97706", "Konum yok": "#6b7280" };
const KAYNAK = { realtime: "Canlı veri", history: "Son 24 saatteki kayıt (canlı değil)", none: "Konum yok" };
const GORUNUM_ANAHTARI = "gida_withor_harita_gorunum";

frappe.pages["arac-haritasi"].on_page_load = function (wrapper) {
	wrapper.arac_haritasi = new AracHaritasi(wrapper);
};

frappe.pages["arac-haritasi"].on_page_show = function (wrapper) {
	const h = wrapper.arac_haritasi;
	if (!h) return;
	h.baslat_zamanlayici();
	if (frappe.route_options && frappe.route_options.arac) {
		h.odaklan_istegi = frappe.route_options.arac;
		frappe.route_options = null;
		h.yenile();
	}
};

frappe.pages["arac-haritasi"].on_page_hide = function (wrapper) {
	wrapper.arac_haritasi && wrapper.arac_haritasi.durdur_zamanlayici();
};

class AracHaritasi {
	constructor(wrapper) {
		this.page = frappe.ui.make_app_page({ parent: wrapper, title: __("Araç Haritası"), single_column: true });
		this.markerlar = {};
		this.ilk_yukleme = true;
		this.kurulum();
		frappe.require(["leaflet.bundle.js", "leaflet.bundle.css"], () => {
			this.harita_olustur();
			this.yenile();
			this.baslat_zamanlayici();
		});
	}

	kurulum() {
		this.page.set_secondary_action(__("Tümünü Göster"), () => this.tumunu_goster());
		this.page.add_inner_button(__("Liste"), () => frappe.set_route("List", "Arac Konumu"));
		this.page.add_inner_button(__("Ayarlar"), () => frappe.set_route("Form", "WiTHOR Ayarlari"));

		$(`<style>
			.ah-wrap{display:flex;gap:12px;height:calc(100vh - 190px);min-height:420px}
			.ah-map{flex:1;border-radius:8px;border:1px solid var(--border-color);z-index:0}
			.ah-side{width:280px;overflow:auto;border:1px solid var(--border-color);border-radius:8px;background:var(--card-bg)}
			.ah-item{padding:10px 12px;border-bottom:1px solid var(--border-color);cursor:pointer}
			.ah-item:hover{background:var(--fg-hover-color)}
			.ah-item .p{font-weight:600}
			.ah-item .m{font-size:12px;color:var(--text-muted)}
			.ah-dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px}
			.ah-bar{font-size:12px;color:var(--text-muted);margin:0 0 8px}
			.ah-bar .err{color:var(--red-600)}
			.ah-pin{display:inline-flex;width:max-content;align-items:center;gap:4px;background:#fff;border:2px solid;border-radius:12px;
				padding:1px 7px;font:600 11px/16px var(--font-stack);white-space:nowrap;box-shadow:0 1px 3px rgba(0,0,0,.25)}
			.ah-pop td{padding:2px 8px 2px 0;vertical-align:top}
			.ah-pop td:first-child{color:#6b7280}
			@media (max-width:768px){.ah-wrap{flex-direction:column;height:auto}.ah-map{height:60vh}.ah-side{width:auto;max-height:40vh}}
		</style>`).appendTo(this.page.main);
		this.$bar = $('<div class="ah-bar"></div>').appendTo(this.page.main);
		const $wrap = $('<div class="ah-wrap"></div>').appendTo(this.page.main);
		this.map_id = "ah-map-" + frappe.utils.get_random(6);
		$(`<div class="ah-map" id="${this.map_id}"></div>`).appendTo($wrap);
		this.$side = $('<div class="ah-side"></div>').appendTo($wrap);
	}

	harita_olustur() {
		const d = frappe.utils.map_defaults;
		L.Icon.Default.imagePath = d.image_path;
		this.map = L.map(this.map_id).setView([41.0, 27.5], 9);
		L.tileLayer(d.tiles.default_tile.url, d.tiles.default_tile.options).addTo(this.map);
		L.control.scale().addTo(this.map);

		// Kullanıcının son zoom/konumu (bu tarayıcıda) korunur
		try {
			const v = JSON.parse(localStorage.getItem(GORUNUM_ANAHTARI) || "null");
			if (v) {
				this.map.setView([v.lat, v.lng], v.zoom);
				this.ilk_yukleme = false;
			}
		} catch (e) {}
		this.map.on("moveend", () => {
			const c = this.map.getCenter();
			try {
				localStorage.setItem(GORUNUM_ANAHTARI, JSON.stringify({ lat: c.lat, lng: c.lng, zoom: this.map.getZoom() }));
			} catch (e) {}
		});
		// Sayfa gizliyken boyut değişirse haritayı düzelt
		setTimeout(() => this.map.invalidateSize(), 300);
	}

	baslat_zamanlayici() {
		if (this.timer || !this.map) return;
		this.timer = setInterval(() => {
			if (!document.hidden) this.yenile();
		}, YENILEME_SN * 1000);
	}

	durdur_zamanlayici() {
		clearInterval(this.timer);
		this.timer = null;
	}

	async yenile() {
		if (!this.map || this.yukleniyor) return;
		this.yukleniyor = true;
		try {
			const r = await frappe.call({ method: "gida_withor.api.get_positions" });
			this.veri = r.message;
			this.ciz();
		} catch (e) {
			this.$bar.html(`<span class="err">${__("Konumlar alınamadı. Sayfa {0} sn sonra tekrar deneyecek.", [YENILEME_SN])}</span>`);
		} finally {
			this.yukleniyor = false;
		}
	}

	ciz() {
		const { vehicles, last_sync, last_error, last_request_id, can_sync } = this.veri;
		if (can_sync && !this.sync_btn) {
			this.sync_btn = this.page.set_primary_action(__("Şimdi Senkronize Et"), async () => {
				const r = await frappe.call({ method: "gida_withor.sync.sync_now", freeze: true });
				const m = r.message || {};
				if (m.ok) frappe.show_alert({ message: __("{0} cihaz güncellendi", [m.devices]), indicator: "green" });
				else frappe.msgprint(`${m.code}: ${m.message}<br>X-Request-Id: ${m.request_id || "-"}`, __("WiTHOR hatası"));
				this.yenile();
			});
		}

		let bar = `${__("Son senkron")}: ${last_sync ? this.zaman(last_sync) : "-"} · ${__("Harita her {0} sn kendini yeniler", [YENILEME_SN])}`;
		if (last_error) bar += ` · <span class="err">${__("Son hata")}: ${frappe.utils.escape_html(last_error)} (X-Request-Id: ${last_request_id || "-"})</span>`;
		this.$bar.html(bar);

		const gorulen = new Set();
		const konumlu = [];
		for (const v of vehicles) {
			gorulen.add(v.name);
			const var_mi = v.durum !== "Konum yok" && (v.latitude || v.longitude);
			let m = this.markerlar[v.name];
			if (!var_mi) {
				// Konum yok: araç silinmez, haritadan pin kaldırılır, listede gri görünür
				if (m) {
					this.map.removeLayer(m);
					delete this.markerlar[v.name];
				}
				continue;
			}
			const ll = [v.latitude, v.longitude];
			konumlu.push(ll);
			const ikon = L.divIcon({
				className: "",
				html: `<div class="ah-pin" style="border-color:${RENK[v.durum]};color:${RENK[v.durum]}">
					<span class="ah-dot" style="background:${RENK[v.durum]};margin:0"></span>${frappe.utils.escape_html(v.plate || v.vehicle_name || "?")}</div>`,
				iconSize: null,
				iconAnchor: [10, 10],
			});
			if (!m) {
				m = L.marker(ll, { icon: ikon }).addTo(this.map);
				m.bindPopup("", { minWidth: 240 });
				m.bindTooltip("", { direction: "top", offset: [20, -10] });
				this.markerlar[v.name] = m;
			} else {
				m.setLatLng(ll);
				m.setIcon(ikon);
			}
			m.setTooltipContent(`${frappe.utils.escape_html(v.vehicle_name || "")} · ${__(v.durum)} · ${this.yas(v)}`);
			m.setPopupContent(this.popup(v)); // açık popup açık kalır
		}
		for (const k of Object.keys(this.markerlar)) {
			if (!gorulen.has(k)) {
				this.map.removeLayer(this.markerlar[k]);
				delete this.markerlar[k];
			}
		}

		this.liste(vehicles);

		// Sadece ilk açılışta tüm araçlara sığdır; sonra kullanıcının zoom'una dokunma
		if (this.ilk_yukleme && konumlu.length) {
			this.map.fitBounds(konumlu, { padding: [40, 40], maxZoom: 14 });
			this.ilk_yukleme = false;
		}
		if (this.odaklan_istegi) {
			this.odaklan(this.odaklan_istegi);
			this.odaklan_istegi = null;
		}
	}

	liste(vehicles) {
		const sira = { "Canlı": 0, "Eski": 1, "Konum yok": 2 };
		const s = [...vehicles].sort((a, b) => sira[a.durum] - sira[b.durum] || (a.plate || "").localeCompare(b.plate || ""));
		this.$side.html(
			s.map((v) => `<div class="ah-item" data-name="${v.name}">
				<div class="p"><span class="ah-dot" style="background:${RENK[v.durum]}"></span>${frappe.utils.escape_html(v.plate || "-")}</div>
				<div class="m">${frappe.utils.escape_html(v.vehicle_name || "")}</div>
				<div class="m">${__(v.durum)}${v.durum !== "Konum yok" ? " · " + this.yas(v) : ""}${v.vehicle ? "" : " · " + __("eşleşmemiş")}</div>
			</div>`).join("") || `<div class="ah-item m">${__("Araç yok")}</div>`
		);
		this.$side.find(".ah-item[data-name]").on("click", (e) => this.odaklan($(e.currentTarget).data("name")));
	}

	odaklan(name) {
		const m = this.markerlar[name];
		if (m) {
			this.map.setView(m.getLatLng(), Math.max(this.map.getZoom(), 15));
			m.openPopup();
		} else {
			frappe.set_route("Form", "Arac Konumu", name);
		}
	}

	popup(v) {
		const esc = frappe.utils.escape_html;
		const arac = v.vehicle
			? `<a href="/desk/vehicle/${encodeURIComponent(v.vehicle)}">${esc(v.vehicle)}</a>`
			: `<a href="/desk/arac-konumu/${encodeURIComponent(v.name)}">${__("Eşleştir")}</a>`;
		return `<div class="ah-pop">
			<div style="font-weight:600;font-size:14px;margin-bottom:4px">${esc(v.plate || "-")}</div>
			<table>
				<tr><td>${__("Araç")}</td><td>${esc(v.vehicle_name || "-")}</td></tr>
				<tr><td>${__("Durum")}</td><td style="color:${RENK[v.durum]};font-weight:600">${__(v.durum)}</td></tr>
				<tr><td>${__("Kaynak")}</td><td>${__(KAYNAK[v.source] || v.source)}</td></tr>
				<tr><td>${__("Konum zamanı")}</td><td>${v.location_timestamp ? this.zaman(v.location_timestamp) : "-"}</td></tr>
				<tr><td>${__("Konum yaşı")}</td><td>${this.yas(v)}</td></tr>
				<tr><td>${__("ERPNext aracı")}</td><td>${arac}</td></tr>
			</table>
			<div style="margin-top:6px">
				<a href="/desk/arac-konumu/${encodeURIComponent(v.name)}">${__("Kayıt")}</a> ·
				<a target="_blank" rel="noopener" href="https://www.google.com/maps/dir/?api=1&destination=${v.latitude},${v.longitude}">${__("Yol tarifi")}</a>
			</div>
		</div>`;
	}

	zaman(ts) {
		try {
			return frappe.datetime.str_to_user(frappe.datetime.convert_to_user_tz(ts));
		} catch (e) {
			return frappe.datetime.str_to_user(ts);
		}
	}

	yas(v) {
		// Konum yaşı = senkron anındaki yaş + senkrondan bu yana geçen süre
		if (v.age_seconds == null || !v.last_sync) return "-";
		const gecen = Math.max(0, (moment(this.veri.server_now) - moment(v.last_sync)) / 1000);
		const sn = Math.round(v.age_seconds + gecen);
		if (sn < 60) return __("{0} sn önce", [sn]);
		if (sn < 3600) return __("{0} dk önce", [Math.floor(sn / 60)]);
		if (sn < 86400) return __("{0} sa önce", [Math.floor(sn / 3600)]);
		return __("{0} gün önce", [Math.floor(sn / 86400)]);
	}

	tumunu_goster() {
		const ll = Object.values(this.markerlar).map((m) => m.getLatLng());
		if (ll.length) this.map.fitBounds(ll, { padding: [40, 40], maxZoom: 14 });
	}
}
