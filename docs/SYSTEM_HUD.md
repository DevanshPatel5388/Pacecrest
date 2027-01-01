# System HUD

The closed notch shows what changes in Windows: volume, brightness, power, devices, lock keys and work that takes
a while. Everything happens on the PC. Nothing is stored or sent.

## What it shows and where it hears it

| Shown | Source in Windows | How |
|---|---|---|
| Volume, mute | Core Audio, `IAudioEndpointVolumeCallback` | Windows calls Pacecrest |
| Microphone mute | The same, on the default recording device | Windows calls Pacecrest |
| Output device changes | `IMMNotificationClient` | Windows calls Pacecrest |
| Brightness of the built-in screen | `RegisterPowerSettingNotification` | Windows sends a message |
| Battery saver, charger | The same, and `GetSystemPowerStatus` | Windows sends a message |
| Low battery at 20% and 10% | `GetSystemPowerStatus` | Looked at every 4 seconds, as before |
| Bluetooth devices | The device list of Windows | Looked at every 4 seconds, as before |
| Caps, Num and Scroll Lock | `GetKeyState` | Looked at 4 times a second, only while turned on |
| Recording, conversions, model downloads, phone transfers | Pacecrest itself | Signals |

No keyboard hook is installed and no typed key is read. No package was added.

The lock keys have no event that a program can receive without reading the keyboard, so they are the one thing
that is looked at often.

## What shows first

1. A low battery warning. It stays at least 4 seconds.
2. Something you are changing: volume, mute, brightness, lock keys.
3. News: a device, the charger, a short message of Pacecrest.
4. Work that is running. It shows whenever nothing else does.

Something less important waits, and is dropped after 6 seconds. A new value of the same thing replaces the old
one in place, so holding a key moves one bar and the notch does not open and close. Music and timers stay: the HUD
gets a row below them, and the player buttons do not move.

## The popup of Windows

Windows 11 still shows its own volume and brightness popup. Pacecrest does not hide it.

Windows offers no setting or documented interface for a program to hide that popup. Programs that hide it search
for a window of the shell by its internal name and change it, which an update of Windows can break at any time.
[ModernFlyouts](https://github.com/ModernFlyouts-Community/ModernFlyouts), the best known of them, is archived,
and has open reports of both popups appearing on Windows 11. Pacecrest therefore adds its own view at the top and
leaves the popup alone, so there is nothing to restore after an exit or a crash.

## Settings

**Settings > System HUD** turns the whole HUD or one kind of message off, sets how long a message stays, and keeps
it away from full screen programs. **Notch > Hide notch in full screen** hides the HUD with the notch. Reduce
motion is under **Look**.

## Limits

- Brightness of external monitors is not shown. A change made with the buttons of a monitor sends Windows no
  message, and asking the monitor again and again is slow and can make it flicker.
- Brightness on a laptop depends on the driver telling Windows. It is not tested on a real laptop yet, because the
  build server has no built-in screen.
- A change that Windows makes by itself when the charger or battery saver changes, or after sleep, is not shown.
- Copying files in Explorer and recording with other programs are not shown. Windows does not offer their progress
  to other programs.
- Microphone mute is the mute of Windows. A mute button inside a headset or a meeting program that does not tell
  Windows is not seen.
- Exclusive full screen games cover every other window, the notch included.
- Pacecrest is tested on the Windows Server image of the build server, not on a Windows 11 laptop. That server has
  no sound device, so volume, mute, microphone and output changes have not been tried against real sound hardware.

## Check by hand

Volume and brightness keys, held and tapped; mute; microphone mute; changing the output device; headphones that
connect, leave and connect again; charger in and out; battery saver; lock keys; two displays; 125% and 150%
scaling; sleep and wake; a full screen video and a game.

## Other projects that were read

[ModernFlyouts](https://github.com/ModernFlyouts-Community/ModernFlyouts),
[pycaw](https://github.com/AndreMiras/pycaw),
[screen_brightness_control](https://github.com/Crozzers/screen_brightness_control) and
[PowerToys](https://github.com/microsoft/PowerToys) are all under the MIT licence. No code of theirs is used.
Pacecrest calls Windows directly.
