"""Generate deterministic import inputs and LittleCMS reference rasters for ImportMatrixTest."""
from io import BytesIO
from pathlib import Path
from struct import pack, pack_into, unpack_from
import zipfile
import zlib
from PIL import Image, ImageCms, ImageOps

OUT = Path(__file__).resolve().parents[1] / "app/src/androidTest/assets/import41.bin"
OUT.parent.mkdir(parents=True, exist_ok=True)


def rgb_profile(p3=False):
    # Keep the sRGB transfer curve. Display P3 uses different primaries, also D65.
    data = bytearray(ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
    data[24:36] = pack(">6H", 2026, 1, 1, 0, 0, 0)
    if p3:
        tags = dict(unpack_from(">4sI", data, 132 + i*12) for i in range(unpack_from(">I", data, 128)[0]))
        # D50-adapted matrix columns, ICC s15Fixed16.
        for tag, xyz in [(b"rXYZ", (.515102, .241182, -.001049)),
                         (b"gXYZ", (.291965, .692236, .041882)),
                         (b"bXYZ", (.157153, .066581, .784378))]:
            pack_into(">3i", data, tags[tag]+8, *(round(x*65536) for x in xyz))
        pack_into(">6I", data, tags[b"chrm"]+12, *(round(x*65536) for x in (.68,.32,.265,.69,.15,.06)))
        data[tags[b"desc"]+28:tags[b"desc"]+54] = "Display P3   ".encode("utf-16-be")
    return bytes(data)


def png16():
    def chunk(kind, payload):
        return pack(">I", len(payload)) + kind + payload + pack(">I", zlib.crc32(kind+payload))
    rows = bytearray()
    expected = bytearray()
    for y in range(16):
        rows.append(0)
        for x in range(257):
            rgba = (x*255, 65535-x*255, (x*419+y*19) % 65536, y*4369)
            rows.extend(pack(">4H", *rgba))
            expected.extend(round(c/257) for c in rgba)
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", pack(">2I5B", 257,16,16,6,0,0,0)) +
           chunk(b"sRGB", b"\0") + chunk(b"IDAT", zlib.compress(rows)) + chunk(b"IEND", b""))
    return png, bytes(expected)


srgb, p3 = rgb_profile(), rgb_profile(True)
bars = Image.new("RGB", (64, 40))
bars.putdata([((x*4 + y*2) % 256, y*6, (x*3+y) % 256) for y in range(40) for x in range(64)])
alpha = bars.convert("RGBA")
mask = Image.new("L", bars.size)
mask.putdata([(0,1,2,16,64,127,128,191,254,255)[y//4] for y in range(40) for x in range(64)])
alpha.putalpha(mask)
entries, cases = {}, []


def add(name, fmt, image, tolerance, orientation=1, profile=None, **options):
    buf = BytesIO()
    if orientation != 1:
        exif = Image.Exif()
        exif[274] = orientation
        options["exif"] = exif
    if profile:
        options["icc_profile"] = profile
    image.save(buf, fmt, **options)
    encoded = buf.getvalue()
    decoded = Image.open(BytesIO(encoded))
    decoded.load()
    assert decoded.getexif().get(274, 1) == orientation
    rgba = ImageOps.exif_transpose(decoded).convert("RGBA")
    if profile:
        assert decoded.info["icc_profile"] == profile
        rgb = ImageCms.profileToProfile(rgba.convert("RGB"), BytesIO(profile), BytesIO(srgb),
                                        renderingIntent=ImageCms.Intent.RELATIVE_COLORIMETRIC)
        rgb.putalpha(rgba.getchannel("A"))
        rgba = rgb
    entries[name] = encoded
    entries[name+".rgba"] = rgba.tobytes()
    cases.append((name, *rgba.size, tolerance, 0))


# Limits are absolute premultiplied 8-bit channel deltas. Alpha is exact for 8-bit.
add("png", "PNG", bars, 0)
add("png-alpha", "PNG", alpha, 1)
add("png-gray", "PNG", bars.convert("L"), 0)
add("png-srgb", "PNG", alpha, 1, profile=srgb)
add("png-p3", "PNG", bars, 2, profile=p3)
add("png-p3-alpha", "PNG", alpha, 2, profile=p3)
add("png-exif", "PNG", alpha, 1, 6)
for orientation in range(1, 9):
    add(f"jpeg-{orientation}", "JPEG", bars, 3, orientation, quality=94, subsampling=0)
add("jpeg-progressive", "JPEG", bars, 3, quality=91, progressive=True, subsampling=0)
add("jpeg-p3", "JPEG", bars, 5, 8, p3, quality=96, progressive=True, subsampling=0)
add("webp-lossless", "WEBP", bars, 0, lossless=True)
add("webp-alpha", "WEBP", alpha, 1, lossless=True)
add("webp-exif", "WEBP", alpha, 1, 5, lossless=True)
add("webp-p3", "WEBP", bars, 2, profile=p3, lossless=True)
add("webp-lossy", "WEBP", bars, 3, quality=88)
add("webp-lossy-alpha", "WEBP", alpha, 3, quality=88)
entries["png16"], entries["png16.rgba"] = png16()
cases.append(("png16", 257, 16, 2, 1))
buf = BytesIO()
bars.save(buf, "WEBP", save_all=True, append_images=[bars.transpose(Image.Transpose.FLIP_LEFT_RIGHT)])
entries["animated"] = buf.getvalue()
entries["cases"] = "\n".join(" ".join(map(str, c)) for c in cases).encode()
with zipfile.ZipFile(OUT, "w") as archive:
    for name, data in entries.items():
        archive.writestr(zipfile.ZipInfo(name), data, compress_type=zipfile.ZIP_DEFLATED)
print(len(cases), "fixtures", OUT.stat().st_size, "bytes")
