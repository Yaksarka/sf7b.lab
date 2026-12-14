"""Compare PatchworkTest exports with private A51 PNGs. No original images are published."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

EXPECTED = {
    "grid": "282ee7279bfebc6f79fa90ac47e24b16c5fb310062473e14dbcdd7420f294151",
    "colors": "aa3d5767129595c368ed47dd2b43e94ee7aa73a41268bc6a3951d0749997c139",
    "pink": "f5f77f6373a5f11f53b9cbab17c08571e1c2593284647174660b4840cb1d01a2",
}


def load(path, size, expected=None):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if expected and digest != expected:
        raise ValueError(f"Unexpected reference: {path}")
    with Image.open(path) as image:
        if image.mode != "RGBA" or image.size != size:
            raise ValueError(f"Expected RGBA {size}: {path}")
        # Pillow RGBa is premultiplied, so hidden colors never enter the comparison.
        data = image.convert("RGBa")
        if expected:
            data = data.resize((1280, 960), Image.Resampling.BILINEAR)
        array = np.asarray(data, dtype=np.int16)
    alpha = array[:, :, 3]
    return array, dict(sha256=digest, size=size, alpha_zero=int((alpha == 0).sum()),
                       alpha_partial=int(((alpha > 0) & (alpha < 255)).sum()),
                       alpha_full=int((alpha == 255).sum()))


def compare(name, private, exports, device):
    a, ref = load(private / f"{name}.png", (2309, 1732), EXPECTED[name])
    b, own = load(exports / f"{name}.png", (1280, 960))
    delta = np.abs(a - b)
    result = dict(
        reference=ref, core=own, different_pixels=int(delta.any(axis=2).sum()),
        mae_rgba=delta.mean(axis=(0, 1)).round(4).tolist(),
        max_rgba=delta.max(axis=(0, 1)).tolist(),
        exact_pixels=int((delta == 0).all(axis=2).sum()),
    )
    if device:
        with Image.open(device / f"a51-{name}.png") as actual, Image.open(exports / f"{name}.png") as expected:
            if actual.mode != "RGBA" or actual.size != expected.size:
                raise ValueError(f"Android format mismatch: {name}")
            count = int(np.any(np.asarray(actual) != np.asarray(expected), axis=2).sum())
            result["a51_vs_core_straight_rgba_different_pixels"] = count
            if count:
                raise ValueError(f"Android differs from JVM at {count} pixels: {name}")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("private", type=Path)
    parser.add_argument("exports", type=Path)
    parser.add_argument("--device", type=Path)
    args = parser.parse_args()
    print(json.dumps({k: compare(k, args.private, args.exports, args.device) for k in EXPECTED}, indent=2))
