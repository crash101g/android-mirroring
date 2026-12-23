#!/usr/bin/env python3
"""Adds to scrcpy's window: a menu button, Escape to leave full screen, and double-click to switch it.

scrcpy has none of these. The menu is a small window placed inside scrcpy's own, so it moves with it and shows in
full screen. It's hidden until the mouse moves near an edge or its corner. For full screen this sends scrcpy its F11 key. Escape is caught only in full screen or while the menu
is open, and clicks only when view-only or while the menu is open, so that they reach the phone otherwise.
It needs scrcpy to run as an X11 window. It stops when scrcpy does.
Usage: phone-menu.py <scrcpy process id> <android-mirroring script> <phone serial> [scrcpy options...]
"""
import ctypes as C, os, select, signal, subprocess, sys, time

PID, SCRIPT, SERIAL, ARGS = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4:]
VIEW_ONLY = "--no-control" in ARGS or "-n" in ARGS
KEY_PRESS, BUTTON_PRESS, EXPOSE, CONFIGURE_NOTIFY, PROPERTY_NOTIFY = 2, 4, 12, 22, 28
ANY_MODIFIER, ASYNC, DOUBLE_CLICK_MS = 1 << 15, 1, 400
UL, Win, Ptr = C.c_ulong, C.c_ulong, C.c_void_p


class Input(C.Structure):  # XKeyEvent and XButtonEvent share this layout
    _fields_ = [("type", C.c_int), ("serial", UL), ("send_event", C.c_int), ("display", Ptr), ("window", Win),
                ("root", Win), ("subwindow", Win), ("time", UL), ("x", C.c_int), ("y", C.c_int),
                ("x_root", C.c_int), ("y_root", C.c_int), ("state", C.c_uint), ("code", C.c_uint),
                ("same_screen", C.c_int)]


class Event(C.Union):
    _fields_ = [("type", C.c_int), ("input", Input), ("pad", C.c_long * 24)]


class Attributes(C.Structure):  # XSetWindowAttributes
    _fields_ = [("background_pixmap", UL), ("background_pixel", UL), ("border_pixmap", UL), ("border_pixel", UL),
                ("bit_gravity", C.c_int), ("win_gravity", C.c_int), ("backing_store", C.c_int),
                ("backing_planes", UL), ("backing_pixel", UL), ("save_under", C.c_int), ("event_mask", C.c_long),
                ("do_not_propagate_mask", C.c_long), ("override_redirect", C.c_int), ("colormap", UL), ("cursor", UL)]


X, K = C.CDLL("libX11.so.6"), C.CDLL("libcairo.so.2")
for name, result, args in (
        ("XOpenDisplay", Ptr, [C.c_char_p]), ("XDefaultRootWindow", Win, [Ptr]), ("XFree", C.c_int, [Ptr]),
        ("XInternAtom", UL, [Ptr, C.c_char_p, C.c_int]), ("XKeysymToKeycode", C.c_ubyte, [Ptr, UL]),
        ("XQueryTree", C.c_int, [Ptr, Win, Ptr, Ptr, Ptr, Ptr]), ("XSelectInput", C.c_int, [Ptr, Win, C.c_long]),
        ("XGetWindowProperty", C.c_int, [Ptr, Win, UL, C.c_long, C.c_long, C.c_int, UL, Ptr, Ptr, Ptr, Ptr, Ptr]),
        ("XGrabKey", C.c_int, [Ptr, C.c_int, C.c_uint, Win, C.c_int, C.c_int, C.c_int]),
        ("XUngrabKey", C.c_int, [Ptr, C.c_int, C.c_uint, Win]),
        ("XGrabButton", C.c_int, [Ptr, C.c_uint, C.c_uint, Win, C.c_int, C.c_uint, C.c_int, C.c_int, Win, UL]),
        ("XSendEvent", C.c_int, [Ptr, Win, C.c_int, C.c_long, Ptr]), ("XFlush", C.c_int, [Ptr]),
        ("XUngrabButton", C.c_int, [Ptr, C.c_uint, C.c_uint, Win]), ("XDefaultScreen", C.c_int, [Ptr]),
        ("XDefaultVisual", Ptr, [Ptr, C.c_int]), ("XDefaultDepth", C.c_int, [Ptr, C.c_int]),
        ("XDefaultColormap", UL, [Ptr, C.c_int]), ("XGetDefault", C.c_char_p, [Ptr, C.c_char_p, C.c_char_p]),
        ("XCreateWindow", Win, [Ptr, Win, C.c_int, C.c_int, C.c_uint, C.c_uint, C.c_uint, C.c_int, C.c_uint, Ptr, UL, Ptr]),
        ("XMapWindow", C.c_int, [Ptr, Win]), ("XRaiseWindow", C.c_int, [Ptr, Win]),
        ("XMoveResizeWindow", C.c_int, [Ptr, Win, C.c_int, C.c_int, C.c_uint, C.c_uint]),
        ("XGetGeometry", C.c_int, [Ptr, Win] + [Ptr] * 7),
        ("XUnmapWindow", C.c_int, [Ptr, Win]),
        ("XClearArea", C.c_int, [Ptr, Win, C.c_int, C.c_int, C.c_uint, C.c_uint, C.c_int]), ("XQueryPointer", C.c_int, [Ptr, Win] + [Ptr] * 7),
        ("XPending", C.c_int, [Ptr]), ("XNextEvent", C.c_int, [Ptr, Ptr]), ("XConnectionNumber", C.c_int, [Ptr])):
    f = getattr(X, name)
    f.restype, f.argtypes = result, args
