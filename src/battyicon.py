#!/usr/bin/env python

# battyicon
# Copyright (C) 2024-2026 Dino Duratović <dinomol at mail dot com>
#
# This program is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program.  If not, see <http://www.gnu.org/licenses/>.

import dbus
from PyQt6 import QtWidgets
from PyQt6 import QtGui
from PyQt6 import QtCore
import argparse
import signal
import sys

BUS = dbus.SystemBus()

class Battery:
    """Gets, updates and holds the battery data.

    Constructed with a battery object path (gotten from UPower), it
    gets the required properties and exposes them as instance attributes.

    Attributes:
    self.time_to_empty
    self.time_to_full
    self.percentage
    self.state
    """
    def __init__(self, battery_path):
        self.battery_path = battery_path
        self.update_props()

    def update_props(self):
        state_map = {
            0: "unknown",
            1: "charging",
            2: "discharging",
            3: "empty",
            4: "fully-charged",
            5: "pending-charge",
            6: "pending-discharge"
            }

        props_proxy = BUS.get_object("org.freedesktop.UPower", self.battery_path)
        props_interface = dbus.Interface(props_proxy, dbus_interface="org.freedesktop.DBus.Properties")

        self.time_to_empty = int(props_interface.Get("org.freedesktop.UPower.Device", "TimeToEmpty"))
        self.time_to_full = int(props_interface.Get("org.freedesktop.UPower.Device", "TimeToFull"))
        self.percentage = int(props_interface.Get("org.freedesktop.UPower.Device", "Percentage"))
        self.state = state_map[props_interface.Get("org.freedesktop.UPower.Device", "State")]

class Battyicon():
    """The GUI part which sits in the system tray.

    It creates an instance of Battery(), updating and holding its data.
    It then creates a Qt system tray widget, modifies
    it according to the battery data and displays a tooltip with additional
    info.
    It takes an UPower exposed Dbus name for the battery, an icon
    type and update interval as arguments, all of which are passed
    through via command line arguments.

    """
    application_name = "Battyicon"

    def __init__(self, battery_path, icon_type, update_interval):

        self.battery = Battery(battery_path)

        signal.signal(signal.SIGINT, self.signal_handler)

        self.icon_type = icon_type
        # in milliseconds
        self.update_interval = update_interval * 1000
        self.battery_low_level_notified = False

        self.application = QtWidgets.QApplication([])
        icon_name = self.get_icon_name()
        self.create_tray_icon(icon_name)
        self.create_context_menu()
        self.set_tooltip()
        self.notifications = Notification()
        self.start_icon_update()
        self.application.exec()

    def create_tray_icon(self, icon_name):
        icon = QtGui.QIcon.fromTheme(icon_name)
        self.tray_icon = QtWidgets.QSystemTrayIcon(icon)
        self.tray_icon.show()

    def create_context_menu(self):
        self.context_menu = QtWidgets.QMenu()
        self.quit_button = QtGui.QAction("Quit")
        self.quit_button.triggered.connect(self.quit_button_pressed)
        self.context_menu.addAction(self.quit_button)
        self.tray_icon.setContextMenu(self.context_menu)

    def quit_button_pressed(self):
        self.application.quit()

    def set_tooltip(self):
        time_to_full_pretty = seconds_to_pretty_string(self.battery.time_to_full)
        time_to_empty_pretty = seconds_to_pretty_string(self.battery.time_to_empty)
        if self.battery.state == "charging" and self.battery.time_to_full:
            message = "Battery charging | {}% charged\n{} until charged".format(
                self.battery.percentage, time_to_full_pretty
                )
        elif self.battery.state == "charging" and not self.battery.time_to_full:
            message = "Battery charging | {}% charged\nCalculating the time until charged...".format(
                self.battery.percentage
                )
        elif self.battery.state == "discharging" and self.battery.time_to_empty:
            message = "Battery discharging | {}% remaining\n{} until empty".format(
                self.battery.percentage, time_to_empty_pretty
                )
        elif self.battery.state == "discharging" and not self.battery.time_to_empty:
            message = "Battery discharging | {}% left\nCalculating the remaining time...".format(
                self.battery.percentage
                )
        elif self.battery.state == "fully-charged":
            message = "Battery fully charged"
        elif self.battery.state == "pending-charge":
            message = "Power-supply plugged in, not charging\n{}% charged".format(
                self.battery.percentage
                )
        self.tray_icon.setToolTip(message)

    def update_icon(self):
        self.battery.update_props()
        icon_name = self.get_icon_name()
        icon = QtGui.QIcon.fromTheme(icon_name)
        self.tray_icon.setIcon(icon)
        self.set_tooltip()
        self.handle_notifications()

    def handle_notifications(self):
        if self.battery.percentage < 10 and not self.battery_low_level_notified:
            self.notifications.show_notification(
                "battery-caution",
                "Battery low",
                "Battery level below 10%. Consider charging it"
                )
            self.battery_low_level_notified = True
        # reset notifications once charge-level is again above 10%
        elif self.battery.percentage >= 10 and self.battery_low_level_notified:
            self.battery_low_level_notified = False

    def start_icon_update(self):
        self.timer = QtCore.QTimer()
        self.timer.timeout.connect(self.update_icon)
        self.timer.start(self.update_interval)

    def get_icon_name(self):
        standard_icons = {
            "normal": {
                (0, 5): "gpm-battery-000",
                (6, 20): "gpm-battery-020",
                (21, 40): "gpm-battery-040",
                (41, 60): "gpm-battery-060",
                (61, 80): "gpm-battery-080",
                (81, 100): "gpm-battery-100"
                },
            "charging": {
                (0, 5): "gpm-battery-000-charging",
                (6, 20): "gpm-battery-020-charging",
                (21, 40): "gpm-battery-040-charging",
                (41, 60): "gpm-battery-060-charging",
                (61, 80): "gpm-battery-080-charging",
                (81, 100): "gpm-battery-100-charging"
                }
            }
        symbolic_icons = {
            "normal": {
                (0, 5): "battery-level-0-symbolic",
                (6, 20): "battery-level-20-symbolic",
                (21, 40): "battery-level-40-symbolic",
                (41, 60): "battery-level-60-symbolic",
                (61, 80): "battery-level-80-symbolic",
                (81, 100): "battery-level-100-symbolic"
                },
            "charging": {
                (0, 5): "battery-level-0-charging-symbolic",
                (6, 20): "battery-level-20-charging-symbolic",
                (21, 40): "battery-level-40-charging-symbolic",
                (41, 60): "battery-level-60-charging-symbolic",
                (61, 80): "battery-level-80-charging-symbolic",
                (81, 100): "battery-level-100-charging-symbolic"
                }
            }
        if self.icon_type == "standard" and self.battery.state != "charging":
            icon_set = standard_icons["normal"]
        elif self.icon_type == "standard" and self.battery.state == "charging":
            icon_set = standard_icons["charging"]
        elif self.icon_type == "symbolic" and self.battery.state != "charging":
            icon_set = symbolic_icons["normal"]
        elif self.icon_type == "symbolic" and self.battery.state == "charging":
            icon_set = symbolic_icons["charging"]

        for (start, end), icon_name in icon_set.items():
            if start <= self.battery.percentage <= end:
                icon = icon_name
        return icon

    def signal_handler(self, signum, frame):
        self.application.quit()
        print()

