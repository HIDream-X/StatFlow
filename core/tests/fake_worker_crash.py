#!/usr/bin/env python3
"""Fake worker used ONLY to test abnormal child-process exit handling of StatFlowCli.exe.

Writes a human log line to stderr, emits one incomplete JSON line on stdout, then exits with code 3.
Set STATFLOW_PYTHON_WORKER to this file and run `trial`/`read-records` with engine D/E/F.
"""
import sys

sys.stderr.write("fake_worker_crash: simulated crash\n")
sys.stderr.flush()
sys.stdout.write('{"type":"header","columns":[')  # truncated JSON, no newline
sys.stdout.flush()
sys.exit(3)
