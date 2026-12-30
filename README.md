<p align="center">
  <img src="docs/images/banner.png" alt="FoX Lottary - Sri Lanka's NLB and DLB lottery results, checked and printed on one A4 sheet" width="100%">
</p>

<p align="center">
  <a href="https://github.com/hirannalaka19/Lottary-App/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/hirannalaka19/Lottary-App?label=release&color=F26B1D"></a>
  <a href="https://github.com/hirannalaka19/Lottary-App/releases"><img alt="Downloads" src="https://img.shields.io/github/downloads/hirannalaka19/Lottary-App/total?color=F26B1D"></a>
  <img alt="Windows 10 and 11" src="https://img.shields.io/badge/Windows-10%20%7C%2011-15171C?logo=windows">
  <img alt="Python 3.12" src="https://img.shields.io/badge/Python-3.12-15171C?logo=python&logoColor=white">
  <a href="LICENSE"><img alt="MIT License" src="https://img.shields.io/github/license/hirannalaka19/Lottary-App?color=15171C"></a>
</p>

<p align="center">
  <b>FoX Lottary</b> collects the day's Sri Lanka lottery results from <b>nlb.lk</b> and <b>dlb.lk</b>,<br>
  checks every number, and prints them on one A4 sheet in Sinhala, ready to hand out.
</p>

<p align="center">
  <a href="https://github.com/hirannalaka19/Lottary-App/releases/latest/download/FoX-Lottary.exe"><img alt="Download FoX Lottary for Windows" src="https://img.shields.io/badge/Download-FoX--Lottary.exe-F26B1D?style=for-the-badge&logo=windows&logoColor=white"></a>
</p>

## Screenshots

| Light | Dark |
|:---:|:---:|
| <img src="docs/images/window-light.png" alt="The FoX Lottary window showing the day's results" width="420"> | <img src="docs/images/window-dark.png" alt="The same window in dark mode" width="420"> |
| **History** - search every saved day for numbers | **The printed sheet** - A4, all 18 lotteries |
| <img src="docs/images/history.png" alt="The History tab finding the days on which 12 and 34 came up together" width="420"> | <img src="docs/images/sheet.png" alt="The A4 results sheet as printed" width="300"> |

## Features

- **All 18 draws on one sheet.** Every NLB and DLB lottery for the day, with draw
  numbers, letters, zodiac signs and the special numbers, on one clear page.
- **Never prints a wrong sheet.** Both sites are read twice and must agree; the
  date, the draw number and the shape of every row are checked, and anything
  doubtful stops the sheet with a plain message saying why.
- **Reads the special numbers from pictures.** DLB publishes some numbers only as
  graphics; they are read offline, and asked for by hand when unsure.
- **History and search.** Every day it makes is kept; find when numbers last came up.
- **One file, no install.** Download `FoX-Lottary.exe` and double-click it. No
  Python needed.
- **Updates itself.** It looks for a new version every time it opens, and checks
  each download before installing it.
- **Says when a website changes.** If nlb.lk or dlb.lk rebuilds its page, it says
  so plainly and keeps a copy of the page for the fix.

### Requirements

Windows 10 or 11, and Microsoft Edge or Google Chrome (Edge comes with Windows).
The file is not code-signed, so Windows SmartScreen may ask you to confirm the
first start: **More info → Run anyway**.

---

## Daily Lottery Results Sheet - the full guide

Collects every day's Sri Lanka lottery results from **nlb.lk** and **dlb.lk**,
combines them into one page and writes a print-ready A4 PDF in the same layout
as the sheet you already use.

```
out\lottery-results-2026-08-23.pdf     <-- print this
out\lottery-results-2026-08-23.html    <-- the same sheet, to check on screen
```

---

## The window — FoX Lottary

The app has a window of its own, **FoX Lottary**. In the packaged build it is
`FoX Lottary.exe`; from this folder it is `python -m lotto.gui`.

* Choose **Today**, **Yesterday** or **Other day**, then press **Get results**.
  The eighteen rows appear in the window and the PDF opens.
* **Keep trying until published** waits for the two websites, the same as
  `--wait`. **Stop** gives up the wait.
