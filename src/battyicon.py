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
from dbus.mainloop.glib import DBusGMainLoop
from PyQt6 import QtWidgets
from PyQt6 import QtGui
from PyQt6 import QtCore
import argparse
import signal
import sys

class Battery:
    """Gets, updates and holds the battery data.

    An existing Dbus system bus must be passed to the constructor to get
    reused.
    A callback must be passed, which will get called every time relevant
    Dbus battery properties change. This enable an event based monitoring
    in comparison to the timed polling monitoring it used before.

    Attributes:
    self.time_to_empty
    self.time_to_full
    self.percentage
    self.state
    """
    state_map = {
        0: "unknown",
        1: "charging",
        2: "discharging",
        3: "empty",
        4: "fully-charged",
        5: "pending-charge",
        6: "pending-discharge"
        }

    def __init__(self, system_bus, battery_path, callback):
        self.battery_path = battery_path
        self.system_bus = system_bus
        self.on_properties_changed_callback = callback

        self.system_bus.add_signal_receiver(
            self.on_properties_changed,
            "PropertiesChanged",
            dbus_interface="org.freedesktop.DBus.Properties",
            bus_name="org.freedesktop.UPower",
            path=self.battery_path
            )
        self.update_props()

    def on_properties_changed(self, interface, changed, invalidated):
        for i in changed:
            if i in ["State", "Percentage", "TimeToFull", "TimeToEmpty"]:
                self.update_props()
                self.on_properties_changed_callback()

    def update_props(self):
        props_proxy = self.system_bus.get_object("org.freedesktop.UPower", self.battery_path)
        props_interface = dbus.Interface(props_proxy, dbus_interface="org.freedesktop.DBus.Properties")

        self.time_to_empty = int(props_interface.Get("org.freedesktop.UPower.Device", "TimeToEmpty"))
        self.time_to_full = int(props_interface.Get("org.freedesktop.UPower.Device", "TimeToFull"))
        self.percentage = int(props_interface.Get("org.freedesktop.UPower.Device", "Percentage"))
        self.state = Battery.state_map[props_interface.Get("org.freedesktop.UPower.Device", "State")]
#        # debug
#        self.time_to_empty = 3600
#        self.time_to_full = 0
#        self.percentage = 89
#        self.state = "discharging"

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
    icon_name_threshold_mapping = {
        "battery-empty": 0,
        "battery-level-10": 10,
        "battery-level-20": 20,
        "battery-level-30": 30,
        "battery-level-40": 40,
        "battery-level-50": 50,
        "battery-level-60": 60,
        "battery-level-70": 70,
        "battery-level-80": 80,
        "battery-level-90": 90,
        "battery-level-100": 99,
        "battery-full": 100
        }

    def __init__(self):
        signal.signal(signal.SIGINT, self.signal_handler)

        self.system_bus = dbus.SystemBus()
        self.notifications = Notification()
        self.battery_low_level_notified = False

    def run(self):
        self.batteries = self.get_batteries()
        self.options = self.get_options(self.batteries)
        self.battery = Battery(
            self.system_bus,
            self.batteries[self.options.battery],
            self.update_icon
            )
        self.application = QtWidgets.QApplication([])
        self.create_tray_icon()
        self.create_context_menu()
        self.set_tooltip()
        self.application.exec()

    def get_batteries(self):
        batteries = {}
        upower_proxy = self.system_bus.get_object("org.freedesktop.UPower", "/org/freedesktop/UPower")
        devices = upower_proxy.EnumerateDevices(dbus_interface="org.freedesktop.UPower")
        for device in devices:
            device_proxy = self.system_bus.get_object("org.freedesktop.UPower", device)
            device_interface = dbus.Interface(device_proxy, "org.freedesktop.DBus.Properties")
            device_props = device_interface.GetAll("org.freedesktop.UPower.Device")
            if device_props["Type"] == 2 and device_props["PowerSupply"]:
                batteries[device_props["NativePath"]] = device
        if not batteries:
            print("No batteries found. Exiting")
            sys.exit(1)
        return batteries

    def get_options(self, batteries):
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
            "-b",
            "--battery",
            choices=[str(i) for i in batteries.keys()],
            default=[str(i) for i in batteries.keys()][0],
            help="The battery to monitor"
            )
        return parser.parse_args()

    def create_tray_icon(self):
        icon_name = self.get_icon_name(self.battery.percentage, self.battery.state)
        icon = QtGui.QIcon.fromTheme(icon_name)
        self.tray_icon = QtWidgets.QSystemTrayIcon(icon)
        self.set_tooltip()
        self.tray_icon.show()

    def update_icon(self):
        icon_name = self.get_icon_name(self.battery.percentage, self.battery.state)
        icon = QtGui.QIcon.fromTheme(icon_name)
        self.tray_icon.setIcon(icon)
        self.set_tooltip()
        self.handle_notifications()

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

    def get_icon_name(self, load_percentage, state):
        """Returns an icon name according to the battery's state.

        It goes through the mapping dict until it finds the appropriate
        icon name and optionally appends the -charging and -symbolic suffixes.
        """
        for icon_name, threshold in Battyicon.icon_name_threshold_mapping.items():
            if load_percentage <= threshold:
                if state in ("charging", "pending-charge"):
                    icon_name += "-charging"
                if self.options.icons == "symbolic":
                    icon_name += "-symbolic"
                return icon_name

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

def run():
    DBusGMainLoop(set_as_default=True)
    app = Battyicon()
    app.run()

if __name__ == "__main__":
    run()
