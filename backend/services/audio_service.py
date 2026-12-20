import shutil
import subprocess

def audio_source(path, kind, directory, mode):
    convert_aac = mode == "aws" and path.suffix.lower() == ".aac"
    if (kind != "video" and not convert_aac) or mode == "demo":
        return path
    if not shutil.which("ffmpeg"):
        raise RuntimeError("Audio extraction or conversion requires FFmpeg. Install it or use demo mode.")
    target = directory / "audio.wav"
    try:
        result = subprocess.run(
            ["ffmpeg", "-nostdin", "-loglevel", "error", "-y", "-i", str(path),
             "-map", "0:a:0", "-vn", "-ac", "1", "-ar", "16000", str(target)],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=600,
        )
        if result.returncode or target.stat().st_size == 0:
            raise RuntimeError("No usable audio track. The video may be silent or damaged.")
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("Audio extraction timed out. Try a shorter video.") from exc
    except OSError as exc:
        raise RuntimeError("Audio extraction failed. Check FFmpeg and available disk space.") from exc
    return target
