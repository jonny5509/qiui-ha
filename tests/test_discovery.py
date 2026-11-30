"""Tests for the Bluetooth auto-detection helpers."""

from __future__ import annotations

import json
from pathlib import Path

from custom_components.qiui.ble import _service_has_qiui_profile
from custom_components.qiui.const import (
    CELLMATE,
    FAMILIES,
    KEYPOD,
    METAL_LOCK,
    METAL_SHAKE,
    PEAR_FLOWER,
    SERVICE_UUID_FAMILIES,
    SISSY_STAR,
    families_for_service_uuids,
    family_for_service_uuids,
    normalise_uuid,
    type_id_from_family,
)

MANIFEST = (
    Path(__file__).parent.parent / "custom_components" / "qiui" / "manifest.json"
)


def test_normalise_short_uuid() -> None:
    """Short, long and mixed-case UUIDs all end up in 128 bit form."""
    assert normalise_uuid("fff0") == "0000fff0-0000-1000-8000-00805f9b34fb"
    assert normalise_uuid("0xFFF0") == "0000fff0-0000-1000-8000-00805f9b34fb"
    assert normalise_uuid("12345678") == (
        "12345678-0000-1000-8000-00805f9b34fb"
    )
    assert normalise_uuid("000036F5-0000-1000-8000-00805F9B34FB") == (
        "000036f5-0000-1000-8000-00805f9b34fb"
    )


def test_family_from_advertised_uuid() -> None:
    """Advertisements identify the hardware family."""
    assert family_for_service_uuids(["fff0"]) is KEYPOD
    assert family_for_service_uuids(["ac3a"]) is PEAR_FLOWER
    assert family_for_service_uuids(["180f", "fff0"]) is KEYPOD
    assert family_for_service_uuids(["180f"]) is None
    assert family_for_service_uuids([]) is None


def test_shared_bluetooth_profiles() -> None:
    """A UUID can be shared by more than one model."""
    assert {family.key for family in families_for_service_uuids(["fee7"])} == {
        "cellmate",
        "cellmate_4g",
    }
    assert {family.key for family in families_for_service_uuids(["fee5"])} == {
        "metal_lock",
        "metal_shake",
        "sissy_star",
    }


def test_type_hint_only_for_unambiguous_family() -> None:
    """A family with a single model can fill in the type id."""
    assert type_id_from_family(METAL_LOCK) == 13
    assert type_id_from_family(KEYPOD) == 0
    assert type_id_from_family(None) == 0


def test_every_profile_is_indexed() -> None:
    """Each family with a Bluetooth profile is discoverable."""
    for family in FAMILIES:
        if family.service_uuid:
            assert normalise_uuid(family.service_uuid) in SERVICE_UUID_FAMILIES


def test_manifest_matches_the_known_profiles() -> None:
    """Home Assistant only dispatches advertisements listed in the manifest."""
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    matchers = manifest["bluetooth"]
    matched = {normalise_uuid(entry["service_uuid"]) for entry in matchers}
    expected = {
        normalise_uuid(family.service_uuid)
        for family in FAMILIES
        if family.service_uuid
    }

    assert matched == expected
    assert all(entry.get("connectable") for entry in matchers)


class _FakeChar:
    def __init__(self, uuid: str, properties: list[str]) -> None:
        self.uuid = uuid
        self.properties = properties


class _FakeService:
    def __init__(self, uuid: str, characteristics: list[_FakeChar]) -> None:
        self.uuid = uuid
        self.characteristics = characteristics


def test_service_profile_requires_expected_write_notify_chars() -> None:
    """A shared service UUID is not enough; the QIUI chars must be present."""
    service = _FakeService(
        "0000fee5-0000-1000-8000-00805f9b34fb",
        [
            _FakeChar("00003ff5-0000-1000-8000-00805f9b34fb", ["write"]),
            _FakeChar("00003ff6-0000-1000-8000-00805f9b34fb", ["notify"]),
        ],
    )

    assert _service_has_qiui_profile(service, METAL_LOCK)
    assert _service_has_qiui_profile(service, METAL_SHAKE)
    assert _service_has_qiui_profile(service, SISSY_STAR)


def test_service_profile_rejects_lookalike_service() -> None:
    """A non-QIUI device using the same service UUID should not match."""
    service = _FakeService(
        "0000fee5-0000-1000-8000-00805f9b34fb",
        [
            _FakeChar("0000abcd-0000-1000-8000-00805f9b34fb", ["write"]),
            _FakeChar("0000abce-0000-1000-8000-00805f9b34fb", ["notify"]),
        ],
    )

    assert not _service_has_qiui_profile(service, METAL_LOCK)
    assert not _service_has_qiui_profile(service, METAL_SHAKE)
    assert not _service_has_qiui_profile(service, SISSY_STAR)


def test_service_profile_checks_properties() -> None:
    """Characteristic UUIDs alone are not enough; properties must match."""
    service = _FakeService(
        "0000fff0-0000-1000-8000-00805f9b34fb",
        [
            _FakeChar("0000fff1-0000-1000-8000-00805f9b34fb", ["notify"]),
            _FakeChar("0000fff2-0000-1000-8000-00805f9b34fb", ["write"]),
        ],
    )

    assert not _service_has_qiui_profile(service, KEYPOD)


def test_service_profile_accepts_write_without_response() -> None:
    """QIUI devices may expose write-without-response/indicate variants."""
    service = _FakeService(
        "0000ac3a-0000-1000-8000-00805f9b34fb",
        [
            _FakeChar(
                "0000ac3b-0000-1000-8000-00805f9b34fb",
                ["write-without-response"],
            ),
            _FakeChar("0000ac3c-0000-1000-8000-00805f9b34fb", ["indicate"]),
        ],
    )

    assert _service_has_qiui_profile(service, PEAR_FLOWER)
    assert not _service_has_qiui_profile(service, CELLMATE)
