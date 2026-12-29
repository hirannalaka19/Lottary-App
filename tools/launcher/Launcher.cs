// The one file a person carries and double-clicks: "FoX Lottary.exe".
//
// The real program is a folder of about two thousand files (Python, the
// reader's libraries, the window).  Packing those so that they unpack on
// every start would make every start slow, so this small program carries
// them as one packed resource and unpacks them ONCE, into
//
//     %LOCALAPPDATA%\FoX Lottary\
//
// The first start shows a short "getting ready" window while that happens.
// Every later start only checks a stamp and opens the window.
//
// A newer build replaces the old program files, and the results, logs and
// PDFs that PC has collected (data\, logs\, out\) are left alone.  An OLDER
// file never replaces a newer program: it just opens the newer one.  That is
// what lets the window update itself while the person keeps double-clicking
// the file they were first given.
//
// "--after <process id>" is how the window installs an update: it starts the
// downloaded file with that, and closes.  The file waits for it to be gone,
// then unpacks itself and opens the window again.
//
// Built by tools\make_portable.py with the C# compiler that ships with
// Windows (.NET Framework 4), so it is written in the C# that compiler knows.
using System;
using System.ComponentModel;
using System.Diagnostics;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.IO.Compression;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Windows.Forms;

[assembly: AssemblyTitle("FoX Lottary")]
[assembly: AssemblyProduct("FoX Lottary")]
[assembly: AssemblyDescription("Daily lottery results sheet")]
[assembly: AssemblyVersion("1.0.0.0")]

namespace FoxLottary
{
    internal static class Launcher
    {
        internal const string AppName = "FoX Lottary";
        private const string WindowProgram = "FoX Lottary.exe";
        private const string ConsoleProgram = "LotteryResultsSheet.exe";
        private const string StampFile = "version.txt";
        // Written at the first unpack and never removed: the sign that a
        // folder is FoX Lottary's own, so its old files may be cleared.
        private const string MarkerFile = "FoX Lottary.home";
        // Set to a folder to keep the program somewhere else (a USB stick, a test).
        private const string HomeVariable = "FOX_LOTTARY_HOME";
        // Set to unpack without the "getting ready" window and without message
        // boxes - for tests, which must not put anything on the screen.
        private const string QuietVariable = "FOX_LOTTARY_QUIET";
        private const int PatienceMs = 30000;   // how long an update waits for the old window
        private static readonly string[] KeptOnThePc = { "data", "logs", "out" };

        [DllImport("user32.dll")]
        private static extern bool SetProcessDPIAware();

        [STAThread]
        private static int Main(string[] args)
        {
            try { SetProcessDPIAware(); } catch (EntryPointNotFoundException) { }
            Application.EnableVisualStyles();
            try
            {
                return Run(args);
            }
            catch (Exception problem)
            {
                Tell(AppName + " could not start.\n\n" + problem.Message);
                return 1;
            }
        }

        private static int Run(string[] args)
        {
            string home = Home();
            string version = ReadText("version");
            string stamp = ReadText("stamp");
            int after = TakeAfter(ref args);
            if (after > 0)
            {
                WaitForExit(after);
            }

            if (NeedsUnpack(home, version, stamp))
            {
                // Two double-clicks in a row must not unpack over each other.
                using (Mutex one = new Mutex(false, "FoX.Lottary.Unpack"))
                {
                    try { one.WaitOne(); } catch (AbandonedMutexException) { }
                    try
                    {
                        if (NeedsUnpack(home, version, stamp)
                            && !UnpackOnce(home, version + "\n" + stamp, after > 0))
                        {
                            return 1;
                        }
                    }
                    finally
                    {
                        one.ReleaseMutex();
                    }
                }
            }

            ProcessStartInfo start = new ProcessStartInfo(Path.Combine(home, WindowProgram), Quote(args));
            start.WorkingDirectory = home;
            start.UseShellExecute = false;
            using (Process program = Process.Start(start))
            {
                if (args.Length == 0)
                {
                    return 0;       // the window is open; this file's work is done
                }
                program.WaitForExit();
                return program.ExitCode;
            }
        }

        private static string Home()
        {
            string chosen = Environment.GetEnvironmentVariable(HomeVariable);
            if (!string.IsNullOrWhiteSpace(chosen))
            {
                return Path.GetFullPath(chosen);
            }
            return Path.Combine(
                Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), AppName);
        }

