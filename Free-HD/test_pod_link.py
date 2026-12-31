"""No device I/O. PC, bank selection and a synthetic inbound preset."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
import struct, tkinter as tk, unittest
import pod_link as link
from prox_reply import inspect,describe
from midi_panel import packet

def inbound(op,body):
    frame=bytes([1,64,0,op])+body
    frame=struct.pack('<HH',len(frame)//4,0x90a)+frame
    return b''.join(bytes([len(frame[i:i+60]),0,4 if i else 1,0])+frame[i:i+60] for i in range(0,len(frame),60))

def sample(amp=0x7000b):
    data=bytearray(4096)
    data[:4]=b'Test'
    struct.pack_into('<I',data,32,0x1000c)
    for i in range(12):struct.pack_into('<I',data,40+256*i,[amp,0x7ffff,0x1070010,0x107ffff][i] if i<4 else 0x200ffff)
    return inbound(0x22,struct.pack('<iii',0,9,7))+inbound(0x22,struct.pack('<iii',0,8,52))+inbound(0x29,struct.pack('<i16s',7,b'USER 3'))+inbound(1,data)

class Controls(unittest.TestCase):
    def test_events(self):
        for ch in range(1,17):
            for i in range(64):
                self.assertEqual(link.incoming(packet(ch,i),ch),('preset',i))
                self.assertIsNone(link.incoming(packet(ch,i),1+ch%16))
            for i in range(8):
                self.assertEqual(link.incoming(packet(ch,32,i),ch),('bank',i))
        self.assertIsNone(link.incoming(packet(1,64),1))
        self.assertIsNone(link.incoming(packet(1,32,8),1))
        self.assertEqual(link.commands(1,52),[0x34c0])
        self.assertEqual(link.commands(1,52,7),[0xb0,0x720b0,0x34c0])
        for items in [[],[(1,'POD HD Pro X')],[(2,'GP-50')],[(1,'USB MIDI Interface'),(2,'USB MIDI Interface')]]:
            with self.assertRaises(ValueError):link.unique(items)
    def test_decode(self):
        raw=sample()
        r=inspect(raw)
        self.assertEqual((r.bank,r.preset,r.ids[:2]),(7,52,(0x7000b,0x7ffff)))
        self.assertEqual(r.names[7],"USER 3")
        self.assertFalse(inspect(raw+inbound(0x27,struct.pack('<i',9))).ids)
        for bad in (raw[:-1],raw[4:],b'',raw+b'x',raw+inbound(0x27,struct.pack('<i',64)),raw+inbound(1,b'bad!')):
            with self.assertRaises(ValueError):inspect(bad)
    def test_map(self):
        from slot_editor import Editor
        from studio import Studio
        labs=Path(__file__).resolve().parents[2]
        for path in [labs/'free-hd-preview10/Pair Lab v6',labs/'free-hd-preamp-lab7']:
            files=list(path.glob('*.phf'))
            if not files:self.skipTest('Optional local lab images needed')
            root=tk.Tk()
            root.withdraw()
            try:
                with TemporaryDirectory() as folder:
                    ed=Editor(root,library_dir=Path(folder))
                    studio=Studio(root,ed,files[0])
                    live=studio.live
                    root.update()
                    rig=live.rig
                    self.assertEqual(rig.labels[-1],'USER 3')
                    live.name.delete(0,'end')
                    live.name.insert(0,'Unsaved')
                    with patch.object(link,'send') as send,patch.object(link,'ports',return_value=[(2,'USB MIDI Interface')]):
                        link.show(live)
                        p=live.podlink
                        p.accept(packet(1,32,7))
                        p.accept(packet(1,52))
                        self.assertEqual(rig.index,500)
                        self.assertTrue(rig.tones[0].startswith(b'Unsaved'))
                        self.assertIn('Treadplate',link.display(rig,500))
                        self.assertIn('Treadplate',describe(inspect(sample()),rig))
                        self.assertIn('Unknown',describe(inspect(sample(0x7fffe)),rig))
                        self.assertFalse(send.called)
                        p.recall_one()
                        send.assert_called_once_with((2,'USB MIDI Interface'),[0x34c0])
                        p.close()
                        self.assertIsNone(live.podlink)
            finally:root.destroy()
if __name__=='__main__':unittest.main()
