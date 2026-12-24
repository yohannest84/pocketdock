import os, sys, time
from pathlib import Path
from PySide6.QtCore import Qt, QTimer, QEvent, QSharedMemory
from PySide6.QtGui import QIcon,QPixmap,QPainter,QFont
from PySide6.QtWidgets import (QApplication,QWidget,QLabel,QPushButton,QComboBox,
        QStackedWidget,QGridLayout,QHBoxLayout,QVBoxLayout,QMessageBox,QFrame,QSizePolicy)
from motion import Motion,PERIOD
from radio import Radio
from monitor import Monitor,logo
import preview
from gallery import Gallery

HERE = Path(__file__).resolve().parent
DIRS = {Qt.Key_Up:(0,1),Qt.Key_Left:(-1,0),Qt.Key_Right:(1,0),Qt.Key_Down:(0,-1)}
STYLE = '''
QWidget { font: 10pt "Segoe UI"; color:#f0f4f6; background:#101519; }
QFrame#box { background:#192126; border:1px solid #2c363c; border-radius:15px; }
QLabel { background:transparent; border:0; }
QLabel#title { font-size:17pt; font-weight:650; }
QLabel#head { font-size:12pt; font-weight:650; }
QLabel#muted { color:#a5b5bc; font-size:9.5pt; }
QLabel#cap { color:#9bafb9; font: bold 9pt "Segoe UI"; letter-spacing:1px; }
QLabel#metric { color:#bdfa83; font: bold 12pt "Consolas"; }
QLabel#status { color:#d7e2e5; font-size:10pt; }
QPushButton,QComboBox { background:#273239; border:1px solid #39464e; border-radius:8px;
    font-weight:600; min-height:33px; padding:1px 11px; }
QComboBox { font-weight:400; padding-right:2px; }
QComboBox QAbstractItemView {background:#24323a; selection-background-color:#486058;}
QPushButton:hover, QComboBox:hover { background:#35454d; border-color:#68818b; }
QPushButton:pressed { background:#4d626a; }
QPushButton#primary {background:#bdfa81; color:#112017; border-color:#bdfa81;}
QPushButton#primary:hover {background:#d8ffb4;}
QPushButton#primary:pressed {background:#92d55a;}
QPushButton#stop {color:#ffab9e; background:#442b2d; border-color:#6e4141;}
QPushButton#stop:hover {background:#753434;}
QPushButton#dir {font: 20pt "Segoe UI Symbol"; min-height:48px; padding:1px; border-radius:12px;}
QPushButton#dir:pressed { color:#112018; background:#bdfa81; }
QPushButton:disabled,QPushButton#primary:disabled,QPushButton#stop:disabled,QComboBox:disabled {
    background:#20292e; color:#75868e; border-color:#2d393e; }
QPushButton#tab:checked {color:#bcfa81; background:#273c30; border-color:#679b54;}
QPushButton:focus { border:1px solid #b1d6eb; }
QMessageBox QLabel { min-width:390px; }
'''
def label(s,kind='muted'):
    l=QLabel(s)
    l.setObjectName(kind)
    l.setTextFormat(Qt.PlainText)
    return l

def button(s,fn,kind=''):
    b=QPushButton(s)
    b.setObjectName(kind)
    b.setCursor(Qt.PointingHandCursor)
    b.clicked.connect(lambda checked=False:fn())
    b.setFocusPolicy(Qt.ClickFocus)
    return b

def row(*items):
    layout=QHBoxLayout()
    layout.setSpacing(9)
    for obj in items:
        if obj is None: layout.addStretch()
        else: layout.addWidget(obj)
    return layout

def card():
    c=QFrame()
    c.setObjectName('box')
    v=QVBoxLayout(c)
    v.setContentsMargins(17,15,17,15)
    v.setSpacing(10)
    return c,v

