# Where to publish OutShine: journal and submission guide

Prepared on 21 December 2026 and updated on 23 December 2026 for Labib Ibn Muzahid (Rhodes College, Memphis, TN, USA) and Abdullah Al Junayed (IUBAT, Dhaka, Bangladesh).

**Check every fee and metric before you submit.** Publishers change article processing charges (APCs) every year, and Clarivate publishes new impact factors each June. The figures below come from publisher pages and journal indexes found in web searches on 21 December 2026. IEEE's own websites (ieeeaccess.ieee.org, open.ieee.org) could not be opened from the build environment, so the IEEE figures are taken from search results. Where sources disagree, this guide says so.

---

## Chosen journal: Cluster Computing (Springer)

The authors chose this journal on 23 December 2026: Springer, Q1 according to an index site, and free for the authors on the subscription route. All files are ready in [`cluster-computing/`](cluster-computing/), and [`HOW_TO_SUBMIT.md`](cluster-computing/HOW_TO_SUBMIT.md) explains every step.

**First fallback: *Blockchain: Research and Applications*** (Elsevier), also free and also ready, in [`blockchain-research-and-applications/`](blockchain-research-and-applications/). Submit there only after a rejection by *Cluster Computing*. The other journals below come after that.

---

## 1. Fallback with a fee: IEEE Access

The white paper does not name a target journal. IEEE Access was the first plan because the white paper uses an IEEE-style layout and because the journal's scope covers every part of the work: cryptography, distributed ledgers, smart contracts and similarity detection. The manuscript in `paper/` already uses the official IEEE Access LaTeX template.

