# Where to publish OutShine: journal and submission guide

Prepared on 21 December 2026 and updated on 22 December 2026 for Labib Ibn Muzahid (Rhodes College, Memphis, TN, USA) and Abdullah Al Junayed (IUBAT, Dhaka, Bangladesh).

**Check every fee and metric before you submit.** Publishers change article processing charges (APCs) every year, and Clarivate publishes new impact factors each June. The figures below come from publisher pages and journal indexes found in web searches on 21 December 2026. IEEE's own websites (ieeeaccess.ieee.org, open.ieee.org) could not be opened from the build environment, so the IEEE figures are taken from search results. Where sources disagree, this guide says so.

---

## 1. First choice: IEEE Access

The white paper does not name a target journal. IEEE Access was chosen because the white paper uses an IEEE-style layout and because the journal's scope covers every part of the work: cryptography, distributed ledgers, smart contracts and similarity detection. The manuscript in `paper/` already uses the official IEEE Access LaTeX template.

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
3. **Complete the biographies.** The photos of both authors are in place, but the two biographies at the end are still short placeholders. IEEE Access articles normally end with a biography and a photo of every author. Each biography should give degrees, the current program and research interests.
4. **Add ORCID iDs** for both authors in the submission system.
5. **Code repository: done.** The code is public at https://github.com/labibibnmuzahid/OutShine under the MIT license, with the results and figures under CC BY 4.0. The article's "Data and Code Availability" section and the cover letter link to it. If you can, archive a release on Zenodo to get a DOI.
6. **Upload:**
   - the manuscript PDF (`paper/outshine_ieee_access.pdf`) and the supplementary material (`paper/outshine_supplement.pdf`);
   - the LaTeX source (`outshine_ieee_access.tex`, `refs.bib`, class files, `figures/`);
   - the graphical abstract (`submission/graphical_abstract.png`; resize it if the current guidelines ask for specific dimensions);
   - the cover letter (`submission/cover_letter.pdf`, or paste `cover_letter.txt`);
   - the supplementary archive with code and results.
7. **Disclose prior work and AI use.**
   - The cover letter and reference [19] disclose the Blockchain Olympiad white paper. Confirm that it was never published in proceedings.
   - Reference [19] names Abdullah Al Junayed as the white paper's co-author, but the September 2024 PDF of the white paper shows a different co-author name. If an editor or reviewer might see that PDF, make the two agree or explain the difference.
   - The Acknowledgment discloses the AI use, as IEEE's policy on AI-generated content requires. Do not remove it.
8. **Suggested reviewers, if the system asks.** Choose researchers who work on blockchain registries, plagiarism or code-clone detection, or conformal prediction. Do not suggest anyone with whom either author has a conflict of interest.
9. **Before uploading:**
   - remove the `TODO` comments in `paper/parts/p5_discussion_conclusion.tex` and `submission/cover_letter.tex`;
   - update the date in the cover letter.

   Leave the "VOLUME 4, 2016" footer and the DOI placeholder alone; they come from the official template and IEEE replaces them at publication.

---

## 2. Alternatives

Use these if IEEE Access rejects the paper, or if you want a more specialized audience. All are peer-reviewed journals indexed in Scopus.

