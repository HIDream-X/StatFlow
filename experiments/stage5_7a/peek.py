import json, pathlib, sys
base = pathlib.Path(r"D:\StatFlow\statflow\p1")
for name in ["preview_plain_success","preview_bom_success","preview_scope_limit","preview_duplicate_warning","preview_empty","preview_failure_unclosed_quote","preview_failure_ragged_row","preview_failure_empty_file"]:
    d=json.load(open(base/"expected_results"/(name+".json"),encoding="utf-8"))
    print("=====",name)
    for k in ("operation","status","ok","result_kind","request","input","warnings","error"):
        if k in d: print(" ",k,"=",json.dumps(d[k],ensure_ascii=False))
    if "header" in d: print("  header.cols",len(d["header"]["columns"]),"dups",d["header"]["duplicate_names"],"empty",d["header"]["empty_names"])
    for k in ("scan_complete","data_record_count_total","records_shown"):
        if k in d: print(" ",k,"=",d[k])
print()
for p in sorted((base/"expected_events").glob("*.jsonl")):
    print("=====",p.name)
    for line in p.read_text(encoding="utf-8").splitlines():
        e=json.loads(line)
        print(" ",{k:v for k,v in e.items() if v is not None and k not in ("schema_version","operation","request_id","timestamp_utc")})
