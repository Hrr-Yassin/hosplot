# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply saved device policies before hostapd can accept any stations."""
from control import Controller
from devices import Devices

if __name__ == '__main__':
    Devices(Controller()).prepare()
