"""No motor hardware. The Windows preview test uses an empty test window."""
import asyncio, unittest, time
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from PySide6.QtTest import QTest
from desk import *
from radio import send, endpoints
from motion import frame,bounded,eligible

app=QApplication.instance() or QApplication([])

class Tests(unittest.TestCase):
    def test_frame(self):
        self.assertEqual(frame(1,0).hex(),'551504a9020401000004140a00000000000403cc90')
        self.assertEqual(frame(-2,1).hex(),'551504a902040100000414ecff00000a00040395c7')
        for d in [(0,0),(4,0),(0,-90),(.2,0)]:
            with self.assertRaises(ValueError):frame(*d)
        self.assertTrue(eligible('OMSE-0000'))
        for n in ('OM4','iPhone','DJI','',None):
            self.assertFalse(eligible(n))

    def test_write(self):
        async def test():
            client=SimpleNamespace(write_gatt_char=AsyncMock(),mtu_size=23)
            out=SimpleNamespace(properties=['write-without-response'],max_write_without_response_size=20)
            await send(client,out,1,0)
            chunks=[r.args[1] for r in client.write_gatt_char.await_args_list]
            self.assertEqual(list(map(len,chunks)),[20,1])
            self.assertEqual(b''.join(chunks),frame(1,0))
            client.services=SimpleNamespace(get_service=lambda s:None)
            with self.assertRaises(RuntimeError):await endpoints(client)
        asyncio.run(test())

    def test_limits(self):
        for speed in [1,2,3]:
            m=Motion(step=speed)
            m.held=(1,0)
            self.assertIsNone(m.next_step())
            m.armed=m.tested=True
            for direction in DIRS.values():
                m.held=direction
                for i in range(150):
                    d=m.next_step()
                    if not d:break
                    m.apply(*d)
                    self.assertTrue(bounded(*m.position))
                else:self.fail('unbounded movement')
            m.route((-45,-20),(45,20),(0,0))
            for i in range(300):
                d=m.next_step()
                if not d: break
                m.apply(*d)
            self.assertEqual(m.position,(0,0))
            self.assertFalse(m.path)
            m.route((30,5))
            m.lock()
            self.assertFalse(m.path)
            self.assertIsNone(m.next_step())

class Gui(unittest.TestCase):
    def setUp(self):
        self.patch=patch('preview.pixel',return_value=None)
        self.patch.start()
        self.w=Desk()
        self.w.setAttribute(Qt.WA_DontShowOnScreen)
        self.w.show()
        app.setActiveWindow(self.w)
        app.processEvents()
        self.w.clock.stop()
        self.w.stream.stop()

    def tearDown(self):
        self.w.close()
        self.patch.stop()
        app.processEvents()

    def test_preview(self):
        src=QWidget()
        src.resize(400,290)
        try:
            self.assertTrue(self.w.preview.place(self.w,self.w.screen,int(src.winId())))
            self.assertFalse(self.w.preview.place(self.w,self.w.screen,None))
        finally:src.close()

    def test_practice(self):
        w=self.w
        self.assertFalse(w.arm.isEnabled())
        self.assertFalse(w.pad[0].isEnabled())
        w.practice.click()
        w.save('A')
        QTest.keyClick(w,Qt.Key_Right)
        self.assertEqual(w.motion.position,(1,0))
        w.next_at=0
        QTest.mouseClick(w.pad[0],Qt.LeftButton)
        self.assertEqual(w.motion.position,(1,1))
        w.save('B')
        w.play.click()
        self.assertTrue(w.motion.path)
        w.next_at=0
        w.tick()
        self.assertEqual(w.motion.position,(0,0))
        w.next_at=0
        w.tick()
        self.assertEqual(w.motion.position,(1,1))
        QTest.keyClick(w,Qt.Key_Space)
        self.assertFalse(w.motion.path)
        self.assertFalse(w.radio.permit.is_set())
        w.practice.click()
        self.assertFalse(w.motion.armed)

    def test_disconnect(self):
        w=self.w
        with patch.object(w.radio,'request') as req:
            w.receive('online','OMSE-Test')
            w.radio.ready.set()
            w.device='OMSE-Test'
            w.ask=lambda *a:False
            w.arm.click()
            req.assert_not_called()
            w.ask=lambda *a:True
            w.arm.click()
            req.assert_called_once_with('move',(1,0))
            self.assertFalse(w.motion.armed)
            w.receive('sent',(1,0))
            w.next_at=0
            w.tick()
            self.assertTrue(w.motion.armed)
            w.press((0,1))
            w.tick()
            self.assertEqual(req.call_count,2)
            app.sendEvent(w,QEvent(QEvent.WindowDeactivate))
            self.assertFalse(w.radio.permit.is_set())
            self.assertFalse(w.motion.armed)
            w.receive('error','disconnected')
            self.assertFalse(w.motion.armed)
            self.assertFalse(w.pending)
            self.assertEqual(w.phase,'idle')

if __name__=='__main__':unittest.main(verbosity=2)
