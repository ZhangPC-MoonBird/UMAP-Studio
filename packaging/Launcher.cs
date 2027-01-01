// Local Windows GUI entry point. No shell or PATH search is used to start Python.
using System;
using System.Diagnostics;
using System.IO;
using System.Reflection;
using System.Text;
using System.Windows.Forms;
using System.Runtime.InteropServices;

[assembly: AssemblyTitle("UMAP Studio")]
[assembly: AssemblyDescription("UMAP Studio · Single-cell and spatial visualization")]
[assembly: AssemblyProduct("UMAP Studio")]
[assembly: AssemblyVersion("1.4.0.0")]
[assembly: AssemblyFileVersion("1.4.0.0")]

internal static class Launcher
{
    private static readonly UTF8Encoding Utf8 = new UTF8Encoding(false);
    internal static string T(string zh, string en)
    {
        string lang = System.Globalization.CultureInfo.CurrentUICulture.TwoLetterISOLanguageName;
        string file = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                                    "UMAP Studio", "language.txt");
        try { if (File.Exists(file)) lang = File.ReadAllText(file).Trim(); }
        catch (IOException) { }
        catch (UnauthorizedAccessException) { }
        return lang == "zh" ? zh : en;
    }
    [DllImport("user32.dll")]
    private static extern bool SetProcessDpiAwarenessContext(IntPtr mode);

    // Full paths to files cannot contain double quotes or end in a slash.
    private static string QuoteFile(string path)
    {
        if (path.IndexOf('"') >= 0 || path.EndsWith("\\") || path.EndsWith("/"))
            throw new ArgumentException(T("请指定有效的文件路径。","Choose a valid file path."));
        return "\"" + path + "\"";
    }

    private static StreamWriter Writer(Stream stream)
    {
        return new StreamWriter(stream, Utf8) { AutoFlush = true };
    }

    [STAThread]
    private static int Main(string[] args)
    {
        bool headless = Array.IndexOf(args, "--no-browser") >= 0;
        try
        {
            string root = AppDomain.CurrentDomain.BaseDirectory;
            string app = Path.Combine(root, "app");
            string script = Path.Combine(app, "bootstrap.py");
            string python = Path.Combine(root, @"runtime\python\python.exe");
            if (!File.Exists(script) || !File.Exists(python))
                throw new FileNotFoundException(
                    T("未找到随附的 Python 或启动脚本。请完整解压便携包，保留 app 和 runtime 文件夹。",
                      "Python or the startup script is missing. Extract the entire archive, including app and runtime."));
            string command = "-I -B -X utf8 " + QuoteFile(script);
            foreach (string arg in args)
            {
                if (arg == "--no-browser") continue;
                string input = Path.GetFullPath(arg);
                string ext = Path.GetExtension(input).ToLowerInvariant();
                if (ext != ".rds" && ext != ".h5ad")
                    throw new ArgumentException(T("请拖入 .rds 或 .h5ad 文件。","Drop .rds or .h5ad files here."));
                if (!File.Exists(input))
                    throw new FileNotFoundException(T("无法访问文件，请检查路径和权限。","Cannot access the file. Check its path and permissions.")+"\n"+input);
                command += " " + QuoteFile(input);
            }
            command += " --no-browser";
            var start = new ProcessStartInfo(python, command)
            {
                WorkingDirectory = app,
                UseShellExecute = false,
                CreateNoWindow = true,
                RedirectStandardOutput = true,
                RedirectStandardError = true,
                StandardOutputEncoding = Utf8,
                StandardErrorEncoding = Utf8
            };

            using (var child = new Process { StartInfo = start })
            using (var output = headless ? Writer(Console.OpenStandardOutput()) : null)
            {
                var errors = new StringBuilder();
                child.ErrorDataReceived += delegate(object sender, DataReceivedEventArgs e)
                {
                    if (e.Data == null) return;
                    errors.AppendLine(e.Data);
                    if (errors.Length > 1800) errors.Remove(0, errors.Length - 1800);
                };
                if (!headless)
                {
                    try { SetProcessDpiAwarenessContext(new IntPtr(-4)); }
                    catch (EntryPointNotFoundException) { }
                    Application.EnableVisualStyles();
                    Application.SetCompatibleTextRenderingDefault(false);
                    using (var window = new StudioWindow(child, errors))
                        Application.Run(window);
                    return 0;
                }
                child.Start();
                child.BeginErrorReadLine();
                string line;
                while ((line = child.StandardOutput.ReadLine()) != null)
                    if (output != null) output.WriteLine(line);
                child.WaitForExit();
                if (child.ExitCode != 0)
                    throw new InvalidOperationException(
                        T("程序未能正常运行，请检查解压目录和数据文件。","Startup failed. Check the extracted files and dataset.")+"\n\n" +
                        (errors.Length > 0 ? errors.ToString().Trim() : T("退出代码 ","Exit code ") + child.ExitCode));
                return 0;
            }
        }
        catch (Exception ex)
        {
            if (headless)
            {
                using (var log = Writer(Console.OpenStandardError())) log.WriteLine(ex.Message);
            }
            else
            {
                MessageBox.Show(ex.Message, "UMAP Studio", MessageBoxButtons.OK, MessageBoxIcon.Error);
            }
            return 1;
        }
    }
}
