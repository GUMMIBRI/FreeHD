"""File-only tests for the portable model list."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import bank
import dt_models as dm
import workbench


class Lists(unittest.TestCase):
    def test_different_banks_and_aliases(self):
        slots = [SimpleNamespace(key=f"{i:064x}", name=f"Item {i}", origin="DT") for i in range(60)]
        image = SimpleNamespace(slots=slots, pid=2, title="DT50 Head", hash="0"*64)
        slots[59].key = slots[30].key
        doc = json.loads(dm.encode_list(image))
        self.assertEqual(doc["low"][29]["slot"], 30)
        self.assertEqual(doc["normal"][29]["name"], "Item 29")
        slots[0].origin = "Unknown"
        slots[0].name = "Missing"
        doc["low"][0]["key"] = "1"*64
        with self.assertRaises(ValueError):
            dm.load_labels(image,doc)
        self.assertEqual(slots[0].name,"Missing")
        doc["low"][0]["key"] = slots[30].key
        self.assertEqual(dm.load_labels(image,doc),1)
        self.assertEqual(slots[0].name,"Item 0")
        doc["normal"].pop()
        with self.assertRaises(ValueError):
            dm.validate(doc)

    def test_real_bank(self):
        seen=0
        for pid,(_,name,_) in enumerate(bank.PRODUCTS):
            path = bank.find_file(name)
            if not path:
                continue
            seen += 1
            b=bank.Bank(bank.checked_read(path),pid)
            with tempfile.TemporaryDirectory() as directory:
                path=Path(directory)/"list.models.json"
                workbench.save_new(path,dm.encode_list(b))
                self.assertEqual(dm.load_labels(b,dm.read_list(path)),0)
        if not seen:
            self.skipTest("No local DT files.")
