import csv,io,json,tempfile,threading,unittest,urllib.request,urllib.error
from pathlib import Path
from energylens.pipeline import build_database
from energylens.server import create_server

class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp=tempfile.TemporaryDirectory();p=Path(cls.temp.name)/"api.sqlite3";build_database(p)
        cls.server=create_server(p,0);cls.worker=threading.Thread(target=cls.server.serve_forever,daemon=True);cls.worker.start()
        cls.base=f"http://127.0.0.1:{cls.server.server_port}";cls.opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    @classmethod
    def tearDownClass(cls):cls.server.shutdown();cls.server.server_close();cls.worker.join();cls.temp.cleanup()
    def get(self,route,headers=None):return self.opener.open(urllib.request.Request(self.base+route,headers=headers or {}),timeout=10)
    def test_home(self):
        with self.get("/") as r:self.assertIn(b"EnergyLens",r.read());self.assertIn("Content-Security-Policy",r.headers)
    def test_js(self):
        with self.get("/app.js") as r:self.assertIn(b"api/dashboard",r.read())
    def test_css(self):
        with self.get("/app.css") as r:self.assertIn(b"--accent",r.read())
    def test_info(self):
        with self.get("/api/info") as r:res=json.load(r);self.assertEqual(res["metadata"]["quality"]["rows"],8640)
    def test_dashboard(self):
        with self.get("/api/dashboard") as r:res=json.load(r);self.assertEqual(res["kpi"]["records"],8640);self.assertEqual(len(res["heatmap"]),168)
    def test_filter(self):
        with self.get("/api/dashboard?building=ATLAS&start=2026-04-01&end=2026-04-03") as r:res=json.load(r);self.assertEqual(res["kpi"]["records"],72)
    def test_csv(self):
        with self.get("/api/export?building=COVE&start=2026-03-01&end=2026-03-03") as r:
            self.assertIn("text/csv",r.headers["Content-Type"]);rows=list(csv.DictReader(io.StringIO(r.read().decode())));self.assertEqual(len(rows),3)
    def test_wrong_date(self):
        with self.assertRaises(urllib.error.HTTPError) as e:self.get("/api/dashboard?start=nope")
        self.assertEqual(e.exception.code,400)
    def test_wrong_host(self):
        with self.assertRaises(urllib.error.HTTPError) as e:self.get("/api/info",{"Host":"example.com"})
        self.assertEqual(e.exception.code,403)
    def test_not_found(self):
        with self.assertRaises(urllib.error.HTTPError) as e:self.get("/private")
        self.assertEqual(e.exception.code,404)
