"""A minimal QR code maker: version 3, error correction L, up to 53 bytes of text."""

SIZE, DATA, ECC = 29, 55, 15


def _mul(a, b):  # multiply in GF(256) with the QR polynomial
    out = 0
    while b:
        if b & 1:
            out ^= a
        a = a << 1 ^ (0x11D if a & 0x80 else 0)
        b >>= 1
    return out


def _ecc(data):
    gen, root = [1], 1
    for _ in range(ECC):
        gen = [a ^ _mul(b, root) for a, b in zip(gen + [0], [0] + gen)]
        root = _mul(root, 2)
    rest = list(data) + [0] * ECC
    for i in range(len(data)):
        lead = rest[i]
        for j, g in enumerate(gen):
            rest[i + j] ^= _mul(g, lead)
    return rest[-ECC:]


def matrix(text):
    """Return SIZE rows of SIZE booleans; True is a dark square."""
    raw = text.encode()
    if len(raw) > 53:
        raise ValueError("text too long for this QR size")
    bits = f"0100{len(raw):08b}" + "".join(f"{b:08b}" for b in raw) + "0000"
    words = [int(bits[i:i + 8], 2) for i in range(0, len(bits), 8)]
    words += [(0xEC, 0x11)[i % 2] for i in range(DATA - len(words))]
    words += _ecc(words)
    stream = "".join(f"{w:08b}" for w in words)

    m = [[None] * SIZE for _ in range(SIZE)]  # m[y][x]; None means free for data

    def put(x, y, dark):
        if 0 <= x < SIZE and 0 <= y < SIZE:
            m[y][x] = bool(dark)

    for cx, cy in ((3, 3), (SIZE - 4, 3), (3, SIZE - 4)):  # corner squares
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                put(cx + dx, cy + dy, max(abs(dx), abs(dy)) not in (2, 4))
    for dy in range(-2, 3):  # small alignment square
        for dx in range(-2, 3):
            put(22 + dx, 22 + dy, max(abs(dx), abs(dy)) != 1)
    for i in range(8, SIZE - 8):  # timing lines
        put(i, 6, i % 2 == 0)
        put(6, i, i % 2 == 0)

    fmt = 0b01000  # level L, mask 0
    rem = fmt
    for _ in range(10):
        rem = rem << 1 ^ (rem >> 9) * 0x537
    fmt = (fmt << 10 | rem) ^ 0x5412
    first = [(8, i) for i in range(6)] + [(8, 7), (8, 8), (7, 8)] + [(14 - i, 8) for i in range(9, 15)]
    second = [(SIZE - 1 - i, 8) for i in range(8)] + [(8, SIZE - 15 + i) for i in range(8, 15)]
    for spots in (first, second):
        for i, (x, y) in enumerate(spots):
            put(x, y, fmt >> i & 1)
    put(8, SIZE - 8, True)

    pos, right = 0, SIZE - 1
    while right > 0:
        if right == 6:
            right = 5
        for step in range(SIZE):
            y = SIZE - 1 - step if (right + 1) & 2 == 0 else step
            for x in (right, right - 1):
                if m[y][x] is None:
                    bit = pos < len(stream) and stream[pos] == "1"
                    pos += 1
                    m[y][x] = bit ^ ((x + y) % 2 == 0)
        right -= 2
    return m


def pixels(text, scale=9, border=4):
    """Return (width, RGB bytes) for a black-on-white picture of the code."""
    rows, side = matrix(text), (SIZE + 2 * border) * scale
    out = bytearray(b"\xff" * (side * side * 3))
    for y, row in enumerate(rows):
        for x, dark in enumerate(row):
            if dark:
                for line in range(scale):
                    at = (((y + border) * scale + line) * side + (x + border) * scale) * 3
                    out[at:at + scale * 3] = bytes(scale * 3)
    return side, bytes(out)
