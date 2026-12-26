#!/usr/bin/env python3
"""Deterministic CsvBench data generator (gen-v1, protocol docs/protocol.md section 3).

Generates a UTF-8 (no BOM), comma-separated, LF-terminated CSV and writes/updates a
dataset entry in a manifest JSON. Standard answers and content hashes are computed
from the logical records BEFORE each record is written to the file; the CSV file is
never re-read to derive the answer. Streaming keeps memory bounded for large pilot/formal files.
"""
import argparse
import csv
import hashlib
import json
import random
import struct
import sys
from pathlib import Path

HEADER = ["id", "name", "region", "amount", "note"]
POOL = ["YN", "XZ", "SC", "GD", "ZJ", "BJ", "SH"]
SCHEMA = "csvbench-v1"


def iter_logical_rows(data_type: str, rows: int, seed: int):
    rng = random.Random(seed)
    for i in range(rows):
        rid = i + 1
        name = f"user_{rng.randrange(10000):04d}"
        region = rng.choice(POOL)
        amount = rng.randrange(-1000, 1001)
        base = f"note_{rng.randrange(100000):05d}"
        if data_type == "plain":
            note = base
        elif data_type == "quoted":
            note = f'{base}, tag "q{i % 100:02d}"'
        else:
            note = f'{base}\nline two {i % 97:02d}, "m{i % 23:02d}"'
        # yield the logical record together with its numeric amount for streaming stats
        yield [str(rid), name, region, str(amount), note], amount


def content_hash_update(h, rec):
    h.update(struct.pack("<Q", len(rec)))
    for field in rec:
        b = field.encode("utf-8")
        h.update(struct.pack("<Q", len(b)))
        h.update(b)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-type", required=True, choices=["plain", "quoted", "multiline"])
    ap.add_argument("--rows", required=True, type=int)
    ap.add_argument("--seed", required=True, type=int)
    ap.add_argument("--out", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--dataset-id", default=None)
    ap.add_argument("--sample-only", action="store_true")
    args = ap.parse_args()
    if args.rows < 0:
        print("rows must be >= 0", file=sys.stderr)
        return 2
    out_path = Path(args.out).resolve()
    manifest_path = Path(args.manifest).resolve()
    dataset_id = args.dataset_id or f"{args.data_type}_{args.rows}_{args.seed}"

    h = hashlib.sha256()
    total_sum = 0
    min_val = None
    max_val = None
    count = 0
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=",", quotechar='"', doublequote=True, quoting=csv.QUOTE_MINIMAL,
                       lineterminator="\n", escapechar=None)
        w.writerow(HEADER)
        for rec, amount in iter_logical_rows(args.data_type, args.rows, args.seed):
            # logical record is complete before writing; answer/hash derive from it, not from disk
            content_hash_update(h, rec)
            total_sum += amount
            if min_val is None or amount < min_val:
                min_val = amount
            if max_val is None or amount > max_val:
                max_val = amount
            count += 1
            w.writerow(rec)

    # file fingerprint: stream-read file in chunks (no full file in memory)
    fh = hashlib.sha256()
    file_size = 0
    with open(out_path, "rb") as bf:
        while True:
            chunk = bf.read(1024 * 1024)
            if not chunk:
                break
            file_size += len(chunk)
            fh.update(chunk)
    file_sha = fh.hexdigest()

    ans = {
        "row_count": count,
        "column_count": 5,
        "sum": total_sum,
        "min": min_val,
        "max": max_val,
        "mean": (total_sum / count) if count else None,
        "content_sha256": h.hexdigest(),
    }

    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("schema_version") != SCHEMA:
            print(f"unsupported manifest schema_version: {manifest.get('schema_version')}", file=sys.stderr)
            return 5
        if not isinstance(manifest.get("datasets"), list):
            print("manifest missing datasets array", file=sys.stderr)
            return 4
    else:
        manifest = {"schema_version": SCHEMA, "sample_only": bool(args.sample_only), "datasets": []}
    if args.sample_only:
        manifest["sample_only"] = True

    try:
        rel = out_path.relative_to(manifest_path.parent).as_posix()
    except ValueError:
        import os
        rel = os.path.relpath(out_path, manifest_path.parent).replace("\\", "/")

    entry = {
        "dataset_id": dataset_id,
        "sample_only": bool(args.sample_only),
        "data_type": args.data_type,
        "path": rel,
        "encoding": "UTF-8",
        "bom": False,
        "delimiter": ",",
        "quote": "\"",
        "line_ending": "LF",
        "header": HEADER,
        "generator_version": "gen-v1",
        "seed": args.seed,
        "params": {"rows": args.rows},
        "row_count": ans["row_count"],
        "column_count": ans["column_count"],
        "file_size_bytes": file_size,
        "file_sha256": file_sha,
        "standard_answer": ans,
    }
    replaced = False
    for i, d in enumerate(manifest["datasets"]):
        if d.get("dataset_id") == dataset_id:
            manifest["datasets"][i] = entry
            replaced = True
            break
    if not replaced:
        manifest["datasets"].append(entry)
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    summary = {"dataset_id": dataset_id, "data_type": args.data_type, "file_size_bytes": file_size,
               "file_sha256": file_sha, "standard_answer": ans, "path": rel, "manifest": str(manifest_path)}
    print(json.dumps(summary, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    sys.exit(main())
