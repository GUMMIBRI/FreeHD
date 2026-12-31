"""Offline Free HD placement regressions. No device APIs or persistent user files."""
import itertools
from pathlib import Path
import random
import tempfile
import time
import tkinter as tk
import unittest

from bank import Bank, PRE, discover
from firehawk_hd import Library
from slot_optimizer import (assignment, optimize, columns, model, library, unchanged,
                            apply_to_editor, FULL, PREONLY, PAIR)

class Matching(unittest.TestCase):
    def test_global(self):
        self.assertEqual(assignment([[1,5],[2,None]]),{0:1,1:0})
        self.assertEqual(assignment([[None,None],[None,None]]),{})
        self.assertEqual(assignment([]),{})
        rnd=random.Random(60)
        for _ in range(120):
            n,m=rnd.randrange(1,6),rnd.randrange(1,6)
            rows=[[rnd.choice([None,None,0,1,2,4500]) for j in range(m)] for i in range(n)]
            result=assignment(rows)
            self.assertEqual(len(result.values()),len(set(result.values())))
            a=(-len(result),sum(rows[i][j] for j,i in result.items()))
            best=(0,0)
            for k in range(1,min(m,n)+1):
                for x in itertools.combinations(range(n),k):
                    for y in itertools.permutations(range(m),k):
                        costs=[rows[i][j] for i,j in zip(x,y)]
                        if None not in costs:best=min(best,(-k,sum(costs)))
            self.assertEqual(a,best)

