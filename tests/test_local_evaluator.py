import csv
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from src.evaluator.evaluator import check_scores, evaluate
from src.evaluator.validator import ValidationError, validate_dataset


class EvaluatorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.data = self.root / "data"
        self.sub = self.root / "sub"
        self.data.mkdir()
        self.sub.mkdir()
        n = 4000
        self.t = np.arange(n) / 2000
        self.x = np.column_stack([np.sin(self.t * 12)] * 3)
        self.meta = dict(team="1B", method_name="Hybrid", uses_rpm=True, interface_version="0.2.4")
        np.savez(self.data / "line_input.npz", t=self.t, gyro_meas=self.x, acc_meas=self.x, motor_speed=np.ones((n, 4))*900, meta=json.dumps({"fs": 2000}))
        np.savez(self.data / "line_truth.npz", t=self.t, gyro_true=self.x, acc_true=self.x,
                 gyro_vib=np.zeros_like(self.x), acc_vib=np.zeros_like(self.x),
                 gyro_noise=np.zeros_like(self.x), acc_noise=np.zeros_like(self.x))
        self.write_output(self.x)

    def write_output(self, x):
        np.savez(self.sub / "line.npz", gyro_filt=x, acc_filt=x, meta=json.dumps(self.meta))

    def test_valid(self):
        self.assertEqual(validate_dataset(self.data, self.sub), 1)

    def test_wrong_shape(self):
        self.write_output(self.x[:-1])
        with self.assertRaises(ValidationError):
            validate_dataset(self.data, self.sub)

    def test_nonfinite_output(self):
        self.x[0, 0] = np.nan
        self.write_output(self.x)
        with self.assertRaises(ValidationError):
            validate_dataset(self.data, self.sub)

    def test_metadata(self):
        self.meta["uses_rpm"] = "true"
        self.write_output(self.x)
        with self.assertRaises(ValidationError):
            validate_dataset(self.data, self.sub)

    def test_absent_truth(self):
        (self.data / "line_truth.npz").unlink()
        with self.assertRaises(ValidationError):
            validate_dataset(self.data, self.sub)

    def test_adapter_subprocess(self):
        # Mock upstream CLI only; no claim of actual scientific scoring.
        scorer = self.root / "scorer"
        module = scorer / "src/evaluator"
        module.mkdir(parents=True)
        (module.parent / "__init__.py").touch()
        (module / "__init__.py").touch()
        (module / "score.py").write_text(
            "import sys\nfrom pathlib import Path\n"
            "Path(sys.argv[sys.argv.index('--out')+1]).write_text("
            "'dataset,sensor,M0,M1,M2_ms,M3_db,eligible,error\\n"
            "line,gyro,0,0,,0,no,\\nline,acc,0,0,,0,,\\n')\n"
        )
        destination = self.root / "result.csv"
        with patch("src.evaluator.evaluator.verify_scorer", return_value=scorer):
            self.assertEqual(evaluate(self.data, self.sub, destination, scorer), destination)
        with destination.open() as f:
            self.assertEqual(len(list(csv.DictReader(f))), 2)

    def test_score_error_detected(self):
        result = self.root / "bad.csv"
        result.write_text("dataset,sensor,M0,M1,M2_ms,M3_db,eligible,error\nline,gyro,,,,,,bad input\n")
        with self.assertRaises(ValueError):
            check_scores(result, 1)


if __name__ == "__main__":
    unittest.main()
