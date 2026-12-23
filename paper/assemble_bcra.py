"""Write the version for Blockchain: Research and Applications (Elsevier) from the same parts as assemble.py.

    python paper/make_tables.py && python paper/assemble_bcra.py

The result is a flat LaTeX folder in Elsevier's elsarticle class, ready for upload:
submission/blockchain-research-and-applications/latex_source/
"""

import re
import shutil
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / "submission" / "blockchain-research-and-applications" / "latex_source"
part = lambda name: (HERE / "parts" / name).read_text(encoding="utf-8")
TITLE = ("OutShine: A Similarity-Aware Blockchain Framework for Verifiable Originality and Ownership of Technology Project Portfolios")
KEYWORDS = ["Smart contracts", "Plagiarism detection", "Software similarity", "Conformal prediction", "Byzantine quorum", "Commit--reveal scheme"]   # at most six
AUTHORS = r"""\author[1]{Labib Ibn Muzahid\corref{cor1}}
\ead{muzli-29@rhodes.edu}
\author[2]{Abdullah Al Junayed}
\ead{mahin.junayed@iubat.education}
\cortext[cor1]{Corresponding author}
\affiliation[1]{organization={Rhodes College}, addressline={2000 North Parkway}, city={Memphis}, state={TN}, postcode={38112}, country={USA}}
\affiliation[2]{organization={Department of Mechanical Engineering, International University of Business Agriculture and Technology (IUBAT)}, addressline={4 Embankment Drive Road, Sector-10, Uttara Model Town}, city={Dhaka}, postcode={1230}, country={Bangladesh}}
"""
CLASS = "\\documentclass[preprint,3p,11pt,times,sort&compress]{elsarticle}\n\\usepackage[T1]{fontenc}\n\\usepackage{adjustbox}\n\\usepackage[hidelinks]{hyperref}   % elsarticle-num writes DOIs with \\path, which needs it\n\\setlength{\\belowcaptionskip}{5pt}\n"
STATEMENTS = r"""
\section*{CRediT authorship contribution statement}
\textbf{Labib Ibn Muzahid:} Conceptualization, Methodology, Investigation, Software (initial prototypes), Project administration, Writing -- original draft (white paper). \textbf{Abdullah Al Junayed:} Conceptualization, Writing -- original draft (white paper).

\section*{Declaration of competing interest}
The authors declare that they have no known competing financial interests or personal relationships that could have appeared to influence the work reported in this paper.

\section*{Funding}
This research did not receive any specific grant from funding agencies in the public, commercial, or not-for-profit sectors.

\section*{Data availability}
@DATA@

\section*{Acknowledgments}
The authors thank the organizers of the Blockchain Olympiad, for which the original OutShine white paper was prepared.

\section*{Declaration of generative AI and AI-assisted technologies in the manuscript preparation process}
During the preparation of this work the authors used Claude (Anthropic) in order to write and test the software, the formal specification and the experiment scripts described in Sections~\ref{sec:security}--\ref{sec:eval}; to run the experiments and produce the figures and tables from the resulting data files; to search the literature reviewed in Section~\ref{sec:related} and check the cited references; and to draft and edit the text of all sections, starting from the authors' white paper. After using this tool, the authors reviewed and edited the content as needed and take full responsibility for the content of the published article.

\bibliographystyle{elsarticle-num}
\bibliography{refs}

\end{document}
"""


def one(text, old, new):
    assert text.count(old) == 1, (text.count(old), old[:80])
    return text.replace(old, new)


def common(t: str) -> str:
    """Single-column layout: figures keep their designed size, and wide tables shrink to the text width."""
    t = re.sub(r"\\input\{tables/(\w+)\}", lambda m: (HERE / "tables" / f"{m.group(1)}.tex").read_text(encoding="utf-8").rstrip(), t)
    t = re.sub(r"width=([\d.]*)\\columnwidth", lambda m: f"width={0.56 * float(m.group(1) or 1):.2f}\\textwidth", t)
    t = t.replace("\\begin{tabular}", "\\begin{adjustbox}{max width=\\textwidth}\n\\begin{tabular}").replace("\\end{tabular}", "\\end{tabular}\n\\end{adjustbox}")
    t = t.replace("p{2.15cm}p{6.05cm}", "p{3.0cm}p{11.5cm}")                                # the notation table

    def diagram(m):                                                                          # fonts as designed (10 pt class), then enlarged
        d = m.group(0).replace("\\scriptsize", "\\fontsize{7}{8.4}\\selectfont").replace("\\tiny", "\\fontsize{5}{6}\\selectfont")
        return "\\resizebox{0.72\\textwidth}{!}{%\n" + d + "}"
    t = re.sub(r"\\begin\{tikzpicture\}.*?\\end\{tikzpicture\}", diagram, t, flags=re.S)
    return t.replace("{figures/}", "{./}")