        // "--after 1234" -> 1234, taken out of the arguments the window gets.
        private static int TakeAfter(ref string[] args)
        {
            if (args.Length < 2 || args[0] != "--after")
            {
                return 0;
            }
            int id;
            int.TryParse(args[1], out id);
            string[] rest = new string[args.Length - 2];
            Array.Copy(args, 2, rest, 0, rest.Length);
            args = rest;
            return id;
        }

        private static void WaitForExit(int id)
        {
            try
            {
                using (Process old = Process.GetProcessById(id))
                {
                    old.WaitForExit(PatienceMs);
                }
            }
            catch (ArgumentException) { }           // already gone
            catch (Win32Exception) { }              // not ours to look at: the unpack decides
            catch (InvalidOperationException) { }
        }

        internal static bool NeedsUnpack(string home, string version, string stamp)
        {
            string file = Path.Combine(home, StampFile);
            if (!File.Exists(file) || !File.Exists(Path.Combine(home, WindowProgram)))
            {
                return true;
            }
            // version.txt holds the version, then the stamp.  A copy unpacked
            // before versions existed holds the stamp alone: version "0".
            string[] lines = File.ReadAllText(file).Trim().Split('\n');
            string installed = lines.Length > 1 ? lines[0].Trim() : "0";
            int order = CompareVersions(installed, version);
            if (order > 0)
            {
                return false;           // a newer program is already there: never go back
            }
            return order < 0 || lines[lines.Length - 1].Trim() != stamp;
        }

        // The first builds were numbered by date (2026.12.05); plain numbers
        // (1.0.0) came after them, so a version whose first number is a year
        // is older than any plain one.  No version at all is oldest.
        private const long DateEraFrom = 1000;

        private static int Era(MatchCollection parts)
        {
            bool none = true;
            foreach (Match part in parts)
            {
                if (long.Parse(part.Value) != 0) { none = false; break; }
            }
            if (none) { return 0; }
            return long.Parse(parts[0].Value) >= DateEraFrom ? 1 : 2;
        }

        internal static int CompareVersions(string a, string b)
        {
            MatchCollection left = Regex.Matches(a ?? "", "[0-9]+");
            MatchCollection right = Regex.Matches(b ?? "", "[0-9]+");
            int eraLeft = Era(left);
            int eraRight = Era(right);
            if (eraLeft != eraRight)
            {
                return eraLeft < eraRight ? -1 : 1;
            }
            for (int i = 0; i < Math.Max(left.Count, right.Count); i++)
            {
                long x = i < left.Count ? long.Parse(left[i].Value) : 0;
                long y = i < right.Count ? long.Parse(right[i].Value) : 0;
                if (x != y)
                {
                    return x < y ? -1 : 1;
                }
            }
            return 0;
        }

        private static bool Quiet()
        {
            return !string.IsNullOrEmpty(Environment.GetEnvironmentVariable(QuietVariable));
        }

        private static bool UnpackOnce(string home, string stamp, bool patient)
        {
            if (Quiet())
            {
                Unpack(home, stamp, patient, delegate(int percent) { });
                return true;
            }
            using (Splash splash = new Splash(home, stamp, patient))
            {
                Application.Run(splash);
                if (splash.Problem == null)
                {
                    return true;
                }
                Tell(AppName + " could not get ready.\n\n" + splash.Problem.Message);
                return false;
            }
        }

        // ---- unpacking ---------------------------------------------------

        internal static void Unpack(string home, string stamp, bool patient, Action<int> progress)
        {
            Directory.CreateDirectory(home);
            RefuseForeignFolder(home);
            foreach (string file in Directory.GetFiles(home))
            {
                ClearReadOnly(file);
            }
            RefuseWhileOpen(home, patient ? PatienceMs : 0);
            File.WriteAllText(Path.Combine(home, MarkerFile), AppName);
            // The stamp goes first and comes back last, so a start that was
            // cut short is done again instead of being taken for finished.
            File.Delete(Path.Combine(home, StampFile));
            ClearOldProgram(home);

            string root = Path.GetFullPath(home).TrimEnd(Path.DirectorySeparatorChar)
                + Path.DirectorySeparatorChar;
            using (Stream packed = Resource("payload"))
            using (ZipArchive zip = new ZipArchive(packed, ZipArchiveMode.Read))
            {
                int total = Math.Max(1, zip.Entries.Count);
                int done = 0;
                int shown = -1;
                foreach (ZipArchiveEntry entry in zip.Entries)
                {
                    string target = Path.GetFullPath(Path.Combine(root, entry.FullName));
                    string top = entry.FullName.Split('/', '\\')[0].ToLowerInvariant();
                    if (!target.StartsWith(root, StringComparison.OrdinalIgnoreCase)
                        || entry.FullName.IndexOf(':') >= 0
                        || Array.IndexOf(KeptOnThePc, top) >= 0)
                    {
                        throw new InvalidDataException("The packed program names a file outside its folder.");
                    }
                    if (entry.Name.Length == 0)
                    {
                        Directory.CreateDirectory(target);
                    }
                    else
                    {
                        Directory.CreateDirectory(Path.GetDirectoryName(target));
                        entry.ExtractToFile(target, true);
                    }
                    done++;
                    int percent = done * 100 / total;
                    if (percent != shown)
                    {
                        shown = percent;
                        progress(percent);
                    }
                }
            }
            File.WriteAllText(Path.Combine(home, StampFile), stamp);
        }

