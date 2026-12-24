from PySide6.QtCore import Qt, QPointF, QRectF, Signal
from PySide6.QtGui import QPainter,QColor,QPen,QFont,QLinearGradient,QPolygonF,QBrush
from PySide6.QtWidgets import QWidget

def logo(p):
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#bcfa71'))
    p.drawRoundedRect(QRectF(0,0,48,48),13,13)
    p.setPen(QPen(QColor('#102022'),3.1,Qt.SolidLine,Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawEllipse(QPointF(24,24),10,10)
    for n in range(4):
        p.drawLine(24,7,24,14)
        p.translate(24,24)
        p.rotate(90)
        p.translate(-24,-24)

class Monitor(QWidget):
    clicked = Signal()
    def __init__(self):
        super().__init__()
        self.mode = 'offline'
        self.posn = (0,0)
        self.setMinimumSize(360,235)
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self,event):
        if self.mode!='demo':
            self.clicked.emit()

    def paintEvent(self,event):
        w,h = self.width(),self.height()
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(),QColor('#090e12'))
        if self.mode=='live':
            p.end()
            return
        cx,cy=w//2,h//2
        def text(y,s,size,color,bold=False):
            p.setPen(QColor(color))
            p.setFont(QFont('Segoe UI',size,QFont.DemiBold if bold else QFont.Normal))
            p.drawText(0,y-18,w,36,Qt.AlignCenter,s)
        if self.mode=='demo':
            p.save()
            p.translate(cx-self.posn[0]*w/68,cy+self.posn[1]*h/49)
            p.scale(w/680,h/400)
            sky = QLinearGradient(0,-380,0,100)
            for a,c in [(0,'#173458'),(.48,'#648da6'),(.77,'#f7bb88'),(1,'#fce9b3')]:
                sky.setColorAt(a,QColor(c))
            p.fillRect(-1100,-500,2200,1000,sky)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor('#fff0af'))
            p.drawEllipse(QPointF(110,-31),41,41*w*400/(680*h))
            def ridge(coords,c):
                p.setBrush(QColor(c))
                p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in coords+[ (1100,600),(-1100,600) ]]))
            ridge([(-1100,60),(-635,-100),(-470,-55),(-265,-123),(-100,-40),(-20,-66),(88,15),(130,38),(370,-45),(515,30),(672,-80),(1100,0)],'#786d80')
            ridge([(-1100,60),(-590,-30),(-426,15),(-219,-74),(-42,29),(90,63),(269,-30),(410,45),(670,-50),(1100,20)],'#475874')
            p.fillRect(-1100,64,2200,550,QColor('#2a505e'))
            for i in range(1,44):
                p.fillRect(82+(i*79)%40,64+i*3,6+i%6*7,1,QColor('#b08f79'))
            ridge([(-1100,30),(-540,135),(-301,7),(-78,90),(-26,104),(-225,149),(-370,280),(-80,370),(305,136),(180,100),(459,-26),(734,89),(1100,-25)],'#112e38')
            p.restore()
        else:
            p.setPen(QPen(QColor('#1c272d'),1))
            for x in range(cx%32,w,32):
                for y in range(cy%32,h,32):
                    p.drawPoint(x,y)
            p.setPen(QPen(QColor('#acdf80'),2.5,Qt.SolidLine,Qt.RoundCap))
            p.drawRoundedRect(cx-30,cy-58,60,37,6,6)
            p.drawEllipse(QPointF(cx,cy-40),9,9)
            p.drawLine(cx+18,cy-50,cx+21,cy-50)
            p.drawLine(cx,cy-20,cx,cy-12)
            p.drawLine(cx-12,cy-12,cx+12,cy-12)
            text(cy+24,'Open your Pixel preview',14,'#e8efef',True)
            text(cy+55,'Use Mirror My Pixel, then open Camera on your phone.',10,'#9aafb8')
        p.setPen(QPen(QColor('#9aafbb' if self.mode!='demo' else '#ffffff'),1.4))
        for x,dx in [(21,1),(w-21,-1)]:
            for y,dy in [(21,1),(h-21,-1)]:
                p.drawLine(x,y,x+dx*20,y)
                p.drawLine(x,y,x,y+dy*20)
        if self.mode=='demo':
            p.drawLine(cx-13,cy,cx+13,cy)
            p.drawLine(cx,cy-13,cx,cy+13)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor('#162634'))
            p.drawRoundedRect(35,32,164,26,6,6)
            p.setFont(QFont('Segoe UI',9,QFont.Bold))
            p.setPen(QColor('#d6f8ff'))
            p.drawText(35,32,164,26,Qt.AlignCenter,'PRACTICE  /  NO MOTORS')
        p.end()
