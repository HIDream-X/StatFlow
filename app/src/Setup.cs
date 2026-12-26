using System;
using System.Windows.Forms;
using System.Drawing;
using System.IO;
using System.Security.Cryptography;
using System.Reflection;
using System.Threading.Tasks;
using System.Diagnostics;
using System.Text;
[assembly: AssemblyVersion("4.1.0.0")]
[assembly: AssemblyProduct("StatFlow")]
class Setup:Form {
    static string root=AppDomain.CurrentDomain.BaseDirectory;
    static string dest=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),"Programs","StatFlow 4.1");
    static string exe=Path.Combine(dest,"StatFlow.exe");
    bool running;
    [STAThread] static int Main(string[] args){
        if(args.Length==1&&args[0]=="--check-bundle"){
            try{CopyFiles(null,null);return 0;}catch{return 1;}
        }
        if(args.Length==1&&args[0]=="--verify-copy"){
            string folder=Path.Combine(Path.GetTempPath(),"StatFlow-Check-"+Guid.NewGuid().ToString("N"));
            try{CopyFiles(folder,null);return 0;}catch{return 1;}
            finally{if(Directory.Exists(folder))Directory.Delete(folder,true);}
        }
        Application.EnableVisualStyles();Application.Run(new Setup());return 0;
    }
    static void CopyFiles(string folder,IProgress<int> progress){
        string[] lines;
        using(var input=new StreamReader(Assembly.GetExecutingAssembly().GetManifestResourceStream("manifest"),Encoding.UTF8))
            lines=input.ReadToEnd().Split(new[]{'\n'},StringSplitOptions.RemoveEmptyEntries);
        int n=0,last=-1;
        using(var hash=SHA256.Create()){
            foreach(string line in lines){
                string file=line.Substring(65).TrimEnd('\r');
                string path=Path.Combine(root,file);
                if(folder!=null){
                    string into=Path.Combine(folder,file);
                    Directory.CreateDirectory(Path.GetDirectoryName(into));
                    File.Copy(path,into,false);path=into;
                }
                using(var f=File.OpenRead(path)){
                    if(BitConverter.ToString(hash.ComputeHash(f)).Replace("-","")!=line.Substring(0,64))
                        throw new IOException("文件校验不一致，请重新完整解压。 "+file);
                }
                int v=(++n)*100/lines.Length;
                if(progress!=null&&v!=last){progress.Report(v);last=v;}
            }
        }
    }
    public Setup(){
        Text="StatFlow 4.1   ·   安装";StartPosition=FormStartPosition.CenterScreen;
        Icon=Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Font=new Font("Microsoft YaHei UI",10);AutoScaleMode=AutoScaleMode.Font;
        BackColor=Color.White;ClientSize=new Size(580,360);FormBorderStyle=FormBorderStyle.FixedDialog;MaximizeBox=false;
        var title=new Label{Text="StatFlow   4.0",Font=new Font(Font.FontFamily,23,FontStyle.Bold),ForeColor=Color.FromArgb(20,76,166),AutoSize=true,Left=28,Top=22};
        var msg=new Label{Text="统计分析软件    /    Windows x64\r\n\r\n为当前用户安装，保留其他版本。无需安装也可直接运行同目录的 StatFlow.exe。",Left=30,Top=83,Width=510,Height=79};
        var path=new TextBox{Text=dest,Left=30,Top=167,Width=516,ReadOnly=true};
        var link=new CheckBox{Text="在桌面创建快捷方式",Checked=true,Left=29,Top=205,AutoSize=true};
        var progress=new ProgressBar{Top=249,Width=516,Left=30,Height=7};
        var state=new Label{Top=274,Left=30,Width=378,Height=78,Text="先解压整个软件包，再启动安装。"};
        var run=new Button{Text="开始安装",Width=120,Height=42,Left=426,Top=275,BackColor=Color.FromArgb(24,94,204),ForeColor=Color.White,FlatStyle=FlatStyle.Flat};
        FormClosing+=(s,e)=>{if(running)e.Cancel=true;};
        Controls.AddRange(new Control[]{title,msg,path,link,progress,state,run});
        bool finished=false;
        run.Click+=async (s,e)=>{
            if(finished){try{Process.Start(exe);Close();}catch(Exception x){MessageBox.Show(x.Message);}return;}
            if(Directory.Exists(dest)){MessageBox.Show("安装目录已存在，不会覆盖。请打开该目录，或直接运行解压版。");return;}
            run.Enabled=link.Enabled=false;running=true;
            string stage=dest+"-"+Guid.NewGuid().ToString("N");
            try{
                state.Text="正在复制并校验应用文件…";
                var pg=new Progress<int>(v=>progress.Value=v);
                await Task.Run(()=>CopyFiles(stage,pg));
                Directory.Move(stage,dest);
                finished=true;state.Text="已安装。项目请另存到个人文档目录。";run.Text="打开软件";
                if(link.Checked){
                    try{
                        string lnk=Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory),"StatFlow 4.1.lnk");
                        if(File.Exists(lnk))throw new IOException();
                        dynamic shell=Activator.CreateInstance(Type.GetTypeFromProgID("WScript.Shell"));
                        dynamic file=shell.CreateShortcut(lnk);file.TargetPath=exe;file.WorkingDirectory=dest;file.IconLocation=exe+",0";file.Save();
                    }catch{state.Text="已安装。快捷方式已存在或不可创建，可从安装目录运行。";}
                }
            }catch(Exception ex){
                state.Text="未完成安装，原目录保留。";MessageBox.Show(ex.Message);
                try{if(Directory.Exists(stage))Directory.Delete(stage,true);}catch{}
            }finally{running=false;run.Enabled=true;link.Enabled=!finished;}
        };
    }
}
