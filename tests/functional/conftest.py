"""Shared setup for the browser tests: wait for the app, start Chromium and
save a screenshot whenever a test fails."""

import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
import pytest_html
from selenium import webdriver
from selenium.webdriver.chrome.service import Service

APP_URL = os.environ.get("APP_URL", "http://frontend:5000")
READY_URLS = os.environ.get("READY_URLS", f"{APP_URL}/ready").split()
SCREENSHOT_DIR = Path("/reports/screenshots")
STARTUP_TIMEOUT_SECONDS = 90


@pytest.fixture(scope="session")
def app_url():
    """The app's address, once every service reports that it is ready."""
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    for url in READY_URLS:
        while True:
            try:
                urllib.request.urlopen(url, timeout=3).close()
                break
            except (urllib.error.URLError, OSError) as error:
                if time.monotonic() > deadline:
                    pytest.exit(f"{url} is not ready: {error}", returncode=1)
                time.sleep(2)
    return APP_URL


@pytest.fixture
def browser(app_url):
    """A fresh browser, with no cookies, for each test."""
    options = webdriver.ChromeOptions()
    options.binary_location = "/usr/bin/chromium"
    options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")  # needed inside a container
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--window-size=1280,800")
    driver = webdriver.Chrome(
        options=options, service=Service("/usr/bin/chromedriver")
    )
    driver.set_page_load_timeout(30)
    yield driver
    driver.quit()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    """When a test fails, save a screenshot and add it to the HTML report."""
    outcome = yield
    report = outcome.get_result()
    driver = item.funcargs.get("browser")
    if report.when in ("setup", "call") and report.failed and driver is not None:
        SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^\w-]+", "_", item.name)
        driver.save_screenshot(str(SCREENSHOT_DIR / f"{name}.png"))
        report.extras = [
            *getattr(report, "extras", []),
            pytest_html.extras.png(driver.get_screenshot_as_base64()),
        ]
