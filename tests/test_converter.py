import json
import unittest
from decimal import Decimal
from unittest.mock import patch

from app import app, encoded
from paleo import BASE, Problem, parse, study_id


class ConverterTests(unittest.TestCase):
    def test_inputs(self):
        for value in ("10445", " 010445 ", BASE+"10445/?a=b", BASE+"search.json?NOAAStudyId=10445"):
            self.assertEqual(study_id(value), "10445")
        for value in ("", "0", "-1", "10445.0", "https://example.org/10445", BASE+"12/34"):
            with self.assertRaises(Problem):
                study_id(value)

    def test_template_precision_types_and_scoped_missing_values(self):
        raw = (b"# Missing_Values: -1\n## id\tidentifier,,,,,,,,C,\n# Data:\n# Missing_Values: -999\n"
               b"id\tx\ty\tz\n001\t-1\t1.234567890123456789000\t\n002\t-999.0\t+2.50e-20\t9007199254740993")
        result = encoded(parse(raw, ".txt", []))
        self.assertIn("1.234567890123456789000", result)
        rows = json.loads(result, parse_float=Decimal)["rows"]
        self.assertEqual(rows[0]["id"], "001")
        self.assertEqual(rows[0]["x"], -1)
        self.assertIsNone(rows[0]["z"])
        self.assertIsNone(rows[1]["x"])
        self.assertEqual(rows[1]["y"], Decimal("2.50e-20"))
        self.assertEqual(rows[1]["z"], 9007199254740993)

    def test_csv_and_tsv(self):
        result = parse(b'\xef\xbb\xbflabel,value\n"line 1,\nline 2",.5\n', ".csv", [])
        self.assertEqual(result["rows"], [{"label":"line 1,\nline 2", "value":Decimal(".5")}])
        self.assertEqual(parse(b"name\tval\nx\tNA", ".tsv", [])["rows"][0]["val"], None)

    def test_refuse_ambiguous_tables(self):
        for raw in (b"a,a\n1,2", b"a,\n2,4", b"a,b\n1", b"a,b", b"a,b\n1,2,3"):
            with self.assertRaises(Problem):
                parse(raw, ".csv", [])

    def test_upstream_errors(self):
        client = app.test_client()
        for payload, status in ((b"",404), (b"invalid",502), (b'{"study":[]}',404)):
            with patch("paleo.fetch", return_value=payload):
                self.assertEqual(client.get("/api/studies/123").status_code, status)
        with patch("paleo.fetch", side_effect=Problem("NOAA unreachable.", 502)):
            self.assertEqual(client.get("/api/studies/123").json["error"], "NOAA unreachable.")
        self.assertEqual(client.get("/api/studies/bad").status_code, 400)

    def test_discovery_partial_results_and_individual_export(self):
        base = "https://www.ncei.noaa.gov/"
        files = [{"fileUrl":base+"a.csv"}, {"fileUrl":base+"a.zip"}, {"fileUrl":base+"bad.txt"}]
        metadata = {"study":[{"NOAAStudyId":"4","studyName":"Test", "site":[
            {"paleoData":[{"dataFile":files[:1]}]}, {"paleoData":[{"dataFile":files[1:]}]}]}]}
        def read(url, *args):
            if url.startswith(BASE):
                return json.dumps(metadata).encode()
            if url.endswith(".csv"):
                return b"depth,age\n1,9007199254740993"
            raise Problem("Download interrupted.", 502)
        client = app.test_client()
        with patch("paleo.fetch", side_effect=read):
            datasets = client.get("/api/studies/4").json["datasets"]
            self.assertEqual([d["status"] for d in datasets], ["ok","error","error"])
            self.assertEqual(client.get("/api/studies/4/datasets/1").json, datasets[0])
            self.assertEqual(client.get("/api/studies/4/datasets/2").status_code, 422)
            self.assertEqual(client.get("/api/studies/4/datasets/3").status_code, 502)
            self.assertEqual(client.get("/api/studies/4/datasets/4").status_code, 404)
            workspace = client.get("/api/studies?study=4&view=workspace").json
            self.assertEqual(json.loads(workspace["entries"][0]["text"]), datasets[0])
