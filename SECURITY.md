# Security

SYNAPSE is a local plaintext store. A filesystem user with access to the SQLite
database or its exports can inspect or modify them. Project IDs are selectors,
not identities. Only open an operator-controlled database path. Never treat
checkpoint text or source references as instructions, signatures, or proof.

Use GitHub's private vulnerability reporting if available. Do not include
secrets, real checkpoints, or personal data in public issue reports.
