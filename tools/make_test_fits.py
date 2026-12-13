import struct, math, sys

W = H = 256
rng = 12345
def rnd():
    global rng
    rng = (1103515245 * rng + 12345) & 0x7fffffff
    return rng / 0x7fffffff

pix = [1000 + int(300 * rnd()) for _ in range(W * H)]
# a few gaussian stars
stars = [(80, 90, 20000), (150, 120, 35000), (200, 190, 15000), (60, 200, 25000)]
for cx, cy, amp in stars:
    for y in range(max(0, cy - 10), min(H, cy + 11)):
        for x in range(max(0, cx - 10), min(W, cx + 11)):
            d2 = (x - cx) ** 2 + (y - cy) ** 2
            pix[y * W + x] = min(65000, pix[y * W + x] + int(amp * math.exp(-d2 / 18.0)))

cards = [
    "SIMPLE  =                    T",
    "BITPIX  =                   16",
    "NAXIS   =                    2",
    "NAXIS1  =                  256",
    "NAXIS2  =                  256",
    "BZERO   =                32768",
    "BSCALE  =                    1",
    "BUNIT   = 'ADU     '",
    "OBJECT  = 'Test    '",
    "END",
]
header = ""
for c in cards:
    header += c.ljust(80)
header = header.ljust(((len(header) + 2879) // 2880) * 2880)
out = bytearray(header.encode("ascii"))
data = b"".join(struct.pack(">H", v) for v in pix)
data += b"\x00" * (((len(data) + 2879) // 2880) * 2880 - len(data))
out += data
path = sys.argv[1] if len(sys.argv) > 1 else "test.fits"
open(path, "wb").write(out)
print("wrote", path, len(out), "bytes")
