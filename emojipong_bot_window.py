import ctypes
import time
from collections import deque

import cv2
import numpy as np

WINDOW_NAME = "emojipong"
AUTO_REPLAY = True
REPLAY_Y_RATIO = 0.91
EDGE_MARGIN = 0.08

WIDTH = 360
TOP_RATIO = 0.155
BALL_DIAMETER = 0.097 * WIDTH
THRESHOLD = 45
HISTORY_SEC = 0.22


def downscale(frame):
    h, w = frame.shape[:2]
    return cv2.resize(frame, (WIDTH, round(WIDTH * h / w)), interpolation=cv2.INTER_AREA)


def find_paddle(img):
    h = img.shape[0]
    y0, y1 = int(h * 0.87), int(h * 0.975)
    black = (img[y0:y1].max(axis=2) < 50).astype(np.uint8)
    n, _, s, _ = cv2.connectedComponentsWithStats(black)
    for i in range(1, n):
        x, y, w, height = (int(v) for v in s[i][:4])
        if 0.15 * WIDTH < w < 0.45 * WIDTH and 0.025 * h < height < 0.07 * h:
            return x + w / 2, y0 + y, w, height
    return None


def find_ball(img, bottom_y, diameter, near=None):
    top = int(img.shape[0] * TOP_RATIO)
    area = img[top:int(bottom_y)]
    rows = np.median(area[:, ::6], axis=1).astype(np.uint8)
    background = np.ascontiguousarray(np.repeat(rows[:, None, :], area.shape[1], axis=1))
    yy, xx = np.nonzero(cv2.absdiff(area, background).sum(axis=2, dtype=np.int32) > THRESHOLD)
    ratio = area[yy, xx] / np.maximum(background[yy, xx], 1.0)
    shadow = (np.ptp(ratio, axis=1) < 0.08) & (ratio.min(axis=1) > 0.65) & (ratio.max(axis=1) < 1.04)
    mask = np.zeros(area.shape[:2], np.uint8)
    mask[yy[~shadow], xx[~shadow]] = 1
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((5, 5), np.uint8))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN,
                            cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9)))
    n, _, s, _ = cv2.connectedComponentsWithStats(mask)
    candidates = []
    for i in range(1, n):
        x, y, w, h, a = (int(v) for v in s[i])
        if not (0.65 * diameter < w < 1.5 * diameter and 0.65 * diameter < h < 1.5 * diameter):
            continue
        if a < 0.3 * diameter * diameter or y <= 0:
            continue
        candidates.append((x + w / 2, top + y + h / 2, max(w, h), a))
    if not candidates:
        return None
    if near is None:
        b = max(candidates, key=lambda c: c[3])
    else:
        b = min(candidates, key=lambda c: (c[0] - near[0]) ** 2 + (c[1] - near[1]) ** 2)
    return b[0], b[1], b[2]


def is_game_over(img):
    h, w = img.shape[:2]
    region = img[int(h * 0.885):int(h * 0.93), int(w * 0.10):int(w * 0.90)]
    return float((region.min(axis=2) > 235).mean()) > 0.8


def fold(x, left, right):
    a = right - left
    x = (x - left) % (2 * a)
    return left + (2 * a - x if x > a else x)


def nearest_mirror(x, p, left, right):
    d = 2 * (right - left)
    a = x + d * round((p - x) / d)
    b = 2 * left - x + d * round((p - (2 * left - x)) / d)
    return a if abs(a - p) <= abs(b - p) else b


class Axis:

    def __init__(self):
        self.samples = deque()

    def fit(self, t):
        if len(self.samples) < 2:
            return self.samples[-1][1], 0.0
        ts, z = np.array(self.samples).T
        dt = ts - ts.mean()
        v = float((dt * z).sum() / max((dt * dt).sum(), 1e-9))
        return float(z.mean() + v * (t - ts.mean())), v

    def add(self, t, x, walls=None):
        if self.samples and t - self.samples[-1][0] > 0.25:
            self.samples.clear()
        z = x
        if self.samples:
            p, v = self.fit(t)
            last_z = self.samples[-1][1]
            if walls:
                z = nearest_mirror(x, p, *walls)
            if len(self.samples) >= 3 and (((z - last_z) * v < 0 and abs(z - last_z) > 3)
                                              or abs(z - p) > 12 + 0.025 * abs(v)):
                self.samples.clear()
                z = x
        self.samples.append((t, z))
        while len(self.samples) > 3 and t - self.samples[0][0] > HISTORY_SEC:
            self.samples.popleft()

    def has_velocity(self):
        return len(self.samples) >= 3 and self.samples[-1][0] - self.samples[0][0] >= 0.03


