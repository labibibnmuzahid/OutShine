# OutShine: research package

This package turns the Blockchain Olympiad white paper *"Solving Technology Project Theft through OutShine"* (Team NFT Hunters, September 2024) into a full research article. It contains:

- the manuscript and its supplementary material, formatted for the chosen journal, ***Cluster Computing*** (Springer), and for *Blockchain: Research and Applications* and *IEEE Access*;
- a working prototype: a Python library, a Solidity smart contract and a formal specification of the protocol, with automated tests;
- the experiments, raw results and figure scripts behind every number in the article;
- the submission documents: cover letter, journal guide, highlights and graphical abstract.

Authors:

- Labib Ibn Muzahid, Rhodes College, Memphis, TN, USA
- Abdullah Al Junayed, Department of Mechanical Engineering, International University of Business Agriculture and Technology (IUBAT), Dhaka, Bangladesh

## 1. What the system does

A creator commits to a project on a ledger and only then sends it to a committee of verifiers. The verifiers wait for a *contest window*, compare the project with all registered works and all earlier pending ones, and sign the commitment if it is original or a declared derivative. The contract accepts a registration only with signatures from more than two thirds of the committee and mints a soulbound token.

The first version of this repository compared submissions only with *registered* works, used one fixed threshold per type of file and signed the project root. Reviewing it critically showed that this is not enough. The second version, described in the article, fixes the following problems:

| Problem of the first version | Shown by | Remedy |
|---|---|---|
| A corrupt verifier can leak a pending project; an accomplice registers an edited copy first (50 of 50 trials) | `exp8_protocol.py` | contest window, comparison with pending works, commit-order priority |
| With a simple majority, two copies of one project can both be registered | `exp8_protocol.py`, `formal/` | quorum rule 3t > 2m, enforced by the contract |
| Signatures of a revoked token can be replayed; a thief can block a revocation | `tests/test_contract.py` | the committee signs the commitment, which is used only once; payments are withdrawn, disputes expire |
| False alarms rise from 1 % to 18 % as the registry grows | `exp6_scale.py` | conformal calibration that follows the registry |
| A registered bundle of calibration projects blinds the detector | `exp12_poison.py` | review of every work that would move the decision boundary |
| Plagiarism by people and by language models is often missed | `exp7_tools.py`, `exp11_llm.py` | behavior-bearing "anchors" as a third view |
| Rotated and cropped images are missed | `exp10_geometry.py` | geometric verification of keypoints |

## 2. Contents

```
OutShine_Research/
├── README.md                     this file
├── LICENSE                       MIT license (code)
├── LICENSE-CC-BY-4.0             CC BY 4.0 license (results and figures)
├── paper/
│   ├── outshine_ieee_access.pdf  compiled manuscript
│   ├── outshine_supplement.pdf   compiled supplementary material
│   ├── *.tex                     single-file LaTeX sources, generated from parts/ by assemble.py
│   ├── parts/                    the source parts that are edited (p1 ... p5, s1)
│   ├── make_tables.py            writes Table 6 and the tables of the supplement (tables/) from results/
│   ├── assemble.py               copies the figures and joins parts and tables
│   ├── assemble_cluster.py       writes the version for Cluster Computing (Springer)
│   ├── assemble_bcra.py          writes the version for Blockchain: Research and Applications (Elsevier)
│   ├── check_numbers.py          compares the numbers in the text with results/
│   ├── refs.bib                  bibliography
│   ├── photo_muzahid.jpg, photo_junayed.jpg   photographs of the authors
│   └── ieeeaccess.cls, IEEEtran.cls, logo.png, notaglinelogo.png, bullet.png   IEEE template files
├── code/
│   ├── outshine/                 Python library
│   │   ├── fingerprint/          Merkle trees (RFC 9162), winnowing, shingles, anchors, perceptual image
│   │   │                         hashes, geometric verification, MinHash/LSH, inverted index
│   │   ├── oracle/               similarity engine, conformal calibration, verifier rules, sketch audit,
│   │   │                         EIP-712 attestations, IPFS CIDv1
│   │   └── ledger/               signed append-only ledger, auditor, PBFT and gossip simulator
│   ├── contracts/                OutShineRegistry.sol; test/ (baselines and the superseded first version);
│   │                             quorum/ (ECDSA, BLS and Schnorr verification); foundry/ (property tests);
│   │                             harness.py (in-process EVM); mutants.py (mutation tests)
│   ├── formal/                   Registration.tla and run_tlc.py (model checking)
│   ├── tests/                    pytest suites for library, oracle and contract
│   ├── experiments/              exp1_* ... exp12_*, data preparation, make_figures.py
│   ├── tools/                    drivers for JPlag and Dolos
│   ├── requirements.txt          direct dependencies
│   └── requirements-lock.txt     the full environment used for the article (pip freeze)
├── results/                      raw JSON results of every experiment
├── figures/                      all figures as PDF and PNG
└── submission/                   journal guide, highlights, graphical abstract, cover letter for IEEE Access,
    │                             instruction.md (brief for publishing through Muse)
    ├── cluster-computing/        all files for the chosen journal, with HOW_TO_SUBMIT.md
    └── blockchain-research-and-applications/   the same for the first fallback
```

