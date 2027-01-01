#if WINDOW_CHECK
using System;
using System.IO;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

internal static class WindowCheck
{
    internal static readonly string Output = Environment.GetEnvironmentVariable("STUDIO_TEST_PATH");
    internal static readonly bool TestChild = Environment.GetEnvironmentVariable("STUDIO_TEST_WINDOWS")=="yes";
    private static readonly string FileName = Path.Combine(Output,"result.txt");
    private static WebView2 ui;
    internal static void Failed(string message) { Note("ERROR "+message); }
    private static void Note(string message) { File.AppendAllText(FileName, message+"\r\n",Encoding.UTF8); }
    private static async Task Wait(string condition)
    {
        for (int i = 0; i < 1100; ++i)
        {
            if (await ui.ExecuteScriptAsync("Boolean("+condition+")") == "true") return;
            await Task.Delay(100);
        }
        throw new Exception("Timeout "+condition+" "+await ui.ExecuteScriptAsync("document.body.innerText.slice(-400)"));
    }
    private static async Task Click(string selector)
    {
        string item = "document.querySelector('"+selector+"')";
        await Wait(item+" && !"+item+".disabled");
        await ui.ExecuteScriptAsync(item+".click()");
        await Task.Delay(330);
    }
    private static async Task Capture(string name)
    {
        await Task.Delay(420);
        using (var f=File.Create(Path.Combine(Output,name+".png")))
            await ui.CoreWebView2.CapturePreviewAsync(CoreWebView2CapturePreviewImageFormat.Png,f);
        Note(name+" "+await ui.ExecuteScriptAsync("[innerWidth,innerHeight,devicePixelRatio,document.querySelector('#plotName').innerText]"));
    }
    public static async Task Run(Form window, WebView2 browser)
    {
        ui=browser;
        if (TestChild && Environment.GetEnvironmentVariable("STUDIO_TEST_CHILD")=="1")
        {
            await Wait("document.querySelector('#graph') && document.querySelector('#graph').naturalWidth > 0");
            Note("Child window: "+await ui.ExecuteScriptAsync("document.getElementById('filename').textContent"));
            await Click("#plus");
            await Wait("document.getElementById('zoom').innerText === '130%'");
            File.WriteAllText(Path.Combine(Output,"second.ok"),"PASS");
            window.Close();
            return;
        }
        ui.CoreWebView2.DownloadStarting+=(o,e)=>{
            e.ResultFilePath=Path.Combine(Output,"plot.pdf");
            e.Handled=true;
        };
        await Wait("document.querySelector('#save') && !document.querySelector('#save').disabled");
        if (Environment.GetEnvironmentVariable("STUDIO_TOUR_TEST")=="yes")
        {
            await Wait("document.querySelector('#tourStart') && document.querySelector('#tourStart').getBoundingClientRect().width>0");
            await Capture("welcome");
            await Click("#tourStart");
            for(int i=1;i<=13;++i) {
                await Wait("document.querySelector('#tourNext') && document.querySelector('#tourNext').getBoundingClientRect().width>0");
                await Wait("!document.querySelector('#save').disabled");
                await Task.Delay(470);
                Note("Step "+i+": "+await ui.ExecuteScriptAsync("document.querySelector('#tourTitle').innerText"));
                if(i==2 || i==3 || i==7 || i==8 || i==13) await Capture("step"+i);
                await Click("#tourNext");
            }
            await Wait("!document.querySelector('#tourNext') || !document.querySelector('#tourNext').getBoundingClientRect().width");
            await Wait("!document.querySelector('#save').disabled");
            await Click("#help");await Click("#tourReplay");await Task.Delay(450);
            await Wait("document.querySelector('#tourExit') && document.querySelector('#tourExit').getBoundingClientRect().width>0");
            await Click("#tourExit");await Wait("!document.querySelector('#save').disabled");
        }
        await Capture("desktop");
        if (TestChild)
        {
            await Click("#popout");
            var signal = Path.Combine(Output,"second.ok");
            for (int j=0;j<850 && !File.Exists(signal);j++) await Task.Delay(100);
            if(!File.Exists(signal))throw new Exception("Missing second window");
            await Wait("document.querySelector('#zoom').innerText==='100%'");
            await Click("#open");await Click("#demo");
            await Wait("document.querySelectorAll('.documentTab').length===2 && !document.querySelector('article .busy:not([hidden])')");
            await Task.Delay(2400);await Capture("multiple");
            await Click(".secondary .docTitle button");
            await Wait("!document.getElementById('save').disabled");
            await Click("#docTabs .selected .closeTab");
            await Wait("document.querySelectorAll('.documentTab').length===1 && !document.getElementById('save').disabled");
            Note("PASS independent windows and simultaneous objects");
        }
        await Click("#save");
        for(int j=0;j<450 && (!File.Exists(Path.Combine(Output,"plot.pdf")) ||
            new FileInfo(Path.Combine(Output,"plot.pdf")).Length<5000);j++) await Task.Delay(100);
        if (!File.Exists(Path.Combine(Output,"plot.pdf"))) throw new Exception("No PDF");
        Note("Download size "+new FileInfo(Path.Combine(Output,"plot.pdf")).Length);
        await Click("[data-view=feature]");await Wait("!document.querySelector('#save').disabled");await Capture("desktopFeature");
        await Click("[data-view=violin]");await Wait("!document.querySelector('#save').disabled");await Capture("desktopViolin");
        Note("PASS");
        window.Close();
    }
}
#endif
