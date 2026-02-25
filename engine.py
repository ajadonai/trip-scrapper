"""
MapLeads Pro v2.0 — Core Scraping Engine
Handles: scraping, filtering, dedup, email/social enrichment, radius search
"""

from __future__ import annotations

import re
import time
import hashlib
import concurrent.futures
from urllib.parse import urlparse
from typing import Optional

import requests

SERPAPI_URL = "https://serpapi.com/search.json"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "en-US,en;q=0.9",
}

EMAIL_REGEX = re.compile(r'[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}', re.IGNORECASE)

SOCIAL_PATTERNS = {
    "facebook": re.compile(r'https?://(?:www\.)?facebook\.com/[a-zA-Z0-9._\-/]+', re.IGNORECASE),
    "instagram": re.compile(r'https?://(?:www\.)?instagram\.com/[a-zA-Z0-9._\-]+', re.IGNORECASE),
    "twitter": re.compile(r'https?://(?:www\.)?(?:twitter|x)\.com/[a-zA-Z0-9._\-]+', re.IGNORECASE),
    "linkedin": re.compile(r'https?://(?:www\.)?linkedin\.com/(?:in|company)/[a-zA-Z0-9._\-]+', re.IGNORECASE),
    "tiktok": re.compile(r'https?://(?:www\.)?tiktok\.com/@[a-zA-Z0-9._\-]+', re.IGNORECASE),
    "youtube": re.compile(r'https?://(?:www\.)?youtube\.com/(?:@|channel/|c/)[a-zA-Z0-9._\-]+', re.IGNORECASE),
}

JUNK_EMAILS = {
    "sentry", "wixpress", "example", "email", "test", "domain",
    "yourname", "info@example", "name@", "user@", "support@example",
    "webpack", "localhost", "sentry.io", "w3.org", "schema.org",
    "googleusercontent", "gstatic", "googleapis", "apple.com",
}


# ============================================================
# LEAD MODEL
# ============================================================

def empty_lead() -> dict:
    return {
        "name": "", "address": "", "phone": "", "website": "",
        "rating": "", "reviews": "", "type": "", "hours": "",
        "latitude": "", "longitude": "", "place_id": "",
        "emails": "", "facebook": "", "instagram": "", "twitter": "",
        "linkedin": "", "tiktok": "", "youtube": "",
        "lead_hash": "",
    }


def compute_lead_hash(lead: dict) -> str:
    """Unique hash for deduplication based on name + address."""
    raw = f"{lead.get('name','').lower().strip()}|{lead.get('address','').lower().strip()}"
    return hashlib.md5(raw.encode()).hexdigest()[:12]


# ============================================================
# SCRAPING
# ============================================================

def scrape_google_maps(
    query: str,
    api_key: str,
    limit: int = 20,
    min_rating: float = 0,
    max_rating: float = 5,
    min_reviews: int = 0,
    lat: Optional[float] = None,
    lng: Optional[float] = None,
    radius: Optional[int] = None,
    progress_callback=None,
) -> list[dict]:
    """
    Scrape Google Maps via SerpAPI with filtering.
    progress_callback(scraped, total, message) for UI updates.
    """
    results = []
    seen_hashes = set()
    start = 0
    per_page = 20
    api_calls = 0

    while len(results) < limit:
        params = {
            "engine": "google_maps",
            "q": query,
            "type": "search",
            "start": start,
            "api_key": api_key,
        }

        # Location radius search
        if lat is not None and lng is not None:
            params["ll"] = f"@{lat},{lng},{radius or 5000}m" if radius else f"@{lat},{lng},15z"

        try:
            resp = requests.get(SERPAPI_URL, params=params, timeout=30)
            resp.raise_for_status()
            data = resp.json()
            api_calls += 1
        except requests.RequestException as e:
            if progress_callback:
                progress_callback(len(results), limit, f"⚠️ Request failed: {e}")
            break

        local_results = data.get("local_results", [])
        if not local_results:
            break

        for place in local_results:
            if len(results) >= limit:
                break

            gps = place.get("gps_coordinates", {})
            lead = empty_lead()
            lead.update({
                "name": place.get("title", ""),
                "address": place.get("address", ""),
                "phone": place.get("phone", ""),
                "website": place.get("website", ""),
                "rating": place.get("rating", ""),
                "reviews": place.get("reviews", ""),
                "type": place.get("type", ""),
                "hours": place.get("hours", ""),
                "latitude": gps.get("latitude", ""),
                "longitude": gps.get("longitude", ""),
                "place_id": place.get("place_id", ""),
            })

            # --- Filters ---
            rating = lead["rating"]
            if rating:
                try:
                    r = float(rating)
                    if r < min_rating or r > max_rating:
                        continue
                except (ValueError, TypeError):
                    pass

            reviews = lead["reviews"]
            if min_reviews > 0 and reviews:
                try:
                    if int(reviews) < min_reviews:
                        continue
                except (ValueError, TypeError):
                    pass

            # --- Dedup ---
            h = compute_lead_hash(lead)
            if h in seen_hashes:
                continue
            seen_hashes.add(h)
            lead["lead_hash"] = h

            results.append(lead)

            if progress_callback:
                progress_callback(len(results), limit, f"Scraped: {lead['name'][:30]}")

        start += per_page
        time.sleep(0.5)

    return results