class Notification:
    def __init__(self):
        session_bus = dbus.SessionBus()
        notify_obj = session_bus.get_object("org.freedesktop.Notifications", "/org/freedesktop/Notifications")
        self.notify_iface = dbus.Interface(notify_obj, "org.freedesktop.Notifications")

        self.id = 0
        self.low_notified = False
        self.full_notified = False
        self.timeout = 5000

    def show_notification(self, icon, summary, body):
        self.id = self.notify_iface.Notify(
            Battyicon.application_name,
            self.id,
            icon,
            summary,
            body,
            [],
            {},
            self.timeout
            )

def seconds_to_pretty_string(seconds):
    if seconds == 0:
        return None
    hours = seconds // 3600
    minutes = (seconds % 3600) // 60
    return "{:0>2}:{:0>2}".format(hours, minutes)

def get_batteries():
    batteries = {}
    upower_proxy = BUS.get_object("org.freedesktop.UPower", "/org/freedesktop/UPower")
    devices = upower_proxy.EnumerateDevices(dbus_interface="org.freedesktop.UPower")
    for device in devices:
        device_proxy = BUS.get_object("org.freedesktop.UPower", device)
        device_interface = dbus.Interface(device_proxy, "org.freedesktop.DBus.Properties")
        device_props = device_interface.GetAll("org.freedesktop.UPower.Device")
        if device_props["Type"] == 2 and device_props["PowerSupply"]:
            batteries[device_props["NativePath"]] = device
    return batteries

def get_options(batteries):
    description_string = "Displays a battery tray icon"
    parser = argparse.ArgumentParser(description=description_string)
    parser.add_argument(
        "-i",
        "--icons",
        choices=["standard", "symbolic"],
        default="standard",
        help="icon type to use"
        )
    parser.add_argument(
        "-u",
        "--update",
        type=int,
        default=2,
        metavar="SECONDS",
        help="update interval (seconds) for the tray icon. Default: %(default)s"
        )
    parser.add_argument(
        "-b",
        "--battery",
        choices=[str(i) for i in batteries.keys()],
        default=[str(i) for i in batteries.keys()][0],
        help="The battery to monitor"
        )
    args = parser.parse_args()
    return args

def run():
    batteries = get_batteries()
    if not batteries:
        print("No batteries found. Exiting.")
        sys.exit(1)

    options = get_options(batteries)
    app = Battyicon(batteries[options.battery], options.icons, options.update)

if __name__ == "__main__":
    run()
