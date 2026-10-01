====================================================================
 DAILY LOTTERY RESULTS SHEET  -  NLB + DLB
 Standalone version. No Python needed on this computer.
====================================================================

WHAT THIS DOES
--------------
Every day it collects the results of all 17 lotteries from nlb.lk and
dlb.lk, puts them on one A4 page in the usual layout, and saves it as a
PDF you can print.

The PDF appears in the "out" folder next to this program, named like

    out\lottery-results-2026-08-24.pdf


HOW TO USE IT
-------------
Double-click            LotteryResultsSheet.exe

It asks which day you want:

    Which day's results do you want?

      1)  Today       2026-08-30  ඉරිදා
      2)  Yesterday   2026-08-29  සෙනසුරාදා
      3)  Another day

    Choose 1, 2 or 3 [1]:

Press Enter for today. The seventeen results scroll past, and the PDF
opens by itself. Press Enter again to close the window.

To skip the question, run it from a Command Prompt with
--today or --yesterday.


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
        When you have double-clicked the program
        it opens that picture and asks you to type the number: first
        the draw number printed on it, then the 5 digits, twice. Check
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
    lotteries         the seventeen rows, their Sinhala names and order

Save the file and run the program again.


FOLDERS
-------
    out\            the PDFs and HTML sheets
    data\archive\   every day's results, kept as JSON
    data\overrides\ values you typed in by hand
    data\special\   the special-number pictures, one per draw
    logs\           one log per day
    assets\zodiac\  the zodiac pictures
    _internal\      the program itself - do not touch

Do not move the .exe out of this folder on its own. The whole folder
has to travel together.
