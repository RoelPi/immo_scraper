"""Dolphin Anty local API client for Playwright automation."""

from __future__ import annotations

import requests
from playwright.async_api import Browser, Playwright, async_playwright


class DolphinAntyClient:
    def __init__(self, base_url: str = "http://localhost:3001", token: str | None = None):
        self.base_url = base_url.rstrip("/")
        self.token = token

    def login(self) -> dict:
        if not self.token:
            raise ValueError("Dolphin Anty API token is required (set ANTYTOKEN in .env)")

        response = requests.post(
            f"{self.base_url}/v1.0/auth/login-with-token",
            json={"token": self.token},
            headers={"Content-Type": "application/json"},
            timeout=30,
        )
        response.raise_for_status()
        return response.json()

    def start_profile(self, profile_id: str, headless: bool = False) -> dict:
        params = "automation=1"
        if headless:
            params += "&headless=1"

        response = requests.get(
            f"{self.base_url}/v1.0/browser_profiles/{profile_id}/start?{params}",
            timeout=120,
        )
        response.raise_for_status()
        data = response.json()
        if not data.get("success"):
            raise RuntimeError(f"Failed to start Dolphin Anty profile: {data}")
        return data

    def stop_profile(self, profile_id: str) -> dict:
        response = requests.get(
            f"{self.base_url}/v1.0/browser_profiles/{profile_id}/stop",
            timeout=30,
        )
        response.raise_for_status()
        return response.json()


class DolphinAntyBrowser:
    def __init__(
        self,
        profile_id: str,
        headless: bool = False,
        client: DolphinAntyClient | None = None,
    ):
        self.profile_id = profile_id
        self.headless = headless
        self.client = client or DolphinAntyClient()
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None

    async def start_playwright(self) -> Browser:
        self.client.login()
        start_data = self.client.start_profile(self.profile_id, headless=self.headless)

        automation = start_data["automation"]
        port = automation["port"]
        ws_endpoint = automation["wsEndpoint"]
        cdp_url = f"ws://127.0.0.1:{port}{ws_endpoint}"

        self._playwright = await async_playwright().start()
        try:
            self._browser = await self._playwright.chromium.connect_over_cdp(cdp_url)
        except Exception:
            await self._playwright.stop()
            self._playwright = None
            try:
                self.client.stop_profile(self.profile_id)
            except Exception:
                pass
            raise

        return self._browser

    async def close(self, playwright_browser: Browser | None = None) -> None:
        browser = playwright_browser or self._browser
        if browser is not None:
            await browser.close()

        if self._playwright is not None:
            await self._playwright.stop()
            self._playwright = None

        try:
            self.client.stop_profile(self.profile_id)
        except Exception:
            pass
