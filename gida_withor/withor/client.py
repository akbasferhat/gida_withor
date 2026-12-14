"""WiTHOR Public API istemcisi.

Anahtar koda gömülmez; WITHOR_API_KEY ortam değişkeninden okunur.
Ağ hatası ve 5xx yanıtlarda üstel geri çekilmeyle yeniden dener,
401/403'te yeniden denemez. Hatalar yutulmaz: WithorAPIError olarak
code, message ve X-Request-Id ile yükseltilir.
"""

from __future__ import annotations

import logging
import os
import random
import time
from collections.abc import Callable, Iterable

import requests
from pydantic import ValidationError

from .models import ErrorDetail, PositionsResponse

DEFAULT_BASE_URL = "https://api.withor.io"
POSITIONS_PATH = "/public/v1/vehicles/positions"
API_KEY_ENV = "WITHOR_API_KEY"

logger = logging.getLogger("gida_withor.withor")


class WithorError(Exception):
	"""WiTHOR entegrasyonundaki tüm hataların tabanı."""


class WithorConfigError(WithorError):
	"""Yapılandırma eksik (ör. WITHOR_API_KEY tanımlı değil)."""


class WithorAPIError(WithorError):
	def __init__(
		self,
		status: int | None,
		code: str,
		message: str,
		request_id: str | None,
		retryable: bool = False,
	):
		self.status = status
		self.code = code
		self.message = message
		self.request_id = request_id
		self.retryable = retryable
		super().__init__(str(self))

	def __str__(self) -> str:
		return (
			f"WiTHOR API hatası (HTTP {self.status}) code={self.code} "
			f"message={self.message} X-Request-Id={self.request_id or '-'}"
		)


class WithorClient:
	def __init__(
		self,
		api_key: str | None = None,
		base_url: str = DEFAULT_BASE_URL,
		timeout: float = 15.0,
		max_retries: int = 3,
		backoff_base: float = 1.0,
		backoff_max: float = 16.0,
		session: requests.Session | None = None,
		sleep: Callable[[float], None] = time.sleep,
	):
		api_key = api_key or os.environ.get(API_KEY_ENV)
		if not api_key:
			raise WithorConfigError(f"{API_KEY_ENV} ortam değişkeni tanımlı değil.")
		self._api_key = api_key
		self.base_url = base_url.rstrip("/")
		self.timeout = timeout
		self.max_retries = max_retries
		self.backoff_base = backoff_base
		self.backoff_max = backoff_max
		self.session = session or requests.Session()
		self._sleep = sleep

	def get_positions(self, vehicle_ids: Iterable[str] | None = None) -> PositionsResponse:
		"""Anlık konumları döndürür. vehicle_ids verilirse ?vehicle=A&vehicle=B."""
		params = [("vehicle", v) for v in (vehicle_ids or [])]
		url = self.base_url + POSITIONS_PATH

		attempt = 0
		while True:
			try:
				return self._request_once(url, params)
			except WithorAPIError as e:
				if not e.retryable or attempt >= self.max_retries:
					logger.error(str(e))
					raise
				delay = self._backoff_delay(attempt)
				logger.warning("%s — %.1f sn sonra yeniden denenecek (deneme %d/%d)", e, delay, attempt + 1, self.max_retries)
				self._sleep(delay)
				attempt += 1

	def _backoff_delay(self, attempt: int) -> float:
		base = min(self.backoff_max, self.backoff_base * (2**attempt))
		return base + random.uniform(0, base * 0.1)

	def _request_once(self, url: str, params: list[tuple[str, str]]) -> PositionsResponse:
		try:
			resp = self.session.get(
				url,
				params=params,
				headers={"X-API-Key": self._api_key, "Accept": "application/json"},
				timeout=self.timeout,
			)
		except (requests.ConnectionError, requests.Timeout) as e:
			raise WithorAPIError(None, "network_error", str(e), None, retryable=True) from e

		request_id = resp.headers.get("X-Request-Id")

		if resp.status_code >= 500:
			code, message = self._parse_error(resp)
			raise WithorAPIError(resp.status_code, code, message, request_id, retryable=True)

		if resp.status_code != 200:
			code, message = self._parse_error(resp)
			raise WithorAPIError(resp.status_code, code, message, request_id, retryable=False)

		try:
			return PositionsResponse.model_validate(resp.json())
		except (ValueError, ValidationError) as e:
			raise WithorAPIError(200, "invalid_response", f"Yanıt şemaya uymuyor: {e}", request_id) from e

	@staticmethod
	def _parse_error(resp: requests.Response) -> tuple[str, str]:
		try:
			detail = ErrorDetail.model_validate(resp.json()["detail"])
			return detail.code, detail.message
		except Exception:
			return f"http_{resp.status_code}", (resp.text or "")[:300]
