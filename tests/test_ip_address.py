# Copyright (C) 2026 tis24dev
# SPDX-License-Identifier: AGPL-3.0-or-later

"""The MAC on the device card and the IP address sensor fed by DHCP discovery."""
from __future__ import annotations

import json
import types
import unittest
from pathlib import Path

# Both install the Home Assistant stubs the imports below need.
from tests import test_config_flow_reauth as _flow  # noqa: F401
from tests import test_laundry_centre as _lc  # noqa: F401

from custom_components.addhon import ip_address, sensor
from custom_components.addhon.base_entity import HonBaseEntity
from custom_components.addhon.config_flow import ConfigFlow

MAC = "aa:bb:cc:dd:ee:ff"
ROOT = Path(__file__).resolve().parents[1]


def _coordinator(mac="AA-BB-CC-DD-EE-FF", **attributes):
    data = {"id-1": {"name": "Washer", "model": "M", "mac": mac, "attributes": attributes}}
    return types.SimpleNamespace(
        data=data, last_update_success=True, hass=types.SimpleNamespace(data={})
    )


def _sensor(coordinator, last_state=None):
    entity = sensor.HonIpAddressSensor(coordinator, "id-1", MAC)
    entity.hass = coordinator.hass
    entity.writes = 0
    entity.removers = []

    def write() -> None:
        entity.writes += 1

    async def last():
        return None if last_state is None else types.SimpleNamespace(state=last_state)

    entity.async_write_ha_state = write
    entity.async_on_remove = entity.removers.append
    entity.async_get_last_state = last
    return entity


async def _discover(hass, mac="aabbccddeeff", ip="192.168.1.42"):
    flow = ConfigFlow()
    flow.hass = hass
    flow.async_abort = lambda *, reason: {"type": "abort", "reason": reason}
    return await flow.async_step_dhcp(
        types.SimpleNamespace(macaddress=mac, ip=ip, hostname="x")
    )


class MacTest(unittest.TestCase):
    def test_notations(self) -> None:
        for raw in ("AA-BB-CC-DD-EE-FF", "aa:bb:cc:dd:ee:ff", "aabbccddeeff"):
            self.assertEqual(MAC, ip_address.normalize_mac(raw))

    def test_unusable_values(self) -> None:
        for raw in (None, "", "mac-1", "zz:bb:cc:dd:ee:ff", "00:00:00:00:00:00", "f" * 12):
            self.assertIsNone(ip_address.normalize_mac(raw), raw)

    def test_device_card(self) -> None:
        info = HonBaseEntity(_coordinator(), "id-1").device_info
        self.assertEqual({("mac", MAC)}, info["connections"])
        self.assertNotIn(
            "connections", HonBaseEntity(_coordinator(mac=""), "id-1").device_info
        )

    def test_a_laundry_centre_unit_does_not_claim_the_mac(self) -> None:
        entity = HonBaseEntity(_coordinator(), "id-1")
        entity._unit = "WM"
        self.assertNotIn("connections", entity.device_info)

    def test_manifest_asks_for_registered_devices(self) -> None:
        path = ROOT / "custom_components" / "addhon" / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual([{"registered_devices": True}], manifest["dhcp"])


class IpSensorTest(unittest.IsolatedAsyncioTestCase):
    async def test_discovery_updates_the_sensor(self) -> None:
        coordinator = _coordinator()
        entity = _sensor(coordinator)
        await entity.async_added_to_hass()
        self.assertIsNone(entity.native_value)

        result = await _discover(coordinator.hass)
        self.assertEqual("already_configured", result["reason"])
        self.assertEqual("192.168.1.42", entity.native_value)
        self.assertEqual(1, entity.writes)

    async def test_another_mac_or_a_bad_address_changes_nothing(self) -> None:
        coordinator = _coordinator()
        entity = _sensor(coordinator)
        await _discover(coordinator.hass, mac="112233445566")
        await _discover(coordinator.hass, ip="nonsense")
        self.assertIsNone(entity.native_value)

    async def test_restored_until_discovered(self) -> None:
        coordinator = _coordinator()
        entity = _sensor(coordinator, "192.168.1.7")
        await entity.async_added_to_hass()
        self.assertEqual("192.168.1.7", entity.native_value)
        await _discover(coordinator.hass)
        self.assertEqual("192.168.1.42", entity.native_value)

    async def test_unknown_is_not_restored(self) -> None:
        for state in ("unknown", "unavailable"):
            entity = _sensor(_coordinator(), state)
            await entity.async_added_to_hass()
            self.assertIsNone(entity.native_value)

    async def test_stays_available_when_the_appliance_is_offline(self) -> None:
        self.assertTrue(_sensor(_coordinator(available=False)).available)

    async def test_created_only_with_a_mac(self) -> None:
        for mac, expected in ((MAC, 1), ("", 0)):
            coordinator = _coordinator(mac=mac)
            entry = types.SimpleNamespace(entry_id="e", options={})
            coordinator.hass.data["addhon"] = {"e": {"coordinator": coordinator}}
            added: list = []
            await sensor.async_setup_entry(coordinator.hass, entry, added.extend)
            found = [e for e in added if isinstance(e, sensor.HonIpAddressSensor)]
            self.assertEqual(expected, len(found))


if __name__ == "__main__":
    unittest.main()
