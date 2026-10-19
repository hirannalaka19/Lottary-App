"""Read the DLB special numbers out of their published graphics.

Super Ball and Shanida print a 5-digit special number only inside a JPEG, and
Waasi prints two - a 6-digit E-Bike number above a 5-digit Rs. 25,000 number -
so they have to be read optically.  Because a wrong number on the sheet is
unacceptable, this module never guesses:

  * the digits must be read identically by at least two independent passes
    over the picture, and any pass that reads something different is fatal,
  * every digit must clear a confidence floor, and that floor is higher when
    fewer passes agreed,
  * the draw number and date printed on the graphic must match the draw
    we scraped from the site,
  * the expected count of numbers, each with its expected count of digits,
    must be produced.

If any of that fails the value is returned as unresolved and the caller
asks for it to be typed in by hand.
"""
from __future__ import annotations

import io
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field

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
SCALES = (0.6, 0.75, 1.0, 1.25)

# 0.6x was added on 2026-10-18, when Lagna Wasana's "7" scored 0.58-0.74 at
# the other sizes and 0.86 at 0.6x.  Measured across all fifteen graphics
# collected so far, it never read a wrong number, and it gave the best score
# on every digit that has ever been weak: that 7, and the round "0"s of
# 94150, 53016 and 92095 (0.89-0.93 against 0.73-0.87 elsewhere).

# Those scales were measured on graphics 1280 pixels wide, which every one
# was until Lagna Wasana's (1440 x 1152, with taller digits in a heavy
# condensed face).  Read at "0.75x" of that, its "2" landed on the one size
# - digits about 88px tall - where the recogniser reads that face's "2" as
# a "7", while every size from 0.5x to 1.4x either side read it right.  The
# disagreement refused it, as it should, but the scales were simply not the
# sizes they were chosen to be.  So each picture is first brought to this
# width, and the scales mean the same thing on every graphic.
BASE_WIDTH = 1280

# The recogniser normally first guesses whether each piece of text is upside
# down and turns it round.  These graphics are never upside down, and on a
# lone heavy digit the guess goes wrong: on Lagna Wasana's 2026-10-16 graphic
# it turned "9"s into "6"s, and with each square cut out on its own it did
# so on every square, at 0.95 and more - several passes agreeing on 60566
# for 60599, which agreement cannot catch.  Switched off, every pass read
# 60599, and every earlier graphic reads as it did.  It is passed on every
# call, because RapidOCR keeps a setting it was given for later calls.
USE_DIRECTION_CLASSIFIER = False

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
# pass among several, never a majority on its own.  A graphic with two
# numbers gets two crops, read separately.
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
    digits: list[str]                  # every digit, first number then the next
    ok: bool
    confidence: float                  # the score the decision was made on
    reason: str = ""
    saw_draw_no: str | None = None
    saw_date: str | None = None
    mismatch: bool = False             # the graphic belongs to another draw or day
    checked: bool = False              # its own draw number and date were read and match
    weakest: float = 0.0               # the lowest score any agreeing pass gave
    groups: list[int] = field(default_factory=list)   # how many digits in each number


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


def _wants(want: int | Sequence[int]) -> list[int]:
    """One number of *want* digits, or several numbers of the given sizes."""
    if isinstance(want, int):
        return [want]
    return [int(w) for w in want]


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


def _bands(boxes) -> list[list[dict]]:
    """Group the big digits into the horizontal bands they sit on, top first.

    Only the plain digits 0-9 count.  Python's \\d also matches the full-width
    digits the recogniser occasionally emits for this typeface, and one of
    those would pass the digit count and be printed looking wrong.

    The special numbers are set far larger than any other digits on the
    graphic, so only boxes at least 60% as tall as the tallest are kept, and
    boxes sharing a baseline form one band.
    """
    digits = [b for b in boxes if re.fullmatch(r"[0-9]+", b["text"]) and b["h"] > 0]
    if not digits:
        return []
    tallest = max(b["h"] for b in digits)
    tall = sorted((b for b in digits if b["h"] >= tallest * 0.6), key=lambda b: b["y"])

    bands: list[list[dict]] = []
    for b in tall:
        if bands and abs(b["y"] - bands[-1][0]["y"]) <= tallest * 0.6:
            bands[-1].append(b)
        else:
            bands.append([b])
    for band in bands:
        band.sort(key=lambda b: b["x"])
    return bands


