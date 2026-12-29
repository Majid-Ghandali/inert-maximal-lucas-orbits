# Inert-Maximal Lucas Orbits: Exact Multiplicity Distribution

[![Zenodo Archive DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25729176.svg)](https://doi.org/10.5281/zenodo.25729176)
[![Verification CI](https://github.com/Majid-Ghandali/inert-maximal-lucas-orbits/actions/workflows/ci.yml/badge.svg)](https://github.com/Majid-Ghandali/inert-maximal-lucas-orbits/actions/workflows/ci.yml)
[![License: MIT (code)](https://img.shields.io/badge/License-MIT%20(code)-yellow.svg)](LICENSE)
[![License: CC BY 4.0 (paper & data)](https://img.shields.io/badge/License-CC%20BY%204.0%20(paper%20%26%20data)-lightgrey.svg)](LICENSE)
[![Python](https://img.shields.io/badge/Python-3.10%2B-blue.svg)](https://www.python.org/)

**Majid Ghandali** · Independent Researcher, Tehran, Iran · 2026<br>
ORCID: [0009-0001-1097-1770](https://orcid.org/0009-0001-1097-1770)

Reproducibility materials for the preprint:

> *Exact Multiplicity Distribution of Modular Lucas Orbits in the Inert-Maximal Regime: Elliptic Curve Traces, Multi-Shell Reciprocity, and Fluctuation Laws*

> **Proof versus computation.** All mathematical theorems, propositions, lemmas, and corollaries are proved deductively in the manuscript. Computations in this repository provide finite-range consistency verification of the stated identities and reported numerical results; they are not a substitute for the proofs.

---

## Citation and DOI record

This release archives the compiled preprint, LaTeX source, unified verification software, unit tests, and checksum-recorded audit datasets as a single citable Zenodo record:

| Object | Scope | DOI |
| --- | --- | --- |
| Preprint & reproducibility archive (`v1.0.0`) | Manuscript (`manuscript/`), verifier (`src/`, `tests/`), and audited datasets (`data/`) | [10.5281/zenodo.25729176](https://doi.org/10.5281/zenodo.25729176) |

- Citation File Format metadata: [`CITATION.cff`](CITATION.cff)
- Zenodo deposit metadata: [`.zenodo.json`](.zenodo.json)

---

## Quick start

```bash
git clone https://github.com/Majid-Ghandali/inert-maximal-lucas-orbits.git
cd inert-maximal-lucas-orbits

python -m venv .venv
source .venv/bin/activate          # macOS/Linux (use python3 if needed)
# .\.venv\Scripts\Activate.ps1     # Windows PowerShell

python -m pip install --upgrade pip
python -m pip install -r requirements.txt   # optional: NumPy, Numba, OpenPyXL

# Deterministic unit tests & 3-tier kernel parity self-test
python -m unittest -v tests/test_lucas_orbit_verifier.py
python src/lucas_orbit_verifier.py --verify-jit-kernels
```

A successful self-test ends with:

```text
Ran 9 tests ... OK
```

and `"status": "PASS"` from `--verify-jit-kernels`. The core verifier also runs on the Python 3.10+ standard library alone with zero external packages installed.

---

## Main results (statements only)

Let $`q \gt 2`$ be prime and $`P, Q \in \mathbb{F}_q^{\times}`$ with discriminant $`\Delta = P^2 - 4Q`$ satisfying $`\chi_q(\Delta) = -1`$ (inertness), where $`\chi_q`$ is the Legendre symbol modulo $`q`$ with $`\chi_q(0) = 0`$. Let $`d := \mathrm{ord}_{\mathbb{F}_q^{\times}}(Q)`$, and suppose the characteristic root $`\alpha_{P,Q} = (P + \sqrt{\Delta})/2 \in \mathbb{F}_{q^2}^{\times}`$ attains maximal multiplicative order $`d(q+1)`$. For the modular Lucas sequence $`u_0 = 0`$, $`u_1 = 1`$, $`u_{n+1} = P u_n - Q u_{n-1} \pmod{q}`$ of minimal period $`\pi_{P,Q}(q) = d(q+1)`$, the pointwise fiber multiplicity $`m_{q,P,Q}(y) := \lvert \lbrace 0 \le n \lt d(q+1) : u_n \equiv y \pmod{q} \rbrace \rvert`$ satisfies (Proposition 4.1):

$$
m_{q,P,Q}(y) = d + \sum_{r=0}^{d-1} \chi_q\left(\Delta y^2 + 4 Q^r\right) \in \lbrace 0, 1, \dots, 2d \rbrace,
$$

and every centered second-moment cross-term ($`0 \le r \lt s \lt d`$) reduces to the Frobenius trace of a Legendre elliptic curve $`\mathcal{L}_{Q^{s-r}} : w^2 = x(x+1)(x + Q^{s-r})`$.

In the square-shell regime $`\chi_q(Q) = +1`$, pointwise inversion reciprocity (Lemma 4.2) and a free subgroup action of order $`2d`$ on $`\mathbb{F}_q^{\times}`$ (Corollary 4.3) yield

$$
m_{q,P,Q}(y) + m_{q,P,Q}\left(\frac{4}{\Delta y}\right) = 2d \quad (y \in \mathbb{F}_q^{\times}),
$$

$$
N_{2d} = N_0 + 1, \qquad N_j = N_{2d-j} \quad (1 \le j \le 2d - 1), \qquad 2d \mid N_j \quad (0 \le j \lt 2d),
$$

where $`N_j := \lvert \lbrace y \in \mathbb{F}_q : m_{q,P,Q}(y) = j \rbrace \rvert`$. Combining these symmetries with elliptic and hyperelliptic Frobenius traces resolves three regimes in closed form:

**1. Two shells ($`Q = -1`$, $`d = 2`$; Theorem 3.3 & Corollary 3.5).** Via quartic folding onto the Gauss CM curve $`E_1 : w^2 = x^3 - x`$, the ordinary branch $`q \equiv 1 \pmod{4}`$ has $`N_1 = N_3 = 0`$ and

$$
N_0 = \frac{q - 3 + a_q(E_1)}{4}, \qquad N_2 = \frac{q + 1 - a_q(E_1)}{2}, \qquad N_4 = \frac{q + 1 + a_q(E_1)}{4}, \qquad \lvert \mathrm{Im}\,\Phi_P \rvert = \frac{3q + 3 - a_q(E_1)}{4},
$$

unifying the supersingular branch $`q \equiv 3 \pmod{4}`$ ($`a_q(E_1) = 0`$) and giving complete-image primes $`q \in \lbrace 3, 5, 7 \rbrace`$.

**2. Three shells ($`\mathrm{ord}(Q) = 3`$, $`q \equiv 1 \pmod{3}`$; Theorem 4.4).** All three cross-terms collapse to the fixed non-CM elliptic curve $`E^{(3)} : w^2 = x^3 - x^2 + x`$ (conductor $`24`$), determining $`(N_0, \dots, N_6)`$ and $`\lvert \mathrm{Im}\,\Phi_{P,Q} \rvert = (7q + 7 - 3a_q(E^{(3)}))/8`$, with complete-image primes $`q \in \lbrace 7, 13, 19 \rbrace`$.

**3. Four square shells ($`\mathrm{ord}(Q) = 4`$, $`q \equiv 1 \pmod{8}`$; Proposition 4.7).** Pairing pairwise correlations with the four-shell sign correlation determines $`(N_0, \dots, N_8)`$ via $`E_1`$, $`E^{(4)} : w^2 = u^3 + 2u^2 + 2u`$, and $`G : w^2 = t^5 - t`$ (whose trace reduces on $`q \equiv 1 \pmod{8}`$ to $`E_2 : w^2 = u^3 + 4u^2 + 2u`$), with complete-image primes $`q \in \lbrace 17, 41, 73 \rbrace`$.

**4. Asymptotic fluctuation contrast (Corollary 4.6).** Normalized orbit-image fluctuations $`X_q^{(2)}`$ obey the CM Dirac–arcsine mixture $`\mu_{\mathrm{CM}} = \frac{1}{2}\delta_0 + \frac{1}{2\pi\sqrt{1 - t^2}}\,dt`$ over all odd primes, whereas $`X_q^{(3)}`$ obeys the Sato–Tate semicircle law $`\mu_{\mathrm{ST}} = \frac{2}{\pi}\sqrt{1 - t^2}\,dt`$ on $`q \equiv 1 \pmod{3}`$ (and separately on $`q \equiv 1, 7 \pmod{12}`$).

For complete hypotheses, proofs, and literature comparisons, see [`manuscript/lucas_orbit_multiplicity.tex`](manuscript/lucas_orbit_multiplicity.tex) and [`manuscript/lucas_orbit_multiplicity.pdf`](manuscript/lucas_orbit_multiplicity.pdf).

---

## Verification headline (committed evidence)

Reported full-paper run (`--preset paper`, Remark 3.8):

| Stage | Audited Domain | Key Counts Verified | Mismatches |
| --- | --- | ---: | ---: |
| **Stage 0** (Example 3.7 / Table 1) | $`q \in \lbrace 7, 11, 13, 17 \rbrace`$ | 7 worked pairs + 4 complete sets | **0** |
| **Stage 1** ($`Q = -1`$, Sections 1–3) | $`3 \le q \lt 10{,}000`$ | 1,228 primes; 2,151,208 admissible pairs; 5,420 direct orbits | **0** |
| **Stage 2** (General $`Q`$, Prop. 4.1 / Lem. 4.2 / Cor. 4.3) | $`5 \le q \lt 100`$ | 23 primes; 1,032 $`Q`$-values; 20,867 triples; 27,340,010 cross-terms | **0** |
| **Stage 3** (Order-3 $`E^{(3)}`$, Thm. 4.4 / Rem. 4.5) | $`q \lt 2{,}000`$, $`q \equiv 1 \pmod{3}`$ | 148 primes; 61,798 triples; 1,966 direct orbits | **0** |
| **Stage 4** (Order-4 square shells, Prop. 4.7) | $`q \lt 2{,}000`$, $`q \equiv 1 \pmod{8}`$ | 68 trace primes; 1,324 direct orbits (1,308 full + 16 rep) | **0** |
| **Stage 5** (Corollary 4.6 empirical moments) | $`n = 609`$ ($`d=2`$), $`n = 148`$ ($`d=3`$) | Arcsine (0.4930, 0.3665) vs. (0.5, 0.375); ST (0.2514, 0.1247) vs. (0.25, 0.125) | **0** |
| **All 17 manuscript claims** | Sections 1–4 | **8,952,060** cumulative assertions (`PASS`) | **0** |

Committed evidence artifacts:

- Theorem-by-theorem matrix: [`data/theorem_audit_matrix.csv`](data/theorem_audit_matrix.csv)
- Primary & multi-shell CSV databases: [`data/q_minus1_audit.csv`](data/q_minus1_audit.csv), [`data/general_q_audit.csv`](data/general_q_audit.csv), [`data/order3_audit.csv`](data/order3_audit.csv), [`data/order4_audit.csv`](data/order4_audit.csv), [`data/fluctuation_moments.csv`](data/fluctuation_moments.csv), [`data/worked_examples_table1.csv`](data/worked_examples_table1.csv)
- Spot-check witnesses & full JSON certificate: [`data/spot_check_witnesses.json`](data/spot_check_witnesses.json), [`data/verification_report.json`](data/verification_report.json)
- Protected multi-sheet Excel workbook: [`data/lucas_orbit_audit.xlsx`](data/lucas_orbit_audit.xlsx)

These are finite computational results offered as independent consistency evidence, not as numerical proofs.

---

## What the program computes

The unified verifier [`src/lucas_orbit_verifier.py`](src/lucas_orbit_verifier.py) enforces strict **Path A vs. Path B** independence across all 17 manuscript claims:

| Verification Path | Method | Role |
| --- | --- | --- |
| **Path A (Direct Arithmetic)** | Direct first-return iteration of $`u_{n+1} = (P u_n - Q u_{n-1}) \bmod q`$ from $`(0, 1)`$ with no divisor shortcuts | Measures minimal period $`\pi`$, rank $`\rho`$, scalar $`s`$, raw multiplicity histogram $`m(y)`$, stratum counts $`N_j`$, and shell confinement |
| **Path B (Closed-Form Theory)** | $`\mathbb{F}_{q^2}^{\times}`$ root-order enumeration, Legendre tables $`\chi_q`$, elliptic/hyperelliptic Frobenius traces, Cornacchia Gaussian decompositions, dilation factors, inversion reciprocity, and $`K`$-invariance | Evaluates every closed-form theorem, proposition, lemma, and corollary independently of Path A |

### Computational acceleration backends

| Tier | Backend | Method | Dependencies |
| --- | --- | --- | --- |
| **1** | Numba JIT | `@njit(cache=True)` compiled `int64` finite-field, trace, and orbit kernels | `numba`, `numpy` (optional) |
| **2** | NumPy BLAS | Vectorized exact-`int64` lookups and Gram-matrix cross-terms $`C C^{\top}`$ | `numpy` (optional) |
| **3** | Pure Python | Exact arbitrary-precision Python 3.10+ standard-library fallback | None (built-in) |

The program automatically selects the highest available tier and supports parallel chunk execution across multiple CPU cores via `ProcessPoolExecutor`.

---

## Full verification commands

*(On macOS/Linux systems where `python` is not aliased to Python 3, replace `python` with `python3`.)*

Fast referee check (`quick` preset, ~2 s):

```bash
python src/lucas_orbit_verifier.py \
  --cli \
  --preset quick \
  --out-dir audit_quick
```

Standard audit (`standard` preset, ~4 s):

```bash
python src/lucas_orbit_verifier.py \
  --cli \
  --preset standard \
  --out-dir audit_standard
```

Full manuscript Remark 3.8 range (`paper` preset, ~20 s with NumPy + multiprocessing; faster with Numba):

```bash
python src/lucas_orbit_verifier.py \
  --cli \
  --preset paper \
  --out-dir audit_paper
```

Pure standard-library run (zero external dependencies):

```bash
python src/lucas_orbit_verifier.py \
  --cli \
  --preset quick \
  --no-numpy \
  --no-numba \
  --no-excel \
  --out-dir audit_stdlib
```

Desktop GUI and interactive terminal menu:

```bash
python src/lucas_orbit_verifier.py --gui
python src/lucas_orbit_verifier.py --interactive
```

In parallel mode, the automatic worker policy is `min(8, max(1, (os.cpu_count() or 1) - 1))` (with `1` worker when `cpu_count <= 2`). Use `--workers N` to override that policy, or `--exhaustive-all-P` to force direct first-return orbits for every admissible $`P`$ up to `--stage1-max-q`. Always target a **new** `--out-dir` for local reruns; do **not** overwrite the frozen `data/` directory.

Windows PowerShell:

```powershell
python -m unittest -v tests\test_lucas_orbit_verifier.py
python src\lucas_orbit_verifier.py --verify-jit-kernels
python src\lucas_orbit_verifier.py --cli --preset paper --out-dir audit_paper
```

Full CLI help:

```bash
python src/lucas_orbit_verifier.py --help
```

---

## Frozen reproducibility release (v1.0.0)

Canonical release: **v1.0.0** (Zenodo DOI [`10.5281/zenodo.25729176`](https://doi.org/10.5281/zenodo.25729176))<br>
Executable artifact: [`src/lucas_orbit_verifier.py`](src/lucas_orbit_verifier.py) (`SHA-256`: `2051bbf848ba7ce94af373184558d34cb79626c63e834520948ba0f57536eae6`)

Official frozen evidence bundle:

```text
data/
```

This directory is byte-preserved and checksum-recorded. Do **not** rename files in it, normalize its line endings, edit it, or overwrite it with a new rerun.

Authoritative integrity manifests:

```text
data/SHA256SUMS.txt
SHA256SUMS.txt
```

### Integrity verification

Inside `data/` (verifies all 10 frozen audit artifacts; checked automatically by GitHub Actions CI):

```bash
cd data
sha256sum -c SHA256SUMS.txt
```

From the repository root (verifies the full GitHub repository files):

```bash
sha256sum -c SHA256SUMS.txt
```

Windows PowerShell (example for a single file):

```powershell
Get-FileHash src\lucas_orbit_verifier.py -Algorithm SHA256
# Expected: 2051BBF848BA7CE94AF373184558D34CB79626C63E834520948BA0F57536EAE6
```

---

## Repository layout

```text
manuscript/
  lucas_orbit_multiplicity.pdf      compiled 25-page manuscript (CC BY 4.0)
  lucas_orbit_multiplicity.tex      AMS LaTeX source
  references.bib                    BibTeX bibliography (29 entries)
src/
  lucas_orbit_verifier.py           unified Path A vs. Path B verifier (GUI + CLI + Numba/NumPy/stdlib)
tests/
  test_lucas_orbit_verifier.py      unit test suite (unittest / pytest compatible)
data/
  worked_examples_table1.csv        Stage 0: Example 3.7 / Table 1 audit
  q_minus1_audit.csv                Stage 1: Q = -1 audit (1,228 primes, 3 <= q < 10,000)
  general_q_audit.csv               Stage 2: General Q audit (23 primes, 5 <= q < 100)
  order3_audit.csv                  Stage 3: Order-3 E^(3) audit (148 primes, q < 2,000)
  order4_audit.csv                  Stage 4: Order-4 square-shell audit (68 primes, q < 2,000)
  fluctuation_moments.csv           Stage 5: Corollary 4.6 empirical fluctuation moments
  theorem_audit_matrix.csv          17-claim theorem-by-theorem pass matrix
  spot_check_witnesses.json         per-(q, P) witnesses with histogram SHA-256 digests
  lucas_orbit_audit.xlsx            read-only protected 8-sheet Excel workbook with KPIs & charts
  verification_report.json          complete machine-readable audit certificate
  SHA256SUMS.txt                    dataset SHA-256 manifest
.github/workflows/ci.yml            automated GitHub Actions verification workflow
LICENSE                             dual license notice (MIT for code; CC BY 4.0 for manuscript & data)
CITATION.cff                        Citation File Format 1.2.0 metadata
.zenodo.json                        Zenodo deposit metadata
.gitignore                          Python, Numba, and LaTeX ignore rules
requirements.txt                    optional acceleration and Excel dependencies
SHA256SUMS.txt                      repository SHA-256 integrity manifest
README.md                           repository guide
```

---

## Requirements

- **Core verification:** Python **3.10+** standard library only (zero mandatory dependencies).
- **Optional acceleration & Excel export** ([`requirements.txt`](requirements.txt)): `numpy>=1.24`, `numba>=0.58`, `openpyxl>=3.1`.
- **Tested environments:** Linux (Python 3.10.16, NumPy 1.26.3 — frozen `data/` certificate in [`data/verification_report.json`](data/verification_report.json)) and Windows 11 (Python 3.12.7, NumPy 2.5.5, Numba 0.68.1, OpenPyXL).

---

## Manuscript compilation

Source: [`manuscript/lucas_orbit_multiplicity.tex`](manuscript/lucas_orbit_multiplicity.tex)

```bash
cd manuscript
pdflatex -interaction=nonstopmode lucas_orbit_multiplicity.tex
bibtex lucas_orbit_multiplicity
pdflatex -interaction=nonstopmode lucas_orbit_multiplicity.tex
pdflatex -interaction=nonstopmode lucas_orbit_multiplicity.tex
```

A standard TeX Live or MiKTeX installation providing `amsart`, `natbib` (`plainnat.bst`), `amsmath`, `amssymb`, `amsthm`, `booktabs`, `array`, `placeins`, `geometry`, and `hyperref` is required. The release source compiles cleanly with 0 warnings and 0 overfull hboxes.

---

## BibTeX

```bibtex
@misc{Ghandali2026LucasOrbits,
  author       = {Ghandali, Majid},
  title        = {Exact Multiplicity Distribution of Modular {L}ucas Orbits in
                  the Inert-Maximal Regime: Elliptic Curve Traces, Multi-Shell
                  Reciprocity, and Fluctuation Laws},
  year         = {2026},
  month        = dec,
  version      = {v1.0.0},
  publisher    = {Zenodo},
  doi          = {10.5281/zenodo.25729176},
  url          = {https://doi.org/10.5281/zenodo.25729176}
}
```

---

## License

This repository uses a deliberate dual-license structure:

| Content | Path | License |
| --- | --- | --- |
| Verification software, unit tests, and dependency list | [`src/`](src/), [`tests/`](tests/), [`requirements.txt`](requirements.txt) | **MIT** |
| Manuscript (PDF, LaTeX, bibliography), verification datasets, and documentation | [`manuscript/`](manuscript/), [`data/`](data/), [`README.md`](README.md), [`CITATION.cff`](CITATION.cff) | **CC BY 4.0** |

Full license text and scope notice: [`LICENSE`](LICENSE).

---

## Author

**Majid Ghandali**<br>
Independent Researcher, Tehran, Iran<br>
Email: [majid.ghandali@gmail.com](mailto:majid.ghandali@gmail.com)<br>
ORCID: [0009-0001-1097-1770](https://orcid.org/0009-0001-1097-1770)
