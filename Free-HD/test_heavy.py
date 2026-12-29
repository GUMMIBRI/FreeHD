"""P26 offline regression tests. Supply the original local POD and Firehawk images."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bank import Bank, discover
from firehawk_hd import Library
from firmware import word
from pro_integrity import directory, repair_copy
import prox


class HeavyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        paths=discover()
        if not {"HD Pro X","Firehawk FX 1.30"}<=paths.keys():
            raise unittest.SkipTest("Supply P26 2.62 and Firehawk FX 1.30.")
        cls.bank=Bank(None,paths["HD Pro X"])
        cls.fx=Library(paths["Firehawk FX 1.30"],False)
        cls.bank.add_source(cls.fx)

    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir=Path(tmp.name)

    def test_listening_reference(self):
        b=self.bank
        slots=list(b.entries)
        keys={1:"Line6Insane_HD_147",3:"Line6ChnkChnk",4:"Line6Recto",19:"MississippiCriminal"}
        plan={slots[i-1]:b.reference(self.fx,key) for i,key in keys.items()}
        dst=self.dir/"full.phf"
        b.export(plan,dst)
        out=Bank(None,dst)
        for i,tag in ((1,0x2003),(3,0x2002),(4,0x2002),(19,0x1057)):
            slot=slots[i-1]
            entry=out.entries[slot]
            self.assertEqual(word(out.stream,entry.start+8),10)
            self.assertEqual(prox.tag(out.stream,entry),tag)
            self.assertEqual(prox.recognized(out,entry),keys[i])
            orig=b.entries[slot]
            positions,size,_=prox.copies(b.stream,prox.tag(b.stream,orig))
            for p in positions:
                if i!=19:
                    self.assertEqual(out.stream[p:p+size],b.stream[p:p+size])
                else:
                    self.assertEqual(entry.size,5848)
                    self.assertEqual(size,37*12)
                    self.assertEqual(out.stream[p+size-12:p+size],prox.END)
        out.add_source(self.fx)
        out.export({slots[0]:out.reference(self.fx,"Line6SpinalPuppet")},self.dir/"next.phf")
        after=Bank(None,self.dir/"next.phf")
        self.assertEqual(after.matched_name(slots[0]),prox.NAMES["Line6SpinalPuppet"])
        for j in (3,4,19,44,45):
            self.assertEqual(after.matched_name(slots[j-1]),out.matched_name(slots[j-1]))

    def test_repair_only_checksums(self):
        b=self.bank
        layout=directory(b.stream)
        bad=bytearray(b.stream)
        for k in (0,1,13):
            pos,start,_=layout[k]
            bad[pos+20]^=1
            if k!=13:
                bad[start+12]^=1
        src=self.dir/"bad.phf"
        src.write_bytes(b.container.replace(bad))
        broken=Bank(None,src)
        dst=self.dir/"fixed.phf"
        self.assertEqual(repair_copy(broken,dst),[0,1,13])
        self.assertEqual(Bank(None,dst).stream,b.stream)
        self.assertEqual(src.read_bytes(),broken.image)
        with self.assertRaises(FileExistsError):
            repair_copy(broken,src)
        with self.assertRaises(ValueError):
            repair_copy(b,self.dir/"clean.phf")
        bad[layout[5][0]+20]^=1
        src.write_bytes(b.container.replace(bad))
        with self.assertRaisesRegex(ValueError,"Unrelated"):
            repair_copy(Bank(None,src),self.dir/"other.phf")

    def test_insufficient_room_after_extension(self):
        b=self.bank
        slot="Divide 9/15"
        trial=self.fx.entries["MississippiCriminal"]
        self.assertLess(trial.size,b.entries[slot].capacity)
        self.assertIn("8 more bytes",b.issue(slot,b.reference(self.fx,"MississippiCriminal")))
