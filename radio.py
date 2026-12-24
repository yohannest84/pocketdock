"""Run BLE on one worker loop. The UI authorizes at most one write at a time."""
import asyncio, threading
from PySide6.QtCore import QObject, Signal
from bleak import BleakClient, BleakScanner
from motion import SERVICE, WRITE, NOTIFY, eligible, frame

async def discover():
    ads = await BleakScanner.discover(timeout=5, return_adv=True)
    found = {}
    for dev,ad in ads.values():
        name = ad.local_name or dev.name
        if eligible(name):
            found[f'{name}   ·   {dev.address[-5:]}'] = dev
    return found

async def endpoints(client):
    service = client.services.get_service(SERVICE)
    out = service.get_characteristic(WRITE) if service else None
    incoming = service.get_characteristic(NOTIFY) if service else None
    if not out or not incoming or not {'write','write-without-response'}.intersection(out.properties):
        raise RuntimeError('The expected DJI Bluetooth controls are unavailable.')
    await client.start_notify(incoming,lambda sender, data: None)
    return out

async def send(client,out,dx,dy):
    data = frame(dx,dy)
    reply = 'write-without-response' not in out.properties
    size = max(20, client.mtu_size-3) if reply else out.max_write_without_response_size
    if size < 20:
        raise RuntimeError('Unsupported Bluetooth packet size')
    for offset in range(0,len(data),size):
        await client.write_gatt_char(out,data[offset:offset+size],response=reply)

class Radio(QObject):
    event = Signal(str,object)
    def __init__(self):
        super().__init__()
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever,daemon=True)
        self.thread.start()
        self.client = None
        self.devices = {}
        self.ready = threading.Event()
        self.permit = threading.Event()
        self.closing = False

    def request(self,op,arg=None):
        if op=='disconnect':
            self.permit.clear()
            self.ready.clear()
        return asyncio.run_coroutine_threadsafe(self._run(op,arg),self.loop)

    def lost(self,client):
        if client is self.client:
            self.ready.clear()
            self.permit.clear()
            self.client = None
            if not self.closing:
                self.event.emit('error','Bluetooth disconnected. Reconnect to continue.')

    async def drop(self):
        self.ready.clear()
        self.permit.clear()
        old,self.client = self.client,None
        if old:
            try:
                await asyncio.wait_for(old.disconnect(),3)
            except Exception:
                pass

    async def _run(self,op,arg):
        try:
            if op=='scan':
                self.devices = await discover()
                self.event.emit('devices',list(self.devices))
            elif op=='connect':
                if arg not in self.devices or not eligible(arg):
                    raise ValueError('Scan again and choose an OMSE device.')
                client = BleakClient(self.devices[arg],disconnected_callback=self.lost,
                                     timeout=12,winrt={'use_cached_services':False})
                self.client = client
                await asyncio.wait_for(client.connect(),15)
                self.out = await asyncio.wait_for(endpoints(client),6)
                if self.client is not client or not client.is_connected:
                    raise RuntimeError('Link lost during setup.')
                self.ready.set()
                self.event.emit('online',arg)
            elif op=='disconnect':
                await self.drop()
                if not self.closing:
                    self.event.emit('offline',None)
            elif op=='move':
                if not (self.permit.is_set() and self.ready.is_set() and self.client and self.client.is_connected):
                    self.event.emit('cancel',None)
                    return
                await asyncio.wait_for(send(self.client,self.out,*arg),1.5)
                self.event.emit('sent',arg)
        except Exception as e:
            self.ready.clear()
            self.permit.clear()
            await self.drop()
            if not self.closing:
                self.event.emit('error',str(e)[:170] or 'Connection timed out. Check the gimbal and try again.')

    def shutdown(self):
        self.closing = True
        self.permit.clear()
        try:
            self.request('disconnect').result(timeout=3.5)
        except Exception:
            pass
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(1)