# ============================================================
# EMAIL FINDER
# ============================================================

def is_junk_email(email: str) -> bool:
    email_lower = email.lower()
    if len(email) < 6 or len(email) > 80:
        return True
    if any(j in email_lower for j in JUNK_EMAILS):
        return True
    if any(email_lower.endswith(ext) for ext in [".png", ".jpg", ".gif", ".svg", ".webp", ".js", ".css"]):
        return True
    return False


def _scrape_website(url: str, timeout: int = 8) -> dict:
    """Scrape a single website for emails and social links."""
    result = {"emails": [], "socials": {}}
    if not url or not url.startswith("http"):
        return result

    pages_to_check = [url]
    base_url = f"{urlparse(url).scheme}://{urlparse(url).netloc}"
    pages_to_check += [base_url + p for p in ["/contact", "/contact-us", "/about", "/about-us"]]

    all_text = ""
    for page_url in pages_to_check:
        try:
            resp = requests.get(page_url, headers=HEADERS, timeout=timeout, allow_redirects=True)
            if resp.status_code == 200:
                all_text += resp.text + "\n"
        except Exception:
            continue

    # Extract emails
    for email in EMAIL_REGEX.findall(all_text):
        if not is_junk_email(email) and email.lower() not in [e.lower() for e in result["emails"]]:
            result["emails"].append(email.lower())
            if len(result["emails"]) >= 5:
                break

    # Extract social links
    for platform, pattern in SOCIAL_PATTERNS.items():
        matches = pattern.findall(all_text)
        if matches:
            # Clean and deduplicate
            clean = matches[0].rstrip("/")
            result["socials"][platform] = clean

    return result


def enrich_leads(results: list[dict], max_workers: int = 5, progress_callback=None) -> list[dict]:
    """Find emails and social links for all leads with websites."""
    websites = [(i, r["website"]) for i, r in enumerate(results) if r.get("website")]

    if not websites:
        return results

    total = len(websites)
    found_emails = 0
    found_socials = 0
    done = 0

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_idx = {
            executor.submit(_scrape_website, url): idx
            for idx, url in websites
        }

        for future in concurrent.futures.as_completed(future_to_idx):
            idx = future_to_idx[future]
            done += 1
            try:
                data = future.result()
                if data["emails"]:
                    results[idx]["emails"] = ", ".join(data["emails"])
                    found_emails += 1
                for platform, link in data["socials"].items():
                    results[idx][platform] = link
                    found_socials += 1
            except Exception:
                pass

            if progress_callback:
                progress_callback(done, total, f"Enriched: {results[idx]['name'][:25]}")

    return results


# ============================================================
# DEDUPLICATION
# ============================================================

