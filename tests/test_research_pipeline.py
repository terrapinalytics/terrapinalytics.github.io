import importlib.util, pathlib, unittest
spec=importlib.util.spec_from_file_location('pipeline',pathlib.Path(__file__).resolve().parents[1]/'scripts/research_pipeline.py')
p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
class TestPipeline(unittest.TestCase):
    def test_prior_only(self):
        rows=[('X',2020,20),('X',2021,30),('X',2022,40),('X',2023,50),('X',2025,1)]
        data=p.backtest(rows)
        self.assertEqual(data['overall'],{'n':1,'lastSeasonMAE':10,'threeSeasonMAE':20})
    def test_missing_not_zero(self):
        self.assertIsNone(p.num(''))
        self.assertEqual(p.num('0'),0)
    def test_freshness(self):
        from datetime import date
        self.assertEqual(p.freshness('2026-12-01',date(2026,12,21),7)['status'],'review')
        with self.assertRaises(ValueError):p.freshness('2026-12-22',date(2026,12,21),7)
    def test_d1_export_idempotent(self):
        import sqlite3, tempfile
        exp=importlib.util.spec_from_file_location('exporter',p.ROOT/'scripts/export_research_d1.py')
        e=importlib.util.module_from_spec(exp);exp.loader.exec_module(e)
        with tempfile.TemporaryDirectory() as temp:
            root=pathlib.Path(temp); db=root/'source.sqlite'; out=root/'batches'
            with sqlite3.connect(db) as src:
                src.executescript(e.SCHEMA.read_text())
                src.execute('INSERT INTO srs_rank VALUES (?,?,?)',("St. John's",2023,40))
            e.export(db,out)
            with sqlite3.connect(':memory:') as target:
                for f in sorted(out.glob('*.sql')):target.executescript(f.read_text())
                before=target.total_changes
                for f in sorted(out.glob('*.sql')):target.executescript(f.read_text())
                self.assertEqual(target.total_changes,before)
                self.assertEqual(target.execute('SELECT * FROM srs_rank').fetchone(),("St. John's",2023,40))
if __name__=='__main__':unittest.main()
