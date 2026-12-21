import importlib.util
from pathlib import Path
import unittest
import tempfile
import xml.etree.ElementTree as ET

spec=importlib.util.spec_from_file_location('produce',Path(__file__).resolve().parents[1]/'scripts/produce-research.py')
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def setUp(self):
        self.schools=[dict(school=f'S{i}',history=[dict(year=y,bid=int((i+y)%3==0),revenue=100+i+y) for y in range(2008,2027) if y!=2020]) for i in range(60)]
    def test_lag_and_pandemic(self):
        rows=m.eligible(self.schools,2026)
        self.assertFalse(any(r['season'] in [2020,2021,2022,2023] for r in rows))
        a=next(r for r in rows if r['school']=='S0' and r['season']==2026)
        self.assertEqual(a['revenue'],2124)
    def test_expanding_origin_and_matched(self):
        rr=m.eligible(self.schools,2026)
        p=m.forecast(rr)
        self.assertTrue(all(r['train_through']<r['season'] for r in p))
        self.assertTrue(all(0<=r['history_revenue_forecast']<=1 for r in p))
        before=m.forecast([r for r in rr if r['season']<2026])
        self.assertEqual(before,[r for r in p if r['season']<2026])
        a=m.aggregate(p)
        self.assertEqual(a['n'],sum(r['n'] for r in a['by_season']))
    def test_chart_escaped(self):
        with tempfile.TemporaryDirectory() as t:
            f=Path(t)/'chart.svg';m.chart(f,'x & y','method',[('A < B',.1)],1,str)
            ET.parse(f)

if __name__=='__main__':unittest.main()
