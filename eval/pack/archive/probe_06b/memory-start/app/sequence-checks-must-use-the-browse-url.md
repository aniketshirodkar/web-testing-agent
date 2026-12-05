# Sequence checks must use the browse URL

List rows link to /browse/<identifier>/. Changing only the sequence on that path opens the other work item. The project path /projects/<uuid>/issues/<identifier>/ returns Work item does not exist and a 404 on the issue meta request even when the item exists.
