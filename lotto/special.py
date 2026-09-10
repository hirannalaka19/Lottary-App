"""Read the DLB 'Super Cash' special number out of its published graphic.

Super Ball and Shanida print a 5-digit special number only inside a JPEG,
so it has to be read optically.  Because a wrong number on the sheet is
unacceptable, this module never guesses:

  * the digits must be read identically by at least two independent passes
    over the picture, and any pass that reads something different is fatal,
  * every digit must clear a confidence floor, and that floor is higher when
    fewer passes agreed,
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

# The picture is read several times over and the answers are compared.
#
# Scales above about 1.25 were found to make the detector miss a round "0",
# or clip it so hard that the recogniser is no longer sure of it.  The middle
# "0" of 92095 was dropped at 1.75x and above; the trailing "0" of 94150 was
# dropped at 1.5x; the "0" of 53016 was read at 1.5x but scored 0.5998, while
# every other size had it at 0.84 or better.  So a reading with the wrong
# number of digits is treated as a failed detection and thrown away, never as
# an alternative answer, and only modest scalings are used.
SCALES = (0.75, 1.0, 1.25)

# One further pass reads the picture in grey.  That is not simply another
# size: it changes what the detector has to work with, so it tends to fail in
# different places from the colour passes, which is exactly what makes it
# worth the extra second.  It scored best or second best on every weak "0".
READ_IN_GREY = True

# And one pass reads just the white box the digits sit in, cut out and set on
# a white margin.  The detector's trouble with a round "0" is geometric: it
# grows each box out from a shrunken core, a ring has twice the outline of a
# solid digit for the same ink, so its box is grown the least and clips the
# top and bottom of the glyph.  Given the box on its own with room around it
# the same detector draws a full box round the "0", and the three weak zeros
# above then score 0.97 instead of 0.60-0.79.  The margin matters: a tight
# crop mis-reads a "1" as a "7", so it is kept generous and this stays one
# pass among several, never a majority on its own.
CROP_MARGIN = 40

# Every graphic collected so far has been read by all of these passes and
# checked against the number printed on it by eye, and none of them has
# returned a wrong number on a clean picture: when a pass fails it drops a
# digit, and the digit count catches that.  Deliberately damaged copies -
# blurred, recompressed, part covered - did make single passes read a wrong
# number, and every time it was the disagreement with the other passes that
# refused it, not the score.  Agreement is the guard; the score is a backstop.

# Agreement between independent passes is better evidence than the
# recogniser's own score, so a number several passes arrived at separately is
# accepted at a lower score than one only two of them found.
#
# What counts here is how many passes AGREED - not how many were run.  A pass
# that dropped a digit produced no answer at all; it is discarded above, so it
# must not be held against the passes that did read the number.  Counting it
# is what refused a perfectly good 94150 on 2026-08-31: two passes read it
# identically, a third dropped the trailing "0", and that alone lifted the bar
# from 0.60 to 0.90 on account of a reading that was never in the running.
MIN_SCORE_CORROBORATED = 0.60      # three or more passes agreed
MIN_SCORE_THIN = 0.90              # only two did
MIN_AGREEING = 2
CORROBORATED = 3

# With four or more passes in agreement the single weakest pass is set aside
# and every remaining pass must clear the floor.  One pass scoring a glyph
# low while the others read the same digit comfortably is noise in the
# recogniser, not doubt about the digit: on 2026-09-10 one pass scored the
# "0" of 53016 at 0.5998 while four others had it at 0.84-0.95, and that same
# pass scores that glyph anywhere from 0.60 to 0.88 for a 2% change of
# scale.  Only one pass is ever set aside - two weak passes mean the digit
# really is hard to read, and then the strict minimum stands - and with just
# two or three agreeing nothing is set aside at all.
SET_ASIDE_FROM = 4


@dataclass
class SpecialRead:
    digits: list[str]
    ok: bool
    confidence: float                  # the score the decision was made on
    reason: str = ""
    saw_draw_no: str | None = None
    saw_date: str | None = None
    mismatch: bool = False             # the graphic belongs to another draw or day
    weakest: float = 0.0               # the lowest score any agreeing pass gave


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
    """Find the horizontal band holding the big special-number digits.

    Returns (text, confidence, the boxes the text was built from).  The caller
    needs those boxes so that the same digits are not then mistaken for the
    draw number printed elsewhere on the picture.

    Only the plain digits 0-9 count.  Python's \\d also matches the full-width
    digits the recogniser occasionally emits for this typeface, and one of
    those would pass the digit count and be printed looking wrong.
    """
    digits = [b for b in boxes if re.fullmatch(r"[0-9]+", b["text"]) and b["h"] > 0]
    if not digits:
        return None, 0.0, []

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
        # Sometimes a single box holds the whole number.  It must be one of
        # the tall boxes, though: on a damaged picture the "Rs. 50,000/-"
        # prize line was once returned as "50000", and because that text is
        # the same on every graphic, several passes fell back to it at once
        # and agreed on it.  A short box is never the special number.
        whole = [b for b in digits if len(b["text"]) == want and b["h"] >= tallest * 0.6]
        if whole:
            return whole[0]["text"], whole[0]["score"], [whole[0]]
    return text, conf, band


def _meta(boxes, ignore=()) -> tuple[str | None, str | None]:
    """Pull the draw number and date that the graphic prints on itself.

    The special number's own boxes are passed in as *ignore* and skipped.  It
    is the tallest thing on the picture, so on the occasions the recogniser
    hands back all five digits as a single box it looks exactly like a draw
    number - and reading it as one would have us compare the special number
    against the draw number and refuse a perfectly good graphic.

    These patterns deliberately keep \\d: a draw number read with a full-width
    digit must still be compared and refused, not quietly skipped.
    """
    skip = {id(b) for b in ignore}
    rest = [b for b in boxes if id(b) not in skip]

    date = None
    for b in rest:
        m = re.fullmatch(r"(20\d{2})[.\-/](\d{1,2})[.\-/](\d{1,2})", b["text"])
        if m:
            date = f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
            break
    draw = None
    for b in sorted(rest, key=lambda b: -b["h"]):
        if re.fullmatch(r"\d{3,6}", b["text"]) and b["text"] != (date or ""):
            draw = b["text"]
            if b["score"] > 0.95:
                break
    return draw, date


def _digit_box(base):
    """Find the white rounded box that holds the special number.

    It is the widest near-white block in the lower right of the graphic, cut
    into five equal cells by four faint pink rules.  Anything that does not
    look exactly like that is not the box, and the crop pass is skipped -
    the other passes then decide on their own, as they did before.
    """
    import numpy as np

    a = np.asarray(base).astype(np.int16)
    w, h = base.size
    white = a.min(axis=2) >= 225
    white[: int(h * 0.45), :] = False
    white[:, : int(w * 0.35)] = False
    rows = np.where(white.sum(axis=1) >= w * 0.25)[0]
    if len(rows) == 0:
        return None
    y0, y1 = rows.min(), rows.max() + 1
    cols = np.where(white[y0:y1].sum(axis=0) >= (y1 - y0) * 0.2)[0]
    if len(cols) == 0:
        return None
    x0, x1 = cols.min(), cols.max() + 1
    bw, bh = x1 - x0, y1 - y0
    if not (0.40 * w <= bw <= 0.60 * w and 0.12 * h <= bh <= 0.28 * h):
        return None
    # The rules are two pixels wide and only faintly pink after JPEG - red
    # beats green by a little - down most of the height of the box.
    band = a[y0:y1, x0:x1]
    pink = (band[..., 0] - band[..., 1] > 10).sum(axis=0) >= bh * 0.5
    xs = [x for x in np.where(pink)[0] if 4 <= x < bw - 4]
    rules: list[list[int]] = []
    for x in xs:
        if rules and x - rules[-1][-1] <= 2:
            rules[-1].append(x)
        else:
            rules.append([x])
    if len(rules) != 4:
        return None
    gaps = np.diff([0] + [int(np.mean(r)) for r in rules] + [bw])
    if gaps.max() - gaps.min() > 0.03 * bw:
        return None
    return int(x0), int(y0), int(x1), int(y1)


def _confidence(scores) -> tuple[float, float]:
    """(confidence, floor) for one agreed number, from each agreeing pass's
    weakest digit score.  Only ever called once every pass has been found to
    read the same digits."""
    for s in scores:
        if not (0.0 <= s <= 1.0):          # a NaN fails both comparisons
            return 0.0, 1.0
    ranked = sorted(scores)
    if len(ranked) >= SET_ASIDE_FROM:
        ranked = ranked[1:]
    floor = MIN_SCORE_CORROBORATED if len(scores) >= CORROBORATED else MIN_SCORE_THIN
    return ranked[0], floor


def _distinct(a: float, b: float) -> tuple[str, str]:
    """Show two numbers with enough decimals that they never read as equal.

    "confidence 0.60 below 0.60" was once printed for 0.5998 against 0.60.
    """
    for places in (2, 3, 4, 6, 9):
        sa, sb = "{:.{p}f}".format(a, p=places), "{:.{p}f}".format(b, p=places)
        if sa != sb:
            return sa, sb
    return repr(a), repr(b)


def read(image_bytes: bytes, *, want: int, draw_no: str, draw_date: str) -> SpecialRead:
    """Read *want* digits from the special-draw graphic, verifying it belongs
    to draw *draw_no* on *draw_date*."""
    engine = _engine()
    if engine is None:
        return SpecialRead([], False, 0.0, f"OCR engine not installed ({_ocr_error})")

    try:
        import numpy as np
        from PIL import Image, ImageOps
    except Exception as exc:                           # noqa: BLE001
        return SpecialRead([], False, 0.0, f"Pillow/numpy missing: {exc}")

    base = Image.open(io.BytesIO(image_bytes)).convert("RGB")

    views = []
    for scale in SCALES:
        views.append(
            base if scale == 1.0 else base.resize(
                (int(base.width * scale), int(base.height * scale)), Image.LANCZOS
            )
        )
    if READ_IN_GREY:
        views.append(ImageOps.grayscale(base).convert("RGB"))
    # The crop goes last: the draw number and date are taken from the first
    # pass, and they are not on the crop.
    box = _digit_box(base)
    if box is not None:
        views.append(ImageOps.expand(base.crop(box), CROP_MARGIN, (255, 255, 255)))
    else:
        log.info("the digit box was not found on the graphic; the crop pass is skipped")

    readings: list[tuple[str, float]] = []
    seen_draw = seen_date = None

    for img in views:
        try:
            result, _ = engine(np.array(img))
        except Exception as exc:                       # noqa: BLE001
            return SpecialRead([], False, 0.0, f"OCR failed: {exc}")
        boxes = _boxes(result)
        text, conf, band = _digit_row(boxes, want)
        readings.append((text or "", conf))
        if seen_draw is None:
            seen_draw, seen_date = _meta(boxes, ignore=band)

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
    weakest = min(c for _, c in valid)

    if len(texts) != 1:
        return SpecialRead([], False, weakest,
                           "readings disagreed: {}".format(sorted(texts)),
                           seen_draw, seen_date, weakest=weakest)

    digits = texts.pop()

    # How much agreement there is decides the bar, and only the passes that
    # actually produced an answer are counted.  The ones that dropped a digit
    # said nothing at all, so they neither support this reading nor argue
    # against it.  Any pass that had genuinely disagreed would already have
    # been refused above, where more than one distinct answer is fatal.
    agreeing = len(valid)
    confidence, floor = _confidence([c for _, c in valid])
    if confidence < floor:
        shown, shown_floor = _distinct(confidence, floor)
        return SpecialRead(
            [], False, confidence,
            "confidence {} below {} ({} of {} passes agreed, scoring {})".format(
                shown, shown_floor, agreeing, len(readings),
                ", ".join("{:.4f}".format(c) for _, c in valid),
            ),
            seen_draw, seen_date, weakest=weakest,
        )
    if seen_draw and seen_draw.lstrip("0") != str(draw_no).lstrip("0"):
        return SpecialRead([], False, confidence,
                           f"graphic is for draw {seen_draw}, expected {draw_no}",
                           seen_draw, seen_date, mismatch=True, weakest=weakest)
    if seen_date and seen_date != draw_date:
        return SpecialRead([], False, confidence,
                           f"graphic is dated {seen_date}, expected {draw_date}",
                           seen_draw, seen_date, mismatch=True, weakest=weakest)

    return SpecialRead(list(digits), True, confidence, "", seen_draw, seen_date,
                       weakest=weakest)
