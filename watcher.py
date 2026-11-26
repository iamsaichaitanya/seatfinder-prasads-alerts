#!/usr/bin/env python3
"""Venue-specific SeatFinder check with Telegram alerts for newly available blocks."""
from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

from seatfinder.config import Config
from seatfinder.service import SeatService, ShowBundle

ROOT = Path(__file__).resolve().parent
CONFIG_PATH = ROOT / "config.json"
STATE_PATH = ROOT / ".seatfinder-state.json"


def load_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def telegram_send(message: str) -> None:
    token = os.environ["TELEGRAM_BOT_TOKEN"]
    chat_id = os.environ["TELEGRAM_CHAT_ID"]
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    body = urllib.parse.urlencode({
        "chat_id": chat_id,
        "text": message,
        "disable_web_page_preview": "true",
    }).encode()
    request = urllib.request.Request(url, data=body, method="POST")
    with urllib.request.urlopen(request, timeout=25) as response:
        result = json.loads(response.read().decode("utf-8"))
    if not result.get("ok"):
        raise RuntimeError(f"Telegram rejected the message: {result}")


def run_venue_check(cfg: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """Fetch show listings, filter to the requested venue, then fetch only its seat maps."""
    service = SeatService(
        Config.load(),
        platform="bms",
        no_cache=False,
        include_previews=False,
    )
    city, movie = service.resolve(str(cfg["city"]), str(cfg["movie"]))
    bundle = service.fetch_shows(city, movie, str(cfg.get("date", "earliest")))

    wanted_id = str(cfg.get("venue_id", "")).strip().casefold()
    wanted_name = str(cfg.get("venue_name", "")).strip().casefold()
    if not wanted_id and not wanted_name:
        raise RuntimeError("Set venue_id and/or venue_name in config.json.")

    venue_shows = [
        show for show in bundle.shows
        if (
            (wanted_id and str(show.venue_id).casefold() == wanted_id)
            or (wanted_name and wanted_name in str(show.venue_name).casefold())
        )
    ]

    print(
        f"Show listings: {len(bundle.shows)}; "
        f"venue matches: {len(venue_shows)}; "
        f"target: {cfg.get('venue_name')} ({cfg.get('venue_id')})",
        flush=True,
    )

    if not venue_shows:
        # No seat-map requests are made for other cinemas.
        return [], len(bundle.shows)

    venue_bundle = ShowBundle(
        city=bundle.city,
        movie=bundle.movie,
        date=bundle.date,
        shows=venue_shows,
        warnings=bundle.warnings,
        show_dates=bundle.show_dates,
    )
    results = service.fetch_seats(
        venue_bundle,
        min_seats=int(cfg.get("min_seats", 2)),
        limit=None,
        detail="summary",
        prefer="center",
    )
    return results, len(bundle.shows)


def collect_matches(shows: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    matches: dict[str, dict[str, Any]] = {}
    for show in shows:
        if not show.get("block_found"):
            continue
        venue = show.get("venue") or {}
        for block in show.get("best_blocks", []):
            seats = [str(seat) for seat in block.get("seats", [])]
            key = "|".join([
                str(show.get("show_id", "")),
                str(block.get("row", "")),
                ",".join(seats),
                str(block.get("area_name", "")),
            ])
            matches[key] = {
                "theatre": venue.get("name", "Prasads Multiplex"),
                "screen": venue.get("screen", ""),
                "starts_at": show.get("starts_at", "Showtime unavailable"),
                "row": block.get("row", "?"),
                "seats": seats,
                "area": block.get("area_name", "Seat class unavailable"),
                "price": block.get("price"),
                "booking_url": show.get("booking_url"),
            }
    return matches


def format_alert(cfg: dict[str, Any], matches: dict[str, dict[str, Any]]) -> str:
    lines = [
        "🎟️ SEATFINDER ALERT",
        f"Movie: {cfg['movie']}",
        f"Venue: {cfg.get('venue_name')} (Hyderabad)",
        f"Date: {cfg.get('date')}",
        "Platform: BookMyShow",
        f"Adjacent seats required: {cfg.get('min_seats', 2)}",
        "",
    ]
    for index, item in enumerate(matches.values(), start=1):
        lines.extend([
            f"{index}. {item['theatre']}",
            f"Screen: {item['screen'] or 'Not listed'}",
            f"Show: {item['starts_at']}",
            f"Row {item['row']} | Seats: {', '.join(item['seats'])}",
            f"Class: {item['area']}",
        ])
        if item.get("price") is not None:
            lines.append(f"Price: ₹{item['price']}")
        if item.get("booking_url"):
            lines.append(f"Booking: {item['booking_url']}")
        lines.append("")
    lines.append("Availability can change quickly. Open BookMyShow to verify and book manually.")
    return "\n".join(lines).strip()


def main() -> int:
    cfg = load_json(CONFIG_PATH, {})
    for key in ("city", "movie", "date", "venue_id", "venue_name", "min_seats"):
        if key not in cfg:
            raise RuntimeError(f"Missing '{key}' in config.json")
    if not os.environ.get("TELEGRAM_BOT_TOKEN") or not os.environ.get("TELEGRAM_CHAT_ID"):
        raise RuntimeError("Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in GitHub Actions secrets.")

    shows, total_listings = run_venue_check(cfg)
    current = collect_matches(shows)
    previous_state = load_json(STATE_PATH, {"active_matches": []})
    previous = set(previous_state.get("active_matches", []))
    current_keys = set(current)
    new_matches = {key: value for key, value in current.items() if key not in previous}

    print(
        f"Listings checked: {total_listings}; "
        f"target-venue shows checked: {len(shows)}; "
        f"matching seat blocks: {len(current)}; new blocks: {len(new_matches)}",
        flush=True,
    )

    # Send before updating state so Telegram failures are retried next run.
    if new_matches:
        telegram_send(format_alert(cfg, new_matches))

    STATE_PATH.write_text(
        json.dumps({"active_matches": sorted(current_keys)}, indent=2) + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr, flush=True)
        raise SystemExit(1)
