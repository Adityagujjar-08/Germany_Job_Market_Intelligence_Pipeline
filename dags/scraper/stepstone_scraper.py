import random
import re
import time
from datetime import datetime
from pathlib import Path

from services.db_loader import load_csv_to_postgres

import pandas as pd
import requests
from bs4 import BeautifulSoup
from fake_useragent import UserAgent
from playwright.sync_api import sync_playwright
from tenacity import retry, stop_after_attempt, wait_exponential

# =========================
# CONFIG
# =========================
BASE_URL = "https://www.stepstone.de/jobs/in-berlin?action=facet_selected%3bdisciplines%3bIT&di=IT"

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

ua = UserAgent()
REMOTE_PATTERN = re.compile(r"remote|homeoffice|hybrid", re.I)

# =========================
# HELPERS
# =========================
def build_output_path():
    return DATA_DIR / f"jobs_{datetime.now():%Y%m%d_%H%M%S}.csv"


def random_delay():
    time.sleep(random.uniform(2, 4))


def safe_text(elem):
    return elem.get_text(strip=True) if elem else None


def translate_text(text):
    if not text:
        return text

    try:
        res = requests.get(
            "https://translate.googleapis.com/translate_a/single",
            params={
                "client": "gtx",
                "sl": "auto",
                "tl": "en",
                "dt": "t",
                "q": text,
            },
            timeout=5,
        )
        data = res.json()
        return "".join(x[0] for x in data[0])
    except Exception:
        return text


def build_page_url(page):
    return BASE_URL if page == 1 else f"{BASE_URL}&page={page}"


# =========================
# PARSER
# =========================
def parse_job(card):
    try:
        title = safe_text(card.select_one("h2"))
        company = safe_text(card.select_one('[data-at="job-item-company-name"]'))
        location = safe_text(card.select_one('[data-at="job-item-location"]'))

        link = card.find("a", {"data-testid": "job-item-title"})
        url = f"https://www.stepstone.de{link['href']}" if link else None

        if not title or not url:
            return None

        return {
            "title": translate_text(title),
            "company": translate_text(company),
            "location": translate_text(location),
            "remote": bool(REMOTE_PATTERN.search(card.text)),
            "url": url,
            "source": "StepStone",
        }

    except Exception as e:
        print("Parse error:", e)
        return None


# =========================
# SCRAPER
# =========================
@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=2))
def scrape_page(page, url, page_num):
    print(f"Scraping page {page_num}")

    page.goto(url, timeout=60000, wait_until="commit")
    page.wait_for_timeout(8000)

    html = page.content()

    # ✅ FIX: no lxml dependency
    soup = BeautifulSoup(html, "html.parser")

    jobs = []
    for card in soup.select("article[data-testid='job-item']"):
        job = parse_job(card)
        if job:
            jobs.append(job)

    print(f"Found {len(jobs)} jobs")
    return jobs


# =========================
# MAIN FUNCTION
# =========================
def scrape_stepstone_jobs(max_pages=5):
    print("Starting StepStone scraping")

    all_jobs = []

    try:
        with sync_playwright() as p:

            browser = p.chromium.launch(
                executable_path="/usr/bin/chromium-browser",
                headless=True,
                args=[
                    "--disable-http2",
                    "--no-sandbox",
                    "--disable-blink-features=AutomationControlled",
                ],
            )

            context = browser.new_context(
                user_agent=ua.random,
                viewport={"width": 1280, "height": 720},
            )

            page = context.new_page()

            for page_num in range(1, max_pages + 1):
                try:
                    random_delay()

                    jobs = scrape_page(
                        page,
                        build_page_url(page_num),
                        page_num,
                    )

                    if not jobs:
                        print("No jobs found → stopping")
                        break

                    all_jobs.extend(jobs)

                except Exception as e:
                    print(f"Page {page_num} failed:", e)
                    continue

            browser.close()

    except Exception as e:
        print("Browser failed:", e)

    # =========================
    # SAVE + LOAD
    # =========================
    if all_jobs:
        path = build_output_path()
        pd.DataFrame(all_jobs).to_csv(path, index=False)

        try:
            load_csv_to_postgres(path)
        except Exception as e:
            print("DB load failed:", e)

        print(f"Saved {len(all_jobs)} jobs → {path}")
    else:
        print("No jobs scraped (likely blocked)")

    return all_jobs


# =========================
# RUN
# =========================
if __name__ == "__main__":
    scrape_stepstone_jobs()
