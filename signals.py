"""V2 centered filtering. Time in seconds, speed in m/s, G in standard gravity."""
from dataclasses import dataclass
import numpy as np

G = 9.80665


@dataclass
class Signals:
    time: np.ndarray
    kmh: np.ndarray
    lateral: np.ndarray
    longitudinal: np.ndarray
    average: np.ndarray

    def sample(self, field, at):
        return np.interp(at, self.time, getattr(self, field))


def smooth(values, sigma):
    radius = round(4 * sigma * 100)
    kernel = np.exp(-.5 * (np.arange(-radius, radius + 1) / (sigma * 100)) ** 2)
    return np.convolve(np.pad(values, radius, mode="edge"), kernel / kernel.sum(), "valid")


def compute(gps, accel, start, end):
    # A 100 Hz interpolation grid is not a claim of a 100 Hz GPS receiver.
    grid = np.arange(start - 6, end + 6, .01)
    mask = (grid >= start) & (grid < end)
    segment = gps[(gps[:, 0] > start - 10) & (gps[:, 0] < end + 10)]
    lat, lon, speed = [np.interp(grid, segment[:, 0], segment[:, col]) for col in (1, 2, 4)]
    phi = np.deg2rad(lat.mean())
    h = 1 - .00669438 * np.sin(phi) ** 2
    x = np.deg2rad(lon - lon.mean()) * 6378137 * np.cos(phi) / np.sqrt(h)
    y = np.deg2rad(lat - lat.mean()) * 6378137 * (1 - .00669438) / h**1.5

    def diff(arr):
        return np.gradient(arr, .01)

    def shift(arr, ticks):
        return arr[np.clip(np.arange(len(arr)) + ticks, 0, len(arr) - 1)]

    vx, vy = diff(smooth(x, .16)), diff(smooth(y, .16))
    track_speed = np.hypot(vx, vy)
    delta = 0
    if end - start >= 3 and speed[mask].std() > .3:
        delta = min(range(-25, 26), key=lambda i: (shift(speed, i) - track_speed)[mask].std())
    v = shift(speed, delta)
    yaw = diff(np.unwrap(np.arctan2(vy, vx)))
    lat0 = -smooth(v, .10) * yaw / G
    lat0[(track_speed < 1.5) | (v < 1.5)] = 0
    lag = 0
    # Allow either camera orientation. Use the strongest reliable correlation only.
    if accel is not None and end - start >= 3 and lat0[mask].std() > .12:
        candidates = []
        for axis in accel[:, 1:].T:
            a = smooth(np.interp(grid, accel[:, 0], axis), .12)[mask] / G
            if a.std() > .05:
                for i in range(-30, 31):
                    score = abs(np.corrcoef(shift(lat0, i)[mask], a)[0, 1])
                    candidates.append((score, i))
        if candidates and max(candidates)[0] >= .75:
            lag = max(candidates)[1]

    aligned = shift(v, lag)
    lat_g = smooth(shift(lat0, lag), .075)
    lon_g = diff(smooth(aligned, .17)) / G
    # Compute magnitude before averaging so opposite turns do not cancel.
    average = smooth(np.hypot(lat_g, lon_g), .23)
    velocity = smooth(aligned, .24)
    error = np.abs(velocity - smooth(shift(track_speed, lag), .24))[mask] * 3.6
    print(f"GPS 对时 {delta*10} ms，IMU 对时 {lag*10} ms，车速核对 P95 {np.percentile(error,95):.2f} km/h")
    if np.percentile(error, 95) > 5:
        raise ValueError("GPS 速度与位置变化不一致，请检查定位后再渲染。")
    return Signals(grid, velocity * 3.6, smooth(lat_g, .12), diff(velocity) / G, average)
