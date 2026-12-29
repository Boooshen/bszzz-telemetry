"""Read only the timed GPMF track. No external services, no location files."""
from fractions import Fraction
import json
import struct
import subprocess

import numpy as np


def probe(path, *options):
    args = ["ffprobe", "-v", "error", *options, "-of", "json", str(path)]
    return json.loads(subprocess.check_output(args))


def inspect(path):
    streams = probe(path, "-show_streams")["streams"]
    video = next(s for s in streams if s["codec_type"] == "video")
    track = next((s for s in streams if s.get("codec_tag_string") == "gpmd"), None)
    if track is None:
        raise ValueError("没有 gpmd 遥测轨。请提供相机原始 MP4，避免剪辑软件重新导出。")
    fps = Fraction(video["avg_frame_rate"])
    if fps < 1 or abs(float(fps - Fraction(video["r_frame_rate"]))) > .002:
        raise ValueError("需要固定帧率原片。")
    if any(d.get("rotation") for d in video.get("side_data_list", [])):
        raise ValueError("请先核实原片旋转方向。模板仅处理无旋转标记的视频。")
    if video.get("color_transfer") in ("smpte2084", "arib-std-b67"):
        raise ValueError("此模板用于 SDR 原片，未包含 HDR 色彩转换。")
    return video, track["index"], fps


def records(buf):
    pos = 0
    while pos + 8 <= len(buf):
        key, kind, size, n = struct.unpack_from(">4scBH", buf, pos)
        length = size * n
        pos += 8
        if pos + length > len(buf):
            raise ValueError("GPMF 记录不完整，请检查原片。")
        yield key, (kind, size, buf[pos:pos + length])
        pos += (length + 3) & ~3


def streams(buf):
    for key, (_, _, device) in records(buf):
        if key != b"DEVC":
            continue
        for tag, (_, _, block) in records(device):
            if tag == b"STRM":
                yield dict(records(block))


def numbers(item):
    kind, _, data = item
    fmt = {b"s": ">i2", b"l": ">i4", b"S": ">u2", b"L": ">u4", b"J": ">u8",
           b"f": ">f4", b"d": ">f8", b"B": "u1", b"b": "i1"}
    return np.frombuffer(data, dtype=fmt[kind])


def stamp(record, fallback):
    if b"STMP" not in record:
        return fallback
    return numbers(record[b"STMP"]).item() / 1e6


def read(path, track, origin, start, end):
    packets = probe(path, "-select_streams", str(track), "-show_packets",
                    "-show_entries", "packet=pos,size,pts_time,duration_time")["packets"]
    keys = (b"GPS9", b"GPS5", b"ACCL")
    groups = {k: [] for k in keys}
    with path.open("rb") as src:
        for packet in packets:
            pts = float(packet["pts_time"]) - origin
            if not start - 12 <= pts <= end + 12:
                continue
            dur = float(packet.get("duration_time", 1))
            src.seek(int(packet["pos"]))
            blocks = list(streams(src.read(int(packet["size"]))))
            clock = next((stamp(b, None) for b in blocks if b"SHUT" in b), None)
            for block in blocks:
                for key in keys:
                    if key not in block or not block[key][2]:
                        continue
                    if key == b"GPS9":
                        values = np.array(list(struct.iter_unpack(">7l2H", block[key][2])))
                    else:
                        values = numbers(block[key]).reshape(-1, 5 if key == b"GPS5" else 3)
                    scale = numbers(block[b"SCAL"]) if b"SCAL" in block else np.ones(1)
                    values = values / scale
                    if key == b"GPS5":
                        fix = numbers(block[b"GPSF"])[0] if b"GPSF" in block else 0
                        values = np.column_stack((values, np.full(len(values), fix)))
                    offset = stamp(block, clock) - clock if clock is not None else 0
                    groups[key].append((pts + offset, dur, values))

    def unpack(group):
        rows = []
        for i, (ts, dur, values) in enumerate(group):
            if i + 1 < len(group):
                delta = group[i + 1][0] - ts
                if .85 * dur <= delta <= 1.15 * dur:
                    dur = delta
            time = ts + np.arange(len(values)) * dur / len(values)
            rows.append(np.column_stack((time, values)))
        if rows:
            data = np.vstack(rows)
            return data[np.argsort(data[:, 0])]
        return None

    gps = unpack(groups[b"GPS9"] or groups[b"GPS5"])
    if gps is None:
        raise ValueError("此片段没有 GPS9/GPS5 定位数据。")
    valid = ((gps[:, -1] >= 2) & (abs(gps[:, 1]) <= 90) & (abs(gps[:, 2]) <= 180)
             & (gps[:, 4] >= 0) & np.isfinite(gps).all(axis=1))
    gps = gps[valid]
    if len(gps) < 10 or gps[0, 0] > start + .2 or gps[-1, 0] < end - .25:
        raise ValueError("指定区间没有足够有效定位。请避开 GPS 尚未锁定的部分。")
    gaps = np.diff(gps[:, 0])
    if np.any((gaps > .5) & (gps[:-1, 0] < end) & (gps[1:, 0] > start)):
        raise ValueError("片段内 GPS 断点超过 0.5 秒，停止以免显示虚假载荷。")
    return gps, unpack(groups[b"ACCL"])
