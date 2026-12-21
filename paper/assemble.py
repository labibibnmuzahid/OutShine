"""Join the four manuscript parts into outshine_ieee_access.tex.

Run from any directory:  python paper/assemble.py
Then build with:         cd paper && latexmk -pdf outshine_ieee_access.tex
"""

from pathlib import Path

HERE = Path(__file__).resolve().parent
PARTS = [
    "p1_front_intro_related.tex",
    "p2_model_protocol_oracle_network.tex",
    "p3_security_impl_eval.tex",
    "p4_discussion_future_conclusion.tex",
]


def main() -> None:
    texts = [(HERE / "parts" / name).read_text(encoding="utf-8") for name in PARTS]
    if "\\graphicspath" not in texts[0]:
        texts[0] = texts[0].replace(
            "\\usepackage{graphicx}\n", "\\usepackage{graphicx}\n\\graphicspath{{figures/}}\n", 1
        )
    out = HERE / "outshine_ieee_access.tex"
    out.write_text("\n".join(texts), encoding="utf-8")
    print("wrote", out)


if __name__ == "__main__":
    main()
