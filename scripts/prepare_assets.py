#!/usr/bin/env python3
"""
跨平台 VR 全景作业素材并发生成脚本。

功能：
1. 校验 script_plan.json 结构与字数建议（标题 ≤ 30 字、解说词 100–130 字、文本热点 60–85 字）。
2. 生成 16:9 封面 cover.jpg（1200×675，≤ 1MB）。
   路径：本地 HTML/SVG -> Chrome/Chromium Headless -> Pillow（或 macOS sips）压缩。
3. 使用 edge-tts 并发生成各场景 .mp3 语音解说（macOS 可选 say+afconvert+lameenc 离线兜底）。
4. 自动校验生成文件的体积与音频时长（支持 ffprobe / mutagen / macOS afinfo）。
5. 可选 --copy-to 将生成的封面与音频同步复制到浏览器上传目录。
"""

from __future__ import annotations

import argparse
import asyncio
import html
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="并发生成 VR 全景作业封面与语音解说素材")
    parser.add_argument("--plan", required=True, help="script_plan.json 路径")
    parser.add_argument("--out", default="./output", help="输出目录（默认 ./output）")
    parser.add_argument("--copy-to", default="", help="可选：同步复制生成的素材到指定上传目录")
    parser.add_argument("--voice", default="", help="覆盖默认 TTS 音色（默认 zh-CN-YunxiNeural）")
    parser.add_argument("--rate", default="", help="覆盖默认 TTS 语速（默认 -4%%）")
    parser.add_argument("--concurrency", type=int, default=4, help="TTS 最大并发数（默认 4）")
    parser.add_argument("--skip-cover", action="store_true", help="跳过封面生成")
    parser.add_argument("--skip-audio", action="store_true", help="跳过语音生成")
    parser.add_argument("--check-only", action="store_true", help="仅校验 script_plan.json，不生成文件")
    return parser.parse_args()


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", name.strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("._")
    return cleaned or "scene"


def count_chars(text: str) -> int:
    return len(re.sub(r"\s+", "", text))


def load_and_validate_plan(plan_path: Path) -> tuple[dict[str, Any], list[str], list[str]]:
    if not plan_path.is_file():
        return {}, [f"找不到配置文件：{plan_path}"], []

    data = json.loads(plan_path.read_text(encoding="utf-8"))
    errors: list[str] = []
    warnings: list[str] = []

    title = str(data.get("title", "")).strip()
    if not title:
        errors.append("缺少 title 字段")
    elif len(title) > 30:
        warnings.append(f"title 长度为 {len(title)} 字，超过平台建议的 30 字上限")

    scenes = data.get("scenes")
    if not isinstance(scenes, list) or not scenes:
        errors.append("scenes 必须为非空数组")
        return data, errors, warnings

    for idx, scene in enumerate(scenes, start=1):
        prefix = f"场景 {idx}"
        name = str(scene.get("name", "")).strip()
        if not name:
            errors.append(f"{prefix} 缺少 name 字段")
        narration = str(scene.get("narration", "")).strip()
        if not narration:
            errors.append(f"{prefix} 缺少 narration 字段")
        else:
            n_len = count_chars(narration)
            if not (100 <= n_len <= 130):
                warnings.append(f"{prefix}（{name}）解说词 {n_len} 字，建议 100–130 字")

        hotspots = scene.get("text_hotspots", [])
        if not isinstance(hotspots, list):
            errors.append(f"{prefix} 的 text_hotspots 必须为数组")
        else:
            for h_idx, hs in enumerate(hotspots, start=1):
                body = str(hs.get("content", "")).strip()
                h_len = count_chars(body)
                if h_len and not (60 <= h_len <= 85):
                    warnings.append(
                        f"{prefix}（{name}）文本热点 {h_idx} 为 {h_len} 字，建议 60–85 字"
                    )

    return data, errors, warnings


