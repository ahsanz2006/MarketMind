# ADR 0003: NLP model vintage is part of historical availability

Accepted 2026-12-06. A publication timestamp plus lag does not establish that a modern NLP model could
have scored that article at the historical decision date. Weight/training-corpus vintage and model
availability need verification as well. Pinned weights guarantee identity, not historical availability.

Headline scoring remains usable as a descriptive annotation. Historical news features reject missing
or unverified model-vintage metadata. Effective availability is max(article availability, verified model
availability). Operators must provide EQUITY_FINBERT_AVAILABLE_AT and EQUITY_FINBERT_VINTAGE_EVIDENCE
from independent source/weight provenance before using those scores in a point-in-time forecast panel.
No such vintage proof was supplied, so this delivery makes no historical news-driven forecast claim.
A model published after the research period cannot silently enter that period's features.
