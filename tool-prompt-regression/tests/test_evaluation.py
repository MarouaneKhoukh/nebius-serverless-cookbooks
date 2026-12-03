from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

import report
import worker


def case(i):
    return dict(id=str(i), request="what is <today>?", server="clock", expected="now",
                tools=[dict(name="now", description="time"), dict(name="later", description="schedule")])


class Memory(dict):
    def put(self, key, value):
        self[key] = value


class WorkerTests(unittest.TestCase):
    def test_reference_is_hidden_and_menus_paired(self):
        c = case(0)
        a, b = [worker.conversation(c, p) for p in ("a","b")]
        self.assertEqual(a[1], b[1])
        self.assertEqual(set(json.loads(a[1]["content"])), {"tools","request"})
        self.assertEqual([t["number"] for t in json.loads(a[1]["content"])["tools"]], [1,2])

    def test_output_must_be_a_menu_number(self):
        self.assertEqual(worker.decode(case(1), " 2\n"), "later")
        for raw in ("pick 1", "0", "3", ""):
            self.assertIsNone(worker.decode(case(1), raw))

    def test_resume_reuses_only_paired_batches(self):
        store = Memory()
        cases = [case(i) for i in range(35)]
        calls = []
        def predict(messages):
            calls.append(len(messages))
            if len(calls) == 4:
                raise RuntimeError("lost compute between variants")
            return ["1"] * len(messages)
        def run():
            with redirect_stdout(StringIO()):
                return worker.evaluate(cases, dict(current="a",candidate="b"), store, {"version":1}, lambda:predict)
        with self.assertRaisesRegex(RuntimeError,"lost compute"):
            run()
        self.assertNotIn("candidate.jsonl",store)
        self.assertEqual(run(), dict(paired=35,new=3,reused=32))
        self.assertEqual(calls, [32,32,3,3,3,3])
        self.assertEqual(len(store["candidate.jsonl"].splitlines()),35)
        self.assertEqual(run()["reused"],35)

    def test_changed_settings_refused(self):
        with self.assertRaisesRegex(ValueError,"new output prefix"):
            worker.evaluate([], {}, Memory({"run.json":b"other"}), {}, None)

    def test_incomplete_checkpoint_refused(self):
        with self.assertRaisesRegex(ValueError,"IDs differ"):
            worker.validate_batch([], [case(1)])

    def test_launcher_requires_a_cap(self):
        env = dict(os.environ, NEBIUS_PROJECT_ID="test",NEBIUS_SUBNET_ID="test")
        env.pop("SPOT_PRICING_POLICY_ID",None)
        p = subprocess.run(["bash","scripts/submit.sh","--dry-run"], env=env, capture_output=True,text=True)
        self.assertNotEqual(p.returncode,0)
        self.assertIn("capped pricing policy", p.stderr)


class ReportTests(unittest.TestCase):
    def fixture(self):
        cases = {str(i):case(i) for i in range(4)}
        def preds(values):
            return {str(i):dict(id=str(i),tool=v) for i,v in enumerate(values)}
        return cases, {"current":preds(["now","later","now",None]),
                       "candidate":preds(["now","now","later","later"])}

    def test_all_transitions_and_confusions(self):
        s, rows = report.score(*self.fixture())
        self.assertEqual(s["outcomes"],dict.fromkeys(report.OUTCOMES.values(),1))
        self.assertEqual(s["delta_pp"],0)
        self.assertEqual(s["invalid"],dict(current=1,candidate=0))
        self.assertEqual(s["confusions"]["candidate"][0], dict(expected="now",predicted="later",count=2))
        self.assertEqual(len(rows),4)

    def test_missing_extra_and_duplicate_ids(self):
        cases,pred = self.fixture()
        pred["current"]["x"] = pred["current"].pop("1")
        with self.assertRaisesRegex(ValueError,"every input ID"):
            report.score(cases,pred)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"predictions.jsonl"
            path.write_text('{"id":"1"}\n' * 2)
            with self.assertRaisesRegex(ValueError,"Duplicate"):
                report.keyed(path)

    def test_html_escapes_and_csv_includes_changed_wrong_answer(self):
        s, rows = report.score(*self.fixture())
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)
            report.save(s,rows,out)
            self.assertIn("&lt;today&gt;",(out/"report.html").read_text())
            self.assertIn("both wrong",(out/"changes.csv").read_text())

    def test_bundled_data(self):
        cases = report.keyed(report.ROOT/"data/cases.jsonl.gz")
        self.assertEqual(len(cases),2000)
        self.assertEqual(len({c["request"].strip().casefold() for c in cases.values()}),2000)
        for c in cases.values():
            self.assertIn(c["expected"], {t["name"] for t in c["tools"]})
