from dolphin_anty import DolphinAntyBrowser, DolphinAntyClient
import asyncio
import csv
import json
import random
import os
from dotenv import load_dotenv
from asyncio import sleep
from urllib.parse import urlparse
from datetime import datetime

load_dotenv()

anty_token = os.getenv("ANTYTOKEN")
profile_id = os.getenv("DOLPHIN_PROFILE_ID", "805322899")
dolphin_api_url = os.getenv("DOLPHIN_API_URL", "http://localhost:3001")

links = {
    'te huur': {
        'lochristi': 'https://www.immoweb.be/en/search/house-and-apartment/for-rent/lochristi/9080',
        'destelbergen': 'https://www.immoweb.be/en/search/house-and-apartment/for-rent/destelbergen/9070',
        'merelbeke': 'https://www.immoweb.be/en/search/house-and-apartment/for-rent/merelbeke/9820',
        'melle': 'https://www.immoweb.be/en/search/house/for-rent/melle/9090'
    },
    'te koop': {
        'lochristi': 'https://www.immoweb.be/en/search/house-and-apartment/for-sale/lochristi/9080',
        'destelbergen': 'https://www.immoweb.be/en/search/house-and-apartment/for-sale/destelbergen/9070',
        'merelbeke': 'https://www.immoweb.be/en/search/house-and-apartment/for-sale/merelbeke/9820',
        'melle': 'https://www.immoweb.be/en/search/house/for-sale/melle/9090'
    }
}


async def random_human_like_pause_and_move(page):
    """Add random waiting and mouse moving behavior to mimic a human user."""
    # Random wait
    await sleep(random.uniform(0.6, 15.0))

    # Random mouse movement
    try:
        page_width = await page.evaluate("() => document.body.scrollWidth")
        page_height = await page.evaluate("() => document.body.scrollHeight")
        rand_x = random.randint(0, max(0, int(page_width) - 1))
        rand_y = random.randint(0, max(0, int(page_height) - 1))
        await page.mouse.move(rand_x, rand_y, steps=random.randint(10, 30))

        # Random scrolling behavior
        # Decide randomly whether to scroll and how much
        if random.random() < 0.7:  # 70% chance to scroll
            # Choose a random scroll position
            max_scroll_y = int(await page.evaluate("() => document.body.scrollHeight - window.innerHeight"))
            max_scroll_y = max(max_scroll_y, 0)
            scroll_y = random.randint(0, max_scroll_y) if max_scroll_y > 0 else 0
            await page.evaluate(f"window.scrollTo(0, {scroll_y});")
            # Optionally pause briefly after scrolling
            await sleep(random.uniform(0.2, 1.0))
    except Exception:
        # Sometimes mouse move or scroll can fail if mouse is already out-of-bounds
        pass


def extract_listing_id_from_url(href: str) -> str:
    """Extract the lowest path segment (8-digit ID) from the URL."""
    parsed = urlparse(href)
    path_parts = parsed.path.rstrip("/").split("/")
    return path_parts[-1]


