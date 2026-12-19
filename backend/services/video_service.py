import math

from ..config import FRAME_INTERVAL

def sample_times(duration):
    # Cover the whole recording even when the fixed interval exceeds the budget.
    count = min(120, math.ceil(duration / FRAME_INTERVAL))
    step = max(FRAME_INTERVAL, duration / count)
    return [round(i * step, 3) for i in range(count)]


def extract_frames(path, directory):
    try:
        import cv2
    except ImportError:
        return [], ["OpenCV unavailable; no video frames were analyzed."]
    cap = cv2.VideoCapture(str(path))
    frames = []
    try:
        if not cap.isOpened():
            return [], ["Video could not be decoded; no visual observations were made."]
        fps = cap.get(cv2.CAP_PROP_FPS)
        count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if not all(math.isfinite(x) and x > 0 for x in (fps, count, count / fps)):
            return [], ["Video duration unavailable. Frame sampling skipped."]
        if cap.get(cv2.CAP_PROP_FRAME_WIDTH) * cap.get(cv2.CAP_PROP_FRAME_HEIGHT) > 33554432:
            return [], ["Video exceeds 32 megapixels per frame. Try a lower resolution."]
        times = sample_times(count / fps)
        for seconds in times:
            try:
                if seconds and not cap.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000):
                    continue
                ok, frame = cap.read()
                if not ok:
                    continue
                actual = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000
                if not math.isfinite(actual) or actual < 0 or (seconds and actual == 0):
                    actual = seconds
                filename = f"frame-{seconds}.jpg"
                if cv2.imwrite(str(directory / filename), frame):
                    frames.append({"seconds": round(actual, 3), "filename": filename})
            except (cv2.error, OSError):
                continue
        return frames, [
            f"Sampled {len(frames)} of {len(times)} video frames. Visual interpretation is unavailable."
        ]
    finally:
        cap.release()
