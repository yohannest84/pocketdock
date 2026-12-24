"""Wireless media reads and verified, copy-only uploads to Downloads/PocketDock."""
from dataclasses import dataclass
from pathlib import Path,PurePosixPath
import hashlib,os,re,shlex,shutil,subprocess,threading,uuid,base64,struct,tempfile,time
from contextlib import contextmanager
from paths import SCRCPY
from datetime import datetime

HERE=Path(__file__).resolve().parent
ADB=SCRCPY/'adb.exe'
FLAGS=subprocess.CREATE_NO_WINDOW
QUERY=("content query --uri content://media/external/file "
    "--projection _id:media_type:_size:date_modified:duration:_data "
    "--where 'media_type IN (1,3) AND is_pending=0 AND is_trashed=0 AND _size>0' "
    "--sort 'date_modified DESC'")
ENTRY=re.compile(r"Row: \d+ _id=(\d+), media_type=([13]), _size=(\d+), date_modified=(\d+), duration=(NULL|-?\d+), _data=(.+)$")
DISCONNECTED='Connect one Pixel over Wi-Fi in Mirror My Pixel, unlock it and click Refresh.'

def call(*args,timeout=25,stdin=None):
    proc=subprocess.run([str(ADB),*args],input=stdin,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                        creationflags=FLAGS,timeout=timeout)
    if proc.returncode:
        raise OSError('Pixel unavailable. Check Wireless debugging and refresh.')
    return proc.stdout

def connected():
    if not ADB.exists():raise OSError('Select Open Pixel to set up wireless mirroring first.')
    result=[]
    for line in call('devices','-l',timeout=8).decode('utf8','replace').splitlines():
        m=re.match(r'^(.+?)\s+device\s+.*?\bmodel:(Pixel\S*)',line)
        if m and ('_adb-tls-connect' in m[1] or re.fullmatch(r'[\d.a-fA-F:\[\]%]+:\d+',m[1])):
            result.append((m[1],m[2].replace('_',' ')))
    if len(result)!=1:raise OSError(DISCONNECTED)
    return result[0]

@dataclass(frozen=True)
class Media:
    id:int
    movie:bool
    size:int
    modified:int
    duration:int
    path:str
    @property
    def name(self):return PurePosixPath(self.path).name
    @property
    def album(self):return str(PurePosixPath(self.path).parent.relative_to('/storage/emulated/0'))
    @property
    def clock(self):
        s=self.duration//1000
        return (f'{s//3600}:' if s>=3600 else '')+f'{s//60%60:02d}:{s%60:02d}'
    @property
    def date(self):return datetime.fromtimestamp(self.modified).strftime('%d %b %Y')

def parse(raw):
    result=[]
    for line in raw.decode('utf8','replace').splitlines():
        m=ENTRY.fullmatch(line)
        if not m: continue
        path=m[6]
        if not path.startswith('/storage/emulated/0/') or any(t.startswith('.') for t in path.split('/')): continue
        if path.startswith('/storage/emulated/0/Android/data/') or '\0' in path: continue
        stamp=int(m[4])
        if not 0<stamp<32503680000:stamp=1
        result.append(Media(int(m[1]),m[2]=='3',int(m[3]),stamp,max(0,int(m[5])) if m[5]!='NULL' else 0,path))
    if not result and raw.strip() and b'No result found' not in raw:
        raise OSError('Cannot read the media list. Unlock the Pixel, then refresh.')
    return result

def library():
    serial,name=connected()
    return serial,name,parse(call('-s',serial,'shell','-T',QUERY,timeout=45))

def thumbnails(serial,items,callback=None):
    # Run a small, local Java helper to avoid pulling entire videos for thumbnails.
    # A fresh path prevents collisions. Both the shell and the PC clean it up.
    jar='/data/local/tmp/pocketdock_thumb_'+uuid.uuid4().hex+'.jar'
    data=b''.join((b'V' if item.movie else b'P')+base64.b64encode(item.path.encode())+b'\n' for item in items)
    try:
        call('-s',serial,'push',str(HERE/'thumbs.jar'),jar,timeout=12)
        cmd=(f"trap 'rm -f {jar}' EXIT; chmod 400 {jar} && "
             + "printf '%s\\n' "+' '.join(data.decode().split())+
             f" | CLASSPATH={jar} app_process /system/bin PixelThumb 2>/dev/null")
        p=subprocess.Popen([str(ADB),'-s',serial,'exec-out',cmd],stdout=subprocess.PIPE,
                           stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL,creationflags=FLAGS)
        timer=threading.Timer(50,p.kill)
        timer.daemon=True
        timer.start()
        result=[]
        try:
            for item in items:
                size=struct.unpack('>I',p.stdout.read(4))[0]
                if size>1024*1024:raise ValueError('Invalid preview')
                buf=p.stdout.read(size)
                if len(buf)!=size:raise ValueError('Incomplete preview')
                if callback:callback(item,buf)
                else:result.append((item,buf))
            if p.wait()!=0:raise OSError('Preview error')
            return result
        finally:
            timer.cancel()
            if p.poll() is None:p.kill()
            p.stdout.close()
            p.wait()
    except Exception:
        try:call('-s',serial,'shell',f'rm -f {jar}',timeout=5)
        except Exception:pass
        raise

