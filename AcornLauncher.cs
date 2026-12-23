using System;
using System.IO;
using System.Diagnostics;
using System.Windows.Forms;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Threading;

[assembly: AssemblyTitle("Acorn")]
[assembly: AssemblyDescription("Acorn Development Notebook")]
[assembly: AssemblyCompany("Nordkalla")]
[assembly: AssemblyProduct("Acorn")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: AssemblyFileVersion("1.0.0.0")]

internal static class Program
{
    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    private static extern int SetCurrentProcessExplicitAppUserModelID(
        string appID
    );

    [STAThread]
    private static void Main()
    {
        SetCurrentProcessExplicitAppUserModelID(
            "Nordkalla.Acorn.Notebook"
        );

        bool created;

        using (Mutex mutex = new Mutex(
            true,
            @"Local\AcornDevelopmentNotebook",
            out created))
        {
            if (!created)
            {
                return;
            }

            try
            {
                string root = AppDomain.CurrentDomain.BaseDirectory;

                string python = Path.Combine(
                    root,
                    @".venv-windows\Scripts\pythonw.exe"
                );

                string script = Path.Combine(
                    root,
                    "acorn.pyw"
                );

                if (!File.Exists(python))
                    throw new FileNotFoundException(
                        "Acorn's Python environment is missing.",
                        python
                    );

                if (!File.Exists(script))
                    throw new FileNotFoundException(
                        "Acorn's application files are missing.",
                        script
                    );

                ProcessStartInfo start = new ProcessStartInfo();

                start.FileName = python;
                start.Arguments = "\"" + script + "\"";
                start.WorkingDirectory = root;
                start.UseShellExecute = false;
                start.CreateNoWindow = true;

                using (Process process = Process.Start(start))
                {
                    process.WaitForExit();

                    if (process.ExitCode != 0)
                    {
                        MessageBox.Show(
                            "Acorn exited unexpectedly. "
                            + "Use the terminal launcher for diagnostics.",
                            "Acorn",
                            MessageBoxButtons.OK,
                            MessageBoxIcon.Warning
                        );
                    }
                }
            }
            catch (Exception error)
            {
                MessageBox.Show(
                    error.Message,
                    "Acorn could not start",
                    MessageBoxButtons.OK,
                    MessageBoxIcon.Error
                );
            }
        }
    }
}
