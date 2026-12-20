"""Read lower-screen captions with native macOS Vision or optional Tesseract."""
import csv
import io
import re
from collections import defaultdict
import json
import os
import platform
import tempfile
import shutil
import subprocess
from pathlib import Path


def clean_tsv(raw):
    lines = defaultdict(list)
    for row in csv.DictReader(io.StringIO(raw), delimiter="\t"):
        word = (row.get("text") or "").strip()
        if word and float(row.get("conf", -1)) >= 0:
            key = (row["block_num"], row["par_num"], row["line_num"])
            lines[key].append((word, float(row["conf"])))
    accepted = []
    for words in lines.values():
        text = " ".join(word for word, _ in words)
        score = sum(value for _, value in words) / len(words)
        # Measured captions can have small glyphs and lower OCR confidence.
        measured = re.search(r"\b\d+(?:[./]\d+)?\s*(?:tsp|tbsp|cups?|grams?|ml)\b", text, re.I)
        if (len(re.findall(r"[A-Za-z]{3,}", text)) >= 2
                and (score >= 65 or (measured and score >= 40))):
            accepted.append(text)
    return " ".join(accepted)


def recognize(frames, directory):
    paths = [str(directory / frame["filename"]) for frame in frames]
    if not paths:
        return []
    results = {}
    try:
        if platform.system() == "Darwin" and shutil.which("clang") and not shutil.which("tesseract"):
            script = Path(__file__).with_suffix(".m")
            with tempfile.TemporaryDirectory(prefix="andaaz-ocr-") as temporary:
                binary = str(Path(temporary) / "recognize")
                subprocess.run(["clang", "-fobjc-arc", "-framework", "Foundation",
                                "-framework", "Vision", "-framework", "CoreGraphics", str(script), "-o", binary],
                               capture_output=True, timeout=45, check=True)
                output = subprocess.run([binary, *paths], capture_output=True,
                                        text=True, timeout=120, check=True)
            for line in output.stdout.splitlines():
                row = json.loads(line)
                results[row["path"]] = row["text"]
        elif shutil.which("tesseract"):
            import cv2
            for path in paths:
                image = cv2.imread(path)
                if image is None:
                    continue
                crop = image[int(image.shape[0]*.55):]
                # Upscale small video captions for OCR without altering stored frames.
                crop = cv2.resize(crop, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
                ok, encoded = cv2.imencode(".png", crop)
                if ok:
                    output = subprocess.run(["tesseract", "stdin", "stdout", "--psm", "11", "tsv"],
                                            input=encoded.tobytes(), capture_output=True, timeout=10,
                                            env=dict(os.environ, OMP_THREAD_LIMIT="1"))
                    results[path] = clean_tsv(output.stdout.decode(errors="replace"))
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    captions = []
    for frame, path in zip(frames, paths):
        text = results.get(path, "").strip()
        if text and (not captions or text.casefold() != captions[-1]["text"].casefold()):
            captions.append(dict(start=frame["seconds"], text=text))
    return captions
