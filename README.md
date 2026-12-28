# Exact Multiplicity Distribution of Modular Lucas Orbits in the Inert-Maximal Regime

[![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25729176.svg)](https://doi.org/10.5281/zenodo.25729176)
[![CI Verification](https://github.com/YOUR_USERNAME/inert-maximal-lucas-orbits/actions/workflows/ci.yml/badge.svg)](https://github.com/YOUR_USERNAME/inert-maximal-lucas-orbits/actions/workflows/ci.yml)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT & CC BY 4.0](https://img.shields.io/badge/License-MIT%20%2F%20CC--BY--4.0-green.svg)](LICENSE)

**Author:** Majid Ghandali ([ORCID: 0009-0001-1097-1770](https://orcid.org/0009-0001-1097-1770))  
**Release:** `v1.0.0` (2026-12-28)  
**Zenodo Archive DOI:** [10.5281/zenodo.25729176](https://doi.org/10.5281/zenodo.25729176)  
**MSC 2020:** `11B39`, `11T24`, `11L40`, `11G20`, `11G05`, `37P25`

---

## Overview

This repository is the permanent reproducibility archive accompanying the manuscript:

> Majid Ghandali, *Exact Multiplicity Distribution of Modular Lucas Orbits in the Inert-Maximal Regime: Elliptic Curve Traces, Multi-Shell Reciprocity, and Fluctuation Laws*.

It provides the compiled PDF and LaTeX source, a unified exact-arithmetic Python verification suite (`src/lucas_orbit_verifier.py`) covering all 17 theorems, propositions, lemmas, corollaries, remarks, and worked examples across Sections 1–4, a unit test suite, and the full machine-readable audit tables and cryptographic SHA-256 manifests.

---

## Repository Structure

```text
inert-maximal-lucas-orbits-v1.0.0/
├── README.md                          # Documentation and quick-start guide
├── LICENSE                            # Dual license: MIT (code) + CC-BY-4.0 (manuscript & data)
├── CITATION.cff                       # Citation File Format 1.2.0 metadata
├── .zenodo.json                       # Zenodo deposit metadata
├── requirements.txt                   # Optional acceleration and Excel dependencies
├── SHA256SUMS.txt                     # Archive-wide SHA-256 integrity manifest
├── manuscript/
│   ├── lucas_orbit_multiplicity.pdf   # Compiled manuscript (25 pages)
│   ├── lucas_orbit_multiplicity.tex   # LaTeX source (AMS article class)
│   └── references.bib                 # BibTeX bibliography (29 entries)
├── src/
│   └── lucas_orbit_verifier.py        # Unified Path A vs. Path B verifier (GUI + CLI + MP + Numba/NumPy)
├── tests/
│   └── test_lucas_orbit_verifier.py   # Unit test suite (unittest / pytest compatible)
└── data/
    ├── worked_examples_table1.csv     # Stage 0: Example 3.7 / Table 1 worked cases
    ├── q_minus1_audit.csv             # Stage 1: Q = -1 audit (1,228 primes, 3 <= q < 10,000)
    ├── general_q_audit.csv            # Stage 2: General Q audit (23 primes, 5 <= q < 100)
    ├── order3_audit.csv               # Stage 3: Order-3 E^(3) audit (148 primes, q < 2,000)
    ├── order4_audit.csv               # Stage 4: Order-4 square-shell audit (68 primes, q < 2,000)
    ├── fluctuation_moments.csv        # Stage 5: Corollary 4.6 empirical moments
    ├── theorem_audit_matrix.csv       # 17-claim theorem-by-theorem pass matrix
    ├── spot_check_witnesses.json      # Per-(q, P) witnesses with histogram SHA-256 digests
    ├── lucas_orbit_audit.xlsx         # Read-only protected 8-sheet Excel workbook with charts & KPIs
    ├── verification_report.json       # Complete machine-readable audit certificate
    └── SHA256SUMS.txt                 # Dataset SHA-256 manifest
```

---

## Quick Start

The core verifier runs on **Python 3.10+ using only the standard library** (zero mandatory external dependencies). If installed, `numpy` (vectorized exact-`int64` kernels), `numba` (`@njit(cache=True)` compiled kernels), and `openpyxl` (styled `.xlsx` export) are enabled automatically.

### 1. Verify Cryptographic Integrity
```bash
sha256sum -c SHA256SUMS.txt
(cd data && sha256sum -c SHA256SUMS.txt)
```

### 2. Run Unit Tests and 3-Tier Kernel Parity Check
```bash
python3 -m unittest -v tests/test_lucas_orbit_verifier.py
python3 src/lucas_orbit_verifier.py --verify-jit-kernels
```

### 3. Run the Verification Suite (CLI or Desktop GUI)
```bash
# Fast referee check (~2 s)
python3 src/lucas_orbit_verifier.py --cli --preset quick --out-dir ./audit_quick

# Standard audit (~4 s)
python3 src/lucas_orbit_verifier.py --cli --preset standard --out-dir ./audit_standard

# Full Remark 3.8 paper range (~20 s with NumPy + 7 workers)
python3 src/lucas_orbit_verifier.py --cli --preset paper --out-dir ./audit_paper

# Pure standard-library mode (no NumPy/Numba)
python3 src/lucas_orbit_verifier.py --cli --preset quick --no-numpy --no-numba --out-dir ./audit_stdlib

# Interactive Tkinter desktop GUI
python3 src/lucas_orbit_verifier.py --gui
```

---

## Verification Scope Summary (Remark 3.8, `--preset paper`)

`src/lucas_orbit_verifier.py` (SHA-256: `2051bbf848ba7ce94af373184558d34cb79626c63e834520948ba0f57536eae6`) contrasts **Path A** (direct first-return recurrence iteration $u_{n+1} = (P u_n - Q u_{n-1}) mod q$ with no divisor shortcuts) against **Path B** (closed-form character formulas, elliptic/hyperelliptic Frobenius traces, inversion reciprocity, and $K$-invariance):

| Stage | Mathematical Scope | Audited Domain | Key Counts Verified | Status |
| :--- | :--- | :--- | :--- | :---: |
| **Stage 0** | Example 3.7 / Table 1 | $q \in \{7, 11, 13, 17\}$ | 7 worked pairs + 4 complete admissible sets | `PASS` |
| **Stage 1** | $Q = -1$ two-shell regime (Secs. 1–3) | $3 \le q < 10{,}000$ | 1,228 primes, 2,151,208 admissible pairs, 5,420 direct orbits; complete-image $\{3, 5, 7\}$ | `PASS` |
| **Stage 2** | General $Q \in \mathbb{F}_q^{	imes}$ (Sec. 1.1, Prop. 4.1, Lem. 4.2, Cor. 4.3) | $5 \le q < 100$ | 23 primes, 1,032 $Q$-values, 20,867 triples, 27,340,010 cross-terms $S_{r,s}$ | `PASS` |
| **Stage 3** | Order-3 non-CM $E^{(3)}$ (Thm. 4.4, Rem. 4.5) | $q < 2{,}000,\ q \equiv 1 \pmod{3}$ | 148 primes, 61,798 triples, 1,966 direct orbits; complete-image $\{7, 13, 19\}$ | `PASS` |
| **Stage 4** | Order-4 square shells (Prop. 4.7, Cor. 4.3) | $q < 2{,}000,\ q \equiv 1 \pmod{8}$ | 68 primes, 1,324 direct orbits (1,308 exhaustive $q<300$ + 16 rep); complete-image $\{17, 41, 73\}$ | `PASS` |
| **Stage 5** | Fluctuation moments (Cor. 4.6) | $n=609$ ($d=2$), $n=148$ ($d=3$) | $(0.4930, 0.3665)$ vs. Arcsine $(0.5, 0.375)$; $(0.2514, 0.1247)$ vs. Sato–Tate $(0.25, 0.125)$ | `PASS` |

---

## Citation

```bibtex
@misc{Ghandali2026LucasOrbits,
  author       = {Ghandali, Majid},
  title        = {Exact Multiplicity Distribution of Modular Lucas Orbits in the Inert-Maximal Regime: Elliptic Curve Traces, Multi-Shell Reciprocity, and Fluctuation Laws},
  year         = {2026},
  month        = dec,
  publisher    = {Zenodo},
  version      = {1.0.0},
  doi          = {10.5281/zenodo.25729176},
  url          = {https://doi.org/10.5281/zenodo.25729176}
}
```

---

## License

* **Software** (`src/`, `tests/`): [MIT License](LICENSE).
* **Manuscript and Datasets** (`manuscript/`, `data/`): [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/).
