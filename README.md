# Android Mirroring

Shows your Android phone on a Linux PC, over Wi-Fi or USB, using [scrcpy](https://github.com/Genymobile/scrcpy).
There's no app to install on the phone.

**Think of it as AirPlay screen mirroring from an iPhone, but for Android phones and Linux PCs.** Your phone's screen
and sound play on the PC over Wi-Fi. If you switch on control, you can also use the phone with the PC's mouse and
keyboard, much like iPhone Mirroring on a Mac.

![An Android phone next to a PC monitor that shows the same phone screen in a window](screenshots/simulated-window.png)

*Simulated picture: the phone's screen in a window on the PC.*

## Screenshots

![The phone's screen filling the height of the monitor, with the menu open at the top left](screenshots/simulated-full-screen.png)

*Full screen with the menu open and control switched on. The phone's screen is simulated. The menu is real.*

![Two setup steps, turning on Wireless debugging and scanning a QR code, and the menu with the switch for mouse and keyboard control](screenshots/setup-and-menu.png)

*Two of the setup steps, and the menu that appears over the phone's picture. The code shown is an example. The app makes
a new one each time.*

![The How to use page, listing the shortcuts and how to control the phone](screenshots/how-to-use.png)

*The instructions shown the first time you open the app.*

## Install

You need a 64-bit Intel or AMD PC (x86_64) running Linux, and a phone with Android 11 or later for Wireless debugging.
It has only been tested on Pop!_OS 24.04 (COSMIC) with a Pixel 8 Pro. Ubuntu and other Debian-based systems may work
too. On other phones, some menu names differ.

Put the project somewhere you'll keep it, then add the app icon:

```
sudo apt install git adb curl avahi-utils python3-gi gir1.2-gtk-4.0
git clone https://github.com/crash101g/android-mirroring.git
cd android-mirroring
./android-mirroring launcher
```

The first start downloads scrcpy 5.2 from its GitHub releases and checks it against the checksum in `SHA256SUMS`.

The icon points to this folder. If you move the folder, run `./android-mirroring launcher` again. To update, run
`git pull` in the folder.

## Set up your phone (once)

Open **Android Mirroring** from the app list and follow the steps. It shows you how to turn on Developer options and
Wireless debugging on the phone, and gives you a QR code to scan.

## Every day

1. On the phone, turn on **Settings > System > Developer options > Wireless debugging**, on the same Wi-Fi as this PC.
   It usually turns off when the phone restarts or leaves the Wi-Fi. For a one-tap switch, add its tile under
   **Developer options > Quick settings developer tiles**.
2. Open **Android Mirroring**. The phone opens in full screen.

| To do this | Use |
|---|---|
| Leave full screen | Escape |
| Switch full screen | Double-click the picture, or F11 |
| Control the phone with this PC's mouse and keyboard | Move the mouse to an edge of the picture, then **Menu** (top left) > **Mouse and keyboard control** |
| Make sound and picture steadier over Wi-Fi | **Menu** > click further right on the **Smoothness** bar |
| Close it | Left Alt+Q, or close the window |

Control is off each time you open the app. Switching it closes the phone and opens it again, which takes a few seconds.
While it's on, double-clicks go to the phone, so use F11 for full screen.

Right-click the app icon to open the phone with control already on, set up another phone, or see the instructions again.

## If something goes wrong

- **It keeps looking for the phone:** check that Wireless debugging is on, and that both are on the same Wi-Fi. Guest
  networks and VPNs often stop them seeing each other.
- **The picture stops:** the phone's screen has turned off. Wake it, or set a longer screen timeout on the phone.
- **The sound crackles, cuts out or the picture jumps over Wi-Fi:** raise the smoothness. It holds back more sound and
  picture, so short Wi-Fi pauses don't reach you, at the cost of more delay. If the app notices the sound being cut, the
  menu button offers it by itself. You can also click a level on the bar beside **Menu > Smoothness**: Quick,
  Normal, Smoother or Smoothest, from left to right. Or use the terminal: `./android-mirroring smoothness smoother`. `./android-mirroring check` says how often
  the sound was cut. On the PC, the **High Performance** power profile stops its Wi-Fi from dozing, which helps a lot.
  A USB cable is steadiest.
- **Anything else:** run `./android-mirroring check` or `./android-mirroring logs`.

## Other commands

Run `./android-mirroring help` for the full list. `setup` is another way to connect, with a USB cable and USB debugging
instead of Wireless debugging. `uninstall` undoes what the app set up on this PC.

## About the comparison

This project isn't made by or connected to Apple or Google. It doesn't use AirPlay, and it doesn't work with iPhones. It
uses scrcpy and Android's own debugging connection. AirPlay, iPhone and Mac are trademarks of Apple Inc. Android is a
trademark of Google LLC.
