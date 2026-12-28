import datetime as dt
import json
import unittest
from unittest.mock import patch, Mock
import acquisition_fallback as a

class AcquisitionTests(unittest.TestCase):
    def test_direct_preferred(self):
        with patch.object(a,"direct",return_value="Example Domain valid"), patch.object(a,"local") as local:
            self.assertEqual(a.acquire("example").provider, "direct")
            local.assert_not_called()
    def test_local_fallback(self):
        with patch.object(a,"direct",return_value="unexpected"), patch.object(a,"local",return_value="Example Domain"):
            self.assertEqual(a.acquire("example").provider,"firecrawl-local")
    def test_denial_stops_chain(self):
        with patch.object(a,"direct",side_effect=a.Refused("restricted")), patch.object(a,"local") as local:
            backup = Mock()
            with self.assertRaises(a.Refused):
                a.acquire("example", bright_fetch=backup)
            local.assert_not_called()
            backup.assert_not_called()
    def test_challenge_without_marker_stops_chain(self):
        with patch.object(a,"direct",return_value="Access denied"), patch.object(a,"local") as local:
            with self.assertRaises(a.Refused):
                a.acquire("example")
            local.assert_not_called()
    def test_bright_off_and_opt_in(self):
        with patch.object(a,"direct",return_value="bad"), patch.object(a,"local",return_value="bad"):
            with self.assertRaises(a.Unavailable):
                a.acquire("example")
            backup=Mock(return_value="Example Domain")
            self.assertEqual(a.acquire("example",bright_fetch=backup).provider,"bright-data")
            backup.assert_called_once()
    def test_bright_budget(self):
        now=dt.datetime(2026,12,28,12,tzinfo=dt.timezone.utc)
        self.assertTrue(a.bright_allowed(1001,now,now,True))
        for count, observed, approved in [
            (1000,now,True),(5001,now,True),(None,now,True),(4000,None,True),
            (4000,now-dt.timedelta(minutes=16),True),(4000,now,False)]:
            self.assertFalse(a.bright_allowed(count,observed,now,approved))
    def test_local_no_cloud(self):
        proc=Mock(returncode=0,stdout=json.dumps({"success":True,"data":{"markdown":"Example Domain"}}).encode())
        with patch.object(a.subprocess,"run",return_value=proc) as run, patch.dict(a.os.environ,{"FIRECRAWL_API_KEY":"secret","BRIGHT_DATA_API_TOKEN":"secret","HTTP_PROXY":"bad"}):
            self.assertEqual(a.local(a.SOURCES["example"][0]),"Example Domain")
            env=run.call_args.kwargs["env"]
            self.assertEqual(env["FIRECRAWL_CLOUD"],"off")
            self.assertNotIn("FIRECRAWL_API_KEY",env)
            self.assertNotIn("BRIGHT_DATA_API_TOKEN",env)
            self.assertNotIn("HTTP_PROXY",env)
            self.assertIn("--public-only",run.call_args.args[0])
    def test_manifest_hash_only(self):
        report=a.manifest("example",a.Result("direct","Example Domain"))
        self.assertNotIn("text",report)
        self.assertEqual(len(report["sha256"]),64)
    def test_no_bright_without_fresh_budget(self):
        with patch.object(a,"_bright") as remote:
            with self.assertRaises(a.Unavailable):
                a.bright(a.SOURCES["example"][0],None,None,True)
            remote.assert_not_called()

if __name__=="__main__":
    unittest.main()
