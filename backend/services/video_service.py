from ..config import FRAME_INTERVAL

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
        if fps <= 0 or count <= 0:
            return [], ["Video duration unavailable; frame sampling skipped."]
        duration = count / fps
        for seconds in range(0, min(int(duration) + 1, FRAME_INTERVAL * 120), FRAME_INTERVAL):
            cap.set(cv2.CAP_PROP_POS_MSEC, seconds * 1000)
            ok, frame = cap.read()
            if ok:
                filename = f"frame-{seconds}.jpg"
                if cv2.imwrite(str(directory / filename), frame):
                    frames.append({"seconds": seconds, "filename": filename})
        return frames, [f"Sampled {len(frames)} representative frame(s); no semantic visual model is configured. Frames do not establish ingredients or quantities."]
    finally:
        cap.release()
