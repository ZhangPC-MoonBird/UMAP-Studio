using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal sealed class StudioWindow : Form
{
    readonly Process child;
    readonly StringBuilder errors;
    readonly WebView2 view = new WebView2();
    readonly Label splash = new Label();
    readonly string folder = Path.Combine(Environment.GetFolderPath(
        Environment.SpecialFolder.LocalApplicationData), "UMAP Studio");
    bool started, stopping, ready;
    string origin, token;

    internal StudioWindow(Process process, StringBuilder log)
    {
        child = process;
        errors = log;
        Text = "UMAP Studio";
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        StartPosition = FormStartPosition.CenterScreen;
        AutoScaleMode = AutoScaleMode.None;
        BackColor = Color.White;
        Rectangle work = Screen.FromPoint(Cursor.Position).WorkingArea;
        int w = Math.Min(1500, work.Width - 90);
        int h = Math.Min(960, work.Height - 110);
        ClientSize = new Size(w, h);
        MinimumSize = new Size(820, 570);
        if (w < 1230 || h < 760) WindowState = FormWindowState.Maximized;
#if WINDOW_CHECK
        folder = WindowCheck.Output;
        child.StartInfo.EnvironmentVariables["LOCALAPPDATA"] = folder;
        if (WindowCheck.TestChild)
            child.StartInfo.EnvironmentVariables["STUDIO_TEST_CHILD"] = "1";
        WindowState = FormWindowState.Normal;
        StartPosition = FormStartPosition.Manual;
        Location = new Point(-8000,-8000);
        ShowInTaskbar=false;
        ClientSize = new Size(1500,955);
#endif
        splash.Text = "UMAP Studio\r\n\r\n"+Launcher.T("正在载入本地绘图环境…","Loading the local plotting environment…");
        splash.Font = new Font("Microsoft YaHei UI", 13);
        splash.TextAlign = ContentAlignment.MiddleCenter;
        splash.ForeColor = Color.FromArgb(9,125,118);
        splash.Dock = DockStyle.Fill;
        view.Dock = DockStyle.Fill;
        Controls.Add(view);
        Controls.Add(splash);
        splash.BringToFront();
        Shown += LoadStudio;
        FormClosing += StopStudio;
    }

    async Task<string> StartService()
    {
        child.Start();
        started = true;
        child.BeginErrorReadLine();
        string line;
        while ((line = await child.StandardOutput.ReadLineAsync()) != null)
        {
            if (line.StartsWith("http://127.0.0.1:", StringComparison.Ordinal))
            {
                Uri address = new Uri(line.Trim());
                if (!address.IsLoopback || address.Host != "127.0.0.1" || address.Fragment.Length < 2)
                    throw new Exception(Launcher.T("无效的本地服务地址。","Invalid local service address."));
                origin = address.GetLeftPart(UriPartial.Authority);
                token = address.Fragment.Substring(1);
                return address.AbsoluteUri;
            }
        }
        throw new Exception(Launcher.T("本地服务启动失败。请确认已完整解压软件包。","Local service failed to start. Extract the entire archive.")+"\n" + errors);
    }

    async void LoadStudio(object sender, EventArgs args)
    {
        try
        {
            string path = Path.Combine(AppDomain.CurrentDomain.BaseDirectory, "app", "windows");
            CoreWebView2Environment.SetLoaderDllFolderPath(path);
            Task<string> address = StartService();
            CoreWebView2Environment env = await CoreWebView2Environment.CreateAsync(
                null, Path.Combine(folder,"WebView2"));
            if (stopping) return;
            await view.EnsureCoreWebView2Async(env);
            if (stopping) return;
            string url = await address;
            if (stopping) return;
            CoreWebView2 core = view.CoreWebView2;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.Settings.AreDefaultContextMenusEnabled = false;
            core.Settings.IsZoomControlEnabled = false;
            core.Settings.IsSwipeNavigationEnabled = false;
            core.Settings.IsGeneralAutofillEnabled = false;
            core.Settings.IsPasswordAutosaveEnabled = false;
            core.Settings.IsWebMessageEnabled = false;
            core.Settings.AreHostObjectsAllowed = false;
            core.NavigationStarting += (o, e) => {
                if (!e.Uri.StartsWith(origin+"/",StringComparison.Ordinal) &&
                    !e.Uri.StartsWith("blob:"+origin+"/",StringComparison.Ordinal)) e.Cancel=true;
            };
            core.NewWindowRequested += (o,e) => { e.Handled = true; };
            core.PermissionRequested += (o,e) => { e.State = CoreWebView2PermissionState.Deny; };
            core.NavigationCompleted += (o,e) => {
                if (stopping) return;
                if (e.IsSuccess) { ready=true; splash.Visible=false; view.Focus(); }
                else if (!ready) { splash.Text = Launcher.T("未能连接本地绘图服务。请关闭窗口后重试。","Unable to connect to the local service. Close the window and try again."); }
            };
            core.Navigate(url);
            WatchService();
#if WINDOW_CHECK
            await WindowCheck.Run(this, view);
#endif
        }
        catch (Exception e)
        {
            if (!stopping)
            {
                string message = Launcher.T("无法打开桌面窗口，请确认已安装 Microsoft Edge WebView2 运行时，并检查文件是否解压完整。","The desktop window could not open. Check that Microsoft Edge WebView2 Runtime is installed and the archive is fully extracted.")+"\n\n"+e.Message;
#if WINDOW_CHECK
                WindowCheck.Failed(message);
#else
                MessageBox.Show(this,message,Text,MessageBoxButtons.OK,MessageBoxIcon.Error);
#endif
                Close();
            }
        }
    }

    async void WatchService()
    {
        try
        {
            await child.StandardOutput.ReadToEndAsync();
            await Task.Run(() => child.WaitForExit());
            if (IsDisposed || stopping) return;
            if (child.ExitCode != 0)
                MessageBox.Show(this,Launcher.T("本地绘图服务意外退出。","The local plotting service stopped unexpectedly.")+"\n"+errors.ToString(),Text,
                    MessageBoxButtons.OK,MessageBoxIcon.Error);
            Close();
        }
        catch (InvalidOperationException) { }
        catch (IOException) { }
    }

    void Shutdown()
    {
        if (!started || child.HasExited) return;
        if (token != null)
        {
            try
            {
                var request = (HttpWebRequest)WebRequest.Create(origin + "/quit");
                request.Proxy = null;
                request.Method = "POST";
                request.Headers["X-Studio"] = token;
                request.ContentType = "application/json";
                request.Timeout = 2000;
                request.ContentLength = 2;
                using (var output = request.GetRequestStream())
                    output.Write(new byte[] { 123,125 },0,2);
                using (var response = request.GetResponse()) { }
            }
            catch (WebException) { }
            catch (IOException) { }
        }
        if (!child.WaitForExit(token == null ? 200 : 6000))
        {
            child.Kill();
            child.WaitForExit(2000);
        }
    }

    void StopStudio(object sender, FormClosingEventArgs args)
    {
        if (stopping) return;
        stopping = true;
        Hide();
        view.Dispose();
        try { Shutdown(); }
        catch (InvalidOperationException) { }
        catch (System.ComponentModel.Win32Exception) { }
    }
}