| Journal | Publisher and model | Why it fits | Fee (indicative) | Latest metric found | Sources |
|---|---|---|---|---|---|
| **Blockchain: Research and Applications** | Elsevier with Zhejiang University Press; gold OA | Dedicated blockchain journal; publishes systems and security work | Up to US$1,600 (DOAJ); has a waiver policy | Impact factor reported as 5.6 (2025) by a third-party index; check JCR | [DOAJ](https://doaj.org/toc/2666-9536), [journalmetrics](https://www.journalmetrics.org/journal/blockchain-research-and-applications-2) |
| **ACM Distributed Ledger Technologies: Research and Practice** | ACM; open access (ACM announced that its publications would become fully open access from 1 January 2026) | Rigorous distributed-ledger venue; suits the protocol and security analysis | Check ACM's APC page. Bangladesh is on ACM's list of lower-middle-income countries that receive an APC discount. | New journal; no impact factor found | [ACM DLT announcement](https://www.acm.org/media-center/2021/september/dlt-cfp), [ACM country list](https://www.acm.org/publications/policies/lower-middle-income-countries) |
| **IET Blockchain** | IET with Wiley; gold OA (CC BY) | Blockchain systems and applications | Check the APC on Wiley Online Library. Wiley lists Bangladesh for automatic APC waivers (Research4Life) in fully open-access journals. | Not found | [IET Blockchain record](https://oapublishing.mpdl.mpg.de/journals/Record/Wiley-BLC2), [Wiley waivers](https://authorservices-ppd.wiley.com/author-resources/Journal-Authors/open-access/article-publication-charges/waivers-and-discounts.html) |
| **Frontiers in Blockchain** | Frontiers; gold OA | Broad blockchain scope, including smart contracts and "blockchain for good" | About US$1,150 (third-party, undated) | Impact factor 2.4, CiteScore 5.6 (journal site, undated) | [Frontiers in Blockchain](https://www.frontiersin.org/journals/blockchain/about) |
| **Future Internet** | MDPI; gold OA | Internet technologies, including blockchain; fast first decision | About US$1,930 (indicative; MDPI prices in CHF) | Impact factor 3.6 (2024 JCR) | [MDPI Future Internet](https://mdpi.com/journal/futureinternet) |
| **Computers & Security** | Elsevier; hybrid (free to publish on the subscription route) | Security audience; emphasize the leak attack, quorum intersection, poisoning and the bounded error rate | Free on the subscription route, or US$3,190 for open access | Sources disagree (4.8 to 6.8); check JCR | [Elsevier](https://www.elsevier.com/journals/personal//0167-4048) |
| **PeerJ Computer Science** | PeerJ; gold OA | Broad computer science; values reproducible software | About US$1,395 (DOAJ) | Impact factor 2.5 (PeerJ site, undated) | [DOAJ](https://www.doaj.org/toc/2376-5992), [PeerJ](https://peerj.com/computer-science/faq-cs) |
| **Array** | Elsevier; gold OA | Broad computer science | About US$1,420–1,680 (indicative) | Not confirmed | [Elsevier OA pricing](https://www.elsevier.com/openaccesspricing) |

How to choose:

- **Computers & Security** is the strongest security venue in the list and can be published in without a fee. The second version of the manuscript, with its proofs, model checking and protocol attacks, fits this venue much better than the first one did. Before submitting there, consider adding an attacker who optimizes edits against the detector.
- **ACM DLT** and **Blockchain: Research and Applications** reach the core blockchain community.
- **Future Internet**, **Frontiers in Blockchain** and **PeerJ Computer Science** are faster, broader open-access options.

Each journal has its own template. Moving the manuscript to another one means reformatting it (Elsevier `elsarticle`, ACM `acmart`, MDPI's Word or LaTeX template). The content can stay the same.

---

## 3. Conferences

A conference paper can bring early feedback and visibility. If you publish one first, the journal version must contain substantial new material, cite the conference paper and say so in the cover letter. Never send the same work to a conference and a journal at the same time.

| Conference | Details | Source |
|---|---|---|
| **IEEE ICBC 2027**, 9th IEEE International Conference on Blockchain and Cryptocurrency | Toronto, 31 May to 4 June 2027, per a conference aggregator. Two aggregators disagree on the deadline (3 December 2026 or 14 January 2027). Check the official call; the deadline may already have passed. | [PaperPilot](https://www.getpaperpilot.com/deadlines/icbc-2027.html), [myhuiban](https://www.myhuiban.com/conference/2955?lang=en-us) |
| **ICCIT 2027**, International Conference on Computer and Information Technology (Bangladesh, IEEE Xplore) | ICCIT 2026 was held on 18–20 December 2026 in Cox's Bazar. It had a "Cyber Security, Blockchain & Information Assurance" track, and full papers were due on 31 July 2026. Expect a similar schedule for 2027. | [ICCIT 2026 call for papers](https://iccit.org.bd/2026/call-for-paper/) |

---

## 4. Fees: waivers and discounts

The authors are in two countries: the United States (Rhodes College) and Bangladesh (IUBAT). Some publishers judge eligibility by the corresponding author's country and others by every author's, so check the rule before you choose a journal.

- **LDC status continues until 2029.** On 29 October 2026 the UN General Assembly postponed Bangladesh's graduation from Least Developed Country status by three years, to 24 November 2029. Fee-waiver programs tied to LDC status or to Research4Life eligibility should therefore stay available until then. Check each publisher's current list. Sources: [Prothom Alo](https://en.prothomalo.com/bangladesh/addcsizr3s), [The Financial Express](https://thefinancialexpress.com.bd/economy/bangladeshs-ldc-graduation-deferred-by-three-years).
- **IEEE:** no discount, because one author is in the United States. The discount applies only when every author is in an eligible country (see Section 1).
- **Wiley (including IET journals):** automatic waivers for corresponding authors from listed countries; Bangladesh is on the list. Eligibility follows the corresponding author, who is currently Labib Ibn Muzahid at Rhodes College.
- **ACM:** discounted APCs for authors from listed lower-middle-income countries; Bangladesh is on the list. Ask ACM whether the discount applies when only one author is in such a country.
- **Elsevier, MDPI, Frontiers and PeerJ:** each has its own waiver or discount policy. Ask the journal before you submit.
- **Rhodes College and IUBAT:** ask each library whether the institution has a read-and-publish agreement with any of these publishers, which can cover the whole APC, or a fund that pays open-access fees.

---

## 5. Building on this paper

Section X of the manuscript lists six directions. Each could become a follow-up paper or a student thesis:

1. **Excerpts and patchworks.** A second test for the share of a submission that is covered by *all* registered works together, and one at the level of functions. The present test looks for one source and misses many short excerpts. Suitable venues are software-engineering journals.
2. **Representation learning.** Learned descriptors for code, text and images as further views of the oracle. The calibration stays valid without changes; the open question is whether they add power against rewriting by stronger language models and against translation into another programming language.
3. **Verifiable verdicts.** Zero-knowledge proofs that the similarity test was evaluated correctly, so that the comparison no longer relies on the quorum and creators can keep even the sketches private. This is cryptography-heavy and suits IEEE TIFS, IEEE TDSC or security conferences.
4. **Larger committees.** Accountable aggregate signatures for more than a few dozen verifiers, and committees sampled for each submission with verifiable randomness.
5. **Interoperability.** W3C Verifiable Credentials and DIDs, Software Heritage identifiers, C2PA and Sigstore links.
6. **Field study at IUBAT.** A pilot with real student projects and human review of every flag, measuring plagiarism patterns, reviewer workload, false alarms and deterrence. It needs ethics approval and consent. A user study like this is what reviewers will most likely ask for next.
