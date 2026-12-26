import json, sys, csv
import pandas as pd
base = r"D:\StatFlow\statflow\p1"
golden = json.load(open(base + r"\expected_results\preview_success.json", encoding="utf-8"))
exp = [[f["raw"] for f in r["fields"]] for r in golden["records"]]
print("pandas", pd.__version__)
df = pd.read_csv(base + r"\fixtures\acceptance\acceptance.csv", engine="c", dtype=str,
                 keep_default_na=False, na_filter=False, skip_blank_lines=False,
                 encoding="utf-8-sig")
rows = df.values.tolist()
print("cols", list(df.columns))
ok = True
for i, r in enumerate(rows):
    if [str(x) for x in r] != exp[i]:
        ok = False
        print("MISMATCH row", i + 1, [str(x) for x in r], "!=", exp[i])
print("acceptance pandas equal:", ok, "n=", len(rows))
# bom
df2 = pd.read_csv(base + r"\fixtures\acceptance\acceptance_bom.csv", engine="c", dtype=str,
                  keep_default_na=False, na_filter=False, skip_blank_lines=False,
                  encoding="utf-8-sig")
print("bom cols", list(df2.columns), "rows", len(df2))
# plain
df3 = pd.read_csv(base + r"\fixtures\acceptance\acceptance_plain.csv", engine="c", dtype=str,
                  keep_default_na=False, na_filter=False, skip_blank_lines=False,
                  encoding="utf-8-sig")
print("plain n", len(df3), "first", df3.values.tolist()[0])
# chunks
it = pd.read_csv(base + r"\fixtures\acceptance\acceptance.csv", engine="c", dtype=str,
                 keep_default_na=False, na_filter=False, skip_blank_lines=False,
                 encoding="utf-8-sig", chunksize=2)
chunks = [c.values.tolist() for c in it]
print("chunks", [len(c) for c in chunks])
# header only
try:
    df4 = pd.read_csv(base + r"\fixtures\empty\header_only.csv", engine="c", dtype=str,
                      keep_default_na=False, na_filter=False, skip_blank_lines=False,
                      encoding="utf-8-sig")
    print("header_only cols", list(df4.columns), "rows", len(df4))
except Exception as e:
    print("header_only exc", type(e).__name__, e)
# header only chunks
try:
    it = pd.read_csv(base + r"\fixtures\empty\header_only.csv", engine="c", dtype=str,
                     keep_default_na=False, na_filter=False, skip_blank_lines=False,
                     encoding="utf-8-sig", chunksize=50000)
    got = list(it)
    print("header_only chunks", len(got))
except Exception as e:
    print("header_only chunks exc", type(e).__name__, e)
# empty file
try:
    pd.read_csv(base + r"\fixtures\invalid\empty_file.csv", engine="c", dtype=str,
                keep_default_na=False, na_filter=False, skip_blank_lines=False, encoding="utf-8-sig")
except Exception as e:
    print("empty exc", type(e).__name__, str(e)[:80])
# duplicate columns
df5 = pd.read_csv(base + r"\fixtures\boundaries\duplicate_columns.csv", engine="c", dtype=str,
                  keep_default_na=False, na_filter=False, skip_blank_lines=False, encoding="utf-8-sig")
print("dup cols", list(df5.columns), "row0", df5.values.tolist()[0])
# unclosed quote
try:
    df6 = pd.read_csv(base + r"\fixtures\invalid\unclosed_quote.csv", engine="c", dtype=str,
                      keep_default_na=False, na_filter=False, skip_blank_lines=False, encoding="utf-8-sig")
    print("unclosed cols", list(df6.columns), "rows", df6.values.tolist())
except Exception as e:
    print("unclosed exc", type(e).__name__, str(e)[:120])
# sim 500
df7 = pd.read_csv(base + r"\fixtures\simulated\ai_survey_500.csv", engine="c", dtype=str,
                  keep_default_na=False, na_filter=False, skip_blank_lines=False, encoding="utf-8-sig")
print("sim rows", len(df7), "cols", len(df7.columns), "first2", df7.values.tolist()[0][:3], df7.values.tolist()[6][7][:30])
