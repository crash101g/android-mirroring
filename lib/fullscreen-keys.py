#!/usr/bin/env python3
"""Adds to scrcpy's window: Escape leaves full screen, and double-click switches it.

scrcpy only has F11 for this, so this program catches Escape (only while the window is full screen,
so that it still reaches the phone otherwise) and double-clicks, and sends the window F11 instead.
It needs scrcpy to run as an X11 window. It stops when scrcpy does.
Usage: fullscreen-keys.py <scrcpy process id> [--double-click]
"""
import ctypes as C, os, select, sys, time

PID, DOUBLE = int(sys.argv[1]), "--double-click" in sys.argv[2:]
KEY_PRESS, BUTTON_PRESS, PROPERTY_NOTIFY = 2, 4, 28
ANY_MODIFIER, ASYNC, DOUBLE_CLICK_MS = 1 << 15, 1, 400
UL, Win, Ptr = C.c_ulong, C.c_ulong, C.c_void_p


class Input(C.Structure):  # XKeyEvent and XButtonEvent share this layout
    _fields_ = [("type", C.c_int), ("serial", UL), ("send_event", C.c_int), ("display", Ptr), ("window", Win),
                ("root", Win), ("subwindow", Win), ("time", UL), ("x", C.c_int), ("y", C.c_int),
                ("x_root", C.c_int), ("y_root", C.c_int), ("state", C.c_uint), ("code", C.c_uint),
                ("same_screen", C.c_int)]


class Event(C.Union):
    _fields_ = [("type", C.c_int), ("input", Input), ("pad", C.c_long * 24)]


X = C.CDLL("libX11.so.6")
for name, result, args in (
        ("XOpenDisplay", Ptr, [C.c_char_p]), ("XDefaultRootWindow", Win, [Ptr]), ("XFree", C.c_int, [Ptr]),
        ("XInternAtom", UL, [Ptr, C.c_char_p, C.c_int]), ("XKeysymToKeycode", C.c_ubyte, [Ptr, UL]),
        ("XQueryTree", C.c_int, [Ptr, Win, Ptr, Ptr, Ptr, Ptr]), ("XSelectInput", C.c_int, [Ptr, Win, C.c_long]),
        ("XGetWindowProperty", C.c_int, [Ptr, Win, UL, C.c_long, C.c_long, C.c_int, UL, Ptr, Ptr, Ptr, Ptr, Ptr]),
        ("XGrabKey", C.c_int, [Ptr, C.c_int, C.c_uint, Win, C.c_int, C.c_int, C.c_int]),
        ("XUngrabKey", C.c_int, [Ptr, C.c_int, C.c_uint, Win]),
        ("XGrabButton", C.c_int, [Ptr, C.c_uint, C.c_uint, Win, C.c_int, C.c_uint, C.c_int, C.c_int, Win, UL]),
        ("XSendEvent", C.c_int, [Ptr, Win, C.c_int, C.c_long, Ptr]), ("XFlush", C.c_int, [Ptr]),
        ("XPending", C.c_int, [Ptr]), ("XNextEvent", C.c_int, [Ptr, Ptr]), ("XConnectionNumber", C.c_int, [Ptr])):
    f = getattr(X, name)
    f.restype, f.argtypes = result, args
ignore = C.CFUNCTYPE(C.c_int, Ptr, Ptr)(lambda *_: 0)  # the window can vanish at any moment
X.XSetErrorHandler(ignore)
d = X.XOpenDisplay(None)
if not d:
    sys.exit("no X11 display")
root = X.XDefaultRootWindow(d)
atom = lambda s: X.XInternAtom(d, s, 0)
WM_PID, STATE, FULL, WM_STATE = (atom(s) for s in (b"_NET_WM_PID", b"_NET_WM_STATE", b"_NET_WM_STATE_FULLSCREEN", b"WM_STATE"))
ESCAPE, F11 = X.XKeysymToKeycode(d, 0xFF1B), X.XKeysymToKeycode(d, 0xFFC8)


def values(win, prop):
    kind, size, count, left, data = UL(), C.c_int(), UL(), UL(), C.POINTER(UL)()
    if X.XGetWindowProperty(d, win, prop, 0, 64, 0, 0, C.byref(kind), C.byref(size), C.byref(count),
                            C.byref(left), C.byref(data)) or not data:
        return []
    out = [data[i] for i in range(count.value)] if size.value == 32 else []
    X.XFree(data)
    return out


def windows(win, depth=3):
    a, b, kids, count = Win(), Win(), C.POINTER(Win)(), C.c_uint()
    if not X.XQueryTree(d, win, C.byref(a), C.byref(b), C.byref(kids), C.byref(count)):
        return
    found = [kids[i] for i in range(count.value)]
    if kids:
        X.XFree(kids)
    for k in found:
        yield k
        if depth > 1:
            yield from windows(k, depth - 1)


def alive():
    try:
        with open(f"/proc/{PID}/stat") as f:
            return f.read().rsplit(")", 1)[1].split()[0] != "Z"  # Z: it has ended, but is still listed
    except OSError:
        return False


def find():
    while alive():
        for w in windows(root):
            if values(w, WM_PID) == [PID] and values(w, WM_STATE):  # WM_STATE: it's a real, shown window
                return w
        time.sleep(0.2)
    sys.exit()


win, caught, last = find(), False, 0


def follow_state():
    """Catch Escape while the window is full screen, and leave it alone otherwise."""
    global caught
    full = FULL in values(win, STATE)
    if full and not caught:
        X.XGrabKey(d, ESCAPE, ANY_MODIFIER, win, 0, ASYNC, ASYNC)
    elif caught and not full:
        X.XUngrabKey(d, ESCAPE, ANY_MODIFIER, win)
    caught = full


def switch():
    for kind in (2, 3):  # press, release
        e = Event()
        e.input = Input(type=kind, display=d, window=win, root=root, same_screen=1, code=F11, time=0)
        X.XSendEvent(d, win, 0, kind - 1, C.byref(e))  # mask 1 is key press, 2 is key release


X.XSelectInput(d, win, 1 << 22)  # property changes
if DOUBLE:
    X.XGrabButton(d, 1, ANY_MODIFIER, win, 0, 1 << 2, ASYNC, ASYNC, 0, 0)
follow_state()
while alive():
    X.XFlush(d)
    if not X.XPending(d):
        select.select([X.XConnectionNumber(d)], [], [], 1)
    while X.XPending(d):
        e = Event()
        X.XNextEvent(d, C.byref(e))
        if e.type == PROPERTY_NOTIFY:
            follow_state()
        elif e.type == KEY_PRESS and e.input.code == ESCAPE and caught:
            switch()
        elif e.type == BUTTON_PRESS:
            if last and e.input.time - last < DOUBLE_CLICK_MS:
                switch()
                last = 0
            else:
                last = e.input.time
