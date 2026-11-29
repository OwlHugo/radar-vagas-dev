# Checklist before making the repository public

Run on 2026-11-29. The repository stays **private** until the owner decides otherwise.

| Check | How | Result |
|---|---|---|
| Secrets in the whole history | `gitleaks git . --redact` (gitleaks 8.30.1, local binary; the Docker image pull did not finish, so the container run was skipped) | 1 finding (2 matches): an AWS access key id inside a third-party presigned S3 URL in the ProgramaThor HTML fixture. Not a key of this project. Redacted in the fixture; the historical copy is listed in `.gitleaksignore`. Working tree: no leaks. |
| Sensitive terms in history | `git log --all -p` grep for personal/client terms and local paths | 0 |
| README links | every relative link checked to exist | all exist |
| Alert issues | `Vagas novas: *` issues become public with the repo | close or delete them first if not wanted |
| Leads file | `radar leads` refuses paths inside the repo; no leads file in history | ok |
| Secrets in Actions | only referenced as `secrets.*` | ok |
| GitHub Pages | off while private; enable Pages from the `site` artifact or a Pages workflow after opening | to do |

Still to do by the owner before opening: rotate nothing (no own secret was found), decide on
the alert issues, turn on Pages, re-run this checklist.
