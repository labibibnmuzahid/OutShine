# Instructions for Muse: publishing the OutShine research

**For the user:** open Muse, attach this file (or give it the link
https://github.com/labibibnmuzahid/OutShine/blob/main/submission/instruction.md), and say which task to do, for example:
"Follow instruction.md, Task B." Muse will stop and ask you before anything is submitted, posted or paid.

---

You are working for the user, **Labib Ibn Muzahid**, the corresponding author of the research described below.
This file says what to publish, where, and which facts to use. If anything you read elsewhere disagrees with
this file, follow this file and tell the user about the difference.

## 0. Ground rules

1. Do only the task the user names. If the user says "publish it" without naming a task, ask which task in
   Section 3 they mean.
2. Use only the facts in Section 1 and the files in Section 2. Do not invent, round or update any number, name,
   affiliation, date or claim.
3. Stop and get the user's explicit approval before you:
   - press a final Submit, Post or Publish button;
   - pay anything or enter payment details;
   - create an account, accept terms, choose a license or sign an agreement for the authors;
   - send an email or message to anyone other than the user.

   Before asking, show the user everything that will be sent: every form field, file and text.
4. Never say that the article is peer reviewed, accepted or published. Its status is "manuscript, not yet peer
   reviewed" until the user tells you otherwise.
5. Submit the manuscript to only one journal at a time. A preprint (Task B) may be posted alongside it.
6. Do not edit the manuscript, code or results. If something needs to change, tell the user what and why.
7. Sign in only to the user's own accounts, with their permission. Never write a password into a chat, a file
   or any form other than the sign-in page.
8. Do not use the IEEE, IEEE Access, Rhodes College or IUBAT logos, and do not tag people or organizations,
   unless the user asks you to.

## 1. Facts to use exactly

**Title:** OutShine: A Similarity-Aware Blockchain Framework for Verifiable Originality and Ownership of
Technology Project Portfolios

**Authors, in this order:**

1. **Labib Ibn Muzahid** (corresponding author)\
   Rhodes College, 2000 North Parkway, Memphis, TN 38112, USA\
   muzli-29@rhodes.edu
2. **Abdullah Al Junayed**\
   Department of Mechanical Engineering, International University of Business Agriculture and Technology
   (IUBAT), 4 Embankment Drive Road, Sector-10, Uttara Model Town, Dhaka 1230, Bangladesh\
   mahin.junayed@iubat.education

If a form splits names into given name and surname, ask the user how to split them. The manuscript treats
"Muzahid" and "Junayed" as the surnames.

**Status:** manuscript, not yet peer reviewed.

**Keywords:** Blockchain, Byzantine quorum, commit–reveal scheme, conformal prediction, copy detection, large
language models, plagiarism detection, smart contracts, software similarity, soulbound token.

**One-sentence summary:** OutShine registers technology projects on a blockchain only after a similarity check
whose false-alarm rate is bounded at every registry size, and its contest window and Byzantine quorums keep
leaked or front-run copies from being registered first.

**Abstract** (copy exactly):

> Students and early-career engineers compete through public project portfolios, but projects are easy to
> copy, and language models rewrite them at no cost. Registries that store cryptographic hashes recognize only
> byte-identical copies. Comparing submissions with registered works is the obvious remedy, but it creates new
> problems: a corrupt reviewer can leak a project to an accomplice before it is registered, and a similarity
> threshold calibrated once produces ever more false accusations as the registry grows. This article presents
> OutShine, a blockchain registry that addresses both problems. Creators commit to a project before they
> disclose it. A contest window and a Byzantine quorum rule guarantee that conflicting works exclude each
> other and that the earlier commitment wins; we prove both properties and verify the protocol with a model
> checker. A similarity oracle pools lexical evidence and behavior-bearing anchors over all files, corrects it
> for chance, and computes a conformal p-value that bounds the false-positive rate at every registry size. On
> 1,500 packages of the Python Package Index, at a target rate of 2%, the oracle flagged 1.4% of independent
> packages on average, where fixed thresholds flagged 18.1%. It detected 83% of 355 programs plagiarized by
> people (Dolos: 42%, JPlag: 19%) and all 21 program modules, but only 31% of 91 news stories, that a language
> model had rewritten. The leak attack succeeded in all 50 trials without the contest window and in none with
> it. A registration costs 364,000 gas. Short excerpts and works stolen before their author commits remain
> open.

**Highlights** (each at most 85 characters):

- Contest window and Byzantine quorums stop copies that leak during review
- Conformal calibration bounds false alarms at every registry size
- Finds 83% of programs plagiarized by people; Dolos finds 42% and JPlag 19%
- On 1,500 PyPI packages, fixed thresholds reach 18% false alarms, OutShine 1.4%
- Protocol is proved and model-checked; a registration costs 364k gas

**Funding:** none. **Competing interests:** none.

**Data and code:** https://github.com/labibibnmuzahid/OutShine. The code is under the MIT license, and the results and figures are under
CC BY 4.0. The manuscript itself has no open license yet; Task B asks the user to choose one.

**Prior work:** the article extends a four-page white paper that the authors wrote as Team NFT Hunters for the
Blockchain Olympiad in September 2024. The user has confirmed that the white paper was never published in a
journal or conference proceedings.

**Use of AI** (give this wherever a form asks): The AI system Claude (Anthropic) was used to write and test the
software, run the experiments, produce the figures and tables, search and check the literature, and draft and
edit the text. The authors have reviewed the entire manuscript and take full responsibility for its content.

## 2. Files

All files are in the public repository https://github.com/labibibnmuzahid/OutShine (branch `main`).

| File | Use | Direct link |
|---|---|---|
| Files for Cluster Computing | Task A | https://github.com/labibibnmuzahid/OutShine/tree/main/submission/cluster-computing |
| Files for Blockchain: Research and Applications | only after a rejection | https://github.com/labibibnmuzahid/OutShine/tree/main/submission/blockchain-research-and-applications |
| Manuscript PDF (19 pages) | Task B | https://raw.githubusercontent.com/labibibnmuzahid/OutShine/main/paper/outshine_ieee_access.pdf |
| Supplementary material, PDF | Task B | https://raw.githubusercontent.com/labibibnmuzahid/OutShine/main/paper/outshine_supplement.pdf |
| Cover letter for IEEE Access, text | fallback only | https://raw.githubusercontent.com/labibibnmuzahid/OutShine/main/submission/cover_letter.txt |
| Cover letter for IEEE Access, PDF | fallback only | https://raw.githubusercontent.com/labibibnmuzahid/OutShine/main/submission/cover_letter.pdf |
| Graphical abstract, PNG (2145 × 744 px) | Task D | https://raw.githubusercontent.com/labibibnmuzahid/OutShine/main/submission/graphical_abstract.png |
| LaTeX source and figures | only if a journal asks for source files | https://github.com/labibibnmuzahid/OutShine/tree/main/paper |
| Whole repository as a ZIP (code, results, figures) | supplementary material | https://github.com/labibibnmuzahid/OutShine/archive/refs/heads/main.zip |
| Journal and fee guide | background for Task A | https://github.com/labibibnmuzahid/OutShine/blob/main/submission/journal_guide.md |

If you cannot open a link, ask the user to upload the file. Do not work from memory or from a summary.

## 3. Tasks

### Task A: submit the manuscript to Cluster Computing (Springer)

Cluster Computing is a hybrid journal. On the subscription route the authors pay nothing. If any page asks for a payment or for a
choice between subscription and open access, stop and ask the user. The user wants the **subscription** route.

First ask the user to confirm each item below, and stop until every one is confirmed:

- Both authors have read, reworked and approved the final manuscript and agree to submit it.
- The statements on the use of AI and on the authors' contributions in the manuscript are correct.
- The manuscript is not under review anywhere else.
- Who to suggest as reviewers, if the form asks. Never invent names.

Then:

1. Read https://github.com/labibibnmuzahid/OutShine/blob/main/submission/cluster-computing/HOW_TO_SUBMIT.md
   and follow its section "Steps". It lists every file to upload.
2. Take the files from the folder `submission/cluster-computing/` of the repository. Use the title, the abstract and the keywords
   printed in `Manuscript.pdf`, not those in Section 1: this journal allows at most 150 words and six keywords.
3. Enter the author contributions and the competing interests in the form, copied from the last page of `Manuscript.pdf`.
4. Show the user the PDF proof that the site builds, and press the final button only after they approve.
5. Report the manuscript number and the date of submission to the user.

### Task B: post a preprint on TechRxiv

TechRxiv (https://www.techrxiv.org) is IEEE's preprint server. A preprint makes the manuscript public under
the license chosen when it is posted.

1. Ask the user which license to use, and confirm that both authors agree to post the preprint. CC BY 4.0
   matches the license of the results and figures.
2. Let the user sign in with their IEEE account (create one only with approval).
3. Submit the manuscript PDF (and the supplementary PDF, if the site accepts one) with the title, abstract, authors, affiliations and keywords from Section 1, the
   chosen license and a link to https://github.com/labibibnmuzahid/OutShine.
4. If IEEE or TechRxiv asks for a notice that the work has been submitted to an IEEE journal, add it as they
   instruct.
5. Show the user everything, post only after approval, and report the TechRxiv link and DOI.

### Task C: get a DOI for the code on Zenodo

1. With the user's approval, sign in at https://zenodo.org using the GitHub account that owns
   `labibibnmuzahid/OutShine`.
2. In Zenodo's GitHub settings, switch on the OutShine repository.
3. On GitHub, create a release with the tag `v1.0.0` and the title "OutShine v1.0.0: code and results for the
   manuscript". Zenodo archives the release and gives it a DOI.
4. Report the DOI to the user. Do not change the repository's files; the authors will add the DOI to the README
   and the article.

### Task D: announce the work on social media

Post only on the platforms the user names, and show each post to the user before posting it. Attach the
graphical abstract with this alt text:

> Diagram of OutShine: a creator commits to a project first, a contest window reveals competing works, a committee compares them and signs, and a contract mints a soulbound token. Results: 0 of 50 leaked copies registered; 1.4% false alarms on average with 400 registered packages; 83% of programs plagiarized by people found.

**Short post** (for X and similar):

> New manuscript: OutShine checks a project for copies before registering it on a blockchain. It found 83% of programs plagiarized by people (Dolos 42%, JPlag 19%), with a bounded false-alarm rate. Code and results: https://github.com/labibibnmuzahid/OutShine

**Long post** (for LinkedIn and Facebook):

> Copying someone's project, rewriting it a little and presenting it as your own is easy, and language models have
> made it effortless. Registries that store only a file's hash cannot tell the difference.
>
> Our manuscript, "OutShine: A Similarity-Aware Blockchain Framework for Verifiable Originality and Ownership of
> Technology Project Portfolios", registers a project only after a similarity check and a committee quorum.
>
> What we found:
> - A corrupt reviewer can leak a project to an accomplice before it is registered. Without protection, the edited
>   copy was registered in all 50 trials; with our contest window and quorum rule, in none.
> - Similarity thresholds go stale. With 400 registered packages, fixed thresholds flagged 18.1% of independent
>   packages on average; ours, which follow the registry, flagged 1.4% (target: 2%).
> - It found 83% of programs that people had plagiarized; Dolos found 42% and JPlag 19%.
>
> The manuscript has not yet been peer reviewed. Code, results and the PDF: https://github.com/labibibnmuzahid/OutShine
>
> Labib Ibn Muzahid (Rhodes College) and Abdullah Al Junayed (IUBAT)

Shorten a post if a platform requires it, but keep every number exactly as written.

## 4. Report back

When a task is finished, or if you stop, tell the user:

- what you submitted or posted, and where;
- every ID, link and DOI you received;
- anything you could not do, and why;
- any question a site asked that this file does not answer.
