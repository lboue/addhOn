# Copyright (C) 2026 tis24dev
# SPDX-License-Identifier: AGPL-3.0-or-later

"""IP address of an appliance on the local network.

The hOn cloud reports only the MAC. Home Assistant's DHCP discovery knows the IP:
the MAC is declared as a connection of the device, the manifest asks for the
`registered_devices` matches, and the config flow hands each one to `async_store_ip`.
The addresses are kept in memory, outside `hass.data[DOMAIN]`, whose emptiness means
that no config entry is left.
"""
from __future__ import annotations

import ipaddress

from .const import DOMAIN

DATA_IP_ADDRESSES = f"{DOMAIN}_ip_addresses"
SIGNAL_IP_ADDRESS = f"{DOMAIN}_ip_address_updated"

_HEX = frozenset("0123456789abcdef")


def normalize_mac(value: object) -> str | None:
    """`aa:bb:cc:dd:ee:ff` for a usable MAC in any common notation, else None."""
    if not isinstance(value, str):
        return None
    digits = value.strip().lower()
    for separator in ":-.":
        digits = digits.replace(separator, "")
    if len(digits) != 12 or not set(digits) <= _HEX:
        return None
    # Placeholders: shared by unrelated devices, they would merge them into one.
    if digits in ("0" * 12, "f" * 12):
        return None
    return ":".join(digits[i : i + 2] for i in range(0, 12, 2))


def valid_ip(value: object) -> str | None:
    """`value` as a normalized IP address, or None."""
    if not isinstance(value, str):
        return None
    try:
        return ipaddress.ip_address(value).compressed
    except ValueError:
        return None


def stored_ip(hass, mac: str) -> str | None:
    """The last IP discovered for a normalized MAC since Home Assistant started."""
    return hass.data.get(DATA_IP_ADDRESSES, {}).get(mac)


def async_store_ip(hass, mac: object, ip: object) -> None:
    """Remember a discovered address and tell the sensors about it."""
    # Lazy import: config_flow must stay importable without the dispatcher.
    from homeassistant.helpers.dispatcher import async_dispatcher_send

    address, normalized = valid_ip(ip), normalize_mac(mac)
    if address is None or normalized is None:
        return
    hass.data.setdefault(DATA_IP_ADDRESSES, {})[normalized] = address
    async_dispatcher_send(hass, SIGNAL_IP_ADDRESS)
