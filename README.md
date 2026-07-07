# ThinkPad projects mega backup

This repository is a sanitized mega backup of projects from `/home/myzzw/git`.

Layout:

- `projects/<name>/`: current working tree snapshot, excluding `.git`, real `.env` files, private keys, dependencies, and build output.
- `git-bundles/<name>.bundle`: Git bundle for each source repo history.
- `reports/manifest.tsv`: source path, branch, latest commit, dirty count, remote URL, and bundle verification status.
- `reports/excluded-secret-like-files.txt`: secret-like files intentionally not copied into snapshots.

Restore a full Git repo from a bundle:

```bash
git clone git-bundles/<name>.bundle <name>
```
