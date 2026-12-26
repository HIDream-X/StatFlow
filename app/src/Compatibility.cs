using System;
using System.IO;
using System.Text;
using System.Drawing;
using System.Diagnostics;
using System.Threading.Tasks;
using System.Windows.Forms;
using System.Web.Script.Serialization;
using System.Collections.Generic;
sealed partial class Studio {
    static bool Has(string argument){return Array.IndexOf(Environment.GetCommandLineArgs(),argument)>=0;}
    static string EngineProject(string json,string title,string e){
        var parser=new JavaScriptSerializer(){MaxJsonLength=100000000};
        var payload=parser.Deserialize<Dictionary<string,object>>(json);
        if(!(bool)payload["ok"])throw new IOException(Convert.ToString(payload["error"]));
        if((string)payload["engine"]!=e||!payload.ContainsKey("rows"))throw new IOException("读取结果不完整");
        return parser.Serialize(new {format="statflow-import-1",name=title,rows=payload["rows"],engine=e});
    }
    string ConvertCsv(string raw,string title,string e){
        if(e=="A"&&raw.Contains("\""))throw new IOException("原生流式不支持带引号字段，请改用自动。");
        return EngineProject(Read(new[]{"local "+e+" 2 20 50000 apply",raw}),title,e);
    }
    void CheckCore(){
        try {
            var parser=new JavaScriptSerializer();
            string report="";
            foreach(char e in "ABCDEF"){
                var json=ConvertCsv("编号,城市,分数\r\n001,北京,5\r\n002,南京,2\r\n","test.csv",e.ToString());
                var obj=parser.Deserialize<Dictionary<string,object>>(json);
                if(parser.Serialize(obj["rows"])!="[[\"编号\",\"城市\",\"分数\"],[\"001\",\"北京\",\"5\"],[\"002\",\"南京\",\"2\"]]")throw new Exception("字段差异 "+e);
                report+=e;
            }
            var source=File.ReadAllText(Path.Combine(Core,"survey.csv"),utf);
            var project=ConvertCsv(source,"survey.csv","C");
            string saved=Path.Combine(Root,"verified.statflow");
            WriteProject(saved,project);
            WriteProject(saved,project);
            if(File.ReadAllText(saved,utf)!=project)throw new IOException("保存校验失败");
            Report("PASS desktop host -> Reader.exe -> project "+report+" UTF8, row order, leading zeros, sample C");
        }catch(Exception ex){Report("FAIL "+ex.Message);}
    }
    void DesktopMode(string detail){
        if(fallback||IsDisposed)return;
        fallback=true;
        if(test&&!Has("--compat")){File.AppendAllText(diagnostic," WebView2 unavailable: "+detail);Close();return;}
        if(test){BeginInvoke(new Action(async delegate{await Task.Run((Action)CheckCore);Close();}));return;}
        view.Visible=false;WindowState=FormWindowState.Normal;MinimumSize=new Size(590,350);ClientSize=new Size(670,370);
        Font=new Font("Microsoft YaHei UI",10);BackColor=Color.White;Text="StatFlow · 本机兼容模式";
        var layout=new FlowLayoutPanel{Dock=DockStyle.Fill,FlowDirection=FlowDirection.TopDown,Padding=new Padding(25),AutoScroll=true,WrapContents=false};
        Controls.Add(layout);layout.BringToFront();
        var title=new Label{Text="StatFlow   /   兼容模式",AutoSize=true,ForeColor=Color.FromArgb(22,90,198),Font=new Font(Font.FontFamily,16,FontStyle.Bold)};
        var caption=new Label{Text="内嵌窗口未启动。可以直接打开独立工作台，或先用本机读取器将 CSV 转成项目文件。",AutoSize=true,MaximumSize=new Size(540,0),Padding=new Padding(0,10,0,10)};
        var open=new Button{Text="打开独立工作台",AutoSize=true,BackColor=Color.FromArgb(22,96,201),ForeColor=Color.White,FlatStyle=FlatStyle.Flat,Padding=new Padding(12,4,12,4)};
        var row=new FlowLayoutPanel{AutoSize=true};
        var select=new ComboBox{Width=235,DropDownStyle=ComboBoxStyle.DropDownList};
        select.Items.AddRange(new object[]{"自动选择","A  原生流式","B  同步解析","C  并行解析","D  Python csv","E  pandas 全量","F  pandas 分块"});select.SelectedIndex=0;
        var run=new Button{Text="CSV 转为项目…",AutoSize=true};
        var status=new Label{Text="支持 10 MB 以内的 UTF-8 CSV。项目含全部原始数据，请妥善保存。",AutoSize=true,MaximumSize=new Size(540,0)};
        row.Controls.AddRange(new Control[]{select,run});
        layout.Controls.AddRange(new Control[]{title,caption,open,new Label{Text="本机读取器",AutoSize=true,Padding=new Padding(0,14,0,0)},row,status});
        open.Click+=(s,e)=>{try{Process.Start(new ProcessStartInfo(Path.Combine(Root,"StatFlow.html")){UseShellExecute=true});}catch{status.Text="请使用浏览器打开同目录下的 StatFlow.html。";}};
        run.Click+=async (s,e)=>{
            using(var file=new OpenFileDialog{Filter="UTF-8 CSV|*.csv"}){
                if(file.ShowDialog()!=DialogResult.OK)return;
                string src=file.FileName,engine=select.SelectedIndex==0?"C":"ABCDEF"[select.SelectedIndex-1].ToString();
                run.Enabled=false;status.Text="正在读取…";
                try{
                    if(new FileInfo(src).Length>10000000)throw new IOException("文件超过 10 MB。");
                    string data=await Task.Run(()=>ConvertCsv(File.ReadAllText(src,new UTF8Encoding(false,true)),Path.GetFileName(src),engine));
                    if(IsDisposed)return;
                    using(var target=new SaveFileDialog{Filter="StatFlow 项目|*.statflow",FileName=Path.GetFileNameWithoutExtension(src)+".statflow",OverwritePrompt=true}){
                        if(target.ShowDialog()!=DialogResult.OK){status.Text="已取消保存。";return;}
                        if(!target.FileName.EndsWith(".statflow",StringComparison.OrdinalIgnoreCase))throw new IOException("请使用 .statflow 扩展名");
                        WriteProject(target.FileName,data);
                        status.Text="项目已保存。在独立工作台中点击“打开项目”或拖入刚保存的 .statflow 文件。";
                    }
                }catch(Exception ex){if(!IsDisposed)status.Text="读取失败。"+ex.Message;}finally{if(!IsDisposed)run.Enabled=true;}
            }
        };
    }
}