class Local(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths=discover()
        if not {'HD Pro X','Firehawk FX 1.30'}<=cls.paths.keys():raise unittest.SkipTest("Optional original images required")
        cls.bank=Bank(None,cls.paths['HD Pro X'])
        cls.lib=Library(cls.paths['Firehawk FX 1.30'],False)
        cls.bank.add_source(cls.lib)

    def choices(self,keys,mode=FULL):
        return [model(self.bank,self.bank.reference(self.lib,k+(PRE if mode==PREONLY else "")),mode) for k in keys]

    def slots(self,mode):
        return [g[0] for g in columns(self.bank,mode)]

    def test_mc_full_and_protection(self):
        b=self.bank
        self.assertEqual([len(columns(b,k)) for k in (FULL,PAIR,PREONLY)],[50,41,41])
        m=self.choices(['MississippiCriminal'])[0]
        slots=self.slots(FULL)
        self.assertFalse(optimize(b,{},FULL,[m],[slots[0]]).plan)
        old={slots[0]:b.reference(self.lib,'Line6Insane_HD_147')}
        keep=model(b,slots[8],FULL)
        p=optimize(b,old,FULL,[m,keep,m],slots)
        self.assertEqual(p.plan[slots[0]],old[slots[0]])
        self.assertNotIn(slots[8],p.plan)
        self.assertEqual(len(p.already),1)
        self.assertEqual(len(p.skipped),1)
        self.assertEqual(len(p.placed),1)
        self.assertFalse(p.moved)
        self.assertEqual(old,p.original)
        self.assertEqual(len(old),1)
        self.assertFalse(optimize(b,p.plan,FULL,[m],slots).placed)

    def test_joint_repack_export(self):
        b=self.bank
        slots=self.slots(PAIR)
        mc=self.choices(['MississippiCriminal'],PAIR)
        self.assertFalse(optimize(b,{},PAIR,mc,slots,False).placed)
        p=optimize(b,{},PAIR,mc,slots)
        self.assertEqual(len(p.placed),1)
        self.assertEqual(len(p.plan),2)
        self.assertTrue(p.moved)
        self.assertEqual(set(p.plan),set(p.placed[0][1].keys))
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'test.phf'
            b.export(p.plan,path)
            current=Bank(None,path)
            current.add_source(self.lib)
            group=p.placed[0][1].keys
            self.assertFalse(unchanged(current,group))
            self.assertEqual([current.label(k) for k in group],['Mississippi Criminal','Mississippi Criminal Pre'])
            self.assertEqual([b.numbers[k] for k in group],[13,63])
            plan=optimize(current,{},PAIR,mc,slots)
            self.assertEqual(len(plan.already),1)
            self.assertFalse(plan.plan)
            self.assertEqual([current.label(k) for k in b.targets if k not in p.plan],
                             [b.label(k) for k in b.targets if k not in p.plan])

    def test_first_choice_and_bulk(self):
        b=self.bank
        mc,small=self.choices(['MississippiCriminal','Line6SpinalPuppet'])
        slot=self.slots(FULL)[8]
        for pair in ([small,mc],[mc,small]):
            p=optimize(b,{},FULL,pair,[slot])
            self.assertEqual(p.placed[0][0],pair[0])
            self.assertEqual(p.skipped[0][0],pair[1])
        names="""MississippiCriminal AngelPBall DeityLead DeityCrunch DeitySon BomberXTC
                 Line6ModernHiGain BritGainJ2000 BritGainJ2000_2 BritGainJ900Dist BritJMPre
                 Line6SpinalPuppet Line6Insane_HD_147 Line6Lunatic Line6Throttle Line6BigBottom
                 Line6Purge Line6Argo Line6Smash Line6Octone Line6ChnkChnk CaliDiamondPlate
                 Line6Recto Line6ChemicalX Line6Crunch BritPlexiVariac BritGainSilverJ
                 MatchD30 JazzClean TinyTweed""".split()
        for mode,count in ((FULL,30),(PAIR,29)):
            choices=self.choices(names,mode)
            p=optimize(b,{},mode,choices,self.slots(mode))
            self.assertEqual(len(p.placed),count)
            self.assertEqual({m for m,_ in p.placed},set(choices[:count]))
            self.assertEqual(len(p.plan),count*(2 if mode==PAIR else 1))
            self.assertEqual(len(p.placed)+len(p.already)+len(p.skipped),len(names))

    def test_pre_only_and_busy_slots(self):
        b=self.bank
        mc=self.choices(['MississippiCriminal'],PREONLY)
        p=optimize(b,{},PREONLY,mc,self.slots(PREONLY))
        self.assertFalse(p.plan)
        self.assertTrue(p.skipped)
        slot=self.slots(PAIR)[12]
        draft={slot:b.reference(self.lib,'Line6SpinalPuppet')}
        p=optimize(b,draft,PAIR,self.choices(['MississippiCriminal'],PAIR),[slot])
        self.assertEqual(p.plan,draft)
        self.assertFalse(p.placed)
        self.assertTrue(p.skipped)

    def test_hd500x(self):
        if 'HD500X' not in self.paths:self.skipTest('Optional original HD500X required')
        b=Bank(None,self.paths['HD500X'])
        b.add_source(self.lib)
        self.assertFalse(any(m.trial for m in library(b,FULL)))
        old={"Treadplate":"BF Double Nrm"} if not b.issue('Treadplate','BF Double Nrm') else {'BF Double Nrm':'Super O'}
        target=next(iter(old))
        result=optimize(b,old,FULL,[model(b,target,FULL)],[g[0] for g in columns(b,FULL)])
        self.assertTrue(result.placed)
        self.assertEqual(result.plan[target],old[target])

    def test_undo_and_stale(self):
        from slot_editor import Editor
        root=tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        errors=[]
        root.report_callback_exception=lambda *a:errors.append(a)
        with tempfile.TemporaryDirectory() as d:
            e=Editor(root,library_dir=Path(d),choose_target=True)
            e.open_firmware(self.paths['HD Pro X'])
            e.add_firmware([self.paths['Firehawk FX 1.30']])
            root.update()
            panel=e.auto_place()
            self.assertFalse(e.plan)
            panel.switch(FULL)
            panel.q.set('Mississippi Criminal')
            panel.add_shown()
            self.assertEqual(len(panel.selected[FULL]),1)
            panel.slots('none')
            self.assertEqual(panel.preview_button['state'],'disabled')
            k=self.slots(FULL)[8]
            panel.click(panel.dest,k)
            self.assertEqual(panel.allowed[FULL],{k})
            panel.start()
            deadline=time.monotonic()+25
            while panel.busy and time.monotonic()<deadline:
                root.update()
                time.sleep(.02)
            root.update()
            self.assertFalse(panel.busy)
            self.assertEqual(errors,[])
            self.assertIsNotNone(panel.result,panel.notice['text'])
            self.assertEqual(set(panel.result.plan),{k})
            self.assertEqual(e.plan,{})
            result=panel.result
            panel.apply_button.invoke()
            root.update()
            self.assertEqual(e.plan,result.plan)
            with self.assertRaises(ValueError):apply_to_editor(e,result)
            e.undo()
            self.assertEqual(e.plan,{})
            self.assertFalse(errors,errors)

if __name__=='__main__':unittest.main()
