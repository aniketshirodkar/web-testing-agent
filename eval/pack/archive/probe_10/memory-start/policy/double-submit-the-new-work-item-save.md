# Double-submit the new work item Save

Idempotency of create is the work-item modal on the issues list, not Create project. Open New work item, fill a title, and click the same Save control twice before the first request finishes. Two POSTs to issues means two rows.
