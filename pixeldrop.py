"""Windows Explorer virtual files. Explorer requests data only after a drop."""
import struct,ctypes,time,weakref
import pythoncom as com
import win32clipboard,winerror as err
from win32com.shell import shell
from win32com.server.util import wrap,NewEnum
from win32com.server.exception import COMException
from datetime import datetime, timezone
from pixelmedia import names, Reader, Transfer, Stopped

DESC,BODY,EFFECT=[win32clipboard.RegisterClipboardFormat(f) for f in
                  ('FileGroupDescriptorW','FileContents','Preferred DropEffect')]
MEM,STREAM=com.TYMED_HGLOBAL,com.TYMED_ISTREAM
def unsupported(*args):raise COMException(hresult=err.E_NOTIMPL)

class FileStream:
    _com_interfaces_=[com.IID_IStream]
    _public_methods_='Read Seek Stat Clone CopyTo Write SetSize Commit Revert LockRegion UnlockRegion'.split()
    Write=SetSize=Commit=Revert=LockRegion=UnlockRegion=unsupported
    def __init__(self,owner,index):
        self.owner,self.index=owner,index
        self.item=owner.items[index]
        self.reader=Reader(owner.serial,self.item,owner.job)
        owner.readers.add(self.reader)
    def Read(self,n):
        try:
            self.owner.job.check()
            data=self.reader.read(n)
            self.owner.observe(self.index,self.reader.position)
            return data
        except Exception:
            self.owner.failed=True
            self.reader.close()
            raise COMException(hresult=err.STG_E_READFAULT)
    def Seek(self,dist,origin):
        pos=[0,self.reader.position,self.item.size][origin]+dist
        if pos<0:raise COMException(hresult=err.STG_E_INVALIDFUNCTION)
        self.reader.seek(pos)
        return pos
    def Stat(self,flags):
        ts=datetime.fromtimestamp(self.item.modified,timezone.utc)
        return (None if flags & 1 else self.owner.labels[self.index],2,self.item.size,
                ts,ts,ts,0,0,com.IID_NULL,0,0)
    def Clone(self):
        clone=FileStream(self.owner,self.index)
        clone.reader.seek(self.reader.position)
        return wrap(clone,com.IID_IStream)
    def CopyTo(self,out,count):
        total=0
        while total<count:
            b=self.Read(min(count-total,1024*1024))
            if not b:break
            if out.Write(b)!=len(b):raise COMException(hresult=err.STG_E_WRITEFAULT)
            total+=len(b)
        return total,total

class Files:
    _com_interfaces_=[com.IID_IDataObject,shell.IID_IAsyncOperation]
    _public_methods_='GetData GetDataHere QueryGetData GetCanonicalFormatEtc SetData EnumFormatEtc DAdvise DUnadvise EnumDAdvise SetAsyncMode GetAsyncMode StartOperation InOperation EndOperation'.split()
    GetDataHere=GetCanonicalFormatEtc=DAdvise=DUnadvise=EnumDAdvise=unsupported
    def SetData(self,format,medium,release):
        # Accept shell feedback. No move/delete operations are ever performed.
        return None
    def SetAsyncMode(self,enabled):self.asynchronous=bool(enabled)
    def GetAsyncMode(self):return self.asynchronous
    def InOperation(self):return self.in_operation
    def StartOperation(self,context):
        self.in_operation=True
        self.active=time.monotonic()
    def EndOperation(self,result,context,effect):
        self.in_operation=False
        if result<0:self.failed=True

    def observe(self,index,position):
        self.active=time.monotonic()
        if position==self.items[index].size:self.finished.add(index)
        # Seek/re-read requests from Explorer must not double-count a file.
        if position>self.offsets[index]:
            self.done+=position-self.offsets[index]
            self.offsets[index]=position
            self.job.report(self.done,self.total,len(self.finished),self.done==self.total)

    def __init__(self,serial,items,job):
        self.job=job
        self.readers=weakref.WeakSet()
        self.asynchronous=True
        self.in_operation=False
        self.active=time.monotonic()
        self.total=sum(i.size for i in items)
        self.done=0
        self.offsets=[0]*len(items)
        self.serial,self.items=serial,items
        self.labels=list(names(items))
        self.finished=set()
        self.failed=False
        self.formats=[(DESC,None,1,-1,MEM),(BODY,None,1,-1,STREAM),(EFFECT,None,1,-1,MEM)]
        # FILEGROUPDESCRIPTORW containing fixed-size FILEDESCRIPTORW entries.
        self.descriptor=struct.pack('<I',len(items))+b''.join(
            struct.pack('<I32xI16xQII520s',0x4064,128,(i.modified+11644473600)*10000000,
                        i.size>>32,i.size&0xffffffff,n.encode('utf-16le')) for i,n in zip(items,self.labels))
    def EnumFormatEtc(self,d):
        if d!=com.DATADIR_GET:unsupported()
        return NewEnum(self.formats,iid=com.IID_IEnumFORMATETC)
    def QueryGetData(self,fe):
        cf,_,aspect,idx,med=fe
        if not (aspect&1 and any(cf==f and med&t for f,_,_,_,t in self.formats)):
            raise COMException(hresult=err.DV_E_FORMATETC)
        if cf==BODY and not -1<=idx<len(self.items):
            raise COMException(hresult=err.DV_E_LINDEX)
    def GetData(self,fe):
        self.QueryGetData(fe)
        cf,_,_,idx,_=fe
        result=com.STGMEDIUM()
        if cf==BODY:
            result.set(STREAM,wrap(FileStream(self,max(0,idx)),com.IID_IStream))
        else:
            result.set(MEM,self.descriptor if cf==DESC else struct.pack('<I',1))
        return result

class Source:
    _com_interfaces_=[com.IID_IDropSource]
    _public_methods_=['QueryContinueDrag','GiveFeedback']
    def __init__(self,cancel):self.cancel=cancel
    def QueryContinueDrag(self,esc,keys):
        if self.cancel.is_set() or esc or keys & 2:return err.DRAGDROP_S_CANCEL
        return 0 if keys & 1 else err.DRAGDROP_S_DROP
    def GiveFeedback(self,effect):return err.DRAGDROP_S_USEDEFAULTCURSORS

def run_drop(obj,source):
    com.DoDragDrop(wrap(obj,com.IID_IDataObject),wrap(source,com.IID_IDropSource),1)

def drag(serial,items,cancel,progress,operation=run_drop):
    """All OLE objects and their stream callbacks live in a dedicated STA."""
    ole=ctypes.windll.ole32
    if ole.OleInitialize(None)<0:
        raise OSError('Windows could not start a drag. Choose Copy to folder instead.')
    try:
        with Transfer(cancel,progress) as job:
            obj=Files(serial,items,job)
            try:
                operation(obj,Source(cancel))
                # Explorer can take ownership of the drop and read later via COM.
                # Service its requests on this worker until EndOperation.
                while obj.in_operation:
                    com.PumpWaitingMessages()
                    job.check()
                    if time.monotonic()-obj.active>120:
                        raise TimeoutError('Windows stopped requesting data. Check the destination and retry.')
                    if obj.in_operation:time.sleep(.002)
                job.check()
                if obj.failed:raise OSError('Transfer interrupted. Check the connection and retry.')
                return len(obj.finished)
            finally:
                for reader in list(obj.readers):reader.close()
    finally:
        ole.OleUninitialize()
