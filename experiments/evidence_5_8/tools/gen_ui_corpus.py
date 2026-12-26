"""Regenerate statflow/src/ui_corpus.inc with all non-ASCII characters used by GUI sources and data."""
from pathlib import Path
root = Path(__file__).resolve().parent.parent
chars = set()
for path in list((root / "src").glob("*.cpp")) + list((root / "src").glob("*.h")):
    chars.update(ch for ch in path.read_text(encoding="utf-8") if ord(ch) > 127)
for path in (root / "data").glob("*.csv"):
    chars.update(ch for ch in path.read_text(encoding="utf-8-sig") if ord(ch) > 127)
text = "".join(sorted(chars))
escaped = text.replace("\\", "\\\\").replace('"', '\\"')
out = ("// Auto-generated UI glyph corpus (all non-ASCII characters used by the GUI sources and data).\n"
       "// Included only by app.cpp; used to build ImGui font glyph ranges.\n"
       'static const char kUiCorpus[] = "' + escaped + '";\n')
(root / "src" / "ui_corpus.inc").write_text(out, encoding="utf-8", newline="\n")
print(len(chars), "chars,", len(out.encode("utf-8")), "bytes")
