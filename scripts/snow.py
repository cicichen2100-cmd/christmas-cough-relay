"""Layer sparse, continuous snow on a finished 10–15 second MP4. Preserve audio."""

import argparse
import math
from pathlib import Path
import random
import shutil
import subprocess
import tempfile

import numpy as np


def ffmpeg_path():
    binary = shutil.which("ffmpeg")
    if not binary:
        import imageio_ffmpeg
        binary = imageio_ffmpeg.get_ffmpeg_exe()
    return binary


def geometry(binary, source):
    # The decoded Y4M header includes orientation correction and a rational FPS.
    raw = subprocess.check_output([
        binary, "-v", "error", "-nostdin", "-i", str(source), "-map", "0:v:0",
        "-frames:v", "1", "-pix_fmt", "yuv420p", "-f", "yuv4mpegpipe", "-"])
    fields = {x[0]: x[1:] for x in raw.split(b"\n", 1)[0].decode("ascii").split()[1:]}
    num, den = map(int, fields.get("F", "0:1").split(":"))
    if not den or not 1 <= num / den <= 60:
        num, den = 30, 1
    return int(fields["W"]), int(fields["H"]), num, den


def masks(width, height, fps, faces=()):
    """Emit opacity only. Subpixel motion, a shared breeze and three depth planes."""
    rng = random.Random(2412)
    size = min(width, height)
    alpha = np.zeros((height, width), dtype=np.uint8)
    # Ellipses cover the eyes, glasses and mouth, with a soft edge for small nods.
    zones = [(x*width, y*height, .64*w*width, .63*h*height) for x, y, w, h in faces]
    flakes = []
    margin = 16
    # Count, apparent radius, downward speed and peak opacity: far to near.
    for count, radius, speed, opacity in (
            (55, 1.6, .065, .52), (29, 3.1, .112, .68), (7, 6.2, .175, .39)):
        for i in range(count):
            r = max(1.1, radius * size / 720 * rng.uniform(.72, 1.27))
            # Stratify initial heights so snow is already falling across the first frame.
            y = (i + rng.random()) / count * (height + 2*margin)
            flakes.append((rng.random()*width, y, r, speed*size*rng.uniform(.8, 1.2),
                           255*opacity*rng.uniform(.7, 1.), rng.random()*math.tau,
                           rng.uniform(.75, 1.6), rng.uniform(-.014, .018)*size))
    grid = np.arange(-margin, margin+1, dtype=np.float32)
    # The primary video controls the end of the stream, including shorter clips.
    for frame in range(math.ceil(16*fps)):
        t = frame / fps
        alpha.fill(0)
        wind = .022*size*math.sin(.65*t)
        for x0, y0, r, v, light, phase, freq, drift in flakes:
            x = (x0 + drift*t + wind + v*.19*math.sin(freq*t+phase) + margin) % (width+2*margin) - margin
            y = (y0 + v*t + v*.045*math.sin(t+phase)) % (height+2*margin) - margin
            for cx, cy, rx, ry in zones:
                d = ((x-cx)/rx)**2 + ((y-cy)/ry)**2
                light *= min(1., max(0., (d-.72)/.75))
            if light < 1:
                continue
            ix, iy, reach = round(x), round(y), min(margin, math.ceil(1.7*r))
            left, top = max(0, ix-reach), max(0, iy-reach)
            right, bottom = min(width, ix+reach+1), min(height, iy+reach+1)
            if left >= right or top >= bottom:
                continue
            dx = grid[left-ix+margin:right-ix+margin] + (ix-x)
            dy = grid[top-iy+margin:bottom-iy+margin] + (iy-y)
            weight = (dx*dx + dy[:, None]**2*.86) / (r*r)
            particle = (light * np.exp(-1.9*weight)).astype(np.uint8)
            patch = alpha[top:bottom, left:right]
            np.maximum(patch, particle, out=patch)
        yield alpha.tobytes()


def render(source, target, faces):
    if source.resolve() == target.resolve() or target.exists():
        raise ValueError("Use a fresh output path and keep the original MP4.")
    binary = ffmpeg_path()
    w, h, num, den = geometry(binary, source)
    scale = min(1., 720/min(w, h))
    mw, mh = round(w*scale), round(h*scale)
    rate = f"{num}/{den}"
    graph = (f"[1:v]scale={w}:{h}:flags=bilinear,format=gray[a];"
             f"color=c=0xf8fbff:s={w}x{h}:r={rate}[white];"
             "[white][a]alphamerge=shortest=1[layer];"
             "[0:v][layer]overlay=eof_action=pass[out]")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        part = Path(tmp) / "snow.mp4"
        cmd = [binary, "-v", "error", "-nostdin", "-i", str(source),
               "-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{mw}x{mh}",
               "-framerate", rate, "-i", "pipe:0", "-filter_complex", graph,
               "-map", "[out]", "-map", "0:a?", "-c:a", "copy", "-c:v", "libx264",
               "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p",
               "-movflags", "+faststart", str(part)]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            try:
                with proc.stdin:
                    for mask in masks(mw, mh, num/den, faces):
                        proc.stdin.write(mask)
            except BrokenPipeError:
                pass  # The source video reached its last frame; check the exit code.
            if proc.wait():
                raise RuntimeError("Snow encoding failed; the source MP4 is untouched.")
        part.replace(target)
    return target


def face(value):
    values = tuple(map(float, value.split(",")))
    if len(values) != 4 or not all(0 < v <= 1 for v in values):
        raise argparse.ArgumentTypeError("Use normalized face center x,y and full width,height.")
    return values


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("target", type=Path)
    parser.add_argument("--face", type=face, action="append", default=[])
    args = parser.parse_args()
    print(render(args.source, args.target, args.face))
