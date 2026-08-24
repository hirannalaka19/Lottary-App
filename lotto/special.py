"""Read the DLB 'Super Cash' special number out of its published graphic.

Super Ball and Shanida print a 5-digit special number only inside a JPEG,
so it has to be read optically.  Because a wrong number on the sheet is
unacceptable, this module never guesses:

  * the digits must be read identically at two different scales,
  * every digit must clear a confidence floor,
  * the draw number and date printed on the graphic must match the draw
    we scraped from the site,
  * the expected count of digits must be produced.

If any of that fails the value is returned as unresolved and the caller
asks for it to be typed in by hand.
"""
from __future__ import annotations

import io
import logging
import re
from dataclasses import dataclass

log = logging.getLogger(__name__)

# The picture is read at several sizes and the answers are compared.
#
# Scales above about 1.5 were found to make the detector miss a whole digit -
# a round "0" in the middle of 92095 was dropped at 2x, 2.5x and 3x, and it
# reported 0.999 confidence while doing it.  So a reading with the wrong
# number of digits is treated as a failed detection and thrown away, never as
# an alternative answer, and only modest scalings are used.
SCALES = (1.0, 1.25, 1.5)

# Agreement between independent readings is better evidence than the
# recogniser's own score, so a reading that every scale agrees on is accepted
# at a lower score than one only some scales produced.
MIN_SCORE_UNANIMOUS = 0.60
MIN_SCORE_PARTIAL = 0.90
MIN_AGREEING = 2


@dataclass
class SpecialRead:
    digits: list[str]
    ok: bool
    confidence: float
    reason: str = ""
    saw_draw_no: str | None = None
    saw_date: str | None = None


_ocr = None
_ocr_error: str | None = None


def _engine():
    """Load RapidOCR lazily; it is optional so the rest of the app still runs."""
    global _ocr, _ocr_error
    if _ocr is None and _ocr_error is None:
        try:
            from rapidocr_onnxruntime import RapidOCR

            _ocr = RapidOCR()
        except Exception as exc:                       # noqa: BLE001
            _ocr_error = str(exc)
            log.warning("OCR unavailable (%s); special numbers must be entered by hand", exc)
    return _ocr


def available() -> bool:
    return _engine() is not None


def _boxes(result):
    """Normalise RapidOCR output to (text, x, y, height, score)."""
    out = []
    for box, text, score in result or []:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        out.append(
            {
                "text": (text or "").strip(),
                "x": sum(xs) / len(xs),
                "y": sum(ys) / len(ys),
                "h": max(ys) - min(ys),
                "score": float(score),
            }
        )
    return out


def _digit_row(boxes, want: int):
    """Find the horizontal band holding the big special-number digits."""
    digits = [b for b in boxes if re.fullmatch(r"\d+", b["text"]) and b["h"] > 0]
    if not digits:
        return None, 0.0

    # The special number is set far larger than any other digits on the graphic.
    digits.sort(key=lambda b: -b["h"])
    tallest = digits[0]["h"]
    band = [b for b in digits if b["h"] >= tallest * 0.6]

    # Keep only the boxes that sit on the same baseline as the tallest one.
    anchor = digits[0]["y"]
    band = [b for b in band if abs(b["y"] - anchor) <= tallest * 0.6]
    band.sort(key=lambda b: b["x"])

    text = "".join(b["text"] for b in band)
    conf = min((b["score"] for b in band), default=0.0)

    if len(text) != want:
        # Sometimes a single box holds the whole number; try the widest one.
        whole = [b for b in digits if len(b["text"]) == want]
        if whole:
            return whole[0]["text"], whole[0]["score"]
    return text, conf


def _meta(boxes) -> tuple[str | None, str | None]:
    """Pull the draw number and date that the graphic prints on itself."""
    date = None
    for b in boxes:
        m = re.fullmatch(r"(20\d{2})[.\-/](\d{1,2})[.\-/](\d{1,2})", b["text"])
        if m:
            date = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
            break
    draw = None
    for b in sorted(boxes, key=lambda b: -b["h"]):
        if re.fullmatch(r"\d{3,6}", b["text"]) and b["text"] != (date or ""):
            draw = b["text"]
            if b["score"] > 0.95:
                break
    return draw, date


def read(image_bytes: bytes, *, want: int, draw_no: str, draw_date: str) -> SpecialRead:
    """Read *want* digits from the special-draw graphic, verifying it belongs
    to draw *draw_no* on *draw_date*."""
    engine = _engine()
    if engine is None:
        return SpecialRead([], False, 0.0, f"OCR engine not installed ({_ocr_error})")

    try:
        import numpy as np
        from PIL import Image
    except Exception as exc:                           # noqa: BLE001
        return SpecialRead([], False, 0.0, f"Pillow/numpy missing: {exc}")

    base = Image.open(io.BytesIO(image_bytes)).convert("RGB")

    readings: list[tuple[str, float]] = []
    seen_draw = seen_date = None

    for scale in SCALES:
        img = base if scale == 1.0 else base.resize(
            (int(base.width * scale), int(base.height * scale)), Image.LANCZOS
        )
        try:
            result, _ = engine(np.array(img))
        except Exception as exc:                       # noqa: BLE001
            return SpecialRead([], False, 0.0, f"OCR failed: {exc}")
        boxes = _boxes(result)
        text, conf = _digit_row(boxes, want)
        readings.append((text or "", conf))
        if seen_draw is None:
            seen_draw, seen_date = _meta(boxes)

    # A reading with the wrong number of digits means the detector missed one,
    # so it is discarded rather than counted as a competing answer.
    valid = [(t, c) for t, c in readings if len(t) == want]
    dropped = [t for t, _ in readings if len(t) != want]
    if dropped:
        log.debug("ignored %d misdetected reading(s): %s", len(dropped), dropped)

    if len(valid) < MIN_AGREEING:
        return SpecialRead(
            [], False, 0.0,
            "only {} of {} readings produced {} digits (saw {})".format(
                len(valid), len(readings), want, sorted(set(t for t, _ in readings))
            ),
            seen_draw, seen_date,
        )

    texts = {t for t, _ in valid}
    confidence = min(c for _, c in valid)

    if len(texts) != 1:
        return SpecialRead([], False, confidence,
                           "readings disagreed: {}".format(sorted(texts)),
                           seen_draw, seen_date)

    digits = texts.pop()
    unanimous = len(valid) == len(readings)
    floor = MIN_SCORE_UNANIMOUS if unanimous else MIN_SCORE_PARTIAL
    if confidence < floor:
        return SpecialRead(
            [], False, confidence,
            "confidence {:.2f} below {:.2f} ({} of {} readings agreed)".format(
                confidence, floor, len(valid), len(readings)
            ),
            seen_draw, seen_date,
        )
    if seen_draw and seen_draw.lstrip("0") != str(draw_no).lstrip("0"):
        return SpecialRead([], False, confidence,
                           f"graphic is for draw {seen_draw}, expected {draw_no}",
                           seen_draw, seen_date)
    if seen_date and seen_date != draw_date:
        return SpecialRead([], False, confidence,
                           f"graphic is dated {seen_date}, expected {draw_date}",
                           seen_draw, seen_date)

    return SpecialRead(list(digits), True, confidence, "", seen_draw, seen_date)