async def scrape_listings():
    client = DolphinAntyClient(base_url=dolphin_api_url, token=anty_token)
    browser = DolphinAntyBrowser(profile_id=profile_id, headless=False, client=client)

    try:
        playwright_browser = await browser.start_playwright()
    except Exception as e:
        error_msg = str(e)
        if "Failed to connect" in error_msg or "ECONNREFUSED" in error_msg:
            print("\n" + "=" * 60)
            print("ERROR: Failed to connect to Dolphin Anty / Playwright")
            print("=" * 60)
            print("\nCommon causes and solutions:")
            print("1. Dolphin Anty not running: Open the Dolphin Anty desktop app")
            print("2. Local API disabled: Enable Local API in Dolphin Anty settings (default port 3001)")
            print("3. Invalid API token: Set ANTYTOKEN in .env from dolphin-anty.com -> API")
            print("4. Profile ID incorrect: Verify DOLPHIN_PROFILE_ID matches an existing profile")
            print(f"\nProfile ID being used: {profile_id}")
            print(f"Dolphin API URL: {dolphin_api_url}")
            print("=" * 60)
        raise

    if playwright_browser.contexts:
        context = playwright_browser.contexts[0]
        page = context.pages[0] if context.pages else await context.new_page()
    else:
        page = await playwright_browser.new_page()

    await sleep(5)

    await page.set_viewport_size({"width": 1920, "height": 1080})
    await page.evaluate("""() => { window.moveTo(0,0); window.resizeTo(screen.width, screen.height); }""")
    for t in ['te huur', 'te koop']:
        for city in random.sample(list(links[t]), k=len(links[t])):
            await page.goto(links[t][city])

            # Collect all href attributes of .pagination__link elements, making the list unique
            pagination_elements = await page.query_selector_all(".pagination__link")
            pagination_hrefs = []
            hrefs = []

            # Collect all lister page URLs
            for ele in pagination_elements:
                href = await ele.get_attribute("href")
                if href:
                    pagination_hrefs.append(href)
            pagination_hrefs = list(set(pagination_hrefs))  # Make the list unique
            if len(pagination_hrefs) == 0:
                pagination_hrefs = [links[t][city]]

            # For each lister page, collect all house URLs
            for i, pagination_href in enumerate(pagination_hrefs):
                n = i + 1
                total = len(pagination_hrefs)
                retry_count = 0
                max_retries = 3
                while retry_count < max_retries:
                    try:
                        print(f"Scraping pagination page {n}/{total} of city {city}. Attempt {retry_count + 1}/{max_retries}")
                        await random_human_like_pause_and_move(page)

                        await page.goto(pagination_href)
                        await page.wait_for_selector("h2.card--result__title > a", timeout=15000)
                        link_elements = await page.query_selector_all("h2.card--result__title > a")
                        for element in link_elements:
                            href = await element.get_attribute("href")
                            if href:
                                hrefs.append(href)
                        break  # Success: exit retry loop
                    except Exception as e:
                        retry_count += 1
                        print(f"Error scraping {pagination_href} (attempt {retry_count}): {e}")
                        if retry_count >= max_retries:
                            print(f"Skipping {pagination_href} after {max_retries} failed attempts.")
                            break
                        # Optional: Wait briefly before retrying to avoid hammering the server
                        await sleep(random.uniform(0.5, 10.0))

            # Export links to CSV (for debugging / reuse if needed)
            csv_filename = f"links_{t.replace(' ', '_')}.csv"
            with open(csv_filename, mode="w", encoding="utf-8", newline="") as csvfile:
                writer = csv.writer(csvfile)
                writer.writerow(["href"])
                for href in hrefs:
                    writer.writerow([href])

            print(f"Collected {len(hrefs)} links and saved them to {csv_filename}")

            # Loop over all collected hrefs to scrape detail data
            for href in hrefs:
                retry_count = 0
                max_retries = 3
                while retry_count < max_retries:
                    try:
                        await random_human_like_pause_and_move(page)

                        await page.goto(href)

                        # Extract address
                        address = ""
                        address_el = await page.query_selector(".classified__information--address-map-button")
                        if address_el:
                            address = (await address_el.inner_text() or "").strip()

                        # Extract description
                        description = ""
                        desc_el = await page.query_selector(".classified__section--description")
                        if desc_el:
                            description = (await desc_el.inner_text() or "").strip()

                        # Extract price
                        price = ""
                        price_el = await page.query_selector(".classified__price")
                        if price_el:
                            price = (await price_el.inner_text() or "").strip()

                        # Extract properties as a dictionary
                        properties = {}
                        rows = await page.query_selector_all(".classified-table__row")
                        for row in rows:
                            header_el = await row.query_selector(".classified-table__header")
                            data_el = await row.query_selector(".classified-table__data")
                            if not header_el or not data_el:
                                continue
                            key = (await header_el.inner_text() or "").strip()
                            value = (await data_el.inner_text() or "").strip()
                            if key:
                                properties[key] = value

                        # Build nested dictionary
                        listing_data = {
                            "address": address,
                            "description": description,
                            "price": price,
                            "properties": properties,
                            "url": href,
                            "current_datetime": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                            "type": t,
                            "city": city
                        }

                        # Determine JSON filename from listing ID (8-digit number in URL)
                        listing_id = extract_listing_id_from_url(href)
                        listings_dir = "listings"
                        os.makedirs(listings_dir, exist_ok=True)
                        json_filename = os.path.join(listings_dir, f"{listing_id}.json")

                        # If file exists, read current_datetime and set it as first_datetime
                        if os.path.exists(json_filename):
                            try:
                                with open(json_filename, "r", encoding="utf-8") as json_file:
                                    old_data = json.load(json_file)
                                    if "current_datetime" in old_data:
                                        listing_data["first_datetime"] = old_data["current_datetime"]
                            except Exception:
                                # If any issue occurs (corrupted file, etc.), just proceed without first_datetime
                                pass

                        # Store nested dictionary as JSON file
                        with open(json_filename, "w", encoding="utf-8") as json_file:
                            json.dump(listing_data, json_file, ensure_ascii=False, indent=2)

                        print(f"Saved data for listing {listing_id} to {json_filename}")
                        break  # Successfully scraped and saved, exit retry loop
                    except Exception as e:
                        retry_count += 1
                        print(f"Error scraping {href} (attempt {retry_count}/{max_retries}): {e}")
                        if retry_count >= max_retries:
                            print(f"Skipping {href} after {max_retries} failed attempts.")
                            break
                        await sleep(random.uniform(0.5, 10.0))

    # Close the browser when done
    await browser.close(playwright_browser)


if __name__ == "__main__":
    asyncio.run(scrape_listings())