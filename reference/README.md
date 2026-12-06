# Reference provenance

The supplied workspace had no reference directory or companion source ZIP. The sole ZIP is a price dataset.
`handbook-extracted.txt` preserves all 36 pages extracted with pypdf from the supplied PDF, including
Appendix A source listings (pages 24–36). PDF line wrapping makes these listings unsuitable for direct
execution. No missing source files or author test results are represented as verified here.

Review: baseline uses pandas whole-frame reads, collects news chunks, overwrites snapshots, accepts
underspecified ledger payloads and has no explicit tie sequence, lacks comprehensive OHLC checks,
artifact promotion, migrations, walk-forward evaluation or durable scheduling. The new src/equity package
uses these concepts as a starting point, with independent implementations and tests.