def article() -> str:
    p1, p5 = part("p1_front_intro_related.tex"), part("p5_discussion_conclusion.tex")
    abstract = p1.split("\\begin{abstract}")[1].split("\\end{abstract}")[0].strip()
    macros = p1[p1.index("\\newcommand{\\cmark}"):p1.index("\\begin{document}")]
    packages = "\\usepackage{amsmath,amssymb,amsfonts}\n\\usepackage{algorithm,algorithmic}\n\\usepackage{graphicx,textcomp,booktabs,multirow,makecell,pifont,xcolor,url,array,lineno}\n" \
               "\\usepackage{tikz}\n\\usetikzlibrary{arrows.meta,positioning,calc,fit,backgrounds,shapes.misc,shadows}\n"
    head = CLASS + packages + "\\journal{Blockchain: Research and Applications}\n\n" + macros + "\\begin{document}\n\\begin{frontmatter}\n\\title{" + TITLE + "}\n" + AUTHORS + \
        "\\begin{abstract}\n" + abstract + "\n\\end{abstract}\n\\begin{keyword}\n" + " \\sep ".join(KEYWORDS) + "\n\\end{keyword}\n\\end{frontmatter}\n\\linenumbers\n\n"
    body = p1[p1.index("\\section{Introduction}"):]
    body = one(body, "\\PARstart{P}{roject}", "Project")
    impl = part("p3_security_impl.tex").rstrip() + "\n\nThe software, the formal specification and the experiment scripts were written with the help of the AI system Claude (Anthropic); " \
        "the declaration before the references gives the details.\n"
    end = p5[:p5.index("\\section*{Acknowledgment}")]
    end = one(end, "% keep the heading with the text that follows it\n\\par\\vskip 0pt plus 8\\baselineskip\\penalty-300\\vskip 0pt plus -8\\baselineskip\\relax\n", "")
    data = p5.split("\\section*{Data and Code Availability}")[1].split("\\bibliographystyle")[0].strip()
    return common(head + "\n".join([body, part("p2_model_protocol_oracle.tex"), impl, part("p4_evaluation.tex"), end]) + STATEMENTS.replace("@DATA@", data))


def supplement() -> str:
    t = part("s1_supplement.tex")
    i, j = t.index("\\begin{document}"), t.index("\\maketitle") + len("\\maketitle")
    macros = t[t.index("\\renewcommand{\\thesection}"):i]
    head = CLASS + "\\usepackage{amsmath,amssymb,graphicx,booktabs,array,url,makecell,xcolor}\n\\makeatletter\\def\\ps@pprintTitle{\\let\\@oddfoot\\@empty\\let\\@evenfoot\\@empty}\\makeatother\n" + macros + \
        "\\begin{document}\n\\begin{frontmatter}\n\\title{Supplementary material for ``" + TITLE + "''}\n" + AUTHORS + "\\end{frontmatter}\n"
    return common(head + t[j:]).replace("\\bibliographystyle{IEEEtran}", "\\bibliographystyle{elsarticle-num}")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    texts = {"manuscript.tex": article(), "supplement.tex": supplement()}
    for name, t in texts.items():
        assert not re.search(r"IEEEbiography|PARstart|\\EOD|authorrefmark|@[A-Z]{2,}@", t), name
        (OUT / name).write_text(t, encoding="utf-8")
    for f in sorted(set(re.findall(r"\\includegraphics\[[^]]*\]\{(\w+)\}", "".join(texts.values())))):
        shutil.copy(HERE.parent / "figures" / f"{f}.pdf", OUT / f"{f}.pdf")
    shutil.copy(HERE / "refs.bib", OUT / "refs.bib")
    print("wrote", OUT)