D = C.c_double
for name, result, args in (
        ("xlib_surface_create", Ptr, [Ptr, Win, Ptr, C.c_int, C.c_int]), ("create", Ptr, [Ptr]), ("destroy", None, [Ptr]),
        ("surface_destroy", None, [Ptr]), ("push_group", None, [Ptr]), ("pop_group_to_source", None, [Ptr]),
        ("set_source_rgb", None, [Ptr, D, D, D]), ("paint", None, [Ptr]), ("fill", None, [Ptr]),
        ("rectangle", None, [Ptr, D, D, D, D]), ("move_to", None, [Ptr, D, D]), ("set_font_size", None, [Ptr, D]),
        ("show_text", None, [Ptr, C.c_char_p]), ("select_font_face", None, [Ptr, C.c_char_p, C.c_int, C.c_int])):
    f = getattr(K, "cairo_" + name)
    f.restype, f.argtypes = result, args
ignore = C.CFUNCTYPE(C.c_int, Ptr, Ptr)(lambda *_: 0)  # the window can vanish at any moment
X.XSetErrorHandler(ignore)
d = X.XOpenDisplay(None)
if not d:
    sys.exit("no X11 display")
root, screen = X.XDefaultRootWindow(d), X.XDefaultScreen(d)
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
is_open, busy, grabbed = False, False, False
visible, hide_at, pointer = False, 0, None
dpi = X.XGetDefault(d, b"Xft", b"dpi")
try:
    SCALE = min(4, max(1, float(dpi) / 96))
except (TypeError, ValueError):
    SCALE = 1
px = lambda n: round(n * SCALE)
ROW, WIDTH, EDGE = px(38), px(330), px(8)
NEAR, LINGER, READING = px(30), 2.5, 8  # how close to an edge shows the button; seconds it stays; seconds if the mouse rests on the open menu


def size(w):
    r, x, y, wide, high, b, depth = Win(), C.c_int(), C.c_int(), C.c_uint(), C.c_uint(), C.c_uint(), C.c_uint()
    X.XGetGeometry(d, w, *(C.byref(v) for v in (r, x, y, wide, high, b, depth)))
    return wide.value, high.value


def items():
    return (("Mouse and keyboard control", toggle_control), ("Leave full screen" if caught else "Full screen", switch),
            ("How to use", guide), ("Close", close))


def shape():
    """The menu's size now: a list when open, otherwise a button that's smaller where it would cover the phone."""
    if is_open:
        return min(WIDTH, max(px(120), size(win)[0] - 2 * EDGE)), ROW * (len(items()) + 1)
    if busy:
        return px(130), px(34)
    wide, high = size(win)
    return (px(96) if wide > high else px(34)), px(34)


