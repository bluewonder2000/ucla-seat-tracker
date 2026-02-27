"""
Scrapes UCLA's public Schedule of Classes (sa.ucla.edu/ro/Public/SOC).

Three endpoints are used:
  1. Main SOC page            -> list of subject areas
  2. /Results                  -> courses for a subject area
  3. /Results/GetCourseSummary -> sections (enrollment, times, etc.)

All data is publicly accessible; no login required.
"""

import json
import re
import time
import logging
from urllib.parse import quote

import requests
from bs4 import BeautifulSoup

log = logging.getLogger(__name__)

BASE = "https://sa.ucla.edu/ro/Public/SOC"

FILTER_FLAGS = json.dumps({
    "enrollment_status": "O,W,C,X,T,S",
    "advanced": "y",
    "meet_days": "M,T,W,R,F,S,U",
    "start_time": "12:00 am",
    "end_time": "11:59 pm",
    "meet_locations": None,
    "meet_units": None,
    "instructor": None,
    "class_career": None,
    "impacted": None,
    "enrollment_restrictions": None,
    "enforced_requisites": None,
    "individual_studies": None,
    "summer_session": None,
})

SESSION = requests.Session()
SESSION.headers.update({
    "User-Agent": "UCLA-Seat-Tracker/1.0",
})

REQUEST_DELAY = 1.0


def _get(url, params=None, headers=None):
    """GET with a polite delay between requests."""
    time.sleep(REQUEST_DELAY)
    resp = SESSION.get(url, params=params, headers=headers, timeout=30)
    resp.raise_for_status()
    return resp


# ---------- 1. Subject Areas ----------

def get_subject_areas():
    """
    Fetch all subject areas from the main SOC page.
    The page embeds: var subjects = '[{"label":"...","value":"..."},...]'
    Returns list of dicts with 'label' and 'value' keys.
    """
    resp = _get(BASE)
    match = re.search(r"var\s+subjects\s*=\s*'(\[.*?\])'", resp.text, re.DOTALL)
    if not match:
        log.error("Could not find subject areas on SOC page")
        return []

    raw = match.group(1).replace("&quot;", '"').replace("&amp;", "&")
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        log.error("Failed to parse subject areas JSON")
        return []


# ---------- 2. Courses for a Subject ----------

def _parse_courses_from_html(html_text):
    """
    Extract course titles and their model blobs from the HTML.
    Each course has a <script> tag calling AddToCourseData with a JS object.
    """
    soup = BeautifulSoup(html_text, "html.parser")
    courses = []

    for title_div in soup.select(".class-title"):
        link = title_div.select_one("h3 a")
        if not link:
            continue

        text = link.get_text(strip=True)
        # Format: "131 - Introduction to Computer Science"
        parts = text.split(" - ", 1)
        number = parts[0].strip() if parts else text
        title = parts[1].strip() if len(parts) > 1 else ""
        course_id = title_div.get("id", "")

        # Find the matching <script> with the model data
        script = title_div.find_next_sibling("script")
        if not script or not script.string:
            continue

        model_match = re.search(r"\{[^}]*Token[^}]*\}", script.string, re.DOTALL)
        if not model_match:
            continue

        # The JS object uses unquoted keys; convert to valid JSON
        raw_model = model_match.group(0)
        raw_model = re.sub(r"(\w+)\s*:", r'"\1":', raw_model)
        raw_model = raw_model.replace("'", '"')
        raw_model = re.sub(r",\s*}", "}", raw_model)
        raw_model = raw_model.replace("null", "null")

        try:
            model = json.loads(raw_model)
        except json.JSONDecodeError:
            log.warning("Could not parse model for course %s", course_id)
            continue

        courses.append({
            "id": course_id,
            "number": number,
            "title": title,
            "model": model,
        })

    return courses


def get_courses(term, subject_code):
    """
    Fetch all courses for a subject area in a given term.
    Handles pagination via the /CourseTitlesView endpoint.
    """
    params = {
        "t": term,
        "sBy": "subject",
        "subj": subject_code,
        "catlg": "",
        "cls_no": "",
        "btnIsInIndex": "btn_inIndex",
    }
    resp = _get(f"{BASE}/Results", params=params)
    soup = BeautifulSoup(resp.text, "html.parser")

    # Check for no results
    no_results = soup.select_one("#spanNoSearchResults")
    if no_results:
        return []

    courses = _parse_courses_from_html(resp.text)

    # Handle pagination
    page_count_el = soup.select_one("#pageCount")
    page_count = 1
    if page_count_el:
        try:
            page_count = int(page_count_el.get("value", "1"))
        except ValueError:
            pass

    if page_count > 1:
        # Extract the SearchPanel.SearchData model for subsequent pages
        model_match = re.search(
            r"SearchPanel\.SearchData\s*=\s*JSON\.stringify\(({.*?})\)",
            resp.text,
            re.DOTALL,
        )
        if model_match:
            search_model = model_match.group(1)
            # Convert JS object to JSON
            search_model = re.sub(r"(\w+)\s*:", r'"\1":', search_model)
            search_model = search_model.replace("'", '"')

            for page in range(2, page_count + 1):
                page_resp = _get(
                    f"{BASE}/Results/CourseTitlesView",
                    params={
                        "search_by": "subject",
                        "model": search_model,
                        "pageNumber": str(page),
                        "filterFlags": FILTER_FLAGS,
                    },
                    headers={"X-Requested-With": "XMLHttpRequest"},
                )
                courses.extend(_parse_courses_from_html(page_resp.text))

    return courses


