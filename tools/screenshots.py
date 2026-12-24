"""Capture hidden Qt widgets with generated sample media, without connecting hardware."""
from pathlib import Path
import sys
from unittest.mock import patch
from datetime import datetime
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from desk import Desk, QApplication, Qt
from pixelmedia import Media
from PySide6.QtGui import QColor,QPainter,QLinearGradient,QPixmap,QPolygonF
from PySide6.QtCore import QPointF
import random

def sample(n):
    r=random.Random(100+n)
    pix=QPixmap(432,256)
    p=QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    colors=[
        ('#4b6e96','#fbd49a','#ffdeab','#6f6792','#414566','#20283b'),
        ('#17445e','#9bd6c9','#f6ebbe','#40899b','#185367','#0d3341'),
        ('#b96364','#fbb781','#ffeeb5','#b3634b','#773b3a','#412536'),
        ('#1b2b56','#797ab3','#e1dcff','#514c7e','#303562','#171d39'),
        ('#719993','#fbdd9e','#fff5c9','#829974','#527759','#1e493d')
    ][(n*3+n//5)%5]
    sky=QLinearGradient(0,0,0,200)
    sky.setColorAt(0,QColor(colors[0]))
    sky.setColorAt(1,QColor(colors[1]))
    p.fillRect(pix.rect(),sky)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(colors[2]))
    x,y=r.randint(50,370),r.randint(40,126)
    radius=r.randint(22,49)
    p.drawEllipse(QPointF(x,y),radius,radius)
    for k in range(3):
        p.setBrush(QColor(colors[3+k]))
        ridge=[QPointF(j,125+39*k+r.randint(-69,38)) for j in range(-20,580,r.randint(55,118))]
        p.drawPolygon(QPolygonF(ridge+[QPointF(600,265),QPointF(-20,265)]))
    p.end()
    return pix

app=QApplication([])
def snap(name):
    app.processEvents()
    assert window.grab().save(str(ROOT/'docs'/(name+'.png')))
with patch('preview.pixel',return_value=None),patch('gallery.Gallery.submit'):
    window=Desk()
    window.setAttribute(Qt.WA_DontShowOnScreen)
    window.resize(1160,744)
    window.show()
    window.clock.stop()
    window.stream.stop()
    snap('camera')
    window.toggle_demo()
    window.motion.position=(-12,4)
    window.save('A')
    window.motion.position=(14,7)
    window.save('B')
    window.note('Practice only. Use the arrows to explore a move between A and B.')
    snap('practice')
    window.toggle_demo()
    window.page(1)
    g=window.gallery
    g.serial='sample'
    g.summary.setText('Pixel 8 Pro')
    g.loading=False
    g.refresh.setEnabled(True)
    g.send.setEnabled(True)
    g.album.addItems(['All folders','DCIM/Camera','Download/PocketDock'])
    for i in range(40):
        video=i%3!=1
        name=('Trail' if video else 'Vista')+f'_{i+1:02d}'+('.mp4' if video else '.jpg')
        item=Media(i,video,((53+i*19) if video else 3+i%6)*2**20,
            int(datetime(2026,5,18,16).timestamp())-i*5300,(11+5*i)*1000,'/storage/emulated/0/DCIM/Camera/'+name)
        g.files.append(item)
        g.images[item]=sample(i)
    g.filter()
    for i in (0,2,4):g.grid.item(i).setSelected(True)
    snap('gallery')
    g.kind.setCurrentIndex(1)
    g.search.setText('Trail_1')
    g.grid.item(1).setSelected(True)
    snap('videos')
    g.busy(True)
    g.started-=6
    g.update_copy(131*2**20,243*2**20,0)
    snap('transfer')
    g.busy(False)
    g.note.setText('Sent 3 files to Downloads / PocketDock. Refresh for new media.')
    g.kind.setCurrentIndex(0)
    g.search.clear()
    g.note.setText('Sent 3 files to Downloads / PocketDock. Refresh for new media.')
    snap('send')
    window.close()