def deduplicate(results: list[dict]) -> list[dict]:
    """Remove duplicate leads based on name + address hash."""
    seen = set()
    unique = []
    for r in results:
        h = r.get("lead_hash") or compute_lead_hash(r)
        if h not in seen:
            seen.add(h)
            unique.append(r)
    return unique


# ============================================================
# STATS
# ============================================================

def compute_stats(results: list[dict]) -> dict:
    total = len(results)
    if total == 0:
        return {"total": 0}

    with_phone = sum(1 for r in results if r.get("phone"))
    with_website = sum(1 for r in results if r.get("website"))
    with_email = sum(1 for r in results if r.get("emails"))
    with_rating = sum(1 for r in results if r.get("rating"))
    with_socials = sum(1 for r in results if any(r.get(s) for s in SOCIAL_PATTERNS))

    rated = [float(r["rating"]) for r in results if r.get("rating")]
    avg_rating = sum(rated) / len(rated) if rated else 0

    return {
        "total": total,
        "with_phone": with_phone,
        "with_website": with_website,
        "with_email": with_email,
        "with_rating": with_rating,
        "with_socials": with_socials,
        "avg_rating": round(avg_rating, 1),
        "pct_phone": round(100 * with_phone / total),
        "pct_website": round(100 * with_website / total),
        "pct_email": round(100 * with_email / total),
        "pct_rating": round(100 * with_rating / total),
        "pct_socials": round(100 * with_socials / total),
    }


# ============================================================
# LEAD SCORING
# ============================================================

def score_lead(lead: dict) -> tuple[str, int]:
    """
    Score a lead A+ to D based on data completeness.
    Returns (grade, numeric_score).

    Scoring:
      +25 phone
      +25 email
      +15 website
      +10 rating >= 4.0
      +5  rating >= 3.0
      +10 reviews >= 10
      +5  socials (any)
      +5  address
    """
    score = 0

    if lead.get("phone"):
        score += 25
    if lead.get("emails"):
        score += 25
    if lead.get("website"):
        score += 15
    if lead.get("address"):
        score += 5

    rating = lead.get("rating")
    if rating:
        try:
            r = float(rating)
            if r >= 4.0:
                score += 10
            elif r >= 3.0:
                score += 5
        except (ValueError, TypeError):
            pass

    reviews = lead.get("reviews")
    if reviews:
        try:
            if int(reviews) >= 10:
                score += 10
        except (ValueError, TypeError):
            pass

    has_socials = any(lead.get(s) for s in SOCIAL_PATTERNS)
    if has_socials:
        score += 5

    # Grade
    if score >= 80:
        grade = "A+"
    elif score >= 65:
        grade = "A"
    elif score >= 50:
        grade = "B"
    elif score >= 35:
        grade = "C"
    else:
        grade = "D"

    return grade, score


def score_all_leads(results: list[dict]) -> list[dict]:
    """Add lead_score and lead_grade to all results."""
    for r in results:
        grade, score = score_lead(r)
        r["lead_grade"] = grade
        r["lead_score"] = score

    # Sort by score descending
    results.sort(key=lambda x: x.get("lead_score", 0), reverse=True)
    return results


def filter_leads_by_requirement(results: list[dict], require: str = "any") -> list[dict]:
    """
    Filter leads by data requirements.
    require: 'any', 'email', 'phone', 'email_or_phone', 'email_and_phone', 'socials', 'website'
    """
    if require == "any":
        return results

    filters = {
        "email": lambda r: bool(r.get("emails")),
        "phone": lambda r: bool(r.get("phone")),
        "email_or_phone": lambda r: bool(r.get("emails") or r.get("phone")),
        "email_and_phone": lambda r: bool(r.get("emails") and r.get("phone")),
        "socials": lambda r: any(r.get(s) for s in SOCIAL_PATTERNS),
        "website": lambda r: bool(r.get("website")),
        "grade_a": lambda r: r.get("lead_grade", "D") in ("A+", "A"),
    }

    fn = filters.get(require, lambda r: True)
    return [r for r in results if fn(r)]
