"""Independent readback of stock-based HD Pro X audio edits."""
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from bank import Bank,discover
from firehawk_hd import Library
from pro_integrity import inspect
from firmware_review import review


class InternalChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        files=discover()
        cls.b=Bank("HD Pro X",files["HD Pro X"])
        cls.lib=Library(files["Firehawk FX 1.30"],False)
        cls.b.add_source(cls.lib)

    def verify(self,stream):
        # Independent weighted sum, rather than the writer's running sums.
        p=24
        for _ in range(15):
            k,_,_,_,n,c1,c2=struct.unpack_from(">7I",stream,p)
            words=struct.unpack_from(f">{n}I",stream,p+36)
            self.assertEqual(sum(words)%(1<<32),c1)
            self.assertEqual(sum((n-i)*v for i,v in enumerate(words))%(1<<32),c2)
            if k in (0,1):
                self.assertEqual(sum(words[4:])%(1<<32),words[3])
            p+=36+4*n
        self.assertEqual(len(stream),p)
        self.assertEqual(inspect(stream)["status"],"passed")

    def test_export_roundtrip(self):
        b=self.b
        self.verify(b.stream)
        ref=b.reference(self.lib,"MississippiCriminal")
        with TemporaryDirectory() as tmp:
            dest=Path(tmp)/"test.phf"
            report=b.export({"BF 'Lux Vib":ref},dest)
            self.assertEqual(report["internal_checks"]["updated_sections"],[0,1,13])
            out=Bank(None,dest)
            self.verify(out.stream)
            self.assertEqual(report["output_sha256"],out.digest)
            self.assertEqual(out.label("BF 'Lux Vib"),"Mississippi Criminal")
            self.assertEqual(out.label("BF 'Lux Vib Pre"),"BF 'Lux Vib Pre")
            self.assertEqual(b.assemble(b.load(Path(str(dest)+".json")))[0],out.image)
            self.assertEqual(review(out,{}).integrity["status"],"passed")

    def test_stale_and_no_edit(self):
        b=self.b
        stream=bytearray(b.stream)
        stream[b.entries["BF Double Nrm"].start+48]^=1
        self.assertEqual(inspect(stream)["failed_sections"],[13])
        with TemporaryDirectory() as tmp:
            source=Path(tmp)/"old.phf"
            source.write_bytes(b.container.replace(stream))
            target=Path(tmp)/"copy.phf"
            report=Bank(None,source).export({},target)
            self.assertEqual(target.read_bytes(),source.read_bytes())
            self.assertEqual(report["internal_checks"]["status"],"mismatch")

    def test_repacked_pair(self):
        b=self.b
        ref=b.reference(self.lib,"MississippiCriminal")
        plan={"Class A-30TB":ref,"Class A-30TB Pre":ref+" Pre"}
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/"pair.phf"
            report=b.export(plan,path)
            self.assertTrue(report.get("relocated_bytes_left"))
            self.verify(Bank(None,path).stream)
