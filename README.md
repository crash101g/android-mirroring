# Android Mirroring

Shows your Android phone on a Linux PC, over Wi-Fi or USB, using [scrcpy](https://github.com/Genymobile/scrcpy).
There's no app to install on the phone.

## Set up (once)

1. Add the app icon: `./android-mirroring launcher`
2. Open **Android Mirroring** from the app list and follow the steps. It checks this PC, shows you how to turn on
   Developer options and Wireless debugging on the phone, and gives you a QR code to scan.

The icon points to this folder. If you move the folder, run step 1 again.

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
| Close it | Left Alt+Q, or close the window |

Control is off each time you open the app. Switching it closes the phone and opens it again, which takes a few seconds.
While it's on, double-clicks go to the phone, so use F11 for full screen.

Right-click the app icon to open the phone with control already on, set up another phone, or see the instructions again.

## If something goes wrong

- **It keeps looking for the phone:** check that Wireless debugging is on, and that both are on the same Wi-Fi. Guest
  networks and VPNs often stop them seeing each other.
- **The picture stops:** the phone's screen has turned off. Wake it, or set a longer screen timeout on the phone.
- **The sound still skips over Wi-Fi:** hold more of it back, for example
  `./android-mirroring start --fullscreen --no-control --audio-buffer=300 --video-buffer=250`. A USB cable is steadiest.
- **Anything else:** run `./android-mirroring check` or `./android-mirroring logs`.

## Other commands

Run `./android-mirroring help` for the full list. `setup` is another way to connect, with a USB cable and USB debugging
instead of Wireless debugging. `uninstall` undoes what the app set up on this PC.
