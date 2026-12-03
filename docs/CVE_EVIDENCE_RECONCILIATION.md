# CVE Evidence Reconciliation & Self-Audit Report

**Author:** Shay Mordechai  
**Date:** December 3, 2026  
**Target Software:** Steel Bank Common Lisp (SBCL)  
**Affected Reserved IDs:** `CVE-2026-140755`, `CVE-2026-140756`, `CVE-2026-140757`  
**Status:** Withdrawal Submitted / Rejection Requested Prior to Publication  

---

## 1. Executive Summary

In January 2026, three CVE IDs were requested from MITRE based on initial fuzzing and manual analysis performed on SBCL 2.3.2 (Windows) in July 2025. On December 2, 2026, MITRE assigned three **RESERVED** identifiers (`CVE-2026-140755`, `CVE-2026-140756`, `CVE-2026-140757`).

Prior to requesting public CVE publication, a pre-publication verification and root-cause audit was conducted on native Linux (`x86-64`) across both the reported baseline version (**SBCL 2.3.2**) and the current upstream release (**SBCL 2.6.10**), alongside a code review of the custom fuzzing harness (`fuzzer/harness.py`) and all 18 preserved PoC/exploration test cases in this repository.

This audit determined that **none of the preserved artifacts in this repository demonstrate valid security vulnerabilities in SBCL**:
1. **Two findings (`CVE-2026-140755`, `CVE-2026-140756`)** were false positives caused by a crash-oracle defect in `fuzzer/harness.py` that misclassified handled Common Lisp runtime/syntax conditions (`exit code 1`) as native memory or stack crashes.
2. **One finding (`CVE-2026-140757`)** was re-evaluated via differential testing (and analyzed in the researcher's June 2026 write-up) and confirmed to reflect **intended ANSI Common Lisp semantics**, in which macro functions execute during compilation within the host Lisp image without a security sandbox.
3. **Upstream Git Attribution Review:** Reviewing `differential_verification/upstream_source_review/potential_zero_days_git_history.txt` confirmed that early-2026 compiler commits previously suspected of being silent patches were independent upstream changes (e.g., commit `08ef974aa4f` was explicitly attributed to *Eric Marsden*, and commit `45265d0aa46` resolved Launchpad bug `lp#1490345`).

In accordance with responsible vulnerability research standards, formal withdrawal requests have been submitted to MITRE and Israel National CERT (CERT-IL Ref #11265) prior to CVE publication.

---

## 2. Root Cause of Fuzzing False Positives (Crash Oracle Defect)

During the audit of `fuzzer/harness.py`, the following crash-classification logic was identified:

```python
# Defect in fuzzer/harness.py (original implementation)
if result['return_code'] != 0 and not result['timed_out']:
    result['crashed'] = True

```

### Technical Impact of the Defect

When SBCL runs in batch/non-interactive mode (`--non-interactive` / `--disable-debugger`), **any unhandled Common Lisp condition** (such as a syntax error, unbound variable, or invalid keyword argument) prints a Lisp backtrace and terminates cleanly with **Exit Code `1**`.

Because the test harness treated every non-zero exit code as a native process crash—rather than distinguishing OS-level fatal signals (`SIGSEGV`, `SIGABRT`, `SIGBUS` on POSIX or `0xC0000005` Access Violation on Windows)—invalid PoC inputs generated during fuzzing were falsely archived under `results/crashes/`.

### Platform, Architecture & Preserved Artifact Scope

Original fuzzing runs were executed on Windows (`SBCL 2.3.2`), whereas re-verification was performed on Linux `x86-64` (`SBCL 2.3.2` and `SBCL 2.6.10`). Note that the two historical installers archived under `differential_verification/installers/` (`sbcl-2.3.2-x86-windows-binary.msi` and `sbcl-1.4.3-x86-linux-binary.tar.bz2`) are 32-bit (`x86`) builds. Raw JSON logs from `results/crashes/` and any Windows-specific execution artifacts from July 2025 were not committed to this repository. Among the preserved `.lisp` files in the repository, every file associated with crash claims (`large_variable_test.lisp`, `deep_nesting_stack.lisp`, and the remaining non-zero test cases) terminates with a handled Common Lisp condition (`exit code 1`) at the reader/evaluator layer, whereas the macro-scoping PoCs (`test_poc.lisp`, `dynamic_binding_attack.lisp`, etc.) execute cleanly (`exit code 0`) and demonstrate standard Common Lisp macro semantics.

---

## 3. Per-CVE Technical Reconciliation

### 3.1 `CVE-2026-140756` — Claimed Variable Name Parser Buffer Overflow

* **Original Claim (Jan 2026):** Compiling source code with variable names exceeding 50,000 characters causes a buffer overflow, immediate memory corruption, and process termination.
* **Verification Findings:**
* Executing `test_cases/large_variable_test.lisp` failed identically on both **SBCL 2.3.2** and **SBCL 2.6.10** (Linux) with:
`Unhandled SB-INT:SIMPLE-PROGRAM-ERROR: odd number of &KEY arguments` (Exit Code `1`).
* **Root Cause:** The PoC called `(make-string 50000 #\x)` without the required `:initial-element` keyword argument. The compiler rejected malformed Lisp code cleanly before constructing a long identifier.
* **Corrected Control Tests (verified on SBCL 2.6.10 Linux; not separately re-run on SBCL 2.3.2):**
1. **Macro-Expansion `intern` Path (matching the original PoC's design):** Calling `(intern (make-string N :initial-element #\X))` inside a macro for `N = 50,000` and `N = 500,000` succeeded cleanly with **Exit Code `0**`:
```text
macro-intern 50000 ok: 42
macro-intern 50000 exit: 0
macro-intern 500000 ok: 42
macro-intern 500000 exit: 0

```


2. **Reader / `compile-file` Path:** Generating valid Lisp source files containing 50,000-character and 500,000-character identifiers and running `(compile-file ...)` followed by `(load ...)` succeeded cleanly with **Exit Code `0**` and no memory corruption:
```text
; wrote /tmp/long_ident_500000.fasl
Compiled & loaded 500000 chars: 42
compile-file 500k exit: 0

```






* **Disposition:** **False Positive (Invalid PoC + Oracle Defect). Withdrawal Submitted.**

---

### 3.2 `CVE-2026-140755` — Claimed Macro Expansion Engine Stack Exhaustion

* **Original Claim (Jan 2026):** The macro expansion engine fails to enforce recursion limits, leading to a stack overflow crash (DoS).
* **Verification Findings:**
* Executing `test_cases/deep_nesting_stack.lisp` expanded all 50 levels on both **SBCL 2.3.2** and **SBCL 2.6.10** (Linux) and exited with:
`Unhandled UNBOUND-VARIABLE: The variable DONE is unbound.` (Exit Code `1`).
* **Root Cause:** The PoC's base case evaluated an unquoted symbol `DONE` instead of a literal value. No stack exhaustion occurred; the non-zero exit code was misclassified by `harness.py`.
* **Unbounded Recursion Control Test & Scope Nuance (verified on SBCL 2.6.10 Linux, `--control-stack-size 1`):** SBCL does enforce a recursion limit for local macros (`macrolet`) in `src/compiler/ir1tran.lisp`. For global macros (`defmacro`), testing an actual nested recursive macro `(defmacro inf-macro (x) `(1+ (inf-macro ,x)))` confirmed that SBCL catches control-stack exhaustion via its guard-page condition handler (`SB-KERNEL::CONTROL-STACK-EXHAUSTED`, Exit Code `1`) as a handled Lisp condition rather than suffering uncontrolled memory corruption. Common Lisp macros are Turing-complete compile-time functions, so non-terminating macro expansion is expected resource exhaustion in user code.


* **Disposition:** **False Positive / Expected Behavior. Withdrawal Submitted.**

---

### 3.3 `CVE-2026-140757` — Claimed Lexical Isolation Bypass via Compile-Time Macros

* **Original Claim (Jan 2026):** A crafted Lisp macro using `proclaim` globally alters symbol flags to bypass lexical scope isolation.
* **Scope of Retraction:** This reconciliation applies to **all three compile-time mechanisms** examined across this repository: dynamic binding via `proclaim`, symbol property-list (`plist`) mutation via `intern`, and package namespace manipulation via `make-package` / `shadow`.
* **Verification Findings:**
* Differential testing of `differential_verification/vulnerable_baseline/test_poc.lisp` confirmed identical behavior across legacy **SBCL 1.4.3** (recorded in `differential_verification/vulnerable_baseline/poc_output.txt`), **SBCL 2.3.2**, **SBCL 2.5.9-1.fc41** (recorded in `differential_verification/patched_version/poc_output.txt`), and **SBCL 2.6.10**, producing `Before Attack: PROTECTED_DATA` followed by `After Attack: COMPROMISED` (`exit code 0`), unaffected by upstream thread-safety patches in `cell.lisp` (`dynbind` / `pseudo-atomic`).
* **Architectural Reality:** Under the ANSI Common Lisp specification, macro functions execute during compilation (`macroexpand` / `compile-file`) within the same Lisp image and environment as the compiler. Lexical scope is a language scoping rule rather than a security sandbox isolating build-time macro code.
* **Security Relevance (Non-CVE):** While not a compiler defect, this behavior represents a practical **supply-chain trust boundary**: compiling untrusted third-party Lisp packages in CI/CD pipelines executes their macros with host privileges at build time.


* **Disposition:** **Intended Behavior per ANSI Common Lisp Semantics. Withdrawal Submitted.**

---

## 4. Comprehensive Sweep Across All Repository Test Cases

All 18 `.lisp` files under `test_cases/` and `research/explorations/` were executed on SBCL 2.6.10 (Linux), and the primary PoC files were also executed on SBCL 2.3.2 (Linux). Zero native OS signals (`SIGSEGV`, `SIGABRT`, `SIGBUS`) or memory corruption events occurred; every non-zero exit resulted from handled Lisp conditions (`SIMPLE-PROGRAM-ERROR`, `UNBOUND-VARIABLE`, `UNDEFINED-FUNCTION`, or `INPUT-ERROR-IN-LOAD`).

---

## 5. Lessons Learned & Engineering Remediations

1. **Strict Crash Oracles:** `fuzzer/harness.py` has been updated to separate handled Lisp exceptions (`exit code 1`) and harness execution failures (`harness_error`) from native OS crash signals (`SIGSEGV`, `SIGBUS`, `SIGILL`, `SIGABRT`, or Windows `NTSTATUS` exceptions).
2. **Differential & Specification Verification:** Always test against the exact target baseline, preserve raw crash artifacts/logs, and verify against language specifications before requesting CVE assignment.
3. **Supply-Chain Value Remains Valid:** Although no CVEs apply to SBCL itself, the documented macro execution trust model remains directly applicable to hardening Lisp CI/CD build pipelines.
