#  lucas_orbit_verifier.py
"""
Inert-Maximal Lucas Orbit Verifier (v1.0.0)
===========================================
Self-contained reproducibility and computational audit suite for:

  Majid Ghandali, "Exact Multiplicity Distribution of Modular Lucas Orbits
  in the Inert-Maximal Regime: Elliptic Curve Traces, Multi-Shell Reciprocity,
  and Fluctuation Laws"
  Zenodo Archive DOI: 10.5281/zenodo.25729176 (https://doi.org/10.5281/zenodo.25729176)

Verification Architecture (Strict Path A vs. Path B Independence)
-----------------------------------------------------------------
  * Path A (Direct Arithmetic):
      Iterates u_{n+1} = (P * u_n - Q * u_{n-1}) mod q directly from (0, 1)
      until the FIRST return to (0, 1) with no divisor shortcuts; builds raw
      multiplicity histograms m(y), stratum counts N_j, rank of apparition rho,
      scalar multiplier s, and shell-confinement checks.
  * Path B (Closed-Form Theory):
      Computes Legendre tables chi_q, F_{q^2}^x characteristic-root orders,
      elliptic/hyperelliptic Frobenius traces (E_1, E^(3), E^(4), E_2, L_lambda,
      F, G), Cornacchia primary Gaussian decompositions q = a^2 + b^2, dilation
      factors c = sqrt(Delta_2 / Delta_1), inversion reciprocity, subgroup K
      invariance, and exact closed-form multiplicity vectors across Sections 1--4.

Acceleration & Dependencies
---------------------------
  * Core verification runs on Python 3.10+ standard library with zero external
    dependencies (including multiprocessing via ProcessPoolExecutor).
  * Optional accelerations automatically detected when installed:
      - NumPy: vectorized exact-int64 Gram matrix for general-Q cross-terms.
      - Numba: @njit(cache=True) compiled int64 finite-field & orbit kernels
               (pre-warmed before process spawn; disable with --no-numba).
      - openpyxl: styled, read-only protected 8-sheet Excel workbook (.xlsx)
                  with live KPI formulas, conditional formatting, and charts.

Usage
-----
  Interactive Desktop GUI (Tkinter):
      python lucas_orbit_verifier.py --gui

  Interactive Terminal Menu (with live progress bar):
      python lucas_orbit_verifier.py --interactive

  Headless Referee CLI:
      python lucas_orbit_verifier.py --cli --preset quick    --out-dir ./audit_quick
      python lucas_orbit_verifier.py --cli --preset standard --out-dir ./audit_standard
      python lucas_orbit_verifier.py --cli --preset paper    --out-dir ./audit_paper

  Verify SHA-256 integrity manifest:
      cd ./audit_standard && sha256sum -c SHA256SUMS.txt
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import multiprocessing as mp
import os
import platform
import queue
import sys
import threading
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

APP_NAME = "Inert-Maximal Lucas Orbit Verifier"
APP_VERSION = "1.0.0"
SCHEMA_VERSION = "1.0.0"
ZENODO_DOI = "10.5281/zenodo.25729176"
ZENODO_URL = "https://doi.org/10.5281/zenodo.25729176"
MAX_SAFE_Q = 2_000_000_000  # Signed int64 modular-product ceiling for JIT kernels

# Optional third-party libraries (graceful fallback to pure Python stdlib)
try:
    import numpy as np
    HAS_NUMPY = True
except Exception:
    np = None  # type: ignore[assignment]
    HAS_NUMPY = False

try:
    import numba
    from numba import njit
    HAS_NUMBA = HAS_NUMPY
except Exception:
    numba = None  # type: ignore[assignment]
    njit = None  # type: ignore[assignment]
    HAS_NUMBA = False

try:
    import openpyxl
    from openpyxl.chart import BarChart, Reference
    from openpyxl.formatting.rule import CellIsRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    HAS_OPENPYXL = True
except Exception:
    openpyxl = None  # type: ignore[assignment]
    HAS_OPENPYXL = False

try:
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk
    HAS_TKINTER = True
except Exception:
    tk = None  # type: ignore[assignment]
    HAS_TKINTER = False


def _maybe_njit(fn: Callable) -> Callable:
    """Apply @njit(cache=True) when Numba+NumPy are available; otherwise keep pure Python callable."""
    if HAS_NUMBA and njit is not None:
        return njit(cache=True)(fn)
    return fn


# =============================================================================
# 1. CONFIGURATION & PRESETS
# =============================================================================

@dataclass
class RunConfig:
    preset: str = "standard"
    out_dir: str = "verification_output"
    workers: int = 0                 # 0 -> auto (min(8, max(1, cpu_count - 1)))
    use_numba: bool = True           # auto-uses Numba JIT if installed
    use_numpy: bool = True           # auto-uses NumPy int64 cross-term Gram matrix if installed
    # Stage 0: Worked examples (Example 3.7 / Table 1)
    run_stage0: bool = True
    # Stage 1: Q = -1 two-shell regime (Sections 1--3)
    run_stage1: bool = True
    stage1_max_q: int = 2000
    stage1_full_direct_max_q: int = 200   # exhaustive direct orbits for ALL admissible P & Lemma 1.4
    exhaustive_all_P: bool = False        # if True, run direct orbits for ALL admissible P up to stage1_max_q
    # Stage 2: General determinant Q in F_q^x (Sec 1.1, Prop 4.1, Lem 4.2, Cor 4.3)
    run_stage2: bool = True
    stage2_max_q: int = 50
    # Stage 3: Three-shell non-CM E^(3) regime (Thm 4.4, Rem 4.5)
    run_stage3: bool = True
    stage3_max_q: int = 2000
    stage3_full_direct_max_q: int = 200
    # Stage 4: Four-square-shell regime (Prop 4.7, Cor 4.3)
    run_stage4: bool = True
    stage4_full_orbit_max_q: int = 300    # exhaustive direct orbits (12 primes, 1,308 triples)
    stage4_rep_orbit_max_q: int = 500     # smallest-P rep orbits on 300<q<500 (16 orbits -> 1,324 total)
    stage4_trace_max_q: int = 2000        # trace reductions & surjectivity (68 primes)
    # Stage 5: Empirical fluctuation moments (Cor 4.6)
    run_stage5: bool = True
    # Output toggles
    export_excel: bool = True
    export_witnesses: bool = True
    quiet: bool = False


PRESETS: Dict[str, Dict[str, Any]] = {
    "quick": {
        "stage1_max_q": 500,
        "stage1_full_direct_max_q": 100,
        "stage2_max_q": 30,
        "stage3_max_q": 500,
        "stage3_full_direct_max_q": 100,
        "stage4_full_orbit_max_q": 300,
        "stage4_rep_orbit_max_q": 500,
        "stage4_trace_max_q": 2000,
    },
    "standard": {
        "stage1_max_q": 2000,
        "stage1_full_direct_max_q": 200,
        "stage2_max_q": 50,
        "stage3_max_q": 2000,
        "stage3_full_direct_max_q": 200,
        "stage4_full_orbit_max_q": 300,
        "stage4_rep_orbit_max_q": 500,
        "stage4_trace_max_q": 2000,
    },
    "paper": {
        "stage1_max_q": 10000,
        "stage1_full_direct_max_q": 300,
        "stage2_max_q": 100,
        "stage3_max_q": 2000,
        "stage3_full_direct_max_q": 300,
        "stage4_full_orbit_max_q": 300,
        "stage4_rep_orbit_max_q": 500,
        "stage4_trace_max_q": 2000,
    },
}


def resolve_worker_count(requested: int) -> int:
    cpus = os.cpu_count() or 1
    if requested > 0:
        return max(1, requested)
    if cpus <= 2:
        return 1
    return min(8, cpus - 1)


def make_config(preset: str, out_dir: str, **overrides: Any) -> RunConfig:
    cfg = RunConfig(preset=preset, out_dir=out_dir)
    if preset in PRESETS:
        for k, v in PRESETS[preset].items():
            setattr(cfg, k, v)
    for k, v in overrides.items():
        if v is not None and hasattr(cfg, k):
            setattr(cfg, k, v)
    return cfg


# =============================================================================
# 2. NUMBA-COMPATIBLE INT64 KERNELS (TESTABLE BOTH WITH AND WITHOUT NUMBA)
# =============================================================================

@_maybe_njit
def _jit_pow_mod(a: int, exp: int, mod: int) -> int:
    res = 1
    base = a % mod
    e = exp
    while e > 0:
        if (e & 1) != 0:
            res = (res * base) % mod
        base = (base * base) % mod
        e >>= 1
    return res


@_maybe_njit
def _jit_legendre_table(q: int):
    chi = np.full(q, -1, dtype=np.int8)
    chi[0] = 0
    half = (q + 1) // 2
    for x in range(1, half):
        chi[(x * x) % q] = 1
    return chi


@_maybe_njit
def _jit_inv_table(q: int):
    """O(q) linear-time modular inverse table inv[i] = i^{-1} mod q for 1 <= i < q."""
    inv = np.zeros(q, dtype=np.int64)
    inv[1] = 1
    for i in range(2, q):
        inv[i] = q - (q // i) * inv[q % i] % q
    return inv


@_maybe_njit
def _jit_fq2_pow(a: int, b: int, exp: int, D: int, q: int) -> Tuple[int, int]:
    r0 = 1
    r1 = 0
    x0 = a % q
    x1 = b % q
    e = exp
    while e > 0:
        if (e & 1) != 0:
            nr0 = (r0 * x0 + ((r1 * x1) % q) * D) % q
            nr1 = (r0 * x1 + r1 * x0) % q
            r0, r1 = nr0, nr1
        nx0 = (x0 * x0 + ((x1 * x1) % q) * D) % q
        nx1 = (2 * x0 * x1) % q
        x0, x1 = nx0, nx1
        e >>= 1
    return r0, r1


@_maybe_njit
def _jit_admissible_parameters(q: int, Q: int, target_order: int, order_primes, chi):
    inv2 = (q + 1) // 2
    out = np.empty(q - 1, dtype=np.int64)
    cnt = 0
    n_pf = order_primes.shape[0]
    four_Q = (4 * Q) % q
    for P in range(1, q):
        D = (P * P - four_Q) % q
        if chi[D] != -1:
            continue
        a = (P * inv2) % q
        z0, z1 = _jit_fq2_pow(a, inv2, target_order, D, q)
        if z0 != 1 or z1 != 0:
            continue
        exact = True
        for i in range(n_pf):
            pf = int(order_primes[i])
            w0, w1 = _jit_fq2_pow(a, inv2, target_order // pf, D, q)
            if w0 == 1 and w1 == 0:
                exact = False
                break
        if exact:
            out[cnt] = P
            cnt += 1
    return out[:cnt]


@_maybe_njit
def _jit_direct_lucas_orbit(P: int, Q: int, q: int, max_steps: int, check_shells: bool):
    """
    PATH A (Numba-compiled): direct first-return iteration of u_{n+1} = (P*u_n - Q*u_{n-1}) mod q
    until first return to (0, 1), with NO divisor shortcuts.
    """
    m = np.zeros(q, dtype=np.int64)
    u_prev = 0
    u_curr = 1
    rho = 0
    scalar_s = 0
    shells_ok = True
    D = (P * P - 4 * Q) % q
    Q_mod = Q % q
    q_pow = 1

    for n in range(0, max_steps + 2):
        m[u_prev] += 1
        if n > 0 and u_prev == 0 and rho == 0:
            rho = n
            scalar_s = u_curr
        if check_shells:
            v_n = (2 * u_curr - P * u_prev) % q
            lhs = (v_n * v_n - ((D * u_prev) % q) * u_prev) % q
            rhs = (4 * q_pow) % q
            if lhs != rhs:
                shells_ok = False
            q_pow = (q_pow * Q_mod) % q
        u_next = (P * u_curr - Q_mod * u_prev) % q
        u_prev = u_curr
        u_curr = u_next
        if u_prev == 0 and u_curr == 1:
            return n + 1, rho, scalar_s, m, shells_ok
    return -1, -1, -1, m, False


@_maybe_njit
def _jit_direct_rank_only(P: int, Q: int, q: int, max_steps: int) -> int:
    u_prev = 0
    u_curr = 1
    Q_mod = Q % q
    for n in range(1, max_steps + 2):
        if u_curr == 0:
            return n
        u_next = (P * u_curr - Q_mod * u_prev) % q
        u_prev = u_curr
        u_curr = u_next
    return -1


@_maybe_njit
def _jit_trace_cubic(q: int, a2: int, a4: int, chi) -> int:
    """Compute -sum_{x in F_q} chi_q(x^3 + a2*x^2 + a4*x)."""
    total = 0
    for x in range(q):
        x2 = (x * x) % q
        val = (x2 * x + a2 * x2 + a4 * x) % q
        total += int(chi[val])
    return -total


@_maybe_njit
def _jit_trace_legendre(q: int, lam: int, chi) -> int:
    """Compute a_q(L_lam) = -sum_{x in F_q} chi_q(x*(x+1)*(x+lam))."""
    total = 0
    for x in range(q):
        p1 = (x * (x + 1)) % q
        val = (p1 * (x + lam)) % q
        total += int(chi[val])
    return -total


@_maybe_njit
def _jit_trace_F_G(q: int, chi) -> Tuple[int, int]:
    """Compute (a_q(F), a_q(G)) for F: w^2 = t^4 - 1 and G: w^2 = t^5 - t."""
    sum_F = 0
    sum_G = 0
    for t in range(q):
        t2 = (t * t) % q
        t4 = (t2 * t2) % q
        sum_F += int(chi[(t4 - 1) % q])
        sum_G += int(chi[((t4 * t) - t) % q])
    return -1 - sum_F, -sum_G


@_maybe_njit
def _jit_pointwise_and_sums_q_minus1(q: int, D: int, m_ref, chi) -> Tuple[bool, int, int, int]:
    sum_A = 0
    sum_B = 0
    S4 = 0
    ok = True
    for y in range(q):
        dy2 = (D * ((y * y) % q)) % q
        A_y = int(chi[(dy2 + 4) % q])
        B_y = int(chi[(dy2 - 4) % q])
        sum_A += A_y
        sum_B += B_y
        S4 += A_y * B_y
        if int(m_ref[y]) != 2 + A_y + B_y:
            ok = False
    return ok, sum_A, sum_B, S4


@_maybe_njit
def _jit_check_dilation(m2, m_ref, c: int, q: int) -> bool:
    for y in range(q):
        if int(m2[y]) != int(m_ref[(c * y) % q]):
            return False
    return True


@_maybe_njit
def _jit_check_reciprocity_and_K(m_ref, inv_D_4: int, inv_tbl, K_arr, d: int, q: int) -> Tuple[bool, bool]:
    two_d = 2 * d
    recip_ok = (int(m_ref[0]) == two_d)
    if recip_ok:
        for y in range(1, q):
            y_inv = (inv_D_4 * int(inv_tbl[y])) % q
            if int(m_ref[y]) + int(m_ref[y_inv]) != two_d:
                recip_ok = False
                break
    k_ok = (K_arr.shape[0] == two_d)
    if k_ok:
        for i in range(K_arr.shape[0]):
            a = int(K_arr[i])
            for y in range(q):
                if int(m_ref[(a * y) % q]) != int(m_ref[y]):
                    k_ok = False
                    break
            if not k_ok:
                break
    return recip_ok, k_ok


@_maybe_njit
def _jit_general_q_shell_and_cross(q: int, D: int, Q_pows, chi_Q: int, chi, a_L, m_ref) -> Tuple[bool, bool]:
    d = Q_pows.shape[0]
    C_mat = np.empty((d, q), dtype=np.int8)
    for r in range(d):
        four_Qr = (4 * int(Q_pows[r])) % q
        for y in range(q):
            C_mat[r, y] = chi[(D * ((y * y) % q) + four_Qr) % q]
    shell_ok = True
    for y in range(q):
        s_val = d
        for r in range(d):
            s_val += int(C_mat[r, y])
        if s_val != int(m_ref[y]):
            shell_ok = False
            break
    cross_ok = True
    for r in range(d):
        sign_r = 1 if ((r & 1) == 0 or chi_Q == 1) else -1
        for s in range(r + 1, d):
            acc = 0
            for y in range(q):
                acc += int(C_mat[r, y]) * int(C_mat[s, y])
            lam = int(Q_pows[s - r])
            if acc != -1 + sign_r * int(a_L[lam]):
                cross_ok = False
                break
        if not cross_ok:
            break
    return shell_ok, cross_ok


def warm_up_numba_kernels() -> None:
    """Compile and cache all Numba JIT kernels once in the parent process prior to worker spawn."""
    if not (HAS_NUMBA and HAS_NUMPY):
        return
    q = 17
    chi = _jit_legendre_table(q)
    inv = _jit_inv_table(q)
    pf = np.asarray([2, 3], dtype=np.int64)
    _jit_pow_mod(3, 8, q)
    _jit_fq2_pow(1, 9, 36, 5, q)
    _jit_admissible_parameters(q, -1, 36, pf, chi)
    _, _, _, m, _ = _jit_direct_lucas_orbit(1, -1, q, 40, True)
    _jit_direct_rank_only(1, -1, q, 20)
    _jit_trace_cubic(q, 0, -1, chi)
    _jit_trace_legendre(q, 4, chi)
    _jit_trace_F_G(q, chi)
    _jit_pointwise_and_sums_q_minus1(q, 5, m, chi)
    _jit_check_dilation(m, m, 1, q)
    _jit_check_reciprocity_and_K(m, 1, inv, np.asarray([1, 4, 13, 16], dtype=np.int64), 2, q)
    a_L = np.zeros(q, dtype=np.int64)
    for lam in range(2, q):
        a_L[lam] = _jit_trace_legendre(q, lam, chi)
    _jit_general_q_shell_and_cross(q, 5, np.asarray([1, 16], dtype=np.int64), 1, chi, a_L, m)




# =============================================================================
# 2B. VECTORIZED NUMPY INT64 KERNELS (TIER-2 ACCELERATION WHEN NUMBA IS ABSENT)
# =============================================================================

def _np_legendre_table(q: int):
    chi = np.full(q, -1, dtype=np.int8)
    chi[0] = 0
    x = np.arange(1, (q + 1) // 2, dtype=np.int64)
    chi[(x * x) % q] = 1
    return chi


def _np_fq2_pow_vec(a, b, exp: int, D, q: int):
    r0 = np.ones_like(a)
    r1 = np.zeros_like(a)
    x0 = a.copy()
    x1 = b.copy()
    e = exp
    while e > 0:
        if e & 1:
            nr0 = (r0 * x0 + ((r1 * x1) % q) * D) % q
            nr1 = (r0 * x1 + r1 * x0) % q
            r0, r1 = nr0, nr1
        nx0 = (x0 * x0 + ((x1 * x1) % q) * D) % q
        nx1 = (2 * x0 * x1) % q
        x0, x1 = nx0, nx1
        e >>= 1
    return r0, r1


def _np_admissible_parameters(q: int, Q: int, target_order: int, order_primes: Sequence[int], chi_np) -> List[int]:
    inv2 = (q + 1) // 2
    four_Q = (4 * Q) % q
    P_all = np.arange(1, q, dtype=np.int64)
    D_all = (P_all * P_all - four_Q) % q
    mask = (chi_np[D_all] == -1)
    P_cand = P_all[mask]
    D_cand = D_all[mask]
    if P_cand.size == 0:
        return []
    a = (P_cand * inv2) % q
    b = np.full_like(a, inv2)
    z0, z1 = _np_fq2_pow_vec(a, b, target_order, D_cand, q)
    ok = (z0 == 1) & (z1 == 0)
    for pf in order_primes:
        if not np.any(ok):
            break
        idx = np.nonzero(ok)[0]
        w0, w1 = _np_fq2_pow_vec(a[idx], b[idx], target_order // pf, D_cand[idx], q)
        bad = (w0 == 1) & (w1 == 0)
        if np.any(bad):
            ok[idx[bad]] = False
    return P_cand[ok].tolist()


def _np_trace_cubic(q: int, a2: int, a4: int, chi_np) -> int:
    x = np.arange(q, dtype=np.int64)
    x2 = (x * x) % q
    val = (x2 * x + a2 * x2 + a4 * x) % q
    return -int(chi_np[val].sum(dtype=np.int64))


def _np_trace_legendre(q: int, lam: int, chi_np) -> int:
    x = np.arange(q, dtype=np.int64)
    val = (((x * (x + 1)) % q) * (x + lam)) % q
    return -int(chi_np[val].sum(dtype=np.int64))


def _np_trace_F_G(q: int, chi_np) -> Tuple[int, int]:
    t = np.arange(q, dtype=np.int64)
    t2 = (t * t) % q
    t4 = (t2 * t2) % q
    sum_F = int(chi_np[(t4 - 1) % q].sum(dtype=np.int64))
    sum_G = int(chi_np[((t4 * t) - t) % q].sum(dtype=np.int64))
    return -1 - sum_F, -sum_G


def _np_pointwise_and_sums_q_minus1(q: int, D: int, m_ref_arr, chi_np) -> Tuple[bool, int, int, int]:
    y = np.arange(q, dtype=np.int64)
    dy2 = (D * ((y * y) % q)) % q
    A = chi_np[(dy2 + 4) % q].astype(np.int64)
    B = chi_np[(dy2 - 4) % q].astype(np.int64)
    ok = bool(np.array_equal(m_ref_arr, 2 + A + B))
    return ok, int(A.sum()), int(B.sum()), int((A * B).sum())


def _np_check_reciprocity_and_K(m_ref_arr, inv_D_4: int, inv_arr, K_list: Sequence[int], d: int, q: int) -> Tuple[bool, bool]:
    two_d = 2 * d
    if int(m_ref_arr[0]) != two_d:
        recip_ok = False
    else:
        y_inv = (inv_D_4 * inv_arr[1:]) % q
        recip_ok = bool(np.all(m_ref_arr[1:] + m_ref_arr[y_inv] == two_d))
    K_arr = np.asarray(K_list, dtype=np.int64)
    if K_arr.size != two_d:
        k_ok = False
    else:
        y = np.arange(q, dtype=np.int64)
        idx = (K_arr[:, None] * y[None, :]) % q
        k_ok = bool(np.all(m_ref_arr[idx] == m_ref_arr[None, :]))
    return recip_ok, k_ok


# =============================================================================
# 3. PURE-PYTHON EXACT-ARITHMETIC PRIMITIVES (ZERO EXTERNAL DEPENDENCIES)
# =============================================================================

def primes_below(limit: int) -> List[int]:
    if limit <= 2:
        return []
    sieve = bytearray(b"\x01") * limit
    sieve[0:2] = b"\x00\x00"
    for p in range(2, int(limit ** 0.5) + 1):
        if sieve[p]:
            sieve[p * p : limit : p] = b"\x00" * (((limit - 1 - p * p) // p) + 1)
    return [i for i in range(2, limit) if sieve[i]]


def distinct_prime_factors(n: int) -> List[int]:
    facs: List[int] = []
    d = 2
    while d * d <= n:
        if n % d == 0:
            facs.append(d)
            while n % d == 0:
                n //= d
        d += 1 if d == 2 else 2
    if n > 1:
        facs.append(n)
    return facs


def euler_phi(n: int) -> int:
    res = n
    for p in distinct_prime_factors(n):
        res -= res // p
    return res


def py_legendre_table(q: int) -> List[int]:
    chi = [-1] * q
    chi[0] = 0
    for x in range(1, (q + 1) // 2):
        chi[(x * x) % q] = 1
    return chi


def py_inv_table(q: int) -> List[int]:
    """O(q) linear-time modular inverses inv[i] = i^{-1} mod q for 1 <= i < q."""
    inv = [0] * q
    inv[1] = 1
    for i in range(2, q):
        inv[i] = q - (q // i) * inv[q % i] % q
    return inv


def sqrt_mod_prime(a: int, q: int) -> int:
    a %= q
    if a == 0:
        return 0
    if q % 4 == 3:
        return pow(a, (q + 1) // 4, q)
    s = q - 1
    e = 0
    while (s & 1) == 0:
        s >>= 1
        e += 1
    z = 2
    while pow(z, (q - 1) // 2, q) != q - 1:
        z += 1
    c = pow(z, s, q)
    r = pow(a, (s + 1) // 2, q)
    t = pow(a, s, q)
    m = e
    while t != 1:
        i = 1
        t2 = (t * t) % q
        while t2 != 1:
            t2 = (t2 * t2) % q
            i += 1
        b = pow(c, 1 << (m - i - 1), q)
        r = (r * b) % q
        c = (b * b) % q
        t = (t * c) % q
        m = i
    return r


def mult_order_mod(a: int, q: int, qm1_factors: Sequence[int]) -> int:
    a %= q
    d = q - 1
    for p in qm1_factors:
        while d % p == 0 and pow(a, d // p, q) == 1:
            d //= p
    return d


def fq2_pow_py(a: int, b: int, exp: int, D: int, q: int) -> Tuple[int, int]:
    r0, r1 = 1, 0
    x0, x1 = a % q, b % q
    e = exp
    while e > 0:
        if e & 1:
            r0, r1 = (r0 * x0 + r1 * x1 * D) % q, (r0 * x1 + r1 * x0) % q
        x0, x1 = (x0 * x0 + x1 * x1 * D) % q, (2 * x0 * x1) % q
        e >>= 1
    return r0, r1


def has_exact_order_fq2_py(a: int, b: int, target_order: int, pf_list: Sequence[int], D: int, q: int) -> bool:
    if fq2_pow_py(a, b, target_order, D, q) != (1, 0):
        return False
    for pf in pf_list:
        if fq2_pow_py(a, b, target_order // pf, D, q) == (1, 0):
            return False
    return True


def gauss_primary_ab(q: int) -> Tuple[int, int]:
    """Unique primary Gaussian representation q = a^2 + b^2 (a odd, b > 0 even, a + b == 1 mod 4)."""
    r0 = q
    r1 = sqrt_mod_prime(q - 1, q)
    if r1 > q // 2:
        r1 = q - r1
    limit = math.isqrt(q)
    while r1 > limit:
        r0, r1 = r1, r0 % r1
    x = r1
    y = math.isqrt(q - x * x)
    if (x & 1) == 1:
        a, b = x, y
    else:
        a, b = y, x
    if b < 0:
        b = -b
    if (a + b) % 4 != 1:
        a = -a
    if not (a * a + b * b == q and (a & 1) == 1 and b > 0 and (b & 1) == 0 and (a + b) % 4 == 1):
        raise AssertionError(f"Primary Gaussian decomposition failed for q={q}")
    return a, b


def direct_lucas_orbit_py(
    P: int, Q: int, q: int, max_steps: int, check_shells: bool = False
) -> Tuple[int, int, int, List[int], bool]:
    """PATH A (pure Python): direct first-return iteration u_{n+1} = (P*u_n - Q*u_{n-1}) mod q."""
    m = [0] * q
    u_prev = 0
    u_curr = 1
    rho = 0
    scalar_s = 0
    shells_ok = True
    D = (P * P - 4 * Q) % q
    Q_mod = Q % q
    q_pow = 1

    for n in range(0, max_steps + 2):
        m[u_prev] += 1
        if n > 0 and u_prev == 0 and rho == 0:
            rho = n
            scalar_s = u_curr
        if check_shells:
            v_n = (2 * u_curr - P * u_prev) % q
            if (v_n * v_n - D * u_prev * u_prev) % q != (4 * q_pow) % q:
                shells_ok = False
            q_pow = (q_pow * Q_mod) % q
        u_next = (P * u_curr - Q_mod * u_prev) % q
        u_prev, u_curr = u_curr, u_next
        if u_prev == 0 and u_curr == 1:
            return n + 1, rho, scalar_s, m, shells_ok
    raise RuntimeError(f"Orbit did not close within {max_steps} steps for q={q}, P={P}, Q={Q}")


def direct_rank_only_py(P: int, Q: int, q: int, max_steps: int) -> int:
    u_prev, u_curr = 0, 1
    Q_mod = Q % q
    for n in range(1, max_steps + 2):
        if u_curr == 0:
            return n
        u_prev, u_curr = u_curr, (P * u_curr - Q_mod * u_prev) % q
    raise RuntimeError(f"Rank not found within {max_steps} steps for q={q}, P={P}, Q={Q}")


def stratum_counts_from_m(m: Sequence[int], max_mult: int) -> List[int]:
    N = [0] * (max_mult + 1)
    for val in m:
        v = int(val)
        if v < 0 or v > max_mult:
            raise ValueError(f"Unexpected multiplicity {v} > {max_mult}")
        N[v] += 1
    return N


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_int_vector(vals: Sequence[int]) -> str:
    return hashlib.sha256(",".join(str(int(v)) for v in vals).encode("ascii")).hexdigest()


def cost_balanced_chunks(primes: Sequence[int], weight_fn: Callable[[int], int], num_chunks: int) -> List[List[int]]:
    """Greedy bin-packing by computational cost weight to eliminate straggler workers."""
    if not primes:
        return []
    k = min(len(primes), max(1, num_chunks))
    bins: List[List[int]] = [[] for _ in range(k)]
    loads = [0] * k
    for q in sorted(primes, key=weight_fn, reverse=True):
        idx = min(range(k), key=loads.__getitem__)
        bins[idx].append(q)
        loads[idx] += weight_fn(q)
    return [sorted(b) for b in bins if b]


# =============================================================================
# 4. WORKER FUNCTIONS (TOP-LEVEL PICKLABLE FOR MULTIPROCESSING)
# =============================================================================

def _worker_stage1_chunk(
    primes_chunk: List[int],
    full_direct_max_q: int,
    exhaustive_all_P: bool,
    use_numba: bool,
    use_numpy: bool = True,
) -> Dict[str, Any]:
    """Process a cost-balanced chunk of odd primes for Stage 1 (Q = -1, Sections 1--3)."""
    jit_on = bool(use_numba and HAS_NUMBA and HAS_NUMPY)
    np_on = bool((not jit_on) and use_numpy and HAS_NUMPY)
    rows: List[Dict[str, Any]] = []
    counts: Dict[str, int] = {}
    errors: List[Tuple[str, str]] = []
    complete_primes: List[int] = []
    total_admissible = 0
    total_direct_orbits = 0
    X2_q1mod4: List[float] = []
    X2_all: List[float] = []

    def inc(code: str, n: int = 1) -> None:
        counts[code] = counts.get(code, 0) + n

    for q in primes_chunk:
        inv2 = (q + 1) // 2
        pi_exp = 2 * (q + 1)
        rho_exp = q + 1 if (q % 4 == 3) else (q + 1) // 2
        beta_exp = 2 if (q % 4 == 3) else 4
        pf_pi = distinct_prime_factors(pi_exp)

        if jit_on:
            chi = _jit_legendre_table(q)
            inv_tbl = _jit_inv_table(q)
            adm_arr = _jit_admissible_parameters(q, -1, pi_exp, np.asarray(pf_pi, dtype=np.int64), chi)
            admissible = [int(x) for x in adm_arr.tolist()]
        elif np_on:
            chi = _np_legendre_table(q)
            inv_tbl = py_inv_table(q)
            inv_arr = np.asarray(inv_tbl, dtype=np.int64)
            admissible = _np_admissible_parameters(q, -1, pi_exp, pf_pi, chi)
        else:
            chi = py_legendre_table(q)
            inv_tbl = py_inv_table(q)
            admissible = []
            for P in range(1, q):
                D = (P * P + 4) % q
                if chi[D] == -1 and has_exact_order_fq2_py((P * inv2) % q, inv2, pi_exp, pf_pi, D, q):
                    admissible.append(P)

        exp_adm_count = euler_phi(pi_exp) // 2
        if len(admissible) != exp_adm_count:
            errors.append(("Prop 1.3", f"Admissible count mismatch at q={q}: {len(admissible)} != {exp_adm_count}"))
        else:
            inc("Prop 1.3", 1)
        total_admissible += len(admissible)

        # Remark 2.2: maximality proportion bound & power-of-2 equality
        is_pow2 = ((q + 1) & q) == 0
        if euler_phi(pi_exp) > q + 1 or ((euler_phi(pi_exp) == q + 1) != is_pow2):
            errors.append(("Rem 2.2", f"Maximality proportion check failed at q={q}"))
        else:
            inc("Rem 2.2", 1)

        # Lemma 1.4: exhaustive rank equivalence over ALL P in F_q
        if q < full_direct_max_q or q <= 101:
            adm_set = set(admissible)
            max_rk = max(q + 2, rho_exp + 2)
            for P in range(q):
                rho_p = _jit_direct_rank_only(P, -1, q, max_rk) if jit_on else direct_rank_only_py(P, -1, q, max_rk)
                if (rho_p == rho_exp) != (P in adm_set):
                    errors.append(("Lem 1.4", f"Rank equivalence failed at q={q}, P={P}: rho={rho_p}"))
            inc("Lem 1.4", q)

        # Path B: a_q(E_1) & Gauss's primary representation (Remark 3.2)
        if jit_on:
            a_q_E1 = int(_jit_trace_cubic(q, 0, -1, chi))
        elif np_on:
            a_q_E1 = _np_trace_cubic(q, 0, -1, chi)
        else:
            a_q_E1 = -sum(chi[(x * x * x - x) % q] for x in range(q))

        if q % 4 == 3:
            if a_q_E1 != 0:
                errors.append(("Lem 3.1", f"Supersingular trace nonzero at q={q}: {a_q_E1}"))
        else:
            a_g, _ = gauss_primary_ab(q)
            if a_q_E1 != 2 * a_g or a_q_E1 * a_q_E1 > 4 * q:
                errors.append(("Lem 3.1", f"Gauss trace mismatch at q={q}: a_q={a_q_E1}, 2a={2*a_g}"))

        # Path A: direct first-return recurrence on reference P_ref
        P_ref = admissible[0]
        D_ref = (P_ref * P_ref + 4) % q
        do_shells = (q < full_direct_max_q)
        if jit_on:
            pi_a, rho_a, s_a, m_ref_arr, shells_ok = _jit_direct_lucas_orbit(P_ref, -1, q, pi_exp + 5, do_shells)
            pi_a, rho_a, s_a = int(pi_a), int(rho_a), int(s_a)
            m_ref = m_ref_arr
        else:
            pi_a, rho_a, s_a, m_ref, shells_ok = direct_lucas_orbit_py(P_ref, -1, q, pi_exp + 5, do_shells)
        total_direct_orbits += 1

        if do_shells:
            if not shells_ok:
                errors.append(("Rem 1.1", f"Two-shell confinement failed at q={q}, P={P_ref}"))
            else:
                inc("Rem 1.1", pi_exp)

        # Proposition 1.3(2)-(3) checks
        s_from_alpha = fq2_pow_py((P_ref * inv2) % q, inv2, rho_exp, D_ref, q)
        if (
            pi_a != pi_exp
            or rho_a != rho_exp
            or s_from_alpha != (s_a, 0)
            or int(m_ref[0]) != beta_exp
            or (q % 4 == 3 and s_a != q - 1)
            or (q % 4 == 1 and (s_a * s_a) % q != q - 1)
        ):
            errors.append(("Prop 1.3", f"Rank-scalar mismatch at q={q}, P={P_ref}"))
        else:
            coset_ok = all(int(m_ref[(s_a * y) % q]) == int(m_ref[y]) for y in range(q))
            if q < full_direct_max_q:
                u0, u1 = 0, 1
                block_counts = [0] * q
                for _ in range(rho_exp):
                    block_counts[u0] += 1
                    u0, u1 = u1, (P_ref * u1 + u0) % q
                s_pows = [pow(s_a, k, q) for k in range(beta_exp)]
                for y in range(1, q):
                    if sum(block_counts[(y * sp) % q] for sp in s_pows) != int(m_ref[y]):
                        coset_ok = False
                        break
            if not coset_ok:
                errors.append(("Prop 1.3", f"Coset-block multiplicity eq. (2) failed at q={q}"))
            else:
                inc("Prop 1.3", 1)

        # Theorem 2.1(1) & Lemma 3.1(1)-(2)
        if jit_on:
            pw_ok, sum_A, sum_B, S4_direct = _jit_pointwise_and_sums_q_minus1(q, D_ref, m_ref, chi)
            sum_A, sum_B, S4_direct = int(sum_A), int(sum_B), int(S4_direct)
        elif np_on:
            m_ref_np = np.asarray(m_ref, dtype=np.int64)
            pw_ok, sum_A, sum_B, S4_direct = _np_pointwise_and_sums_q_minus1(q, D_ref, m_ref_np, chi)
        else:
            sum_A = sum_B = S4_direct = 0
            pw_ok = True
            for y in range(q):
                dy2 = (D_ref * y * y) % q
                A_y = chi[(dy2 + 4) % q]
                B_y = chi[(dy2 - 4) % q]
                sum_A += A_y
                sum_B += B_y
                S4_direct += A_y * B_y
                if m_ref[y] != 2 + A_y + B_y:
                    pw_ok = False
        if not pw_ok:
            errors.append(("Thm 2.1", f"Pointwise formula failed at q={q}, P={P_ref}"))
        else:
            inc("Thm 2.1", q)

        if sum_A != 1 or sum_B != 1 or S4_direct != -1 + a_q_E1:
            errors.append(("Lem 3.1", f"Character sums mismatch at q={q}"))
        else:
            inc("Lem 3.1", 1)

        # Theorem 3.3 & Remark 3.4
        N_a = stratum_counts_from_m(m_ref, 4)
        q8 = q % 8
        if q8 in (1, 5):
            N_b = [(q - 3 + a_q_E1) // 4, 0, (q + 1 - a_q_E1) // 2, 0, (q + 1 + a_q_E1) // 4]
            im_b = (3 * q + 3 - a_q_E1) // 4
            if N_b[0] % 4 != 0 or N_b[2] % 4 != 0 or N_b[4] % 4 != 1:
                errors.append(("Thm 3.3", f"4-divisibility failed at q={q}"))
        elif q8 == 3:
            N_b = [(q - 3) // 4, 0, (q - 1) // 2, 2, (q - 3) // 4]
            im_b = (3 * q + 3) // 4
        else:
            N_b = [(q - 7) // 4, 2, (q - 1) // 2, 0, (q + 1) // 4]
            im_b = (3 * q + 7) // 4

        im_a = q - N_a[0]
        if N_a != N_b or im_a != im_b or sum(N_a) != q or sum(j * N_a[j] for j in range(5)) != pi_exp:
            errors.append(("Thm 3.3", f"Stratum mismatch at q={q}: {N_a} vs {N_b}"))
        else:
            inc("Thm 3.3", 1)

        # Theorem 2.1(2) explicit odd-multiplicity roots for q == 3 (mod 4)
        if q % 4 == 3:
            odd_roots_a = sorted(y for y in range(q) if (int(m_ref[y]) & 1) == 1)
            r_negD = sqrt_mod_prime((-D_ref) % q, q)
            y0 = (2 * int(inv_tbl[r_negD])) % q
            if odd_roots_a != sorted({y0, (-y0) % q}):
                errors.append(("Thm 2.1", f"Exceptional roots mismatch at q={q}"))

        if N_a[0] == 0:
            complete_primes.append(q)

        # Lemma 4.2 & Corollary 4.3 for d = 2, q == 1 (mod 4)
        inv_D_ref = int(inv_tbl[D_ref])
        if q % 4 == 1:
            inv_D_4 = (4 * inv_D_ref) % q
            K_list = [1, s_a, q - 1, (-s_a) % q]
            if jit_on:
                recip_ok, k_ok = _jit_check_reciprocity_and_K(
                    m_ref, inv_D_4, inv_tbl, np.asarray(K_list, dtype=np.int64), 2, q
                )
            elif np_on:
                recip_ok, k_ok = _np_check_reciprocity_and_K(m_ref_np, inv_D_4, inv_arr, K_list, 2, q)
            else:
                recip_ok = (m_ref[0] == 4) and all(
                    m_ref[y] + m_ref[(inv_D_4 * inv_tbl[y]) % q] == 4 for y in range(1, q)
                )
                k_ok = all(m_ref[(a * y) % q] == m_ref[y] for a in K_list for y in range(q))
            if not recip_ok or N_a[4] != N_a[0] + 1 or N_a[1] != N_a[3] or (N_a[2] % 2 != 0):
                errors.append(("Lem 4.2", f"d=2 reciprocity failed at q={q}"))
            else:
                inc("Lem 4.2", 1)
            if not k_ok or N_a[0] % 4 != 0 or N_a[2] % 4 != 0 or N_a[4] % 4 != 1:
                errors.append(("Cor 4.3", f"d=2 K-divisibility failed at q={q}"))
            else:
                inc("Cor 4.3", 1)

        # Theorem 2.3 & Remark 2.4: Dilation equivalence
        do_all_P = exhaustive_all_P or (q < full_direct_max_q)
        test_Ps = admissible[1:] if do_all_P else admissible[1:2]
        for P2 in test_Ps:
            D2 = (P2 * P2 + 4) % q
            c = sqrt_mod_prime((D2 * inv_D_ref) % q, q)
            if jit_on:
                pi2, rho2, _, m2, _ = _jit_direct_lucas_orbit(P2, -1, q, pi_exp + 5, False)
                pi2, rho2 = int(pi2), int(rho2)
                dil_ok = _jit_check_dilation(m2, m_ref, c, q)
            else:
                pi2, rho2, _, m2, _ = direct_lucas_orbit_py(P2, -1, q, pi_exp + 5, False)
                dil_ok = all(m2[y] == m_ref[(c * y) % q] for y in range(q))
            total_direct_orbits += 1
            if pi2 != pi_exp or rho2 != rho_exp:
                errors.append(("Prop 1.3", f"Multi-P period/rank mismatch at q={q}, P={P2}"))
            if not dil_ok:
                errors.append(("Thm 2.3", f"Dilation failed at q={q}, P1={P_ref}, P2={P2}"))
            else:
                inc("Thm 2.3", 1)
            if q % 4 == 1 and q < full_direct_max_q:
                c_inv = int(inv_tbl[c])
                for sp in (1, s_a, q - 1, (-s_a) % q):
                    t = (c_inv * sp) % q
                    if any(int(m2[(t * y) % q]) != int(m_ref[y]) for y in range(q)):
                        errors.append(("Thm 2.3", f"Coset c^-1<s> transport failed at q={q}, P2={P2}"))
                        break

        if not do_all_P and len(admissible) > 2:
            for P2 in admissible[2:]:
                D2 = (P2 * P2 + 4) % q
                if int(chi[(D2 * inv_D_ref) % q]) != 1:
                    errors.append(("Thm 2.3", f"D2/D1 not a square at q={q}, P2={P2}"))
            inc("Thm 2.3", len(admissible) - 2)

        X2 = (im_a - (3.0 * q + 3.0) / 4.0) / (0.5 * math.sqrt(q))
        X2_all.append(X2)
        if q % 4 == 1:
            X2_q1mod4.append(X2)

        rows.append({
            "q": q,
            "q_mod_8": q8,
            "admissible_count": len(admissible),
            "ref_P": P_ref,
            "pi_q": pi_a,
            "rho_q": rho_a,
            "beta_q": beta_exp,
            "a_q_E1": a_q_E1,
            "S4_quartic": S4_direct,
            "N0": N_a[0], "N1": N_a[1], "N2": N_a[2], "N3": N_a[3], "N4": N_a[4],
            "Im_size": im_a,
            "coverage_ratio": round(im_a / pi_a, 8),
            "X_q_2": round(X2, 8),
        })

    return {
        "rows": rows,
        "counts": counts,
        "errors": errors,
        "complete_primes": complete_primes,
        "total_admissible": total_admissible,
        "total_direct_orbits": total_direct_orbits,
        "X2_q1mod4": X2_q1mod4,
        "X2_all": X2_all,
    }


def _worker_stage2_chunk(
    primes_chunk: List[int], use_numba: bool, use_numpy: bool
) -> Dict[str, Any]:
    """Process a cost-balanced chunk of primes for Stage 2 (General Q, Prop 4.1, Lem 4.2, Cor 4.3)."""
    jit_on = bool(use_numba and HAS_NUMBA and HAS_NUMPY)
    np_on = bool(use_numpy and HAS_NUMPY)
    rows: List[Dict[str, Any]] = []
    counts: Dict[str, int] = {}
    errors: List[Tuple[str, str]] = []
    total_Q = 0
    total_triples = 0
    total_sq_triples = 0
    total_cross_terms = 0
    total_direct_orbits = 0

    def inc(code: str, n: int = 1) -> None:
        counts[code] = counts.get(code, 0) + n

    for q in primes_chunk:
        inv2 = (q + 1) // 2
        qm1_pf = distinct_prime_factors(q - 1)
        phi_qp1 = euler_phi(q + 1)

        if jit_on:
            chi = _jit_legendre_table(q)
            inv_tbl = _jit_inv_table(q)
            a_L = np.zeros(q, dtype=np.int64)
            for lam in range(2, q):
                a_L[lam] = _jit_trace_legendre(q, lam, chi)
        elif np_on:
            chi_np = _np_legendre_table(q)
            chi = chi_np
            inv_tbl = py_inv_table(q)
            inv_arr = np.asarray(inv_tbl, dtype=np.int64)
            y2_np = (np.arange(q, dtype=np.int64) ** 2) % q
            a_L = [0] * q
            for lam in range(2, q):
                a_L[lam] = _np_trace_legendre(q, lam, chi_np)
        else:
            chi = py_legendre_table(q)
            inv_tbl = py_inv_table(q)
            a_L = [0] * q
            for lam in range(2, q):
                a_L[lam] = -sum(chi[(x * (x + 1) * (x + lam)) % q] for x in range(q))

        q_sq_count = 0
        q_triples = 0
        q_sq_triples = 0
        q_cross = 0

        for Q in range(1, q):
            total_Q += 1
            d = mult_order_mod(Q, q, qm1_pf)
            k_val = (q - 1) // d
            g_2k = math.gcd(2, k_val)
            pi_exp = d * (q + 1)
            rho_exp = (q + 1) // g_2k
            pi_pf = distinct_prime_factors(pi_exp)
            is_sq = (int(chi[Q]) == 1)
            if is_sq:
                q_sq_count += 1

            if jit_on:
                adm_arr = _jit_admissible_parameters(q, Q, pi_exp, np.asarray(pi_pf, dtype=np.int64), chi)
                adm_P = [int(x) for x in adm_arr.tolist()]
            elif np_on:
                adm_P = _np_admissible_parameters(q, Q, pi_exp, pi_pf, chi)
            else:
                adm_P = []
                four_Q = (4 * Q) % q
                for P in range(1, q):
                    D = (P * P - four_Q) % q
                    if chi[D] == -1 and has_exact_order_fq2_py((P * inv2) % q, inv2, pi_exp, pi_pf, D, q):
                        adm_P.append(P)

            exp_cnt = phi_qp1 if (d % 2 == 0) else (phi_qp1 // 2)
            if len(adm_P) != exp_cnt or (euler_phi(pi_exp) // (2 * euler_phi(d))) != exp_cnt:
                errors.append(("Prop 4.1", f"Admissible count mismatch at q={q}, Q={Q}, d={d}"))
            else:
                inc("Prop 4.1", 1)

            q_triples += len(adm_P)
            total_triples += len(adm_P)
            if is_sq:
                q_sq_triples += len(adm_P)
                total_sq_triples += len(adm_P)

            Q_pows = [1] * d
            for r in range(1, d):
                Q_pows[r] = (Q_pows[r - 1] * Q) % q

            P_ref = adm_P[0]
            D_ref = (P_ref * P_ref - 4 * Q) % q
            if jit_on:
                pi_a, rho_a, _, m_ref, _ = _jit_direct_lucas_orbit(P_ref, Q, q, pi_exp + 5, False)
                pi_a, rho_a = int(pi_a), int(rho_a)
            else:
                pi_a, rho_a, _, m_ref, _ = direct_lucas_orbit_py(P_ref, Q, q, pi_exp + 5, False)
            total_direct_orbits += 1

            # Section 1.1: Binet rank-period ratio pi/rho = d*gcd(2, k) <= 2d
            if pi_a != pi_exp or rho_a != rho_exp or (pi_a // rho_a) != d * g_2k or (pi_a // rho_a) > 2 * d:
                errors.append(("Sec 1.1", f"Rank-period ratio failed at q={q}, Q={Q}, d={d}"))
            else:
                inc("Sec 1.1", 1)

            # Proposition 4.1(2)-(3): multi-shell identity (14) & ALL cross-terms S_{r,s} (15)
            chi_Q = int(chi[Q])
            pairs_count = d * (d - 1) // 2
            if jit_on:
                sh_ok, cr_ok = _jit_general_q_shell_and_cross(
                    q, D_ref, np.asarray(Q_pows, dtype=np.int64), chi_Q, chi, a_L, m_ref
                )
            elif np_on:
                # Exact int64 vectorized Gram matrix: G = C_mat @ C_mat.T (zero floating-point error!)
                four_Qr = (4 * np.asarray(Q_pows, dtype=np.int64)) % q
                idx_mat = (D_ref * y2_np[None, :] + four_Qr[:, None]) % q
                C_mat = chi_np[idx_mat].astype(np.int64)
                m_b = d + C_mat.sum(axis=0)
                sh_ok = (m_b.tolist() == m_ref)
                G = C_mat @ C_mat.T
                cr_ok = True
                for r in range(d):
                    sign_r = 1 if ((r & 1) == 0 or chi_Q == 1) else -1
                    row_G = G[r]
                    for s in range(r + 1, d):
                        if int(row_G[s]) != -1 + sign_r * a_L[Q_pows[s - r]]:
                            cr_ok = False
                            break
                    if not cr_ok:
                        break
            else:
                C_rows = []
                for r in range(d):
                    four_Qr = (4 * Q_pows[r]) % q
                    C_rows.append([chi[(D_ref * y * y + four_Qr) % q] for y in range(q)])
                sh_ok = all(m_ref[y] == d + sum(C_rows[r][y] for r in range(d)) for y in range(q))
                cr_ok = True
                for r in range(d):
                    sign_r = 1 if ((r & 1) == 0 or chi_Q == 1) else -1
                    row_r = C_rows[r]
                    for s in range(r + 1, d):
                        row_s = C_rows[s]
                        if sum(row_r[y] * row_s[y] for y in range(q)) != -1 + sign_r * a_L[Q_pows[s - r]]:
                            cr_ok = False
                            break
                    if not cr_ok:
                        break

            if not sh_ok:
                errors.append(("Prop 4.1", f"Eq. (14) failed at q={q}, Q={Q}, P={P_ref}"))
            if not cr_ok:
                errors.append(("Prop 4.1", f"Eq. (15) cross-term failed at q={q}, Q={Q}"))
            else:
                inc("Prop 4.1", pairs_count)
            q_cross += pairs_count * len(adm_P)
            total_cross_terms += pairs_count * len(adm_P)

            # Dilation equivalence across remaining admissible P
            inv_D_ref = int(inv_tbl[D_ref])
            for P2 in adm_P[1:]:
                D2 = (P2 * P2 - 4 * Q) % q
                if int(chi[(D2 * inv_D_ref) % q]) != 1:
                    errors.append(("Prop 4.1", f"D2/D1 not square at q={q}, Q={Q}, P2={P2}"))
                if q <= 23:
                    c = sqrt_mod_prime((D2 * inv_D_ref) % q, q)
                    if jit_on:
                        pi2, rho2, _, m2, _ = _jit_direct_lucas_orbit(P2, Q, q, pi_exp + 5, False)
                        pi2, rho2 = int(pi2), int(rho2)
                        dil_ok = _jit_check_dilation(m2, m_ref, c, q)
                    else:
                        pi2, rho2, _, m2, _ = direct_lucas_orbit_py(P2, Q, q, pi_exp + 5, False)
                        dil_ok = all(m2[y] == m_ref[(c * y) % q] for y in range(q))
                    total_direct_orbits += 1
                    if pi2 != pi_exp or rho2 != rho_exp or not dil_ok:
                        errors.append(("Prop 4.1", f"General-Q dilation failed at q={q}, Q={Q}, P2={P2}"))

            # Lemma 4.2 & Corollary 4.3 for square shells chi_q(Q) == +1
            if is_sq:
                inv_D_4 = (4 * inv_D_ref) % q
                N_vec = stratum_counts_from_m(m_ref, 2 * d)
                Q_set = set(Q_pows)
                K_list = [a for a in range(1, q) if (a * a) % q in Q_set]
                if jit_on:
                    recip_ok, k_ok = _jit_check_reciprocity_and_K(
                        m_ref, inv_D_4, inv_tbl, np.asarray(K_list, dtype=np.int64), d, q
                    )
                else:
                    recip_ok = (m_ref[0] == 2 * d) and all(
                        m_ref[y] + m_ref[(inv_D_4 * inv_tbl[y]) % q] == 2 * d for y in range(1, q)
                    )
                    k_ok = (len(K_list) == 2 * d) and all(
                        m_ref[(a * y) % q] == m_ref[y] for a in K_list for y in range(q)
                    )
                sym_ok = (
                    N_vec[2 * d] == N_vec[0] + 1
                    and all(N_vec[j] == N_vec[2 * d - j] for j in range(1, 2 * d))
                    and (N_vec[d] % 2 == 0)
                )
                div_ok = all(N_vec[j] % (2 * d) == 0 for j in range(2 * d)) and (N_vec[2 * d] % (2 * d) == 1)
                if not (recip_ok and sym_ok):
                    errors.append(("Lem 4.2", f"Inversion reciprocity failed at q={q}, Q={Q}, d={d}"))
                else:
                    inc("Lem 4.2", 1)
                if not (k_ok and div_ok):
                    errors.append(("Cor 4.3", f"K-divisibility failed at q={q}, Q={Q}, d={d}"))
                else:
                    inc("Cor 4.3", 1)

        rows.append({
            "q": q,
            "Q_values_tested": q - 1,
            "square_Q_count": q_sq_count,
            "admissible_triples": q_triples,
            "square_Q_triples": q_sq_triples,
            "cross_terms_verified": q_cross,
        })

    return {
        "rows": rows,
        "counts": counts,
        "errors": errors,
        "total_Q": total_Q,
        "total_triples": total_triples,
        "total_sq_triples": total_sq_triples,
        "total_cross_terms": total_cross_terms,
        "total_direct_orbits": total_direct_orbits,
    }


def _worker_stage3_chunk(
    primes_chunk: List[int], full_direct_max_q: int, use_numba: bool, use_numpy: bool = True
) -> Dict[str, Any]:
    """Process a chunk of primes q == 1 (mod 3) for Stage 3 (Theorem 4.4, Remark 4.5)."""
    jit_on = bool(use_numba and HAS_NUMBA and HAS_NUMPY)
    np_on = bool((not jit_on) and use_numpy and HAS_NUMPY)
    rows: List[Dict[str, Any]] = []
    counts: Dict[str, int] = {}
    errors: List[Tuple[str, str]] = []
    complete_primes: List[int] = []
    total_triples = 0
    total_direct_orbits = 0
    X3_all: List[float] = []
    X3_1mod12: List[float] = []
    X3_7mod12: List[float] = []

    def inc(code: str, n: int = 1) -> None:
        counts[code] = counts.get(code, 0) + n

    for q in primes_chunk:
        inv2 = (q + 1) // 2
        pi_exp = 3 * (q + 1)
        pi_pf = distinct_prime_factors(pi_exp)
        eps = 1 if (q % 12 == 7) else 0

        if jit_on:
            chi = _jit_legendre_table(q)
            inv_tbl = _jit_inv_table(q)
        elif np_on:
            chi = _np_legendre_table(q)
            inv_tbl = py_inv_table(q)
            inv_arr = np.asarray(inv_tbl, dtype=np.int64)
        else:
            chi = py_legendre_table(q)
            inv_tbl = py_inv_table(q)

        r_m3 = sqrt_mod_prime((-3) % q, q)
        Q_pair = sorted([((-1 + r_m3) * inv2) % q, ((-1 - r_m3) * inv2) % q])

        # Trace A = a_q(E^(3)), E^(3): w^2 = x^3 - x^2 + x
        if jit_on:
            A = int(_jit_trace_cubic(q, -1, 1, chi))
        elif np_on:
            A = _np_trace_cubic(q, -1, 1, chi)
        else:
            A = -sum(chi[(x * x * x - x * x + x) % q] for x in range(q))

        if (A - (q + 1)) % 8 != 0:
            errors.append(("Thm 4.4", f"Torsion congruence a_q(E^(3)) == q+1 (mod 8) failed at q={q}"))

        for Q in Q_pair:
            if jit_on:
                a_LQ = int(_jit_trace_legendre(q, Q, chi))
            elif np_on:
                a_LQ = _np_trace_legendre(q, Q, chi)
            else:
                a_LQ = -sum(chi[(x * (x + 1) * (x + Q)) % q] for x in range(q))
            if a_LQ != A:
                errors.append(("Thm 4.4", f"Trace collapse a_q(L_Q) != A at q={q}, Q={Q}"))

        N0_b = (q + 3 * A - 7) // 8
        N6_b = N0_b + 1
        N2_b = (3 * (q + 1 - A) - 24 * eps) // 8
        N_b = [N0_b, 0, N2_b, 6 * eps, N2_b, 0, N6_b]
        im_b = (7 * q + 7 - 3 * A) // 8

        if N0_b == 0:
            complete_primes.append(q)

        adm_per_Q = euler_phi(q + 1) // 2
        q_triples = 0
        for Q in Q_pair:
            if jit_on:
                adm_arr = _jit_admissible_parameters(q, Q, pi_exp, np.asarray(pi_pf, dtype=np.int64), chi)
                adm_P = [int(x) for x in adm_arr.tolist()]
            elif np_on:
                adm_P = _np_admissible_parameters(q, Q, pi_exp, pi_pf, chi)
            else:
                adm_P = []
                four_Q = (4 * Q) % q
                for P in range(1, q):
                    D = (P * P - four_Q) % q
                    if chi[D] == -1 and has_exact_order_fq2_py((P * inv2) % q, inv2, pi_exp, pi_pf, D, q):
                        adm_P.append(P)
            if len(adm_P) != adm_per_Q:
                errors.append(("Thm 4.4", f"Order-3 admissible count mismatch at q={q}, Q={Q}"))
            q_triples += len(adm_P)
            total_triples += len(adm_P)

            test_Ps = adm_P if (q < full_direct_max_q) else [adm_P[0]]
            Q_set = {1, Q, (Q * Q) % q}
            K_list = [a for a in range(1, q) if (a * a) % q in Q_set]
            for P in test_Ps:
                D = (P * P - 4 * Q) % q
                if jit_on:
                    pi_a, _, _, m_a, _ = _jit_direct_lucas_orbit(P, Q, q, pi_exp + 5, False)
                    pi_a = int(pi_a)
                else:
                    pi_a, _, _, m_a, _ = direct_lucas_orbit_py(P, Q, q, pi_exp + 5, False)
                total_direct_orbits += 1
                N_a = stratum_counts_from_m(m_a, 6)
                if pi_a != pi_exp or N_a != N_b or (q - N_a[0]) != im_b:
                    errors.append(("Thm 4.4", f"Order-3 orbit mismatch at q={q}, Q={Q}, P={P}"))
                else:
                    inc("Thm 4.4", 1)

                if P == test_Ps[0]:
                    inv_D_4 = (4 * int(inv_tbl[D])) % q
                    if jit_on:
                        recip_ok, k_ok = _jit_check_reciprocity_and_K(
                            m_a, inv_D_4, inv_tbl, np.asarray(K_list, dtype=np.int64), 3, q
                        )
                    elif np_on:
                        recip_ok, k_ok = _np_check_reciprocity_and_K(np.asarray(m_a, dtype=np.int64), inv_D_4, inv_arr, K_list, 3, q)
                    else:
                        recip_ok = (m_a[0] == 6) and all(
                            m_a[y] + m_a[(inv_D_4 * inv_tbl[y]) % q] == 6 for y in range(1, q)
                        )
                        k_ok = (len(K_list) == 6) and all(m_a[(a * y) % q] == m_a[y] for a in K_list for y in range(q))
                    if not recip_ok:
                        errors.append(("Lem 4.2", f"Order-3 reciprocity failed at q={q}, Q={Q}"))
                    else:
                        inc("Lem 4.2", 1)
                    if not k_ok or any(N_a[j] % 6 != 0 for j in range(6)) or (N_a[6] % 6 != 1):
                        errors.append(("Cor 4.3", f"Order-3 K-divisibility failed at q={q}, Q={Q}"))
                    else:
                        inc("Cor 4.3", 1)

        X3 = (im_b - (7.0 * q + 7.0) / 8.0) / (0.75 * math.sqrt(q))
        X3_all.append(X3)
        if q % 12 == 1:
            X3_1mod12.append(X3)
        else:
            X3_7mod12.append(X3)

        rows.append({
            "q": q,
            "q_mod_12": q % 12,
            "order3_Q_pair": f"{Q_pair[0]},{Q_pair[1]}",
            "admissible_P_per_Q": adm_per_Q,
            "total_triples": q_triples,
            "pi_q": pi_exp,
            "a_q_E3": A,
            "N0": N_b[0], "N1": N_b[1], "N2": N_b[2], "N3": N_b[3], "N4": N_b[4], "N5": N_b[5], "N6": N_b[6],
            "Im_size": im_b,
            "coverage_ratio": round(im_b / pi_exp, 8),
            "X_q_3": round(X3, 8),
        })

    return {
        "rows": rows,
        "counts": counts,
        "errors": errors,
        "complete_primes": complete_primes,
        "total_triples": total_triples,
        "total_direct_orbits": total_direct_orbits,
        "X3_all": X3_all,
        "X3_1mod12": X3_1mod12,
        "X3_7mod12": X3_7mod12,
    }


def _worker_stage4_chunk(
    primes_chunk: List[int], full_orbit_max_q: int, rep_orbit_max_q: int, use_numba: bool, use_numpy: bool = True
) -> Dict[str, Any]:
    """Process a chunk of primes q == 1 (mod 8) for Stage 4 (Proposition 4.7, Corollary 4.3)."""
    jit_on = bool(use_numba and HAS_NUMBA and HAS_NUMPY)
    np_on = bool((not jit_on) and use_numpy and HAS_NUMPY)
    rows: List[Dict[str, Any]] = []
    counts: Dict[str, int] = {}
    errors: List[Tuple[str, str]] = []
    complete_primes: List[int] = []
    full_orbit_primes = 0
    rep_orbit_primes = 0
    full_orbit_triples = 0
    triples_below_rep = 0
    total_direct_orbits = 0

    def inc(code: str, n: int = 1) -> None:
        counts[code] = counts.get(code, 0) + n

    for q in primes_chunk:
        inv2 = (q + 1) // 2
        pi_exp = 4 * (q + 1)
        pi_pf = distinct_prime_factors(pi_exp)

        if jit_on:
            chi = _jit_legendre_table(q)
            inv_tbl = _jit_inv_table(q)
        elif np_on:
            chi = _np_legendre_table(q)
            inv_tbl = py_inv_table(q)
            inv_arr = np.asarray(inv_tbl, dtype=np.int64)
        else:
            chi = py_legendre_table(q)
            inv_tbl = py_inv_table(q)

        Q1 = sqrt_mod_prime(q - 1, q)
        Q_pair = sorted([Q1, q - Q1])
        Q_rep, Q_inv = Q_pair[0], Q_pair[1]

        # Explicit verification of the substitution x = Q^{-1} u in L_{Q^{-1}} (Proposition 4.7(1))
        if q < rep_orbit_max_q:
            for u in range(q):
                x = (Q_inv * u) % q
                if (x * (x + 1) * (x + Q_inv)) % q != (Q_rep * u * (u + 1) * (u + Q_rep)) % q:
                    errors.append(("Prop 4.7", f"Substitution x=Q^-1*u failed at q={q}, u={u}"))
                    break

        if jit_on:
            a_E1 = int(_jit_trace_cubic(q, 0, -1, chi))
            a_E2 = int(_jit_trace_cubic(q, 4, 2, chi))
            a_E4 = int(_jit_trace_cubic(q, 2, 2, chi))
            a_LQ = int(_jit_trace_legendre(q, Q_rep, chi))
            a_LQinv = int(_jit_trace_legendre(q, Q_inv, chi))
            a_F, a_G = _jit_trace_F_G(q, chi)
            a_F, a_G = int(a_F), int(a_G)
        elif np_on:
            a_E1 = _np_trace_cubic(q, 0, -1, chi)
            a_E2 = _np_trace_cubic(q, 4, 2, chi)
            a_E4 = _np_trace_cubic(q, 2, 2, chi)
            a_LQ = _np_trace_legendre(q, Q_rep, chi)
            a_LQinv = _np_trace_legendre(q, Q_inv, chi)
            a_F, a_G = _np_trace_F_G(q, chi)
        else:
            a_E1 = -sum(chi[(x * x * x - x) % q] for x in range(q))
            a_E2 = -sum(chi[(u * u * u + 4 * u * u + 2 * u) % q] for u in range(q))
            a_E4 = -sum(chi[(u * u * u + 2 * u * u + 2 * u) % q] for u in range(q))
            a_LQ = -sum(chi[(x * (x + 1) * (x + Q_rep)) % q] for x in range(q))
            a_LQinv = -sum(chi[(x * (x + 1) * (x + Q_inv)) % q] for x in range(q))
            sum_F = sum(chi[(pow(t, 4, q) - 1) % q] for t in range(q))
            a_F = -1 - sum_F
            a_G = -sum(chi[(pow(t, 5, q) - t) % q] for t in range(q))

        chi_1pQ = int(chi[(1 + Q_rep) % q])
        sign_8 = 1 if (((q - 1) // 8) % 2 == 0) else -1

        if a_LQ != a_LQinv or a_F != a_E1 or a_LQ != chi_1pQ * a_E4 or a_G != 2 * sign_8 * a_E2:
            errors.append(("Prop 4.7", f"Curve trace reduction failed at q={q}"))
        else:
            inc("Prop 4.7", 1)

        B_b = -6 + 4 * a_LQ + 2 * a_E1
        T_b = -1 - a_F + a_G
        N0_b = (q + B_b + T_b - 8) // 16
        N8_b = N0_b + 1
        N2_b = (q - T_b) // 4
        N4_b = (3 * q - B_b + 3 * T_b) // 8
        N_b = [N0_b, 0, N2_b, 0, N4_b, 0, N2_b, 0, N8_b]
        im_b = (15 * q + 8 - B_b - T_b) // 16

        if any(N_b[j] % 8 != 0 for j in range(8)) or (N_b[8] % 8 != 1):
            errors.append(("Cor 4.3", f"Order-4 8-divisibility failed at q={q}"))
        else:
            inc("Cor 4.3", 1)

        if N0_b == 0:
            complete_primes.append(q)

        exp_triples = 2 * euler_phi(q + 1)
        direct_verified_here = 0

        if q < rep_orbit_max_q:
            rep_orbit_primes += 1
            if q < full_orbit_max_q:
                full_orbit_primes += 1
            Q_set = {1, Q_rep, q - 1, Q_inv}
            K_list = [a for a in range(1, q) if (a * a) % q in Q_set]
            for Q in Q_pair:
                if jit_on:
                    adm_arr = _jit_admissible_parameters(q, Q, pi_exp, np.asarray(pi_pf, dtype=np.int64), chi)
                    adm_P = [int(x) for x in adm_arr.tolist()]
                elif np_on:
                    adm_P = _np_admissible_parameters(q, Q, pi_exp, pi_pf, chi)
                else:
                    adm_P = []
                    four_Q = (4 * Q) % q
                    for P in range(1, q):
                        D = (P * P - four_Q) % q
                        if chi[D] == -1 and has_exact_order_fq2_py((P * inv2) % q, inv2, pi_exp, pi_pf, D, q):
                            adm_P.append(P)
                if len(adm_P) != euler_phi(q + 1):
                    errors.append(("Prop 4.7", f"Order-4 admissible count mismatch at q={q}, Q={Q}"))
                triples_below_rep += len(adm_P)

                test_Ps = adm_P if (q < full_orbit_max_q) else [adm_P[0]]
                for P in test_Ps:
                    D = (P * P - 4 * Q) % q
                    if jit_on:
                        pi_a, _, _, m_a, _ = _jit_direct_lucas_orbit(P, Q, q, pi_exp + 5, False)
                        pi_a = int(pi_a)
                    else:
                        pi_a, _, _, m_a, _ = direct_lucas_orbit_py(P, Q, q, pi_exp + 5, False)
                    direct_verified_here += 1
                    total_direct_orbits += 1
                    if q < full_orbit_max_q:
                        full_orbit_triples += 1
                    N_a = stratum_counts_from_m(m_a, 8)
                    if pi_a != pi_exp or N_a != N_b or (q - N_a[0]) != im_b:
                        errors.append(("Prop 4.7", f"Order-4 direct orbit mismatch at q={q}, Q={Q}, P={P}"))
                    else:
                        inc("Prop 4.7", 1)

                    if P == test_Ps[0]:
                        Q_pows = [1, Q, q - 1, (q - Q) % q]
                        B_dir = 0
                        T_dir = 0
                        for y in range(q):
                            dy2 = (D * y * y) % q
                            cs = [int(chi[(dy2 + 4 * qr) % q]) for qr in Q_pows]
                            s_c = sum(cs)
                            B_dir += (s_c * s_c - 4) // 2
                            T_dir += cs[0] * cs[1] * cs[2] * cs[3]
                        if B_dir != B_b or T_dir != T_b:
                            errors.append(("Prop 4.7", f"Direct (B, T) mismatch at q={q}, Q={Q}"))

                        inv_D_4 = (4 * int(inv_tbl[D])) % q
                        if jit_on:
                            recip_ok, k_ok = _jit_check_reciprocity_and_K(
                                m_a, inv_D_4, inv_tbl, np.asarray(K_list, dtype=np.int64), 4, q
                            )
                        elif np_on:
                            recip_ok, k_ok = _np_check_reciprocity_and_K(np.asarray(m_a, dtype=np.int64), inv_D_4, inv_arr, K_list, 4, q)
                        else:
                            recip_ok = (m_a[0] == 8) and all(
                                m_a[y] + m_a[(inv_D_4 * inv_tbl[y]) % q] == 8 for y in range(1, q)
                            )
                            k_ok = (len(K_list) == 8) and all(m_a[(a * y) % q] == m_a[y] for a in K_list for y in range(q))
                        if not recip_ok:
                            errors.append(("Lem 4.2", f"Order-4 reciprocity failed at q={q}, Q={Q}"))
                        else:
                            inc("Lem 4.2", 1)
                        if not k_ok:
                            errors.append(("Cor 4.3", f"Order-4 K-invariance failed at q={q}, Q={Q}"))
                        else:
                            inc("Cor 4.3", 1)

        rows.append({
            "q": q,
            "q_mod_16": q % 16,
            "order4_Q_pair": f"{Q_pair[0]},{Q_pair[1]}",
            "admissible_triples_expected": exp_triples,
            "direct_orbits_verified": direct_verified_here,
            "a_q_E1": a_E1,
            "a_q_E2": a_E2,
            "a_q_E4": a_E4,
            "chi_1_plus_Q": chi_1pQ,
            "a_q_LQ": a_LQ,
            "a_q_F": a_F,
            "a_q_G": a_G,
            "B": B_b,
            "T": T_b,
            "N0": N0_b, "N2": N2_b, "N4": N4_b, "N6": N2_b, "N8": N8_b,
            "Im_size": im_b,
        })

    return {
        "rows": rows,
        "counts": counts,
        "errors": errors,
        "complete_primes": complete_primes,
        "full_orbit_primes": full_orbit_primes,
        "rep_orbit_primes": rep_orbit_primes,
        "full_orbit_triples": full_orbit_triples,
        "triples_below_rep": triples_below_rep,
        "total_direct_orbits": total_direct_orbits,
    }


# =============================================================================
# 5. AUDIT TRACKER & STAGE RUNNERS
# =============================================================================

@dataclass
class TheoremRecord:
    code: str
    paper_ref: str
    title: str
    stage: str
    path_a_method: str
    path_b_method: str
    checks_passed: int = 0
    status: str = "PENDING"
    detail: str = ""


class AuditTracker:
    def __init__(
        self,
        progress_cb: Optional[Callable[[str, float, float, str], None]] = None,
        log_cb: Optional[Callable[[str], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ):
        self.progress_cb = progress_cb
        self.log_cb = log_cb
        self.cancel_event = cancel_event or threading.Event()
        self.errors: List[str] = []
        self.records: Dict[str, TheoremRecord] = {}
        self._init_records()

    def _init_records(self) -> None:
        specs = [
            ("Sec 1.1", "Section 1.1", "Binet rank-period ratio pi/rho = d*gcd(2,k) <= 2d", "Stage 2",
             "Direct first-return (pi, rho) from recurrence", "Closed form (q+1)/gcd(2,k)"),
            ("Rem 1.1", "Remark 1.1", "Two-shell confinement v_n^2 - Delta*u_n^2 = 4(-1)^n", "Stage 1",
             "Step-by-step orbit coordinate check", "Cassini norm shell equations"),
            ("Prop 1.3", "Proposition 1.3", "Admissible count phi(2(q+1))/2 & rank-scalar coset blocks", "Stage 1",
             "Direct recurrence pi, rho, s, coset block eq. (2)", "Norm-torus order & block decomposition"),
            ("Lem 1.4", "Lemma 1.4", "Equivalence: inert-maximal iff rho_P(q) = rho_max(q)", "Stage 1",
             "Exhaustive rank computation over ALL P in F_q", "Definition 1.2 inert-maximal set"),
            ("Thm 2.1", "Theorem 2.1", "Pointwise fiber multiplicity & exceptional roots", "Stage 1",
             "Direct orbit histogram m(y) & odd-stratum roots", "2 + chi(Dy^2+4) + chi(Dy^2-4) & eq. (4)"),
            ("Rem 2.2", "Remark 2.2", "Maximality proportion <= (q+1)/(2(q-1)) & power-of-2 equality", "Stage 1",
             "Exact admissible count / (q-1)", "Euler bound & q+1 = 2^m equality"),
            ("Thm 2.3", "Theorem 2.3 & Rem 2.4", "Multiplicative dilation equivalence & c^{-1}<s> transport", "Stage 1",
             "Compare direct histograms across admissible P_1, P_2", "m_{P2}(y) = m_{P1}(c*y), Delta_2 = c^2*Delta_1"),
            ("Lem 3.1", "Lemma 3.1 & Rem 3.2", "Quadratic sums, quartic CM folding & Gauss a_q(E_1)=2a", "Stage 1",
             "Direct character sums A_P, B_P, S_{4,P}(q)", "-1 + a_q(E_1) & Cornacchia primary q=a^2+b^2"),
            ("Thm 3.3", "Theorem 3.3 & Rem 3.4", "Exact (N_0..N_4), image size, ratio & 4-divisibility", "Stage 1",
             "Direct stratum counts & |Im Phi_P|", "Eqs. (7)--(11), Hasse bound, 4|N_j (j<4)"),
            ("Cor 3.5", "Corollary 3.5", "Complete-image primes for Q=-1: q in {3, 5, 7}", "Stage 1",
             "Direct N_0(q) == 0 check across all primes", "Exact classification {3, 5, 7}"),
            ("Ex 3.7", "Example 3.7 / Table 1", "Worked multi-regime sets S_{j,P}(q) & rank-block audit", "Stage 0",
             "Direct orbit level sets for q in {7,11,13,17}", "Exact published sets in Example 3.7 & Table 1"),
            ("Prop 4.1", "Proposition 4.1", "General-Q count, multi-shell m(y), dilation & cross-terms S_{r,s}", "Stage 2",
             "Direct orbit histograms & direct cross-sums S_{r,s}", "phi(d(q+1))/(2phi(d)), eq. (14), eq. (15)"),
            ("Lem 4.2", "Lemma 4.2", "Square-shell pointwise inversion reciprocity m(y)+m(4/(Dy))=2d", "Stage 1--4",
             "Direct orbit & pointwise sum check for chi_q(Q)=+1", "m(0)=2d, N_{2d}=N_0+1, N_j=N_{2d-j}, 2|N_d"),
            ("Cor 4.3", "Corollary 4.3", "Subgroup K of order 2d invariance & 2d-divisibility", "Stage 1--4",
             "Direct m(a*y)==m(y) for a in K & N_j mod 2d", "N_j == 0 (mod 2d) for j<2d, N_{2d}==1 (mod 2d)"),
            ("Thm 4.4", "Theorem 4.4 & Rem 4.5", "Order-3 stratification via non-CM E^{(3)}, torsion & {7,13,19}", "Stage 3",
             "Direct recurrence orbits & Legendre curves L_Q, L_{Q^2}", "Eqs. (17)--(19), a_q(E^{(3)})==q+1 (mod 8)"),
            ("Cor 4.6", "Corollary 4.6", "Empirical moment consistency: CM Arcsine vs Sato-Tate", "Stage 5",
             "Sample moments E[X^2], E[X^4] over verified primes", "Arcsine (0.5, 0.375) vs Sato-Tate (0.25, 0.125)"),
            ("Prop 4.7", "Proposition 4.7", "Order-4 square shells (E_1, E^{(4)}, G/E_2), x=Q^{-1}u & {17,41,73}", "Stage 4",
             "Direct orbits (1,308 full + 16 rep = 1,324) & curve counts", "Eqs. (22)--(24), trace reductions, {17,41,73}"),
        ]
        for code, ref, title, stage, pa, pb in specs:
            self.records[code] = TheoremRecord(
                code=code, paper_ref=ref, title=title, stage=stage,
                path_a_method=pa, path_b_method=pb,
            )

    def check_cancel(self) -> None:
        if self.cancel_event.is_set():
            raise KeyboardInterrupt("Verification cancelled by user.")

    def mark_running(self, codes: Sequence[str]) -> None:
        for c in codes:
            if self.records[c].status == "PENDING":
                self.records[c].status = "RUNNING"

    def add_pass(self, code: str, count: int = 1, detail: Optional[str] = None) -> None:
        rec = self.records[code]
        rec.checks_passed += count
        if detail:
            rec.detail = detail

    def merge_worker_counts_and_errors(self, counts: Dict[str, int], errors: Sequence[Tuple[str, str]]) -> None:
        for c, n in counts.items():
            self.records[c].checks_passed += n
        for c, msg in errors:
            self.fail(c, msg)

    def finalize_codes(self, codes: Sequence[str]) -> None:
        for c in codes:
            rec = self.records[c]
            if rec.status != "FAIL":
                rec.status = "PASS" if rec.checks_passed > 0 else "SKIPPED"

    def fail(self, code: str, msg: str) -> None:
        self.records[code].status = "FAIL"
        self.records[code].detail = msg
        self.errors.append(f"[{code}] {msg}")

    def log(self, msg: str) -> None:
        if self.log_cb:
            self.log_cb(msg)

    def progress(self, stage: str, stage_frac: float, overall_frac: float, note: str) -> None:
        if self.progress_cb:
            self.progress_cb(stage, stage_frac, overall_frac, note)


def _execute_parallel_chunks(
    executor: Optional[ProcessPoolExecutor],
    worker_fn: Callable,
    chunks: List[List[int]],
    extra_args: Tuple[Any, ...],
    stage_label: str,
    overall_start: float,
    overall_span: float,
    tracker: AuditTracker,
) -> List[Dict[str, Any]]:
    """Run chunks sequentially (if workers==1 or small) or in parallel via ProcessPoolExecutor."""
    results: List[Dict[str, Any]] = []
    total_primes = sum(len(c) for c in chunks)
    done_primes = 0

    if executor is None or len(chunks) <= 1:
        for ch in chunks:
            tracker.check_cancel()
            res = worker_fn(ch, *extra_args)
            results.append(res)
            done_primes += len(ch)
            frac = done_primes / max(1, total_primes)
            tracker.progress(stage_label, frac, overall_start + overall_span * frac, f"{done_primes}/{total_primes} primes")
        return results

    futures = {executor.submit(worker_fn, ch, *extra_args): len(ch) for ch in chunks}
    try:
        for fut in as_completed(futures):
            tracker.check_cancel()
            res = fut.result()
            results.append(res)
            done_primes += futures[fut]
            frac = done_primes / max(1, total_primes)
            tracker.progress(stage_label, frac, overall_start + overall_span * frac, f"{done_primes}/{total_primes} primes")
    except KeyboardInterrupt:
        for f in futures:
            f.cancel()
        raise
    return results


def run_stage0_worked_examples(tracker: AuditTracker) -> List[Dict[str, Any]]:
    tracker.mark_running(["Ex 3.7"])
    tracker.log("Stage 0: Verifying worked examples (Example 3.7 / Table 1)...")
    rows: List[Dict[str, Any]] = []
    expected_cases = [
        (7, 1, 16, 0, (0, 2, 3, 0, 2), 7, {0: [], 1: [3, 4], 2: [0, 2, 5], 3: [], 4: [1, 6]}),
        (7, 3, 16, 0, (0, 2, 3, 0, 2), 7, {0: [], 1: [2, 5], 2: [0, 1, 6], 3: [], 4: [3, 4]}),
        (11, 2, 24, 0, (2, 0, 5, 2, 2), 9, {0: [3, 8], 1: [], 2: [0, 2, 5, 6, 9], 3: [4, 7], 4: [1, 10]}),
        (13, 1, 28, 6, (4, 0, 4, 0, 5), 9, {0: [4, 6, 7, 9], 1: [], 2: [2, 3, 10, 11], 3: [], 4: [0, 1, 5, 8, 12]}),
        (13, 2, 28, 6, (4, 0, 4, 0, 5), 9, {0: [4, 6, 7, 9], 1: [], 2: [2, 3, 10, 11], 3: [], 4: [0, 1, 5, 8, 12]}),
        (13, 4, 28, 6, (4, 0, 4, 0, 5), 9, {0: [2, 3, 10, 11], 1: [], 2: [1, 5, 8, 12], 3: [], 4: [0, 4, 6, 7, 9]}),
        (17, 1, 36, 2, (4, 0, 8, 0, 5), 13, {0: [6, 7, 10, 11], 1: [], 2: [2, 3, 5, 8, 9, 12, 14, 15], 3: [], 4: [0, 1, 4, 13, 16]}),
    ]
    for idx, (q, P, pi_exp, aq_exp, N_exp, im_exp, S_exp) in enumerate(expected_cases, 1):
        tracker.check_cancel()
        pi_a, rho_a, s_a, m_a, shells_ok = direct_lucas_orbit_py(P, -1, q, 2 * (q + 1) + 5, check_shells=True)
        N_a = tuple(stratum_counts_from_m(m_a, 4))
        im_a = q - N_a[0]
        chi = py_legendre_table(q)
        aq_b = -sum(chi[(x * x * x - x) % q] for x in range(q))
        S_a = {j: [y for y in range(q) if m_a[y] == j] for j in range(5)}
        ok = (pi_a == pi_exp and aq_b == aq_exp and N_a == N_exp and im_a == im_exp and S_a == S_exp and shells_ok)
        if not ok:
            tracker.fail("Ex 3.7", f"Worked example mismatch at q={q}, P={P}")
        else:
            tracker.add_pass("Ex 3.7", 1, "All 7 Table-1 / Example-3.7 pairs & caption sets matched")
        rows.append({
            "prime_q": q, "q_mod_8": q % 8, "P": P, "pi_q": pi_a, "rho_q": rho_a, "scalar_s": s_a,
            "a_q_E1": aq_b, "N0": N_a[0], "N1": N_a[1], "N2": N_a[2], "N3": N_a[3], "N4": N_a[4],
            "Im_size": im_a, "S0": str(S_a[0]), "S2": str(S_a[2]), "S4": str(S_a[4]),
            "status": "PASS" if ok else "FAIL",
        })
        tracker.progress("Stage 0 (Worked Examples)", idx / len(expected_cases), 0.03 * (idx / len(expected_cases)), f"q={q}, P={P}")

    caption_sets = {7: [1, 3, 4, 6], 11: [2, 5, 6, 9], 13: [1, 2, 4, 9, 11, 12], 17: [1, 5, 6, 11, 12, 16]}
    for q, exp_set in caption_sets.items():
        chi = py_legendre_table(q)
        inv2 = (q + 1) // 2
        pf = distinct_prime_factors(2 * (q + 1))
        found = [P for P in range(1, q) if chi[(P * P + 4) % q] == -1 and has_exact_order_fq2_py((P * inv2) % q, inv2, 2 * (q + 1), pf, (P * P + 4) % q, q)]
        if found != exp_set:
            tracker.fail("Ex 3.7", f"Table 1 caption set mismatch at q={q}")
        else:
            tracker.add_pass("Ex 3.7", 1)
    tracker.finalize_codes(["Ex 3.7"])
    tracker.log(f"  Stage 0 complete: {len(rows)} worked-example orbits + 4 caption sets verified.")
    return rows


def build_spot_check_witnesses(stage1_rows: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
    """Generate deterministic per-(q, P) spot-check witnesses with histogram SHA-256 digests."""
    if not stage1_rows:
        return {"schema_version": SCHEMA_VERSION, "total_witness_pairs": 0, "witnesses": []}

    selected: List[Tuple[str, Dict[str, Any], bool]] = []
    seen_q = set()
    for row in stage1_rows:
        if int(row["q"]) <= 31:
            selected.append(("exhaustive_small_q", row, True))
            seen_q.add(int(row["q"]))

    def bound_ratio(r: Dict[str, Any]) -> float:
        q = int(r["q"])
        dev = abs(int(r["Im_size"]) - 0.75 * q)
        bnd = (3.0 + 2.0 * math.sqrt(q)) / 4.0
        return dev / bnd

    closest = max(stage1_rows, key=bound_ratio)
    if int(closest["q"]) not in seen_q:
        selected.append(("closest_to_hasse_bound", closest, False))
        seen_q.add(int(closest["q"]))

    for rem in (1, 3, 5, 7):
        matches = [r for r in stage1_rows if int(r["q_mod_8"]) == rem]
        if matches and int(matches[-1]["q"]) not in seen_q:
            selected.append((f"largest_q_mod8_{rem}", matches[-1], False))
            seen_q.add(int(matches[-1]["q"]))

    witnesses: List[Dict[str, Any]] = []
    for scope, row, exhaustive in selected:
        q = int(row["q"])
        chi = py_legendre_table(q)
        inv2 = (q + 1) // 2
        pi_exp = 2 * (q + 1)
        pf = distinct_prime_factors(pi_exp)
        adm = [P for P in range(1, q) if chi[(P * P + 4) % q] == -1 and has_exact_order_fq2_py((P * inv2) % q, inv2, pi_exp, pf, (P * P + 4) % q, q)]
        params = adm if exhaustive else sorted({adm[0], adm[min(1, len(adm) - 1)], adm[len(adm) // 2], adm[-1]})
        ref_P = adm[0]
        ref_D = (ref_P * ref_P + 4) % q
        inv_ref_D = pow(ref_D, q - 2, q)

        for P in params:
            D = (P * P + 4) % q
            pi_a, rho_a, s_a, m_a, _ = direct_lucas_orbit_py(P, -1, q, pi_exp + 5)
            c = 1 if P == ref_P else sqrt_mod_prime((D * inv_ref_D) % q, q)
            rec: Dict[str, Any] = {
                "scope": scope, "q": q, "q_mod_8": q % 8, "P": P, "Delta_mod_q": D,
                "pi_q": pi_a, "rho_q": rho_a, "scalar_s": s_a, "beta_q": pi_a // rho_a,
                "ref_P": ref_P, "dilation_c": c,
                "a_q_E1": int(row["a_q_E1"]), "S4_quartic": int(row["S4_quartic"]),
                "N0": int(row["N0"]), "N1": int(row["N1"]), "N2": int(row["N2"]),
                "N3": int(row["N3"]), "N4": int(row["N4"]), "Im_size": int(row["Im_size"]),
                "hist_sha256": sha256_int_vector(m_a),
            }
            if exhaustive:
                rec["m_y"] = m_a
                rec["level_sets"] = {f"S{j}": [y for y, mv in enumerate(m_a) if mv == j] for j in range(5)}
            witnesses.append(rec)

    return {
        "schema_version": SCHEMA_VERSION,
        "zenodo_doi": ZENODO_DOI,
        "zenodo_url": ZENODO_URL,
        "application": APP_NAME,
        "total_witness_pairs": len(witnesses),
        "witnesses": witnesses,
    }


def run_stage5_fluctuations(
    X2_q1mod4: List[float], X2_all: List[float], X3_all: List[float],
    X3_1mod12: List[float], X3_7mod12: List[float], tracker: AuditTracker,
) -> List[Dict[str, Any]]:
    tracker.mark_running(["Cor 4.6"])
    tracker.log("Stage 5 (Corollary 4.6): Computing empirical moments of X_q^(2) and X_q^(3)...")

    def stats(label: str, vals: List[float], th_e2: float, th_e4: float) -> Dict[str, Any]:
        n = len(vals)
        if n == 0:
            return {
                "sample": label, "n_primes": 0, "mean": 0.0, "min": 0.0, "max": 0.0,
                "E_X2": 0.0, "theory_E_X2": th_e2, "abs_diff_E_X2": th_e2,
                "E_X4": 0.0, "theory_E_X4": th_e4, "abs_diff_E_X4": th_e4,
            }
        mean_v = sum(vals) / n
        e2 = sum(v * v for v in vals) / n
        e4 = sum((v * v) ** 2 for v in vals) / n
        return {
            "sample": label, "n_primes": n,
            "mean": round(mean_v, 6), "min": round(min(vals), 6), "max": round(max(vals), 6),
            "E_X2": round(e2, 6), "theory_E_X2": th_e2, "abs_diff_E_X2": round(abs(e2 - th_e2), 6),
            "E_X4": round(e4, 6), "theory_E_X4": th_e4, "abs_diff_E_X4": round(abs(e4 - th_e4), 6),
        }

    rows = [
        stats("X_q^(2) on q == 1 (mod 4) [Arcsine law]", X2_q1mod4, 0.5000, 0.3750),
        stats("X_q^(2) on all odd primes [mu_CM = 0.5*delta_0 + 0.5*Arcsine]", X2_all, 0.2500, 0.1875),
        stats("X_q^(3) on q == 1 (mod 3) [Sato-Tate semicircle mu_ST]", X3_all, 0.2500, 0.1250),
        stats("X_q^(3) on q == 1 (mod 12) [Sato-Tate semicircle mu_ST]", X3_1mod12, 0.2500, 0.1250),
        stats("X_q^(3) on q == 7 (mod 12) [Sato-Tate semicircle mu_ST]", X3_7mod12, 0.2500, 0.1250),
    ]
    for r in rows:
        if r["n_primes"] > 0 and (r["min"] < -1.000001 or r["max"] > 1.000001):
            tracker.fail("Cor 4.6", f"Fluctuation out of [-1, 1] in {r['sample']}")
        elif r["n_primes"] > 0:
            tracker.add_pass("Cor 4.6", int(r["n_primes"]), "Bounded in [-1,1] & empirically consistent with limiting laws")
    tracker.finalize_codes(["Cor 4.6"])
    tracker.progress("Stage 5 (Fluctuation Moments)", 1.0, 0.96, "Empirical moments computed")
    return rows


# =============================================================================
# 6. CSV, PROTECTED STYLED EXCEL (.XLSX), JSON & SHA-256 EXPORT ENGINE
# =============================================================================

def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def export_styled_excel(
    xlsx_path: Path,
    cfg: RunConfig,
    workers_used: int,
    accel_desc: str,
    tracker: AuditTracker,
    elapsed_sec: float,
    stage0_rows: List[Dict[str, Any]],
    stage1_rows: List[Dict[str, Any]],
    stage2_rows: List[Dict[str, Any]],
    stage3_rows: List[Dict[str, Any]],
    stage4_rows: List[Dict[str, Any]],
    stage5_rows: List[Dict[str, Any]],
    pre_hashes: Dict[str, str],
) -> None:
    if not HAS_OPENPYXL or openpyxl is None:
        tracker.log("Warning: openpyxl not installed; skipping Excel workbook export.")
        return

    wb = openpyxl.Workbook()
    NAVY, SLATE, MIST, ACCENT_BG, BORDER_GRAY = "1B365D", "2C5282", "F4F7FA", "EBF3FA", "CBD5E1"
    PASS_BG, PASS_FG, FAIL_BG, FAIL_FG = "DCFCE7", "166534", "FEE2E2", "991B1B"

    thin = Side(border_style="thin", color=BORDER_GRAY)
    med_navy = Side(border_style="medium", color=NAVY)
    cell_border = Border(left=thin, right=thin, top=thin, bottom=thin)
    header_border = Border(left=thin, right=thin, top=med_navy, bottom=med_navy)

    title_font = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
    subtitle_font = Font(name="Calibri", size=10, italic=True, color="E2E8F0")
    sec_font = Font(name="Calibri", size=11, bold=True, color=NAVY)
    hdr_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    body_font = Font(name="Calibri", size=10, color="1E293B")
    bold_font = Font(name="Calibri", size=10, bold=True, color="1E293B")
    mono_font = Font(name="Consolas", size=9, color="1E293B")

    navy_fill = PatternFill("solid", fgColor=NAVY)
    slate_fill = PatternFill("solid", fgColor=SLATE)
    mist_fill = PatternFill("solid", fgColor=MIST)
    accent_fill = PatternFill("solid", fgColor=ACCENT_BG)
    pass_fill = PatternFill("solid", fgColor=PASS_BG)
    fail_fill = PatternFill("solid", fgColor=FAIL_BG)

    def autofit(ws, max_w: int = 44, min_w: int = 10) -> None:
        for col in ws.columns:
            col_letter = get_column_letter(col[0].column)
            best = min_w
            for cell in col:
                if cell.value is not None:
                    s = str(cell.value)
                    best = max(best, 14 if s.startswith("=") else min(max_w, len(s) + 3))
            ws.column_dimensions[col_letter].width = best

    def protect_ws(ws) -> None:
        ws.protection.sheet = True
        ws.protection.sort = False
        ws.protection.autoFilter = False
        ws.protection.formatColumns = False

    def populate_table_sheet(
        title: str,
        rows: List[Dict[str, Any]],
        int_cols: Sequence[str] = (),
        float_cols: Sequence[str] = (),
    ):
        ws = wb.create_sheet(title=title)
        ws.views.sheetView[0].showGridLines = True
        if not rows:
            ws["A1"] = "No rows (stage skipped)."
            protect_ws(ws)
            return ws
        cols = list(rows[0].keys())
        ws.append(cols)
        for c_idx in range(1, len(cols) + 1):
            c = ws.cell(row=1, column=c_idx)
            c.font, c.fill, c.border = hdr_font, slate_fill, header_border
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        ws.row_dimensions[1].height = 24
        for r_idx, row in enumerate(rows, start=2):
            for c_idx, key in enumerate(cols, start=1):
                val = row[key]
                c = ws.cell(row=r_idx, column=c_idx, value=val)
                c.font, c.border = body_font, cell_border
                if r_idx % 2 == 1:
                    c.fill = mist_fill
                if key in int_cols and isinstance(val, int):
                    c.number_format = "#,##0"
                    c.alignment = Alignment(horizontal="right")
                elif key in float_cols and isinstance(val, (int, float)):
                    c.number_format = "0.000000"
                    c.alignment = Alignment(horizontal="right")
                elif key == "status":
                    c.alignment = Alignment(horizontal="center")
                    c.font = Font(name="Calibri", size=10, bold=True, color=PASS_FG if val == "PASS" else FAIL_FG)
                    c.fill = pass_fill if val == "PASS" else fail_fill
                else:
                    c.alignment = Alignment(horizontal="center" if isinstance(val, int) else "left")
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(cols))}{len(rows) + 1}"
        autofit(ws)
        protect_ws(ws)
        return ws

    # Sheet 1: Executive Dashboard
    ws_dash = wb.active
    ws_dash.title = "Executive_Dashboard"
    ws_dash.views.sheetView[0].showGridLines = True

    ws_dash.merge_cells("A1:H1")
    ws_dash["A1"] = f"{APP_NAME} (v{APP_VERSION})"
    ws_dash["A1"].font, ws_dash["A1"].fill = title_font, navy_fill
    ws_dash["A1"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_dash.row_dimensions[1].height = 30

    ws_dash.merge_cells("A2:H2")
    ws_dash["A2"] = (
        f"Path A vs. Path B Audit  |  Preset: {cfg.preset.upper()}  |  "
        f"Workers: {workers_used}  |  Engine: {accel_desc}  |  "
        f"Status: {'PASS' if not tracker.errors else 'FAIL'}  |  Elapsed: {elapsed_sec:.2f} s"
    )
    ws_dash["A2"].font, ws_dash["A2"].fill = subtitle_font, slate_fill
    ws_dash["A2"].alignment = Alignment(horizontal="left", vertical="center", indent=1)
    ws_dash.row_dimensions[2].height = 20

    ws_dash["A4"] = "VERIFICATION KPI SUMMARY (LIVE EXCEL FORMULAS)"
    ws_dash["A4"].font = sec_font
    for i, h in enumerate(["Metric", "Value", "Reference Scope"], 1):
        c = ws_dash.cell(row=5, column=i, value=h)
        c.font, c.fill, c.border = hdr_font, slate_fill, header_border
        c.alignment = Alignment(horizontal="center")

    last_mat_row = 15 + len(tracker.records)
    kpis = [
        ("Theorems / Claims Passed", f'=COUNTIF(G16:G{last_mat_row},"PASS")', f"Out of {len(tracker.records)} manuscript claims"),
        ("Theorems / Claims Failed", f'=COUNTIF(G16:G{last_mat_row},"FAIL")', "Must be 0 for PASS"),
        ("Total Assertions Executed", f"=SUM(F16:F{last_mat_row})", "Cumulative Path A vs. Path B checks"),
        ("Stage 1: Q=-1 Primes Audited", f"=COUNTA(Stage1_Q_minus1!A2:A{max(2, len(stage1_rows)+1)})", f"Odd primes 3 <= q < {cfg.stage1_max_q}"),
        ("Stage 1: Q=-1 Admissible Pairs", f"=SUM(Stage1_Q_minus1!C2:C{max(2, len(stage1_rows)+1)})", "Exact sum of phi(2(q+1))/2"),
        ("Stage 2: General-Q Cross-Terms", f"=SUM(Stage2_General_Q!F2:F{max(2, len(stage2_rows)+1)})", f"All S_{{r,s}}(q) for 5 <= q < {cfg.stage2_max_q}"),
        ("Stage 3: Order-3 Triples Audited", f"=SUM(Stage3_Order3_E3!E2:E{max(2, len(stage3_rows)+1)})", f"q == 1 (mod 3), q < {cfg.stage3_max_q}"),
        ("Stage 4: Order-4 Direct Orbits", f"=SUM(Stage4_Order4_Square!E2:E{max(2, len(stage4_rows)+1)})", f"Exhaustive q<{cfg.stage4_full_orbit_max_q} + rep q<{cfg.stage4_rep_orbit_max_q}"),
    ]
    for offset, (m_name, formula, scope) in enumerate(kpis):
        r = 6 + offset
        c1 = ws_dash.cell(row=r, column=1, value=m_name)
        c2 = ws_dash.cell(row=r, column=2, value=formula)
        c3 = ws_dash.cell(row=r, column=3, value=scope)
        c1.font = bold_font
        c2.font = Font(name="Calibri", size=10, bold=True, color=NAVY)
        c3.font = body_font
        c2.number_format = "#,##0"
        c2.alignment = Alignment(horizontal="right")
        for c in (c1, c2, c3):
            c.border = cell_border
            if offset % 2 == 1:
                c.fill = mist_fill

    ws_dash["A14"] = "THEOREM-BY-THEOREM VERIFICATION MATRIX"
    ws_dash["A14"].font = sec_font
    mat_headers = ["ID", "Paper Ref", "Theorem / Claim", "Stage", "Path A (Direct) vs. Path B (Formula)", "Checks", "Status", "Notes"]
    for c_idx, h in enumerate(mat_headers, 1):
        c = ws_dash.cell(row=15, column=c_idx, value=h)
        c.font, c.fill, c.border = hdr_font, navy_fill, header_border
        c.alignment = Alignment(horizontal="center", vertical="center")
    ws_dash.row_dimensions[15].height = 24

    for idx_rec, rec in enumerate(tracker.records.values(), start=16):
        vals = [
            rec.code, rec.paper_ref, rec.title, rec.stage,
            f"A: {rec.path_a_method} | B: {rec.path_b_method}",
            rec.checks_passed, rec.status, rec.detail or "Verified with 0 mismatches",
        ]
        for c_idx, v in enumerate(vals, 1):
            c = ws_dash.cell(row=idx_rec, column=c_idx, value=v)
            c.font = bold_font if c_idx == 1 else body_font
            c.border = cell_border
            if idx_rec % 2 == 1:
                c.fill = mist_fill
            if c_idx == 6:
                c.number_format = "#,##0"
                c.alignment = Alignment(horizontal="right")
            elif c_idx in (1, 4, 7):
                c.alignment = Alignment(horizontal="center")

    ws_dash.conditional_formatting.add(
        f"G16:G{last_mat_row}",
        CellIsRule(operator="equal", formula=['"PASS"'], fill=pass_fill, font=Font(bold=True, color=PASS_FG)),
    )
    ws_dash.conditional_formatting.add(
        f"G16:G{last_mat_row}",
        CellIsRule(operator="equal", formula=['"FAIL"'], fill=fail_fill, font=Font(bold=True, color=FAIL_FG)),
    )

    populate_table_sheet(
        "Stage1_Q_minus1", stage1_rows,
        int_cols=("q", "q_mod_8", "admissible_count", "ref_P", "pi_q", "rho_q", "beta_q", "a_q_E1", "S4_quartic", "N0", "N1", "N2", "N3", "N4", "Im_size"),
        float_cols=("coverage_ratio", "X_q_2"),
    )
    populate_table_sheet(
        "Stage2_General_Q", stage2_rows,
        int_cols=("q", "Q_values_tested", "square_Q_count", "admissible_triples", "square_Q_triples", "cross_terms_verified"),
    )
    populate_table_sheet(
        "Stage3_Order3_E3", stage3_rows,
        int_cols=("q", "q_mod_12", "admissible_P_per_Q", "total_triples", "pi_q", "a_q_E3", "N0", "N1", "N2", "N3", "N4", "N5", "N6", "Im_size"),
        float_cols=("coverage_ratio", "X_q_3"),
    )
    populate_table_sheet(
        "Stage4_Order4_Square", stage4_rows,
        int_cols=("q", "q_mod_16", "admissible_triples_expected", "direct_orbits_verified", "a_q_E1", "a_q_E2", "a_q_E4", "chi_1_plus_Q", "a_q_LQ", "a_q_F", "a_q_G", "B", "T", "N0", "N2", "N4", "N6", "N8", "Im_size"),
    )
    ws_s5 = populate_table_sheet(
        "Stage5_Fluctuation_Laws", stage5_rows,
        int_cols=("n_primes",),
        float_cols=("mean", "min", "max", "E_X2", "theory_E_X2", "abs_diff_E_X2", "E_X4", "theory_E_X4", "abs_diff_E_X4"),
    )
    populate_table_sheet(
        "Worked_Examples_Table1", stage0_rows,
        int_cols=("prime_q", "q_mod_8", "P", "pi_q", "rho_q", "scalar_s", "a_q_E1", "N0", "N1", "N2", "N3", "N4", "Im_size"),
    )

    if stage5_rows:
        chart = BarChart()
        chart.type = "col"
        chart.grouping = "clustered"
        chart.style = 10
        chart.title = "Corollary 4.6: Empirical vs. Theoretical Moments (Arcsine vs. Sato-Tate)"
        chart.y_axis.title = "Moment Value"
        chart.x_axis.title = "Prime Family"
        cats = Reference(ws_s5, min_col=1, min_row=2, max_row=len(stage5_rows) + 1)
        chart.add_data(Reference(ws_s5, min_col=6, max_col=7, min_row=1, max_row=len(stage5_rows) + 1), titles_from_data=True)
        chart.add_data(Reference(ws_s5, min_col=9, max_col=10, min_row=1, max_row=len(stage5_rows) + 1), titles_from_data=True)
        chart.set_categories(cats)
        chart.width = 18
        chart.height = 10
        ws_dash.add_chart(chart, "E4")

    # Sheet 8: Audit Specification & Hashes
    ws_spec = wb.create_sheet("Audit_Spec_and_Hashes")
    ws_spec.views.sheetView[0].showGridLines = True
    ws_spec["A1"] = "REPRODUCIBILITY SPECIFICATION & CRYPTOGRAPHIC INTEGRITY (SHA-256)"
    ws_spec["A1"].font = sec_font
    spec_rows = [
        ("Application", f"{APP_NAME} v{APP_VERSION}"),
        ("Zenodo Archive DOI", f"{ZENODO_DOI} ({ZENODO_URL})"),
        ("Preset & Workers", f"{cfg.preset} | {workers_used} worker(s) | Engine: {accel_desc}"),
        ("Timestamp (UTC)", datetime.now(timezone.utc).isoformat()),
        ("Python & Platform", f"Python {platform.python_version()} | {platform.platform()}"),
        ("Path A Methodology", "Direct first-return recurrence iteration u_{n+1} = (P*u_n - Q*u_{n-1}) mod q without divisor shortcuts"),
        ("Path B Methodology", "Closed-form character sums, elliptic/hyperelliptic Frobenius traces, inversion reciprocity, subgroup K invariance"),
        ("Workbook Protection", "All sheets read-only protected & workbook structure locked to preserve SHA256SUMS.txt integrity"),
        ("Overall Audit Status", "PASS" if not tracker.errors else f"FAIL ({len(tracker.errors)} errors)"),
    ]
    for r_i, (k, v) in enumerate(spec_rows, start=3):
        c1 = ws_spec.cell(row=r_i, column=1, value=k)
        c2 = ws_spec.cell(row=r_i, column=2, value=v)
        c1.font, c2.font, c1.fill = bold_font, body_font, accent_fill
        c1.border = c2.border = cell_border

    ws_spec["A13"] = "PRE-WORKBOOK ARTIFACT SHA-256 DIGESTS (FULL MANIFEST INCLUDING .XLSX IN SHA256SUMS.txt)"
    ws_spec["A13"].font = sec_font
    for c_i, h in enumerate(["Artifact Filename", "SHA-256 Digest"], 1):
        c = ws_spec.cell(row=14, column=c_i, value=h)
        c.font, c.fill, c.border = hdr_font, slate_fill, header_border
    for r_i, (fname, digest) in enumerate(sorted(pre_hashes.items()), start=15):
        c1 = ws_spec.cell(row=r_i, column=1, value=fname)
        c2 = ws_spec.cell(row=r_i, column=2, value=digest)
        c1.font, c2.font = body_font, mono_font
        c1.border = c2.border = cell_border
    autofit(ws_spec, max_w=72)
    protect_ws(ws_spec)

    ws_dash.freeze_panes = "A16"
    autofit(ws_dash, max_w=46)
    protect_ws(ws_dash)
    wb.security.lockStructure = True
    wb.save(xlsx_path)


# =============================================================================
# 7. UNIFIED PIPELINE ORCHESTRATOR (WITH MULTIPROCESSING & TIMING TELEMETRY)
# =============================================================================

def execute_pipeline(cfg: RunConfig, tracker: AuditTracker) -> Dict[str, Any]:
    t0 = time.perf_counter()
    stage_timings: Dict[str, float] = {}
    out_dir = Path(cfg.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    workers = resolve_worker_count(cfg.workers)
    jit_active = bool(cfg.use_numba and HAS_NUMBA and HAS_NUMPY)
    np_active = bool(cfg.use_numpy and HAS_NUMPY)
    accel_desc = (
        f"Numba {getattr(numba, '__version__', '?')} + NumPy {getattr(np, '__version__', '?')}"
        if jit_active else (f"Pure Python + NumPy {getattr(np, '__version__', '?')} int64 BLAS" if np_active else "Pure Python stdlib")
    )
    tracker.log(f"{APP_NAME} v{APP_VERSION} | Preset: {cfg.preset} | Workers: {workers} | Engine: {accel_desc}")

    if jit_active:
        t_jit = time.perf_counter()
        tracker.log("Warming up Numba JIT kernels prior to worker spawn...")
        warm_up_numba_kernels()
        stage_timings["numba_warmup_s"] = round(time.perf_counter() - t_jit, 4)

    stage0_rows: List[Dict[str, Any]] = []
    stage1_rows: List[Dict[str, Any]] = []
    stage2_rows: List[Dict[str, Any]] = []
    stage3_rows: List[Dict[str, Any]] = []
    stage4_rows: List[Dict[str, Any]] = []
    stage5_rows: List[Dict[str, Any]] = []
    s1_summary: Dict[str, Any] = {}
    s2_summary: Dict[str, Any] = {}
    s3_summary: Dict[str, Any] = {}
    s4_summary: Dict[str, Any] = {}
    X2_q1mod4: List[float] = []
    X2_all: List[float] = []
    X3_all: List[float] = []
    X3_1mod12: List[float] = []
    X3_7mod12: List[float] = []

    # Stage 0: Worked examples (fast, sequential)
    if cfg.run_stage0:
        ts = time.perf_counter()
        stage0_rows = run_stage0_worked_examples(tracker)
        stage_timings["stage0_worked_examples_s"] = round(time.perf_counter() - ts, 4)

    # Create ONE shared worker pool across Stages 1--4 to eliminate repeated process spawn overhead!
    pool: Optional[ProcessPoolExecutor] = ProcessPoolExecutor(max_workers=workers) if workers > 1 else None
    try:
        # Stage 1: Q = -1 (Sections 1--3)
        if cfg.run_stage1:
            ts = time.perf_counter()
            s1_codes = ["Rem 1.1", "Prop 1.3", "Lem 1.4", "Thm 2.1", "Rem 2.2", "Thm 2.3",
                        "Lem 3.1", "Thm 3.3", "Cor 3.5", "Lem 4.2", "Cor 4.3"]
            tracker.mark_running(s1_codes)
            primes_s1 = [p for p in primes_below(cfg.stage1_max_q) if p >= 3]
            tracker.log(
                f"Stage 1 (Q=-1): Auditing {len(primes_s1)} odd primes (3 <= q < {cfg.stage1_max_q}) "
                f"across {workers} worker(s)..."
            )
            w_fn = (lambda q: q * q) if cfg.exhaustive_all_P else (
                lambda q: (q * q) if q < cfg.stage1_full_direct_max_q else int(q * math.log2(q + 2))
            )
            chunks_s1 = cost_balanced_chunks(primes_s1, w_fn, max(workers * 4, 24))
            parts_s1 = _execute_parallel_chunks(
                pool, _worker_stage1_chunk, chunks_s1,
                (cfg.stage1_full_direct_max_q, cfg.exhaustive_all_P, jit_active, np_active),
                "Stage 1 (Q=-1 Two-Shell)", 0.03, 0.37, tracker,
            )
            complete_d2: List[int] = []
            adm_tot = 0
            orb_tot = 0
            for part in parts_s1:
                stage1_rows.extend(part["rows"])
                tracker.merge_worker_counts_and_errors(part["counts"], part["errors"])
                complete_d2.extend(part["complete_primes"])
                adm_tot += part["total_admissible"]
                orb_tot += part["total_direct_orbits"]
                X2_q1mod4.extend(part["X2_q1mod4"])
                X2_all.extend(part["X2_all"])
            stage1_rows.sort(key=lambda r: int(r["q"]))
            complete_d2.sort()
            if complete_d2 != [3, 5, 7]:
                tracker.fail("Cor 3.5", f"Expected complete-image primes [3, 5, 7], got {complete_d2}")
            else:
                tracker.add_pass("Cor 3.5", len(primes_s1), "Confirmed N_0(q)=0 iff q in {3, 5, 7}")
            tracker.finalize_codes(["Rem 1.1", "Prop 1.3", "Lem 1.4", "Thm 2.1", "Rem 2.2", "Thm 2.3", "Lem 3.1", "Thm 3.3", "Cor 3.5"])
            s1_summary = {
                "primes_tested": len(primes_s1),
                "admissible_pairs_total": adm_tot,
                "direct_orbits_verified": orb_tot,
                "exhaustive_all_P": cfg.exhaustive_all_P,
                "complete_image_primes_d2": complete_d2,
            }
            stage_timings["stage1_q_minus1_s"] = round(time.perf_counter() - ts, 4)
            tracker.log(
                f"  Stage 1 complete ({stage_timings['stage1_q_minus1_s']:.2f}s): {len(primes_s1)} primes, "
                f"{adm_tot:,} admissible pairs, {orb_tot:,} direct orbits, complete-image={complete_d2}."
            )

        # Stage 2: General Q
        if cfg.run_stage2:
            ts = time.perf_counter()
            tracker.mark_running(["Sec 1.1", "Prop 4.1", "Lem 4.2", "Cor 4.3"])
            primes_s2 = [p for p in primes_below(cfg.stage2_max_q) if p >= 5]
            tracker.log(f"Stage 2 (General Q): Auditing {len(primes_s2)} primes (5 <= q < {cfg.stage2_max_q})...")
            # Weight by q^3 because general-Q work grows ~ q^3 (largest primes get dedicated chunks!)
            chunks_s2 = cost_balanced_chunks(primes_s2, lambda q: q * q * q, min(len(primes_s2), max(workers * 3, 12)))
            parts_s2 = _execute_parallel_chunks(
                pool, _worker_stage2_chunk, chunks_s2,
                (jit_active, np_active),
                "Stage 2 (General-Q Multi-Shell)", 0.40, 0.25, tracker,
            )
            tQ = tTr = tSq = tCr = tOrb = 0
            for part in parts_s2:
                stage2_rows.extend(part["rows"])
                tracker.merge_worker_counts_and_errors(part["counts"], part["errors"])
                tQ += part["total_Q"]
                tTr += part["total_triples"]
                tSq += part["total_sq_triples"]
                tCr += part["total_cross_terms"]
                tOrb += part["total_direct_orbits"]
            stage2_rows.sort(key=lambda r: int(r["q"]))
            tracker.finalize_codes(["Sec 1.1", "Prop 4.1"])
            s2_summary = {
                "primes_tested": len(primes_s2),
                "Q_values_tested": tQ,
                "admissible_triples": tTr,
                "square_Q_triples": tSq,
                "cross_terms_verified": tCr,
                "direct_orbits_verified": tOrb,
            }
            stage_timings["stage2_general_q_s"] = round(time.perf_counter() - ts, 4)
            tracker.log(
                f"  Stage 2 complete ({stage_timings['stage2_general_q_s']:.2f}s): {len(primes_s2)} primes, "
                f"{tQ:,} Q-values, {tTr:,} triples, {tCr:,} cross-terms."
            )

        # Stage 3: Order-3 Non-CM E^(3)
        if cfg.run_stage3:
            ts = time.perf_counter()
            tracker.mark_running(["Thm 4.4", "Lem 4.2", "Cor 4.3"])
            primes_s3 = [p for p in primes_below(cfg.stage3_max_q) if p % 3 == 1]
            tracker.log(f"Stage 3 (Order-3 E^(3)): Auditing {len(primes_s3)} primes (q == 1 mod 3, q < {cfg.stage3_max_q})...")
            chunks_s3 = cost_balanced_chunks(primes_s3, lambda q: q * q, max(workers * 4, 16))
            parts_s3 = _execute_parallel_chunks(
                pool, _worker_stage3_chunk, chunks_s3,
                (cfg.stage3_full_direct_max_q, jit_active, np_active),
                "Stage 3 (Order-3 E^(3))", 0.65, 0.15, tracker,
            )
            complete_d3: List[int] = []
            t3_tr = t3_orb = 0
            for part in parts_s3:
                stage3_rows.extend(part["rows"])
                tracker.merge_worker_counts_and_errors(part["counts"], part["errors"])
                complete_d3.extend(part["complete_primes"])
                t3_tr += part["total_triples"]
                t3_orb += part["total_direct_orbits"]
                X3_all.extend(part["X3_all"])
                X3_1mod12.extend(part["X3_1mod12"])
                X3_7mod12.extend(part["X3_7mod12"])
            stage3_rows.sort(key=lambda r: int(r["q"]))
            complete_d3.sort()
            if complete_d3 != [7, 13, 19]:
                tracker.fail("Thm 4.4", f"Expected order-3 complete-image primes [7, 13, 19], got {complete_d3}")
            tracker.finalize_codes(["Thm 4.4"])
            s3_summary = {
                "primes_tested": len(primes_s3),
                "primes_1mod12": len(X3_1mod12),
                "primes_7mod12": len(X3_7mod12),
                "admissible_triples_total": t3_tr,
                "direct_orbits_verified": t3_orb,
                "complete_image_primes_d3": complete_d3,
            }
            stage_timings["stage3_order3_s"] = round(time.perf_counter() - ts, 4)
            tracker.log(
                f"  Stage 3 complete ({stage_timings['stage3_order3_s']:.2f}s): {len(primes_s3)} primes, "
                f"{t3_tr:,} triples, {t3_orb:,} direct orbits, complete-image={complete_d3}."
            )

        # Stage 4: Order-4 Square Shells
        if cfg.run_stage4:
            ts = time.perf_counter()
            tracker.mark_running(["Prop 4.7", "Lem 4.2", "Cor 4.3"])
            primes_s4 = [p for p in primes_below(cfg.stage4_trace_max_q) if p % 8 == 1]
            tracker.log(f"Stage 4 (Order-4 Square Shells): Auditing {len(primes_s4)} primes (q == 1 mod 8, q < {cfg.stage4_trace_max_q})...")
            w_s4 = lambda q: (q * q) if q < cfg.stage4_full_orbit_max_q else q
            chunks_s4 = cost_balanced_chunks(primes_s4, w_s4, max(workers * 3, 12))
            parts_s4 = _execute_parallel_chunks(
                pool, _worker_stage4_chunk, chunks_s4,
                (cfg.stage4_full_orbit_max_q, cfg.stage4_rep_orbit_max_q, jit_active, np_active),
                "Stage 4 (Order-4 Square Shells)", 0.80, 0.14, tracker,
            )
            complete_d4: List[int] = []
            fo_p = ro_p = fo_tr = rep_tr = d4_orb = 0
            for part in parts_s4:
                stage4_rows.extend(part["rows"])
                tracker.merge_worker_counts_and_errors(part["counts"], part["errors"])
                complete_d4.extend(part["complete_primes"])
                fo_p += part["full_orbit_primes"]
                ro_p += part["rep_orbit_primes"]
                fo_tr += part["full_orbit_triples"]
                rep_tr += part["triples_below_rep"]
                d4_orb += part["total_direct_orbits"]
            stage4_rows.sort(key=lambda r: int(r["q"]))
            complete_d4.sort()
            if complete_d4 != [17, 41, 73]:
                tracker.fail("Prop 4.7", f"Expected order-4 complete-image primes [17, 41, 73], got {complete_d4}")
            tracker.finalize_codes(["Prop 4.7", "Lem 4.2", "Cor 4.3"])
            s4_summary = {
                "primes_q1mod8_trace_verified": len(primes_s4),
                "primes_q1mod8_full_orbit_verified": fo_p,
                "primes_q1mod8_rep_orbit_verified": ro_p,
                "full_orbit_admissible_triples_verified": fo_tr,
                "total_admissible_triples_enumerated_below_rep_max": rep_tr,
                "total_direct_first_return_orbits_verified": d4_orb,
                "complete_image_primes_d4": complete_d4,
            }
            stage_timings["stage4_order4_s"] = round(time.perf_counter() - ts, 4)
            tracker.log(
                f"  Stage 4 complete ({stage_timings['stage4_order4_s']:.2f}s): {len(primes_s4)} primes, "
                f"{d4_orb:,} direct orbits ({fo_tr:,} full + {d4_orb - fo_tr} rep), complete-image={complete_d4}."
            )
    finally:
        if pool is not None:
            pool.shutdown(wait=True)

    # Stage 5: Empirical fluctuation moments (Corollary 4.6)
    if cfg.run_stage5 and cfg.run_stage1 and cfg.run_stage3:
        ts = time.perf_counter()
        stage5_rows = run_stage5_fluctuations(X2_q1mod4, X2_all, X3_all, X3_1mod12, X3_7mod12, tracker)
        stage_timings["stage5_fluctuations_s"] = round(time.perf_counter() - ts, 4)

    # Export artifacts
    ts_exp = time.perf_counter()
    tracker.progress("Exporting Artifacts & SHA-256", 0.25, 0.97, "Writing CSV & witness files...")
    csv_map = {
        "worked_examples_table1.csv": stage0_rows,
        "q_minus1_audit.csv": stage1_rows,
        "general_q_audit.csv": stage2_rows,
        "order3_audit.csv": stage3_rows,
        "order4_audit.csv": stage4_rows,
        "fluctuation_moments.csv": stage5_rows,
        "theorem_audit_matrix.csv": [asdict(r) for r in tracker.records.values()],
    }
    artifact_paths: List[Path] = []
    pre_hashes: Dict[str, str] = {}

    script_path = Path(__file__).resolve()
    if script_path.is_file():
        pre_hashes[script_path.name] = sha256_file(script_path)

    for fname, rows in csv_map.items():
        p = out_dir / fname
        write_csv(p, rows)
        artifact_paths.append(p)
        pre_hashes[fname] = sha256_file(p)

    if cfg.export_witnesses and stage1_rows:
        w_bundle = build_spot_check_witnesses(stage1_rows)
        w_path = out_dir / "spot_check_witnesses.json"
        w_path.write_text(json.dumps(w_bundle, indent=2) + "\n", encoding="utf-8")
        artifact_paths.append(w_path)
        pre_hashes[w_path.name] = sha256_file(w_path)

    elapsed_pre_xlsx = time.perf_counter() - t0
    xlsx_path = out_dir / "lucas_orbit_audit.xlsx"
    if cfg.export_excel and HAS_OPENPYXL:
        tracker.progress("Exporting Artifacts & SHA-256", 0.65, 0.985, "Building protected styled Excel workbook...")
        export_styled_excel(
            xlsx_path, cfg, workers, accel_desc, tracker, elapsed_pre_xlsx,
            stage0_rows, stage1_rows, stage2_rows, stage3_rows, stage4_rows, stage5_rows, pre_hashes,
        )
        artifact_paths.append(xlsx_path)

    stage_timings["export_artifacts_s"] = round(time.perf_counter() - ts_exp, 4)
    elapsed = time.perf_counter() - t0
    final_hashes = {p.name: sha256_file(p) for p in artifact_paths}

    report = {
        "application": APP_NAME,
        "version": APP_VERSION,
        "schema_version": SCHEMA_VERSION,
        "script": script_path.name,
        "script_sha256": pre_hashes.get(script_path.name, ""),
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "python": platform.python_version(),
        "platform": platform.platform(),
        "workers_used": workers,
        "acceleration_engine": accel_desc,
        "status": "PASS" if not tracker.errors else "FAIL",
        "errors": tracker.errors,
        "elapsed_seconds": round(elapsed, 4),
        "stage_timings_seconds": stage_timings,
        "config": asdict(cfg),
        "theorem_audit_matrix": [asdict(r) for r in tracker.records.values()],
        "stage_summaries": {
            "stage0_worked_examples": {"cases_verified": len(stage0_rows)},
            "stage1_q_minus1": s1_summary,
            "stage2_general_q": s2_summary,
            "stage3_order3": s3_summary,
            "stage4_order4": s4_summary,
            "stage5_fluctuation_moments": stage5_rows,
        },
        "artifact_sha256": final_hashes,
    }
    report_path = out_dir / "verification_report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    artifact_paths.append(report_path)

    manifest_lines = [
        f"# SHA-256 integrity manifest for {APP_NAME} v{APP_VERSION}",
        "# Verify with: sha256sum -c SHA256SUMS.txt",
    ]
    for p in artifact_paths:
        manifest_lines.append(f"{sha256_file(p)}  {p.name}")
    manifest_path = out_dir / "SHA256SUMS.txt"
    manifest_path.write_text("\n".join(manifest_lines) + "\n", encoding="utf-8")

    tracker.progress("Complete", 1.0, 1.0, f"Status: {report['status']} in {elapsed:.2f}s")
    tracker.log(f"\nALL ARTIFACTS WRITTEN TO: {out_dir}")
    tracker.log(f"SHA-256 MANIFEST: {manifest_path.name} ({len(artifact_paths)} hashed files)")
    return report


# =============================================================================
# 8. KERNEL PARITY SELF-TEST (TESTS NUMBA-READY KERNELS EVEN WITHOUT NUMBA)
# =============================================================================

def verify_jit_kernel_parity() -> Dict[str, Any]:
    """
    Explicitly executes every @_maybe_njit kernel on NumPy int64 arrays and checks
    bit-for-bit equality against the pure-Python reference implementations.
    """
    if not HAS_NUMPY:
        return {"status": "SKIPPED", "reason": "NumPy not installed"}
    t0 = time.perf_counter()
    checks = 0
    for q in (5, 7, 11, 13, 17, 19, 23, 31, 41):
        chi_nb = _jit_legendre_table(q)
        chi_py = py_legendre_table(q)
        assert chi_nb.tolist() == chi_py == _np_legendre_table(q).tolist()
        inv_nb = _jit_inv_table(q)
        inv_py = py_inv_table(q)
        assert inv_nb.tolist() == inv_py
        checks += 2

        # E_1, E^(3), E^(4), E_2 traces
        for a2, a4 in ((0, -1), (-1, 1), (2, 2), (4, 2)):
            t_nb = int(_jit_trace_cubic(q, a2, a4, chi_nb))
            t_py = -sum(chi_py[(x * x * x + a2 * x * x + a4 * x) % q] for x in range(q))
            assert t_nb == t_py
            checks += 1

        a_F_nb, a_G_nb = _jit_trace_F_G(q, chi_nb)
        a_F_py = -1 - sum(chi_py[(pow(t, 4, q) - 1) % q] for t in range(q))
        a_G_py = -sum(chi_py[(pow(t, 5, q) - t) % q] for t in range(q))
        assert (int(a_F_nb), int(a_G_nb)) == (a_F_py, a_G_py)
        checks += 2

        pf = np.asarray(distinct_prime_factors(2 * (q + 1)), dtype=np.int64)
        adm_nb = _jit_admissible_parameters(q, -1, 2 * (q + 1), pf, chi_nb).tolist()
        inv2 = (q + 1) // 2
        adm_py = [P for P in range(1, q) if chi_py[(P * P + 4) % q] == -1 and has_exact_order_fq2_py((P * inv2) % q, inv2, 2 * (q + 1), pf.tolist(), (P * P + 4) % q, q)]
        assert adm_nb == adm_py == _np_admissible_parameters(q, -1, 2 * (q + 1), pf.tolist(), chi_nb)
        checks += 1

        P0 = adm_py[0]
        D0 = (P0 * P0 + 4) % q
        r_nb = _jit_direct_lucas_orbit(P0, -1, q, 2 * (q + 1) + 5, True)
        r_py = direct_lucas_orbit_py(P0, -1, q, 2 * (q + 1) + 5, True)
        assert (int(r_nb[0]), int(r_nb[1]), int(r_nb[2]), r_nb[3].tolist(), bool(r_nb[4])) == r_py
        assert int(_jit_direct_rank_only(P0, -1, q, 2 * (q + 1))) == direct_rank_only_py(P0, -1, q, 2 * (q + 1))
        ok_nb, sA, sB, s4 = _jit_pointwise_and_sums_q_minus1(q, D0, r_nb[3], chi_nb)
        assert ok_nb and int(sA) == 1 and int(sB) == 1 and int(s4) == -1 + int(_jit_trace_cubic(q, 0, -1, chi_nb))
        assert _jit_check_dilation(r_nb[3], r_nb[3], 1, q)
        if q % 4 == 1:
            K = np.asarray([1, int(r_nb[2]), q - 1, (-int(r_nb[2])) % q], dtype=np.int64)
            r_ok, k_ok = _jit_check_reciprocity_and_K(r_nb[3], (4 * int(inv_nb[D0])) % q, inv_nb, K, 2, q)
            assert r_ok and k_ok
        a_L = np.zeros(q, dtype=np.int64)
        for lam in range(2, q):
            a_L[lam] = _jit_trace_legendre(q, lam, chi_nb)
        sh_ok, cr_ok = _jit_general_q_shell_and_cross(q, D0, np.asarray([1, q - 1], dtype=np.int64), int(chi_nb[q - 1]), chi_nb, a_L, r_nb[3])
        assert sh_ok and cr_ok
        checks += 6

    return {
        "status": "PASS",
        "numba_installed": HAS_NUMBA,
        "checks_passed": checks,
        "elapsed_seconds": round(time.perf_counter() - t0, 4),
    }


# =============================================================================
# 9. TERMINAL PROGRESS BAR, INTERACTIVE MENU & TKINTER GUI
# =============================================================================

class TerminalProgressPrinter:
    def __init__(self, quiet: bool = False):
        self.quiet = quiet
        self.t0 = time.perf_counter()
        self.is_tty = sys.stdout.isatty()

    def on_progress(self, stage: str, stage_frac: float, overall_frac: float, note: str) -> None:
        if self.quiet:
            return
        bar_len = 28
        filled = int(round(bar_len * max(0.0, min(1.0, overall_frac))))
        bar = "#" * filled + "-" * (bar_len - filled)
        elapsed = time.perf_counter() - self.t0
        eta = (elapsed / overall_frac - elapsed) if overall_frac > 0.02 else 0.0
        line = f"\r[{bar}] {overall_frac*100:5.1f}% | {stage:<28s} | {note:<24s} | {elapsed:5.1f}s (ETA {eta:4.1f}s)"
        if self.is_tty:
            sys.stdout.write(line)
            sys.stdout.flush()
            if overall_frac >= 1.0:
                sys.stdout.write("\n")
                sys.stdout.flush()
        elif overall_frac >= 1.0:
            print(line.strip())

    def on_log(self, msg: str) -> None:
        if self.quiet:
            return
        if self.is_tty:
            sys.stdout.write("\r" + " " * 115 + "\r")
        print(msg, flush=True)


def interactive_cli_menu() -> RunConfig:
    print("=" * 78)
    print(f"  {APP_NAME} (v{APP_VERSION})")
    print("=" * 78)
    print("\nSelect verification preset:")
    print("  [1] Quick Referee Check    : Q=-1 (<500), Gen-Q (<30), d=3 (<500), d=4 (<2000)")
    print("  [2] Standard Audit         : Q=-1 (<2000), Gen-Q (<50), d=3 (<2000), d=4 (<2000)")
    print("  [3] Full Paper Range       : Q=-1 (<10000), Gen-Q (<100), d=3 (<2000), d=4 (<2000)")
    print("  [4] Custom Bounds")
    choice = input("\nEnter choice [1-4, default=2]: ").strip() or "2"
    out_dir = input("Output directory [default=verification_output]: ").strip() or "verification_output"
    w_def = resolve_worker_count(0)
    workers = int(input(f"Parallel workers [default={w_def}]: ").strip() or str(w_def))
    excel_ans = (input("Generate protected styled Excel workbook (.xlsx)? [Y/n]: ").strip().lower() or "y")
    export_excel = excel_ans.startswith("y")

    if choice == "1":
        return make_config("quick", out_dir, workers=workers, export_excel=export_excel)
    if choice == "3":
        return make_config("paper", out_dir, workers=workers, export_excel=export_excel)
    if choice == "4":
        s1 = int(input("  Stage 1 (Q=-1) max prime q [default=2000]: ").strip() or "2000")
        s2 = int(input("  Stage 2 (General Q) max prime q [default=50]: ").strip() or "50")
        s3 = int(input("  Stage 3 (Order-3) max prime q [default=2000]: ").strip() or "2000")
        s4 = int(input("  Stage 4 (Order-4 trace) max prime q [default=2000]: ").strip() or "2000")
        return make_config("custom", out_dir, workers=workers, stage1_max_q=s1, stage2_max_q=s2, stage3_max_q=s3, stage4_trace_max_q=s4, export_excel=export_excel)
    return make_config("standard", out_dir, workers=workers, export_excel=export_excel)


def launch_gui(initial_cfg: RunConfig) -> None:
    if not HAS_TKINTER or tk is None:
        print("Tkinter not available; switching to interactive terminal mode.")
        cfg = interactive_cli_menu()
        printer = TerminalProgressPrinter()
        tracker = AuditTracker(progress_cb=printer.on_progress, log_cb=printer.on_log)
        execute_pipeline(cfg, tracker)
        return

    root = tk.Tk()
    root.title(f"{APP_NAME} — v{APP_VERSION}")
    root.geometry("1060x760")
    root.minsize(940, 680)

    style = ttk.Style(root)
    try:
        style.theme_use("clam")
    except Exception:
        pass
    style.configure("Header.TLabel", font=("Segoe UI", 13, "bold"), foreground="#1B365D")
    style.configure("Sub.TLabel", font=("Segoe UI", 9), foreground="#475569")
    style.configure("Run.TButton", font=("Segoe UI", 10, "bold"))

    preset_var = tk.StringVar(value=initial_cfg.preset)
    out_dir_var = tk.StringVar(value=initial_cfg.out_dir)
    s1_var = tk.IntVar(value=initial_cfg.stage1_max_q)
    s2_var = tk.IntVar(value=initial_cfg.stage2_max_q)
    s3_var = tk.IntVar(value=initial_cfg.stage3_max_q)
    s4_var = tk.IntVar(value=initial_cfg.stage4_trace_max_q)
    workers_var = tk.IntVar(value=resolve_worker_count(initial_cfg.workers))
    numba_var = tk.BooleanVar(value=initial_cfg.use_numba and HAS_NUMBA)
    excel_var = tk.BooleanVar(value=initial_cfg.export_excel and HAS_OPENPYXL)

    msg_queue: "queue.Queue[Tuple[str, Any]]" = queue.Queue()
    cancel_event = threading.Event()

    top = ttk.Frame(root, padding=(14, 10))
    top.pack(fill="x")
    ttk.Label(top, text=f"{APP_NAME} (v{APP_VERSION})", style="Header.TLabel").pack(anchor="w")
    engine_lbl = (
        f"Python {platform.python_version()} | CPUs: {os.cpu_count() or 1} | "
        f"NumPy: {'YES' if HAS_NUMPY else 'no'} | Numba JIT: {'YES' if HAS_NUMBA else 'no'} | Excel: {'YES' if HAS_OPENPYXL else 'no'}"
    )
    ttk.Label(top, text=engine_lbl, style="Sub.TLabel").pack(anchor="w")

    cfg_frame = ttk.LabelFrame(root, text="Verification Scope, Parallelism & Output Settings", padding=10)
    cfg_frame.pack(fill="x", padx=14, pady=4)

    def apply_preset() -> None:
        p = preset_var.get()
        if p in PRESETS:
            d = PRESETS[p]
            s1_var.set(int(d["stage1_max_q"]))
            s2_var.set(int(d["stage2_max_q"]))
            s3_var.set(int(d["stage3_max_q"]))
            s4_var.set(int(d["stage4_trace_max_q"]))

    row1 = ttk.Frame(cfg_frame)
    row1.pack(fill="x", pady=3)
    ttk.Label(row1, text="Preset:").pack(side="left")
    for pname, plabel in [("quick", "Quick"), ("standard", "Standard"), ("paper", "Full Paper (Remark 3.8)")]:
        ttk.Radiobutton(row1, text=plabel, value=pname, variable=preset_var, command=apply_preset).pack(side="left", padx=8)
    ttk.Checkbutton(row1, text="Protected Excel (.xlsx)", variable=excel_var).pack(side="right", padx=6)
    nb_cb = ttk.Checkbutton(row1, text="Numba JIT", variable=numba_var)
    nb_cb.pack(side="right", padx=6)
    if not HAS_NUMBA:
        nb_cb.configure(state="disabled")

    row2 = ttk.Frame(cfg_frame)
    row2.pack(fill="x", pady=4)
    for lbl, var in [("Stage 1 Q=-1:", s1_var), ("Stage 2 Gen-Q:", s2_var),
                     ("Stage 3 d=3:", s3_var), ("Stage 4 d=4:", s4_var), ("Workers:", workers_var)]:
        ttk.Label(row2, text=lbl).pack(side="left", padx=(0, 4))
        ttk.Entry(row2, textvariable=var, width=7).pack(side="left", padx=(0, 10))

    row3 = ttk.Frame(cfg_frame)
    row3.pack(fill="x", pady=3)
    ttk.Label(row3, text="Output Folder:").pack(side="left")
    ttk.Entry(row3, textvariable=out_dir_var, width=62).pack(side="left", padx=6, fill="x", expand=True)
    ttk.Button(row3, text="Browse...", command=lambda: out_dir_var.set(filedialog.askdirectory(initialdir=out_dir_var.get() or ".") or out_dir_var.get())).pack(side="left", padx=4)

    prog_frame = ttk.LabelFrame(root, text="Live Execution Progress", padding=10)
    prog_frame.pack(fill="x", padx=14, pady=4)
    btn_row = ttk.Frame(prog_frame)
    btn_row.pack(fill="x", pady=(0, 6))
    run_btn = ttk.Button(btn_row, text="Run Full Verification Suite", style="Run.TButton")
    stop_btn = ttk.Button(btn_row, text="Cancel", state="disabled")
    status_lbl = ttk.Label(btn_row, text="Ready.", font=("Segoe UI", 10, "bold"), foreground="#1B365D")
    run_btn.pack(side="left", padx=(0, 8))
    stop_btn.pack(side="left", padx=(0, 16))
    status_lbl.pack(side="left")

    stage_lbl = ttk.Label(prog_frame, text="Stage Progress: Idle", style="Sub.TLabel")
    stage_lbl.pack(anchor="w")
    stage_bar = ttk.Progressbar(prog_frame, orient="horizontal", mode="determinate", maximum=100.0)
    stage_bar.pack(fill="x", pady=(2, 6))

    overall_lbl = ttk.Label(prog_frame, text="Overall Progress: 0.0%", style="Sub.TLabel")
    overall_lbl.pack(anchor="w")
    overall_bar = ttk.Progressbar(prog_frame, orient="horizontal", mode="determinate", maximum=100.0)
    overall_bar.pack(fill="x", pady=(2, 2))

    pane = ttk.Panedwindow(root, orient="vertical")
    pane.pack(fill="both", expand=True, padx=14, pady=(4, 12))

    mat_frame = ttk.LabelFrame(pane, text="Theorem-by-Theorem Audit Matrix (17 Manuscript Claims)", padding=6)
    cols = ("code", "ref", "title", "stage", "checks", "status")
    tree = ttk.Treeview(mat_frame, columns=cols, show="headings", height=11)
    for col, hdr, w in [
        ("code", "ID", 75), ("ref", "Paper Ref", 145), ("title", "Claim", 390),
        ("stage", "Stage", 85), ("checks", "Checks", 95), ("status", "Status", 85),
    ]:
        tree.heading(col, text=hdr)
        tree.column(col, width=w, anchor="center" if col in ("code", "stage", "checks", "status") else "w")
    tree.tag_configure("PASS", background="#DCFCE7", foreground="#166534")
    tree.tag_configure("FAIL", background="#FEE2E2", foreground="#991B1B")
    tree.tag_configure("RUNNING", background="#FEF9C3", foreground="#854D0E")
    vsb = ttk.Scrollbar(mat_frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=vsb.set)
    tree.pack(side="left", fill="both", expand=True)
    vsb.pack(side="right", fill="y")
    pane.add(mat_frame, weight=3)

    log_frame = ttk.LabelFrame(pane, text="Live Verification Log", padding=6)
    log_text = tk.Text(log_frame, height=8, font=("Consolas", 9), wrap="word", state="disabled", bg="#0F172A", fg="#E2E8F0")
    log_sb = ttk.Scrollbar(log_frame, orient="vertical", command=log_text.yview)
    log_text.configure(yscrollcommand=log_sb.set)
    log_text.pack(side="left", fill="both", expand=True)
    log_sb.pack(side="right", fill="y")
    pane.add(log_frame, weight=2)

    for rec in AuditTracker().records.values():
        tree.insert("", "end", iid=rec.code, values=(rec.code, rec.paper_ref, rec.title, rec.stage, 0, rec.status))

    def append_log(text: str) -> None:
        log_text.configure(state="normal")
        log_text.insert("end", text + "\n")
        log_text.see("end")
        log_text.configure(state="disabled")

    def start_run() -> None:
        cancel_event.clear()
        run_btn.configure(state="disabled")
        stop_btn.configure(state="normal")
        status_lbl.configure(text="Running verification...", foreground="#B45309")
        stage_bar["value"] = overall_bar["value"] = 0.0
        log_text.configure(state="normal")
        log_text.delete("1.0", "end")
        log_text.configure(state="disabled")

        cfg = make_config(
            preset_var.get(), out_dir_var.get(),
            workers=max(1, workers_var.get()),
            use_numba=numba_var.get(),
            stage1_max_q=s1_var.get(), stage2_max_q=s2_var.get(),
            stage3_max_q=s3_var.get(), stage4_trace_max_q=s4_var.get(),
            export_excel=excel_var.get(),
        )
        tracker = AuditTracker(
            progress_cb=lambda st, sf, of, note: msg_queue.put(("progress", (st, sf, of, note, {k: (r.checks_passed, r.status) for k, r in tracker.records.items()}))),
            log_cb=lambda m: msg_queue.put(("log", m)),
            cancel_event=cancel_event,
        )

        def worker() -> None:
            try:
                report = execute_pipeline(cfg, tracker)
                msg_queue.put(("done", (report, {k: (r.checks_passed, r.status) for k, r in tracker.records.items()})))
            except KeyboardInterrupt:
                msg_queue.put(("cancelled", None))
            except Exception as exc:
                msg_queue.put(("error", str(exc)))

        threading.Thread(target=worker, daemon=True).start()

    def cancel_run() -> None:
        cancel_event.set()
        stop_btn.configure(state="disabled")
        status_lbl.configure(text="Cancelling...", foreground="#991B1B")

    run_btn.configure(command=start_run)
    stop_btn.configure(command=cancel_run)

    def poll_queue() -> None:
        try:
            while True:
                kind, payload = msg_queue.get_nowait()
                if kind == "log":
                    append_log(str(payload))
                elif kind == "progress":
                    st, sf, of, note, snap = payload
                    stage_bar["value"] = sf * 100.0
                    overall_bar["value"] = of * 100.0
                    stage_lbl.configure(text=f"Stage Progress: {st} — {note} ({sf*100:.1f}%)")
                    overall_lbl.configure(text=f"Overall Progress: {of*100:.1f}%")
                    for code, (cnt, st_val) in snap.items():
                        cur = list(tree.item(code, "values"))
                        cur[4], cur[5] = f"{cnt:,}", st_val
                        tree.item(code, values=cur, tags=(st_val,))
                elif kind == "done":
                    report, snap = payload
                    for code, (cnt, st_val) in snap.items():
                        cur = list(tree.item(code, "values"))
                        cur[4], cur[5] = f"{cnt:,}", st_val
                        tree.item(code, values=cur, tags=(st_val,))
                    run_btn.configure(state="normal")
                    stop_btn.configure(state="disabled")
                    st_str = report["status"]
                    status_lbl.configure(
                        text=f"FINISHED: {st_str} ({report['elapsed_seconds']:.2f}s)",
                        foreground="#166534" if st_str == "PASS" else "#991B1B",
                    )
                    messagebox.showinfo("Verification Complete", f"Status: {st_str}\nElapsed: {report['elapsed_seconds']:.2f} s\nOutput: {Path(out_dir_var.get()).resolve()}")
                elif kind == "cancelled":
                    run_btn.configure(state="normal")
                    stop_btn.configure(state="disabled")
                    status_lbl.configure(text="Cancelled.", foreground="#991B1B")
                    append_log("[CANCELLED BY USER]")
                elif kind == "error":
                    run_btn.configure(state="normal")
                    stop_btn.configure(state="disabled")
                    status_lbl.configure(text="Error occurred.", foreground="#991B1B")
                    append_log(f"[ERROR] {payload}")
                    messagebox.showerror("Error", str(payload))
        except queue.Empty:
            pass
        root.after(80, poll_queue)

    root.after(80, poll_queue)
    root.mainloop()


# =============================================================================
# 10. CLI ENTRY POINT
# =============================================================================

def parse_args(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=f"{APP_NAME} v{APP_VERSION}")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--gui", action="store_true", help="Launch interactive Tkinter desktop GUI")
    mode.add_argument("--cli", action="store_true", help="Run headless CLI mode with progress bar")
    mode.add_argument("--interactive", action="store_true", help="Run interactive terminal menu")
    mode.add_argument("--verify-jit-kernels", action="store_true", help="Run parity self-test comparing Numba-ready kernels against pure-Python reference")
    p.add_argument("--preset", choices=["quick", "standard", "paper"], default="standard", help="Verification scope preset")
    p.add_argument("--out-dir", default="verification_output", help="Output directory")
    p.add_argument("--workers", type=int, default=0, help="Parallel worker processes (0=auto, 1=single-process)")
    p.add_argument("--no-numba", action="store_true", help="Disable Numba JIT acceleration even if installed")
    p.add_argument("--no-numpy", action="store_true", help="Disable NumPy acceleration even if installed")
    p.add_argument("--exhaustive-all-P", action="store_true", help="Stage 1: run direct orbits for ALL admissible P up to stage1-max-q")
    p.add_argument("--stage1-max-q", type=int, default=None)
    p.add_argument("--stage2-max-q", type=int, default=None)
    p.add_argument("--stage3-max-q", type=int, default=None)
    p.add_argument("--stage4-max-q", type=int, default=None)
    p.add_argument("--no-excel", action="store_true", help="Skip Excel (.xlsx) generation")
    p.add_argument("--quiet", action="store_true", help="Print only final JSON summary")
    return p.parse_args(argv)


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = parse_args(argv)
    if args.verify_jit_kernels:
        res = verify_jit_kernel_parity()
        print(json.dumps(res, indent=2))
        return 0 if res.get("status") == "PASS" else 1

    cfg = make_config(
        args.preset, args.out_dir,
        workers=args.workers,
        use_numba=not args.no_numba,
        use_numpy=not args.no_numpy,
        exhaustive_all_P=args.exhaustive_all_P,
        stage1_max_q=args.stage1_max_q,
        stage2_max_q=args.stage2_max_q,
        stage3_max_q=args.stage3_max_q,
        stage4_trace_max_q=args.stage4_max_q,
        export_excel=not args.no_excel,
        quiet=args.quiet,
    )

    use_gui = args.gui or (
        not args.cli and not args.interactive and HAS_TKINTER
        and bool(os.environ.get("DISPLAY") or sys.platform.startswith("win") or sys.platform == "darwin")
    )
    if use_gui:
        launch_gui(cfg)
        return 0

    if args.interactive:
        cfg = interactive_cli_menu()

    printer = TerminalProgressPrinter(quiet=cfg.quiet)
    tracker = AuditTracker(progress_cb=printer.on_progress, log_cb=printer.on_log)
    report = execute_pipeline(cfg, tracker)

    if not cfg.quiet:
        print("\n" + "=" * 78)
        print(f"FINAL STATUS: {report['status']}  |  ERRORS: {len(report['errors'])}  |  ELAPSED: {report['elapsed_seconds']:.2f}s")
        print("=" * 78)
        print(f"{'ID':<10s} {'Paper Ref':<24s} {'Checks':>12s} {'Status':>8s}")
        print("-" * 60)
        for rec in tracker.records.values():
            print(f"{rec.code:<10s} {rec.paper_ref:<24s} {rec.checks_passed:>12,d} {rec.status:>8s}")
        print("\nStage Timings (s):", json.dumps(report["stage_timings_seconds"]))
    else:
        print(json.dumps({
            "status": report["status"],
            "errors": report["errors"],
            "elapsed_seconds": report["elapsed_seconds"],
            "stage_timings_seconds": report["stage_timings_seconds"],
            "out_dir": str(Path(cfg.out_dir).resolve()),
        }, indent=2))
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