| Item | What was found | Source |
|---|---|---|
| Publishing model | Gold open access, funded by an APC | [IEEE Access APC page](https://ieeeaccess.ieee.org/about/article-processing-charges/) |
| APC | US$2,075 according to IEEE's open-access site (page undated); a third-party page reported US$2,160 in October 2026. Confirm the 2027 price in IEEE's APC list. | [open.ieee.org](https://open.ieee.org/publishing-options/ieee-access/), [IEEE APC list, 30 Jul 2026](https://journals.ieeeauthorcenter.ieee.org/wp-content/uploads/sites/7/2026-07-30-IEEE-Article-Processing-Charges-List.pdf), [manusights](https://manusights.com/blog/ieee-access-apc-open-access) |
| Journal Impact Factor | 3.6 (2024 JCR, released June 2025). The 2025 JCR figure (released June 2026) was not found. | [IEEE Access bibliometrics](https://ieeeaccess.ieee.org/about/bibliometrics/) |
| CiteScore / SJR | 9.0 (2024) / 0.849 | same page; [open.ieee.org](https://open.ieee.org/publishing-options/ieee-access/) |
| Length | No page limit, but the journal strongly recommends fewer than 20 pages. The manuscript has 19 pages including references; details are in a separate supplement. | [IEEE Access APC page](https://ieeeaccess.ieee.org/about/article-processing-charges/) |
| Fee discount | None for this author list. IEEE's Low and Lower-Middle Income Country program gives 25%–50% off the APC, depending on the country, **only if all authors are located in eligible countries**; a paper with any author in a non-eligible country gets no discount. With one author at Rhodes College in the United States, this manuscript does not qualify. | [IEEE LMIC program](https://open.ieee.org/for-authors/ieee-low-and-lower-middle-income-country-open-access-discount-program/) |

### Submission checklist for IEEE Access

1. **Read the whole manuscript and confirm every claim.** Large parts of the text, the software and the experiments were produced with AI assistance. The authors are responsible for all of it.
2. **Check the affiliations and names.** The manuscript lists Labib Ibn Muzahid at Rhodes College, Memphis, TN, USA, without a department, and Abdullah Al Junayed at the Department of Mechanical Engineering, IUBAT. Add a department for Rhodes College if one applies. The running head and the reference to the white paper (reference [19]) use "Muzahid" and "Junayed" as surnames; change them if a surname is longer, for example "Al Junayed".
3. **Check the biographies.** Both authors' biographies and photos are in place. Update them if a degree, a date or a research interest changes before submission.
4. **Add ORCID iDs** for both authors in the submission system.
5. **Code repository: done.** The code is public at https://github.com/labibibnmuzahid/OutShine under the MIT license, with the results and figures under CC BY 4.0. The article's "Data and Code Availability" section and the cover letter link to it. If you can, archive a release on Zenodo to get a DOI.
6. **Upload:**
   - the manuscript PDF (`paper/outshine_ieee_access.pdf`) and the supplementary material (`paper/outshine_supplement.pdf`);
   - the LaTeX source (`outshine_ieee_access.tex`, `refs.bib`, class files, `figures/`);
   - the graphical abstract (`submission/graphical_abstract.png`; resize it if the current guidelines ask for specific dimensions);
   - the cover letter (`submission/cover_letter.pdf`, or paste `cover_letter.txt`);
   - the supplementary archive with code and results.
7. **Disclose prior work and AI use.**
   - The cover letter and reference [19] disclose the Blockchain Olympiad white paper. The corresponding author has confirmed that it was never published in a journal or in conference proceedings.
   - Reference [19] is correct: the corresponding author has confirmed that Labib Ibn Muzahid and Abdullah Al Junayed wrote the white paper. The September 2024 PDF shows a different co-author name. If an editor or reviewer asks about it, explain this openly, and mark any corrected copy of the PDF as corrected.
   - The Acknowledgment discloses the AI use, as IEEE's policy on AI-generated content requires. Do not remove it.
8. **Suggested reviewers, if the system asks.** Choose researchers who work on blockchain registries, plagiarism or code-clone detection, or conformal prediction. Do not suggest anyone with whom either author has a conflict of interest.
9. **Before uploading,** update the date in the cover letter.

   Leave the "VOLUME 4, 2016" footer and the DOI placeholder alone; they come from the official template and IEEE replaces them at publication.

---

## 2. Journals that charge the authors nothing

Checked on 23 December 2026 through web searches of the publishers' own sites. No waiver is needed for any of these, whatever country the authors are in. Look at each journal's fee page once more on the day of submission.

| Fit | Journal | Why it is free | Fit | Speed and selectivity | Ranking | Sources |
|---|---|---|---|---|---|---|
| 1 | **Blockchain: Research and Applications** (Elsevier) | Open access; Zhejiang University Press pays the charge for every accepted article. The list price of US$1,600 appears on the same page; DOAJ lists no charge. | Best: blockchain methods, applications and security | Accepts 13–15%; 85–91 days to a decision after review | Scopus Q1; impact factor 5.6 | [fee page](https://www.sciencedirect.com/journal/blockchain-research-and-applications/publish/open-access-options), [DOAJ](https://doaj.org/toc/2666-9536), [insights](https://www.sciencedirect.com/journal/blockchain-research-and-applications/about/insights) |
| 2 | **Cluster Computing** (Springer) | Hybrid: choose the subscription route after acceptance ("no APC charges apply") | Good: distributed systems. Its 2026 volume contains several papers on Byzantine fault tolerance and blockchain consensus. Lead with the protocol and the scaling results. | Median 25 days to the first decision | Q1 according to an index site; impact factor 5.5 (2025) | [journal](https://link.springer.com/journal/10586), [fees](https://link.springer.com/journal/10586/how-to-publish-with-us), [journalmetrics](https://www.journalmetrics.org/journal/cluster-computing-the-journal-of-networks-software-tools-and-applications) |
| 3 | **Journal of Information Security and Applications** (Elsevier) | Hybrid: no fee on the subscription route | Good: applied security. It does not consider purely formal work, so lead with the attacks and experiments. It does not take resubmissions of recently rejected articles. | Not found | Impact factor 3.7, CiteScore 10.0; quartile not confirmed | [guide](https://www.sciencedirect.com/journal/journal-of-information-security-and-applications/publish/guide-for-authors), [insights](https://www.sciencedirect.com/journal/journal-of-information-security-and-applications/about/insights) |
| 4 | **Software Quality Journal** (Springer) | Hybrid: choose the subscription route | Weaker: needs a new focus on code-copy detection and testing | Median 12 days to the first decision | Scopus Q2; impact factor 2.4 (2025) | [journal](https://link.springer.com/journal/11219), [SCImago](https://www.scimagojr.com/journalsearch.php?q=20013&tip=sid) |
| 5 | **Journal of Universal Computer Science** | No submission or publication fees; financed by universities | Good: it published the original JPlag article (reference [20]) | Accepts fewer than 16% | Q3–Q4, impact factor 1.0; Web of Science and Scopus | [aims](https://www.jucs.org/jucs_info/aims.html), [journal](https://lib.jucs.org/) |

On a hybrid journal's subscription route, readers or their libraries pay. The authors may usually still post the accepted manuscript in a repository, often after an embargo.

**Not suitable, although older lists recommend them:**

- **Computers & Security** excludes cryptology "including blockchains" as a principal component and rejects such papers without review ([guide for authors](https://www.sciencedirect.com/journal/computers-and-security/publish/guide-for-authors)). An earlier version of this guide recommended it by mistake.
- **International Journal of Information Security** ([page](https://link.springer.com/journal/10207)) and **Peer-to-Peer Networking and Applications** ([fees](https://link.springer.com/journal/12083/how-to-publish-with-us), US$4,090) became fully open access on 1 January 2026, so the free route is gone.

### Rules on AI-written text

The article discloses extensive AI use. The publishers differ in what they accept, and this can decide the outcome more than the quartile does.

| Publisher | Rule | Source |
|---|---|---|
| IEEE | AI-generated text, figures and code must be disclosed in the acknowledgment, with the sections and the level of use | [IEEE Author Center](https://journals.ieeeauthorcenter.ieee.org/become-an-ieee-journal-author/publishing-ethics/guidelines-and-policies/submission-and-peer-review-policies/) |
| Springer Nature | Drafting sections from the authors' input is allowed with disclosure; AI that writes the results or the discussion independently is not | [AI use in manuscript preparation](https://www.springernature.com/gp/policies/editorial-policies/ai-manuscript-preparation) |
| Elsevier | Support for the authors' own writing is allowed with a declaration; substantive parts without the authors' own intellectual contribution are not. General-purpose AI image tools must not be used for graphical abstracts. | [policy](https://www.elsevier.com/about/policies-and-standards/generative-ai-policies-for-journals) |

Before a submission to Springer or Elsevier, the authors should therefore rework the text themselves, above all the results, the discussion and the conclusion, and keep the declaration. For Elsevier, leave out the graphical abstract (it is optional) or draw a new one.

---

## 3. Alternatives with a fee

Use these if an open-access fee can be paid by an institution or a funder.

| Journal | Publisher and model | Why it fits | Fee (indicative) | Latest metric found | Sources |
|---|---|---|---|---|---|
| **ACM Distributed Ledger Technologies: Research and Practice** | ACM; open access (ACM announced that its publications would become fully open access from 1 January 2026) | Rigorous distributed-ledger venue; suits the protocol and security analysis | Check ACM's APC page. Bangladesh is on ACM's list of lower-middle-income countries that receive an APC discount. | New journal; no impact factor found | [ACM DLT announcement](https://www.acm.org/media-center/2021/september/dlt-cfp), [ACM country list](https://www.acm.org/publications/policies/lower-middle-income-countries) |
| **IET Blockchain** | IET with Wiley; gold OA (CC BY) | Blockchain systems and applications | Check the APC on Wiley Online Library. Wiley lists Bangladesh for automatic APC waivers (Research4Life) in fully open-access journals. | Not found | [IET Blockchain record](https://oapublishing.mpdl.mpg.de/journals/Record/Wiley-BLC2), [Wiley waivers](https://authorservices-ppd.wiley.com/author-resources/Journal-Authors/open-access/article-publication-charges/waivers-and-discounts.html) |
| **Frontiers in Blockchain** | Frontiers; gold OA | Broad blockchain scope, including smart contracts and "blockchain for good" | About US$1,150 (third-party, undated) | Impact factor 2.4, CiteScore 5.6 (journal site, undated) | [Frontiers in Blockchain](https://www.frontiersin.org/journals/blockchain/about) |
| **Future Internet** | MDPI; gold OA | Internet technologies, including blockchain; fast first decision | About US$1,930 (indicative; MDPI prices in CHF) | Impact factor 3.6 (2024 JCR) | [MDPI Future Internet](https://mdpi.com/journal/futureinternet) |
| **PeerJ Computer Science** | PeerJ; gold OA | Broad computer science; values reproducible software | About US$1,395 (DOAJ) | Impact factor 2.5 (PeerJ site, undated) | [DOAJ](https://www.doaj.org/toc/2376-5992), [PeerJ](https://peerj.com/computer-science/faq-cs) |
| **Array** | Elsevier; gold OA | Broad computer science | About US$1,420–1,680 (indicative) | Not confirmed | [Elsevier OA pricing](https://www.elsevier.com/openaccesspricing) |

How to choose:

- **ACM DLT** reaches the core blockchain community.
- **Future Internet**, **Frontiers in Blockchain** and **PeerJ Computer Science** are faster, broader open-access options.

Each journal has its own template. Moving the manuscript to another one means reformatting it (Elsevier `elsarticle`, ACM `acmart`, MDPI's Word or LaTeX template). The content can stay the same.

---

## 4. Conferences

A conference paper can bring early feedback and visibility. If you publish one first, the journal version must contain substantial new material, cite the conference paper and say so in the cover letter. Never send the same work to a conference and a journal at the same time.

| Conference | Details | Source |
|---|---|---|
| **IEEE ICBC 2027**, 9th IEEE International Conference on Blockchain and Cryptocurrency | Toronto, 31 May to 4 June 2027, per a conference aggregator. Two aggregators disagree on the deadline (3 December 2026 or 14 January 2027). Check the official call; the deadline may already have passed. | [PaperPilot](https://www.getpaperpilot.com/deadlines/icbc-2027.html), [myhuiban](https://www.myhuiban.com/conference/2955?lang=en-us) |
| **ICCIT 2027**, International Conference on Computer and Information Technology (Bangladesh, IEEE Xplore) | ICCIT 2026 was held on 18–20 December 2026 in Cox's Bazar. It had a "Cyber Security, Blockchain & Information Assurance" track, and full papers were due on 31 July 2026. Expect a similar schedule for 2027. | [ICCIT 2026 call for papers](https://iccit.org.bd/2026/call-for-paper/) |

---

## 5. Fees: waivers and discounts

The authors are in two countries: the United States (Rhodes College) and Bangladesh (IUBAT). Some publishers judge eligibility by the corresponding author's country and others by every author's, so check the rule before you choose a journal.

- **LDC status continues until 2029.** On 29 October 2026 the UN General Assembly postponed Bangladesh's graduation from Least Developed Country status by three years, to 24 November 2029. Fee-waiver programs tied to LDC status or to Research4Life eligibility should therefore stay available until then. Check each publisher's current list. Sources: [Prothom Alo](https://en.prothomalo.com/bangladesh/addcsizr3s), [The Financial Express](https://thefinancialexpress.com.bd/economy/bangladeshs-ldc-graduation-deferred-by-three-years).
- **IEEE:** no discount, because one author is in the United States. The discount applies only when every author is in an eligible country (see Section 1).
- **Wiley (including IET journals):** automatic waivers for corresponding authors from listed countries; Bangladesh is on the list. Eligibility follows the corresponding author, who is currently Labib Ibn Muzahid at Rhodes College.
- **ACM:** discounted APCs for authors from listed lower-middle-income countries; Bangladesh is on the list. The subsidized 2026 rate for a journal article is US$1,450, or US$950 if one author is an ACM member ([ACM policy](https://www.acm.org/publications/policies/policy-on-geographic-apc-waivers-and-discounts)). Rates change in 2027.
- **Elsevier:** a waiver or discount requires that *all* authors are in eligible countries, so an author in the United States rules it out ([rule](https://www.elsevier.com/connect/interested-in-publishing-open-access-we-can-help)).
- **Springer Nature:** the corresponding author's country counts. Bangladesh was not found on the 2026 lists ([policy](https://www.springernature.com/gp/open-science/policies/journal-policies/apc-waiver-countries)).
- **MDPI, Frontiers and PeerJ:** each has its own waiver or discount policy. Ask the journal before you submit.
- **Affiliations:** the main affiliation is the institution where most of the work was done; a later or current address is added to it ([Springer Nature and Palgrave rule](https://palgrave.com/cn/editorial-policies/authorship-principles)). State affiliations as they are and never choose one in order to qualify for a waiver.
- **Rhodes College and IUBAT:** ask each library whether the institution has a read-and-publish agreement with any of these publishers, which can cover the whole APC, or a fund that pays open-access fees.

---

## 6. Building on this paper

Section X of the manuscript lists six directions. Each could become a follow-up paper or a student thesis:

1. **Excerpts and patchworks.** A second test for the share of a submission that is covered by *all* registered works together, and one at the level of functions. The present test looks for one source and misses many short excerpts. Suitable venues are software-engineering journals.
2. **Representation learning.** Learned descriptors for code, text and images as further views of the oracle. The calibration stays valid without changes; the open question is whether they add power against rewriting by stronger language models and against translation into another programming language.
3. **Verifiable verdicts.** Zero-knowledge proofs that the similarity test was evaluated correctly, so that the comparison no longer relies on the quorum and creators can keep even the sketches private. This is cryptography-heavy and suits IEEE TIFS, IEEE TDSC or security conferences.
4. **Larger committees.** Accountable aggregate signatures for more than a few dozen verifiers, and committees sampled for each submission with verifiable randomness.
5. **Interoperability.** W3C Verifiable Credentials and DIDs, Software Heritage identifiers, C2PA and Sigstore links.
6. **Field study at IUBAT.** A pilot with real student projects and human review of every flag, measuring plagiarism patterns, reviewer workload, false alarms and deterrence. It needs ethics approval and consent. A user study like this is what reviewers will most likely ask for next.
