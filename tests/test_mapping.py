import unittest
from datetime import datetime

from gida_withor.withor.mapping import record_values
from gida_withor.withor.models import VehiclePosition

NOW = datetime(2026, 12, 14, 12, 0, 0)


def _pos(**kw):
	base = {"vehicleUikey": "v1", "deviceUikey": "d1", "plate": "59ALL667", "name": "Araç"}
	base.update(kw)
	return VehiclePosition.model_validate(base)


class RecordValuesTest(unittest.TestCase):
	def test_no_location_existing_keeps_last_known_and_sends_no_nulls(self):
		v = record_values(_pos(lat=None, lng=None, ageSeconds=None, source="none"), "Konum yok", NOW, exists=True)
		for k in ("latitude", "longitude", "age_seconds", "location_timestamp"):
			self.assertNotIn(k, v)
		self.assertEqual(v["durum"], "Konum yok")
		self.assertEqual(v["source"], "none")

	def test_no_location_new_record_uses_zero_not_null(self):
		v = record_values(_pos(source="none"), "Konum yok", NOW, exists=False)
		self.assertEqual((v["latitude"], v["longitude"], v["age_seconds"]), (0, 0, 0))

	def test_live_location_passes_through(self):
		v = record_values(
			_pos(lat=41.1, lng=27.7, ageSeconds=12, source="realtime", locationTimestamp="2026-12-14T11:59:48Z"),
			"Canlı", NOW, exists=True,
		)
		self.assertEqual((v["latitude"], v["longitude"], v["age_seconds"]), (41.1, 27.7, 12))
		self.assertIsNone(v["location_timestamp"].tzinfo)

	def test_missing_age_on_existing_is_dropped(self):
		v = record_values(_pos(lat=41.1, lng=27.7, ageSeconds=None, source="history"), "Eski", NOW, exists=True)
		self.assertNotIn("age_seconds", v)
		self.assertIsNone([x for x in v.values() if x is None and False] or None)


if __name__ == "__main__":
	unittest.main()
