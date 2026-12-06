# A success toast is not proof of a single persisted write

A success toast and one visible comment can still be followed by a duplicate after reload. Count matching records and write requests after refresh before treating a create or comment journey as passed.
