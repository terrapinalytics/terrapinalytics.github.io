import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
def load(name):
    s=importlib.util.spec_from_file_location(name,ROOT/'scripts'/(name+'.py'))
    m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
audit=load('research-audit')
rating=load('backfill-football-ratings')

class Tests(unittest.TestCase):
    def test_duplicate_and_missing(self):
        header='game_id,home_id,away_id,home_score,away_score,status,season_type,neutral_site\n'
        row='1,A,B,21,7,STATUS_FINAL,2,false\n'
        self.assertEqual(rating.parse((header+row+row).encode()),[('A','B',14)])
        with self.assertRaises(ValueError):
            rating.parse((header+row+row.replace(',21,',',28,')).encode())
        self.assertEqual(rating.parse((header+row.replace('STATUS_FINAL','STATUS_SCHEDULED')).encode()),[])
    def test_margin_fit(self):
        r=rating.estimate([('A','B',14)]*8)
        self.assertEqual([x['team_id'] for x in r],['A','B'])
        self.assertAlmostEqual(r[0]['rating'],112/17,places=5)
        self.assertAlmostEqual(r[1]['rating'],-112/17,places=5)
    def test_finance_scope(self):
        a=dict(school='X',fiscal_year='2025',data_status='available',total_revenue_usd='10000000',total_expenditure_usd='',football_expenditure_usd='10000000',source_url='a')
        b=dict(a,total_revenue_usd='20000000',football_expenditure_usd='20000000',football_expenditure_valid_for_comparison='false',source_url='b')
        c,f,n=audit.finance([a],[b])
        self.assertEqual(len(f),1)
        self.assertEqual(f[0]['field'],'total_revenue_usd')
        self.assertEqual(n,{'total_revenue_usd':1})
    def test_contract_latest(self):
        q=audit.contract_queue([dict(school='Maryland',benchmark={'rank':24})],
          [dict(school='Maryland',sport='MBB',announced='2024',annual_pay_usd='5',buyout_usd='5',term='5'),
           dict(school='Maryland',sport='MBB',announced='2026',term='5')])
        self.assertEqual(q[0]['missing'],['annual_pay_usd','buyout_usd'])
if __name__=='__main__':unittest.main()
