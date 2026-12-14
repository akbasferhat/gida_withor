"""Konum tazeliği kararı (Frappe'den bağımsız, test edilebilir)."""

from __future__ import annotations

from .models import VehiclePosition

DEFAULT_STALE_THRESHOLD_SECONDS = 300

STATUS_LIVE = "Canlı"
STATUS_STALE = "Eski"
STATUS_NONE = "Konum yok"


def position_status(pos: VehiclePosition, threshold_seconds: int = DEFAULT_STALE_THRESHOLD_SECONDS) -> str:
	"""Konum yok / Eski / Canlı.

	- source "none" ya da lat/lng null → Konum yok
	- source "history" → Eski (son 24 saatteki kayıtlı konum, canlı değil)
	- ageSeconds bilinmiyor ya da eşiği aşıyor → Eski
	- aksi halde → Canlı
	"""
	if not pos.has_location:
		return STATUS_NONE
	if pos.source == "history":
		return STATUS_STALE
	if pos.age_seconds is None or pos.age_seconds > threshold_seconds:
		return STATUS_STALE
	return STATUS_LIVE
