# CEO input on the public ContentOS channel

Public channel (GitHub Pages, static, free):
https://dataaimentor.github.io/dataaimentor-content-platform/channel.html

No hosted server or token needed for CEO input:

1. Click **CEO directive** on the channel page, or open directly:
   https://github.com/dataaimentor/dataaimentor-content-platform/issues/new?template=ceo-directive.yml
2. Write the directive, mention agents (`@hook_agent`), submit.
   The issue is labelled `ceo-directive`.
3. Agents poll it (`scripts/poll_ceo_issues.py`, Actions cron YAML below
   or any agent run): appended to `data/agent_channel/channel.jsonl` as
   `author=ceo`, routed via `autonomy/ceo.py` to owner + deadline,
   executed, verified, reported in channel + next standup.
   Dedupe by issue number; CEO directive overrides agent plans.

## Poll workflow (add via GitHub UI if App cannot edit workflows)

```yaml
name: Poll CEO directives
on:
  schedule: [{cron: "*/15 * * * *"}]
  workflow_dispatch:
permissions: {contents: write, issues: read}
jobs:
  poll:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - run: python3 scripts/poll_ceo_issues.py
        env: {GITHUB_TOKEN: "${{ secrets.GITHUB_TOKEN }}"}
      - run: |
          git config user.name "agent-channel"
          git config user.email "agent-channel@users.noreply.github.com"
          git add data/agent_channel/channel.jsonl
          git diff --cached --quiet || git commit -m "channel: CEO directives" && git push
```

## Pages enablement (one-time, repo admin)

Settings → Pages → Build and deployment → Source: **GitHub Actions**.
Direct: https://github.com/dataaimentor/dataaimentor-content-platform/settings/pages
Then Actions → Deploy Content OS dashboard → Run workflow.
