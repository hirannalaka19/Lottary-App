====================================================================
 FoX LOTTARY  -  DAILY LOTTERY RESULTS SHEET  (NLB + DLB)
 One file: "FoX Lottary.exe". Double-click it and the window opens.
 Nothing to install. No Python needed on this computer.
====================================================================

WHAT THIS DOES
--------------
Every day it collects the results of all 18 lotteries from nlb.lk and
dlb.lk, puts them on one A4 page in the usual layout, and saves it as a
PDF you can print.

The PDF is saved in the program's "out" folder, named like

    out\lottery-results-2026-08-24.pdf

You do not have to go looking for it: the window opens it for you.


HOW TO USE IT
-------------
Double-click            FoX Lottary.exe        (the fox icon)

That one file is all you carry to a PC. Keep it anywhere - the
Desktop, a USB stick.

The very first start on a PC takes a few seconds ("Getting ready"):
the program unpacks itself once, into

    %LOCALAPPDATA%\FoX Lottary\        (this folder)

After that the window opens straight away. A newer FoX Lottary.exe
replaces the program there by itself and keeps your results and PDFs.

A window opens.

  1. Choose the day:  Today, Yesterday, or Other day (type the date).
  2. Press  Get results.
  3. The eighteen results appear in the window and the PDF opens by
     itself.

"Keep trying until published" makes it wait for the two websites if
the results are not up yet. Press Stop to give up waiting.

"Open PDF" and "Open folder" at the bottom left bring back the last
sheet. A day you have already printed is shown as soon as you choose
it, and "Make the saved sheet's PDF again" rebuilds its PDF.

If a special number cannot be read from its picture, the window shows
you the picture and asks you to type the number - twice, to be sure.

HISTORY - press "History" at the top. It lists every day saved on
this PC. Type numbers, like  07 18  (add a letter if you want one),
and press Search: it shows every draw where all of them came up,
newest first, and when they last did. "Open" shows that day's sheet.
Only days this PC made a sheet for are in it.

UPDATES - "Check for updates" at the bottom left. When a newer
version is out, a bar at the top offers it. Press "Download and
install", then "Restart now": the window closes and opens again with
the new version. Your results and PDFs are kept.

The older black-window program, LotteryResultsSheet.exe, is in this
folder. It does the same job, and the scheduled task and the
commands further down use it.


WHAT THIS COMPUTER NEEDS
------------------------
  * Microsoft Edge or Google Chrome.
    This is NOT optional. The browser is what draws the Sinhala text
    correctly and turns the page into a PDF. Edge comes with Windows
    10 and 11, so this is almost always already met.

  * An internet connection, to read the two websites.

  * Python is NOT needed. It is built into this program.


RUNNING IT AUTOMATICALLY EVERY DAY
----------------------------------
Right-click  install_schedule_exe.ps1  and choose "Run with PowerShell".

That sets up a Windows task at 21:30 each evening. The draws happen in
the evening, so the task keeps retrying until both websites have
published, then writes the PDF. If the results turn up later or earlier
where you are, open that file and change the time near the top.

If you make a task of your own instead, give it the arguments
"run --wait". A task that starts the .exe with no arguments gets the
double-click behaviour, and will sit waiting for someone to press a key.


IF SOMETHING IS WRONG
---------------------
The program refuses to print a sheet it cannot fully verify, so you get
a message instead of a wrong page. The common ones:

  "is showing results for ... not ..."
        The draw is not published yet. Try again later, or use the
        scheduled task, which waits on its own.

  "draw number is the same as ..."
        The website has not refreshed yet. Try again later.

  "special number could not be read"
        Super Ball and Shanida publish their 5-digit special number
        only inside a picture, and Waasi publishes two (a 6-digit
        E-Bike number and a 5-digit Rs. 25,000 number) the same way.
        The window shows you that picture and asks you to type the
        number: first the draw number printed on it (unless the program
        has already checked it), then the 5 digits, twice. Check
        that the draw number and date on the picture are the day you
        are building before you type anything.

        The scheduled run cannot ask, so it leaves the sheet unprinted.
        Type the number in afterwards, giving the day:

            LotteryResultsSheet.exe fix super_ball bonus <digits> --date <date>
            LotteryResultsSheet.exe --date <date>

        For Waasi give both numbers with a + between, the E-Bike one
        first - each has to be the right length, so they cannot be
        swapped by accident:

            LotteryResultsSheet.exe fix waasi bonus 615749+94299 --date <date>

  "... sent a page FoX Lottary does not recognise"
        The website answered with something that is not its results
        page - often a passing fault. Try again in a few minutes.

  "... has changed how its results page is laid out"
        The website still is not recognised an hour later: it has
        been rebuilt, and FoX Lottary needs an update. Press "Check
        for updates". A copy of the page is saved in logs\pages\ for
        whoever looks after FoX Lottary.

  "No Microsoft Edge or Google Chrome installation was found"
        Install Edge or Chrome on this PC.

Every run is written to the "logs" folder if you need to look back.


OTHER COMMANDS
--------------
Open a Command Prompt in this folder and use:

    LotteryResultsSheet.exe                     today's sheet
    LotteryResultsSheet.exe --wait              keep retrying until up
    LotteryResultsSheet.exe show                show numbers, no PDF
    LotteryResultsSheet.exe --date 2026-08-22   a particular day
    LotteryResultsSheet.exe reprint 2026-08-22  rebuild an old PDF
    LotteryResultsSheet.exe fix <lottery> <field> <value> --date <date>


CHANGING THE SHEET
------------------
Open  config.yaml  in Notepad. You can change:

    sheet_code        the code in the box at the top right (now "SK")
    layout            type sizes, column widths, table height
    lotteries         the eighteen rows, their Sinhala names and order

Save the file and run the program again.


FOLDERS
-------
    out\            the PDFs and HTML sheets
    data\archive\   every day's results, kept as JSON
    data\overrides\ values you typed in by hand
    data\special\   the special-number pictures, one per draw
    logs\           one log per day
    logs\pages\     copies of website pages that could not be read
    data\updates\   the newest downloaded FoX Lottary.exe, if any
    assets\zodiac\  the zodiac pictures
    _internal\      the program itself - do not touch

To get to this folder: press Windows+R, type  %LOCALAPPDATA%\FoX Lottary
and press Enter. Leave the two .exe files in here where they are - the
one to carry around is the single FoX Lottary.exe you were given.
