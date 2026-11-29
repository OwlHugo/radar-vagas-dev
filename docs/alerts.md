# Job alerts

`config/alerts.yaml` lists alert profiles. After every weekly collect, the workflow runs
`radar alerts`, which keeps **one** GitHub issue per profile, titled `Vagas novas: <name>`,
up to date (title, company, salary when stated, link; new jobs of the last 7 days flagged).
GitHub e-mails the repository owner on each update, so the issue works as an e-mail alert.
`radar build-site` also writes an RSS feed per profile to `site/feeds/<slug>.xml`.

Initial profile: technical pre-sales / solutions engineer / sales engineer / implementation /
forward deployed engineer / applied AI engineer, remote, open to people in Brazil (titles in
Portuguese and English).

**Privacy:** while the repository is private, the issues are private. Once the repository is
made public, these issues and the feeds become public too. Close or delete them first if
that is not wanted.

Locally, without `GITHUB_TOKEN` and `GITHUB_REPOSITORY`, `radar alerts` only prints how many
jobs each profile matched.
