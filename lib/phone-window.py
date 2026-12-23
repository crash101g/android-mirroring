#!/usr/bin/env python3
"""The window Android Mirroring shows when it can't open the phone straight away.

Walks through the whole setup: tools on this PC, Developer options, Wireless debugging, QR code.
Moves on by itself where it can tell a step is done, and opens the phone as soon as it's found.
Usage: phone-window.py <android-mirroring script> [--pair | --guide] [scrcpy options...]
--guide shows how to use it first.
"""
import os, secrets, string, subprocess, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import qr
import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, Gio, GLib, Gtk

SCRIPT, ARGS = sys.argv[1], sys.argv[2:]
PAIR, GUIDE = ARGS[:1] == ["--pair"], ARGS[:1] == ["--guide"]
if PAIR or GUIDE:
    ARGS = ARGS[1:]
ENV = dict(os.environ, MIRROR_NO_WINDOW="1")
ROOT = os.path.dirname(os.path.realpath(SCRIPT))

# page: (title, text, status, back page, next page, next button)
PAGES = {
    "guide": ("How to use Android Mirroring", """<b>Before you start:</b> turn on <b>Wireless debugging</b> on the phone, on the same Wi-Fi as this PC. It's in <b>Settings &gt; System &gt; Developer options</b>, and usually turns off when the phone restarts or leaves the Wi-Fi. If this is a new phone, the next steps show you how.

<b>While the phone is showing:</b>

\u2022  <b>Escape</b> goes from full screen to a window
\u2022  <b>Double-click</b> the picture, or press <b>F11</b>, to switch full screen
\u2022  <b>Left Alt+Q</b>, or closing the window, stops it

<b>To control the phone from this PC,</b> move the mouse to an edge of the picture, click the <b>Menu</b> button that appears at the top left, and switch on <b>Mouse and keyboard control</b>. The phone closes and opens again to switch. It's off each time you open the app. While it's on, double-clicks go to the phone, so use F11.

<b>If the sound crackles or the picture jumps over Wi-Fi,</b> open the <b>Menu</b> and click further right on the <b>Smoothness</b> bar to hold back more of them, at the cost of more delay. If the sound is being cut, the menu button offers this itself.

The picture stops if the phone's screen turns off.

<b>Right-click the app icon</b> to set up another phone or see this page again.""",
              "", None, "ready", "Show my phone"),
    "ready": ("Getting ready", "Checking this PC. The first time, this also downloads scrcpy, which shows the phone.",
              "One moment...", None, None, None),
    "tools": ("Install a few tools", "This PC needs some standard packages first:\n\n<b>{tools}</b>\n\n"
              "Click Install and enter your PC password.", "", None, None, None),
    "dev": ("Step 1 of 3: Developer options", """On the phone:

1.  Open <b>Settings &gt; About phone</b>.

2.  Tap <b>Build number</b> seven times, and enter your PIN if asked.

It then says that you are a developer. You only do this once.""", "", None, "wifi", "Next"),
    "wifi": ("Step 2 of 3: Wireless debugging", """On the phone:

1.  Connect to the same Wi-Fi as this PC.

2.  Open <b>Settings &gt; System &gt; Developer options</b>.

3.  Turn on <b>Wireless debugging</b>, and tap <b>Allow</b> if asked.""",
             "This moves on by itself when it sees the phone.", "dev", "scan", "Next"),
    "scan": ("Step 3 of 3: Scan this code", """On the phone, tap the words <b>Wireless debugging</b> to open it, then tap <b>Pair device with QR code</b> and scan this.""",
             "Waiting for you to scan the code...", "wifi", None, None),
    "cable": ("Use a USB cable", """1.  In <b>Developer options</b> on the phone, turn on <b>USB debugging</b>.

2.  Plug the phone into this PC.

3.  Tick <b>Always allow from this computer</b> and tap <b>Allow</b>.""", "Waiting for the phone...", "dev", None, None),
    "opening": ("Opening your phone", "Keep the phone unlocked.", "", None, None, None),
    "find": ("Looking for your phone", """On the phone, check that:

1.  It's on the same Wi-Fi as this PC.

2.  <b>Wireless debugging</b> is on, in <b>Settings &gt; System &gt; Developer options</b>. It usually turns off when the phone restarts or leaves the Wi-Fi.""",
             "It will open by itself.", None, None, None),
}
REPLUG = """If the phone has restarted, plug it in by USB once.

Otherwise, check that it's on the same Wi-Fi as this PC."""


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
        self.page, self.since, self.tools = "ready", 0, ""
        self.wifi = False  # the background thread reads this rather than the tick box
        self.jump = True  # skip ahead once if Wireless debugging is already on; after that, Back must work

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
        self.steps = Gtk.Label(wrap=True, max_width_chars=52, width_chars=52, xalign=0, use_markup=True)
        self.code = Gtk.Picture(can_shrink=False, halign=Gtk.Align.CENTER)
        self.allow = Gtk.CheckButton(child=Gtk.Label(
            wrap=True, max_width_chars=48, xalign=0,
            label="Also allow Wi-Fi after I unplug it. It isn't encrypted, and stays on "
                  "until the phone restarts, so use it only on networks you trust."))
        self.allow.connect("toggled", lambda b: setattr(self, "wifi", b.get_active()))
        self.status = Gtk.Label(wrap=True, max_width_chars=52, css_classes=["dim-label"])
        self.back, self.cable, self.other, self.install, self.next = (
            Gtk.Button(label=text) for text in
            ("Back", "Use a USB cable instead", "Set up a different phone", "Install", "Next"))
        self.next.add_css_class("suggested-action")
        self.install.add_css_class("suggested-action")
        self.back.connect("clicked", lambda _: self.show(PAGES[self.page][3]))
        self.next.connect("clicked", lambda _: self.go_next())
        self.cable.connect("clicked", lambda _: self.show("cable"))
        self.other.connect("clicked", lambda _: self.set_up_other())
        self.install.connect("clicked", lambda _: self.start_install())
        buttons = Gtk.Box(spacing=12, halign=Gtk.Align.CENTER)
        for b in (self.back, self.cable, self.other, self.install, self.next):
            buttons.append(b)
        for w in (self.title, self.steps, self.code, self.allow, self.status, buttons):
            box.append(w)
        self.win.set_child(box)
        self.show("guide" if GUIDE else "ready")
        self.win.connect("close-request", lambda _: self.closed.set())
        self.win.present()
        if not GUIDE:
            threading.Thread(target=self.work, daemon=True).start()

    def go_next(self):
        page = self.page
        self.show(PAGES[page][4])
        if page == "guide":
            open(os.path.join(ROOT, "guide-seen"), "w").close()
            threading.Thread(target=self.work, daemon=True).start()

    def show(self, page):
        title, text, status, back, following, label = PAGES[page]
        if page == "find" and os.path.exists(os.path.join(ROOT, "phone-wifi")):
            text = REPLUG
        if page == "scan":
            self.new_code()
        self.title.set_text(title)
        self.steps.set_markup(text.replace("{tools}", self.tools))
        self.status.set_text(status)
        self.code.set_visible(page == "scan")
        self.allow.set_visible(page == "cable")
        self.back.set_visible(bool(back))
        self.next.set_visible(bool(following))
        self.next.set_label(label or "")
        self.cable.set_visible(page == "dev")
        self.other.set_visible(page == "find")
        self.install.set_visible(page == "tools")
        self.install.set_sensitive(True)
        self.since, self.page = time.monotonic(), page

    def new_code(self):
        letters = string.ascii_letters + string.digits
        name = "mirror-" + "".join(secrets.choice(letters) for _ in range(8))
        password = "".join(secrets.choice(letters) for _ in range(12))
        side, rgb = qr.pixels(f"WIFI:T:ADB;S:{name};P:{password};;")
        self.code.set_paintable(Gdk.MemoryTexture.new(side, side, Gdk.MemoryFormat.R8G8B8, GLib.Bytes.new(rgb), side * 3))
        self.secret = name, password

    def set_up_other(self):
        self.pairing = True  # stop looking for the old phone, or it could open first
        self.show("dev")

    def start_install(self):
        self.install.set_sensitive(False)
        self.status.set_text("Installing...")
        threading.Thread(target=self.run_install, daemon=True).start()

    def run_install(self):
        ok, _ = mirroring("_install-tools")
        if not ok:
            self.tell(f"That didn't finish. Try again, or run in a terminal: sudo apt install {self.tools}")
            GLib.idle_add(self.install.set_sensitive, True)

    def tell(self, text):
        GLib.idle_add(self.status.set_text, text)

    def go(self, page, status=None):
        """Change page from the background thread, and wait until it has changed."""
        done = threading.Event()

        def change():
            self.show(page)
            if status:
                self.status.set_text(status)
            done.set()
        GLib.idle_add(change)
        while not done.wait(0.2) and not self.closed.is_set():
            pass

    def work(self):
        """Runs beside the window: does each step that needs no hands, and notices when the others are done."""
        while not self.closed.is_set():
            _, self.tools = mirroring("_tools")
            self.tools = self.tools.strip()
            if not self.tools:
                break
            if self.page != "tools":
                self.go("tools")
            self.closed.wait(2)
        if self.page == "tools":
            self.go("ready")
        while not self.closed.is_set():
            ok, why = mirroring("_prepare")
            if ok:
                break
            self.tell(why[:1].upper() + why[1:])
            self.closed.wait(10)
        known = any(os.path.exists(os.path.join(ROOT, f)) for f in ("phone-id", "phone-wifi"))
        if not self.closed.is_set():
            self.go("find" if known and not self.pairing else "dev")
        misses = 0
        while not self.closed.is_set():
            page = self.page
            if page in ("dev", "wifi") and self.jump and mirroring("_wireless-on")[0] and self.page == page:
                self.jump = False
                self.go("scan", "Wireless debugging is on. Waiting for you to scan the code...")
                continue
            if page == "scan":
                name, password = self.secret
                ok, addr = mirroring("_pairing-address", name)
                if ok and addr:
                    self.tell("Pairing...")
                    if mirroring("_pair-with", addr, text=password + "\n")[0]:
                        self.pairing, misses = False, 0
                        self.go("opening", "Paired. Connecting...")
                    else:
                        self.go("scan", "Pairing didn't work. Scan this new code to try again.")
                    continue
                if time.monotonic() - self.since > 60:
                    self.tell("Still waiting. Check that the phone and this PC are on the same Wi-Fi. "
                              "Guest networks and VPNs often stop them seeing each other.")
            if not self.pairing or page == "cable":
                ok, found = mirroring("_phone-find")
                if ok and self.pairing and (":" in found or "._adb-tls" in found):
                    ok, found = False, "no phone found"  # that's the old phone, over Wi-Fi
                if self.closed.is_set():
                    return
                if ok:
                    if page == "cable" and self.wifi:
                        self.tell("Allowing Wi-Fi...")
                        mirroring("_wifi-on", found)  # if it fails it says so itself, and the phone still opens by USB
                    self.go("opening", "This can take a few seconds...")
                    ok, why = mirroring("start", *ARGS)
                    if ok:
                        GLib.idle_add(self.win.close)
                        return
                    self.go("find", why[:1].upper() + why[1:])
                    self.closed.wait(5)
                    continue
                misses += 1
                if page == "opening" and misses > 5:
                    self.go("find")
                elif page in ("find", "cable") and not found.startswith("no phone found"):
                    if self.page == page:
                        self.tell(found[:1].upper() + found[1:] + ".")
            self.closed.wait(1)


App().run([sys.argv[0]])
