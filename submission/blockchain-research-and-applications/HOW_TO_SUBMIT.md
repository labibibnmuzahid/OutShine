# Submitting to *Blockchain: Research and Applications*

> This journal is the **fallback**. The paper goes to *Cluster Computing* first (`../cluster-computing/`). Submit here only after a rejection there, never at the same time.

Everything in this folder is formatted for this journal. Zhejiang University Press pays the publication charge for accepted articles, so the authors pay nothing. Check the [fee page](https://www.sciencedirect.com/journal/blockchain-research-and-applications/publish/open-access-options) once more on the day you submit.

## Before you submit

1. **Rework the text yourselves.** Much of it was drafted with an AI system. [Elsevier's policy](https://www.elsevier.com/about/policies-and-standards/generative-ai-policies-for-journals) allows AI as support with a declaration, but not substantive parts without the authors' own intellectual contribution. Read every section, check every claim, and rewrite at least the results (Section 8), the discussion (Section 9) and the conclusion (Section 11) in your own words.
2. **Make the declarations true.** The AI declaration and the cover letter say that you reviewed and edited the whole text and take full responsibility. Submit only when that is so. If the form asks for the version of the AI tool, state it.
3. **Check the CRediT statement** (author contributions, before the references). Each author confirms the own roles. After step 1, add "Writing -- review & editing" for whoever did it.
4. **Both authors approve** the final PDF.
5. **Update the date** by compiling `Cover_Letter.tex` again on the day you submit.

## What to upload

| File here | Item type in the submission system |
|---|---|
| `Manuscript.pdf` | Manuscript (for review) |
| `latex_source/manuscript.tex`, `manuscript.bbl`, `refs.bib` and the `fig_*.pdf` files | LaTeX source files |
| `Supplementary_Material.pdf` | Supplementary material |
| `Cover_Letter.pdf` | Cover letter |
| `Highlights.docx` | Highlights (five, at most 85 characters each) |
| `Declaration_of_Interest.docx` | Declaration of interest |
| `Author_Biographies.docx` | Only if the journal asks for biographies and photos |

Do **not** upload `../graphical_abstract.png`. A graphical abstract is optional, and Elsevier restricts AI-made ones.

## Steps

1. Open the [journal's page](https://www.sciencedirect.com/journal/blockchain-research-and-applications) and choose "Submit your article". Read the [guide for authors](https://www.sciencedirect.com/journal/blockchain-research-and-applications/publish/guide-for-authors): it could be checked only through web searches when these files were prepared, and no page limit was found.
2. Sign in or create an account as the corresponding author, Labib Ibn Muzahid (muzli-29@rhodes.edu).
3. Choose the article type for full-length research papers.
4. Copy the title, the abstract and the six keywords from `Manuscript.pdf`. Enter both authors in the printed order, with their affiliations.
5. Upload the files in the table.
6. Answer the questions: no funding, no competing interests, data and code at https://github.com/labibibnmuzahid/OutShine, AI use as declared, a preprint version is on GitHub, not under review elsewhere.
7. If reviewers must be suggested, name researchers you do not know personally and have not worked with.
8. Open the PDF that the system builds, check it, and only then approve the submission.

The journal reports an acceptance rate of 13-15%. If it rejects the paper, use the reviews to improve it and go to the next journal in `../journal_guide.md`. Never submit to two journals at the same time.

## Rebuilding the files

```bash
python paper/make_tables.py && python paper/assemble_bcra.py
cd submission/blockchain-research-and-applications/latex_source
latexmk -pdf manuscript.tex supplement.tex
```

The text comes from `paper/parts/`. If you edit `latex_source/manuscript.tex` directly instead, do not run `assemble_bcra.py` again, because it overwrites the file.
