"""WiTHOR istemcisi birim testleri — yalnızca mock yanıtlar, gerçek anahtar yok."""

import os
import unittest
from unittest import mock

import requests

from gida_withor.withor.client import (
	API_KEY_ENV,
	WithorAPIError,
	WithorClient,
	WithorConfigError,
)
from gida_withor.withor.freshness import STATUS_LIVE, STATUS_NONE, STATUS_STALE, position_status
from gida_withor.withor.models import VehiclePosition

FAKE_KEY = "test-key-not-real"

OK_BODY = {
	"status": "success",
	"data": {
		"totalVehicles": 3,
		"vehicles": [
			{
				"vehicleUikey": "veh-1",
				"name": "Kamyon 1",
				"plate": "59 ABC 123",
				"deviceUikey": "dev-1",
				"branchUikey": "br-1",
				"lat": 41.01,
				"lng": 28.97,
				"locationTimestamp": "2026-12-14T10:15:00Z",
				"ageSeconds": 42,
				"source": "realtime",
			},
			{
				# aynı araca bağlı ikinci cihaz
				"vehicleUikey": "veh-1",
				"name": "Kamyon 1",
				"plate": "59 ABC 123",
				"deviceUikey": "dev-2",
				"branchUikey": "br-1",
				"lat": 41.02,
				"lng": 28.98,
				"locationTimestamp": "2026-12-14T09:00:00Z",
				"ageSeconds": 4542,
				"source": "history",
			},
			{
				# konumu olmayan araç listeden çıkmaz
				"vehicleUikey": "veh-2",
				"name": None,
				"plate": None,
				"deviceUikey": "dev-3",
				"branchUikey": None,
				"lat": None,
				"lng": None,
				"locationTimestamp": None,
				"ageSeconds": None,
				"source": "none",
				"yeniAlan": "ileride eklenen alan yok sayılır",
			},
		],
	},
}


def fake_response(status=200, body=None, request_id="req-123", text=None):
	r = mock.Mock(spec=requests.Response)
	r.status_code = status
	r.headers = {"X-Request-Id": request_id} if request_id else {}
	if body is None and text is not None:
		r.json.side_effect = ValueError("not json")
	else:
		r.json.return_value = body
	r.text = text if text is not None else ""
	return r


def make_client(session, **kw):
	return WithorClient(api_key=FAKE_KEY, session=session, sleep=lambda s: None, **kw)


class TestConfig(unittest.TestCase):
	def test_missing_env_key_raises(self):
		with mock.patch.dict(os.environ, {}, clear=True):
			with self.assertRaises(WithorConfigError):
				WithorClient()

	def test_key_read_from_env_and_sent_as_header(self):
		session = mock.Mock()
		session.get.return_value = fake_response(body=OK_BODY)
		with mock.patch.dict(os.environ, {API_KEY_ENV: FAKE_KEY}, clear=True):
			client = WithorClient(session=session, sleep=lambda s: None)
		client.get_positions()
		headers = session.get.call_args.kwargs["headers"]
		self.assertEqual(headers["X-API-Key"], FAKE_KEY)


class TestSuccess(unittest.TestCase):
	def test_parses_typed_model(self):
		session = mock.Mock()
		session.get.return_value = fake_response(body=OK_BODY)
		resp = make_client(session).get_positions()
		self.assertEqual(resp.data.total_vehicles, 3)
		v = resp.data.vehicles
		self.assertEqual([x.device_uikey for x in v], ["dev-1", "dev-2", "dev-3"])
		self.assertEqual(v[0].vehicle_uikey, v[1].vehicle_uikey)  # çoklu cihaz
		self.assertEqual(v[0].lat, 41.01)
		self.assertIsNone(v[2].lat)
		self.assertFalse(v[2].has_location)
		self.assertEqual(v[0].location_timestamp.year, 2026)

	def test_url_and_repeated_vehicle_params(self):
		session = mock.Mock()
		session.get.return_value = fake_response(body=OK_BODY)
		make_client(session).get_positions(["A", "B"])
		args, kwargs = session.get.call_args
		self.assertEqual(args[0], "https://api.withor.io/public/v1/vehicles/positions")
		self.assertEqual(kwargs["params"], [("vehicle", "A"), ("vehicle", "B")])

	def test_no_params_when_no_vehicle_filter(self):
		session = mock.Mock()
		session.get.return_value = fake_response(body=OK_BODY)
		make_client(session).get_positions()
		self.assertEqual(session.get.call_args.kwargs["params"], [])