def pretty(n):
    for unit in ['B','KB','MB','GB','TB']:
        if n<1024 or unit=='TB':return (f'{n:.1f}' if n<100 and unit!='B' else f'{n:.0f}')+' '+unit
        n/=1024

def localname(name):
    clean=re.sub(r'[\x00-\x1f<>:"/\\|?*]','_',name).strip(' .') or 'Media'
    if re.fullmatch(r'(?i)(con|aux|prn|nul|com[0-9]|lpt[0-9])',clean.split('.')[0].strip()):clean='_'+clean
    if len(clean.encode('utf-16-le'))>380:
        clean=clean[:90] + Path(clean).suffix[:10]
    return clean

def names(items):
    used=set()
    for item in items:
        base=localname(item.name)
        name=base
        i=1
        while name.casefold() in used:
            i+=1
            name=f'{Path(base).stem} ({i}){Path(base).suffix}'
        used.add(name.casefold())
        yield name

class Stopped(Exception):pass

class Transfer:
    """One watchdog per job. Cancellation interrupts even a blocked pipe read."""
    def __init__(self,cancel,progress,timeout=35):
        self.cancel=cancel
        self.progress=progress
        self.timeout=timeout
        self.pending={}
        self.lock=threading.Lock()
        self.done=threading.Event()
        self.last=0
        self.timed_out=False

    def check(self):
        if self.cancel.is_set():raise Stopped()
        if self.timed_out:raise TimeoutError('No response from Pixel. Check Wi-Fi and try again.')

    def report(self,amount,total,count,force=False):
        now=time.monotonic()
        if force or now-self.last>=0.1:
            self.progress(amount,total,count)
            self.last=now

    def __enter__(self):
        self.guard=threading.Thread(target=self.watch,daemon=True,name='Pixel transfer watchdog')
        self.guard.start()
        return self

    def __exit__(self,*exc):
        self.done.set()
        self.guard.join(1)

    def watch(self):
        while not self.done.wait(.12):
            with self.lock:
                for proc,deadline in self.pending.items():
                    if time.monotonic()>deadline:self.timed_out=True
                    if self.cancel.is_set() or self.timed_out:
                        try:
                            if proc.poll() is None:proc.kill()
                        except OSError:pass

    @contextmanager
    def reading(self,proc):
        with self.lock:self.pending[proc]=time.monotonic()+self.timeout
        try:
            self.check()
            yield
        finally:
            with self.lock:self.pending.pop(proc,None)
            self.check()


class Reader:
    """Bounded, binary ADB reads. Fail on an interrupted or changed file."""
    def __init__(self,serial,item,job):
        self.job=job
        self.serial=serial
        self.item=item
        self.position=0
        self.proc=None
    def close(self):
        p,self.proc=self.proc,None
        if p:
            if p.poll() is None:p.kill()
            p.stdout.close()
            p.wait()
    def __del__(self):
        if self.proc:self.close()
    def seek(self,pos):
        if self.position!=pos:
            self.close()
            self.position=pos
    def read(self,n):
        n=min(n,self.item.size-self.position)
        if n<=0:return b''
        if not self.proc:
            path=shlex.quote(self.item.path)
            cmd=(f'test "$(stat -c %s {path})" = {self.item.size} && '+
                 (f'tail -c +{self.position+1} {path}' if self.position else f'cat {path}'))
            self.proc=subprocess.Popen([str(ADB),'-s',self.serial,'exec-out','( '+cmd+' ) 2>/dev/null'],
                    stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=FLAGS)
        p=self.proc
        with self.job.reading(p):
            buf=p.stdout.read(n)
            if len(buf)!=n:raise OSError('Transfer interrupted or file changed. Check the Pixel and refresh.')
            self.position+=n
            if self.position==self.item.size:
                if p.stdout.read(1) or p.wait()!=0:raise OSError('File changed. Refresh the gallery.')
                self.close()
            return buf

def copy_to(serial,items,dest,cancel,progress):
    with Transfer(cancel,progress) as job:
        return _copy(serial,items,Path(dest),job)

def _copy(serial,items,dest,job):
    total=sum(item.size for item in items)
    if shutil.disk_usage(dest).free<total:raise OSError('Not enough free space in this folder.')
    copied=done=0
    for item,name in zip(items,names(items)):
        job.check()
        reader=Reader(serial,item,job)
        temp=None
        try:
            with tempfile.NamedTemporaryFile(dir=dest,prefix='.pocketdock-',suffix='.part',delete=False) as f:
                temp=Path(f.name)
                while reader.position<item.size:
                    job.check()
                    block=reader.read(1024*1024)
                    f.write(block)
                    done+=len(block)
                    job.report(done,total,copied)
            job.check()
            os.utime(temp,(item.modified,item.modified))
            i=1
            final=dest/name
            while True:
                try:
                    temp.rename(final) # Windows rename fails atomically if target exists.
                    break
                except FileExistsError:
                    i+=1
                    final=dest/f'{Path(name).stem} ({i}){Path(name).suffix}'
            temp=None
            copied+=1
            job.report(done,total,copied,done==total)
        finally:
            reader.close()
            if temp is not None:temp.unlink(missing_ok=True)
    return copied


