"""WiTHOR Public API yanıt şemaları (tipli modeller)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Base(BaseModel):
	# API ileride alan eklerse istemci bozulmasın
	model_config = ConfigDict(extra="ignore", populate_by_name=True)


class VehiclePosition(_Base):
	"""Bir takip cihazının anlık konum satırı.

	Aynı araca birden fazla cihaz bağlıysa aynı vehicle_uikey birden fazla
	satırda gelir; satırları device_uikey ayırt eder.
	"""

	vehicle_uikey: str = Field(alias="vehicleUikey")
	name: str | None = None
	plate: str | None = None
	device_uikey: str = Field(alias="deviceUikey")
	branch_uikey: str | None = Field(default=None, alias="branchUikey")
	lat: float | None = None
	lng: float | None = None
	location_timestamp: datetime | None = Field(default=None, alias="locationTimestamp")
	age_seconds: int | None = Field(default=None, alias="ageSeconds")
	source: Literal["realtime", "history", "none"] = "none"

	@property
	def has_location(self) -> bool:
		return self.source != "none" and self.lat is not None and self.lng is not None


class PositionsData(_Base):
	total_vehicles: int = Field(alias="totalVehicles")
	vehicles: list[VehiclePosition]


class PositionsResponse(_Base):
	status: str
	data: PositionsData


class ErrorDetail(_Base):
	code: str
	message: str