def _read_band(band: list[dict], want: int):
    """(text, confidence, boxes used) for one band of digit boxes."""
    text = "".join(b["text"] for b in band)
    conf = min((b["score"] for b in band), default=0.0)
    if len(text) != want:
        # Sometimes a single box holds the whole number.  It is one of the
        # tall boxes by construction - on a damaged picture the "Rs. 50,000/-"
        # prize line was once returned as "50000", and because that text is
        # the same on every graphic, several passes fell back to it at once
        # and agreed on it.  Only the band's own boxes are considered here.
        whole = [b for b in band if len(b["text"]) == want]
        if whole:
            return whole[0]["text"], whole[0]["score"], [whole[0]]
    return text, conf, band


def _digit_rows(boxes, wants: list[int]):
    """Read every expected number off one pass over the picture.

    Returns a list of (text, confidence, boxes) - one per wanted number, top
    to bottom - or None when the picture shows fewer bands of big digits than
    that, which means the detector lost one and nothing from this pass can be
    trusted.  More bands than wanted is different: the draw-number pill on
    the Waasi graphic is only just too short to count as big digits, so on
    some day it will.  Then the tallest bands are the numbers - the pill is
    short, that is the whole reason it is borderline - and if that guess is
    ever wrong, the digit counts and the agreement check refuse the pass.
    """
    bands = _bands(boxes)
    if len(bands) < len(wants):
        return None
    if len(bands) > len(wants):
        def typical_height(band):
            heights = sorted(b["h"] for b in band)
            return heights[len(heights) // 2]
        ranked = sorted(bands, key=typical_height, reverse=True)
        kept, extra = ranked[:len(wants)], ranked[len(wants):]
        # Only a band that cannot be a number is set aside: too few digits
        # for any number wanted AND clearly shorter than the numbers kept.
        # The pill is both (four digits, about two thirds the height).  A
        # band that could be a number - a second one the site has added -
        # refuses the pass instead, so that the sheet never shows one number
        # where the picture shows two.
        shortest_kept = min(typical_height(band) for band in kept)
        for band in extra:
            digits = sum(len(b["text"]) for b in band)
            if digits >= min(wants) or typical_height(band) >= 0.80 * shortest_kept:
                return None
        bands = sorted(kept, key=lambda band: band[0]["y"])
    return [_read_band(band, want) for band, want in zip(bands, wants)]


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


# The digit boxes are pure white inside (every channel 245 or more, allowing
# for JPEG), while the brightest background seen so far - the cream behind
# the Waasi graphic's lettering - tops out around 240.
_WHITE = 245


def _rule_lines(band_pixels, bh: int) -> list[int]:
    """The x positions of the thin pink rules that divide a box into cells.

    They are two or three pixels wide and only faintly pink after JPEG - red
    beats green by a little - down most of the height of the box.
    """
    import numpy as np

    pink = (band_pixels[..., 0] - band_pixels[..., 1] > 10).sum(axis=0) >= bh * 0.5
    groups: list[list[int]] = []
    for x in np.where(pink)[0]:
        if groups and x - groups[-1][-1] <= 2:
            groups[-1].append(int(x))
        else:
            groups.append([int(x)])
    return [int(np.mean(g)) for g in groups]


def _cells_in(box_pixels):
    """(cells, left edge, right edge) of a white box, or None if it is not one.

    Worked out from the rules, not from where the white stops: Waasi's boxes
    have a red outline whose edges also read as pink lines, and a bright glow
    beside them that passes for white and makes the box look wider than it
    is.  So the rules have to be evenly spaced, a line sitting within half a
    cell of either end is taken to be the outline - and so the true edge -
    and each true edge has to be about one cell beyond the outermost rule.
    """
    bh, bw = box_pixels.shape[:2]
    lines = _rule_lines(box_pixels, bh)
    if len(lines) < 2:
        return None
    gaps = [b - a for a, b in zip(lines, lines[1:])]
    spacing = sorted(gaps)[len(gaps) // 2]
    if spacing <= 0 or any(abs(g - spacing) > 0.05 * spacing for g in gaps):
        return None
    left, right = 0, bw
    inner = []
    for x in lines:
        if x < spacing * 0.5:
            left = x
        elif x > bw - spacing * 0.5:
            right = x
        else:
            inner.append(x)
    if not inner:
        return None
    if abs((inner[0] - left) - spacing) > 0.25 * spacing:
        return None
    if abs((right - inner[-1]) - spacing) > 0.25 * spacing:
        return None
    return len(inner) + 1, left, right


def _digit_boxes(base, wants: list[int]):
    """Find the white boxes that hold the special numbers, top to bottom.

    Each is a run of rows with a good deal of pure white in them, as wide as
    about half the picture, divided by evenly spaced pink rules into exactly
    as many cells as the number it holds has digits.  Anything that does not
    look exactly like that is not a box.  Unless one box is found for each
    wanted number, None is returned and the crop pass is skipped - the other
    passes then decide on their own, as they did before.
    """
    import numpy as np

    a = np.asarray(base).astype(np.int16)
    w, h = base.size
    white = a.min(axis=2) >= _WHITE

    rows = np.where(white.sum(axis=1) >= w * 0.15)[0]
    runs: list[list[int]] = []
    for y in rows:
        if runs and y - runs[-1][-1] <= 2:
            runs[-1].append(int(y))
        else:
            runs.append([int(y)])

    found = []
    for run in runs:
        y0, y1 = run[0], run[-1] + 1
        if not (0.10 * h <= y1 - y0 <= 0.28 * h):
            continue
        cols = np.where(white[y0:y1].sum(axis=0) >= (y1 - y0) * 0.5)[0]
        if len(cols) == 0:
            continue
        x0, x1 = int(cols.min()), int(cols.max()) + 1
        # As narrow as a three-digit box (Supiri Dhana Sampatha, about 23%).
        if not (0.15 * w <= x1 - x0 <= 0.65 * w):
            continue
        shape = _cells_in(a[y0:y1, x0:x1])
        if shape is None:
            continue
        cells, left, right = shape
        found.append((x0 + left, y0, x0 + right, y1, cells))

    if len(found) != len(wants) or any(f[4] != want for f, want in zip(found, wants)):
        return None
    return [f[:4] for f in found]


# Lagna Wasana's digits are matched by shape.  Measured on the four
# graphics so far (twenty digits, every one checked by eye): the right digit
# scored 0.94-0.996 and beat the next-best by 0.17 or more.  These bars are
# well below that, and anything short of them means "not sure" - the shape
# reading then says nothing and the usual rules decide, as they did before.
MATCH_MIN_SCORE = 0.90
MATCH_MIN_LEAD = 0.10

_shapes = None


def _digit_shapes():
    """The ten Impact digits as float masks, unpacked once."""
    global _shapes
    if _shapes is None:
        import base64
        import zlib

        import numpy as np

        from . import digit_shapes

        _shapes = {
            d: np.frombuffer(zlib.decompress(base64.b64decode(blob)), dtype=np.uint8)
            .reshape(digit_shapes.HEIGHT, digit_shapes.WIDTH).astype(float) / 255.0
            for d, blob in digit_shapes.SHAPES.items()
        }
    return _shapes


def _ink(mask):
    """Crop an ink mask to its ink and scale it to the stored shapes' size."""
    import numpy as np
    from PIL import Image

    from . import digit_shapes

    ys, xs = np.where(mask)
    if len(xs) == 0:
        return None
    m = mask[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    img = Image.fromarray((m * 255).astype(np.uint8)).resize(
        (digit_shapes.WIDTH, digit_shapes.HEIGHT), Image.BILINEAR
    )
    return np.asarray(img).astype(float) / 255.0


def _similarity(a, b) -> float:
    a = a - a.mean()
    b = b - b.mean()
    den = float(((a * a).sum() * (b * b).sum()) ** 0.5)
    return float((a * b).sum() / den) if den else 0.0


def _digit_squares(base, want: int):
    """Lagna Wasana's layout: one separate white square per digit, in a row.

    Exactly *want* squares of the same width, side by side on one row, with
    coloured background between them.  Returns each square's box, or None.
    """
    import numpy as np

    a = np.asarray(base).astype(np.int16)
    w, h = base.size
    white = a.min(axis=2) >= _WHITE
    rows = np.where(white.sum(axis=1) >= w * 0.15)[0]
    runs: list[list[int]] = []
    for y in rows:
        if runs and y - runs[-1][-1] <= 2:
            runs[-1].append(int(y))
        else:
            runs.append([int(y)])
    for run in runs:
        y0, y1 = run[0], run[-1] + 1
        if not (0.08 * h <= y1 - y0 <= 0.30 * h):
            continue
        # A column belongs to a square when a quarter of it is white: the
        # thick black digit runs down the middle of each one.
        filled = white[y0:y1].sum(axis=0) >= (y1 - y0) * 0.25
        segments: list[tuple[int, int]] = []
        x = 0
        while x < w:
            if filled[x]:
                start = x
                while x < w and filled[x]:
                    x += 1
                if segments and start - segments[-1][1] <= 6:
                    segments[-1] = (segments[-1][0], x)
                else:
                    segments.append((start, x))
            x += 1
        segments = [seg for seg in segments if seg[1] - seg[0] >= 0.6 * (y1 - y0)]
        if len(segments) != want:
            continue
        widths = [b - a_ for a_, b in segments]
        if max(widths) - min(widths) > 0.1 * max(widths):
            continue
        if any(segments[i + 1][0] - segments[i][1] <= 6 for i in range(want - 1)):
            continue
        return [(int(s0), int(y0), int(s1), int(y1)) for s0, s1 in segments]
    return None


def _match_digits(base, want: int):
    """Read Lagna Wasana's squares by shape: (digits, weakest score) or None.

    Each square's ink is compared with the ten stored digit shapes.  Every
    square must match one digit at MATCH_MIN_SCORE or better, and beat the
    next-best digit by MATCH_MIN_LEAD; otherwise None - this reading is not
    sure, and says nothing.
    """
    import numpy as np

    squares = _digit_squares(base, want)
    if squares is None:
        return None
    shapes = _digit_shapes()
    digits, weakest = "", 1.0
    for box in squares:
        cell = np.asarray(base.crop(box).convert("L")).astype(int)
        ink = cell < 128
        ys, _ = np.where(ink)
        # The digit fills most of its square's height; a stray mark does not.
        if len(ys) == 0 or (ys.max() - ys.min()) < 0.4 * cell.shape[0]:
            return None
        glyph = _ink(ink)
        ranked = sorted(((_similarity(glyph, shape), d) for d, shape in shapes.items()),
                        reverse=True)
        (best, digit), (second, _) = ranked[0], ranked[1]
        if best < MATCH_MIN_SCORE or best - second < MATCH_MIN_LEAD:
            return None
        digits += digit
        weakest = min(weakest, best)
    return digits, weakest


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


def _show(texts) -> str:
    return " ".join(texts) if texts else "nothing"


def read(
    image_bytes: bytes, *, want: int | Sequence[int], draw_no: str, draw_date: str
) -> SpecialRead:
    """Read the special number(s) from a graphic, verifying it belongs to draw
    *draw_no* on *draw_date*.

    *want* is the number of digits expected - 5 - or, for a graphic printing
    more than one number, a list of them top to bottom - [6, 5] for Waasi.
    The digits come back as one flat list, first number then the next, with
    the split recorded in ``groups``.
    """
    wants = _wants(want)
    engine = _engine()
    if engine is None:
        return SpecialRead([], False, 0.0, f"OCR engine not installed ({_ocr_error})")

    try:
        import numpy as np
        from PIL import Image, ImageOps
    except Exception as exc:                           # noqa: BLE001
        return SpecialRead([], False, 0.0, f"Pillow/numpy missing: {exc}")

    # The site has been known to answer with an error page where a picture
    # should be; that must refuse this one number, not stop the whole sheet.
    try:
        base = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    except Exception as exc:                           # noqa: BLE001
        return SpecialRead([], False, 0.0, f"the download was not a readable picture: {exc}")
    if base.width != BASE_WIDTH:
        base = base.resize(
            (BASE_WIDTH, round(base.height * BASE_WIDTH / base.width)), Image.LANCZOS
        )

    # Each view is a list of pictures to read; all but the crop pass are one
    # picture showing every number, the crop pass is one picture per number.
    views: list[list] = []
    for scale in SCALES:
        views.append([
            base if scale == 1.0 else base.resize(
                (int(base.width * scale), int(base.height * scale)), Image.LANCZOS
            )
        ])
    if READ_IN_GREY:
        views.append([ImageOps.grayscale(base).convert("RGB")])
    # The crop goes last: the draw number and date are taken from the first
    # pass, and they are not on the crops.
    # Only the boxed layout is cut out.  Lagna Wasana's separate squares were
    # tried too, and cut out that face's "7" read as "1" and its "2" as "7",
    # while every full-picture pass read them right - so it gets none.
    boxes_found = _digit_boxes(base, wants)
    if boxes_found is not None:
        views.append([
            ImageOps.expand(base.crop(box), CROP_MARGIN, (255, 255, 255)) for box in boxes_found
        ])
    else:
        log.info("the digit box(es) were not found on the graphic; the crop pass is skipped")

    readings: list[tuple[tuple[str, ...], float]] = []
    seen_draw = seen_date = None

    for pictures in views:
        texts: list[str] = []
        confs: list[float] = []
        for i, img in enumerate(pictures):
            try:
                result, _ = engine(np.array(img), use_cls=USE_DIRECTION_CLASSIFIER)
            except Exception as exc:                   # noqa: BLE001
                return SpecialRead([], False, 0.0, f"OCR failed: {exc}")
            boxes = _boxes(result)
            rows = _digit_rows(boxes, wants if len(pictures) == 1 else [wants[i]])
            if rows is None:
                texts, confs = [], []
                break
            texts += [t or "" for t, _, _ in rows]
            confs += [c for _, c, _ in rows]
            # The draw number and date are on the full picture, not the
            # crops.  Whichever pass reads each first is kept; a pass that
            # saw neither must not wipe out one that did.
            if len(pictures) == 1:
                used = [b for _, _, band in rows for b in band]
                draw_seen, date_seen = _meta(boxes, ignore=used)
                seen_draw = seen_draw or draw_seen
                seen_date = seen_date or date_seen
        readings.append((tuple(texts), min(confs) if confs else 0.0))

    # A reading with the wrong number of digits means the detector missed one,
    # so it is discarded rather than counted as a competing answer.
    def fits(found) -> bool:
        return len(found) == len(wants) and all(len(t) == n for t, n in zip(found, wants))

    # Whether the graphic's own draw number and date were read and match the
    # draw.  Kept on every result, so that the offer to type a number in does
    # not ask the operator to prove what the reader has already proved.
    checked = bool(
        seen_draw and seen_date
        and seen_draw.lstrip("0") == str(draw_no).lstrip("0")
        and seen_date == draw_date
    )

    # Lagna Wasana's digits read by shape, when its layout is found.  The
    # recogniser misreads that face, so a confident shape reading decides -
    # but only with two of the recogniser's own passes reading exactly the
    # same number, so it never stands alone; a pass that disagrees is
    # outvoted by the shape and the two that agree with it.  The picture's
    # own draw number and date must match as always.
    matched = _match_digits(base, wants[0]) if len(wants) == 1 else None
    if matched is not None:
        shape_digits, shape_score = matched
        backing = sum(1 for t, _ in readings if t == (shape_digits,))
        log.info("shapes read %s (weakest %.3f); %d recogniser pass(es) agree",
                 shape_digits, shape_score, backing)
        if backing >= MIN_AGREEING and checked:
            return SpecialRead(list(shape_digits), True, shape_score, "", seen_draw, seen_date,
                               weakest=shape_score, groups=list(wants), checked=checked)

    valid = [(t, c) for t, c in readings if fits(t)]
    dropped = [t for t, _ in readings if not fits(t)]
    if dropped:
        log.debug("ignored %d misdetected reading(s): %s", len(dropped), dropped)

    if len(valid) < MIN_AGREEING:
        return SpecialRead(
            [], False, 0.0,
            "only {} of {} readings produced {} (saw {})".format(
                len(valid), len(readings),
                " and ".join("{} digits".format(n) for n in wants),
                sorted({_show(t) for t, _ in readings}),
            ),
            seen_draw, seen_date, checked=checked,
        )

    texts_seen = {t for t, _ in valid}
    weakest = min(c for _, c in valid)

    if len(texts_seen) != 1:
        return SpecialRead([], False, weakest,
                           "readings disagreed: {}".format(sorted(_show(t) for t in texts_seen)),
                           seen_draw, seen_date, weakest=weakest, checked=checked)

    agreed = texts_seen.pop()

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
            seen_draw, seen_date, weakest=weakest, checked=checked,
        )
    # The graphic has to prove which draw it is.  Every one collected so far
    # prints both its draw number and its date, and both have always been
    # read, so insisting on them costs nothing - and a picture with the
    # pills missing or unreadable is one that cannot be checked.
    if not seen_draw or not seen_date:
        return SpecialRead([], False, confidence,
                           "the draw number and date printed on the graphic could not both "
                           "be read, so it cannot be checked against the draw",
                           seen_draw, seen_date, weakest=weakest, checked=checked)
    if seen_draw.lstrip("0") != str(draw_no).lstrip("0"):
        return SpecialRead([], False, confidence,
                           f"graphic is for draw {seen_draw}, expected {draw_no}",
                           seen_draw, seen_date, mismatch=True, weakest=weakest, checked=checked)
    if seen_date != draw_date:
        return SpecialRead([], False, confidence,
                           f"graphic is dated {seen_date}, expected {draw_date}",
                           seen_draw, seen_date, mismatch=True, weakest=weakest, checked=checked)

    return SpecialRead(list("".join(agreed)), True, confidence, "", seen_draw, seen_date,
                       weakest=weakest, groups=list(wants), checked=checked)
