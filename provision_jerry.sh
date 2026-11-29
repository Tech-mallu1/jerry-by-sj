#!/usr/bin/env bash
# Makes Jerry the Device Owner (one time). Run on a PC with adb, phone connected by USB debugging.
# Requirements: NO Google/Xiaomi accounts signed in on the phone while this runs (remove them in Settings > Accounts,
# add them back afterwards). On Xiaomi also enable "USB debugging (Security settings)" in Developer options.
# Undo any time: Jerry app > Device power and updates > Release Device Owner.
set -e
PKG=com.techmallu.jerry
APK="${1:-app-debug.apk}"
command -v adb >/dev/null || { echo "adb not found"; exit 1; }
adb get-state >/dev/null || { echo "No phone connected."; exit 1; }
echo "Accounts on the phone (must be none):"
adb shell dumpsys account | grep -c "Account {" || true
[ -f "$APK" ] && adb install -r "$APK"
adb shell dpm set-device-owner "$PKG/.AdminReceiver"
echo "Done. Open Jerry > Device power and updates > Refresh, then Grant permissions."
