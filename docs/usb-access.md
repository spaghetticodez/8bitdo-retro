# USB access on Omarchy

**If Read USB shows your settings, stop here.** No additional packages or rules are needed. Check the keyboard and mouse separately.

## Check the connection first

1. Connect one supported device of each type by data cable in wired mode. A receiver can be detected but cannot be used to configure the device.
2. In your active local desktop session, open the popup and choose **Rescan**. This only checks which devices are present. If yours is missing, check the cable and mode. If multiple devices of one type appear, disconnect the extras.
3. Select the device and choose **Read USB**. The query sends a request and reads its reply, so the configuration interface needs both read and write access. This action does not change settings.

From the repository root, `python3 -m retro scan` and `python3 -m retro show keyboard` (or `show mouse`) perform the equivalent discovery and read checks.

## USB access denied

Linux refused to open the configuration interface. This is not a diagnosis of a missing package. Reconnect the device while logged in locally, rescan, and try **Read USB** again. If this is your only keyboard, have an alternate way to interact with the desktop before disconnecting it.

Check the installed rules package with `pacman -Q steam-devices`. If present, skip installation. Other access policies can work too.

If the package is missing, an administrator on Omarchy can review `pacman -Si steam-devices`. In the Omarchy menu, **Install → Package** lists packages. Selecting `steam-devices` and accepting the selection starts installation; review the package first. Alternatively, run:

```sh
omarchy pkg add steam-devices
```

This is a system-wide change, not part of plugin installation. The package supplies udev rules and does not require the Steam client. Its rules cover **other hardware and interfaces too**, not just these two configuration nodes. Only install it if that scope is appropriate. The popup displays instructions; it never runs the command.

Reconnect the device, choose **Rescan**, then **Read USB**. A package being installed or a device appearing in the list does not prove access. No shell restart should be needed.

## Still blocked?

- Check that the local session is active (`loginctl session-status`). A remote session may not receive local device access.
- Ask an administrator to check the udev rules and effective ACL for the current `hidraw` node on USB interface 02 (wired 85HE `2dc8:5200`, wired R8 `2dc8:5205`). Node numbers can change after reconnecting. Do not make all nodes writable or run the plugin as root.
- For a general read failure rather than an access denial, check the connection, supported model and system Python. Unexpected device replies are not a reason to grant more access. A backup error is separate from USB permissions.
- After an interrupted operation, read the current settings before making a new plan. Never retry a write based on an old preview.

## Rollback

Removing the plugin does not change system rules. If the package was added solely for this setup, check `pacman -Qi steam-devices` for dependents before asking an administrator to remove it with the package manager. Keep a pre-existing package or one required by Steam or another application. Reconnect affected devices after a rules change.
