# Architectural Security Analysis: SBCL Compile-Time Trust Boundary

**Tracking:** CERT-IL Ref #11265 | MITRE CVE Request ID: 1977672 (`CVE-2026-140755`, `CVE-2026-140756`, `CVE-2026-140757`)  
**Status:** Reconciled — No SBCL Compiler Vulnerabilities Found; CVE Withdrawal Submitted Prior to Publication  
**Audit Report:** [`docs/CVE_EVIDENCE_RECONCILIATION.md`](docs/CVE_EVIDENCE_RECONCILIATION.md)  
**Principle:** Trust but Verify

---

## 1. Executive Summary

This repository documents a security research investigation into the Steel Bank Common Lisp (SBCL) macro expansion phase, including a full pre-publication self-audit.

* **Initial Hypothesis (2025–Early 2026):** Three compile-time mechanisms (`proclaim`, `intern`/`plist`, and `make-package`/`shadow`) appeared to bypass lexical scope isolation, and two fuzzing test cases appeared to trigger compiler crashes.
* **Verification Verdict (June & December 2026):**
  1. **Macro Scope Behavior (`CVE-2026-140757`):** Differential testing across **SBCL 1.4.3**, **SBCL 2.3.2**, **SBCL 2.5.9**, and **SBCL 2.6.10** produced identical results. All three compile-time mechanisms conform to ANSI Common Lisp semantics, where macro functions execute during compilation inside the host Lisp image without a security sandbox.
  2. **Fuzzing Crash Claims (`CVE-2026-140755`, `CVE-2026-140756`):** Code review of `fuzzer/harness.py` revealed a crash-oracle defect that misclassified handled Lisp conditions (`exit code 1`) as native memory or stack crashes. All preserved repository test cases produce zero native crashes.
  3. **Upstream Commits:** Forensic review confirmed that early-2026 commits in `cell.lisp`, `tls.lisp`, and `macros.lisp` addressed separate runtime stability, thread-safety, and independent bug reports (e.g., Eric Marsden, `lp#1490345`), not silent security patches for this research.

**Conclusion:** None of the preserved artifacts in this repository represent security vulnerabilities in SBCL. Withdrawal of all three reserved CVE IDs has been submitted prior to publication (see [`docs/CVE_EVIDENCE_RECONCILIATION.md`](docs/CVE_EVIDENCE_RECONCILIATION.md)).

---

## 2. Architectural Takeaway: Lexical Scope Is Not a Security Sandbox

Common Lisp provides **no security sandbox** between application source code and macro functions executing at compile time.

For engineers accustomed to stricter build isolation models, this can create unexpected supply-chain risk when compiling untrusted third-party Lisp libraries in CI/CD pipelines. Because macros execute arbitrary Lisp code inside the compiler process during `compile-file` or `load`, a malicious third-party macro can modify compilation state or interact with the host build environment without necessarily leaving suspicious logic in the resulting binary.

*(Note: The PoCs in this repository demonstrate compile-time scope and namespace manipulation only; they do not contain a secret-exfiltration payload.)*

---

## 3. Mechanisms Examined (Covered by Retraction)

All three mechanisms demonstrated under `differential_verification/` and `test_cases/` reflect intended ANSI Common Lisp behavior and are included in the CVE withdrawal:

1. **Dynamic Binding Modification (`proclaim`):** Executing `(proclaim '(special ,target))` inside a macro updates the symbol's global proclamation during compilation.
2. **Global Symbol Table Mutation (`intern` / `plist`):** Calling `intern` resolves the symbol object and allows mutating its property list (`plist`).
3. **Package Namespace Manipulation (`make-package` / `shadow`):** Dynamically altering package visibility during macro expansion changes how subsequent symbols are read and resolved.

---

## 4. Documentation & Archive Search Notes

As part of background research, basic keyword checks were run against the SBCL manual index and the `sbcl-devel` SourceForge archive to look for explicit CI/CD supply-chain guidance regarding untrusted compile-time macros:

```bash
curl -s "[https://www.sbcl.org/manual/](https://www.sbcl.org/manual/)" | grep -i "macro.*trust\|trust.*macro\|macro.*security\|compile.*time.*code"

```

```bash
curl -s "[https://sourceforge.net/p/sbcl/mailman/search/?q=proclaim+lexical+scope&mail_list=sbcl-devel](https://sourceforge.net/p/sbcl/mailman/search/?q=proclaim+lexical+scope&mail_list=sbcl-devel)"

```

*Note:* These narrow keyword queries returned no dedicated CI/CD threat-modeling sections for untrusted macros (only standard REPL and flag discussions). Absence of matches from basic keyword searches does not imply lack of community awareness that Common Lisp macros execute arbitrary code at compile time.

---

## 5. Technical Review of Upstream Commits

Differential testing confirmed that upstream commits did not change macro-level scoping behavior. Review of `differential_verification/evidence_artifacts/` and `differential_verification/upstream_source_review/` clarified their actual purpose:

* **Thread-Safety (`src/compiler/x86-64/cell.lisp`):** Wrapping `dynbind`, `unbind`, and `%cas-symbol-global-value` in `pseudo-atomic` with `emit-symbol-write-barrier` ensures concurrency and GC correctness, not macro sandboxing.
* **TLS Indirection (`src/compiler/x86-64/tls.lisp`):** The `#+tls-load-indirect` refactor and `handle_tls_deref_trap` improve runtime Thread-Local Storage handling, not lexical-scope security enforcement.
* **Constant Folding & Declarations (`src/compiler/macros.lisp`, `src/compiler/ir1tran.lisp`):** Independent fixes attributed upstream (e.g., commit `08ef974aa4f` reported by Eric Marsden; commit `45265d0aa46` fixing `lp#1490345`).

---

## 6. Timeline

| Date | Event |
| --- | --- |
| Aug 4, 2025 | Initial report submitted to CERT-IL (#11265) |
| Dec 17, 2025 | Full technical report and PoCs delivered to CERT-IL |
| Jan 13, 2026 | CVE request submitted to MITRE (Request ID: 1977672) |
| Feb 9, 2026 | CERT-IL confirms coordination |
| Feb–Apr 2026 | Upstream SBCL concurrency/TLS maintenance commits (verified unrelated) |
| Apr 2, 2026 | Email sent to `sbcl-bugs` mailing list (placed in moderation queue) |
| May 25, 2026 | Repository made public; differential testing confirms `SBCL 1.4.3` vs `SBCL 2.5.9` parity |
| Dec 2, 2026 | MITRE assigns Reserved IDs: `CVE-2026-140755`, `CVE-2026-140756`, `CVE-2026-140757` |
| Dec 3, 2026 | Pre-publication self-audit completed (`SBCL 2.3.2` & `2.6.10`); crash-oracle defect fixed in `fuzzer/harness.py`; CVE withdrawal submitted to MITRE and CERT-IL |

---

## 7. Repository Structure

* `docs/CVE_EVIDENCE_RECONCILIATION.md` — Authoritative pre-publication audit and retraction record.
* `docs/Vulnerability_Report.md` — Historical initial report (superseded; see top status banner).
* `fuzzer/harness.py` — Updated test harness distinguishing native crashes from Lisp errors and harness errors.
* `differential_verification/vulnerable_baseline/` — Execution trace on legacy `SBCL 1.4.3`.
* `differential_verification/patched_version/` — Execution trace on `SBCL 2.5.9-1.fc41`.
* `differential_verification/evidence_artifacts/` — Historical commit review notes (superseded; see top status banner).
