"""Finite movements only. Angles describe requested offsets from a user-set origin."""
from dataclasses import dataclass, field
import struct

SERVICE = '0000fff0-0000-1000-8000-00805f9b34fb'
NOTIFY = SERVICE.replace('fff0', 'fff4')
WRITE = SERVICE.replace('fff0', 'fff5')
PERIOD = 0.3
PAN, TILT = 45, 20

def eligible(name):
    return bool(name and name.strip().upper().startswith('OMSE'))

def frame(dx, dy):
    # Relative angle layout from alkersan/om-research, MIT (NOTICE.txt).
    if not all(type(n) is int and abs(n) <= 3 for n in (dx,dy)) or not (dx or dy):
        raise ValueError('Invalid step')
    body = bytes.fromhex('02 04 01 00 00 04 14') + struct.pack('<hhhBB', dx*10, 0, dy*10, 4, 3)
    crc = 0xdf0c
    for b in body:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ (0x8408 if crc & 1 else 0)
    return bytes.fromhex('55 15 04 a9') + body + struct.pack('<H', crc)

def bounded(x,y):
    return -PAN <= x <= PAN and -TILT <= y <= TILT

@dataclass
class Motion:
    armed: bool = False
    tested: bool = False
    position: tuple = (0,0)
    marks: dict = field(default_factory=dict)
    path: list = field(default_factory=list)
    held: tuple | None = None
    step: int = 1

    def stop(self):
        self.held = None
        self.path.clear()

    def lock(self):
        self.stop()
        self.armed = False

    def home(self):
        self.stop()
        self.position = (0,0)
        self.marks.clear()

    def route(self, *points):
        self.stop()
        if self.armed and self.tested and all(bounded(*pt) for pt in points):
            self.path.extend(points)

    def next_step(self):
        if not self.armed or not self.tested:
            return
        x,y = self.position
        while self.path and self.position == self.path[0]:
            self.path.pop(0)
        if self.path:
            tx,ty = self.path[0]
            # Follow a straight line between marks with integer-degree increments.
            vx,vy = tx-x,ty-y
            scale = min(1,self.step/max(abs(vx),abs(vy)))
            dx,dy = round(vx*scale),round(vy*scale)
        elif self.held:
            dx,dy = (v*self.step for v in self.held)
        else:
            return
        dx = max(-PAN,min(PAN,x+dx))-x
        dy = max(-TILT,min(TILT,y+dy))-y
        if dx or dy:
            return dx,dy
        self.stop()

    def apply(self,dx,dy):
        x,y = self.position
        frame(dx,dy)
        if not bounded(x+dx,y+dy):
            raise ValueError('Travel limit')
        self.position = x+dx,y+dy