        // Replacing the files of a program that is running would break it
        // half way.  A running .exe cannot be opened for writing, which is
        // how it is noticed.  An update gives the old window a while to close.
        private static void RefuseWhileOpen(string home, int patienceMs)
        {
            DateTime giveUp = DateTime.UtcNow.AddMilliseconds(patienceMs);
            while (AnyOpen(home))
            {
                if (DateTime.UtcNow >= giveUp)
                {
                    throw StillOpen();
                }
                Thread.Sleep(250);
            }
        }

        private static bool AnyOpen(string home)
        {
            foreach (string name in new string[] { WindowProgram, ConsoleProgram })
            {
                string path = Path.Combine(home, name);
                if (!File.Exists(path))
                {
                    continue;
                }
                try
                {
                    using (new FileStream(path, FileMode.Open, FileAccess.ReadWrite, FileShare.None)) { }
                }
                catch (IOException)
                {
                    return true;
                }
                catch (UnauthorizedAccessException)
                {
                    return true;
                }
            }
            return false;
        }

        private static Exception StillOpen()
        {
            return new InvalidOperationException(
                "An older " + AppName + " is still open. Close it, then start this again.");
        }

        // Clearing a folder that is not FoX Lottary's would delete someone's
        // files - FOX_LOTTARY_HOME pointed at the Desktop, say.  A folder is
        // taken as ours when it carries the marker or a version.txt from an
        // earlier unpack, or holds nothing but the PC's own folders.
        private static void RefuseForeignFolder(string home)
        {
            if (File.Exists(Path.Combine(home, MarkerFile)) || File.Exists(Path.Combine(home, StampFile)))
            {
                return;
            }
            foreach (string entry in Directory.GetFileSystemEntries(home))
            {
                bool kept = Directory.Exists(entry)
                    && Array.IndexOf(KeptOnThePc, Path.GetFileName(entry).ToLowerInvariant()) >= 0;
                if (!kept)
                {
                    throw new InvalidOperationException("The folder " + home + " already has other "
                        + "files in it, so " + AppName + " will not unpack there.");
                }
            }
        }

        // Something on the PC - a backup, a folder's Properties - can mark the
        // unpacked program read-only.  Windows will not delete a read-only
        // file or folder, and a read-only .exe looks like one that is open,
        // so the mark is taken off everything that is about to be replaced.
        private static void ClearReadOnly(string path)
        {
            FileAttributes now = File.GetAttributes(path);
            if ((now & FileAttributes.ReadOnly) != 0)
            {
                File.SetAttributes(path, now & ~FileAttributes.ReadOnly);
            }
        }

        private static void ClearOldProgram(string home)
        {
            foreach (string folder in Directory.GetDirectories(home))
            {
                if (Array.IndexOf(KeptOnThePc, Path.GetFileName(folder).ToLowerInvariant()) < 0)
                {
                    DeleteFolder(folder);
                }
            }
            foreach (string file in Directory.GetFiles(home))
            {
                if (Path.GetFileName(file) != MarkerFile)
                {
                    File.Delete(file);
                }
            }
        }

        // Item by item, because Directory.Delete(folder, true) stops at a
        // read-only folder and at a link.  A link is removed, never followed:
        // what it points at is not ours.
        private static void DeleteFolder(string folder)
        {
            ClearReadOnly(folder);
            if ((File.GetAttributes(folder) & FileAttributes.ReparsePoint) == 0)
            {
                foreach (string file in Directory.GetFiles(folder))
                {
                    ClearReadOnly(file);
                    File.Delete(file);
                }
                foreach (string inner in Directory.GetDirectories(folder))
                {
                    DeleteFolder(inner);
                }
            }
            Directory.Delete(folder, false);
        }

        // ---- small helpers -----------------------------------------------