INBOX='/storage/emulated/0/Download/PocketDock'

def phone_name(name,number):
    # Android external storage limits a path component to 255 UTF-8 bytes.
    base=Path(name).name
    suffix=Path(base).suffix
    stem=Path(base).stem.lstrip('.') or 'File'
    if len(suffix.encode('utf8'))>64:suffix=''
    tail=(f' ({number})' if number>1 else '')+suffix
    return stem.encode('utf8')[:250-len(tail.encode('utf8'))].decode('utf8','ignore')+tail

def _verify_upload(serial,temp,digest,job):
    with subprocess.Popen([str(ADB),'-s',serial,'exec-out','sha256sum '+shlex.quote(temp)],
                          stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          creationflags=FLAGS) as proc:
        # Hashing a large clip can take longer than a normal pipe read.
        until=time.monotonic()+300
        while proc.poll() is None:
            if job.cancel.wait(.1) or time.monotonic()>until:
                proc.kill()
                job.check()
                raise TimeoutError('Pixel verification took too long.')
        if proc.returncode or proc.stdout.read().split()[:1]!=[digest.hexdigest().encode('ascii')]:
            raise OSError('The Pixel copy did not match the original. Check free storage and Wi-Fi.')

def upload_one(serial,path,job,done,total,index):
    from urllib.parse import quote
    temp=INBOX+'/.pocketdock-'+uuid.uuid4().hex+'.part'
    cmd='cat > '+shlex.quote(temp)
    digest=hashlib.sha256()
    before=done
    try:
        with path.open('rb') as source:
            proc=subprocess.Popen([str(ADB),'-s',serial,'exec-in',cmd],stdin=subprocess.PIPE,
                     stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,creationflags=FLAGS)
            try:
                while True:
                    job.check()
                    buf=source.read(1024*512)
                    if not buf:break
                    with job.reading(proc):proc.stdin.write(buf)
                    digest.update(buf)
                    done+=len(buf)
                    job.report(done,total,index)
                with job.reading(proc):
                    proc.stdin.close()
                    if proc.wait()!=0:raise OSError('Pixel connection lost while sending.')
            finally:
                if proc.poll() is None:proc.kill()
                proc.wait()
                try:proc.stdin.close()
                except OSError:pass
        job.check()
        # exec-in can close its local pipe before the last packets reach Android.
        # Wait for the exact byte count before hashing the remote file.
        last=-1
        deadline=time.monotonic()+35
        expected=done-before
        while True:
            job.check()
            raw=call('-s',serial,'exec-out','stat -c %s '+shlex.quote(temp)+' 2>/dev/null',timeout=8).strip()
            size=int(raw) if raw.isdigit() else -1
            if size==expected:break
            if size>last:
                last=size
                deadline=time.monotonic()+35
            if size>expected or time.monotonic()>deadline:
                raise OSError('Upload incomplete. Check Wi-Fi and available phone storage.')
            job.cancel.wait(.25)
        _verify_upload(serial,temp,digest,job)
        # A no-clobber rename keeps existing phone files, including on a retry.
        for number in range(1,10001):
            job.check()
            dest=INBOX+'/'+phone_name(path.name,number)
            to=shlex.quote(dest)
            src=shlex.quote(temp)
            command=(f'if [ -e {to} ]; then echo duplicate; '
                     f'elif mv -n {src} {to} && [ ! -e {src} ]; then echo saved; else echo failed; fi')
            outcome=call('-s',serial,'exec-out',command,timeout=12).strip()
            if outcome==b'duplicate':continue
            if outcome!=b'saved':raise OSError('Could not save this filename on the Pixel.')
            temp=None
            try:
                uri=shlex.quote('file://'+quote(dest,safe='/'))
                call('-s',serial,'shell','am broadcast -a android.intent.action.MEDIA_SCANNER_SCAN_FILE -d '+uri,timeout=8)
            except (OSError,subprocess.SubprocessError):pass
            return dest,done
        raise OSError('Too many copies with this filename.')
    finally:
        if temp:
            try:call('-s',serial,'shell','rm -f '+shlex.quote(temp),timeout=4)
            except (OSError,subprocess.SubprocessError):pass

def send_to_pixel(serial,paths,cancel,progress):
    paths=[Path(p) for p in paths]
    if not paths or any(not p.is_file() for p in paths):
        raise ValueError('Choose individual files. Folders cannot be sent.')
    total=sum(p.stat().st_size for p in paths)
    with Transfer(cancel,progress) as job:
        job.check()
        if connected()[0]!=serial:raise OSError(DISCONNECTED)
        call('-s',serial,'shell','mkdir -p '+shlex.quote(INBOX))
        done=0
        sent=[]
        for index,path in enumerate(paths):
            job.check()
            dest,done=upload_one(serial,path,job,done,total,index)
            sent.append(dest)
            job.report(done,total,index+1,True)
        return sent
