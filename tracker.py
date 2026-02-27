"""
Tracks selected UCLA course sections and detects when seats open.

State is persisted to a local JSON file so tracking survives restarts.
"""

import json
import logging
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path

import scraper

log = logging.getLogger(__name__)

STATE_FILE = Path(__file__).parent / "tracked.json"


@dataclass
class TrackedSection:
    section_id: str
    course_label: str      # e.g. "COM SCI 131"
    type: str              # Lec, Dis, Lab, etc.
    number: str            # e.g. "001", "1A"
    days: str
    time: str
    instructor: str
    last_status: str       # last known enrollment status
    last_enrolled: int
    capacity: int
    model: dict = field(default_factory=dict)  # course model blob for re-fetching


@dataclass
class Alert:
    section: TrackedSection
    old_status: str
    new_status: str
    enrolled: int
    capacity: int
    spots_left: int


class Tracker:
    def __init__(self):
        self.sections: dict[str, TrackedSection] = {}
        self.load()

    # ---- Persistence ----

    def save(self):
        data = {sid: asdict(s) for sid, s in self.sections.items()}
        STATE_FILE.write_text(json.dumps(data, indent=2))

    def load(self):
        if not STATE_FILE.exists():
            return
        try:
            data = json.loads(STATE_FILE.read_text())
            for sid, d in data.items():
                self.sections[sid] = TrackedSection(**d)
            log.info("Loaded %d tracked sections from disk", len(self.sections))
        except (json.JSONDecodeError, TypeError) as e:
            log.warning("Could not load tracked state: %s", e)

    # ---- Add / Remove ----

    def add_sections(self, sections_to_add: list[dict], course_label: str, model: dict):
        """
        Add a list of section dicts (from scraper.get_sections) to tracking.
        Returns the list of newly added TrackedSections.
        """
        added = []
        for sec in sections_to_add:
            sid = sec["section_id"]
            if sid in self.sections:
                continue
            ts = TrackedSection(
                section_id=sid,
                course_label=course_label,
                type=sec["type"],
                number=sec["number"],
                days=sec["days"],
                time=sec["time"],
                instructor=sec["instructor"],
                last_status=sec["status"],
                last_enrolled=sec["enrolled"],
                capacity=sec["capacity"],
                model=model,
            )
            self.sections[sid] = ts
            added.append(ts)

        if added:
            self.save()
        return added

    def remove(self, section_id: str) -> bool:
        if section_id in self.sections:
            del self.sections[section_id]
            self.save()
            return True
        return False

    def clear(self):
        self.sections.clear()
        self.save()

    # ---- Check for Changes ----

    def check(self) -> list[Alert]:
        """
        Re-fetch enrollment data for every tracked section.
        Returns alerts for any section that transitioned to Open or gained spots.
        Groups sections by their model to minimize HTTP requests.
        """
        if not self.sections:
            return []

        # Group tracked sections by their model (keyed by JSON string)
        model_groups: dict[str, list[TrackedSection]] = {}
        for ts in self.sections.values():
            key = json.dumps(ts.model, sort_keys=True)
            model_groups.setdefault(key, []).append(ts)

        alerts = []
        for model_key, tracked_list in model_groups.items():
            model = json.loads(model_key)
            try:
                live_sections = scraper.get_sections(model)
            except Exception as e:
                log.error("Error fetching sections for model %s: %s", model_key[:60], e)
                continue

            live_map = {s["section_id"]: s for s in live_sections}

            for ts in tracked_list:
                live = live_map.get(ts.section_id)
                if not live:
                    continue

                old_status = ts.last_status
                new_status = live["status"]
                enrolled = live["enrolled"]
                capacity = live["capacity"]
                spots_left = max(0, capacity - enrolled)

                became_open = (old_status != "Open" and new_status == "Open")
                gained_spots = (
                    old_status == "Open"
                    and new_status == "Open"
                    and enrolled < ts.last_enrolled
                )

                if became_open or gained_spots:
                    alerts.append(Alert(
                        section=ts,
                        old_status=old_status,
                        new_status=new_status,
                        enrolled=enrolled,
                        capacity=capacity,
                        spots_left=spots_left,
                    ))

                ts.last_status = new_status
                ts.last_enrolled = enrolled
                ts.capacity = capacity

        self.save()
        return alerts

    # ---- Helpers ----

    def list_tracked(self) -> list[TrackedSection]:
        return list(self.sections.values())

    def is_tracking(self, section_id: str) -> bool:
        return section_id in self.sections
