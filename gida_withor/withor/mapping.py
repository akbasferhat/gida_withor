"""API satırını 'Arac Konumu' alan değerlerine çevirir (frappe'ye bağımlı değil, test edilebilir)."""

from __future__ import annotations

from .models import VehiclePosition

# Veritabanında NOT NULL olan sayısal alanlar: None gönderilirse güncelleme düşer
_NOT_NULL_NUMERIC = ("latitude", "longitude", "age_seconds")
# Konum yoksa son bilinen değeri korunacak alanlar
_LOCATION_FIELDS = ("latitude", "longitude", "location_timestamp", "age_seconds")


def record_values(pos: VehiclePosition, status: str, synced_at, *, exists: bool) -> dict:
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
	if exists and not pos.has_location:
		# Konum yok: aracı silme, son bilinen konumu ezme; yalnızca durum/kaynak güncellenir
		for k in _LOCATION_FIELDS:
			values.pop(k, None)
	for k in _NOT_NULL_NUMERIC:
		if k in values and values[k] is None:
			if exists:
				values.pop(k)
			else:
				values[k] = 0
	return values
