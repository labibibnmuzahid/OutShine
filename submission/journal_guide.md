# Where to publish OutShine: journal and submission guide

Prepared on 21 December 2026 for Labib Ibn Muzahid and Sami Ibn Shafi (IUBAT).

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
| Fee discount for Bangladesh | IEEE's Low and Lower-Middle Income Country program gives 25%–50% off the APC, depending on the country, **if all authors are located in eligible countries**. Bangladesh is a lower-middle-income economy in the World Bank classification that IEEE uses. Check its exact group in IEEE's 2026 country list. | [IEEE LMIC program](https://open.ieee.org/for-authors/ieee-low-and-lower-middle-income-country-open-access-discount-program/) |

### Submission checklist for IEEE Access

1. **Read the whole manuscript and confirm every claim.** Large parts of the text, the software and the experiments were produced with AI assistance. The authors are responsible for all of it.
2. **Check the affiliation.** The manuscript lists both authors at the Department of Computer Science and Engineering, IUBAT. The department was assumed. Correct it if it is wrong.
3. **Complete the biographies and photos.** The two biographies at the end are short placeholders without photos. IEEE Access articles normally end with a biography and a photo of every author. Each biography should give degrees, the current program and research interests.
4. **Add ORCID iDs** for both authors in the submission system.
5. **Create a public code repository** (GitHub or Zenodo). Put its URL in the "Data and Code Availability" section, and archive a release with a DOI if you can.
6. **Upload:**
   - the manuscript PDF;
   - the LaTeX source (`outshine_ieee_access.tex`, `refs.bib`, class files, `figures/`);
   - the graphical abstract (`submission/graphical_abstract.png`; resize it if the current guidelines ask for specific dimensions);
   - the cover letter (`submission/cover_letter.pdf`, or paste `cover_letter.txt`);
   - the supplementary archive with code and results.
7. **Disclose prior work and AI use.**
   - The cover letter and reference [21] disclose the Blockchain Olympiad white paper. Confirm that it was never published in proceedings.
   - The Acknowledgment discloses the AI use, as IEEE's policy on AI-generated content requires. Do not remove it.
8. **Suggested reviewers, if the system asks.** Choose researchers who work on blockchain timestamping or registries, code-clone detection, or perceptual hashing. Do not suggest anyone with whom either author has a conflict of interest.
9. **Before uploading:**
   - remove the `TODO` comments in `paper/parts/p4_discussion_future_conclusion.tex` and `submission/cover_letter.tex`;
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
| **Computers & Security** | Elsevier; hybrid (free to publish on the subscription route) | Security audience; emphasize front-running, committee capture and calibrated error rates | Free on the subscription route, or US$3,190 for open access | Sources disagree (4.8 to 6.8); check JCR | [Elsevier](https://www.elsevier.com/journals/personal//0167-4048) |
| **PeerJ Computer Science** | PeerJ; gold OA | Broad computer science; values reproducible software | About US$1,395 (DOAJ) | Impact factor 2.5 (PeerJ site, undated) | [DOAJ](https://www.doaj.org/toc/2376-5992), [PeerJ](https://peerj.com/computer-science/faq-cs) |
| **Array** | Elsevier; gold OA | Broad computer science | About US$1,420–1,680 (indicative) | Not confirmed | [Elsevier OA pricing](https://www.elsevier.com/openaccesspricing) |

How to choose:

- **Computers & Security** is the strongest security venue in the list and can be published in without a fee. It expects a deeper security evaluation. Before submitting there, expand Section VII and add an adversarial evaluation of the oracle, for example an attacker who optimizes edits against the detector.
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

## 4. Fees: waivers and discounts for authors in Bangladesh

- **LDC status continues until 2029.** On 29 October 2026 the UN General Assembly postponed Bangladesh's graduation from Least Developed Country status by three years, to 24 November 2029. Fee-waiver programs tied to LDC status or to Research4Life eligibility should therefore stay available until then. Check each publisher's current list. Sources: [Prothom Alo](https://en.prothomalo.com/bangladesh/addcsizr3s), [The Financial Express](https://thefinancialexpress.com.bd/economy/bangladeshs-ldc-graduation-deferred-by-three-years).
- **IEEE:** 25%–50% APC discount when all authors are in eligible lower-middle-income countries (see Section 1).
- **Wiley (including IET journals):** automatic waivers for corresponding authors from listed countries; Bangladesh is on the list.
- **ACM:** discounted APCs for authors from listed lower-middle-income countries; Bangladesh is on the list.
- **Elsevier, MDPI, Frontiers and PeerJ:** each has its own waiver or discount policy. Ask the journal before you submit.
- **IUBAT:** ask the library whether the university has a read-and-publish agreement with any of these publishers. Such an agreement can cover the whole APC.

---

## 5. Building on this paper

Section XI of the manuscript lists six directions. Each could become a follow-up paper or a student thesis:

1. **Semantic similarity.** Learned detectors: code embeddings for Type-4 and cross-language clones, self-supervised image copy-detection descriptors, and sentence embeddings for paraphrase. Fuse them with the lexical detectors under the same calibration protocol. Suitable venues are software-engineering and multimedia-forensics journals.
2. **Verifiable and private verification.** Zero-knowledge proofs that a sketch was computed from the committed files and is below the similarity threshold, or trusted execution environments as a nearer-term option. This is cryptography-heavy and suits IEEE TIFS, IEEE TDSC or security conferences.
3. **Efficient and fair committees.** FROST threshold Schnorr or aggregated BLS signatures (EIP-2537), committee sampling with verifiable random functions, and sharded committees.
4. **Interoperable credentials.** W3C Verifiable Credentials and DIDs, ERC-6551 portfolios, Software Heritage identifiers, C2PA and Sigstore links, and fee sponsoring through account abstraction (ERC-4337).
5. **Deployment and assurance.** A rollup deployment with EIP-4844 blobs; static analysis, formal verification and an external audit of the contract; and a migration path to post-quantum signatures (ML-DSA, SLH-DSA).
6. **Field study at IUBAT.** A pilot with real student projects and human review of every flagged case, measuring plagiarism patterns, reviewer workload, false positives and deterrence. It needs ethics approval and consent. A user study like this is what reviewers will most likely ask for next.