def text(c, x, y, words, high=15):
    K.cairo_set_font_size(c, high * SCALE)
    K.cairo_move_to(c, x, y)
    K.cairo_show_text(c, words.encode())


def draw():
    wide, high = shape()
    surface = K.cairo_xlib_surface_create(d, menu, X.XDefaultVisual(d, screen), wide, high)
    c = K.cairo_create(surface)
    K.cairo_push_group(c)  # draw it all, then show it, so that it doesn't flicker
    K.cairo_set_source_rgb(c, .13, .13, .15)
    K.cairo_paint(c)
    K.cairo_select_font_face(c, b"sans-serif", 0, 0)
    K.cairo_set_source_rgb(c, 1, 1, 1)
    if busy:
        text(c, px(14), px(22), "Switching...")
    else:
        for i in range(3):  # the three-line menu sign
            K.cairo_rectangle(c, px(9), px(10 + 6 * i) + (px(2) if is_open else 0), px(16), px(2))
        K.cairo_fill(c)
        if is_open or wide > px(34):
            text(c, px(34), px(24 if is_open else 22), "Menu")
    if is_open:
        for i, (label, _) in enumerate(items(), 1):
            K.cairo_set_source_rgb(c, .3, .3, .33)
            K.cairo_rectangle(c, 0, i * ROW, wide, 1)
            K.cairo_fill(c)
            K.cairo_set_source_rgb(c, 1, 1, 1)
            text(c, px(12), i * ROW + px(24), label)
            if i == 1:  # the on/off switch
                left, top = wide - px(52), i * ROW + px(9)
                K.cairo_set_source_rgb(c, *((.45, .45, .48) if VIEW_ONLY else (.2, .55, .95)))
                K.cairo_rectangle(c, left, top, px(40), px(20))
                K.cairo_fill(c)
                K.cairo_set_source_rgb(c, 1, 1, 1)
                K.cairo_rectangle(c, left + px(2 if VIEW_ONLY else 22), top + px(2), px(16), px(16))
                K.cairo_fill(c)
    K.cairo_pop_group_to_source(c)
    K.cairo_paint(c)
    K.cairo_destroy(c)
    K.cairo_surface_destroy(surface)


def refresh():
    """Match what's caught and what's drawn to the window's state."""
    global caught, grabbed, escape
    caught = FULL in values(win, STATE)
    if (caught or is_open) != escape:  # otherwise Escape belongs to the phone
        escape = not escape
        if escape:
            X.XGrabKey(d, ESCAPE, ANY_MODIFIER, win, 0, ASYNC, ASYNC)
        else:
            X.XUngrabKey(d, ESCAPE, ANY_MODIFIER, win)
    if (VIEW_ONLY or is_open) != grabbed:  # clicks: for double-click, and to close the menu by clicking elsewhere
        grabbed = not grabbed
        if grabbed:
            X.XGrabButton(d, 1, ANY_MODIFIER, win, 0, 1 << 2, ASYNC, ASYNC, 0, 0)
        else:
            X.XUngrabButton(d, 1, ANY_MODIFIER, win)
    X.XMoveResizeWindow(d, menu, EDGE, EDGE, *shape())
    X.XRaiseWindow(d, menu)
    draw()


