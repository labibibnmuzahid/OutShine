# Submitting to *Cluster Computing* (Springer)

Everything in this folder is formatted for this journal, in Springer Nature's LaTeX class with the two-column option that the journal recommends. *Cluster Computing* is a hybrid journal. On the subscription route, ["no APC charges apply"](https://link.springer.com/journal/10586/how-to-publish-with-us).

> **After acceptance, choose "subscription publishing".** Springer asks this question only then. If you choose open access, you have to pay an article charge.

## Before you submit

1. **Rework the text yourselves.** Much of it was drafted with an AI system. [Springer Nature's policy](https://www.springernature.com/gp/policies/editorial-policies/ai-manuscript-preparation) allows AI to draft sections from the authors' input, with disclosure. It does not allow AI to write the results or the discussion independently. Read every section, check every claim, and rewrite at least the evaluation (Section 8), the discussion (Section 9) and the conclusion (Section 11) in your own words.
2. **Make the declarations true.** The manuscript and the cover letter say that both authors reviewed and edited the text, approved the final version and take full responsibility. Submit only when that is so. Springer may also ask for the version of the AI tool, the dates and the prompts.
3. **Check the author contributions** (last page). Each author confirms the own part.
4. **Update the date** by compiling `Cover_Letter.tex` again on the day you submit.

## What to upload

| File here | Item type in the submission system |
|---|---|
| `Manuscript.pdf` | Manuscript, compiled PDF |
| all files in `latex_source/` except `supplement.tex` and `supplement.bbl` | LaTeX source files |
| `Supplementary_Information.pdf` | Supplementary information |
| `Cover_Letter.pdf` | Cover letter |
| `Author_Biographies.docx` | **Not now.** The journal asks for biographies and photos with the final version of an accepted paper. |

## Steps

1. Open the [journal's page](https://link.springer.com/journal/10586) and choose "Submit manuscript". Read the [submission guidelines](https://link.springer.com/journal/10586/submission-guidelines): they could be checked only through web searches when these files were prepared, and no page limit was found. The manuscript has 30 pages.
2. Sign in or create an account as the corresponding author, Labib Ibn Muzahid (muzli-29@rhodes.edu).
3. Choose the article type for original research.
4. Copy the title, the abstract (150 words, the maximum) and the six keywords from `Manuscript.pdf`. Enter both authors in the printed order, with their affiliations.
5. **Type the author contributions and the competing interests into the form as well.** The journal publishes only what is entered there. Copy them from the last page of `Manuscript.pdf`.
6. Upload the files in the table.
7. Answer the questions: no funding, no competing interests, data and code at https://github.com/labibibnmuzahid/OutShine, AI use as declared, not under review elsewhere. If asked about preprints, a version is on GitHub.
8. If you want to suggest reviewers, name researchers you do not know personally and have not worked with.
9. Open the PDF that the system builds, check it, and only then approve the submission.

Expect a first decision after about 25 days (median). An early rejection by the editor is common and does not mean that the work is bad. If it is rejected, use the comments to improve the paper and send it to *Blockchain: Research and Applications*; those files are in `../blockchain-research-and-applications/`. **Never submit to both at the same time.**

## Rebuilding the files

```bash
python paper/make_tables.py && python paper/assemble_cluster.py
cd submission/cluster-computing/latex_source
latexmk -pdf manuscript.tex supplement.tex
```

The text comes from `paper/parts/`; the abstract, the passage on ledger latency and the declarations are in `paper/assemble_cluster.py`. If you edit `latex_source/manuscript.tex` directly instead, do not run `assemble_cluster.py` again, because it overwrites the file.
