#!/usr/bin/env python3
"""
SBCL-LISP Fuzzing Test Harness

This module provides a test harness for systematically testing SBCL-LISP
with various inputs and collecting detailed crash information.

Author: Shay Mordechai
Date: May 2026 (Updated December 2026: Fixed crash oracle classification)
"""

import os
import sys
import subprocess
import json
import time
import signal
from pathlib import Path
from typing import Dict, List, Any


class SBCLTestHarness:
    """
    Test harness for running SBCL tests and collecting detailed results.
    """

    def __init__(self, sbcl_path: str = "sbcl", results_dir: str = "results"):
        """
        Initialize the test harness.

        Args:
            sbcl_path: Path to SBCL executable
            results_dir: Directory to store test results
        """
        self.sbcl_path = sbcl_path
        self.results_dir = Path(results_dir)
        self.results_dir.mkdir(exist_ok=True)

        # Create subdirectories for different types of results
        (self.results_dir / "crashes").mkdir(exist_ok=True)
        (self.results_dir / "lisp_errors").mkdir(exist_ok=True)
        (self.results_dir / "harness_errors").mkdir(exist_ok=True)
        (self.results_dir / "timeouts").mkdir(exist_ok=True)
        (self.results_dir / "successful").mkdir(exist_ok=True)
        (self.results_dir / "logs").mkdir(exist_ok=True)

        self.test_results = []

    def run_single_test(self, test_file: Path, timeout: int = 30) -> Dict[str, Any]:
        """
        Run a single test case with detailed monitoring.

        Args:
            test_file: Path to the test file
            timeout: Timeout in seconds

        Returns:
            Detailed test result dictionary
        """
        result = {
            'test_file': str(test_file),
            'timestamp': time.time(),
            'timeout': timeout,
            'crashed': False,
            'lisp_error': False,
            'harness_error': False,
            'timed_out': False,
            'return_code': None,
            'stdout': '',
            'stderr': '',
            'execution_time': 0,
            'memory_usage': 0,
            'signal': None,
            'core_dump': False
        }

        start_time = time.time()

        try:
            # Prepare the command in non-interactive mode so unhandled conditions exit cleanly
            cmd = [self.sbcl_path, '--noinform', '--non-interactive', '--load', str(test_file)]

            # Run the process
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                preexec_fn=os.setsid if os.name != 'nt' else None
            )

            try:
                stdout, stderr = process.communicate(timeout=timeout)
                result['stdout'] = stdout
                result['stderr'] = stderr
                result['return_code'] = process.returncode

            except subprocess.TimeoutExpired:
                # Kill the process group on timeout
                if os.name != 'nt':
                    os.killpg(os.getpgid(process.pid), signal.SIGTERM)
                else:
                    process.terminate()

                stdout, stderr = process.communicate()
                result['stdout'] = stdout
                result['stderr'] = stderr
                result['timed_out'] = True
                result['return_code'] = -1

        except Exception as e:
            # Record subprocess launch or host OS failures separately from target crashes
            result['harness_error'] = True
            result['stderr'] = str(e)
            result['return_code'] = None

        result['execution_time'] = time.time() - start_time

        # Classify execution outcome accurately (avoid misclassifying Lisp or harness errors as crashes)
        if not result['harness_error'] and not result['timed_out']:
            rc = result['return_code']
            stderr_lower = (result['stderr'] or '').lower()

            # On POSIX systems, negative return codes indicate termination by an OS signal
            fatal_posix_signals = {
                -signal.SIGSEGV,  # Segmentation fault
                -signal.SIGABRT,  # Abort signal
                -signal.SIGBUS,   # Bus error
                -signal.SIGILL,   # Illegal instruction
                -signal.SIGFPE,   # Floating-point exception
            }

            # On Windows, native memory corruption exits with NTSTATUS error codes
            fatal_windows_codes = {
                0xC0000005,  # STATUS_ACCESS_VIOLATION
                0xC00000FD,  # STATUS_STACK_OVERFLOW
                0xC0000409,  # STATUS_STACK_BUFFER_OVERRUN
                0xC000001D,  # STATUS_ILLEGAL_INSTRUCTION
            }

            native_crash_indicators = [
                'segmentation fault',
                'bus error',
                'illegal instruction',
                'fatal error encountered in sbcl',
                'corruption warning in sbcl',
                'ldb monitor',
            ]

            is_fatal_signal = (os.name != 'nt' and rc in fatal_posix_signals)
            is_fatal_win_exception = (
                os.name == 'nt' and rc is not None and (rc & 0xFFFFFFFF) in fatal_windows_codes
            )
            has_native_indicator = any(ind in stderr_lower for ind in native_crash_indicators)

            if is_fatal_signal or is_fatal_win_exception or has_native_indicator:
                result['crashed'] = True
                if is_fatal_signal:
                    result['signal'] = -rc
            elif rc != 0:
                # Standard unhandled Common Lisp condition (exit code 1), not native memory corruption
                result['lisp_error'] = True

        return result

    def save_test_result(self, result: Dict[str, Any]):
        """
        Save test result to appropriate directory and log file.

        Args:
            result: Test result dictionary
        """
        timestamp = time.strftime("%Y%m%d_%H%M%S", time.localtime(result['timestamp']))
        test_name = Path(result['test_file']).stem

        # Determine result category
        if result['crashed']:
            category = "crashes"
        elif result['harness_error']:
            category = "harness_errors"
        elif result['timed_out']:
            category = "timeouts"
        elif result['lisp_error']:
            category = "lisp_errors"
        else:
            category = "successful"

        # Save detailed result as JSON
        result_file = self.results_dir / category / f"{test_name}_{timestamp}.json"
        with open(result_file, 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=2)

        # Save test file copy if it is a native crash or timeout
        if result['crashed'] or result['timed_out']:
            test_copy = self.results_dir / category / f"{test_name}_{timestamp}.lisp"
            if Path(result['test_file']).exists():
                import shutil
                shutil.copy2(result['test_file'], test_copy)

        # Append to main log
        log_file = self.results_dir / "logs" / f"test_log_{time.strftime('%Y%m%d')}.txt"
        with open(log_file, 'a', encoding='utf-8') as f:
            if result['crashed']:
                status = "CRASH"
            elif result['harness_error']:
                status = "HARNESS_ERR"
            elif result['timed_out']:
                status = "TIMEOUT"
            elif result['lisp_error']:
                status = "LISP_ERR"
            else:
                status = "PASS"

            f.write(f"[{timestamp}] {status} - {result['test_file']} "
                    f"(RC: {result['return_code']}, Time: {result['execution_time']:.2f}s)\n")

            if result['stderr']:
                f.write(f"  STDERR: {result['stderr'][:200]}...\n")
            f.write("\n")

    def run_test_suite(self, test_files: List[Path], timeout: int = 30) -> Dict[str, Any]:
        """
        Run a suite of test files.

        Args:
            test_files: List of test file paths
            timeout: Timeout per test in seconds

        Returns:
            Summary statistics
        """
        stats = {
            'total_tests': len(test_files),
            'passed': 0,
            'lisp_errors': 0,
            'harness_errors': 0,
            'crashed': 0,
            'timed_out': 0,
            'start_time': time.time(),
            'end_time': None
        }

        print(f"Running test suite with {len(test_files)} test cases...")
        print(f"Timeout per test: {timeout}s")
        print("-" * 50)

        for i, test_file in enumerate(test_files):
            print(f"Running test {i+1}/{len(test_files)}: {test_file.name}")

            result = self.run_single_test(test_file, timeout)
            self.save_test_result(result)
            self.test_results.append(result)

            # Update statistics
            if result['crashed']:
                stats['crashed'] += 1
                print(f"  CRASHED (RC: {result['return_code']})")
            elif result['harness_error']:
                stats['harness_errors'] += 1
                print("  HARNESS ERROR")
            elif result['timed_out']:
                stats['timed_out'] += 1
                print("  TIMED OUT")
            elif result['lisp_error']:
                stats['lisp_errors'] += 1
                print(f"  LISP ERROR (RC: {result['return_code']})")
            else:
                stats['passed'] += 1
                print("  PASSED")

            # Progress update
            if (i + 1) % 10 == 0:
                print(f"Progress: {i + 1}/{len(test_files)} - "
                      f"Crashed: {stats['crashed']}, Lisp Errors: {stats['lisp_errors']}, "
                      f"Harness Errors: {stats['harness_errors']}, Timeouts: {stats['timed_out']}")

        stats['end_time'] = time.time()

        # Save summary
        summary_file = self.results_dir / "test_summary.json"
        with open(summary_file, 'w', encoding='utf-8') as f:
            json.dump(stats, f, indent=2)

        return stats

    def generate_report(self) -> str:
        """
        Generate a summary report of all test results.

        Returns:
            Report as string
        """
        if not self.test_results:
            return "No test results available."

        total = len(self.test_results)
        crashed = sum(1 for r in self.test_results if r['crashed'])
        harness_errors = sum(1 for r in self.test_results if r['harness_error'])
        lisp_errors = sum(1 for r in self.test_results if r['lisp_error'])
        timed_out = sum(1 for r in self.test_results if r['timed_out'])
        passed = total - crashed - harness_errors - lisp_errors - timed_out

        avg_execution_time = sum(r['execution_time'] for r in self.test_results) / total

        report = f"""
SBCL-LISP Test Harness Report
=============================

Total Tests: {total}
Passed: {passed} ({passed/total*100:.1f}%)
Lisp Errors (Handled): {lisp_errors} ({lisp_errors/total*100:.1f}%)
Harness Errors: {harness_errors} ({harness_errors/total*100:.1f}%)
Native Crashes: {crashed} ({crashed/total*100:.1f}%)
Timed Out: {timed_out} ({timed_out/total*100:.1f}%)

Average Execution Time: {avg_execution_time:.2f}s

Results stored in: {self.results_dir}
"""

        return report


def main():
    """Main entry point for the test harness."""
    import argparse
    import glob

    parser = argparse.ArgumentParser(description="SBCL-LISP Test Harness")
    parser.add_argument("--sbcl-path", default="sbcl", help="Path to SBCL executable")
    parser.add_argument("--results-dir", default="results", help="Results directory")
    parser.add_argument("--test-dir", required=True, help="Directory containing test files")
    parser.add_argument("--timeout", type=int, default=30, help="Timeout per test in seconds")
    parser.add_argument("--pattern", default="*.lisp", help="File pattern to match")

    args = parser.parse_args()

    # Find test files
    test_pattern = str(Path(args.test_dir) / args.pattern)
    test_files = [Path(f) for f in glob.glob(test_pattern)]

    if not test_files:
        print(f"No test files found matching pattern: {test_pattern}")
        sys.exit(1)

    # Initialize harness
    harness = SBCLTestHarness(args.sbcl_path, args.results_dir)

    # Run tests
    harness.run_test_suite(test_files, args.timeout)

    # Generate report
    print(harness.generate_report())


if __name__ == "__main__":
    main()