        internal static Stream Resource(string name)
        {
            Stream found = Assembly.GetExecutingAssembly().GetManifestResourceStream(name);
            if (found == null)
            {
                throw new InvalidDataException("This file is incomplete (no '" + name + "' inside it).");
            }
            return found;
        }

        private static string ReadText(string name)
        {
            using (StreamReader reader = new StreamReader(Resource(name), Encoding.UTF8))
            {
                return reader.ReadToEnd().Trim();
            }
        }

        private static string Quote(string[] args)
        {
            StringBuilder line = new StringBuilder();
            foreach (string arg in args)
            {
                if (line.Length > 0)
                {
                    line.Append(' ');
                }
                line.Append('"').Append(arg.Replace("\"", "\\\"")).Append('"');
            }
            return line.ToString();
        }

        private static void Tell(string message)
        {
            if (Quiet())
            {
                return;
            }
            MessageBox.Show(message, AppName, MessageBoxButtons.OK, MessageBoxIcon.Warning);
        }
    }

    // The "getting ready" window of the first start, in the logo's colours.
    internal sealed class Splash : Form
    {
        private static readonly Color Ink = Color.FromArgb(0x15, 0x17, 0x1C);
        private static readonly Color Track = Color.FromArgb(0x2A, 0x2D, 0x35);
        private static readonly Color Orange = Color.FromArgb(0xF2, 0x6B, 0x1D);
        private static readonly Color Cream = Color.FromArgb(0xF4, 0xF0, 0xEA);
        private static readonly Color Muted = Color.FromArgb(0x8D, 0x92, 0x9B);

        private readonly string home;
        private readonly string stamp;
        private readonly bool patient;
        private readonly float scale;
        private readonly Image logo;
        private readonly BackgroundWorker worker = new BackgroundWorker();
        private int percent;

        internal Exception Problem;

        internal Splash(string home, string stamp, bool patient)
        {
            this.home = home;
            this.stamp = stamp;
            this.patient = patient;
            using (Graphics screen = CreateGraphics())
            {
                scale = screen.DpiX / 96f;
            }
            logo = Image.FromStream(Launcher.Resource("logo"));

            Text = Launcher.AppName;
            FormBorderStyle = FormBorderStyle.None;
            StartPosition = FormStartPosition.CenterScreen;
            ClientSize = new Size(Px(460), Px(148));
            BackColor = Ink;
            DoubleBuffered = true;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); }
            catch (Exception) { /* a missing icon stops nothing */ }

            worker.WorkerReportsProgress = true;
            worker.DoWork += delegate { Launcher.Unpack(this.home, this.stamp, this.patient, worker.ReportProgress); };
            worker.ProgressChanged += delegate(object sender, ProgressChangedEventArgs e)
            {
                percent = e.ProgressPercentage;
                Invalidate();
            };
            worker.RunWorkerCompleted += delegate(object sender, RunWorkerCompletedEventArgs e)
            {
                Problem = e.Error;
                Close();
            };
            Shown += delegate { worker.RunWorkerAsync(); };
        }

        private int Px(int at96) { return (int)Math.Round(at96 * scale); }

        protected override void OnPaint(PaintEventArgs e)
        {
            Graphics g = e.Graphics;
            g.InterpolationMode = InterpolationMode.HighQualityBicubic;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.ClearTypeGridFit;

            g.DrawImage(logo, Px(28), Px(30), Px(64), Px(64));
            int left = Px(112);
            using (Font title = new Font("Segoe UI", 17f, FontStyle.Bold))
            using (Font note = new Font("Segoe UI", 9.5f))
            using (Brush cream = new SolidBrush(Cream))
            using (Brush muted = new SolidBrush(Muted))
            using (Brush track = new SolidBrush(Track))
            using (Brush orange = new SolidBrush(Orange))
            {
                g.DrawString(Launcher.AppName, title, cream, left - Px(3), Px(26));
                g.DrawString(patient ? "Installing the new version..."
                                     : "Getting ready - this happens only the first time.", note, muted,
                    left, Px(62));
                int width = ClientSize.Width - left - Px(32);
                g.FillRectangle(track, left, Px(100), width, Px(6));
                g.FillRectangle(orange, left, Px(100), width * percent / 100, Px(6));
            }
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            // Alt+F4 half way would leave half a program; it finishes first.
            if (worker.IsBusy)
            {
                e.Cancel = true;
            }
            base.OnFormClosing(e);
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing)
            {
                logo.Dispose();
                worker.Dispose();
            }
            base.Dispose(disposing);
        }
    }
}
