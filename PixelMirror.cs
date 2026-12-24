using System;
using System.IO;
using System.Linq;
using System.Text;
using System.Net;
using System.Drawing;
using System.Diagnostics;
using System.Windows.Forms;
using System.Threading.Tasks;
using System.Text.RegularExpressions;
using System.Collections.Generic;

public class PixelMirror : Form {
    static readonly string folder=Path.Combine(Path.GetDirectoryName(typeof(PixelMirror).Assembly.Location),"scrcpy-win64-v5.1");
    readonly Color blue=Color.FromArgb(22,82,176);
    readonly Color ink=Color.FromArgb(23,39,63);
    readonly Panel body=new Panel();
    readonly Timer timer=new Timer { Interval=2300 };
    Label status;
    Button[] tabs=new Button[3];
    PictureBox qr;
    Process pairing;
    int page=-1, generation;
    bool busy, checking, running;
    string pairIp="";
    Label Write(Control parent,string s,int x,int y,int w,int h,float size,bool bold=false) {
        var l=new Label {Text=s,Left=x,Top=y,Width=w,Height=h,AutoSize=false,
            Font=new Font("Segoe UI",size,bold?FontStyle.Bold:FontStyle.Regular),ForeColor=ink,
            TextAlign=ContentAlignment.MiddleLeft, UseMnemonic=false};
        parent.Controls.Add(l);
        return l;
    }
    Button ActionButton(Control parent,string s,int x,int y,int w,EventHandler action) {
        var b=new Button {Text=s,Left=x,Top=y,Width=w,Height=39,Font=new Font("Segoe UI",10,FontStyle.Bold),
            FlatStyle=FlatStyle.Flat,BackColor=blue,ForeColor=Color.White,Cursor=Cursors.Hand};
        b.FlatAppearance.BorderSize=0;
        b.Click+=action;
        parent.Controls.Add(b);
        return b;
    }
    TextBox Field(int y,int length) {
        var f=new TextBox {Left=16,Top=y,Width=428,Font=new Font("Consolas",14),MaxLength=length};
        body.Controls.Add(f);
        return f;
    }
    public PixelMirror() {
        Text="Mirror My Pixel";
        Icon=Icon.ExtractAssociatedIcon(Path.Combine(folder,"scrcpy.exe"));
        ClientSize=new Size(520,620);
        FormBorderStyle=FormBorderStyle.FixedSingle;
        MaximizeBox=false;
        StartPosition=FormStartPosition.CenterScreen;
        BackColor=Color.White;
        Write(this,"Mirror My Pixel",26,13,465,44,19,true);
        Write(this,"Use the same trusted Wi-Fi network on both devices.",27,56,468,26,10);
        Write(this,"On your Pixel, open Settings > System > Developer options\nand turn on Wireless debugging. Tap its name to open it.",27,87,470,50,10);
        string[] labels={"Scan QR code","Pair with code","Connect by IP"};
        for(int i=0;i<3;i++) {
            int n=i;
            tabs[i]=ActionButton(this,labels[i],28+i*156,150,152,delegate { if(!busy && !running) ShowPage(n); });
        }
        body.SetBounds(28,198,464,343);
        Controls.Add(body);
        status=Write(this,"Looking for a paired Pixel...",28,544,464,63,10,true);
        status.ForeColor=blue;
        timer.Tick+=async delegate {await Check();};
        Shown+=async delegate {
            ShowPage(0);
            timer.Start();
            await Check();
        };
        FormClosing+=delegate {timer.Stop();generation++;StopQR();};
    }
    void Info(string message) { if(!IsDisposed) status.Text=message; }
    void StopQR() {
        Process p=pairing;
        pairing=null;
        if(p!=null) {try {if(!p.HasExited)p.Kill();}catch{}}
        if(qr!=null && qr.Image!=null) {var old=qr.Image;qr.Image=null;old.Dispose();}
    }
    void ShowPage(int index) {
        generation++;
        StopQR();
        AcceptButton=null;
        while(body.Controls.Count>0) body.Controls[0].Dispose();
        page=index;
        if(!running)timer.Start();
        for(int i=0;i<3;i++){
            tabs[i].BackColor=i==page?blue:Color.FromArgb(233,240,250);
            tabs[i].ForeColor=i==page?Color.White:blue;
        }
        if(index==0) {
            Write(body,"Tap Pair device with QR code on your Pixel and scan here.",0,0,462,34,10);
            qr=new PictureBox {Left=102,Top=37,Width=260,Height=260,SizeMode=PictureBoxSizeMode.CenterImage};
            body.Controls.Add(qr);
            Write(body,"Already paired? Your Pixel will open when detected.",0,300,464,36,10);
            Info("Looking for a paired Pixel...");
            StartQR(generation);
        } else {
            bool first=index==1;
            Write(body,first?"On your Pixel, tap Pair device with pairing code.\nKeep the pop-up open while you enter both values.":"Use the IP address & port on the main Wireless\ndebugging screen. The port can change each session.",12,0,450,66,10);
            Write(body,first?"IP address & port from the pairing pop-up":"IP address & port from Wireless debugging",13,73,440,29,10,true);
            var address=Field(106,48);
            Write(body,"Example   192.168.1.25:37895",14,139,430,27,9);
            TextBox pin=null;
            if(first) {
                Write(body,"Six-digit Wi-Fi pairing code",13,175,435,29,10,true);
                pin=Field(209,6);
                pin.UseSystemPasswordChar=true;
            } else if(pairIp.Length>0) address.Text=pairIp+":";
            AcceptButton=ActionButton(body,first?"Pair Pixel":"Connect and mirror",16,272,428,
                 async delegate {await Submit(address,pin);});
            address.Select();
            address.SelectionStart=address.TextLength;
            Info(first?"Enter the temporary code here on your PC.":"Use this option if your paired phone isn't detected.");
        }
    }
    static Process Tool(string exe,string args,bool input=false) {
        var si=new ProcessStartInfo(Path.Combine(folder,exe),args) {
            WorkingDirectory=folder,UseShellExecute=false,CreateNoWindow=true,
            RedirectStandardOutput=true,RedirectStandardError=true,RedirectStandardInput=input,
            StandardOutputEncoding=Encoding.UTF8,StandardErrorEncoding=Encoding.UTF8
        };
        si.EnvironmentVariables["ADB"]=Path.Combine(folder,"adb.exe");
        return Process.Start(si);
    }
    static async Task<string> Adb(string args,string input=null) {
        using(var p=Tool("adb.exe",args,input!=null)) {
            var o=p.StandardOutput.ReadToEndAsync();
            var e=p.StandardError.ReadToEndAsync();
            if(input!=null) {p.StandardInput.WriteLine(input);p.StandardInput.Close();}
            if(!await Task.Run(()=>p.WaitForExit(16000))) {
                try{p.Kill();}catch{}
                throw new Exception("Connection timed out. Check Wi-Fi and the current port.");
            }
            string result=((await o)+"\n"+(await e)).Trim();
            if(p.ExitCode!=0 && result.Length==0) throw new Exception("Android tools could not start. Reopen the shortcut.");
            return result;
        }
    }
    // ADB prints its own temporary QR as terminal half-blocks. Render locally.
    public static Bitmap DrawCode(List<string> lines) {
        int n=lines[0].Length,scale=260/n;
        var img=new Bitmap(n*scale,n*scale);
        using(var g=Graphics.FromImage(img)) {
            g.Clear(Color.White);
            for(int y=0;y<n;y++) for(int x=0;x<n;x++) {
                char ch=lines[y/2][x];
                if(ch==' ' || ch==(y%2==0?'\u2584':'\u2580'))
                    g.FillRectangle(Brushes.Black,x*scale,y*scale,scale,scale);
            }
        }
        return img;
    }
    async void StartQR(int id) {
        try {
            using(var p=Tool("adb.exe","pair --qr")) {
                pairing=p;
                var error=p.StandardError.ReadToEndAsync();
                var rows=new List<string>();
                string line;
                while((line=await p.StandardOutput.ReadLineAsync())!=null) {
                    if(id!=generation || IsDisposed)return;
                    line=Regex.Replace(line,@"\x1b\[[0-9;]*m","");
                    if(Regex.IsMatch(line,@"^[ \u2580\u2584\u2588]{25,130}$")) {
                        rows.Add(line);
                        if(rows.Count==(rows[0].Length+1)/2) {
                            qr.Image=DrawCode(rows);
                            Info("Scan with Wireless debugging. If scanning fails, choose Pair with code.");
                        }
                    }
                }
                await error;
                await Task.Run(()=>p.WaitForExit());
                if(id!=generation || IsDisposed)return;
                pairing=null;
                StopQR();
                if(p.ExitCode==0) {
                    ShowPage(2);
                    Info("Paired. Waiting for your Pixel... If needed, enter its connection address above.");
                } else Info("Select Scan QR code to refresh, or choose Pair with code.");
            }
        } catch {if(id==generation && !IsDisposed) Info("Couldn't display a QR code. Choose Pair with code.");}
    }
    public static bool Valid(string address) {
        if(!Regex.IsMatch(address,@"^([0-9]{1,3}\.){3}[0-9]{1,3}:[0-9]{1,5}$"))return false;
        string[] parts=address.Split(':');
        int port=int.Parse(parts[1]);
        return port>0 && port<=65535 && parts[0].Split('.').All(s=>int.Parse(s)<256);
    }
    async Task Submit(TextBox field,TextBox pin) {
        if(busy||running)return;
        string host=field.Text.Trim();
        if(!Valid(host)){Info("Enter the full IPv4 address and port, including the colon.");return;}
        if(pin!=null && !Regex.IsMatch(pin.Text,@"^[0-9]{6}$")){Info("Enter all six digits from your Pixel.");return;}
        busy=true;
        body.Enabled=false;
        try {
            if(pin!=null) {
                Info("Pairing...");
                string code=pin.Text;
                pin.Clear();
                string reply=await Adb("pair "+host,code);
                if(IsDisposed)return;
                if(reply.IndexOf("Successfully paired",StringComparison.OrdinalIgnoreCase)<0){
                    Info("Pairing failed. Reopen the pairing pop-up and use its new port and code.");return;
                }
                pairIp=host.Split(':')[0];
                ShowPage(2);
                Info("Paired. Waiting for your Pixel... If needed, enter the port from the main Wireless debugging screen.");
            } else {
                Info("Connecting...");
                string reply=await Adb("connect "+host);
                if(IsDisposed)return;
                if(Regex.IsMatch(reply,@"(?im)^(already )?connected to ")) await Mirror(host);
                else Info("Couldn't connect. Check the main screen's port and Wi-Fi, or pair again.");
            }
        } catch(Exception ex) {Info(ex.Message);}
        finally {busy=false;if(!IsDisposed)body.Enabled=true;}
    }
    public static string[] Pixels(string list) {
        var pixels=new List<string>();
        foreach(string line in list.Split('\n')){
            var m=Regex.Match(line,@"^([a-zA-Z0-9._:\-\[\]%]+(?: \([0-9]+\)[a-zA-Z0-9._:\-\[\]%]*)?)\s+device\s+.*\bmodel:Pixel",RegexOptions.IgnoreCase);
            if(!m.Success)continue;
            string s=m.Groups[1].Value;
            if(s.Contains("_adb-tls-connect")||Valid(s)||Regex.IsMatch(s,@"^\[[a-fA-F0-9:%]+\]:[0-9]+$"))pixels.Add(s);
        }
        return pixels.Distinct().ToArray();
    }
    async Task Check() {
        if(checking||busy||running||IsDisposed)return;
        checking=true;
        try {
            var list=Pixels(await Adb("devices -l"));
            if(IsDisposed||busy||running)return;
            if(list.Length==1) await Mirror(list[0]);
            else if(list.Length>1) Info("Multiple Pixels found. Use Connect by IP to choose your phone.");
        } catch(Exception ex){Info(ex.Message);}
        finally {checking=false;}
    }
    async Task Mirror(string serial) {
        running=true;
        timer.Stop();
        generation++;
        StopQR();
        try {
            using(var p=Tool("scrcpy.exe","--serial=\""+serial+"\" --window-title=\"My Pixel\"")) {
                var output=p.StandardOutput.ReadToEndAsync();
                var errors=p.StandardError.ReadToEndAsync();
                Hide();
                await Task.Run(()=>p.WaitForExit());
                await output;
                string error=await errors;
                if(p.ExitCode==0) {Close();return;}
                Show();
                ShowPage(2);
                Info(error.Split('\n').FirstOrDefault(l=>l.Contains("ERROR:"))??"Disconnected. Check Wireless debugging and reconnect.");
            }
        } catch(Exception e) {Show();ShowPage(2);Info(e.Message);}
        finally {running=false;}
    }
    [STAThread] public static void Main() {
        Application.EnableVisualStyles();
        Application.SetCompatibleTextRenderingDefault(false);
        if(MirrorSetup.Ensure(folder))Application.Run(new PixelMirror());
    }
}
