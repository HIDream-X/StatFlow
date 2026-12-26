using System;
using System.IO;
using System.Windows.Forms;
using System.Threading.Tasks;

sealed partial class Studio {
    string savingKey, savingPath;
    DateTime savingStamp;
    async void SaveNative(string message){
        string[] parts=message.Split(new[]{'\n'},3);
        string[] cmd=parts[0].Substring(5).Split(' ');string token=cmd[0];
        bool ok=false;string error=null;
        try{
            if(parts.Length!=3||parts[2].Length>50000000)throw new IOException("项目超过容量限制。");
            if(cmd.Length==2&&!String.IsNullOrEmpty(savingKey)&&cmd[1]==savingKey&&File.Exists(savingPath)&&File.GetLastWriteTimeUtc(savingPath)==savingStamp){
                string target=savingPath;
                await Task.Run(()=>WriteProject(target,parts[2]));ok=true;
            }else using(var dlg=new SaveFileDialog{FileName=Path.GetFileName(parts[1]),Filter="StatFlow 项目|*.statflow",AddExtension=true,DefaultExt="statflow",OverwritePrompt=true}){
                if(dlg.ShowDialog(this)==DialogResult.OK){
                    string path=dlg.FileName;
                    if(!path.EndsWith(".statflow",StringComparison.OrdinalIgnoreCase))throw new IOException("请保存为 .statflow 项目。");
                    await Task.Run(()=>WriteProject(path,parts[2]));savingPath=path;ok=true;
                }
            }
        if(ok){savingKey=Guid.NewGuid().ToString("N");savingStamp=File.GetLastWriteTimeUtc(savingPath);}
        }catch(Exception ex){error=ex.Message;}
        if(!IsDisposed)view.CoreWebView2.PostWebMessageAsJson(Encode(new{save=token,ok=ok,key=ok?savingKey:null,error=error}));
    }
    static void WriteProject(string path,string text){
        string temp=Path.Combine(Path.GetDirectoryName(path),".sf-"+Guid.NewGuid().ToString("N")+".tmp");
        try{
            File.WriteAllText(temp,text,utf);
            if(File.Exists(path))File.Replace(temp,path,null);
            else File.Move(temp,path);
        }finally{if(File.Exists(temp))File.Delete(temp);}
    }
}
