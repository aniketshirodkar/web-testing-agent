# Cycle completed count can exceed the item total after reload

Marking the only Cycle 1 item Done shows 1/1 and completed 100% immediately. After reload the same cycle shows 2/1 and completed 200% of 1, and the cycle list shows 2/1 closed. Treat a post-reload completed count above the total as a progress bug, not a chart rounding issue.
