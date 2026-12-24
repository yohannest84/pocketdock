"""Show the existing scrcpy window live through Windows Desktop Window Manager."""
import ctypes as c
from ctypes import wintypes as w
from pathlib import Path
import os

user,kernel,dwm = c.windll.user32,c.windll.kernel32,c.windll.dwmapi
user.FindWindowW.restype = w.HWND
user.FindWindowW.argtypes = [w.LPCWSTR,w.LPCWSTR]
kernel.OpenProcess.restype = w.HANDLE
from paths import MIRROR as ROOT

def window(title,exe):
    handle = user.FindWindowW(None,title)
    if not handle:
        return
    pid = w.DWORD()
    user.GetWindowThreadProcessId(w.HWND(handle),c.byref(pid))
    proc = kernel.OpenProcess(0x1000,False,pid.value)
    if not proc:
        return
    try:
        size = w.DWORD(2048)
        buf = c.create_unicode_buffer(size.value)
        if kernel.QueryFullProcessImageNameW(w.HANDLE(proc),0,buf,c.byref(size)):
            path = Path(buf.value)
            if path.name.lower()==exe.lower() and path.is_relative_to(ROOT):
                return handle
    finally:
        kernel.CloseHandle(w.HANDLE(proc))

def pixel():
    return window('My Pixel','scrcpy.exe')

def show_phone():
    handle = pixel() or window('Mirror My Pixel','PixelMirror.exe')
    if handle:
        user.ShowWindow(w.HWND(handle),9 if user.IsIconic(w.HWND(handle)) else 5)
        user.SetForegroundWindow(w.HWND(handle))
    else:
        os.startfile(ROOT/'PixelMirror.exe')

class Properties(c.Structure):
    _fields_ = [('flags',w.DWORD),('dest',w.RECT),('src',w.RECT),
                ('opacity',c.c_ubyte),('visible',w.BOOL),('client',w.BOOL)]

class Preview:
    def __init__(self):
        self.source = None
        self.thumb = w.HANDLE()
    def close(self):
        if self.thumb.value:
            dwm.DwmUnregisterThumbnail(self.thumb)
        self.source = None
        self.thumb = w.HANDLE()

    def place(self,top,view,src):
        if not src or user.IsIconic(w.HWND(src)):
            self.close()
            return False
        if src!=self.source:
            self.close()
            if dwm.DwmRegisterThumbnail(w.HWND(int(top.winId())),w.HWND(src),c.byref(self.thumb)):
                return False
            self.source = src
        rect = w.RECT()
        user.GetClientRect(w.HWND(src),c.byref(rect))
        if not rect.right or not rect.bottom:
            self.close()
            return False
        pos = view.mapTo(top,view.rect().topLeft())
        dpi = top.devicePixelRatioF()
        scale = min(view.width()/rect.right,view.height()/rect.bottom)
        width,height = round(rect.right*scale*dpi),round(rect.bottom*scale*dpi)
        x = round((pos.x()+view.width()/2)*dpi-width/2)
        y = round((pos.y()+view.height()/2)*dpi-height/2)
        props = Properties(0x1d,w.RECT(x,y,x+width,y+height),w.RECT(),255,1,1)
        if dwm.DwmUpdateThumbnailProperties(self.thumb,c.byref(props)):
            self.close()
            return False
        return True