class TestErrors(unittest.TestCase):
	def _err(self, status, code, message="m"):
		return fake_response(status=status, body={"detail": {"code": code, "message": message}}, request_id="rid-9")

	def test_401_not_retried_and_carries_request_id(self):
		session = mock.Mock()
		session.get.return_value = self._err(401, "invalid_api_key", "Anahtar geçersiz")
		with self.assertRaises(WithorAPIError) as cm:
			make_client(session).get_positions()
		e = cm.exception
		self.assertEqual((e.status, e.code, e.message, e.request_id), (401, "invalid_api_key", "Anahtar geçersiz", "rid-9"))
		self.assertEqual(session.get.call_count, 1)
		self.assertIn("rid-9", str(e))

	def test_403_empty_scope_not_retried(self):
		session = mock.Mock()
		session.get.return_value = self._err(403, "empty_scope")
		with self.assertRaises(WithorAPIError) as cm:
			make_client(session).get_positions()
		self.assertEqual(cm.exception.code, "empty_scope")
		self.assertEqual(session.get.call_count, 1)

	def test_403_vehicle_not_authorized(self):
		session = mock.Mock()
		session.get.return_value = self._err(403, "vehicle_not_authorized")
		with self.assertRaises(WithorAPIError) as cm:
			make_client(session).get_positions(["X"])
		self.assertEqual(cm.exception.code, "vehicle_not_authorized")
		self.assertEqual(session.get.call_count, 1)

	def test_5xx_retried_with_backoff_then_success(self):
		session = mock.Mock()
		session.get.side_effect = [self._err(503, "unavailable"), self._err(502, "bad_gateway"), fake_response(body=OK_BODY)]
		delays = []
		client = WithorClient(api_key=FAKE_KEY, session=session, sleep=delays.append, backoff_base=1.0)
		resp = client.get_positions()
		self.assertEqual(resp.data.total_vehicles, 3)
		self.assertEqual(session.get.call_count, 3)
		self.assertEqual(len(delays), 2)
		self.assertLess(delays[0], delays[1])  # üstel artış

	def test_5xx_gives_up_after_max_retries_and_raises(self):
		session = mock.Mock()
		session.get.return_value = self._err(500, "internal")
		with self.assertRaises(WithorAPIError) as cm:
			make_client(session, max_retries=2).get_positions()
		self.assertEqual(session.get.call_count, 3)
		self.assertEqual(cm.exception.status, 500)

	def test_network_error_retried(self):
		session = mock.Mock()
		session.get.side_effect = [requests.ConnectionError("down"), fake_response(body=OK_BODY)]
		resp = make_client(session).get_positions()
		self.assertEqual(session.get.call_count, 2)
		self.assertEqual(len(resp.data.vehicles), 3)

	def test_non_json_error_body(self):
		session = mock.Mock()
		session.get.return_value = fake_response(status=401, body=None, text="Unauthorized")
		with self.assertRaises(WithorAPIError) as cm:
			make_client(session).get_positions()
		self.assertEqual(cm.exception.code, "http_401")

	def test_invalid_success_body_is_error_not_empty_list(self):
		session = mock.Mock()
		session.get.return_value = fake_response(body={"status": "success", "data": {}})
		with self.assertRaises(WithorAPIError) as cm:
			make_client(session).get_positions()
		self.assertEqual(cm.exception.code, "invalid_response")


class TestFreshness(unittest.TestCase):
	def _pos(self, **kw):
		base = {"vehicleUikey": "v", "deviceUikey": "d", "lat": 41.0, "lng": 29.0, "ageSeconds": 10, "source": "realtime"}
		base.update(kw)
		return VehiclePosition.model_validate(base)

	def test_live(self):
		self.assertEqual(position_status(self._pos()), STATUS_LIVE)

	def test_threshold_default_300(self):
		self.assertEqual(position_status(self._pos(ageSeconds=300)), STATUS_LIVE)
		self.assertEqual(position_status(self._pos(ageSeconds=301)), STATUS_STALE)

	def test_threshold_configurable(self):
		self.assertEqual(position_status(self._pos(ageSeconds=120), threshold_seconds=60), STATUS_STALE)

	def test_unknown_age_is_stale(self):
		self.assertEqual(position_status(self._pos(ageSeconds=None)), STATUS_STALE)

	def test_history_is_stale(self):
		self.assertEqual(position_status(self._pos(source="history", ageSeconds=5)), STATUS_STALE)

	def test_none_source_or_null_coords(self):
		self.assertEqual(position_status(self._pos(source="none", lat=None, lng=None)), STATUS_NONE)
		self.assertEqual(position_status(self._pos(lat=None)), STATUS_NONE)


if __name__ == "__main__":
	unittest.main()
