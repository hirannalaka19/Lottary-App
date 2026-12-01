# Daily Lottery Results Sheet — NLB + DLB

Collects every day's Sri Lanka lottery results from **nlb.lk** and **dlb.lk**,
combines them into one page and writes a print-ready A4 PDF in the same layout
as the sheet you already use.

```
out\lottery-results-2026-08-23.pdf     <-- print this
out\lottery-results-2026-08-23.html    <-- the same sheet, to check on screen
```

---

## Getting started

1. Double-click **`setup.bat`** — once only. It installs what is needed and
   checks that a browser is available to make the PDF.
2. Double-click **`run.bat`**. It asks which day you want:

   ```
     Which day's results do you want?

       1)  Today       2026-08-30  ඉරිදා
       2)  Yesterday   2026-08-29  සෙනසුරාදා
       3)  Another day

     Choose 1, 2 or 3 [1]:
   ```

   Press Enter for today. It then builds that day's sheet and opens the PDF.
3. To have it happen on its own every evening, right-click
   **`install_schedule.ps1`** and choose **Run with PowerShell**.
   It creates a Windows task that runs at **21:30** and keeps retrying until
   both websites have published, then writes the PDF into `out\`.

Requires Python 3.10 or newer, and Microsoft Edge or Google Chrome
(both are normally already on Windows).

---

## What goes on the sheet

Eighteen rows, in this order — nine from NLB, then nine from DLB:

| # | Sinhala | Lottery | Site |
|---|---------|---------|------|
| 1 | මහජන සම්පත | Mahajana Sampatha | NLB |
| 2 | ගොවි සෙත | Govisetha | NLB |
| 3 | මෙගා පවර් | Mega Power | NLB |
| 4 | ධන නිධානය | Dhana Nidhanaya | NLB |
| 5 | හඳහන | Handahana | NLB |
| 6 | ජය | NLB Jaya | NLB |
| 7 | අද සම්පත | Ada Sampatha | NLB |
| 8 | සුභ දවසක් | Suba-dawasak | NLB |
| 9 | ආයුබෝ | Ayubo | NLB |
| 10 | ශනිදා | Shanida | DLB |
| 11 | ලග්න | Lagna Wasana | DLB |
| 12 | ධන සම්පත | Supiri Dhana Sampatha | DLB |
| 13 | සුපර් බෝල් | Super Ball | DLB |
| 14 | කෝටිපති කප්රුක | Kapruka | DLB |
| 15 | අද කෝටිපති | Ada Kotipathi | DLB |
| 16 | සසිරි | Sasiri | DLB |
| 17 | වාසි | Waasi | DLB |
| 18 | ජය සම්පත | Jaya Sampatha | DLB |

The draw date is printed large in Sinhala with the day name, e.g.
**2026 අගෝස්තු 24 සඳුදා**, both above and below the table, with the sheet
code (`SK`) beside each. Having it at the foot as well means the day is still
identifiable if the sheet is cut or folded. Under the top one the same date is
printed in large plain numbers, **2026-08-24**.

The rows are stretched to fill whatever height is left once those two blocks
are placed, so the sheet is always exactly one page. Leave `table_height_mm`
out of `config.yaml` and it is worked out automatically; set it and it is
capped at what fits.

Each row carries the Sinhala name and draw number on the left, the winning
numbers in the middle, and on the right the English letter, the extra number
(Mega Power, Kapruka) or the zodiac sign with its picture (Handahana,
Suba-dawasak, Lagna Wasana).

**The small digits** printed under the numbers are the extra draws:

* NLB — *Sunday Bonus* (Dhana Nidhanaya, NLB Jaya) and *Promotional No. 1*
  (four digits) and *No. 2* (three digits) for Suba-dawasak, side by side. These
  are written on the page as text.
* DLB — the *Super Cash* / *Lucky Chance* special number for Super Ball and
  Shanida. DLB publishes these **only inside a picture**, so the app reads the
  picture. See *How the special numbers are handled* below.

---

## The accuracy checks

Nothing is printed unless every check passes. If any check fails you get a
plain-English message and **no PDF**, so a wrong sheet cannot reach the printer.

1. **Both websites are read twice**, in separate sessions, and the two reads
   must agree exactly. This catches a half-loaded or mid-update page.
2. **The date must match.** If a site is still showing yesterday, the app says
   the results are not published yet rather than printing the old ones.
3. **The shape of every row is checked** against what that lottery always
   produces — how many numbers, whether there is a letter, an extra number, a
   zodiac sign, and how many bonus digits.
4. **Ball draws cannot repeat a number**, and every number must be one or two
   digits.
5. **The draw number must move on by one each day.** Today's number is compared
   with the last sheet stored in `data\archive\`. If a site is stale, or a
   number is misread, this catches it.
6. **An unreadable special number blocks the sheet** instead of leaving a gap.
7. **Zodiac signs are never guessed.** DLB names the sign only in a picture file
   name; if that name is not recognised the app stops and tells you the exact
   file name to add.

Everything the app read is also written to `data\archive\<date>.json`, the
special-number graphics are kept in `data\special\`, and every run is logged in
`logs\`.

---

## How the special numbers are handled

Super Ball and Shanida publish their five-digit special number as a graphic,
Ayubo's three small numbers (Millionaire, Lakshapathi, Gold Coins) are
printed side by side the same way, read straight from nlb.lk; and Waasi
publishes two in one graphic — a six-digit E-Bike number above a
five-digit Rs. 25,000 number — which print side by side under its row. The
app reads them offline (no internet service involved) and only accepts them if:

* the picture is read five ways — at three sizes, in grey, and with the white
  digit box cut out and set on a white margin — and at least two of those
  produce exactly five digits,
* every reading that produced five digits agrees with the others, **and**
* the draw number and date printed on the graphic itself match the draw being
  built,
* and the picture shows exactly as many numbers as the lottery's rule says,
  each with its expected count of digits — `bonus: "optional:6+5"` for Waasi.

That last point but one is the important one: the graphic says *"2026.08.23 / 3262"*, so
the app can prove it is looking at the right day's picture.

A reading with the wrong number of digits is thrown away rather than treated as
an alternative answer. This matters: on 24 August the detector dropped the
middle "0" out of **92095** whenever the picture was enlarged past about 1.5x,
and reported 99.9% confidence on the four-digit answer, while the correct
reading scored only 72%. Agreement between readings is therefore trusted ahead
of the recogniser's own score: a number three or more passes agree on is
accepted at 60%, one only two passes produced needs 90%, and a pass that
dropped a digit is not counted against the ones that read the number.

A round "0" is the digit the recogniser is least sure of — it draws its box
too tight and clips the top and bottom of the ring. Two things deal with that.
The cut-out pass gives the detector the box with room around it, and reads the
same "0" at 97% that the full picture reads at 60–79%. And when four or more
passes agree on the number, the single weakest pass is set aside before the
floor is applied, so one low score cannot veto the rest. Two weak passes are
never set aside — then the digit really is hard to read, and the sheet is not
printed.

Every graphic is kept in `data\special\`, so it can be shown to you, and so
any that gives trouble can be added to the tests.

If the number still cannot be read and you started the program by
double-clicking, it opens the picture and asks you to type the number in: the
draw number printed on it first, then the five digits, twice. What you type is
saved for that day and the sheet prints in the same run. The prompt never opens
a picture that names a different draw or day — the site has been known to leave
the previous day's picture up — and it refuses a draw number that is not this
draw's, so the wrong picture cannot be copied from.

For Waasi the prompt asks for the two numbers in turn, the E-Bike one first.

Every row on the sheet is the same height, whatever is in it. Any warnings
printed under the table take their room from the rows (at most two are
printed; the rest are on screen and in the log), so the sheet is always
exactly one page.

The scheduled run cannot ask, so it leaves the sheet unprinted. Type the number
in afterwards, naming the day — for Waasi give both numbers with a `+` between,
E-Bike number first, e.g. `615749+94299` (each must be the right length, so
the two cannot be swapped by accident):

```
run.bat fix super_ball bonus <digits> --date <date>
run.bat --date <date>
```

---

## Everyday commands

```
run.bat                            ask which day, then build it
run.bat --today                    today, without asking
run.bat --yesterday                yesterday, without asking
run.bat --date 2026-08-22          a particular day
run.bat --wait                     keep retrying until the results are up
run.bat show                       show the numbers on screen, print nothing
run.bat reprint 2026-08-22         rebuild a PDF from what was already collected
run.bat fix <lottery> <field> <value>
run.bat --force                    print despite a failed check (check it yourself!)
run.bat -v                         show full detail when something goes wrong
```

`fix` accepts these fields: `letter`, `super_number`, `zodiac`, `draw_no`,
`bonus`, `tiers`. Corrections are kept in `data\overrides\<date>.json` and
always win over what was scraped.

---

## Changing the sheet

Everything adjustable lives in **`config.yaml`**:

* `sheet_code` — the code in the box at the top right (currently `SK`)
* `output_dir` — where PDFs are written
* `layout` — column widths, type sizes, table height, zodiac icon size and
  number spacing
* the date heading, also under `layout`:
  * `header_date_pt` — its size. **22 is the largest that clears the code
    box** on the longest date there can be,
    `2026 නොවැම්බර් 26 බ්‍රහස්පතින්දා`; a longer `sheet_code` makes the box wider
    and lowers that ceiling. The tests check this, so an over-large setting is
    reported rather than printed over the edge.
  * `header_date_format` — the wording. Accepts `{year} {month} {day}
    {weekday}`, plus `{day2}` and `{month2}` for zero-padded numbers.
  * `show_header_date: false` leaves the top one off, `show_footer_date: false`
    the bottom one, and `footer_show_code: false` drops the repeated code box.
  * `header_numbers_pt` and `header_numbers_format` — the date in plain numbers
    at the top; `show_header_numbers: false` leaves it off.
  * `show_header_date_iso: true` adds a small `2026-08-24` under each.
* `lotteries` — the eighteen rows: their Sinhala names, the order they print in,
  zero-padding, and the checks applied to each

To move a row, move its block in the `lotteries` list. To change a Sinhala
name, edit `name_si`. To stop checking a lottery that is no longer drawn every
day, add `optional: true` to it.

---

## Running it on a PC without Python

Double-click **`build_exe.bat`** on a machine that already has Python and the
packages (i.e. one where `setup.bat` has been run). After a few minutes you get:

```
dist\LotteryResultsSheet\
```

Copy that **whole folder** to the other computer and double-click
`LotteryResultsSheet.exe`. Python is not needed there.

Worth knowing:

* The folder is around **250 MB** — most of that is the offline text-recognition
  models used to read the DLB special-number graphics.
* The other PC still needs **Microsoft Edge or Google Chrome**. That is what
  shapes the Sinhala and makes the PDF, and it cannot be bundled. Edge ships
  with Windows 10 and 11, so this is nearly always already true.
* Keep the folder together — the `.exe` will not run on its own.
* `config.yaml` sits beside the `.exe` and can still be edited in Notepad.
* For the daily schedule on that PC, use `install_schedule_exe.ps1`, which is
  copied into the folder alongside the program.

Rebuild whenever the code changes; the build script clears the previous
`build\` and `dist\` folders first, because PyInstaller wipes its own output
directory and would otherwise collide with the settings file and zodiac
pictures that get copied in afterwards.

## If something breaks

| What you see | What it means |
|---|---|
| *"is showing results for … not …"* | The draw is not published yet. Use `run.bat --wait`. |
| *"draw number is the same as …"* | The website has not refreshed. Try again later. |
| *"special number could not be read"* | When double-clicked, the program opens the picture and asks you to type the number. After a scheduled run, type it in with `run.bat fix <lottery> bonus <digits> --date <date>`. |
| *"Unrecognised zodiac sign 'x.png'"* | DLB used a new picture name; add it to `_ALIASES` in `lotto\zodiac.py`. |
| *"was not found on the … website"* | The site renamed a lottery; update its `match` in `config.yaml`. |
| *"No Microsoft Edge or Google Chrome"* | Install one, or set `LOTTO_BROWSER` to the browser's .exe. |

To check the app still understands both sites after a redesign:

```
python tests\test_parsers.py
```

That runs against saved copies of both pages in `tests\fixtures\` and reports
exactly what moved.

---

## How it is put together

```
config.yaml              the eighteen rows, the layout, the sheet code
run.bat / setup.bat      what you double-click
install_schedule.ps1     sets up the daily Windows task
lotto\
  fetcher.py             downloads both sites (clears the nlb.lk bot check)
  nlb.py, dlb.py         read the results out of each page
  soup.py                picks an HTML parser that can cope with dlb.lk
  zodiac.py              the twelve signs and their Sinhala names
  special.py             reads the DLB special-number graphic
  assets.py              cuts the zodiac pictures out of the NLB sprite
  build.py               puts the day together and verifies it
  validate.py            every check listed above
  render.py              lays out the sheet
  pdf.py                 turns it into a PDF using Edge or Chrome
  store.py               archive and manual corrections
  cli.py                 the commands
tests\                   offline checks against saved pages
data\archive\            every sheet collected, as JSON
data\overrides\          values you typed in by hand
out\                     the PDFs
logs\                    one log per day
```

**Why a browser makes the PDF.** Sinhala needs proper text shaping — vowel
signs are stored after their consonant but printed before it. Ordinary Python
PDF libraries do not do this and would print the letters in the wrong order.
Edge and Chrome shape the text correctly, so the sheet is laid out as HTML and
printed through the browser already on the machine.
