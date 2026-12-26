#!/usr/bin/env python3
"""Build and verify P4_问卷端到端验证.zip for StatFlow 5.9."""
import argparse, hashlib, json, shutil, zipfile
from datetime import datetime, timezone
from pathlib import Path

WS = Path(r"D:\StatFlow")
STAGE_ROOT = Path(r"D:\csvbench_work\p4_stage")
PKG_NAME = "P4_问卷端到端验证"
ZIP_PATH = WS / (PKG_NAME + ".zip")


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def copy_tree(src, dst):
    dst.mkdir(parents=True, exist_ok=True)
    for p in sorted(src.rglob("*")):
        if p.is_file():
            rel = p.relative_to(src)
            out = dst / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    args = ap.parse_args()
    if ZIP_PATH.exists() and not args.force:
        raise SystemExit(f"refusing to overwrite existing {ZIP_PATH}; pass --force")
    pkg = STAGE_ROOT / PKG_NAME
    if pkg.exists():
        shutil.rmtree(pkg)
    pkg.mkdir(parents=True)
    # docs
    docs = pkg / "docs"; docs.mkdir()
    shutil.copy2(WS / "StatFlow阶段5.9_产品正式验证.md", docs / "阶段5.9_产品正式验证.md")
    shutil.copy2(WS / "StatFlow阶段5.9_设计与预跑评估.md", docs / "阶段5.9_设计与预跑评估.md")
    shutil.copy2(WS / "statflow" / "design_5_9" / "README.md", docs / "设计文档_5_9.md")
    shutil.copy2(WS / "statflow" / "design_5_9" / "P4_README_交接说明.md", pkg / "README_交接说明.md")
    # inputs
    copy_tree(WS / "statflow" / "evidence_5_9" / "inputs", pkg / "inputs")
    # tools
    tools = pkg / "tools"; tools.mkdir()
    for n in ["gen_survey_scaled.py", "verify_5_9.py", "run_5_9.py", "make_5_9_tables.py"]:
        shutil.copy2(WS / "statflow" / "design_5_9" / "tools" / n, tools / n)
    # formal all
    copy_tree(WS / "statflow" / "evidence_5_9" / "formal", pkg / "formal")
    # pilot excluding product_results canonical gz (already in formal; keep package lean)
    pilot = pkg / "pilot"; pilot.mkdir()
    prep = WS / "statflow" / "evidence_5_9" / "prep"
    for p in sorted(prep.rglob("*")):
        if p.is_file():
            rel = p.relative_to(prep)
            if rel.parts and rel.parts[0] == "product_results":
                continue
            out = pilot / rel
            out.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, out)
    (pilot / "README_说明.md").write_text(
        "本目录为 5.9 预跑（R=1，设计/估时/管线验证）记录，非正式结果。"
        "正式结果以 formal/ 与 docs/阶段5.9_产品正式验证.md 为准。"
        "为控制包体积，预跑的 product_results/*.json.gz 未复制（正式 formal/ 内含 8 份 canonical 全文）。\n",
        encoding="utf-8", newline="\n")
    # hashes
    files = sorted([p for p in pkg.rglob("*") if p.is_file()])
    hashes_dir = pkg / "hashes"; hashes_dir.mkdir()
    lines = []
    for p in files:
        rel = p.relative_to(pkg).as_posix()
        lines.append(f"{sha256_file(p)}  {rel}")
    (hashes_dir / "SHA256SUMS.txt").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    all_files = sorted([p for p in pkg.rglob("*") if p.is_file()])
    # zip
    if ZIP_PATH.exists():
        ZIP_PATH.unlink()
    with zipfile.ZipFile(ZIP_PATH, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in all_files:
            z.write(p, arcname=f"{PKG_NAME}/{p.relative_to(pkg).as_posix()}")
    # verify zip
    with zipfile.ZipFile(ZIP_PATH, "r") as z:
        bad = z.testzip()
        names = z.namelist()
        sums = {}
        with z.open(f"{PKG_NAME}/hashes/SHA256SUMS.txt") as f:
            for line in f.read().decode("utf-8").splitlines():
                h, rel = line.split("  ", 1)
                sums[rel] = h
        mism = []
        for rel, h in sums.items():
            data = z.read(f"{PKG_NAME}/{rel}")
            if hashlib.sha256(data).hexdigest() != h:
                mism.append(rel)
    info = {
        "built_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "zip_path": str(ZIP_PATH), "zip_size_bytes": ZIP_PATH.stat().st_size,
        "zip_sha256": sha256_file(ZIP_PATH), "zip_entries_including_hashes": len(names),
        "payload_files_listed_in_hashes": len(sums), "payload_files_on_disk": len(all_files),
        "zip_testzip": bad, "hash_mismatches": mism,
        "staging": str(pkg),
    }
    (WS / "statflow" / "evidence_5_9" / "p4_build_info.json").write_text(json.dumps(info, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(info, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