def reveal():
    """Show the menu button when the mouse moves near an edge or the button's place, and hide it again later."""
    global visible, hide_at, pointer, is_open
    a, b, rx, ry, x, y, keys = Win(), Win(), C.c_int(), C.c_int(), C.c_int(), C.c_int(), C.c_uint()
    X.XQueryPointer(d, win, *(C.byref(v) for v in (a, b, rx, ry, x, y, keys)))
    at, now = (x.value, y.value), time.monotonic()
    if at != pointer:
        pointer, moved = at, pointer is not None
        (wide, high), (w, h) = size(win), shape()
        inside = 0 <= at[0] < wide and 0 <= at[1] < high
        edge = min(at[0], at[1], wide - 1 - at[0], high - 1 - at[1]) < NEAR
        over = at[0] < EDGE + w + NEAR and at[1] < EDGE + h + NEAR
        if moved and inside and is_open:
            hide_at = now + READING if over else min(hide_at, now + LINGER)
        elif moved and inside and (edge or over):
            hide_at = now + LINGER
        elif is_open:  # the mouse left the window
            hide_at = min(hide_at, now + LINGER)
    if busy:
        hide_at = now + LINGER
    if is_open and now >= hide_at:
        is_open = False
        refresh()
    if visible != (now < hide_at):
        visible = not visible
        (X.XMapWindow if visible else X.XUnmapWindow)(d, menu)
        if not visible:
            X.XClearArea(d, win, 0, 0, 0, 0, 1)  # have scrcpy repaint where it was, even if the phone's picture is still
        if visible:
            refresh()


def switch():
    for kind in (2, 3):  # press, release
        e = Event()
        e.input = Input(type=kind, display=d, window=win, root=root, same_screen=1, code=F11, time=0)
        X.XSendEvent(d, win, 0, kind - 1, C.byref(e))  # mask 1 is key press, 2 is key release


def run(*args, **env):
    subprocess.Popen([SCRIPT, *args], env=dict(os.environ, **env), start_new_session=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def toggle_control():
    """scrcpy can't change this while it runs, so open the phone again the other way, looking the same."""
    global busy
    if busy:
        return
    busy = True
    keep = [a for a in ARGS if a not in ("--no-control", "-n", "--fullscreen", "-f")
            and not a.startswith(("--window-width=", "--window-height="))]
    if caught:
        keep.append("--fullscreen")
    else:
        keep += ["--window-width=%d" % size(win)[0], "--window-height=%d" % size(win)[1]]
    run("_restart", *keep, *([] if VIEW_ONLY else ["--no-control"]), MIRROR_SERIAL=SERIAL)


def guide():
    if caught:
        switch()
    run("guide")


def close():
    os.kill(PID, signal.SIGTERM)


def click(x, y, when):
    global is_open, last, hide_at
    wide, high = shape()
    inside = visible and EDGE <= x < EDGE + wide and EDGE <= y < EDGE + high
    if is_open:
        row = (y - EDGE) // ROW if inside else 0
        action = items()[row - 1][1] if row else None
        is_open, last = False, 0
        if action:
            action()
        refresh()
    elif inside:
        is_open, last = not busy, 0
        hide_at = time.monotonic() + READING
        refresh()
    elif VIEW_ONLY and last and when - last < DOUBLE_CLICK_MS:
        last = 0
        switch()
    else:
        last = when


escape = False
menu = X.XCreateWindow(d, win, EDGE, EDGE, px(34), px(34), 0, X.XDefaultDepth(d, screen), 1, X.XDefaultVisual(d, screen),
                       1 << 1 | 1 << 3 | 1 << 11 | 1 << 13,  # background, border, events, colormap
                       C.byref(Attributes(background_pixel=0x212126, event_mask=1 << 2 | 1 << 15,
                                          colormap=X.XDefaultColormap(d, screen))))
X.XSelectInput(d, win, 1 << 22 | 1 << 17)  # property and size changes
refresh()
hide_at = time.monotonic() + 4  # show it at first, so that people know it's there
while alive():
    reveal()
    X.XFlush(d)
    if not X.XPending(d):
        select.select([X.XConnectionNumber(d)], [], [], .1)
    changed = False
    while X.XPending(d):
        e = Event()
        X.XNextEvent(d, C.byref(e))
        if e.type in (PROPERTY_NOTIFY, CONFIGURE_NOTIFY, EXPOSE):
            changed = changed or e.type != CONFIGURE_NOTIFY or e.input.root != menu  # the second window named is the one that changed
        elif e.type == KEY_PRESS and e.input.code == ESCAPE:
            if is_open:
                is_open = False
                refresh()
            elif caught:
                switch()
        elif e.type == BUTTON_PRESS and e.input.code == 1:
            at = EDGE if e.input.window == menu else 0
            click(e.input.x + at, e.input.y + at, e.input.time)
    if changed:
        refresh()
