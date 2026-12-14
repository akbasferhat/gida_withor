"""WiTHOR konumlarını ERPNext'e yazan zamanlanmış görev (dakikada bir)."""

from __future__ import annotations

import frappe
from frappe.utils import now_datetime

from .withor.client import WithorAPIError, WithorClient, WithorError
from .withor.freshness import DEFAULT_STALE_THRESHOLD_SECONDS, position_status
from .withor.models import VehiclePosition

DOCTYPE = "Arac Konumu"
SETTINGS = "WiTHOR Ayarlari"


def scheduled_sync():
	"""hooks.py → scheduler_events (cron: her dakika)."""
	settings = frappe.get_single(SETTINGS)
	if not settings.enabled:
		return
	sync_positions(settings)


@frappe.whitelist()
def sync_now():
	"""Ayarlar ekranındaki 'Şimdi Senkronize Et' düğmesi."""
	frappe.only_for("System Manager")
	settings = frappe.get_single(SETTINGS)
	result = sync_positions(settings)
	return result


def sync_positions(settings) -> dict:
	threshold = int(settings.stale_threshold_seconds or DEFAULT_STALE_THRESHOLD_SECONDS)
	try:
		client = WithorClient(base_url=settings.base_url or "https://api.withor.io")
		resp = client.get_positions()
	except WithorAPIError as e:
		_record_error(settings, f"[{e.code}] {e.message}", e.request_id, str(e))
		return {"ok": False, "code": e.code, "message": e.message, "request_id": e.request_id}
	except WithorError as e:
		_record_error(settings, str(e), None, str(e))
		return {"ok": False, "code": "config_error", "message": str(e)}

	synced_at = now_datetime()
	counts = {"Canlı": 0, "Eski": 0, "Konum yok": 0}
	for pos in resp.data.vehicles:
		status = position_status(pos, threshold)
		counts[status] += 1
		_upsert(pos, status, synced_at)

	settings.db_set(
		{
			"last_sync": synced_at,
			"last_error": "",
			"last_request_id": "",
			"last_result": f"{len(resp.data.vehicles)} cihaz · "
			+ ", ".join(f"{k}: {v}" for k, v in counts.items()),
		},
		update_modified=False,
	)
	frappe.db.commit()
	return {"ok": True, "devices": len(resp.data.vehicles), **counts}


def _upsert(pos: VehiclePosition, status: str, synced_at):
	values = {
		"vehicle_uikey": pos.vehicle_uikey,
		"vehicle_name": pos.name,
		"plate": pos.plate,
		"branch_uikey": pos.branch_uikey,
		"latitude": pos.lat,
		"longitude": pos.lng,
		"location_timestamp": pos.location_timestamp.replace(tzinfo=None) if pos.location_timestamp else None,
		"age_seconds": pos.age_seconds,
		"source": pos.source,
		"durum": status,
		"last_sync": synced_at,
	}
	if pos.plate:
		vehicle = frappe.db.get_value("Vehicle", {"license_plate": pos.plate}, "name") or (
			pos.plate if frappe.db.exists("Vehicle", pos.plate) else None
		)
		if vehicle:
			values["vehicle"] = vehicle

	if frappe.db.exists(DOCTYPE, pos.device_uikey):
		# Konum yoksa son bilinen koordinatı silme; yalnızca durumu güncelle
		if not pos.has_location:
			for k in ("latitude", "longitude", "location_timestamp"):
				values.pop(k)
		frappe.db.set_value(DOCTYPE, pos.device_uikey, values, update_modified=False)
	else:
		doc = frappe.get_doc({"doctype": DOCTYPE, "device_uikey": pos.device_uikey, **values})
		doc.insert(ignore_permissions=True)


def _record_error(settings, short: str, request_id: str | None, full: str):
	frappe.log_error(
		title=f"WiTHOR senkron hatası {short[:80]}",
		message=f"{full}\nX-Request-Id: {request_id or '-'}",
	)
	settings.db_set(
		{"last_error": short, "last_request_id": request_id or ""},
		update_modified=False,
	)
	frappe.db.commit()
