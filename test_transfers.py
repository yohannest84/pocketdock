"""Windows transfer tests use generated data only. No phone or personal media."""
import io
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest

import gallery
import pixelmedia as pm
import pixeldrop as drop

APP=QApplication.instance() or QApplication([])
DATA=bytes(range(256))*2048
ITEM=pm.Media(1,True,len(DATA),1740000000,4000,'/storage/emulated/0/DCIM/Scene.mp4')


class FakeReader(io.BytesIO):
    def __init__(self,*args):super().__init__(DATA)
    @property
    def position(self):return self.tell()


class TransferTests(unittest.TestCase):
    def test_cancel_and_timeout_when_pipe_never_replies(self):
        for user in [True,False]:
            with self.subTest(user=user):
                cancel=threading.Event()
                with pm.Transfer(cancel,lambda *_:None,timeout=8 if user else .2) as job:
                    r=pm.Reader('dummy',ITEM,job)
                    r.proc=subprocess.Popen([sys.executable,'-c','import time; time.sleep(12)'],
                        stdout=subprocess.PIPE,creationflags=subprocess.CREATE_NO_WINDOW)
                    started=time.monotonic()
                    if user:threading.Timer(.15,cancel.set).start()
                    try:
                        with self.assertRaises(pm.Stopped if user else TimeoutError):r.read(1024)
                        self.assertLess(time.monotonic()-started,2.0)
                    finally:r.close()

    def test_folder_copy_preserves_duplicates_and_removes_partial(self):
        with tempfile.TemporaryDirectory() as folder,patch.object(pm,'Reader',FakeReader):
            original=Path(folder)/ITEM.name
            original.write_bytes(b'original')
            event=threading.Event()
            pm.copy_to('dummy',[ITEM],folder,event,lambda *_:None)
            self.assertEqual((Path(folder)/'Scene (2).mp4').read_bytes(),DATA)
            self.assertEqual(original.read_bytes(),b'original')
            with self.assertRaises(pm.Stopped):
                pm.copy_to('dummy',[ITEM],folder,event,lambda *_:event.set())
            self.assertEqual(len(list(Path(folder).iterdir())),2)

    def test_native_windows_folder_drop(self):
        # IDropTarget exercises Explorer's actual async extraction implementation.
        def target(obj,source):
            b=drop.wrap(obj,drop.com.IID_IDataObject)
            sh=drop.shell
            folder=sh.SHGetDesktopFolder().BindToObject(sh.SHParseDisplayName(dst,0)[0],None,sh.IID_IShellFolder)
            dest=folder.CreateViewObject(0,drop.com.IID_IDropTarget)
            self.assertEqual(dest.DragEnter(b,1,(0,0),1),1)
            self.assertEqual(dest.Drop(b,0,(0,0),1),1)
        with tempfile.TemporaryDirectory() as dst,patch.object(drop,'Reader',FakeReader):
            count=drop.drag('dummy',[ITEM,ITEM],threading.Event(),lambda *_:None,target)
            self.assertEqual(count,2)
            for name in ('Scene.mp4','Scene (2).mp4'):
                self.assertEqual((Path(dst)/name).read_bytes(),DATA)

    def test_upload_target_and_naming(self):
        self.assertEqual(pm.phone_name("Scene 1.mp4",2),"Scene 1 (2).mp4")
        self.assertLessEqual(len(pm.phone_name("a"*240+".mp4",32000).encode()),250)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"Project material.txt"
            path.write_bytes(DATA)
            with patch.object(pm,'connected',return_value=('demo','Pixel')), patch.object(pm,'call',return_value=b''), patch.object(pm,'upload_one',return_value=('dest',len(DATA))) as upload:
                self.assertEqual(pm.send_to_pixel('demo',[path],threading.Event(),lambda *_:None),['dest'])
                upload.assert_called_once()
                with self.assertRaises(ValueError):pm.send_to_pixel('demo',[tmp],threading.Event(),lambda *_:None)
                with self.assertRaises(OSError):pm.send_to_pixel('other',[path],threading.Event(),lambda *_:None)

    def test_drop_is_copy_only(self):
        from PySide6.QtCore import QMimeData, QUrl, QPointF
        from PySide6.QtGui import QDropEvent
        w=gallery.Gallery()
        w.send.setEnabled(True)
        paths=QMimeData()
        path=Path(__file__).resolve()
        paths.setUrls([QUrl.fromLocalFile(str(path))])
        e=QDropEvent(QPointF(1,1),Qt.CopyAction|Qt.MoveAction,paths,Qt.LeftButton,Qt.NoModifier)
        with patch.object(w,'start_upload') as send:
            w.dropEvent(e)
            self.assertTrue(e.isAccepted())
            self.assertEqual(e.dropAction(),Qt.CopyAction)
            self.assertEqual(Path(send.call_args.args[0][0]),path)
        w.shutdown()

    def test_ui_keeps_processing_events_during_drop(self):
        w=gallery.Gallery()
        w.serial='demo'
        w.files=[ITEM]
        w.filter()
        w.grid.selectAll()
        called=threading.Event()
        main=threading.get_ident()
        def slow(serial,items,cancel,progress):
            if threading.get_ident()!=main:called.set()
            progress(100,500,0)
            if cancel.wait(2):raise pm.Stopped()
            return len(items)
        try:
            with patch.object(drop,'drag',slow), patch('gallery.ctypes.windll.user32.ReleaseCapture'):
                before=time.monotonic()
                w.do_drag()
                self.assertLess(time.monotonic()-before,.5)
                self.assertTrue(called.wait(1))
                for _ in range(50):
                    APP.processEvents()
                    if w.bar.value()==200:break
                    time.sleep(.01)
                self.assertEqual(w.bar.value(),200)
                self.assertTrue(w.grid.isEnabled())
                w.cancel_btn.click()
                for _ in range(30):
                    APP.processEvents()
                    time.sleep(.02)
                    if not w.transferring:break
                self.assertFalse(w.transferring)
                self.assertTrue(w.copy.isEnabled())
        finally:w.shutdown()

if __name__=='__main__':unittest.main(verbosity=2)
