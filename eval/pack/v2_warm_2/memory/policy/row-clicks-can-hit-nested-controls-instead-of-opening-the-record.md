# Row clicks can hit nested controls instead of opening the record

A work-item row is a link, but state and other controls sit inside it. Clicking the row can open the state menu or leave the URL unchanged. Do not treat the record as opened until the browse URL loads; use a direct record URL when the row click is swallowed.
