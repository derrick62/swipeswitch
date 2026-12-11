# SwipeSwitch Installation & Uninstallation Guide

This guide covers installing and uninstalling **SwipeSwitch** on Debian-based Linux distributions (Debian, Ubuntu, Linux Mint, Pop!_OS, Kali Linux, MX Linux, and derivatives) running an **X11** desktop session.

> **Note:** SwipeSwitch requires **X11** (`DISPLAY` set, `WAYLAND_DISPLAY` unset). Wayland sessions are not supported.

---

## 1. Installing the `.deb` Package (Recommended)

### Prerequisites
- A Debian-based distribution with APT and `systemd` user sessions.
- An X11 desktop session (e.g., XFCE, GNOME on Xorg, Cinnamon, MATE, KDE Plasma on X11, Openbox).
- A gesture-capable touchpad supported by `libinput`.

### Install steps
1. Download `swipeswitch_0.3.7_all.deb` (and optionally verify its checksum against `SHA256SUMS`):
   ```bash
   sha256sum -c SHA256SUMS --ignore-missing
   ```
2. Install the package with `apt` so all dependencies (`python3-gi`, `gir1.2-gtk-3.0`, `gir1.2-wnck-3.0`, `gir1.2-gdkpixbuf-2.0`, `python3-pil`, `libinput-tools`, `wmctrl`, `systemd`, and `python3-tomli` on Python 3.10 systems) are resolved automatically:
   ```bash
   sudo apt update
   sudo apt install ./swipeswitch_0.3.7_all.deb
   ```
3. Verify your environment and touchpad detection in your X11 session:
   ```bash
   swipeswitch --check
   ```
4. *(Optional)* If `swipeswitch --check` reports a permission error reading `/dev/input/event*`, add your user to the `input` group and log out/back in:
   ```bash
   sudo usermod -aG input "$USER"
   ```
5. *(Optional)* Check for competing gesture daemons (`libinput-gestures`, `touchegg`, `fusuma`, `gebaar`):
   ```bash
   swipeswitch-conflicts --resolve
   ```
6. Open **SwipeSwitch Control Panel** from your applications menu (or run `swipeswitch-control`), then click **Start SwipeSwitch**.

---

## 2. Installing from Source

### Option A: User-local installer (`install.sh`)
1. Install system dependencies:
   ```bash
   sudo apt update
   sudo apt install python3 python3-gi gir1.2-gtk-3.0 gir1.2-wnck-3.0 \
     gir1.2-gdkpixbuf-2.0 python3-pil libinput-tools coreutils wmctrl systemd
   ```
   On distributions with Python 3.10 (e.g., Ubuntu 22.04 / Linux Mint 21), also install:
   ```bash
   sudo apt install python3-tomli
   ```
2. Run the installer from the repository root:
   ```bash
   ./install.sh
   ```
   This installs SwipeSwitch into `~/.local/share/swipeswitch`, creates user launchers, sets up the user systemd unit, and preserves any existing `~/.config/swipeswitch/config.toml`.

### Option B: Editable development install
```bash
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -e .
swipeswitch-control
```

---

## 3. Uninstalling SwipeSwitch

### If installed via `.deb`
1. Stop the user service and disable login autostart (if enabled):
   ```bash
   systemctl --user stop swipeswitch.service || true
   rm -f ~/.config/autostart/swipeswitch-daemon.desktop
   ```
2. Remove the Debian package:
   ```bash
   sudo apt remove swipeswitch
   ```
   *(Use `sudo apt purge swipeswitch` if you also want APT to remove any system-level package state.)*
3. *(Optional)* Remove your personal configuration if you do not plan to reinstall:
   ```bash
   rm -rf ~/.config/swipeswitch
   ```

### If installed via `install.sh`
1. Stop the user service and run the uninstaller:
   ```bash
   systemctl --user stop swipeswitch.service || true
   ./uninstall.sh
   ```
2. *(Optional)* Remove your personal configuration and autostart entry:
   ```bash
   rm -rf ~/.config/swipeswitch ~/.config/autostart/swipeswitch-daemon.desktop
   ```
