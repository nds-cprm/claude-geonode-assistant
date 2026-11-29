# PR description template

Use the repository's own `.github/PULL_REQUEST_TEMPLATE.md` if present; otherwise:

```markdown
## Summary
<What the change does and why, in 2–4 sentences.>

Fixes #<issue>

## Changes
- <file/module>: <change>

## How to test
1. <setup>
2. <steps>
3. <expected result>

## Checklist
- [ ] Tests added/updated
- [ ] Lint/format passes
- [ ] Docs updated (if behaviour or settings changed)
- [ ] Backport needed to: <e.g. 5.0.x / none>
```

Commit messages: short imperative summary referencing the issue, e.g. `[Fixes #12345] Respect group managers in approval workflow`.
