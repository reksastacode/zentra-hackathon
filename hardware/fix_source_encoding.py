from pathlib import Path

p = Path(__file__).with_name("generate_stage1_docs.py")
s = p.read_text(encoding="utf-8").lstrip("\ufeff")
repl = {
    "\u00e2\u20ac\u201d": "\u2014",   # em dash mojibake
    "\u00e2\u20ac\u201c": "\u2014",   # en dash mojibake -> em dash
    "\u00e2\u20ac\u00a2": "\u2022",   # bullet mojibake
    "\u00c3\u2014": "\u00d7",         # multiplication sign mojibake
    "\u00c2\u00b5": "\u00b5",         # micro sign mojibake
    "\u00ce\u00a9": "\u03a9",         # omega mojibake
}
for bad, good in repl.items():
    s = s.replace(bad, good)
p.write_text(s, encoding="utf-8", newline="\n")
print("fixed; non-ascii codepoints:", sorted({hex(ord(c)) for c in s if ord(c) > 127}))
