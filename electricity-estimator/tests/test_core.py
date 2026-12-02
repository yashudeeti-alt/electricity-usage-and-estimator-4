import os, sys, unittest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import server as s

class T(unittest.TestCase):
    def ok(self, **kw):
        d = dict(name="Fan", category="Cooling", watts=100, hours=10, days=30, quantity=1, rate=7, month="2026-11"); d.update(kw); return s.validate(d)
    def test_calc(self):
        c, e = self.ok(); self.assertEqual(e, []); self.assertEqual(s.calc(c), (30.0, 210.0))
    def test_invalid(self):
        for bad in (dict(watts="abc"), dict(watts=0), dict(hours=25), dict(name=" "), dict(category="Zzz"), dict(days=1.5), dict(month="2026-13"), dict(watts="nan")):
            self.assertTrue(self.ok(**bad)[1], bad)
    def test_boundaries(self):
        self.assertEqual(self.ok(hours=0)[1], []); self.assertEqual(self.ok(hours=24, watts=10000)[1], [])
    def test_import(self):
        a, e = s.import_csv("name,category,watts,hours\nTV,entertainment,90,4\nBad,x,1,1\n"); self.assertEqual((len(a), len(e)), (1, 1))
    def test_summary(self):
        self.assertEqual(s.summary(s.seed())["count"], 40)
if __name__ == "__main__": unittest.main()
