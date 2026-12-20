import math

from ..config import FRAME_INTERVAL

def sample_times(duration, targets=()):
    # Cover the whole recording even when the fixed interval exceeds the budget.
    count = min(120, math.ceil(duration / FRAME_INTERVAL))
    if targets and duration <= 60:
        # Uniform half-second coverage catches short captions; add speech targets
        # as space permits without sacrificing the end of the recording.
        dense = {i / 2 for i in range(math.ceil(duration * 2))}
        for t in targets:
            if len(dense) < 120 and 0 <= t < duration:
                dense.add(round(t, 3))
        return sorted(dense)
    focus = {round(t, 3) for t in targets if 0 <= t < duration}
    focus = set(sorted(focus)[:60])
    count = min(count, 120 - len(focus))
    step = max(FRAME_INTERVAL, duration / count)
    return sorted(focus.union(round(i * step, 3) for i in range(count)))


def _webm_frames(path, directory, cv2, targets):
    # OpenCV random seeks on WebM can restart decoding from the beginning
    # and report inaccurate timestamps. Decode once using presentation times.
    import av
    frames = []
    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        if not container.duration or container.duration <= 0:
            return None
        codec = stream.codec_context
        if codec.width * codec.height > 33554432:
            return [], ["Video exceeds 32 megapixels per frame. Try a lower resolution."]
        times = sample_times(container.duration / av.time_base, targets)
        codec.thread_type = "AUTO"
        codec.thread_count = 4
        index = 0
        for picture in container.decode(stream):
            actual = picture.time
            if actual is None or actual < times[index]:
                continue
            if picture.width * picture.height > 33554432:
                break
            filename = f"frame-{times[index]}.jpg"
            if cv2.imwrite(str(directory / filename), picture.to_ndarray(format="bgr24")):
                frames.append({"seconds": round(actual, 3), "filename": filename})
            while index < len(times) and times[index] <= actual:
                index += 1
            if index == len(times):
                break
    return frames, [
        f"Sampled {len(frames)} of {len(times)} video frames."
    ]


def extract_frames(path, directory, targets=()):
    try:
        import cv2
    except ImportError:
        return [], ["OpenCV unavailable; no video frames were analyzed."]
    if str(path).lower().endswith(".webm"):
        try:
            result = _webm_frames(path, directory, cv2, targets)
            if result is not None:
                return result
        except ImportError:
            pass  # OpenCV-only installations retain the original path.
        except (OSError, ValueError, IndexError, cv2.error):
            return [], ["WebM decoding failed. Check the recording and disk space."]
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
        times = sample_times(count / fps, targets)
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
            f"Sampled {len(frames)} of {len(times)} video frames."
        ]
    finally:
        cap.release()
