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

**Keywords:** Blockchain, Byzantine fault tolerance, commit–reveal scheme, copy detection, Merkle tree,
plagiarism detection, smart contracts, soulbound token.

**One-sentence summary:** OutShine registers technology projects on a blockchain only after a calibrated
similarity check and a committee quorum, so it catches edited copies that hash-only registries accept, at
measured error rates, and blocks front-running attacks.

**Abstract** (copy exactly):

> Students and early-career engineers increasingly compete through public project portfolios, yet little prevents someone from copying another person's repository, design or report, making superficial changes and presenting the result as original work. Registries that store only a file's cryptographic hash, as earlier blockchain timestamping and copyright systems do, recognize only byte-identical copies. This article presents OutShine, a framework that couples a similarity-aware verification oracle with threshold committee attestations and a non-transferable ownership token on an Ethereum-compatible ledger. A project is committed as a SHA-256 Merkle tree over its files and described by modality-specific sketches: winnowed fingerprints of normalized source code, word shingles for documents and a crop- and mirror-robust perceptual fingerprint for images. Creators register through a salted commit–reveal protocol, and the registry contract accepts a work only with a quorum of committee signatures over its originality verdict. We implemented the system in Python and Solidity, with 56 automated tests, and evaluated it on 3,400 source-code, 3,189 document and 7,600 image queries, calibrating decision thresholds on held-out independent works. At a measured false-positive rate of 0.2%, the code detector flagged 97%–100% of reformatted, renamed and edited copies, whereas exact hashing flagged only verbatim copies. A front-running adversary captured all 200 registrations on a hash-only baseline and none on OutShine. Registration costs about 355,000 gas, and a simulated 31-validator Byzantine fault-tolerant network spanning six regions finalized blocks with a median latency below 0.5 seconds. We also report limitations, notably template-based designs and works stolen before their author registers them.

**Highlights** (each at most 85 characters):

- Similarity-aware registry flags edited copies that hash-only registries accept
- Salted commit-reveal with EIP-712 quorums stopped all 200 front-running attempts
- Code detector flagged 97-100% of edited whole-file copies at 0.2% false positives
- Robust image fingerprint caught at least 99.6% of copies in 14 of 16 photo attacks
- Registration costs 355k gas; simulated 31-validator BFT finality is under 0.5 s

**Funding:** none. **Competing interests:** none.

**Data and code:** https://github.com/labibibnmuzahid/OutShine. The code is under the MIT license, and the results and figures are under
CC BY 4.0. The manuscript itself has no open license yet; Task B asks the user to choose one.

**Prior work:** the article extends a four-page white paper that the authors wrote as Team NFT Hunters for the
Blockchain Olympiad in September 2024. Ask the user to confirm that the white paper was never published in a
journal or conference proceedings before you state this on any form.

**Use of AI** (give this wherever a form asks): The AI system Claude (Anthropic) was used to write and test the
software, run the experiments, produce the figures and tables, search and check the literature, and draft and
edit the text. The authors have reviewed the entire manuscript and take full responsibility for its content.

## 2. Files

All files are in the public repository https://github.com/labibibnmuzahid/OutShine (branch `main`).

| File | Use | Direct link |
|---|---|---|
| Manuscript PDF (22 pages) | the article | https://raw.githubusercontent.com/labibibnmuzahid/OutShine/main/paper/outshine_ieee_access.pdf |
| Cover letter, text to paste | Task A | https://raw.githubusercontent.com/labibibnmuzahid/OutShine/main/submission/cover_letter.txt |
| Cover letter, PDF | Task A | https://raw.githubusercontent.com/labibibnmuzahid/OutShine/main/submission/cover_letter.pdf |
| Graphical abstract, PNG (2145 × 834 px) | Tasks A and D | https://raw.githubusercontent.com/labibibnmuzahid/OutShine/main/submission/graphical_abstract.png |
| LaTeX source and figures | only if a journal asks for source files | https://github.com/labibibnmuzahid/OutShine/tree/main/paper |
| Whole repository as a ZIP (code, results, figures) | supplementary material | https://github.com/labibibnmuzahid/OutShine/archive/refs/heads/main.zip |
| Journal and fee guide | background for Task A | https://github.com/labibibnmuzahid/OutShine/blob/main/submission/journal_guide.md |

If you cannot open a link, ask the user to upload the file. Do not work from memory or from a summary.

## 3. Tasks

### Task A: submit the manuscript to IEEE Access

First ask the user to confirm each item below, and stop until every one is confirmed:

- Both authors have read and approved the final manuscript and agree to submit it.
- The white paper was never published (see Prior work).
- The user accepts the article processing charge: about US$2,075–2,160, charged only if the article is
  accepted. No country discount applies, because one author is in the United States. Check the current fee
  on the journal's website.
- Each author's ORCID iD, if they have one.
- Who to suggest as reviewers, if the form asks. Never invent names.

Then:

1. Go to https://ieeeaccess.ieee.org and follow its link for submitting a manuscript. Let the user sign in, or
   create an account only with their approval.
2. Start a new submission of a regular research article.
3. Enter the title, abstract, keywords, authors and affiliations from Section 1. Make Labib Ibn Muzahid the
   corresponding author.
4. Paste the cover letter from `cover_letter.txt`.
5. Upload the manuscript PDF and the graphical abstract. If the form allows supplementary files, upload the
   repository ZIP. If it asks for LaTeX source, ask the user first: the source still contains comments
   marked TODO about the author biographies.
6. Answer the declarations with Section 1: funding, competing interests, prior work, use of AI and data
   availability.
7. Show the user the summary or PDF proof that the site builds, and press Submit only after they approve.
8. Report the manuscript ID and the date of submission to the user.

### Task B: post a preprint on TechRxiv

TechRxiv (https://www.techrxiv.org) is IEEE's preprint server. A preprint makes the manuscript public under
the license chosen when it is posted.

1. Ask the user which license to use, and confirm that both authors agree to post the preprint. CC BY 4.0
   matches the license of the results and figures.
2. Let the user sign in with their IEEE account (create one only with approval).
3. Submit the manuscript PDF with the title, abstract, authors, affiliations and keywords from Section 1, the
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

> Diagram of OutShine: a project is committed with a SHA-256 Merkle root, checked by a similarity oracle, attested by a committee and registered as a soulbound token. Results: 97–100% of edited code copies flagged at 0.2% false positives; 0 of 200 registrations front-run.

**Short post** (for X and similar):

> New manuscript: OutShine checks a project for copies before registering it on a blockchain, so renamed or reformatted copies can't pass as originals. 97–100% of edited code copies were flagged at 0.2% false positives. Code and results: https://github.com/labibibnmuzahid/OutShine

**Long post** (for LinkedIn and Facebook):

> Copying someone's project, renaming a few files and presenting it as your own is easy, and registries that
> store only a file's hash cannot tell the difference.
>
> Our manuscript, "OutShine: A Similarity-Aware Blockchain Framework for Verifiable Originality and Ownership of
> Technology Project Portfolios", registers a project only after a calibrated similarity check and a committee
> quorum.
>
> What we measured:
> - Code: 97–100% of reformatted, renamed and edited copies flagged at a 0.2% false-positive rate; exact hashing
>   caught only verbatim copies.
> - Front-running: none of 200 registrations stolen, compared with all 200 on a hash-only baseline.
> - Cost: about 355,000 gas per registration; a simulated 31-validator network finalized blocks with a median
>   latency under 0.5 seconds.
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