* If a special number cannot be read, the window shows its picture and asks for
  the number, typed twice — the same rules as the console.
* A day whose sheet is already saved is shown as soon as it is chosen, and its
  PDF can be made again.
* It follows Windows' light or dark mode; the button at the bottom left
  switches it.
* **History** (the second heading) lists every day saved on this PC, newest
  first, with **Open** to show that day's sheet. Type numbers — `07 18`, or
  `07 18 K` with a letter — and **Search** finds every draw in which all of them
  came up, newest first, with the numbers marked; the lottery list narrows it to
  one lottery. It only knows the days this PC made a sheet for.
* The version you have is shown at the top left, under the name.
* **Check for updates** (bottom left) looks for a newer version, and the window
  also looks quietly every time it opens. A newer version is offered in a banner;
  nothing is downloaded until **Download and install** is pressed, and the
  window only closes for the install on **Restart now** — never during a run.
  See *Publishing an update* below.
* When a website sends a page the reader cannot make sense of, the window says
  so in those words — *"nlb.lk sent a page FoX Lottary does not recognise"* —
  rather than listing missing rows. If the same site is still not recognised an
  hour later it says *"nlb.lk has changed how its results page is laid out"*
  and looks for an update. A copy of each such page is kept in `logs\pages\`
  for whoever fixes the reader (it makes a ready test fixture).

The window applies exactly the checks described below, through the same code
(`lotto/session.py`). The console program is unchanged and still does the
scheduled run. The logo is drawn by `tools/make_logo.py` into `assets\logo\`,
and the window's colours (`lotto/theme.py`) are taken from it.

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
| 6 | ලග්න වාසි | Lagna-Waasi (NLB Jaya until 2026-12-28) | NLB |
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
Suba-dawasak, Lagna Wasana). Lagna-Waasi has both a sign and an extra number,
side by side: that number has prizes of its own, so it is kept apart from the
two winning numbers.

**The small digits** printed under the numbers are the extra draws:

* NLB — Mahajana Sampatha's four lucky numbers (from draw 6391, 2026-12-04):
  BYD Motor Car, Motor Cycle, Rs. 500,000 and Lakshapathi, side by side in
  that order, e.g. `18 9 1 8 4 6   2 1 1 8 9 1   4 7 8 8 6 1   2 9 6 9 6`.
  The car number opens with a two-digit number, kept together.
* NLB — Lagna-Waasi's four lucky numbers (from its first draw, 2026-12-29):
  BYD Motor Car, iPhone, Furniture and Tab, each under the name nlb.lk gives it,
  the car number again opening with a two-digit number.
* NLB — *Sunday Bonus* (Dhana Nidhanaya) and *Promotional No. 1*
  (four digits) and *No. 2* (three digits) for Suba-dawasak, side by side. These
  are written on the page as text.
* DLB — the *Super Cash* / *Lucky Chance* special number for Super Ball and
  Shanida. DLB publishes these **only inside a picture**, so the app reads the
  picture. See *How the special numbers are handled* below.
* DLB — Kapruka's special draw (first on 2026-12-30), also only in a picture:
  the car, motorbike and Rs. 100,000 numbers, each under its name.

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
dist\FoX Lottary.exe              <-- carry this one file
dist\LotteryResultsSheet\         the same program, as a folder
```

**`dist\FoX Lottary.exe` is the whole program in one file.** Copy it to the other
computer - anywhere, the Desktop or a USB stick - and double-click it. Nothing is
installed and Python is not needed there.

