#!/usr/bin/env python3
"""The window Android Mirroring shows when it can't open the phone straight away.

No phone paired: shows a QR code to pair one. Paired but not found: says what to turn on.
Either way it opens the phone by itself as soon as it can.
Usage: phone-window.py <android-mirroring script> [--pair] [scrcpy options...]
"""
import os, secrets, string, subprocess, sys, threading
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import qr
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk

SCRIPT, ARGS = sys.argv[1], sys.argv[2:]
PAIR = ARGS[:1] == ["--pair"]
if PAIR:
    ARGS = ARGS[1:]
ENV = dict(os.environ, MIRROR_NO_WINDOW="1")

PAIR_STEPS = """1.  Connect the phone to the same Wi-Fi as this PC.

2.  On the phone, open <b>Settings &gt; System &gt; Developer options &gt; Wireless debugging</b> and turn it on.

3.  Tap <b>Pair device with QR code</b> and scan this code.

<small>No Developer options? Open <b>Settings &gt; About phone</b> and tap <b>Build number</b> seven times.</small>"""
USB_STEPS = """<b>With a USB cable:</b> turn on <b>USB debugging</b> in Developer options and plug the phone in.

<b>Without a cable:</b>

"""
REPLUG_STEPS = """If the phone has restarted, plug it in by USB once.

Otherwise, check that it's on the same Wi-Fi as this PC."""
FIND_STEPS = """On the phone, open <b>Settings &gt; System &gt; Developer options</b> and turn on <b>Wireless debugging</b>.

Check that the phone is on the same Wi-Fi as this PC. Android usually turns this setting off when the phone restarts or leaves the network."""


def mirroring(*args, text=None):
    p = subprocess.run([SCRIPT, *args], input=text, stdin=None if text else subprocess.DEVNULL,
                       capture_output=True, text=True, env=ENV)
    lines = (p.stdout + p.stderr).strip().splitlines()
    return p.returncode == 0, lines[-1].removeprefix("android-mirroring: ") if lines else ""


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id="local.android_mirroring", flags=Gio.ApplicationFlags.NON_UNIQUE
                         if os.environ.get("MIRROR_TEST") else Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.win, self.closed, self.pairing = None, threading.Event(), PAIR

    def do_activate(self):
        if self.win:
            self.win.present()
            return
        self.win = Gtk.ApplicationWindow(application=self, title="Android Mirroring", resizable=False)
        self.win.set_icon_name("android-mirroring")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=18)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(28)
        self.title = Gtk.Label(css_classes=["title-1"])
        self.code = Gtk.Picture(can_shrink=False, halign=Gtk.Align.CENTER)
        self.steps = Gtk.Label(wrap=True, max_width_chars=52, width_chars=52, xalign=0, use_markup=True)
        self.status = Gtk.Label(wrap=True, max_width_chars=52, css_classes=["dim-label"])
        self.other = Gtk.Button(label="Pair a different phone", halign=Gtk.Align.CENTER)
        self.other.connect("clicked", lambda _: self.pair_other())
        self.wifi = False  # the background thread reads this rather than the tick box
        self.allow = Gtk.CheckButton(visible=False, child=Gtk.Label(
            wrap=True, max_width_chars=48, xalign=0,
            label="If I use a cable, also allow Wi-Fi afterwards. It isn't encrypted, and stays on "
                  "until the phone restarts, so use it only on networks you trust."))
        self.allow.connect("toggled", lambda b: setattr(self, "wifi", b.get_active()))
        for w in (self.title, self.code, self.steps, self.allow, self.status, self.other):
            box.append(w)
        self.win.set_child(box)
        root = os.path.dirname(os.path.realpath(SCRIPT))
        paired, by_usb = (os.path.exists(os.path.join(root, f)) for f in ("phone-id", "phone-wifi"))
        if self.pairing or not (paired or by_usb):
            self.show_pair()
        else:
            self.title.set_text("Looking for your phone")
            self.steps.set_markup(REPLUG_STEPS if by_usb else FIND_STEPS)
            self.code.set_visible(False)
            self.status.set_text("It will open here by itself.")
        self.win.connect("close-request", lambda _: self.closed.set())
        self.win.present()
        threading.Thread(target=self.work, daemon=True).start()

    def pair_other(self):
        self.pairing = True  # stop looking for the old phone, or it could open first
        self.show_pair()

    def show_pair(self):
        letters = string.ascii_letters + string.digits
        self.name = "mirror-" + "".join(secrets.choice(letters) for _ in range(8))
        self.password = "".join(secrets.choice(letters) for _ in range(12))
        side, rgb = qr.pixels(f"WIFI:T:ADB;S:{self.name};P:{self.password};;")
        self.code.set_paintable(Gdk.MemoryTexture.new(side, side, Gdk.MemoryFormat.R8G8B8, GLib.Bytes.new(rgb), side * 3))
        self.code.set_visible(True)
        self.title.set_text("Connect your phone")
        self.steps.set_markup(PAIR_STEPS if self.pairing else USB_STEPS + PAIR_STEPS)
        self.allow.set_visible(not self.pairing)
        self.status.set_text("Waiting for you to scan the code...")
        self.other.set_visible(False)
        self.showing_code = True

    showing_code = False

    def tell(self, text):
        GLib.idle_add(self.status.set_text, text)

    def work(self):
        """Runs beside the window: pair when the code is scanned, open the phone when it's found."""
        while not self.closed.is_set():
            if self.showing_code:
                name, password = self.name, self.password
                ok, addr = mirroring("_pairing-address", name)
                if ok and addr:
                    self.tell("Pairing...")
                    ok, why = mirroring("_pair-with", addr, text=password + "\n")
                    if ok:
                        self.showing_code = self.pairing = False
                        self.tell("Paired. Opening your phone...")
                    else:
                        GLib.idle_add(self.show_pair)
                        self.tell("Pairing didn't work. Scan this new code to try again.")
                        self.closed.wait(2)
                    continue
            if not self.pairing:
                ok, why = mirroring("_phone-find")
                if ok and not self.closed.is_set():
                    if self.wifi:
                        self.tell("Allowing Wi-Fi...")
                        mirroring("_wifi-on", why)  # if it fails it says so itself, and the phone still opens by USB
                    self.tell("Opening your phone...")
                    ok, why = mirroring("start", *ARGS)
                    if ok:
                        GLib.idle_add(self.win.close)
                        return
                if self.showing_code and why.startswith("no phone found"):
                    self.tell("Waiting for you to scan the code or plug in the phone...")
                else:
                    self.tell(why[:1].upper() + why[1:] + ".")
            self.closed.wait(1)


App().run([sys.argv[0]])
