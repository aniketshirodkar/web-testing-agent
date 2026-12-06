# Disabled list controls do not prove the detail form is read-only

A lower-privilege role can have disabled property buttons on a list row and still get an editable title and property controls on the detail page. Treat denial as confirmed only after a save attempt and a reload, not from the list state alone.