class Brain:

    def __init__(self, screen_height):
        self.H = screen_height
        self.x, self.y = Axis(), Axis()
        self.last = None
        self.diameters = deque([BALL_DIAMETER], maxlen=31)
        self.predictions = deque(maxlen=3)
        self.landing = self.early = self.dip = self.report = None
        self.vx = self.vy = 0.0

    @property
    def diameter(self):
        return float(np.median(self.diameters))

    def update(self, t, ball, paddle_top, paddle_w):
        x, y, diameter = ball
        s = self.last
        if s and t - s[0] < 0.045 and abs(x - s[1]) < 0.6 and abs(y - s[2]) < 0.6:
            return None
        self.last = (t, x, y)
        self.diameters.append(diameter)
        r = self.diameter / 2
        self.x.add(t, x, (r, WIDTH - r))
        self.y.add(t, y)
        self.landing = None
        target = x if y > 0.6 * self.H else None
        if not self.y.has_velocity():
            self.predictions.clear()
        else:
            yy, self.vy = self.y.fit(t)
            xx, self.vx = self.x.fit(t)
            if self.vy < -40:
                self._make_report(paddle_top)
                self.predictions.clear()
                return None
            if self.vy > 40 and self.x.has_velocity():
                duration = max(paddle_top - r - yy, 0) / self.vy
                self.predictions.append(fold(xx + self.vx * duration, r, WIDTH - r))
                self.landing = target = float(np.median(self.predictions))
                if self.early is None and y < 0.55 * self.H:
                    self.early = self.landing
            if self.vy > 40 and (self.dip is None or y > self.dip[0]):
                self.dip = (y, x)
        if target is None:
            return None
        return min(max(target, paddle_w / 2), WIDTH - paddle_w / 2)

    def _make_report(self, paddle_top):
        if self.dip and self.early is not None and self.dip[0] > paddle_top - 1.6 * self.diameter:
            self.report = abs(self.dip[1] - self.early)
        self.dip = self.early = None


def estimate_latency(ts, commands, observed):
    ts, commands, observed = (np.asarray(a, float) for a in (ts, commands, observed))
    valid = ~np.isnan(observed)
    if valid.sum() < 60 or np.std(commands) < 10:
        return None
    results = []
    for tau in np.arange(0.0, 0.41, 0.01):
        diff = (observed - np.interp(ts - tau, ts, commands))[valid]
        offset = float(np.median(diff))
        results.append((float(np.mean(np.minimum(np.abs(diff - offset), 30))), float(tau), offset))
    error, tau, offset = min(results)
    return tau, offset, error


class Windows:
    def __init__(self):
        import ctypes.wintypes as wt
        self.wt = wt
        u = self.u = ctypes.windll.user32
        u.SetProcessDPIAware()
        u.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
        u.FindWindowW.restype = wt.HWND
        u.GetForegroundWindow.restype = wt.HWND
        u.GetClientRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
        u.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
        u.SetForegroundWindow.argtypes = [wt.HWND]
        self.screen_x, self.screen_y, self.screen_w, self.screen_h = (u.GetSystemMetrics(i) for i in (76, 77, 78, 79))
        self.hwnd = u.FindWindowW(None, WINDOW_NAME)

    def area(self):
        rect = self.wt.RECT()
        self.u.GetClientRect(self.hwnd, ctypes.byref(rect))
        point = self.wt.POINT(0, 0)
        self.u.ClientToScreen(self.hwnd, ctypes.byref(point))
        return point.x, point.y, rect.right - rect.left, rect.bottom - rect.top

    def move(self, x, y):
        ax = round((x - self.screen_x) * 65535 / (self.screen_w - 1))
        ay = round((y - self.screen_y) * 65535 / (self.screen_h - 1))
        self.u.mouse_event(0x0001 | 0x8000 | 0x4000, ax, ay, 0, 0)

    def press(self):
        self.u.mouse_event(0x0002, 0, 0, 0, 0)

    def release(self):
        self.u.mouse_event(0x0004, 0, 0, 0, 0)

    def click(self, x, y):
        self.move(x, y)
        time.sleep(0.05)
        self.press()
        time.sleep(0.08)
        self.release()

    def esc(self):
        return bool(self.u.GetAsyncKeyState(0x1B) & 0x8000)

    def is_focused(self):
        return self.u.GetForegroundWindow() == self.hwnd


def capture(sct, area):
    left, top, w, y = area
    img = sct.grab({"left": left, "top": top, "width": w, "height": y})
    return np.ascontiguousarray(np.array(img)[:, :, :3])


