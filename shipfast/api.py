from __future__ import annotations

import datetime as dt
import time

import requests

RETRYABLE_STATUSES = {429, 500, 502, 503, 504}


class ApiError(Exception):
    def __init__(self, status, message=""):
        super().__init__(f"API error {status}: {message}")
        self.status = status


class ApiClient:
    def __init__(self, base_url, api_key, timeout=2.0, max_retries=4, backoff=0.5, sleep=time.sleep):
        self.base_url = base_url
        self.api_key = api_key
        self.timeout = timeout
        self.max_retries = max_retries
        self.backoff = backoff
        self.sleep = sleep
        self.rates_cache = {}

    def get_json(self, path, params=None):
        url = self.base_url + path
        headers = {"X-API-Key": self.api_key}
        attempt = 0
        while True:
            try:
                response = requests.get(url, headers=headers, params=params, timeout=self.timeout)
            except (requests.Timeout, requests.ConnectionError):
                if attempt >= self.max_retries:
                    raise ApiError(None, "timeout or connection error")
                self.sleep(self.backoff * (2 ** attempt))
                attempt += 1
                continue

            if response.status_code == 200:
                return response.json()

            if response.status_code in RETRYABLE_STATUSES:
                if attempt >= self.max_retries:
                    raise ApiError(response.status_code, "too many retries")
                retry_after = response.headers.get("Retry-After")
                if retry_after is not None:
                    wait_seconds = float(retry_after)
                else:
                    wait_seconds = self.backoff * (2 ** attempt)
                self.sleep(wait_seconds)
                attempt += 1
                continue

            raise ApiError(response.status_code, "request failed")

    def get_rates(self, day: dt.date) -> dict:
        if day in self.rates_cache:
            return self.rates_cache[day]

        current_day = day
        for _ in range(8):
            try:
                data = self.get_json("/rates", {"date": current_day.isoformat()})
            except ApiError as error:
                if error.status == 404:
                    current_day = current_day - dt.timedelta(days=1)
                    continue
                raise
            self.rates_cache[day] = data["rates"]
            return data["rates"]

        raise ApiError(404, "no rates found in the last 7 days")

    def get_rate(self, day: dt.date, currency: str) -> float:
        if currency == "USD":
            return 1.0
        rates = self.get_rates(day)
        return float(rates[currency])

    def get_all_customers(self) -> list:
        customers = []
        page = 1
        while True:
            data = self.get_json("/customers", {"page": page})
            customers.extend(data["items"])
            if data["next_page"] is None:
                break
            page = data["next_page"]
        return customers