## 3. Requirements

- Python 3.13 (the results were produced with CPython 3.13.18 on Linux, 4 cores, Intel Xeon 2.30 GHz).
- `pip install -r code/requirements-lock.txt` reproduces the environment of most experiments. The file-level code experiment uses third-party packages installed in `site-packages` as independent works, so other package versions change those numbers slightly.
- `exp10_geometry.py` also needs `opencv-python-headless` (5.1) and `faiss-cpu` (1.16), and the embedding baseline of `exp11_llm.py` needs `onnxruntime` and `tokenizers<1`. Install them in a second environment, or into a separate directory on `PYTHONPATH`, so that `site-packages` stays as pinned.
- Only if you recompile the contract: solc 0.8.30 and the OpenZeppelin Contracts 5.6.1 sources (`cd code/contracts && npm install`). The compiled bytecode is in `code/contracts/build_out.json`, so the tests run without solc.
- Optional tools: [Foundry](https://github.com/foundry-rs/foundry) for the property tests, [TLC](https://github.com/tlaplus/tlaplus) (Java 11+) for the model, JPlag 6.2.0 (Java 21, Maven) and Dolos (Node.js) for the comparison, [llama.cpp](https://github.com/ggml-org/llama.cpp) for the rewriting attack.
- For the manuscript: a TeX Live distribution with `pdflatex`, `bibtex` and `latexmk`.

```bash
python3.13 -m venv .venv
source .venv/bin/activate
pip install -r code/requirements-lock.txt
```

## 4. Data

The data sets are not part of the repository. The scripts expect them in `data/`, next to `code/`.

| Data set | Used for | How to obtain it |
|---|---|---|
| CPython 3.13 standard library, third-party packages | code experiments | part of the Python environment |
| Reuters-21578 (ModApte), stopwords, WordNet, punkt_tab | documents | `python -m nltk.downloader -d data/nltk_data reuters stopwords wordnet punkt_tab` |
| TF Flowers (3,670 photos, CC-BY) | photographs | unpack `https://storage.googleapis.com/download.tensorflow.org/example_images/flower_photos.tgz` into `data/flower_photos/` |
| Synthetic UI designs | designs | generated by `image_transforms.py` |
| 1,500 PyPI packages and yearly releases of 60 packages | projects | `python fetch_pypi.py`, then `python pypi_corpus.py` (several gigabytes; `results/pypi_corpus.json` lists versions and SHA-256 digests) |
| IR-Plag (460 student programs) | plagiarism by people | clone `https://github.com/oscarkarnalim/sourcecodeplagiarismdataset` and unpack `IR-Plag-Dataset.zip` into `data/irplag/x/` |
| Works rewritten by Qwen3.5-4B | rewriting attack | `llm_rewrite.py` (see its header). The texts are derived from third-party works and are not redistributed; `results/llm_*.json` contains prompts, seeds and digests |
| all-MiniLM-L6-v2 (ONNX) | embedding baseline | unpack `https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz` into `data/minilm/` |

## 5. Tests

```bash
cd code
python -m pytest -q tests/
```

Expected result: `84 passed, 1 skipped` (8 fingerprint tests, 19 oracle tests, 21 scenario tests and 36 conformance tests of the contract). The skipped test covers the geometric verification of images and runs when `opencv-python-headless` and `faiss-cpu` are installed.

Property-based tests of the contract (200 sequences of 150 random calls per property):

```bash
cd code/contracts
npm install
git clone --depth 1 https://github.com/foundry-rs/forge-std node_modules/forge-std
forge test
```

Mutation tests, which check that the two suites notice every weakened security check (about ten minutes on one core; `WORKERS=3` runs three mutants at a time):

```bash
python mutants.py /path/to/forge /path/to/solc-0.8.30
```

Model checking (about 5 minutes; the argument is the class path of the TLA+ tools):

```bash
cd code
python formal/run_tlc.py /path/to/tla2tools.jar
```

## 6. Reproducing the results

Run the scripts from `code/experiments/`. They use a fixed seed (`SEED = 20240930`, the date of the white paper) and write JSON files to `results/`. The experiments on PyPI packages need 3 to 4 GB of memory each; `WORKERS=4` speeds up `exp6_scale.py`. Timing results depend on the hardware; detection rates, gas costs and simulator outputs do not.

| Script | Result file | Where it is used |
|---|---|---|
| `exp1_code.py`, `exp1_text.py`, `exp1_image.py` | `exp1_code.json`, `exp1_text.json`, `exp1_image.json` | Fig. 3, Table 5; supplement S2, S3, S6 |
| `exp10_geometry.py` (after `exp1_image.py`) | `exp10_geometry.json` | Fig. 3(c); supplement S6 |
| `exp7_tools.py WORKDIR` (after the tools, see below) | `exp7_tools.json` | Fig. 3(a), Table 5, Fig. 4; supplement S2 |
| `exp11_llm.py WORKDIR` (after `llm_rewrite.py` and `exp7_tools.py`) | `exp11_llm.json`, `llm_*.json` | Table 6; supplement S7 |
| `exp6_scale.py` (first of the PyPI experiments) | `exp6_scale.json` | Fig. 5(a), (b); supplement S4 |
| `exp6_natural.py` | `exp6_natural.json` | copies made by developers, Fig. 5(c) |
| `exp6_ablation.py` | `exp6_ablation.json` | supplement S5 |
| `exp12_poison.py` | `exp12_poison.json` | Fig. 5(d) |
| `exp5_pipeline.py` | `exp5_pipeline.json` | Table 7, running times |
| `exp8_protocol.py` | `exp8_protocol.json` | leak, split committee, false sketches |
| `exp4_contract.py` | `exp4_contract.json` | Table 8, front-running; supplement S9, S11 |
| `exp9_quorum.py` | `exp9_quorum.json` | Fig. 6 |
| `../formal/run_tlc.py` | `tlc.json` | Table 4; supplement S13 |
| `../contracts/mutants.py` | `contract_mutants.json` | Section VII; supplement S12 |
| `exp2_crypto.py`, `exp3_consensus.py` | `exp2_crypto.json`, `exp3_consensus.json` | supplement S8, S10 |

JPlag and Dolos read their inputs from a working directory:

```bash
cd code
python tools/export_inputs.py WORKDIR
tools/run_tools.sh WORKDIR
```

`python paper/check_numbers.py` compares about a hundred numbers in the text and tables of the article with the result files.

`python make_figures.py` renders all figures, and `python paper/make_tables.py` writes Table 6 and the tables of the supplement.

## 7. Building the manuscript

```bash
python paper/make_tables.py
python paper/assemble.py
cd paper
latexmk -pdf outshine_ieee_access.tex outshine_supplement.tex
```

Edit the files in `paper/parts/` and rerun `assemble.py`. The preamble works around four properties of the template, which are explained in comments there: `ieeeaccess.cls` redefines `\year`, which breaks TikZ; TikZ removes the class's spot color; `\xfigwd` has no default outside the class's own figure macro; and the class selects a font series that does not exist, so that italics disappear. The build log still contains `xcolor` warnings about the spot color and an overfull-box warning for the title block, which the unmodified template also produces.

## 8. Disclosure of AI assistance

The AI system Claude (Anthropic) was used to write and test the software, run the experiments, produce the figures and tables, search and check the literature, and draft and edit the manuscript from the authors' white paper. The Acknowledgment section of the article discloses this, as IEEE's policy on AI-generated content requires. The authors must read and verify the entire article before submission and take responsibility for it.

## 9. License and availability

This repository is public at https://github.com/labibibnmuzahid/OutShine, and the article's "Data and Code Availability" section links to it. Different parts carry different terms:

| Part | Terms |
|---|---|
| Source code and its documentation: `code/`, `paper/*.py` and this README | MIT License ([`LICENSE`](LICENSE)) |
| Results, figures and the graphical abstract: `results/`, `figures/`, `paper/figures/`, `submission/graphical_abstract.*` | Creative Commons Attribution 4.0 International, CC BY 4.0 ([`LICENSE-CC-BY-4.0`](LICENSE-CC-BY-4.0)) |
| The manuscript, the photographs of the authors and the other submission documents: the rest of `paper/` and `submission/` | Not licensed for reuse; all rights reserved by the authors |
| Springer Nature template files: `sn-jnl.cls` and `sn-mathphys-num.bst` in `paper/springer/` and `submission/cluster-computing/latex_source/` | LaTeX Project Public License, as stated in the files |
| IEEE Access template files: `paper/ieeeaccess.cls`, `paper/IEEEtran.cls`, `paper/logo.png`, `paper/notaglinelogo.png`, `paper/bullet.png` | IEEE's own terms; neither license applies |

To credit results or figures under CC BY 4.0, cite: L. I. Muzahid and A. A. Junayed, "OutShine: A Similarity-Aware Blockchain Framework for Verifiable Originality and Ownership of Technology Project Portfolios," 2026, https://github.com/labibibnmuzahid/OutShine.

The data sets listed in Section 4 are not part of this repository and keep their own terms.