def build_cover_html(plan: dict[str, Any]) -> str:
    title = html.escape(str(plan.get("title", "VR 全景思政实践作品")))
    subtitle = html.escape(str(plan.get("subtitle", plan.get("venue", ""))))
    badge = html.escape(str(plan.get("course", "新时代实践教育")))
    scene_count = len(plan.get("scenes", []))
    footer = html.escape(f"{plan.get('venue', '')} · {scene_count} 个全景场景 · 语音解说与交互热点".strip(" ·"))

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1200px;
    height: 675px;
    overflow: hidden;
    font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif;
    background: radial-gradient(circle at 82% 20%, #8f1d22 0%, #5c1015 48%, #2e070b 100%);
    color: #fff7ec;
    position: relative;
  }}
  .grid {{
    position: absolute;
    inset: 0;
    background-image:
      linear-gradient(rgba(235, 196, 120, 0.08) 1px, transparent 1px),
      linear-gradient(90deg, rgba(235, 196, 120, 0.08) 1px, transparent 1px);
    background-size: 60px 60px;
  }}
  .frame {{
    position: absolute;
    inset: 34px;
    border: 1.5px solid rgba(235, 196, 120, 0.48);
    border-radius: 12px;
    padding: 58px 66px;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }}
  .badge {{
    display: inline-block;
    width: fit-content;
    padding: 8px 20px;
    border: 1px solid rgba(242, 206, 134, 0.72);
    border-radius: 999px;
    color: #f3d28e;
    font-size: 20px;
    letter-spacing: 2px;
    background: rgba(242, 206, 134, 0.08);
  }}
  .title {{
    margin-top: 26px;
    font-size: 62px;
    font-weight: 700;
    line-height: 1.2;
    letter-spacing: 2px;
    text-shadow: 0 6px 24px rgba(0, 0, 0, 0.35);
    max-width: 960px;
  }}
  .subtitle {{
    margin-top: 18px;
    font-size: 28px;
    color: rgba(255, 240, 214, 0.88);
    letter-spacing: 1px;
  }}
  .accent-line {{
    width: 112px;
    height: 4px;
    background: linear-gradient(90deg, #f3d28e, rgba(243, 210, 142, 0.12));
    margin-top: 26px;
    border-radius: 2px;
  }}
  .footer {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    font-size: 20px;
    color: rgba(243, 210, 142, 0.86);
    letter-spacing: 1px;
  }}
  .emblem {{
    position: absolute;
    right: 78px;
    bottom: 92px;
    width: 240px;
    height: 240px;
    opacity: 0.16;
  }}
</style>
</head>
<body>
  <div class="grid"></div>
  <svg class="emblem" viewBox="0 0 200 200" xmlns="http://www.w3.org/2000/svg">
    <circle cx="100" cy="100" r="88" fill="none" stroke="#f3d28e" stroke-width="3"/>
    <circle cx="100" cy="100" r="70" fill="none" stroke="#f3d28e" stroke-width="1.5" stroke-dasharray="6 6"/>
    <polygon points="100,26 119,76 173,76 129,108 146,160 100,128 54,160 71,108 27,76 81,76" fill="#f3d28e"/>
  </svg>
  <div class="frame">
    <div>
      <div class="badge">{badge}</div>
      <h1 class="title">{title}</h1>
      <div class="accent-line"></div>
      <div class="subtitle">{subtitle}</div>
    </div>
    <div class="footer">
      <span>{footer}</span>
      <span>720° VR 全景导览</span>
    </div>
  </div>
