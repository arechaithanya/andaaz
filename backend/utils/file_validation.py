from pathlib import Path

AUDIO = {".wav", ".mp3", ".m4a", ".aac", ".ogg", ".flac", ".webm"}
VIDEO = {".mp4", ".mov", ".avi", ".mkv", ".webm"}

def validate(name, mime, header):
    ext = Path(name).suffix.lower()
    if ext not in AUDIO | VIDEO:
        raise ValueError("Unsupported file extension. Select a supported audio or video recording.")
    if mime and not (mime.startswith(("audio/", "video/")) or mime in ("application/octet-stream", "application/ogg")):
        raise ValueError("Unsupported media type.")
    if not header:
        raise ValueError("Recording is empty. Choose a non-empty audio or video file.")
    if (ext in AUDIO - VIDEO and mime.startswith("video/")) or (ext in VIDEO - AUDIO and mime.startswith("audio/")):
        raise ValueError("Audio or video type does not match the file extension.")
    valid = {
        ".wav": header[:4] == b"RIFF" and header[8:12] == b"WAVE",
        ".avi": header[:4] == b"RIFF" and header[8:12] == b"AVI ",
        ".mp3": len(header) >= 4 and (header.startswith(b"ID3") or (header[0] == 255 and header[1] & 224 == 224)),
        ".aac": len(header) >= 7 and header[0] == 255 and header[1] & 246 == 240,
        ".flac": header.startswith(b"fLaC"),
        ".ogg": header.startswith(b"OggS"),
        ".m4a": header[4:8]==b"ftyp",
        ".mp4": header[4:8]==b"ftyp",
        ".mov": header[4:8] in (b"ftyp", b"moov", b"mdat", b"wide"),
        ".mkv": header.startswith(b"\x1a\x45\xdf\xa3"),
        ".webm": header.startswith(b"\x1a\x45\xdf\xa3"),
    }
    if not valid.get(ext):
        raise ValueError("File header does not match its media extension.")
    return ext, "video" if ext in VIDEO and (ext != ".webm" or not mime.startswith("audio/")) else "audio"