How one file opens fast: the first start on a PC unpacks the program once into
`%LOCALAPPDATA%\FoX Lottary\` (about eight seconds, behind a small "Getting
ready" window). Every later start only checks a stamp and opens the window, in
a second or two. PyInstaller's own one-file mode was not used because it unpacks
all two thousand files again on *every* start. The small program that does the
unpacking is [tools/launcher/Launcher.cs](tools/launcher/Launcher.cs), compiled by
[tools/make_portable.py](tools/make_portable.py) with the C# compiler that is
part of Windows.

A newer `FoX Lottary.exe` replaces the unpacked program by itself and leaves that
PC's `data\`, `logs\` and `out\` alone. It refuses to do so while an older copy is
still open.

Worth knowing:

* The file is around **125 MB**, and **270 MB** unpacked — most of that is the
  offline text-recognition models used to read the DLB special-number graphics.
* The other PC still needs **Microsoft Edge or Google Chrome**. That is what
  shapes the Sinhala and makes the PDF, and it cannot be bundled. Edge ships
  with Windows 10 and 11, so this is nearly always already true.
* On that PC, `config.yaml`, the PDFs (`out\`) and `install_schedule_exe.ps1` for
  the daily schedule are in `%LOCALAPPDATA%\FoX Lottary\`. A newer
  `FoX Lottary.exe` brings its own `config.yaml`, so make lasting changes in the
  source and rebuild.
* The two `.exe` files inside `dist\LotteryResultsSheet\` do not run on their own
  outside that folder; the single file does.

### Publishing an update

Every copy of FoX Lottary can update itself from GitHub releases:

1. Raise `VERSION` in [lotto/version.py](lotto/version.py): `1.0.1` for a fix,
   `1.1.0` for new features, `2.0.0` for a big change. (The very first builds
   were numbered by date, `2026.12.05`; every plain number counts as newer.)
2. Run `build_exe.bat`.
3. Run `python tools\make_release.py`. It puts `FoX-Lottary.exe` and its
   SHA-256 in `dist\release\` and prints the `gh release create` command that
   publishes them under the tag `v<version>`.

The app finds the release through `updates: repo` in `config.yaml`. **The
releases have to be visible without signing in** — a public repository, or a
small public one kept only for releases — because a password inside a program
that is handed around is not a secret. While no public release exists, *Check
for updates* says *"No published version was found on GitHub."*

Before anything downloaded is started it must have come over https from GitHub,
be the size the release says, match the SHA-256 GitHub records for it (or the
published `.sha256` file), and be a Windows program; otherwise it is deleted
and the reason shown. The new file then waits for the window to close
(`--after`), replaces the program in `%LOCALAPPDATA%\FoX Lottary\` keeping
`data\`, `logs\` and `out\`, and opens the window again. An older
`FoX Lottary.exe` double-clicked afterwards opens the newer program instead of
putting itself back.

The file is not code-signed, so Windows SmartScreen may warn on first start and
an antivirus may be suspicious of a program that unpacks another (Bitdefender
quarantined some of the tiny test builds in `tests\test_launcher.py`; the real
125 MB file has run without trouble). A code-signing certificate is the cure.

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
| *"… sent a page FoX Lottary does not recognise"* | Often a passing fault on the site (a maintenance page, the bot check). Try again in a few minutes. |
| *"… has changed how its results page is laid out"* | Still not recognised an hour later: the reader needs fixing. The page is saved in `logs\pages\`; copy it into `tests\fixtures\` and work from there. |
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
  sitewatch.py           tells a changed site from one that did not answer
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
  history.py             searching the saved sheets
  updater.py, version.py finding and checking a newer version
  session.py             what the console and the window share
  gui*.py, theme.py      the FoX Lottary window
  cli.py                 the commands
tools\
  launcher\Launcher.cs   the one-file FoX Lottary.exe (unpack once, update, --after)
  make_portable.py       builds it; make_release.py readies a release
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


---

## Disclaimer

FoX Lottary is an independent project. It is **not affiliated with, endorsed by
or connected to the National Lotteries Board (NLB) or the Development Lotteries
Board (DLB)** of Sri Lanka. The results it prints are read from their public
websites, nlb.lk and dlb.lk, and belong to them. Despite its checks it can be
wrong: always confirm a winning ticket against the official results before paying
out or claiming a prize.

## License

Released under the [MIT License](LICENSE) - free to use, change and share, with
the copyright notice kept. Copyright © 2026 Hiran Nalaka.

The packaged `FoX-Lottary.exe` also contains open-source libraries (Python,
customtkinter, Requests, Beautiful Soup, lxml, PyYAML, RapidOCR, ONNX Runtime,
Pillow, NumPy and others), each under its own license.
