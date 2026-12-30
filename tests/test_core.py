"""Tests for the tap against mocked pam-stilling-feed API responses."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from email.utils import format_datetime

import pytest
import responses
from responses import GET

from singer_sdk.exceptions import FatalAPIError

from tap_arbeidsplassen.tap import Taparbeidsplassen

BASE_URL = "https://pam-stilling-feed.nav.no"

SAMPLE_CONFIG = {
    "start_date": "2026-12-20T00:00:00+01:00",
    "auth_token": "notavalidtoken",
}

ACTIVE_AD_UUID = "dcd5920a-b65e-43ff-aa19-e3761746a571"
ACTIVE_AD_2_UUID = "53f28b5b-86cb-4b77-8761-0ed5ec750c9c"
INACTIVE_AD_UUID = "aacf9c18-bcef-48c0-968e-238c5b88eff4"


def load_fixture(name: str) -> dict:
    with open(f"tests/data/{name}") as f:
        return json.load(f)


def parse_messages(stdout: str) -> list[dict]:
    """Parse Singer messages from tap stdout."""
    messages = []
    for line in stdout.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(message, dict) and "type" in message:
            messages.append(message)
    return messages


def mock_feed_endpoints(ad_overrides: dict[str, dict] | None = None) -> None:
    """Register mocked feed pages and feed ad (feedentry) endpoints.

    Args:
        ad_overrides: Map of ad uuid to alternative ``responses.add`` kwargs,
            e.g. ``{"status": 404}`` to simulate a removed ad.
    """
    responses.add(GET, f"{BASE_URL}/api/v1/feed", json=load_fixture("feed_page_1.json"))
    responses.add(
        GET,
        f"{BASE_URL}/api/v1/feed/page-2",
        json=load_fixture("feed_page_2.json"),
    )
    for fixture in (
        "feed_ad_active.json",
        "feed_ad_active_2.json",
        "feed_ad_inactive.json",
    ):
        ad = load_fixture(fixture)
        kwargs = {"json": ad}
        if ad_overrides and ad["uuid"] in ad_overrides:
            kwargs = ad_overrides[ad["uuid"]]
        responses.add(GET, f"{BASE_URL}/api/v1/feedentry/{ad['uuid']}", **kwargs)


def rfc1123(value: str) -> str:
    """Convert an ISO timestamp to the RFC-1123 format used by If-Modified-Since."""
    parsed = datetime.fromisoformat(value)
    return format_datetime(parsed.astimezone(timezone.utc), usegmt=True)


@responses.activate
def test_sync_emits_feed_ads(capsys):
    """A sync pages through the feed and emits one FeedAd per feed item."""
    mock_feed_endpoints()

    tap = Taparbeidsplassen(config=SAMPLE_CONFIG)
    tap.streams["ads"].sync(None)

    messages = parse_messages(capsys.readouterr().out)
    message_types = [m["type"] for m in messages]
    assert "SCHEMA" in message_types
    assert "STATE" in message_types

    records = [m["record"] for m in messages if m["type"] == "RECORD"]
    assert len(records) == 3

    # Each record is a full FeedAd, not a top-level feed item
    for record in records:
        assert "uuid" in record
        assert "status" in record
        assert "sistEndret" in record
        assert "_feed_entry" not in record
        assert "items" not in record

    records_by_uuid = {r["uuid"]: r for r in records}
    assert set(records_by_uuid) == {
        ACTIVE_AD_UUID,
        ACTIVE_AD_2_UUID,
        INACTIVE_AD_UUID,
    }

    active = records_by_uuid[ACTIVE_AD_UUID]
    assert active["status"] == "ACTIVE"
    assert active["ad_content"]["uuid"] == ACTIVE_AD_UUID
    assert active["ad_content"]["title"]

    # Stopped ads are masked by NAV and come back without ad_content,
    # but are still emitted.
    inactive = records_by_uuid[INACTIVE_AD_UUID]
    assert inactive["status"] == "INACTIVE"
    assert "ad_content" not in inactive

    # 2 feed page requests + 3 feed ad detail requests
    assert len(responses.calls) == 5
    requested_urls = {call.request.url for call in responses.calls}
    assert requested_urls == {
        f"{BASE_URL}/api/v1/feed",
        f"{BASE_URL}/api/v1/feed/page-2",
        f"{BASE_URL}/api/v1/feedentry/{ACTIVE_AD_UUID}",
        f"{BASE_URL}/api/v1/feedentry/{ACTIVE_AD_2_UUID}",
        f"{BASE_URL}/api/v1/feedentry/{INACTIVE_AD_UUID}",
    }

    for call in responses.calls:
        assert call.request.headers["Authorization"] == "Bearer notavalidtoken"

    # Only the first feed page request carries If-Modified-Since
    first_feed_call = responses.calls[0].request
    assert first_feed_call.url == f"{BASE_URL}/api/v1/feed"
    assert first_feed_call.headers["If-Modified-Since"] == rfc1123(
        SAMPLE_CONFIG["start_date"],
    )
    second_feed_call = next(
        call.request
        for call in responses.calls
        if call.request.url == f"{BASE_URL}/api/v1/feed/page-2"
    )
    assert "If-Modified-Since" not in second_feed_call.headers

    # The bookmark advances to the replication key of the emitted ads
    state_messages = [m for m in messages if m["type"] == "STATE"]
    bookmark = state_messages[-1]["value"]["bookmarks"]["ads"]
    assert bookmark["replication_key"] == "sistEndret"
    assert bookmark["replication_key_value"] is not None


@responses.activate
def test_resume_from_bookmark(capsys):
    """A newer state bookmark takes precedence over start_date."""
    mock_feed_endpoints()

    bookmark_value = "2026-12-27T12:00:00+01:00"
    state = {
        "bookmarks": {
            "ads": {
                "replication_key": "sistEndret",
                "replication_key_value": bookmark_value,
            },
        },
    }
    tap = Taparbeidsplassen(config=SAMPLE_CONFIG, state=state)
    tap.streams["ads"].sync(None)

    first_feed_call = responses.calls[0].request
    assert first_feed_call.url == f"{BASE_URL}/api/v1/feed"
    assert first_feed_call.headers["If-Modified-Since"] == rfc1123(bookmark_value)


@responses.activate
def test_missing_feed_ad_is_skipped(capsys):
    """An ad removed after its feed page was generated does not abort the sync."""
    mock_feed_endpoints({ACTIVE_AD_2_UUID: {"status": 404}})

    tap = Taparbeidsplassen(config=SAMPLE_CONFIG)
    tap.streams["ads"].sync(None)

    messages = parse_messages(capsys.readouterr().out)
    records = [m["record"] for m in messages if m["type"] == "RECORD"]
    assert len(records) == 2
    assert {r["uuid"] for r in records} == {ACTIVE_AD_UUID, INACTIVE_AD_UUID}


@responses.activate
def test_auth_error_fails(capsys):
    """Non-404 errors on ad detail fetches still fail the sync."""
    mock_feed_endpoints({ACTIVE_AD_UUID: {"status": 401}})

    tap = Taparbeidsplassen(config=SAMPLE_CONFIG)
    with pytest.raises(FatalAPIError, match="401"):
        tap.streams["ads"].sync(None)


def test_anonymize_text():
    """Person names, email addresses and long numbers are anonymized."""
    tap = Taparbeidsplassen(config=SAMPLE_CONFIG)
    stream = tap.streams["ads"]

    text = "Kontakt Ola Nordmann på ola.nordmann@example.com eller ring 12345678."
    result = stream._anonymize_text(text)

    assert "Ola Nordmann" not in result
    assert "ola.nordmann@example.com" not in result
    assert "12345678" not in result
    assert "N.N." in result
    assert "X" in result

    # Short numbers are left alone
    short = "Stillingsprosent 100, start 1. februar."
    assert stream._anonymize_text(short) == short
