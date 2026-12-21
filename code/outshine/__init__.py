"""OutShine: similarity-aware proof-of-originality and ownership framework.

Reference implementation accompanying the manuscript
"OutShine: A Similarity-Aware Blockchain Framework for Verifiable Originality
and Ownership of Technology Project Portfolios".

Sub-packages
------------
fingerprint : SHA-256 digests, RFC 6962 Merkle trees, winnowing, MinHash,
              perceptual image hashes and LSH indexes.
oracle      : verification decision rule and committee attestations.
ledger      : SHA-256 hash-chained ledger, PBFT / gossip-mesh simulator.
"""

__version__ = "1.0.0"
