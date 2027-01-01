# SPDX-License-Identifier: GPL-3.0-or-later
"""Errors whose messages are safe to show to desktop clients."""


class ControlError(Exception):
    pass


class ServiceQueryError(ControlError):
    """systemd did not answer, which says nothing about the hotspot itself."""
