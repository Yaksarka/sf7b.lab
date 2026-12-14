"""Compare controlled Low Freq Banding runs, keeping private originals outside Git."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

ORIGINALS = {
    "g4": "57f0a110efc929cdc87e20dc204b82a46af659569a95b074b62a22e163c0a680",
    "g1": "fe63607df94141cb8aaca6c32cfd17e7cc6bdca176d8629fad7836f8192829c1",
    "o4": "2cb6d9ab6fe0adaea7c617a987e10df94e44f083d3ba7000ff4860e71b374d6c",
    "o2": "69e2ac56d730e77ef63427e5e8b8245d56226d9f1712d9d5451b60f34ecd5a0b",
}


def read(path, size, mode):
    with Image.open(path) as im:
        if im.size != size or im.mode != mode:
            raise ValueError(f"Unexpected dimensions or channels in {path.name}")
        return im.convert("RGBa" if mode == "RGBA" else "RGB"), hashlib.sha256(path.read_bytes()).hexdigest()


def diff(a, b):
    delta = np.abs(np.asarray(a, dtype=np.int16) - np.asarray(b, dtype=np.int16))
    return dict(mae=delta.mean(axis=(0, 1)).round(4).tolist(),
                maximum=delta.max(axis=(0, 1)).tolist(),
                different_pixels=int(delta.any(axis=2).sum()))


def compare(folder, name):
    one = name.startswith("o")
    ref, digest = read(folder / (name + (".jpg" if one else ".png")),
                       (2000, 1500) if one else (2309, 1732), "RGB" if one else "RGBA")
    if digest != ORIGINALS[name]:
        raise ValueError(f"Wrong reference for {name}")
    full, export_hash = read(folder / f"band-{name}.png", (1280, 960), "RGBA")
    preview, preview_hash = read(folder / f"band-{name}-preview.png", (1024, 768), "RGBA")
    rgba = np.asarray(full)
    # Premultiplied RGB is the image composited over black for the JPEG comparison.
    normalized = ref.resize(full.size, Image.Resampling.BILINEAR)
    return dict(reference_sha256=digest, export_sha256=export_hash, preview_sha256=preview_hash,
                reference_size=ref.size, export_size=full.size, preview_size=preview.size,
                reference_channels=ref.mode,
                export_alpha_zero=int((rgba[:, :, 3] == 0).sum()),
                export_alpha_partial=int(((rgba[:, :, 3] > 0) & (rgba[:, :, 3] < 255)).sum()),
                reference_vs_export=diff(normalized, rgba[:, :, :3] if one else rgba),
                preview_vs_downscaled_export=diff(preview, full.resize(preview.size, Image.Resampling.BILINEAR)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    for suffix in (".png", "-preview.png"):
        if (folder / ("band-repeat" + suffix)).read_bytes() != (folder / ("band-g4" + suffix)).read_bytes():
            raise ValueError(f"Changed output after seed change: {suffix}")
    report = {name: compare(folder, name) for name in ORIGINALS}
    small, small_hash = read(folder / "band-small.png", (1280, 960), "RGBA")
    preview, preview_hash = read(folder / "band-small-preview.png", (1024, 768), "RGBA")
    original, _ = read(folder / "band-o2.png", small.size, "RGBA")
    own, _ = read(folder / "band-o4.png", small.size, "RGBA")
    if diff(own, original)["different_pixels"] == 0:
        raise ValueError("Source 2 did not affect the result")
    report["small"] = dict(source2_size=[320, 240], export_sha256=small_hash, preview_sha256=preview_hash,
                           source2_full_vs_small=diff(original, small),
                           preview_vs_downscaled_export=diff(preview, small.resize(
                               preview.size, Image.Resampling.BILINEAR)))
    report["checks"] = dict(g4_repeat_seed_byte_equal=True, self_vs_source2=diff(own, original))
    print(json.dumps(report, indent=2))
