"""Opt-in verification against independent downloads of NOAA's source files."""
import json
import os
import unittest
from decimal import Decimal
from urllib.request import urlopen

from app import app


@unittest.skipUnless(os.getenv("NOAA_LIVE") == "1", "Set NOAA_LIVE=1 to contact NOAA")
class LiveTests(unittest.TestCase):
    def test_every_sanbao_cell(self):
        response = app.test_client().get("/api/studies/10445")
        self.assertEqual(response.status_code, 200)
        files = json.loads(response.data, parse_float=Decimal)["datasets"]
        self.assertEqual({d["name"] for d in files}, {"SB49","SB44","SB43","SB27","SB26","SB10"})
        self.assertEqual(len(files), 6)
        for dataset in files:
            with self.subTest(name=dataset["name"]):
                with urlopen(dataset["source"], timeout=30) as response:
                    lines = response.read().decode("utf-8-sig").splitlines()
                start = lines.index("# Data:")
                data = [line for line in lines[start+1:] if line and line[0] != "#"]
                self.compare_table(dataset, data)
                start = next(i for i, line in enumerate(lines) if line.strip() == "#   Chronology_Table:")
                chrono = []
                for line in lines[start+1:]:
                    if not line.startswith("# ") or "\t" not in line:
                        break
                    chrono.append(line[2:])
                self.compare_table(dataset["chronology"][0], chrono)

    def compare_table(self, output, source):
        header = source[0].split("\t")
        self.assertEqual(output["columns"], header)
        self.assertEqual(len(output["rows"]), len(source)-1)
        self.assertEqual(output["rowCount"], len(source)-1)
        for row, line in zip(output["rows"], source[1:]):
            fields = line.split("\t")
            self.assertEqual(list(row), header)
            self.assertEqual(len(fields), len(header))
            for name, token in zip(header, fields):
                if token.lower() in ("", "na"):
                    self.assertIsNone(row[name])
                elif name.lower() in ("sample", "samp_id", "date_type"):
                    self.assertEqual(row[name], token)
                else:
                    self.assertEqual(row[name], Decimal(token))
                    if "." in token:
                        self.assertEqual(Decimal(row[name]).as_tuple().exponent, Decimal(token).as_tuple().exponent)

    def test_other_studies(self):
        for identifier, counts, failures in [
            (10443, [1020], 0), (10444, [185], 0), (10446, [495]*4, 5), (16617, [471,471,504], 3)
        ]:
            with self.subTest(study=identifier):
                data = app.test_client().get(f"/api/studies/{identifier}").json["datasets"]
                self.assertEqual(sorted(d["rowCount"] for d in data if d["status"] == "ok"), counts)
                self.assertEqual(sum(d["status"] == "error" for d in data), failures)
