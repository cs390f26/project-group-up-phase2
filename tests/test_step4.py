from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

import pytest
from sample_events import KICKOFF

from findatime.app import create_app
from findatime.app_logic import FindATimeApp
from findatime.db import DatabaseUnavailableError, EventStorage
from findatime.settings import ensure_settings, local_settings


def test_development_defaults(monkeypatch):
    for key in ("APP_ENV", "DYNAMODB_ENDPOINT_URL", "CORS_ORIGINS",
                "AWS_DEFAULT_REGION", "EVENTS_TABLE_NAME"):
        monkeypatch.delenv(key, raising=False)
    assert ensure_settings() == {
        "APP_ENV": "development",
        "DYNAMODB_ENDPOINT_URL": "http://localhost:8000",
        "AWS_DEFAULT_REGION": "us-east-1",
        "EVENTS_TABLE_NAME": "Events",
        "CORS_ORIGINS": ["http://localhost:8080", "http://127.0.0.1:8080"],
    }


def test_production_uses_managed_dynamodb(monkeypatch):
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-west-2")
    monkeypatch.setenv("EVENTS_TABLE_NAME", "ProductionEvents")
    monkeypatch.setenv("DYNAMODB_ENDPOINT_URL", "http://localhost:8000")
    with patch("findatime.db.boto3.Session") as session:
        create_app()
        session.assert_called_once_with()
        resource = session.return_value.resource
        assert resource.call_args.args == ("dynamodb",)
        options = resource.call_args.kwargs
        assert options["endpoint_url"] is None
        assert options["region_name"] == "us-west-2"
        assert options["config"].ignore_configured_endpoint_urls
        assert set(options) == {"endpoint_url", "region_name", "config"}
        resource.return_value.Table.assert_called_once_with("ProductionEvents")
    with pytest.raises(RuntimeError):
        local_settings()


@pytest.mark.parametrize("environment, endpoint", [
    ("develop", "http://localhost:8000"),
    ("development", ""),
    ("development", "https://dynamodb.us-east-1.amazonaws.com"),
    ("development", "http://localhost.example.com"),
])
def test_reject_unsafe_local_settings(monkeypatch, environment, endpoint):
    monkeypatch.setenv("APP_ENV", environment)
    monkeypatch.setenv("DYNAMODB_ENDPOINT_URL", endpoint)
    with pytest.raises(RuntimeError):
        local_settings()


def test_configurable_cors_origins(app_logic, monkeypatch):
    site = "http://example.s3-website-us-east-1.amazonaws.com"
    monkeypatch.setenv("CORS_ORIGINS", f"{site}, https://example.org ")
    client = create_app(app_logic).test_client()
    for origin in (site, "https://example.org"):
        response = client.get("/health", headers={"Origin": origin})
        assert response.headers["Access-Control-Allow-Origin"] == origin
    response = client.get("/health", headers={"Origin": "http://localhost:8080"})
    assert "Access-Control-Allow-Origin" not in response.headers


def test_concurrent_responses(store):
    store.add_event(KICKOFF)
    settings = local_settings()
    names = ["Ann", "Ben", "Cal", "Dan", "Eve", "Flo"]
    ready = Barrier(len(names))

    class SynchronizedStorage(EventStorage):
        def get_event(self, event_id):
            event = super().get_event(event_id)
            ready.wait(timeout=15)  # All participants read before anyone writes.
            return event

    def respond(name):
        storage = SynchronizedStorage(
            settings["EVENTS_TABLE_NAME"], settings["AWS_DEFAULT_REGION"],
            settings["DYNAMODB_ENDPOINT_URL"],
        )
        slots = ["slot_1", "slot_2"] if name in names[:3] else ["slot_1"]
        return FindATimeApp(storage).submit_response(KICKOFF.event_id, name, slots)

    with ThreadPoolExecutor(max_workers=len(names)) as pool:
        results = list(pool.map(respond, names))

    assert sorted(result.attendee_count for result in results) == list(range(1, 7))
    for result in results:
        first, second = result.time_slots[:2]
        assert first["tally"] == len(first["attendees"]) == result.attendee_count
        assert second["tally"] == len(second["attendees"])
        assert set(second["attendees"]) == set(first["attendees"]).intersection(names[:3])

    stored = store.get_event(KICKOFF.event_id)
    assert [slot["tally"] for slot in stored.slots] == [6, 3, 0, 0]
    assert sorted(stored.slots[0]["attendees"]) == names
    assert sorted(stored.slots[1]["attendees"]) == names[:3]
    assert FindATimeApp(store).get_results(KICKOFF.event_id).winning_slot_ids == ["slot_1"]


def test_duplicate_slots_and_repeated_names(app_logic, store):
    store.add_event(KICKOFF)
    for _ in range(2):
        result = app_logic.submit_response(KICKOFF.event_id, "Ann", ["slot_1", "slot_1"])
    assert result.attendee_count == 1
    assert result.time_slots[0]["attendees"] == ["Ann", "Ann"]
    assert result.time_slots[0]["tally"] == 2


def test_deleted_event_stays_missing(store, client, monkeypatch):
    store.add_event(KICKOFF)
    original = store.record_response

    def delete_before_write(*args):
        store.delete_all_events()
        return original(*args)

    monkeypatch.setattr(store, "record_response", delete_before_write)
    response = client.post(f"/events/{KICKOFF.event_id}/responses", json={
        "responderName": "Ann", "selectedSlotIds": ["slot_1"],
    })
    assert response.status_code == 404
    assert response.json["error"]["code"] == "EVENT_NOT_FOUND"
    assert store.get_event(KICKOFF.event_id) is None
    with pytest.raises(DatabaseUnavailableError):
        store.update_event(KICKOFF)
    assert store.get_event(KICKOFF.event_id) is None
