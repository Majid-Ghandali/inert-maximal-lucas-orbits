"""
Unit tests for src/lucas_orbit_verifier.py (v1.0.0).
Compatible with both Python's built-in `unittest` and `pytest`:

    python3 -m unittest -v tests/test_lucas_orbit_verifier.py
    pytest -v tests/test_lucas_orbit_verifier.py
"""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR / "src"))
import lucas_orbit_verifier as lov


class TestCoreArithmetic(unittest.TestCase):
    def test_primes_and_phi(self):
        self.assertEqual(lov.primes_below(20), [2, 3, 5, 7, 11, 13, 17, 19])
        self.assertEqual(lov.euler_phi(16), 8)
        self.assertEqual(lov.euler_phi(28), 12)

    def test_legendre_and_linear_inverses(self):
        for q in (5, 7, 11, 13, 17, 31):
            chi = lov.py_legendre_table(q)
            self.assertEqual(chi[0], 0)
            self.assertEqual(sum(1 for v in chi if v == 1), (q - 1) // 2)
            inv = lov.py_inv_table(q)
            for a in range(1, q):
                self.assertEqual((a * inv[a]) % q, 1)

    def test_gauss_primary_decomposition(self):
        # Unique q = a^2 + b^2 with a odd, b > 0 even, a + b == 1 (mod 4)
        expected = {5: (-1, 2), 13: (3, 2), 17: (1, 4), 29: (-5, 2), 37: (-1, 6)}
        for q, (a_exp, b_exp) in expected.items():
            a, b = lov.gauss_primary_ab(q)
            self.assertEqual((a, b), (a_exp, b_exp))
            self.assertEqual(a * a + b * b, q)
            self.assertEqual((a + b) % 4, 1)


class TestEllipticCurveTraces(unittest.TestCase):
    def test_E1_supersingular_and_ordinary(self):
        # E_1: w^2 = x^3 - x
        for q in (3, 7, 11, 19, 23, 31):
            chi = lov.py_legendre_table(q)
            aq = -sum(chi[(x * x * x - x) % q] for x in range(q))
            self.assertEqual(aq, 0)
        known = {5: -2, 13: 6, 17: 2, 29: -10, 37: -2}
        for q, exp_aq in known.items():
            chi = lov.py_legendre_table(q)
            aq = -sum(chi[(x * x * x - x) % q] for x in range(q))
            self.assertEqual(aq, exp_aq)

    def test_E3_traces_and_torsion_congruence(self):
        # E^(3): w^2 = x^3 - x^2 + x (Theorem 4.4 & Remark 4.5)
        known = {7: 0, 13: -2, 19: -4, 31: 8, 37: 6, 43: 4}
        for q, exp_A in known.items():
            chi = lov.py_legendre_table(q)
            A = -sum(chi[(x * x * x - x * x + x) % q] for x in range(q))
            self.assertEqual(A, exp_A)
            self.assertEqual((A - (q + 1)) % 8, 0)


class TestMultiShellOrbitsAndKernelParity(unittest.TestCase):
    def test_three_tier_kernel_parity(self):
        res = lov.verify_jit_kernel_parity()
        self.assertEqual(res["status"], "PASS")
        self.assertGreater(res["checks_passed"], 100)

    def test_worked_examples_table1(self):
        tracker = lov.AuditTracker()
        rows = lov.run_stage0_worked_examples(tracker)
        self.assertEqual(len(rows), 7)
        self.assertEqual(tracker.errors, [])
        self.assertTrue(all(r["status"] == "PASS" for r in rows))

    def test_order4_scaling_substitution_F17(self):
        # Proposition 4.7(1): x = Q^{-1} u => x(x+1)(x+Q^{-1}) == Q u(u+1)(u+Q)
        q, Q, Q_inv = 17, 4, 13
        for u in range(q):
            x = (Q_inv * u) % q
            self.assertEqual((x * (x + 1) * (x + Q_inv)) % q, (Q * u * (u + 1) * (u + Q)) % q)

    def test_quick_end_to_end_pipeline(self):
        with tempfile.TemporaryDirectory() as tmp_dir:
            cfg = lov.make_config("quick", tmp_dir, workers=2, export_excel=False, quiet=True)
            tracker = lov.AuditTracker()
            report = lov.execute_pipeline(cfg, tracker)
            self.assertEqual(report["status"], "PASS")
            self.assertEqual(report["errors"], [])
            self.assertEqual(report["stage_summaries"]["stage1_q_minus1"]["complete_image_primes_d2"], [3, 5, 7])
            self.assertEqual(report["stage_summaries"]["stage3_order3"]["complete_image_primes_d3"], [7, 13, 19])
            self.assertEqual(report["stage_summaries"]["stage4_order4"]["complete_image_primes_d4"], [17, 41, 73])


if __name__ == "__main__":
    unittest.main(verbosity=2)
