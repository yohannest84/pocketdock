"""Gallery for PocketDock. The UI only requests thumbnails for visible tiles."""
from concurrent.futures import ThreadPoolExecutor
from collections import OrderedDict
from functools import partial
import threading,os,time,ctypes
from pathlib import Path
from PySide6.QtCore import Qt,QSize,QRect,QTimer,Signal,Slot,QEvent
from PySide6.QtGui import QPixmap,QPainter,QFont,QColor,QPen,QImage
from PySide6.QtWidgets import (QListWidget,QListWidgetItem,QAbstractItemView,QListView,
    QStyledItemDelegate,QStyle,QWidget,QVBoxLayout,QHBoxLayout,QLabel,QPushButton,
    QLineEdit,QComboBox,QProgressBar,QFileDialog,QSizePolicy,QApplication)
import pixelmedia as pm
import pixeldrop
import preview

def btn(s,fn,primary=False):
    w=QPushButton(s)
    w.setCursor(Qt.PointingHandCursor)
    if primary:w.setObjectName('primary')
    w.clicked.connect(lambda:fn())
    return w

def caption(s,kind='muted'):
    t=QLabel(s)
    t.setTextFormat(Qt.PlainText)
    t.setObjectName(kind)
    return t

def hrow(*widgets):
    layout=QHBoxLayout()
    layout.setSpacing(9)
    for w in widgets:
        if w is None: layout.addStretch()
        else:layout.addWidget(w)
    return layout

class Tile(QStyledItemDelegate):
    def __init__(self,grid):
        super().__init__(grid)
        self.grid=grid
    def sizeHint(self,option,index):return self.grid.gridSize()
    def paint(self,p,opt,index):
        entry=index.data(Qt.UserRole)
        selected=bool(opt.state & QStyle.State_Selected)
        box=opt.rect.adjusted(5,4,-5,-5)
        w=box.width()
        pic=QRect(box.left()+2,box.top()+2,w-4,box.height()-55)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setPen(QPen(QColor('#bcfa81'),2) if selected else Qt.NoPen)
        p.setBrush(QColor('#243d32' if selected else '#1c252b'))
        p.drawRoundedRect(box,8,8)
        cached=self.grid.owner.images.get(entry)
        p.fillRect(pic,QColor('#0b1014'))
        if cached:
            scale=min(pic.width()/cached.width(),pic.height()/cached.height())
            area=QRect(0,0,round(cached.width()*scale),round(cached.height()*scale))
            area.moveCenter(pic.center())
            p.drawPixmap(area,cached)
        else:
            p.setFont(QFont('Segoe UI',10,QFont.DemiBold))
            p.setPen(QColor('#91a3ae'))
            p.drawText(pic,Qt.AlignCenter,('VIDEO' if entry.movie else 'PHOTO') if cached is False else '•••')
        if entry.movie:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(8,14,18,220))
            badge=QRect(pic.right()-83,pic.bottom()-27,78,22)
            p.drawRoundedRect(badge,5,5)
            p.setPen(QColor('white'))
            p.setFont(QFont('Segoe UI',9,QFont.DemiBold))
            p.drawText(badge,Qt.AlignCenter,'▶  '+entry.clock)
        if selected:
            b=QRect(pic.x()+8,pic.y()+8,22,22)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor('#bcfa81'))
            p.drawEllipse(b)
            p.setPen(QColor('#112017'))
            p.setFont(QFont('Segoe UI Symbol',11,QFont.Bold))
            p.drawText(b,Qt.AlignCenter,'✓')
        p.setFont(QFont('Segoe UI',9,QFont.DemiBold))
        p.setPen(QColor('#e9f0f3'))
        p.drawText(box.left()+9,pic.bottom()+5,w-18,21,Qt.AlignVCenter,
                   p.fontMetrics().elidedText(entry.name,Qt.ElideMiddle,w-18))
        p.setFont(QFont('Segoe UI',9))
        p.setPen(QColor('#a7bbc5'))
        p.drawText(box.left()+9,pic.bottom()+26,w-18,20,Qt.AlignVCenter,entry.date+'   ·   '+pm.pretty(entry.size))
        p.restore()