def play(win, sct):
    print("Bot starts in 4 seconds: click the scrcpy TITLE BAR once. ESC = stop.")
    time.sleep(4)
    win.u.SetForegroundWindow(win.hwnd)
    time.sleep(0.5)

    left, top, w, y = win.area()
    if AUTO_REPLAY and win.is_focused():
        win.click(left + w // 2, top + int(y * REPLAY_Y_RATIO))
        time.sleep(0.6)

    brain = None
    pressed = paused = False
    target = finger = WIDTH / 2
    offset = 0.0
    paddle_top = paddle_w = paddle_h = None
    history = deque()
    last_replay = last_measure = last_status = t0 = time.perf_counter()
    over_count = frame_count = ball_count = hits = 0
    latency_text = "measuring"
    log = open("log.csv", "w")
    log.write("t,ball_x,ball_y,vx,vy,landing,finger,paddle_x\n")

    try:
        while not win.esc():
            if not win.is_focused():
                if pressed:
                    win.release()
                    pressed = False
                if not paused:
                    print("Paused: click the scrcpy TITLE BAR to continue.")
                    paused = True
                brain = None
                time.sleep(0.1)
                continue
            paused = False

            left, top, w, y = area = win.area()
            if w <= 0 or y <= 0:
                time.sleep(0.1)
                continue
            img = downscale(capture(sct, area))
            now = time.perf_counter()
            H = img.shape[0]
            scale = w / WIDTH
            frame_count += 1

            def to_screen(px, py):
                return left + round(px * scale), top + round(py * scale)

            if AUTO_REPLAY and now - last_replay > 2.0 and is_game_over(img):
                over_count += 1
            else:
                over_count = 0
            if over_count >= 3:
                if pressed:
                    win.release()
                    pressed = False
                print(f"Game over ({hits} hits counted), restarting...")
                time.sleep(1.0)
                win.click(left + w // 2, top + int(y * REPLAY_Y_RATIO))
                time.sleep(0.6)
                last_replay = time.perf_counter()
                brain = None
                over_count = hits = 0
                continue

            if brain is None:
                brain = Brain(H)
                history.clear()
                target = finger = WIDTH / 2
                offset = 0.0

            paddle = find_paddle(img)
            if paddle:
                paddle_top, paddle_w, paddle_h = paddle[1:]
            elif paddle_top is None:
                paddle_top, paddle_w, paddle_h = 0.91 * H, 0.278 * WIDTH, 0.05 * H
            finger_y = paddle_top + paddle_h / 2

            if not pressed:
                finger = WIDTH / 2
                win.move(*to_screen(finger, finger_y))
                time.sleep(0.03)
                win.press()
                pressed = True
                continue

            near = None
            if brain.last and now - brain.last[0] < 0.15:
                near = brain.last[1:]
            ball = find_ball(img, paddle_top, brain.diameter, near)
            if ball:
                ball_count += 1
                new_target = brain.update(now, ball, paddle_top, paddle_w)
                if new_target is not None:
                    target = new_target

            desired = min(max(target - offset, EDGE_MARGIN * WIDTH), (1 - EDGE_MARGIN) * WIDTH)
            if abs(desired - finger) >= 2:
                finger = desired
                win.move(*to_screen(finger, finger_y))

            if brain.report is not None:
                hits += 1
                print(f"Hit {hits}: first prediction error {100 * brain.report / WIDTH:.0f}% "
                      f"(paddle catches up to {50 * paddle_w / WIDTH:.0f}% error)")
                brain.report = None

            rx = np.nan
            if paddle and paddle_w / 2 + 4 < paddle[0] < WIDTH - paddle_w / 2 - 4:
                rx = paddle[0]
            history.append((now, finger, rx))
            while now - history[0][0] > 4.0:
                history.popleft()
            if now - last_measure > 1.5:
                last_measure = now
                measurement = estimate_latency(*zip(*history))
                if measurement:
                    tau, s, error = measurement
                    if error < 8 and abs(s) < 0.3 * WIDTH:
                        offset = s if abs(s) > 6 else 0.0
                        latency_text = f"{tau * 1000:.0f} ms"

            log.write(f"{now - t0:.3f},"
                      + (f"{ball[0]:.0f},{ball[1]:.0f}," if ball else ",,")
                      + f"{brain.vx:.0f},{brain.vy:.0f},"
                      + (f"{brain.landing:.0f}," if brain.landing is not None else ",")
                      + f"{finger:.0f},{paddle[0] if paddle else ''}\n")

            if now - last_status >= 3.0:
                print(f"[status] {frame_count / (now - last_status):.0f} fps | ball "
                      f"{100 * ball_count // max(frame_count, 1)}% | latency {latency_text}")
                last_status = now
                frame_count = ball_count = 0
            time.sleep(0.001)
    finally:
        if pressed:
            win.release()
        log.close()
        print("Bot stopped. Log: log.csv")


def main():
    import mss

    win = Windows()
    if not win.hwnd:
        print(f"No window named '{WINDOW_NAME}'. Open scrcpy with --window-title={WINDOW_NAME}.")
        return
    try:
        ctypes.windll.winmm.timeBeginPeriod(1)
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k.SetPriorityClass(k.GetCurrentProcess(), 0x00000080)
    except Exception:
        pass
    with (getattr(mss, "MSS", None) or mss.mss)() as sct:
        play(win, sct)


if __name__ == "__main__":
    main()
