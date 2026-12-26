import unittest
from unittest.mock import patch
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import public_sources as s

class Sources(unittest.TestCase):
    def test_cpi(self):
        d={"status":"REQUEST_SUCCEEDED","Results":{"series":[{"seriesID":"CUUR0000SA0","data":[{"year":"2025","period":"M13","value":"321.943"}]}]}}
        self.assertEqual(s.cpi(d),[{"year":2025,"period":"M13","value":321.943}])
        d["status"]="REQUEST_FAILED"
        with self.assertRaises(ValueError): s.cpi(d)
    def test_csv_and_pdf(self):
        self.assertEqual(s.parse("csv",b"x,y\n1,2\n")["row_count"],1)
        with self.assertRaises(ValueError): s.parse("csv",b"x,y\n1\n")
        with self.assertRaises(ValueError): s.parse("pdf",b"<html>challenge</html>")
    def test_failed_preserves_cache(self):
        with TemporaryDirectory() as td:
            root=Path(td); cache=root/"cache"; cache.mkdir()
            old={"as_of":"prior","sha256":"abc"}
            p=cache/"cpi-u.json"; p.write_text(json.dumps(old))
            with patch.object(s,"acquire",side_effect=ValueError("unavailable")):
                self.assertTrue(s.run(cache,root/"report",False))
            self.assertEqual(json.loads(p.read_text()),old)
            self.assertEqual(json.loads((root/"report/manifest.json").read_text())["cpi-u"]["status"],"failed")
if __name__=="__main__": unittest.main()
