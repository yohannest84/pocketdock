using System;
using System.IO;
using System.IO.Compression;
using System.Threading.Tasks;
using System.Net;
using System.Drawing;
using System.Security.Cryptography;
using System.Windows.Forms;

internal static class MirrorSetup {
    private const string Source = "https://github.com/Genymobile/scrcpy/releases/download/v5.1/scrcpy-win64-v5.1.zip";
    private const string Expected = "c605b06a5875f54dcceecc499dcee0eca0e3102ecfacf738660c12dbcbdc78d4";
    private static bool Complete(string dir) {
        return File.Exists(Path.Combine(dir,"scrcpy.exe")) && File.Exists(Path.Combine(dir,"adb.exe"))
            && File.Exists(Path.Combine(dir,"scrcpy-server"));
    }
    static async Task Fetch(string target) {
        string name=Path.GetFileName(target);
        string dir=Path.Combine(Path.GetDirectoryName(target),"download-"+Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(dir);
        try {
            string archive=Path.Combine(dir,"scrcpy.zip");
            using(var wc=new WebClient()) {
                wc.Headers[HttpRequestHeader.UserAgent]="PocketDock";
                await wc.DownloadFileTaskAsync(new Uri(Source),archive);
            }
            await Task.Run(delegate {
                using(var sha=SHA256.Create())
                using(var f=File.OpenRead(archive)){
                    string digest=BitConverter.ToString(sha.ComputeHash(f)).Replace("-","").ToLowerInvariant();
                    if(digest!=Expected)throw new InvalidDataException("The scrcpy SHA-256 check failed.");
                }
                ZipFile.ExtractToDirectory(archive,dir);
                string src=Path.Combine(dir,name);
                if(!Complete(src))throw new InvalidDataException("The downloaded package is incomplete.");
                if(!Complete(target))Directory.Move(src,target);
            });
        } finally {
            if(Directory.Exists(dir))Directory.Delete(dir,true);
        }
    }
    internal static bool Ensure(string folder) {
        if(Complete(folder))return true;
        if(Directory.Exists(folder)) {
            MessageBox.Show("Incomplete scrcpy folder. Extract a fresh copy of PocketDock into a new folder.","Mirror My Pixel");
            return false;
        }
        if(MessageBox.Show("Download scrcpy 5.1 for Windows (11 MB) from Genymobile on GitHub? This includes Android Debug Bridge. The download is verified and extracted alongside this launcher.","Set up Mirror My Pixel",MessageBoxButtons.YesNo,MessageBoxIcon.Question)!=DialogResult.Yes)return false;
        using(var dialog=new Form()){
            dialog.Text="Mirror My Pixel";dialog.StartPosition=FormStartPosition.CenterScreen;
            dialog.ClientSize=new Size(385,85);dialog.ControlBox=false;
            dialog.Controls.Add(new Label{Text="Downloading and verifying scrcpy 5.1...",AutoSize=true,Left=18,Top=15});
            dialog.Controls.Add(new ProgressBar{Style=ProgressBarStyle.Marquee,Left=18,Top=41,Width=350});
            dialog.Shown+=async delegate {
                try {await Fetch(folder);dialog.DialogResult=DialogResult.OK;}
                catch(Exception e){MessageBox.Show(dialog,e.Message+"\nExtract PocketDock into a writable folder and check your network.","Setup failed");dialog.DialogResult=DialogResult.Cancel;}
            };
            return dialog.ShowDialog()==DialogResult.OK;
        }
    }
}