class Desk(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('PocketDock')
        self.setStyleSheet(STYLE)
        self.setMinimumSize(940,650)
        area=QApplication.primaryScreen().availableGeometry()
        self.resize(min(1160,area.width()-35),min(744,area.height()-50))
        self.setFocusPolicy(Qt.StrongFocus)
        self.radio=Radio()
        self.radio.event.connect(self.receive)
        self.preview=preview.Preview()
        self.motion=Motion()
        self.phase='idle'
        self.pending=False
        self.next_at=0
        self.test=False
        self.key=None
        self.closed=False
        self.device=''
        self.preview_on=True
        self.build()
        self.sync()
        self.clock=QTimer(self,interval=30)
        self.clock.timeout.connect(self.tick)
        self.clock.start()
        self.stream=QTimer(self,interval=350)
        self.stream.timeout.connect(self.video)
        self.stream.start()
        QApplication.instance().installEventFilter(self)

    def build(self):
        root=QVBoxLayout(self)
        root.setContentsMargins(21,14,21,13)
        root.setSpacing(13)
        icon=QPixmap(96,96)
        icon.fill(Qt.transparent)
        p=QPainter(icon)
        p.scale(2,2)
        logo(p)
        p.end()
        if '--icon' in sys.argv:
            icon.save(str(HERE/'PocketDock.ico'),'ICO')
        self.setWindowIcon(QIcon(icon))
        badge=label('')
        badge.setPixmap(icon.scaled(38,38,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        self.practice=button('Try practice mode',self.toggle_demo)
        self.camera_tab=button('Camera',lambda:self.page(0),'tab')
        self.gallery_tab=button('Gallery',lambda:self.page(1),'tab')
        for tab in [self.camera_tab,self.gallery_tab]:
            tab.setCheckable(True)
            tab.setMinimumWidth(82)
        self.camera_tab.setChecked(True)
        root.addLayout(row(badge,label('PocketDock','title'),None,self.camera_tab,self.gallery_tab,None,self.practice,
                           button('Setup guide',self.guide)))
        self.pages=QStackedWidget()
        root.addWidget(self.pages,1)
        self.camera_page=QWidget()
        self.gallery=Gallery()
        self.pages.addWidget(self.camera_page)
        self.pages.addWidget(self.gallery)
        root=QVBoxLayout(self.camera_page)
        root.setContentsMargins(0,0,0,0)
        root.setSpacing(12)
        columns=QHBoxLayout()
        columns.setSpacing(14)
        root.addLayout(columns,1)
        left=QVBoxLayout()
        left.setSpacing(13)
        columns.addLayout(left,1)
        pane,v=card()
        left.addWidget(pane,1)
        self.live=label('OFFLINE','cap')
        self.phone=button('Open Pixel',self.open_phone)
        self.hide=button('Hide',self.hide_video)
        v.addLayout(row(label('Camera monitor','head'),self.live,None,self.hide,self.phone))
        self.screen=Monitor()
        self.screen.clicked.connect(self.open_phone)
        v.addWidget(self.screen,1)
        self.pan=label('','metric')
        self.tilt=label('','metric')
        v.addLayout(row(label('Requested offsets'),None,label('PAN','cap'),self.pan,label('    TILT','cap'),self.tilt))
        pane,v=card()
        left.addWidget(pane)
        self.zero=button('Set origin',self.zero_here)
        self.home=button('Return to origin',lambda:self.go('O'))
        v.addLayout(row(label('Camera positions','head'),None,self.zero,self.home))
        self.marks={}
        marks=QHBoxLayout()
        marks.setSpacing(12)
        v.addLayout(marks)
        for name in ['A','B']:
            save=button('Save '+name,lambda n=name:self.save(n))
            recall=button('Go to '+name,lambda n=name:self.go(n))
            self.marks[name]=(save,recall)
            marks.addWidget(save,1)
            marks.addWidget(recall,1)
        self.play=button('Run A → B',lambda:self.go('AB'))
        self.caption=label('Save two positions for a single camera move.')
        self.caption.setWordWrap(True)
        self.caption.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        v.addLayout(row(self.caption,None,self.play))
        right=QVBoxLayout()
        right.setSpacing(13)
        columns.addLayout(right)
        pane,v=card()
        pane.setFixedWidth(333)
        right.addWidget(pane)
        self.link=label('OFFLINE','cap')
        v.addLayout(row(label('Bluetooth','head'),None,self.link))
        self.devices=QComboBox()
        self.devices.setSizePolicy(QSizePolicy.Ignored,QSizePolicy.Fixed)
        self.devices.setPlaceholderText('Select your OMSE')
        self.devices.setFocusPolicy(Qt.ClickFocus)
        self.scan=button('Scan',self.scan_now)
        self.scan.setFixedWidth(72)
        v.addLayout(row(self.devices,self.scan))
        self.connect=button('Connect gimbal',self.link_click)
        v.addWidget(self.connect)
        pane,v=card()
        right.addWidget(pane,1)
        self.state=label('LOCKED','cap')
        v.addLayout(row(label('Pan & tilt','head'),None,self.state))
        self.arm=button('Enable movement',self.arm_click,'primary')
        v.addWidget(self.arm)
        grid=QGridLayout()
        grid.setContentsMargins(15,0,15,0)
        grid.setSpacing(6)
        self.pad=[]
        for i,(x,y) in enumerate(DIRS.values()):
            b=button(['↑','←','→','↓'][i],lambda:None,'dir')
            b.pressed.connect(lambda d=(x,y):self.press(d))
            b.released.connect(self.release)
            grid.addWidget(b,1-y,x+1)
            self.pad.append(b)
        self.stop=button('STOP',self.halt,'stop')
        self.stop.setMinimumHeight(48)
        grid.addWidget(self.stop,1,1)
        for i in range(3): grid.setColumnStretch(i,1)
        v.addStretch()
        v.addLayout(grid)
        v.addStretch()
        self.speed=QComboBox()
        self.speed.addItems(['Fine   ·   1°','Medium   ·   2°','Fast   ·   3°'])
        self.speed.setFocusPolicy(Qt.ClickFocus)
        self.speed.currentIndexChanged.connect(self.change_speed)
        v.addLayout(row(label('Step size'),None,self.speed))
        self.hint=label('Hold an arrow to move. Space stops the next step. Esc locks movement.')
        self.hint.setWordWrap(True)
        v.addWidget(self.hint)
        self.status=label('Experimental SE control. Try practice mode or scan for your gimbal.','status')
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(34)
        self.status.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Fixed)
        root.addLayout(row(label('STATUS   /','cap'),self.status))

    def page(self,index):
        self.camera_tab.setChecked(index==0)
        self.gallery_tab.setChecked(index==1)
        if self.pages.currentIndex()==index:return
        self.key=None
        self.motion.stop()
        if (self.motion.armed and self.phase=='online') or self.test:
            self.lock()
        self.preview.close()
        self.pages.setCurrentIndex(index)
        self.practice.setVisible(index==0)
        if index==1:
            self.gallery.enter()
        else:
            self.gallery.leave()
            self.sync()
            self.video()
            self.setFocus()

    def guide(self):
        os.startfile(HERE/'Setup.txt')

    def open_phone(self):
        if self.phase=='demo': return
        self.preview_on=True
        try: preview.show_phone()
        except OSError: self.note('Mirror My Pixel is missing. Open the installed scrcpy launcher first.')

    def hide_video(self):
        self.preview_on=not self.preview_on
        self.video()

    def video(self):
        if self.closed or self.pages.currentIndex()!=0: return
        demo=self.phase=='demo'
        src=preview.pixel() if not demo and self.preview_on else None
        seen=self.preview.place(self,self.screen,src)
        mode='demo' if demo else 'live' if seen else 'offline'
        self.live.setText('PRACTICE' if demo else 'LIVE' if seen else 'HIDDEN' if not self.preview_on else 'OFFLINE')
        self.phone.setText('Control Pixel ↗' if seen else 'Open Pixel')
        self.hide.setText('Hide' if self.preview_on else 'Show')
        self.hide.setVisible(not demo and (seen or not self.preview_on))
        self.phone.setVisible(not demo)
        if self.screen.mode!=mode:
            if self.screen.mode=='live' and self.phase=='online' and (self.motion.armed or self.test):
                self.lock()
                self.note('Pixel preview lost or hidden. Movement locked.')
            self.screen.mode=mode
            self.screen.update()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'stream'): QTimer.singleShot(0,self.video)

    def note(self,s):
        self.status.setText(s)
        self.status.setToolTip(s)

    def change_speed(self,n):
        self.motion.step=n+1
        self.setFocus()

    def sync(self):
        demo=self.phase=='demo'
        ready=self.phase in ('online','demo')
        m=self.motion
        enabled=ready and m.armed and m.tested
        self.link.setText(dict(idle='OFFLINE',scan='SCANNING',connecting='LINKING',demo='SIMULATED',
                               online='CONNECTED',disconnecting='CLOSING')[self.phase])
        self.practice.setText('Exit practice' if demo else 'Try practice mode')
        self.practice.setEnabled(self.phase in ('idle','demo'))
        self.scan.setEnabled(self.phase=='idle')
        self.devices.setEnabled(self.phase=='idle' and self.devices.count()>0)
        self.connect.setEnabled(self.phase=='online' or (self.phase=='idle' and self.devices.currentIndex()>=0))
        self.connect.setText('Disconnect' if self.phase=='online' else 'Connect gimbal')
        self.state.setText('PRACTICE' if demo else 'ENABLED' if m.armed else 'LOCKED')
        self.arm.setEnabled(ready and not demo and not self.pending and not self.test)
        self.arm.setText('No motor commands' if demo else 'Lock movement' if m.armed else
                         'Enable movement' if m.tested else 'Test 1° pan')
        self.speed.setEnabled(enabled)
        self.stop.setEnabled(ready)
        for b in self.pad: b.setEnabled(enabled)
        self.zero.setEnabled(enabled and not self.pending and not m.path and not m.held)
        self.home.setEnabled(enabled)
        for name,(save,go) in self.marks.items():
            save.setEnabled(self.zero.isEnabled())
            go.setEnabled(enabled and name in m.marks)
        self.play.setEnabled(enabled and len(m.marks)==2)
        self.readings()

    def readings(self):
        x,y=self.motion.position
        self.pan.setText(f'{x:+d}°')
        self.tilt.setText(f'{y:+d}°')
        self.screen.posn=(x,y)
        if self.phase=='demo': self.screen.update()
        marks=self.motion.marks
        self.caption.setText('      '.join(f'{k}   {x:+d}° / {y:+d}°' for k,(x,y) in sorted(marks.items()))
                             or 'Save two positions for a single camera move.')

    def reset(self,phase,msg):
        self.radio.permit.clear()
        self.phase=phase
        self.motion=Motion(armed=phase=='demo',tested=phase=='demo')
        self.pending=self.test=False
        self.next_at=0
        self.key=None
        self.speed.setCurrentIndex(0)
        self.note(msg)
        self.sync()
        self.video()

    def toggle_demo(self):
        if self.phase=='demo':
            self.reset('idle','Practice ended. Scan for your powered-on gimbal.')
        elif self.phase=='idle':
            self.reset('demo','Practice only. Hold the arrow keys to frame a shot, then save A and B.')
        self.setFocus()

    def scan_now(self):
        if self.phase!='idle': return
        self.phase='scan'
        self.devices.clear()
        self.note('Looking for OMSE devices for five seconds…')
        self.sync()
        self.radio.request('scan')

    def link_click(self):
        if self.phase=='online':
            self.lock()
            self.phase='disconnecting'
            self.sync()
            self.radio.request('disconnect')
        elif self.phase=='idle' and self.devices.currentIndex()>=0:
            self.phase='connecting'
            self.device=self.devices.currentText()
            self.note('Checking the DJI Bluetooth service. No movement requested.')
            self.sync()
            self.radio.request('connect',self.device)

    def receive(self,op,data):
        if self.closed:return
        if op=='devices':
            self.devices.addItems(data)
            if data: self.devices.setCurrentIndex(0)
            self.reset('idle','Choose your OMSE device and connect.' if data else
                    'No OMSE found. Power it on, turn off Bluetooth on the Pixel, then scan again.')
        elif op=='online':
            self.reset('online','Bluetooth connected. Confirm your gimbal can move freely before testing.')
        elif op in ('offline','error'):
            self.devices.clear()
            self.reset('idle',data or 'Disconnected. Movement locked.')
        elif op in ('sent','cancel') and self.phase=='online':
            self.pending=False
            self.next_at=time.monotonic()+PERIOD
            if op=='sent':
                self.motion.apply(*data)
            elif self.test:
                self.test=False
                self.lock()
            self.sync()

    def ask(self,title,question):
        return QMessageBox.question(self,title,question,QMessageBox.Yes|QMessageBox.No,QMessageBox.No)==QMessageBox.Yes

    def arm_click(self):
        m=self.motion
        if self.phase!='online' or self.pending or self.test: return
        if m.armed:
            self.lock()
            return
        if not m.tested:
            if not self.ask('Test one small movement',
                f'Is {self.device} your Osmo Mobile SE?\n\nThis unofficial control method is unverified on the SE. '
                'Unexpected movement or hardware damage is possible. Secure the phone and tripod, clear the full movement area and keep the power button in reach.\n\nSend one 1° pan request now?'):
                return
        if self.phase!='online' or not self.radio.ready.is_set() or m is not self.motion: return
        self.radio.permit.set()
        if not m.tested:
            self.test=True
            self.note('Testing one 1° pan. Watch the gimbal.')
            self.dispatch((1,0))
        else:
            m.armed=True
            self.note('Movement enabled. Use the arrow keys or click the pad.')
        self.setFocus()
        self.sync()

    def finish_test(self):
        self.test=False
        self.radio.permit.clear()
        m=self.motion
        ok=self.ask('Check the gimbal','Did it make one small, controlled pan and stop normally?\n\nChoose Yes only if you saw it move as expected. This enables the controls and sets the new position as your origin.')
        if self.phase!='online' or m is not self.motion or not self.radio.ready.is_set():return
        if ok:
            m.home()
            m.tested=m.armed=True
            self.radio.permit.set()
            self.note('Movement enabled. Positions are estimates relative to this new origin.')
        else:
            self.note('Movement locked. If the test failed, disconnect and use the physical joystick.')
        self.sync()
        self.setFocus()

    def lock(self):
        self.radio.permit.clear()
        self.test=False
        self.key=None
        self.motion.lock()
        self.note('Movement locked. A step already sent can still finish.')
        self.sync()

    def halt(self):
        self.key=None
        self.motion.stop()
        if self.test:
            self.lock()
            return
        self.note('Stopped sending moves. Any step already sent can still finish.')
        self.sync()

    def press(self,d):
        if not self.motion.armed or self.test: return
        self.motion.stop()
        self.motion.held=d
        self.note('Manual movement. Release to stop.')
        self.tick()

    def release(self):
        if self.motion.held:
            self.motion.held=None
            self.note('Ready. Offsets track commands and can drift from the physical position.')
            self.sync()

    def zero_here(self):
        if not self.zero.isEnabled(): return
        if self.motion.marks and not self.ask('Reset origin','Use this position as zero and clear both saved marks?'):return
        if self.motion.armed:
            self.motion.home()
            self.note('Origin set here. No motion requested.')
            self.sync()

    def save(self,k):
        if self.motion.armed and not self.pending and not self.motion.path and not self.motion.held:
            self.motion.marks[k]=self.motion.position
            self.note(f'Saved {k} for this session.')
            self.sync()

    def go(self,k):
        if not self.motion.armed:return
        marks=dict(self.motion.marks,O=(0,0))
        if not all(n in marks for n in k):return
        self.motion.route(*(marks[n] for n in k))
        self.note('Moving to origin.' if k=='O' else 'Moving to '+' then '.join(k)+'. Press Space to stop.')
        self.sync()
        self.tick()

    def dispatch(self,d):
        self.next_at=time.monotonic()+PERIOD
        if self.phase=='demo':
            self.motion.apply(*d)
        elif self.phase=='online' and not self.pending and self.radio.ready.is_set() and self.radio.permit.is_set():
            self.pending=True
            self.radio.request('move',d)
        self.sync()

    def tick(self):
        if self.pending or time.monotonic()<self.next_at:return
        if self.test:
            self.finish_test()
            return
        m=self.motion
        if not m.armed or not (m.path or m.held):return
        route=bool(m.path)
        d=m.next_step()
        if d:self.dispatch(d)
        else:
            self.note('Check the framing in the preview.' if route else 'Travel limit. Move back toward the origin.')
            self.sync()

    def eventFilter(self,obj,event):
        if self.closed:return False
        kind=event.type()
        if kind==QEvent.WindowDeactivate and obj is self:
            if self.phase=='demo':
                self.motion.stop()
                self.sync()
            elif self.motion.armed or self.test:self.lock()
            self.key=None
        if self.pages.currentIndex()!=0:return False
        if kind not in (QEvent.KeyPress,QEvent.KeyRelease) or not self.isActiveWindow() or QApplication.activeModalWidget():
            return False
        key=event.key()
        if key in (Qt.Key_Escape,Qt.Key_Space) and self.phase in ('demo','online'):
            if kind==QEvent.KeyPress and not event.isAutoRepeat():
                if key==Qt.Key_Escape and self.phase=='online':self.lock()
                else:self.halt()
            return True
        if key in DIRS and self.motion.armed and not QApplication.activePopupWidget():
            if event.isAutoRepeat():return True
            if kind==QEvent.KeyPress:
                self.key=key
                self.press(DIRS[key])
            elif self.key==key:
                self.key=None
                self.release()
            return True
        return False

    def closeEvent(self,event):
        if self.gallery.transferring:
            event.ignore()
            self.page(1)
            self.gallery.note.setText('Finish or cancel the copy before closing PocketDock.')
            return
        self.closed=True
        self.gallery.shutdown()
        self.clock.stop()
        self.stream.stop()
        QApplication.instance().removeEventFilter(self)
        self.preview.close()
        self.radio.shutdown()
        super().closeEvent(event)

if __name__=='__main__':
    app=QApplication(sys.argv)
    if '--self-check' in sys.argv:
        from bleak.backends.winrt.scanner import BleakScannerWinRT
        from pixeldrop import Files
        panel=Desk()
        panel.clock.stop()
        panel.stream.stop()
        assert (HERE/'thumbs.jar').is_file() and (HERE/'Setup.txt').is_file()
        assert (preview.ROOT/'PixelMirror.exe').is_file()
        assert panel.gallery.send.text().startswith('Send to Pixel')
        panel.close()
        sys.exit(0)
    mutex=QSharedMemory('PocketDock-Local-1')
    if not mutex.create(1):
        QMessageBox.information(None,'PocketDock','PocketDock is already open. Select it on the taskbar.')
        sys.exit(0)
    window=Desk()
    window.show()
    if '--gallery' in sys.argv:window.page(1)
    sys.exit(app.exec())
