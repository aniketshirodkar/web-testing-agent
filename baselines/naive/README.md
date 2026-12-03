# Naive baseline

This baseline uses the same model, the same browser tool, and the same 4.00 USD and 40 minute caps as the real agent. It keeps no memory. It is a flag on the same runner, not a second browser.

`prompt.txt` is the only instruction. `run.py` calls that runner when one is injected. Tests pass a fake runner. This baseline never loads a memory directory.
