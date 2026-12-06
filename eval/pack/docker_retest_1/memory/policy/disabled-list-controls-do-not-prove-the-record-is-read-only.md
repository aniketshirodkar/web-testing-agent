# Disabled list controls do not prove the record is read-only

A role can see property controls disabled on a list row and still change the same fields on the record page, with the write surviving refresh. Treat a permission denial as passed only after the detail surface is tried and reloaded, not from list affordances alone.
