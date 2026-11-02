#!/usr/bin/python3
"""Apply saved device policies before hostapd can accept any stations."""
from control import Controller
from devices import Devices

if __name__ == '__main__':
    Devices(Controller()).prepare()
