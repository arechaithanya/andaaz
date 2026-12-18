import shutil
import subprocess

def audio_source(path, kind, directory, mode):
    if kind != "video" or mode == "demo":
        return path
    if not shutil.which("ffmpeg"):
        raise RuntimeError("Video audio extraction requires FFmpeg. Install it or use demo mode.")
    target = directory / "audio.wav"
    result = subprocess.run(["ffmpeg", "-nostdin", "-y", "-i", str(path), "-vn", "-ac", "1", "-ar", "16000", str(target)], capture_output=True, timeout=600)
    if result.returncode:
        raise RuntimeError("Could not extract an audio track. Check that the video contains speech.")
    return target
