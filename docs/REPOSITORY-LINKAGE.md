# PM Cosmetics Hub — GitHub Repository Linkage

## Canonical production repository

- Canonical repository: https://github.com/PMCOSMETICSHUB/pmcosmetics-empire-11countries-16ab3b52
- Verified against the live git remote of this working copy: `git@github.com:PMCOSMETICSHUB/pmcosmetics-empire-11countries-16ab3b52.git`
- Verified against the GitHub API on 2026-11-21: the `-16ab3b52` name returns
  **200**; both `PMCOSMETICSHUB/pmcosmetics-empire-11countries` and
  `Pmcosmetics/pmcosmetics-empire-11countries` return **404**. The `-16ab3b52`
  suffix is the Vercel-assigned project name carried into the repository, and it
  is the only name that resolves.
- Default branch: `main`
- Production runtime: Railway service `pmcosmetics-empire-11countries`
  — **currently unreachable** (edge 404 `Application not found`, verified 2026-11-19)
- Commercial publication gate: `CLOSED`

### Owner spelling correction (2026-11-19)

Earlier revisions of this document, and several `config/*.json` files, named the
owner as `Pmcosmetics/…`. That spelling does not resolve: the git remote, the
GitHub organisation used for the pull requests and merges in the commit log, and
the repository settings pages all use **PMCOSMETICSHUB**. Every config file and
this document now say `PMCOSMETICSHUB/pmcosmetics-empire-11countries-16ab3b52`.
If the organisation is ever renamed again, change it in one place
(`config/canonical-state.json` is generated from the config files by
`ops/check_config_consistency.py`, which fails when the files disagree).

## Associated identities / legacy paths

### shukrypeter102-arch

Confirmed accessible repository:
https://github.com/shukrypeter102-arch/pmcosmetics-empire-11countries

Role of this repository:
- legacy / development path
- not the canonical production source
- must not override the canonical evidence or commercial gates

A second legacy repository exists:
https://github.com/shukrypeter102-arch/Pmcosmetics

### shukrypeter79-max

The GitHub integration in this session identifies `shukrypeter79-max` as an associated GitHub identity, but it does not expose a repository that can be verified or administered under that owner through the current connector.

Therefore:
- no repository ownership is claimed for `shukrypeter79-max`
- no collaborator permission is fabricated
- no repository is renamed, transferred, deleted, or archived

## Source-of-truth rule

All production code, CI/CD, Railway deployment, catalog/evidence gates and commercial publication controls are governed by:

`PMCOSMETICSHUB/pmcosmetics-empire-11countries`

Legacy repositories may be used for historical recovery or development comparison only.

## Administrative linking status

The current GitHub connector does not expose a collaborator/invitation/organization-membership mutation capability for linking the two GitHub identities. The repositories therefore remain separate GitHub accounts even though they are explicitly linked here at the project/source-of-truth level.

No secrets or credentials are stored in this linkage document.
