#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
OpenMontage — CHPT animatic 組裝（FFmpeg，離線）
為每段 key-visual 加上運鏡（zoompan 推/拉/橫移）、淡入淡出、
爆點白閃、結尾 fade-to-white，串接成精確 220 秒，並混入氛圍音床。
"""
from __future__ import annotations
import subprocess, shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FRAMES = ROOT / "frames"
OUT = ROOT / "out"
OUT.mkdir(exist_ok=True)
CLIPS = OUT / "clips"
CLIPS.mkdir(exist_ok=True)

FPS = 30
OUTW, OUTH = 1920, 1080

# n, 秒數, 運鏡模式
SEGS = [
    (1, 14, "push"), (2, 18, "push"), (3, 22, "push_slow"), (4, 24, "pull"),
    (5, 18, "pan"), (6, 16, "push"), (7, 26, "push_slow"), (8, 28, "push_slow"),
    (9, 28, "push"), (10, 26, "pull"),
]
HERO = 7            # 爆點：由白閃入
FINALE = 10         # 結尾：fade to white
TOTAL = sum(d for _, d, _ in SEGS)


def run(cmd):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        print("FFMPEG ERROR:\n", " ".join(cmd[:6]), "...\n", p.stderr[-1500:])
        raise SystemExit(1)


def motion(mode, d):
    """回傳 zoompan 的 z/x/y 表達式。"""
    D = d * FPS
    cx = "iw/2-(iw/zoom/2)"
    cy = "ih/2-(ih/zoom/2)"
    if mode == "push":
        return f"min(1.001+0.00060*on,1.34)", cx, cy
    if mode == "push_slow":
        return f"min(1.001+0.00034*on,1.30)", cx, cy
    if mode == "pull":
        return f"if(lte(on,1),1.30,max(1.30-0.00040*on,1.03))", cx, cy
    if mode == "pan":
        return "1.12", f"(iw-iw/zoom)*min(on/{D},1)", cy
    raise ValueError(mode)


def build_clip(n, d, mode):
    z, x, y = motion(mode, d)
    fin = "fade=t=in:st=0:d=0.5"
    if n == HERO:
        fin = "fade=t=in:st=0:d=0.4:color=white"          # 爆點白閃入
    if n == FINALE:
        fout = f"fade=t=out:st={d-2.0:.2f}:d=2.0:color=white"  # fade to white
    else:
        fout = f"fade=t=out:st={d-0.6:.2f}:d=0.6"
    vf = (
        f"scale=2560:1440,"
        f"zoompan=z='{z}':x='{x}':y='{y}':d=1:s={OUTW}x{OUTH}:fps={FPS},"
        f"{fin},{fout},format=yuv420p"
    )
    out = CLIPS / f"clip{n:02d}.mp4"
    run([
        "ffmpeg", "-y", "-loop", "1", "-t", str(d), "-r", str(FPS),
        "-i", str(FRAMES / f"seg{n:02d}.png"),
        "-vf", vf, "-c:v", "libx264", "-crf", "18", "-preset", "medium",
        "-pix_fmt", "yuv420p", str(out),
    ])
    print(f"  clip{n:02d}  {d:>2}s  {mode:<10} -> {out.name}")
    return out


def build_audio():
    """低頻氛圍音床 + 1:52 爆點低頻撞擊。"""
    out = OUT / "bed.m4a"
    fc = (
        "[0]volume=0.22[a];[1]volume=0.12[b];[2]volume=0.06[c];[3]volume=0.04[e];"
        "[a][b][c][e]amix=inputs=4:normalize=0,"
        "tremolo=f=0.12:d=0.5,highpass=f=35,lowpass=f=520,"
        f"afade=t=in:st=0:d=5,afade=t=out:st={TOTAL-6}:d=6[pad];"
        "[4]volume=0.7,lowpass=f=180,afade=t=out:st=0:d=2.3,adelay=112000|112000[boom];"
        "[pad][boom]amix=inputs=2:normalize=0,volume=1.3[mix]"
    )
    run([
        "ffmpeg", "-y",
        "-f", "lavfi", "-i", f"sine=frequency=55:duration={TOTAL}",
        "-f", "lavfi", "-i", f"sine=frequency=110:duration={TOTAL}",
        "-f", "lavfi", "-i", f"sine=frequency=146.83:duration={TOTAL}",
        "-f", "lavfi", "-i", f"sine=frequency=220:duration={TOTAL}",
        "-f", "lavfi", "-i", "sine=frequency=60:duration=2.6",
        "-filter_complex", fc, "-map", "[mix]", "-t", str(TOTAL),
        "-c:a", "aac", "-b:a", "160k", str(out),
    ])
    print("  audio bed ->", out.name)
    return out


def main():
    print(f"Building {TOTAL}s animatic ({OUTW}x{OUTH} @ {FPS}fps)")
    print("== per-segment motion clips ==")
    clips = [build_clip(n, d, m) for n, d, m in SEGS]

    # concat（精確總長 = 各段相加 = 220s）
    listf = OUT / "concat.txt"
    listf.write_text("".join(f"file '{c.as_posix()}'\n" for c in clips))
    silent = OUT / "_silent.mp4"
    run(["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(listf),
         "-c", "copy", str(silent)])

    bed = build_audio()

    final = OUT / "CHPT_精測的一天_animatic.mp4"
    run(["ffmpeg", "-y", "-i", str(silent), "-i", str(bed),
         "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest",
         "-movflags", "+faststart", str(final)])
    print("\nFINAL ->", final)


if __name__ == "__main__":
    main()
