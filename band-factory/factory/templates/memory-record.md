# Memory record format

Keep each record under ~80 words. One record per decision or failure.

```
[task] <work item ID + short title>
[kind] decision | failure | review
[what] <the decision taken, or the failure observed>
[why] <rationale or root cause>
[ref] <full SHA and/or the check command that supports it>
[seat] <handle that wrote it>
```

Rules
- Recall before planning (Coordinator), before building (Builder), and before verifying (Verifier).
- Memory is context, not truth: confirm against the active specification and the repository at the current SHA.
- Never store credentials, model keys, or private document text.
- Start the submitted run with an empty store. Use a separate instance or dataset per application.
