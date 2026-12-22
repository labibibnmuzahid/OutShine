"""Join the manuscript parts into outshine_ieee_access.tex and outshine_supplement.tex.

Run from any directory:  python paper/make_tables.py && python paper/assemble.py
Then build with:         cd paper && latexmk -pdf outshine_ieee_access.tex outshine_supplement.tex
"""

import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
ARTICLE = ["p1_front_intro_related.tex", "p2_model_protocol_oracle.tex", "p3_security_impl.tex", "p4_evaluation.tex",
           "p5_discussion_conclusion.tex"]
SUPPLEMENT = ["s1_supplement.tex"]


def join(parts: list[str], target: str) -> None:
    texts = [(HERE / "parts" / name).read_text(encoding="utf-8") for name in parts]
    if "\\graphicspath" not in texts[0]:
        texts[0] = texts[0].replace("\\usepackage{graphicx}\n", "\\usepackage{graphicx}\n\\graphicspath{{figures/}}\n", 1)
    table = lambda m: (HERE / "tables" / f"{m.group(1)}.tex").read_text(encoding="utf-8").rstrip()
    out = HERE / target
    out.write_text(re.sub(r"\\input\{tables/(\w+)\}", table, "\n".join(texts)), encoding="utf-8")
    left = sorted(set(re.findall(r"@[A-Z]{2,}@", out.read_text(encoding="utf-8"))))
    print("wrote", out, *(["with open placeholders:", *left] if left else []))


if __name__ == "__main__":
    for f in (HERE.parent / "figures").glob("*.pdf"):
        shutil.copy(f, HERE / "figures" / f.name)
    join(ARTICLE, "outshine_ieee_access.tex")
    join(SUPPLEMENT, "outshine_supplement.tex")
