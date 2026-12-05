# Truncated identifiers collide across different names

A name field can auto-fill a short identifier. Two different names can generate the same identifier, and save then fails because that identifier is already taken. Compare the generated identifier with existing ones before save. If save fails, set a unique identifier explicitly rather than retrying the same name.