# ---------- 3. Sections for a Course ----------

def _parse_enrollment(status_text):
    """
    Parse the enrollment status column text into structured data.
    Handles: Open, Closed/Class Full, Waitlist, Closed by Dept, Cancelled, Tentative.
    """
    text = status_text.strip()
    result = {
        "status": "Unknown",
        "enrolled": 0,
        "capacity": 0,
    }

    if re.match(r"(?i)tentative", text):
        result["status"] = "Tentative"
    elif re.match(r"(?i)cancelled", text):
        result["status"] = "Cancelled"
    elif re.match(r"(?i)closed\s*by\s*dept", text):
        result["status"] = "Closed by Dept"
        m = re.search(r"(\d+)\s*capacity.*?(\d+)\s*enrolled", text, re.IGNORECASE)
        if m:
            result["capacity"] = int(m.group(1))
            result["enrolled"] = int(m.group(2))
    elif re.search(r"(?i)class\s*full", text):
        result["status"] = "Closed"
        m = re.search(r"Class\s*Full\s*\((\d+)\)", text)
        if m:
            cap = int(m.group(1))
            result["capacity"] = cap
            result["enrolled"] = cap
        over = re.search(r"Over\s*Enrolled\s*By\s*(\d+)", text, re.IGNORECASE)
        if over:
            result["enrolled"] = result["capacity"] + int(over.group(1))
        if "waitlist" in text.lower():
            result["status"] = "Waitlist"
    elif re.match(r"(?i)^waitlist$", text.split("\n")[0].strip()):
        result["status"] = "Waitlist"
    elif re.match(r"(?i)open", text):
        result["status"] = "Open"
        m = re.search(r"(\d+)\s*of\s*(\d+)\s*Enrolled", text)
        if m:
            result["enrolled"] = int(m.group(1))
            result["capacity"] = int(m.group(2))
    elif re.match(r"(?i)closed", text):
        result["status"] = "Closed"
        m = re.search(r"\((\d+)\)", text)
        if m:
            cap = int(m.group(1))
            result["capacity"] = cap
            result["enrolled"] = cap

    return result


def _parse_waitlist(waitlist_text):
    """Parse the waitlist column text."""
    text = waitlist_text.strip()
    result = {"waitlist_count": 0, "waitlist_capacity": 0}

    if re.search(r"(?i)no\s*waitlist", text):
        return result

    full = re.search(r"Waitlist\s*Full\s*\((\d+)\)", text)
    if full:
        cap = int(full.group(1))
        result["waitlist_count"] = cap
        result["waitlist_capacity"] = cap
        return result

    taken = re.search(r"(\d+)\s*of\s*(\d+)\s*Taken", text)
    if taken:
        result["waitlist_count"] = int(taken.group(1))
        result["waitlist_capacity"] = int(taken.group(2))

    return result


def get_sections(model):
    """
    Fetch all sections for a course using its model blob.
    Returns list of section dicts with enrollment, schedule, and instructor info.
    """
    model_str = json.dumps(model)
    resp = _get(
        f"{BASE}/Results/GetCourseSummary",
        params={"model": model_str, "FilterFlags": FILTER_FLAGS},
    )

    soup = BeautifulSoup(resp.text, "html.parser")
    sections = []

    children_div = soup.select_one("div[id$='-children']")
    if not children_div:
        children_div = soup

    rows = children_div.select(".data_row")
    for row in rows:
        row_id = row.get("id", "")
        id_match = re.match(r"(\d+)_", row_id)
        if not id_match:
            continue
        section_id = id_match.group(1)

        # Section type and number (e.g., "Lec 1", "Dis 1A")
        section_col = row.select_one(".sectionColumn p")
        section_label = section_col.get_text(strip=True) if section_col else ""
        sec_parts = section_label.split()
        sec_type = sec_parts[0] if sec_parts else ""
        sec_number = sec_parts[1] if len(sec_parts) > 1 else ""

        # Enrollment status
        status_el = row.select_one("[id$='-status_data']")
        status_text = status_el.get_text("\n", strip=True) if status_el else ""
        enrollment = _parse_enrollment(status_text)

        # Waitlist
        waitlist_el = row.select_one("[id$='-waitlist_data']")
        waitlist_text = waitlist_el.get_text("\n", strip=True) if waitlist_el else ""
        waitlist = _parse_waitlist(waitlist_text)

        # Days
        days_el = row.select_one("[id$='-days_data']")
        days = days_el.get_text(strip=True) if days_el else ""

        # Time
        time_el = row.select_one("[id$='-time_data']")
        time_text = time_el.get_text(strip=True) if time_el else ""

        # Location
        loc_el = row.select_one("[id$='-location_data']")
        location = loc_el.get_text(strip=True) if loc_el else ""

        # Units
        units_el = row.select_one("[id$='-units_data']")
        units = units_el.get_text(strip=True) if units_el else ""

        # Instructor
        instr_el = row.select_one("[id$='-instructor_data']")
        instructor = instr_el.get_text(strip=True) if instr_el else ""

        sections.append({
            "section_id": section_id,
            "type": sec_type,
            "number": sec_number,
            "status": enrollment["status"],
            "enrolled": enrollment["enrolled"],
            "capacity": enrollment["capacity"],
            "waitlist_count": waitlist["waitlist_count"],
            "waitlist_capacity": waitlist["waitlist_capacity"],
            "days": days,
            "time": time_text,
            "location": location,
            "units": units,
            "instructor": instructor,
        })

    return sections
