import unittest,tempfile,sqlite3
from pathlib import Path
from dataclasses import replace
from energylens.pipeline import *
from energylens.analytics import dashboard,metadata

class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=generate()
        cls.temp=tempfile.TemporaryDirectory()
        cls.db=Path(cls.temp.name)/"test.sqlite3"
        build_database(cls.db)
        cls.conn=connect(cls.db)
    @classmethod
    def tearDownClass(cls):cls.conn.close();cls.temp.cleanup()
    def test_reproducible(self):self.assertEqual(self.rows,generate())
    def test_expected_population(self):self.assertEqual(len(self.rows),8640);self.assertEqual(len(set((r.building,r.timestamp) for r in self.rows)),8640)
    def test_coverage(self):self.assertTrue(validate(self.rows)["valid"]);self.assertEqual(validate(self.rows)["coverage_pct"],100)
    def test_duplicate(self):self.assertFalse(validate(self.rows+[self.rows[0]])["valid"])
    def test_missing(self):self.assertFalse(validate(self.rows[:-1])["valid"])
    def test_negative(self):self.assertFalse(validate([replace(self.rows[0],kwh=-1)]+self.rows[1:])["valid"])
    def test_nonfinite(self):self.assertFalse(validate([replace(self.rows[0],temperature=float("nan"))]+self.rows[1:])["valid"])
    def test_training_no_labels(self):self.assertTrue(all(r.label=="normal" for r in self.rows if datetime.fromisoformat(r.timestamp)<START+timedelta(days=TRAIN_DAYS)))
    def test_training_count(self):self.assertEqual(fit_baseline(self.rows)["training"],3024)
    def test_no_holdout_leakage(self):
        m=fit_baseline(self.rows)
        shuffled=[replace(r,kwh=9999) if datetime.fromisoformat(r.timestamp)>=START+timedelta(days=TRAIN_DAYS) else r for r in self.rows]
        self.assertEqual(m,fit_baseline(shuffled))
    def test_labels_not_used_for_selection(self):
        model=fit_baseline(self.rows);r=self.rows[-1]
        self.assertEqual(score_reading(r,model),score_reading(replace(r,label="fake"),model))
    def test_cost_formula(self):
        max_error=self.conn.execute("SELECT max(abs(illustrative_cost_inr-kwh*tariff_inr)) FROM readings").fetchone()[0]
        self.assertLess(max_error,0.00001)
    def test_tariff_boundary(self):self.assertEqual((tariff(5),tariff(6),tariff(17),tariff(21),tariff(22)),(4.8,6.8,9.5,9.5,6.8))
    def test_no_training_flags(self):self.assertEqual(self.conn.execute("SELECT count(*) FROM readings WHERE phase='train' AND flag=1").fetchone()[0],0)
    def test_eval_totals(self):
        e=evaluate(self.conn);self.assertEqual(e["test_rows"],5616);self.assertEqual(e["tp"]+e["fp"]+e["fn"]+e["tn"],5616)
        self.assertGreater(e["recall"],0.70);self.assertGreater(e["precision"],0.70)
    def test_sql_peaks(self):
        k=dashboard(self.conn)["kpi"]
        independent=self.conn.execute("SELECT sum(p) FROM (SELECT max(kwh) AS p FROM readings GROUP BY building_id)").fetchone()[0]
        self.assertLessEqual(k["coincident_peak_kw"],independent+0.001)
        true_peak=self.conn.execute("SELECT max(site) FROM (SELECT sum(kwh) AS site FROM readings GROUP BY ts)").fetchone()[0]
        self.assertAlmostEqual(k["coincident_peak_kw"],true_peak,places=3)
    def test_site_totals(self):
        d=dashboard(self.conn);self.assertAlmostEqual(d["kpi"]["total_kwh"],sum(r["kwh"] for r in d["buildings"]),places=1)
        self.assertAlmostEqual(d["kpi"]["total_kwh"],sum(r["kwh"] for r in d["time_of_use"]),places=1)
        self.assertLessEqual(d["kpi"]["load_factor_pct"],100)
    def test_single_building_range(self):
        d=dashboard(self.conn,"COVE","2026-03-01","2026-03-03")
        self.assertEqual(d["kpi"]["records"],72);self.assertEqual(len(d["trend"]),3);self.assertEqual(len(d["buildings"]),1)
    def test_invalid_dates(self):
        for start,end in [("bad","2026-04-30"),("2026-04-30","2026-01-01"),("2025-12-01","2026-04-30")]:
            with self.assertRaises(ValueError):dashboard(self.conn,start=start,end=end)
    def test_invalid_building(self):
        with self.assertRaises(ValueError):dashboard(self.conn,"' OR 1=1--")
    def test_primary_key(self):
        with self.assertRaises(sqlite3.IntegrityError):self.conn.execute("INSERT INTO readings SELECT * FROM readings LIMIT 1")
    def test_safe_rebuild(self):
        p=Path(self.temp.name)/"rebuild.db";build_database(p);build_database(p)
        with connect(p) as c:self.assertEqual(metadata(c)["application"],"EnergyLens");self.assertEqual(c.execute("SELECT count(*) FROM readings").fetchone()[0],8640)
    def test_refuse_unrelated_db(self):
        p=Path(self.temp.name)/"unrelated.db"
        with sqlite3.connect(p) as c:c.execute("CREATE TABLE notes (text TEXT)")
        with self.assertRaises(ValueError):build_database(p)
        with sqlite3.connect(p) as c:self.assertIsNotNone(c.execute("SELECT * FROM notes").description)