</body>
</html>
"""


def find_browser_binary() -> str | None:
    candidates = [
        "google-chrome",
        "chromium",
        "chromium-browser",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    ]
    for item in candidates:
        if os.path.isabs(item) and os.path.isfile(item):
            return item
        found = shutil.which(item)
        if found:
            return found
    return None


def convert_png_to_jpg(png_path: Path, jpg_path: Path) -> bool:
    # 1. 优先使用 Pillow（跨平台）
    try:
        from PIL import Image  # type: ignore

        with Image.open(png_path) as img:
            rgb = img.convert("RGB").resize((1200, 675), Image.Resampling.LANCZOS)
            for quality in (88, 82, 75, 65):
                rgb.save(jpg_path, format="JPEG", quality=quality, optimize=True)
                if jpg_path.stat().st_size <= 1024 * 1024:
                    return True
        return jpg_path.exists()
    except ImportError:
        pass

    # 2. macOS sips 兜底
    if platform.system() == "Darwin" and shutil.which("sips"):
        res = subprocess.run(
            [
                "sips",
                "-z",
                "675",
                "1200",
                "-s",
                "format",
                "jpeg",
                "-s",
                "formatOptions",
                "85",
                str(png_path),
                "--out",
                str(jpg_path),
            ],
            capture_output=True,
            text=True,
        )
        return res.returncode == 0 and jpg_path.exists()

    return False


def generate_cover(plan: dict[str, Any], out_dir: Path) -> Path | None:
    browser = find_browser_binary()
    if not browser:
        print("[WARN] 未找到 Chrome/Chromium/Edge，跳过封面自动渲染（可手动准备 1200×675 JPG ≤ 1MB）")
        return None

    html_path = out_dir / "cover.html"
    png_path = out_dir / "cover_raw.png"
    jpg_path = out_dir / "cover.jpg"
    html_path.write_text(build_cover_html(plan), encoding="utf-8")

    cmd = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--no-sandbox",
        "--hide-scrollbars",
        "--window-size=1200,675",
        f"--screenshot={png_path}",
        html_path.resolve().as_uri(),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0 or not png_path.is_file():
        print(f"[WARN] 浏览器渲染封面失败：{res.stderr.strip()}")
        return None

    if not convert_png_to_jpg(png_path, jpg_path):
        print(f"[WARN] 未安装 Pillow 且无 sips，已保留 PNG：{png_path}。可运行 pip install pillow 后重试")
        return None

    png_path.unlink(missing_ok=True)
    size_kb = jpg_path.stat().st_size / 1024
    print(f"[OK] 封面已生成：{jpg_path}（{size_kb:.1f} KB）")
    return jpg_path


def macos_offline_tts(text: str, out_mp3: Path) -> bool:
    if platform.system() != "Darwin" or not (shutil.which("say") and shutil.which("afconvert")):
        return False
    try:
        import lameenc  # type: ignore
        import wave
    except ImportError:
        return False

    with tempfile.TemporaryDirectory() as tmp:
        aiff_path = Path(tmp) / "tmp.aiff"
        wav_path = Path(tmp) / "tmp.wav"
        subprocess.run(["say", "-v", "Tingting", "-o", str(aiff_path), text], check=True)
        subprocess.run(
            ["afconvert", "-f", "WAVE", "-d", "LEI16@22050", str(aiff_path), str(wav_path)],
            check=True,
        )
        with wave.open(str(wav_path), "rb") as wf:
            pcm = wf.readframes(wf.getnframes())
            encoder = lameenc.Encoder()
            encoder.set_bit_rate(64)
            encoder.set_in_sample_rate(wf.getframerate())
            encoder.set_channels(wf.getnchannels())
            encoder.set_quality(5)
            mp3_bytes = encoder.encode(pcm) + encoder.flush()
        out_mp3.write_bytes(mp3_bytes)
    return out_mp3.is_file() and out_mp3.stat().st_size > 0


async def synthesize_one(
    sem: asyncio.Semaphore,
    text: str,
    out_mp3: Path,
    voice: str,
    rate: str,
) -> tuple[Path, str]:
    async with sem:
        try:
            import edge_tts  # type: ignore

            communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
            await communicate.save(str(out_mp3))
            if out_mp3.is_file() and out_mp3.stat().st_size > 0:
                return out_mp3, "edge-tts"
        except Exception as exc:
            if macos_offline_tts(text, out_mp3):
                return out_mp3, "macos-say-fallback"
            raise RuntimeError(f"生成 {out_mp3.name} 失败：{exc}") from exc

        if macos_offline_tts(text, out_mp3):
            return out_mp3, "macos-say-fallback"
        raise RuntimeError(f"生成 {out_mp3.name} 失败：输出为空")


def probe_duration_seconds(mp3_path: Path) -> float | None:
    if shutil.which("ffprobe"):
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(mp3_path),
            ],
            capture_output=True,
            text=True,
        )
        if res.returncode == 0 and res.stdout.strip():
            try:
                return float(res.stdout.strip())
            except ValueError:
                pass

    try:
        from mutagen.mp3 import MP3  # type: ignore

        return float(MP3(str(mp3_path)).info.length)
    except Exception:
        pass

    if platform.system() == "Darwin" and shutil.which("afinfo"):
        res = subprocess.run(["afinfo", str(mp3_path)], capture_output=True, text=True)
        match = re.search(r"estimated duration:\s*([0-9.]+)\s*sec", res.stdout)
        if match:
            return float(match.group(1))

    return None


async def generate_audios(
    plan: dict[str, Any],
    out_dir: Path,
    voice: str,
    rate: str,
    concurrency: int,
) -> list[Path]:
    audio_dir = out_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(max(1, concurrency))
    scenes = plan["scenes"]

    tasks = []
    for idx, scene in enumerate(scenes, start=1):
        filename = scene.get("audio_file") or f"{idx:02d}_{sanitize_filename(str(scene['name']))}.mp3"
        out_mp3 = audio_dir / filename
        tasks.append(synthesize_one(sem, str(scene["narration"]).strip(), out_mp3, voice, rate))

    results = await asyncio.gather(*tasks)
    outputs: list[Path] = []
    for mp3_path, engine in results:
        size_kb = mp3_path.stat().st_size / 1024
        dur = probe_duration_seconds(mp3_path)
        dur_str = f"{dur:.1f}s" if dur is not None else "未知时长"
        print(f"[OK] {mp3_path.name} | {size_kb:.1f} KB | {dur_str} | {engine}")
        outputs.append(mp3_path)
    return outputs


def main() -> int:
    args = parse_args()
    plan_path = Path(args.plan).expanduser().resolve()
    plan, errors, warnings = load_and_validate_plan(plan_path)

    for w in warnings:
        print(f"[WARN] {w}")
    if errors:
        for e in errors:
            print(f"[ERROR] {e}", file=sys.stderr)
        return 1

    print(f"[OK] script_plan 校验通过：{plan.get('title')}（共 {len(plan['scenes'])} 景）")
    if args.check_only:
        return 0

    out_dir = Path(args.out).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    generated: list[Path] = []
    if not args.skip_cover:
        cover = generate_cover(plan, out_dir)
        if cover:
            generated.append(cover)

    if not args.skip_audio:
        voice = args.voice or str(plan.get("voice", "zh-CN-YunxiNeural"))
        rate = args.rate or str(plan.get("rate", "-4%"))
        audios = asyncio.run(generate_audios(plan, out_dir, voice, rate, args.concurrency))
        generated.extend(audios)

    if args.copy_to and generated:
        dest = Path(args.copy_to).expanduser().resolve()
        dest.mkdir(parents=True, exist_ok=True)
        for src in generated:
            shutil.copy2(src, dest / src.name)
        print(f"[OK] 已同步复制 {len(generated)} 个文件到：{dest}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
