using System;
using System.IO;
using System.Diagnostics;
using System.Drawing;
using System.Text;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Web.Script.Serialization;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly:System.Reflection.AssemblyVersion("4.1.0.0")]
[assembly:System.Reflection.AssemblyProduct("StatFlow")]
[assembly:System.Reflection.AssemblyTitle("StatFlow 统计分析软件")]
sealed partial class Studio:Form {
    static string Root=AppDomain.CurrentDomain.BaseDirectory;
    static string Core=Path.Combine(Root,"core");
    static bool test;
    static string diagnostic=Path.Combine(Root,"desktop-check.txt");
    static readonly UTF8Encoding utf=new UTF8Encoding(false);
    readonly WebView2 view=new WebView2();
    bool busy,changed;
    Process running;
    [System.Runtime.InteropServices.DllImport("user32.dll")] static extern bool SetProcessDPIAware();
    [STAThread] static void Main(string[] args){
        SetProcessDPIAware(); Application.EnableVisualStyles(); test=Array.IndexOf(args,"--verify")>=0;
        try {Application.Run(new Studio());}catch(Exception e){Report(e.ToString());}
    }
    static void Report(string msg){
        if(test)File.WriteAllText(diagnostic,msg);
        else MessageBox.Show(msg,"StatFlow");
    }
    public Studio(){
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);Text="StatFlow 4.1   /   统计分析软件"; Width=1360; Height=900;
        WindowState=FormWindowState.Maximized; MinimumSize=new Size(980,650); BackColor=Color.FromArgb(241,245,249);
        if(test){ShowInTaskbar=false;Opacity=0;WindowState=FormWindowState.Normal;}
        view.Dock=DockStyle.Fill; Controls.Add(view); Shown+=Start;
        FormClosing+=(s,e)=>{if(changed&&!test&&MessageBox.Show("存在未保存的更改，仍要退出吗？","StatFlow",MessageBoxButtons.YesNo)!=DialogResult.Yes){e.Cancel=true;return;} Cancel();};
    }
    void Cancel(){try{if(running!=null&&!running.HasExited)running.Kill();}catch{}}
    async void Start(object o,EventArgs args){
        try{
            if(Has("--compat")){DesktopMode("已选择独立模式。");return;}
            TraceStep("WebView2 initializing");
            var timeout=new Timer(){Interval=15000};
            timeout.Tick+=(sender,evt)=>{timeout.Stop(); if(!ready)DesktopMode("嵌入窗口未就绪，进入兼容模式。");};
            timeout.Start();
            string folder=Path.Combine(test?Path.GetTempPath():Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"StatFlow",test?"Test-"+Guid.NewGuid().ToString("N"):"Profile");
            var flags=Has("--software")?new CoreWebView2EnvironmentOptions("--disable-gpu"):null;
            var env=await CoreWebView2Environment.CreateAsync(null,folder,flags);
            await view.EnsureCoreWebView2Async(env);
            if(fallback)return;
            var w=view.CoreWebView2;
            TraceStep("WebView2 "+env.BrowserVersionString+" created");
            w.ProcessFailed+=(s,e)=>{if(test)File.AppendAllText(diagnostic," PROCESS "+e.ProcessFailedKind);}; w.NavigationCompleted+=(s,e)=>{ready=e.IsSuccess;if(!ready&&!fallback)BeginInvoke(new Action(()=>DesktopMode("内嵌页面未就绪，进入兼容模式。")));if(test)File.AppendAllText(diagnostic," COMPLETE "+e.WebErrorStatus);};
            w.Settings.AreHostObjectsAllowed=false;
            w.Settings.AreDevToolsEnabled=false;
            w.Settings.IsStatusBarEnabled=false;
            w.Settings.IsWebMessageEnabled=true;
            w.NewWindowRequested+=(s,e)=>{e.Handled=true;};
            w.NavigationStarting+=(s,e)=>{if(test)File.AppendAllText(diagnostic," NAV "+e.Uri.Substring(0,Math.Min(35,e.Uri.Length)));if(e.Uri!=(test?"https://statflow.invalid/check.html":"https://statflow.invalid/StatFlow.html")&&!e.Uri.StartsWith("blob:https://statflow.invalid/"))e.Cancel=true;};
            w.WebMessageReceived+=Receive;
            string html=File.ReadAllText(Path.Combine(Root,"StatFlow.html"));
            if(test&&Has("--minimal"))html="<html><body>StatFlow<script>window.chrome.webview.postMessage('CHECK PASS minimal renderer')</script></body></html>";
            else if(test)html=html.Replace("/*DESKTOP_TEST*/",File.ReadAllText(Path.Combine(Core,"verify.js")));
            w.SetVirtualHostNameToFolderMapping("statflow.invalid",Root,CoreWebView2HostResourceAccessKind.Deny); if(test) File.WriteAllText(Path.Combine(Root,"check.html"),html,utf); w.Navigate(test?"https://statflow.invalid/check.html":"https://statflow.invalid/StatFlow.html");
        }catch(Exception e){DesktopMode("WebView2 不可用，进入兼容模式。"+e.Message);}
    }
    static string Python(string engine){
        string d=Path.Combine(Core,"python","python.exe");
        if(engine=="D")return d;
        
        string[] choices={Path.Combine(Core,"pandas","python.exe"),Environment.GetEnvironmentVariable("STATFLOW_PYTHON"),
          
          null};
        foreach(string p in choices)if(!String.IsNullOrEmpty(p)&&Path.IsPathRooted(p)&&File.Exists(p))return p;
        return d;
    }
    bool fallback=false,ready=false;
    void TraceStep(string msg){if(test)File.WriteAllText(diagnostic,msg);}
    static string Encode(object value){return new JavaScriptSerializer(){MaxJsonLength=100000000}.Serialize(value);}
    async void Receive(object sender,CoreWebView2WebMessageReceivedEventArgs ev){
        if(test)File.AppendAllText(diagnostic," SRC "+ev.Source.Substring(0,Math.Min(30,ev.Source.Length))); if(fallback||ev.Source!=(test?"https://statflow.invalid/check.html":"https://statflow.invalid/StatFlow.html"))return;
        string cmd=ev.TryGetWebMessageAsString();
        if(test&&cmd.StartsWith("CHECK ")){Report(cmd.Substring(6));Close();return;}
        if(cmd=="DIRTY"||cmd=="SAVED"){changed=cmd=="DIRTY";return;}
        if(cmd.StartsWith("SAVE ")){BeginInvoke(new Action(()=>SaveNative(cmd)));return;}
        if(cmd=="CANCEL"){Cancel();return;}
        string[] q=cmd.Split(new char[]{'\n'},2);
        string id=q[0].Split(' ')[0];
        if(busy)return;
        busy=true;
        string result;
        try{result=await Task.Run(()=>Read(q));}
        catch(Exception ex){result=Encode(new {ok=false,error=ex.Message});}
        finally{busy=false;}
        if(!IsDisposed)view.CoreWebView2.PostWebMessageAsJson("{\"id\":"+Encode(id)+",\"value\":"+result+"}");
    }
    string Read(string[] q){
        string[] a=q[0].Split(' ');
        if(a.Length!=6||q.Length!=2||a[1].Length!=1||!"ABCDEF".Contains(a[1])||q[1].Length>16000000)throw new Exception("读取请求无效");
        string mode=a[5]=="apply"?"apply":"test";
        string command=a[1]+" "+int.Parse(a[2])+" "+int.Parse(a[3])+" "+int.Parse(a[4])+" "+mode;
        string dir=Path.Combine(Path.GetTempPath(),"StatFlow_"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(dir);
        try{
            File.WriteAllText(Path.Combine(dir,"input.csv"),q[1],utf);
            var info=new ProcessStartInfo(Path.Combine(Core,"Reader.exe"),command);
            info.WorkingDirectory=dir;info.CreateNoWindow=true;info.UseShellExecute=false;
            info.EnvironmentVariables["STATFLOW_PYTHON"]=Python(a[1]);
            info.EnvironmentVariables["STATFLOW_PYTHON_WORKER"]=Path.Combine(Core,"statflow_worker.py");
            info.EnvironmentVariables["PYTHONNOUSERSITE"]="1";info.EnvironmentVariables["PYTHONDONTWRITEBYTECODE"]="1";
            info.EnvironmentVariables["PYTHONUTF8"]="1";
            using(Process p=Process.Start(info)){
                running=p;
                if(!p.WaitForExit(90000)){p.Kill();throw new Exception("单次读取超时");}
                if(p.ExitCode!=0)throw new Exception("已取消或引擎异常停止");
            }
            string data=File.ReadAllText(Path.Combine(dir,"result.json"));
            string rows=Path.Combine(dir,"rows.json");
            if(mode=="apply"&&File.Exists(rows))data=data.TrimEnd().TrimEndOne()+",\"rows\":"+File.ReadAllText(rows)+"}";
            return data;
        }finally{running=null;try{Directory.Delete(dir,true);}catch(IOException){}}
    }
}
static class Helpers{public static string TrimEndOne(this string s){return s.Substring(0,s.Length-1);}}







