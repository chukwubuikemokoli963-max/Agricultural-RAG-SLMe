# FarmDoc contributor guidance

Read [the baseline audit](docs/farm-00-audit.md) and [the proposed roadmap](docs/farm-00-roadmap.md). Preserve the notebook, data, evaluation exports and FarmDoc interfaces as a reproducible research baseline. Keep new corpora and private evaluation material separate.

- Work on a feature branch and submit a PR. Do not auto-merge, launch sharing or deploy.
- Use local, free tooling by default. Obtain authorization before bulk collection, paid services or model downloads. Keep secrets, private labels and weights out of Git.
- Require documented rights, provenance and duplicate checks before promoting evidence. Never treat synthetic scores as field validation.
- Run affected tests and the audit's offline checks when relevant. Report exact commands, versions, missing assets and skipped tests. Inspect notebook cells before running them because some install packages, write bundles or start servers.
