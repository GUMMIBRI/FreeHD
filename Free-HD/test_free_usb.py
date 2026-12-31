"""Offline Pro X checks. Every device API exercised here is a fake."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import struct
import time
import tkinter as tk
import unittest

from test_pod_link import inbound
import prox_usb as usb
import win_prox as windows

def active():
    raw=bytearray(4096)
    raw[:4]=b'Test'
    struct.pack_into('<I',raw,32,0x1000c)
    for i in range(12):
        struct.pack_into('<II',raw,40+256*i,[0x7000b,0x7ffff,0x1070010,0x107ffff][i] if i<4 else 0x20dffff,
                         [0x5070005,0x5080000,0x5070006,0x5080003][i] if i<4 else 0x5000000+i-4)
    return bytes(raw)

def control(n,val):
    return inbound(0x22,struct.pack('<iii',0,n,val))

def stream(first,second=None,slot=52):
    return (control(0,0)+control(9,7)+control(8,52)+inbound(0x29,struct.pack('<i16s',7,b'USER 3'))+
            inbound(1,first)+inbound(1,second or first)+control(9,7)+control(8,slot))

class Transport:
    def __init__(self,data,step=64):
        self.data,self.step=data,step
        self.requests=[]
        self.closed=False
    def __enter__(self):return self
    def __exit__(self,*a):self.closed=True
    def write(self,data):self.requests.append(data)
    def read(self):
        block,self.data=self.data[:self.step],self.data[self.step:]
        return block

class TestUsb(unittest.TestCase):
    def test_fragments(self):
        data=stream(active())
        for size in (1,3,64,256,512,4096):
            io=Transport(data,size)
            cap=usb.Reader(io,lambda:False).capture()
            self.assertEqual(cap.inbound,data)
            self.assertEqual(io.requests[0],bytes.fromhex('0c00010002000a400109002100000000'))
            self.assertEqual(io.requests[4],bytes.fromhex('0c00010002000a4001090000ffffffff'))
            self.assertEqual([(x[11],struct.unpack_from('<i',x,12)[0]) for x in io.requests],
                             [(33,0),(33,9),(33,8),(40,7),(0,-1),(0,-1),(33,9),(33,8)])
            self.assertEqual(cap.selection.names,{7:'USER 3'})
            self.assertEqual(usb.validated_body(cap)[40:44],bytes.fromhex('0007000b'))
            self.assertEqual(usb.restore(data),cap)

    def test_mixed_snapshots(self):
        tone=active()
        trace=stream(tone)
        end=control(9,7)+control(8,52)
        split=len(trace)-len(end)
        changes=[inbound(1,b'Swap'+tone[4:]),
                 inbound(0x29,struct.pack('<i16s',7,b'Changed')),
                 control(9,6),control(8,50)]
        for op in (0x11,0x13,0x14,0x16,0x2d,0x2e,0x2f,0x30,0x31,0x32,0x36):
            changes.append(inbound(op,bytes(20)))
        for event in changes:
            with self.subTest(op=event[11]),self.assertRaises(ValueError):
                usb.restore(trace[:split]+event+end)
        for event in (inbound(0x29,struct.pack('<i16s',2,b'Other')),
                      inbound(0x24,bytes(8)),control(8,52)):
            self.assertEqual(usb.restore(trace[:split]+event+end).raw,tone)
        for tail in (b'x',control(8,53)):
            io=Transport(trace+tail,4096)
            with self.assertRaises(ValueError):
                usb.Reader(io,lambda:False).capture()

    def test_every_address(self):
        raw=active()
        for bank in range(8):
            name=f"Bank {bank}"
            for slot in range(64):
                location=control(9,bank)+control(8,slot)
                trace=control(0,0)+location+inbound(0x29,struct.pack('<i16s',bank,name.encode()))+inbound(1,raw)*2+location
                io=Transport(trace,1+(bank*64+slot))
                cap=usb.Reader(io,lambda:False).capture()
                self.assertEqual((cap.selection.bank,cap.selection.preset),(bank,slot))
                self.assertEqual(cap.selection.names[bank],name)
                self.assertEqual(io.requests[3],usb.query(0x28,bank))
                self.assertEqual(usb.restore(cap.inbound),cap)

    def test_interrupt_each_request(self):
        raw=stream(active())
        for n in range(1,9):
            for error in (InterruptedError,TimeoutError):
                io=Transport(raw)
                reader=usb.Reader(io,lambda:error is InterruptedError and len(io.requests)==n)
                def tick():
                    return reader.limit if len(io.requests)==n else reader.limit-1
                with patch.object(usb.time,'monotonic',tick),self.assertRaises(error):
                    reader.capture()
                self.assertEqual(len(io.requests),n)

    def test_refusals(self):
        raw=active()
        data=stream(raw)
        for x in (data[:-1],data+b'x',data[4:],b'\x00'+data[1:],data[:8]+b'1234'+data[12:],
                  stream(raw,b'Fail'+raw[4:]),stream(raw,slot=53),stream(raw,slot=91),
                  data[:5]+b'\x80'+data[6:],stream(raw[:32]+b'bad!'+raw[36:])):
            with self.assertRaises(ValueError):usb.restore(x)
        raw=bytearray(raw)
        raw[55]=13
        with self.assertRaises(ValueError):usb.validated_body(usb.restore(stream(raw)))
        for args in ((2,-1),(0x21,10),(0x28,8),(0x27,12),(0,0)):
            with self.assertRaises(ValueError):usb.query(*args)
        io=Transport(data)
        with self.assertRaises(InterruptedError):usb.Reader(io,lambda:True).capture()
        reader=usb.Reader(io,lambda:False)
        reader.limit=0
        with self.assertRaises(TimeoutError):reader.capture()
        self.assertFalse(io.requests)

    def test_no_legacy_open(self):
        node=windows.Node('demo','L6PODHDPROSE',())
        ready=windows.Node('demo','WinUSB',())
        with patch.object(windows,'nodes') as nodes, patch.object(windows,'paths') as paths:
            for choices in ([],[node],[ready,ready],[node,ready]):
                nodes.return_value=choices
                with self.assertRaises(ValueError):
                    with windows.WinUSB():self.fail("Unexpected handle")
            paths.assert_not_called()
            io=windows.WinUSB()
            with patch.object(io,'transfer') as transfer:
                with self.assertRaises(ValueError):io.write(b'forbidden')
                transfer.assert_not_called()


    def test_windows_control_path(self):
        # Fake the Windows API boundary, including a composite parent and bad endpoints.
        c=windows.c
        def simulate(valid,disconnect=False):
            events=[]
            io=Transport(stream(active()),64)
            def handle(pointer,value):
                c.cast(pointer,c.POINTER(windows.H))[0]=value
                return 1
            def call(dll,name,result,*types):
                def run(*args):
                    events.append((name,args[:2]))
                    if name=='CreateFileW':return 10
                    if name=='WinUsb_Initialize':return handle(args[1],11)
                    if name=='WinUsb_GetAssociatedInterface':
                        return handle(args[2],12) if args[1]==0 else 0
                    if name=='WinUsb_QueryInterfaceSettings':
                        args[2][2]=args[0].value-11
                        args[2][4]=2
                    if name=='WinUsb_QueryPipe':
                        p=c.cast(args[3],c.POINTER(windows.Pipe)).contents
                        p.kind=2
                        p.packet=64
                        p.id=(0x81 if valid else 0x86) if args[2] else 1
                    if name in ('WinUsb_WritePipe','WinUsb_ReadPipe'):
                        self.assertEqual(args[0].value,12)
                        if name=='WinUsb_WritePipe':
                            self.assertEqual(args[1],1)
                            data=bytes(args[2])
                            io.write(data)
                        else:
                            self.assertEqual(args[1],129)
                            if disconnect and len(io.requests)==5 and len(io.data)<8000:
                                c.set_last_error(1167)  # ERROR_DEVICE_NOT_CONNECTED
                                return 0
                            data=io.read()
                            c.memmove(args[2],data,len(data))
                        c.cast(args[4],c.POINTER(windows.U))[0]=len(data)
                    return 1
                return run
            with patch.object(windows,'system'),patch.object(windows,'api',call),patch.object(windows,'identify'),patch.object(windows,'paths',return_value=['fake']):
                if disconnect:
                    with self.assertRaises(OSError) as err:
                        with windows.WinUSB() as transport:
                            usb.Reader(transport,lambda:False).capture()
                    self.assertEqual(err.exception.winerror,1167)
                    self.assertIsNone(transport.handle)
                    self.assertEqual(len(io.requests),5)
                elif valid:
                    with windows.WinUSB() as transport:
                        self.assertEqual(usb.Reader(transport,lambda:False).capture().raw,active())
                    self.assertEqual(len(io.requests),8)
                else:
                    with self.assertRaises(ValueError):
                        with windows.WinUSB():self.fail('Incorrect pipe accepted')
                    self.assertFalse(io.requests)
            self.assertEqual([k for k,_ in events[-3:]],['WinUsb_Free','WinUsb_Free','CloseHandle'])
        simulate(False)
        simulate(True,disconnect=True)
        simulate(True)

    def test_local_preset(self):
        from rig_data import Rig
        from slot_editor import Editor
        from studio import Studio
        import usb_panel
        base=Path(__file__).resolve().parents[2]
        files=[p for leaf in ('free-hd-preview10/Pair Lab v6','free-hd-preamp-lab7') for p in (base/leaf).glob('*.phf')]
        if not files:self.skipTest("Optional private lab images")
        for p in files:
            r=Rig(p)
            for i,(_,_,data) in enumerate(r.profile.factory):
                raw=b''.join(data[j:j+4][::-1] for j in range(0,len(data),4))
                state=usb.Snapshot()
                state.feed(1,raw)
                self.assertEqual(usb.validated_body(usb.Capture(state,raw,b'')),r.factory[i])
        raw=r.profile.factory[500][2]
        trace=stream(b''.join(raw[j:j+4][::-1] for j in range(0,len(raw),4)))
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        errors=[]
        root.report_callback_exception=lambda *e:errors.append(e)
        with TemporaryDirectory() as folder, patch.object(windows,'identify') as check, patch.object(windows,'WinUSB') as device:
            live=Studio(root,Editor(root,library_dir=Path(folder)),files[-1]).live
            root.update()
            check.side_effect=ValueError("Line 6 driver")
            live.usb_btn.invoke()
            root.update()
            panel=live.usb_panel
            self.assertEqual(panel.read['state'],'disabled')
            panel.read.invoke()
            device.assert_not_called()
            io=device.return_value=Transport(trace)
            check.side_effect=None
            panel.scan.invoke()
            live.rig.rename("Keep")
            live.choose(0,True)
            old=live.rig.data
            # Disconnect halfway through the first preset. No stale preview or draft edit.
            class LostLink(Transport):
                def read(self):
                    if len(self.data)<len(trace)-2000:
                        raise OSError("POD disconnected")
                    return super().read()
            lost=device.return_value=LostLink(trace)
            panel.read.invoke()
            end=time.monotonic()+3
            while panel.busy and time.monotonic()<end:
                root.update()
                time.sleep(.01)
            self.assertFalse(panel.busy)
            self.assertTrue(lost.closed)
            self.assertIsNone(panel.cap)
            self.assertEqual(panel.copy['state'],'disabled')
            self.assertEqual(panel.save['state'],'disabled')
            self.assertIn('POD disconnected',panel.status['text'])
            self.assertEqual(old,live.rig.data)
            device.return_value=io
            panel.read.invoke()
            end=time.monotonic()+3
            while panel.busy and time.monotonic()<end:
                root.update()
                time.sleep(.01)
            self.assertTrue(io.closed)
            self.assertIn('Treadplate',panel.blocks['text'])
            from dt_power import preset_summary,CLEAR
            for side in range(2):
                self.assertIn(preset_summary(r.factory[500],side),panel.blocks['text'])
            self.assertIn('14A',panel.origin['text'])
            self.assertEqual(old,live.rig.data)
            dest=Path(folder)/'offline.gbci'
            with patch.object(usb_panel.filedialog,'asksaveasfilename',return_value=str(dest)):panel.save.invoke()
            self.assertEqual(dest.read_bytes(),trace)
            with patch.object(usb_panel.filedialog,'askopenfilename',return_value=str(dest)):panel.load.invoke()
            self.assertIn('SAVED CAPTURE',panel.origin['text'])
            live.rig.set_dt(1,0,6)
            with patch.object(usb_panel.messagebox,'askokcancel',return_value=True):panel.copy.invoke()
            self.assertEqual(live.rig.data,r.factory[500])
            self.assertEqual(live.rig.dt_rows[0],CLEAR)
            live.undo()
            self.assertEqual(live.rig.data,old)
            self.assertEqual(live.rig.dt_rows[0][1][0],6)
            self.assertFalse(errors,errors)

if __name__=='__main__':unittest.main()