class Grid(QListWidget):
    def __init__(self,owner):
        super().__init__()
        self.owner=owner
        self.setViewMode(QListView.IconMode)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.setDragDropMode(QAbstractItemView.DragOnly)
        self.setDefaultDropAction(Qt.CopyAction)
        self.setDragEnabled(True)
        self.setUniformItemSizes(True)
        self.setGridSize(QSize(206,174))
        self.setItemDelegate(Tile(self))
        self.setStyleSheet('QListWidget { border:0; background:#101519; outline:none; }')
        self.verticalScrollBar().valueChanged.connect(lambda:owner.schedule())
    def resizeEvent(self,e):
        super().resizeEvent(e)
        width=self.viewport().width()
        cols=max(1,width//195)
        self.setGridSize(QSize(max(180,(width-1)//cols),174))
        self.owner.schedule()
    def startDrag(self,actions):
        if self.selectedItems():
            self.setState(QAbstractItemView.NoState)
            self.owner.do_drag()

class Gallery(QWidget):
    thumb=Signal(object,object,object)
    result=Signal(str,object,object)
    progress=Signal(object,object,int)
    def __init__(self):
        super().__init__()
        self.pool=ThreadPoolExecutor(max_workers=2,thread_name_prefix='Gallery')
        self.transfer_pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix="Pixel copy")
        self.result.connect(self.completed)
        self.thumb.connect(self.add_image)
        self.progress.connect(self.update_copy,Qt.QueuedConnection)
        self.pulse=QTimer(self,interval=500)
        self.pulse.timeout.connect(self.indicate_wait)
        self.generation=0
        self.images=OrderedDict()
        self.files=[]
        self.loading=self.drawing=self.transferring=self.closed=False
        self.serial=None
        self.lastfolder=''
        self.cancel=threading.Event()
        self.delayed=QTimer(self,singleShot=True,interval=160)
        self.delayed.timeout.connect(self.visible_thumbs)
        layout=QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(10)
        self.summary=caption('Pixel gallery','head')
        self.count=caption('')
        self.mirror=btn('Open Pixel',self.show_phone)
        self.refresh=btn('Refresh',self.load)
        self.send=btn('Send to Pixel…',self.pick_upload,True)
        self.send.setToolTip('Copy files to Downloads / PocketDock on the phone')
        self.send.setEnabled(False)
        self.setAcceptDrops(True)
        layout.addLayout(hrow(self.summary,self.count,None,self.mirror,self.refresh,self.send))
        self.kind=QComboBox()
        self.kind.addItems(['All media','Videos','Photos'])
        self.kind.setMinimumWidth(135)
        self.album=QComboBox()
        self.album.setFixedWidth(224)
        self.search=QLineEdit()
        self.search.setPlaceholderText('Search filenames')
        self.search.setClearButtonEnabled(True)
        self.search.setStyleSheet('QLineEdit {background:#192126; border:1px solid #39464e; border-radius:8px; padding:6px 12px; min-height:25px;}')
        self.all=btn('Select all',lambda:self.grid.selectAll())
        self.clear=btn('Clear',lambda:self.grid.clearSelection())
        layout.addLayout(hrow(self.kind,self.album,self.search,self.all,self.clear))
        self.grid=Grid(self)
        self.grid.itemSelectionChanged.connect(self.selected)
        self.kind.currentIndexChanged.connect(self.filter)
        self.album.currentIndexChanged.connect(self.filter)
        self.search.textChanged.connect(self.filter)
        self.placeholder=caption('Reading your Pixel…','head')
        self.placeholder.setAlignment(Qt.AlignCenter)
        self.placeholder.setWordWrap(True)
        layout.addWidget(self.placeholder,1)
        layout.addWidget(self.grid,1)
        self.note=caption('','status')
        self.note.setWordWrap(True)
        self.note.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Preferred)
        self.copy=btn('Copy to folder…',self.save,True)
        self.copy.setFixedWidth(182)
        self.cancel_btn=btn('Cancel copy',self.request_stop)
        self.open_folder=btn('Open folder',lambda:os.startfile(self.lastfolder))
        self.bar=QProgressBar()
        self.bar.setRange(0,1000)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(5)
        self.bar.setStyleSheet('QProgressBar { background:#253339; border:0 } QProgressBar::chunk {background:#bcfa81;}')
        self.bar.hide()
        self.open_folder.hide()
        self.cancel_btn.hide()
        layout.addWidget(self.bar)
        layout.addLayout(hrow(self.note,self.open_folder,self.cancel_btn,self.copy))
        self.hint=caption('Drag out to File Explorer or drop PC files here to send them to Downloads / PocketDock. Ctrl or Shift selects multiple items.')
        layout.addWidget(self.hint)
        self.selected()

    def show_phone(self):
        try:preview.show_phone()
        except OSError:self.note.setText('Open Mirror My Pixel from the desktop.')
    def submit(self,tag,fn,*args):
        token=self.generation
        def finished(f):
            if not self.closed:self.result.emit(tag,token,f)
        pool=self.transfer_pool if tag in ('copy','drag','upload') else self.pool
        pool.submit(fn,*args).add_done_callback(finished)
    def enter(self):
        if not self.transferring:self.load()
    def leave(self):
        self.delayed.stop()
    def load(self):
        if self.loading or self.transferring or self.closed:return
        self.generation+=1
        self.loading=True
        self.send.setEnabled(False)
        self.grid.hide()
        self.count.setText('')
        self.placeholder.setText('Reading your Pixel…')
        self.placeholder.show()
        self.summary.setText('Pixel gallery')
        self.refresh.setEnabled(False)
        self.copy.setEnabled(False)
        self.note.setText('Looking for photos and videos on the phone…')
        self.submit('library',pm.library)

    @Slot(object,object,object)
    def add_image(self,token,item,data):
        if token!=self.generation or self.closed:return
        image=QImage.fromData(data,'JPEG')
        self.images[item]=False if image.isNull() else QPixmap.fromImage(image)
        while len(self.images)>240:self.images.popitem(last=False)
        self.grid.viewport().update()

    @Slot(str,object,object)
    def completed(self,tag,token,f):
        if self.closed:return
        if tag=='library':
            self.loading=False
            self.refresh.setEnabled(True)
            try:
                serial,name,self.files=f.result()
            except Exception as e:
                self.files=[]
                self.images.clear()
                self.grid.clear()
                self.placeholder.setText(str(e) if isinstance(e,OSError) else pm.DISCONNECTED)
                self.note.setText('Check the Pixel connection and try Refresh.')
                self.serial=None
                return
            if self.serial!=serial:self.images.clear()
            self.serial=serial
            self.send.setEnabled(True)
            self.summary.setText(name)
            previous=self.album.currentText()
            self.album.blockSignals(True)
            self.album.clear()
            self.album.addItems(['All folders']+sorted({m.album for m in self.files},key=str.casefold))
            self.album.setCurrentIndex(max(0,self.album.findText(previous)))
            self.album.blockSignals(False)
            self.filter()
        elif tag=='thumb':
            self.drawing=False
            if token==self.generation:
                try:
                    entries=f.result()
                except Exception:
                    self.hint.setText('Previews unavailable. You can still copy files. Check the connection and click Refresh.')
                    self.failed=token
                    return

            self.schedule()
        elif tag in ('copy','drag','upload'):
            self.busy(False)
            self.open_folder.setVisible(tag=='copy' and os.path.isdir(self.lastfolder))
            try:
                count=f.result()
                if tag=='upload':
                    target=Path(count[0]).name if len(count)==1 else f'{len(count)} files'
                    self.note.setText(f'Sent {target} to Downloads / PocketDock. Refresh for new media.')
                elif tag=='drag':
                    self.note.setText(f'{count} item(s) sent to Windows.' if count else 'No files transferred. Drop into an Explorer folder or use Copy to folder.')
                else:
                    self.note.setText(f'Copied {count} item(s) to {self.lastfolder}')
            except pm.Stopped:
                self.note.setText('Copy cancelled. Completed files were kept.')
            except Exception as e:
                self.note.setText('Copy stopped. '+str(e)[:140])
            self.schedule()

    def filter(self):
        if self.loading or self.closed or not self.serial:return
        term=self.search.text().casefold().strip()
        kind=self.kind.currentIndex()
        album=self.album.currentText() if self.album.currentIndex()>0 else None
        self.grid.setUpdatesEnabled(False)
        self.grid.clear()
        for item in self.files:
            if kind and item.movie!=(kind==1):continue
            if album and item.album!=album:continue
            if term and term not in item.name.casefold():continue
            tile=QListWidgetItem()
            tile.setData(Qt.UserRole,item)
            tile.setData(Qt.AccessibleTextRole,item.name)
            tile.setToolTip(item.name+'\n'+item.album+'   ·   '+item.date+'   ·   '+pm.pretty(item.size))
            self.grid.addItem(tile)
        self.grid.setUpdatesEnabled(True)
        count=self.grid.count()
        self.grid.setVisible(bool(count))
        self.count.setText(f'{count:,} items   ·   Newest first')
        self.placeholder.setText('No matching photos or videos.' if self.files else 'No local media found. Unlock the Pixel and refresh.')
        self.placeholder.setVisible(not count)
        self.grid.scrollToTop()
        self.hint.setText('Drag out to File Explorer or drop PC files here to send them to Downloads / PocketDock. Ctrl or Shift selects multiple items.')
        self.selected()
        self.schedule()

    def schedule(self):
        if not self.closed and self.isVisible():self.delayed.start()

    def visible_thumbs(self):
        if (self.closed or not self.grid.isVisible() or self.loading or self.transferring or self.drawing
                or not self.serial or getattr(self,'failed',-1)==self.generation):return
        g=self.grid
        # Fixed-size, uniform tiles. Request only rows that intersect the viewport.
        area=g.viewport().rect()
        start=g.indexAt(area.topLeft()+QRect(0,0,12,2).bottomRight()).row()
        items=[]
        for n in range(max(0,start),g.count()):
            row=g.item(n)
            box=g.visualItemRect(row)
            if box.top()>area.bottom():break
            if not box.intersects(area):continue
            item=row.data(Qt.UserRole)
            if item not in self.images:
                items.append(item)
                if len(items)>=15:break
            else:self.images.move_to_end(item)
        if items:
            self.drawing=True
            self.submit('thumb',pm.thumbnails,self.serial,items,partial(self.thumb.emit,self.generation))

    def selection(self):
        return [t.data(Qt.UserRole) for t in self.grid.selectedItems()]
    def selected(self):
        if self.transferring:return
        items=self.selection()
        self.copy.setEnabled(bool(items) and not self.loading)
        self.clear.setEnabled(bool(items))
        self.all.setEnabled(bool(self.grid.count()))
        self.note.setText(f'{len(items)} selected   ·   {pm.pretty(sum(i.size for i in items))}' if items else 'Select photos or videos to copy.')
    def busy(self,flag):
        self.transferring=flag
        self.refresh.setEnabled(not flag)
        self.send.setEnabled(not flag and bool(self.serial))
        self.grid.setDragEnabled(not flag)
        self.cancel_btn.setEnabled(True)
        if flag:
            self.cancel.clear()
            self.bar.setRange(0,0)
            self.started=self.last_progress=time.monotonic()
            self.pulse.start()
        else:
            self.pulse.stop()
        self.bar.setVisible(flag)
        self.cancel_btn.setVisible(flag)
        self.copy.setVisible(not flag)
        self.open_folder.hide()
        if not flag:self.selected()

    def save(self):
        items=self.selection()
        if not items or self.loading or self.transferring:return
        folder=QFileDialog.getExistingDirectory(self,'Copy selected media to',self.lastfolder or str(Path.home()/'Pictures'))
        if not folder:return
        self.lastfolder=folder
        self.busy(True)
        self.note.setText('Copying originals…')
        self.submit('copy',pm.copy_to,self.serial,items,folder,self.cancel,self.progress.emit)

    def pick_upload(self):
        if self.loading or self.transferring or not self.serial:return
        files,_=QFileDialog.getOpenFileNames(self,'Send files to Downloads / PocketDock')
        if files:self.start_upload(files)

    def start_upload(self,files):
        if self.loading or self.transferring or not self.serial:return
        self.busy(True)
        self.note.setText('Sending to Downloads / PocketDock…')
        self.submit('upload',pm.send_to_pixel,self.serial,files,self.cancel,self.progress.emit)

    def can_drop(self,event):
        urls=event.mimeData().urls()
        return (self.send.isEnabled() and event.source() is None and urls
                and bool(event.possibleActions() & Qt.CopyAction) and all(u.isLocalFile() for u in urls))

    def dragEnterEvent(self,event):
        if self.can_drop(event):
            event.setDropAction(Qt.CopyAction)
            event.accept()
        else:event.ignore()

    def dropEvent(self,event):
        if not self.can_drop(event):
            event.ignore()
            return
        files=[url.toLocalFile() for url in event.mimeData().urls()]
        event.setDropAction(Qt.CopyAction)
        event.accept()
        self.start_upload(files)

    def request_stop(self):
        self.cancel.set()
        self.cancel_btn.setEnabled(False)
        self.note.setText('Cancelling transfer…')

    def indicate_wait(self):
        if self.cancel.is_set():return
        elapsed=int(time.monotonic()-self.last_progress)
        if elapsed>=4:
            self.note.setText(f'Waiting for data or a Windows prompt… {elapsed}s')

    @Slot(object,object,int)
    def update_copy(self,done,total,count):
        if not self.transferring or self.cancel.is_set():return
        self.last_progress=time.monotonic()
        self.bar.setRange(0,1000)
        self.bar.setValue(round(done*1000/max(1,total)))
        speed=pm.pretty(done/max(.1,self.last_progress-self.started))
        self.note.setText(f'{done/max(1,total):.0%}   ·   {pm.pretty(done)} of {pm.pretty(total)}   ·   {speed}/s   ·   {count} complete')

    def do_drag(self):
        if self.loading or self.transferring:return
        items=self.selection()
        if not items:return
        # Give the OLE thread mouse capture, and return immediately to Qt.
        ctypes.windll.user32.ReleaseCapture()
        self.busy(True)
        self.note.setText('Drop into a folder in File Explorer to copy.')
        self.submit('drag',pixeldrop.drag,self.serial,items,self.cancel,self.progress.emit)

    def shutdown(self):
        self.closed=True
        self.delayed.stop()
        self.cancel.set()
        self.pool.shutdown(wait=False,cancel_futures=True)
        self.transfer_pool.shutdown(wait=False,cancel_futures=True)
