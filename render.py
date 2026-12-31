"""Render the bszzz Neon HUD using only a local GoPro MP4 and a time interval."""
import argparse
import json
import math
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image
import gpmf
import hud
import signals


def seconds(value):
    parts = [float(item) for item in str(value).split(":")]
    if not 1 <= len(parts) <= 3 or not all(math.isfinite(p) and p >= 0 for p in parts):
        raise ValueError("时间格式应为秒、MM:SS 或 HH:MM:SS。")
    if any(p >= 60 for p in parts[1:]) or any(not p.is_integer() for p in parts[:-1]):
        raise ValueError("请检查时间中的分、秒。")
    return sum(v * 60**i for i, v in enumerate(reversed(parts)))


def layout(width, height):
    if width < height or width % 2 or height % 2:
        raise ValueError("需要横向、宽高为偶数的原片。")
    ratio = min(width / 1440, height / 1080)
    def even(n):
        return 2 * round(n * ratio / 2)
    return (even(372), even(128)), width - even(372) - even(150), height - even(176)


def render(source, dest, cfg, preview=False):
    if dest.exists() or source == dest:
        raise ValueError("输出文件已存在，请另选文件名。")
    if dest.suffix.lower() != (".png" if preview else ".mp4"):
        raise ValueError("预览使用 PNG，成片使用 MP4。")
    video, track, fps = gpmf.inspect(source)
    start, end = seconds(cfg["start"]), seconds(cfg["end"])
    duration = end - start
    rate = float(fps)
    frames = round(duration * rate)
    if duration < 1 or end > float(video["duration"]) + .001:
        raise ValueError("请检查起止时间，至少选取 1 秒且不要超过原片。")
    size, x, y = layout(video["width"], video["height"])
    driver = cfg.get("driver", "bszzz") if cfg.get("show_driver", False) else None
    encoder = cfg.get("encoder", "libx264")
    if encoder not in ("libx264", "hevc_videotoolbox"):
        raise ValueError("encoder 可用 libx264 或 hevc_videotoolbox。")
    print(f"{video['width']}×{video['height']} @ {fps} | {frames} frames | {size} at {x},{y}")
    gps, acc = gpmf.read(source, track, float(video.get("start_time", 0)), start, end)
    data = signals.compute(gps, acc, start, end)
    mask = hud.panel_mask(size)
    if preview:
        at = seconds(cfg.get("preview_at", (start + end) / 2))
        if not start <= at < end:
            raise ValueError("preview_at 应在选定区间内，按原片时间填写。")
        panel = hud.draw(at, data, driver).resize(size, Image.Resampling.LANCZOS)
        panel.putalpha(mask)
        with dest.open("xb") as target:
            panel.save(target, format="PNG")
        return

    hw = encoder == "hevc_videotoolbox"
    codec = (["-c:v", encoder, "-b:v", "48M", "-bf", "0", "-g", "60", "-tag:v", "hvc1"]
             if hw else ["-c:v", encoder, "-preset", "veryfast", "-crf", "16"])
    in_range = "full" if video.get("color_range") == "pc" else "auto"
    vf = (f"[0:v]scale=in_range={in_range}:out_range=tv:in_color_matrix=bt709:out_color_matrix=bt709,"
          "format=yuv420p[video];"
          f"[1:v]scale={size[0]}:{size[1]}:flags=lanczos:out_color_matrix=bt709:out_range=tv,"
          "format=yuv420p[face];[face][2:v]alphamerge[hud];"
          f"[video][hud]overlay={x}:{y}:format=yuv420[out]")
    with TemporaryDirectory(dir=dest.parent) as folder:
        matte = Path(folder) / "mask.png"
        result = Path(folder) / "result.mp4"
        mask.save(matte)
        command = ["ffmpeg", "-nostdin", "-v", "error", "-n",
                   *(["-hwaccel", "videotoolbox"] if hw else []),
                   "-ss", str(start), "-t", str(duration), "-i", str(source),
                   "-f", "rawvideo", "-pixel_format", "rgb24", "-video_size", "1116x384",
                   "-framerate", str(fps), "-i", "-", "-i", str(matte),
                   "-filter_complex", vf, "-map", "[out]", "-map", "0:a:0?",
                   "-map_metadata", "-1", "-map_chapters", "-1", "-t", str(duration),
                   *codec, "-pix_fmt", "yuv420p", "-color_range", "tv",
                   "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
                   "-c:a", "aac", "-b:a", "224k", "-movflags", "+faststart", str(result)]
        with subprocess.Popen(command, stdin=subprocess.PIPE) as ff:
            try:
                for n in range(frames):
                    ff.stdin.write(hud.draw(start + n / rate, data, driver).tobytes())
            finally:
                ff.stdin.close()
            if ff.wait():
                raise RuntimeError("FFmpeg 导出失败，请检查编码器。")
        streams = gpmf.probe(result, "-show_streams")["streams"]
        output = streams[0]
        if abs(int(output["nb_frames"]) - frames) > 1 or abs(float(output["duration"]) - duration) > 1.1 / rate:
            raise RuntimeError("成片时长或帧数异常，未保存。")
        if (output["width"], output["height"]) != (video["width"], video["height"]):
            raise RuntimeError("成片分辨率发生意外变化。")
        if dest.exists():
            raise FileExistsError(dest)
        result.rename(dest)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--driver")
    parser.add_argument("--show-driver", action="store_true", default=None,
                        help="仅单独使用遥测时，显式开启车手名和标志")
    parser.add_argument("--encoder", choices=["libx264", "hevc_videotoolbox"])
    parser.add_argument("--preview", action="store_true")
    parser.add_argument("--preview-at")
    args = parser.parse_args()
    cfg = json.loads(args.config.read_text(encoding="utf-8")) if args.config else {}
    for key in ("start", "end", "encoder", "driver", "show_driver", "preview_at"):
        if getattr(args, key) is not None:
            cfg[key] = getattr(args, key)
    if not {"start", "end"} <= cfg.keys():
        parser.error("请用 --start 和 --end 或 --config 指定区间。")
    render(args.input.resolve(), args.output.absolute(), cfg, args.preview)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"处理失败：{error}") from error
