# Battyicon

Battyicon is a simple battery tray icon written in Python and Qt6 that
works with Wayland. Wayland compatibility was the primary driving force
for creating this, since the other battery tray programs that I used 
didn't work with Wayland.

## How to use

* install (Arch Linux users can use [this PKGBUILD](https://raw.githubusercontent.com/dglava/pkgbuilds/master/battyicon-git/PKGBUILD))
* run `battyicon`, ideally starting it with your desktop session
* see `battyicon --help` for the available options

## Dependecies

* Python
* PyQt6
* Python-Dbus
* UPower
