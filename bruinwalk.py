"""
BruinWalk scraper (bruinwalk.com).

URL structure (confirmed by live testing):
  Course page:    /classes/{slug}/
  Professor page: /professors/{prof-slug}/{course-slug}/

Slug formula:
  subject + number, lowercased, non-alphanumeric chars replaced by hyphens.
  e.g. "COM SCI" + "131" -> "com-sci-131"
       "C&S BIO" + "M184" -> "c-s-bio-m184"

Data available via static HTML (no JavaScript needed):
  Course page:
    - Professor list with overall / easiness / clarity / workload / helpfulness
  Professor page:
    - Grade distribution per quarter (pre-rendered bar chart)
      • X-labels: span.x-label  (A+, A, A-, B+, …, F)
      • Values:   .bar-fill[title]  (e.g. title="22.6%")
      • Most-recent quarter is the first .dist-display element
"""

import re
import logging
import time

import requests
from bs4 import BeautifulSoup

log = logging.getLogger(__name__)

BASE_URL = "https://www.bruinwalk.com"
REQUEST_DELAY = 1.2

_SESSION = requests.Session()
_SESSION.headers.update({
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/121.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,*/*;q=0.9",
    "Accept-Language": "en-US,en;q=0.5",
    "Referer": "https://www.bruinwalk.com/",
})

_GRADE_ORDER = ["A+", "A", "A-", "B+", "B", "B-", "C+", "C", "C-", "D+", "D", "D-", "F"]


# ── Slug conversion ───────────────────────────────────────────────────────────

def _to_slug(subject: str, number: str) -> str:
    """Convert UCLA subject + number to a BruinWalk URL slug."""
    # e.g. "COM SCI" -> "com-sci", "C&S BIO" -> "c-s-bio"
    subj_slug = re.sub(r"[^a-z0-9]+", "-", subject.lower()).strip("-")
    num_slug   = re.sub(r"[^a-z0-9]+", "-", number.lower()).strip("-")
    return f"{subj_slug}-{num_slug}"


# ── HTTP helper ───────────────────────────────────────────────────────────────

def _get(url: str) -> requests.Response | None:
    time.sleep(REQUEST_DELAY)
    try:
        resp = _SESSION.get(url, timeout=20)
        if resp.status_code == 404:
            log.info("BruinWalk 404: %s", url)
            return None
        resp.raise_for_status()
        return resp
    except requests.RequestException as e:
        log.error("BruinWalk request error (%s): %s", url, e)
        return None


# ── Public API ────────────────────────────────────────────────────────────────

def get_course_data(subject: str, number: str) -> dict | None:
    """
    Fetch BruinWalk data for a course.

    Returns:
    {
        "subject": "COM SCI",
        "number": "131",
        "url": "https://www.bruinwalk.com/classes/com-sci-131/",
        "professors": [
            {
                "name": "Paul Eggert",
                "overall_rating": 3.1,        # /5.0; None if not rated
                "easiness":       1.5,
                "clarity":        3.2,
                "workload":       1.7,
                "helpfulness":    3.2,
                "num_ratings":    93,          # may be None
                "grade_distribution": {        # most recent available quarter
                    "quarter": "Spring 2025",  # may be None
                    "grades": {"A+": 0.0, "A": 22.6, "A-": 13.0, ...}
                },
            },
            ...
        ],
    }
    Returns None if course not found on BruinWalk.
    """
    slug = _to_slug(subject, number)
    url  = f"{BASE_URL}/classes/{slug}/"

    log.info("BruinWalk: fetching %s", url)
    resp = _get(url)
    if resp is None:
        return None

    soup = BeautifulSoup(resp.text, "html.parser")
    professors = _parse_professors(soup, slug)

    return {
        "subject": subject,
        "number": number,
        "url": url,
        "professors": professors,
    }


# ── Parsing helpers ───────────────────────────────────────────────────────────

def _parse_professors(soup: BeautifulSoup, course_slug: str) -> list[dict]:
    """
    Parse professor cards from the /classes/{slug}/ page.
    Each card has: name, overall rating, sub-ratings.
    Then we fetch the professor's individual page for grade distribution.
    """
    professors: list[dict] = []

    # Collect unique professor links (they appear multiple times per card)
    seen_links: set[str] = set()
    prof_links: list[str] = []
    for a in soup.select(f'a[href*="/professors/"]'):
        href = a["href"]
        if course_slug in href and href not in seen_links:
            seen_links.add(href)
            prof_links.append(href)

    # Professor names come from h2 elements inside aggregate cards
    # Pair them in order with the rating badges
    aggregate_cards = soup.select(".aggregate-card")

    for i, card in enumerate(aggregate_cards):
        name_el = card.select_one("h2")
        name    = name_el.get_text(strip=True) if name_el else f"Professor {i+1}"

        # Overall rating (e.g. "3.1")
        score_el = card.select_one(".overall-score, .overall-rating-badge, b.overall-rating-badge")
        overall  = _safe_float(score_el.get_text(strip=True) if score_el else None)

        # Sub-ratings: "Easiness 1.5 / 5 Clarity 3.2 / 5 ..."
        rating_el  = card.select_one(".rating-container")
        rating_txt = rating_el.get_text(" ", strip=True) if rating_el else ""
        easiness   = _extract_sub_rating(rating_txt, "Easiness")
        clarity    = _extract_sub_rating(rating_txt, "Clarity")
        workload   = _extract_sub_rating(rating_txt, "Workload")
        helpfulness = _extract_sub_rating(rating_txt, "Helpfulness")

        # Number of ratings
        overall_txt = (card.select_one(".overall-text, .overall-header") or BeautifulSoup("", "html.parser"))
        num_ratings = _extract_num_ratings(overall_txt.get_text(" ", strip=True) if overall_txt else "")

        # Grade distribution from the professor's own page (if link available)
        grade_dist = None
        if i < len(prof_links):
            grade_dist = _fetch_grade_distribution(prof_links[i])

        professors.append({
            "name": name,
            "overall_rating": overall,
            "easiness":  easiness,
            "clarity":   clarity,
            "workload":  workload,
            "helpfulness": helpfulness,
            "num_ratings": num_ratings,
            "grade_distribution": grade_dist,
        })

    return professors


def _fetch_grade_distribution(prof_href: str) -> dict | None:
    """
    Fetch the most recent grade distribution from a professor+course page.
    Returns {"quarter": "Spring 2025", "grades": {"A+": 22.6, ...}} or None.
    """
    url = f"{BASE_URL}{prof_href}" if prof_href.startswith("/") else prof_href
    log.info("BruinWalk: fetching grade dist %s", url)
    resp = _get(url)
    if resp is None:
        return None

    soup = BeautifulSoup(resp.text, "html.parser")

    # First .dist-display = most recent quarter
    dist_el = soup.select_one(".dist-display")
    if not dist_el:
        return None

    quarter = dist_el.get("data-quarter", "")

    # Grade letters from x-labels (in order: A+, A, A-, B+, …, F)
    x_labels = [el.get_text(strip=True) for el in dist_el.select("span.x-label")]

    # Actual percentages from bar-fill[title] attributes
    bar_fills = dist_el.select(".bar-fill")
    percentages = []
    for bf in bar_fills:
        title = bf.get("title", "")
        m = re.search(r"([\d.]+)%?", title)
        percentages.append(float(m.group(1)) if m else 0.0)

    # Zip together, skipping if lengths don't match
    if len(x_labels) != len(percentages):
        log.warning(
            "BruinWalk: grade label/bar count mismatch (%d vs %d) at %s",
            len(x_labels), len(percentages), url,
        )
        # Use the minimum length
        n = min(len(x_labels), len(percentages))
        x_labels, percentages = x_labels[:n], percentages[:n]

    grades = {label: pct for label, pct in zip(x_labels, percentages) if label}
    if not grades:
        return None

    return {"quarter": quarter, "grades": grades}


def _extract_sub_rating(text: str, label: str) -> float | None:
    """Extract e.g. Easiness 1.5 from a string like 'Easiness 1.5 / 5 Clarity …'."""
    m = re.search(rf"{label}\s+([\d.]+)\s*/\s*5", text, re.IGNORECASE)
    return float(m.group(1)) if m else None


def _extract_num_ratings(text: str) -> int | None:
    """Extract e.g. 93 from 'Overall Rating Based on 93 Users'."""
    m = re.search(r"(\d+)\s+[Uu]ser", text)
    return int(m.group(1)) if m else None


def _safe_float(val) -> float | None:
    if val is None:
        return None
    try:
        v = float(str(val).strip())
        return v if v > 0 else None
    except (ValueError, TypeError):
        return None


# ── Formatting helpers (used by bot.py) ──────────────────────────────────────

def format_grade_bar(grades: dict[str, float], bar_width: int = 10) -> str:
    """
    Render grade distribution as a compact text bar chart.

    A+   ░░░░░░░░░░  0.0%
    A    ██████████ 22.6%
    A-   ██████░░░░ 13.0%
    ...
    """
    if not grades:
        return "No grade data available."

    ordered = [(g, grades.get(g, 0.0)) for g in _GRADE_ORDER if g in grades]
    if not ordered:
        ordered = sorted(grades.items())

    max_pct = max(pct for _, pct in ordered) or 1.0
    lines: list[str] = []
    for grade, pct in ordered:
        filled = round(pct / max_pct * bar_width)
        bar = "\u2588" * filled + "\u2591" * (bar_width - filled)
        lines.append(f"{grade:3}  {bar}  {pct:.1f}%")

    return "\n".join(lines)


def stars(rating: float | None) -> str:
    """Return a star string for a 0–5 rating, e.g. '3.1/5 (★★★☆☆)'."""
    if rating is None:
        return "N/A"
    filled = round(rating / 5.0 * 5)
    star_str = "\u2605" * filled + "\u2606" * (5 - filled)
    return f"{rating:.1f}/5  {star_str}"
