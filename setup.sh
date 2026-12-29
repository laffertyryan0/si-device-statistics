#!/usr/bin/env bash
# Run from a builder repository root (or the extracted starter directory).
set +x
set -euo pipefail

for cmd in gh git; do
  command -v "$cmd" >/dev/null || { echo "Install $cmd first." >&2; exit 1; }
done
export GH_HOST=github.com
workflow=.github/workflows/autonomous-builder.yml
for file in "$workflow" README.md TASKS.md .aiderignore; do
  [[ -f "$file" ]] || { echo "Missing $file. Run from the builder's root directory." >&2; exit 1; }
done

if ! gh auth status --hostname github.com >/dev/null 2>&1; then
  gh auth login --hostname github.com --web --git-protocol https --scopes workflow
fi

if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  [[ "$(git rev-parse --show-prefix)" == '' ]] || { echo 'Run from the repository root.' >&2; exit 1; }
fi

if git remote get-url origin >/dev/null 2>&1; then
  origin=$(git remote get-url origin)
  case "$origin" in
    https://github.com/*) repo=${origin#https://github.com/} ;;
    git@github.com:*) repo=${origin#git@github.com:} ;;
    ssh://git@github.com/*) repo=${origin#ssh://git@github.com/} ;;
    *) echo 'The origin remote must point to github.com.' >&2; exit 1 ;;
  esac
  repo=${repo%.git}
  repo=$(gh repo view "$repo" --json nameWithOwner --jq .nameWithOwner)
else
  name=${1:-}
  if [[ -z "$name" ]]; then read -rp 'New private repository name: ' name; fi
  [[ "$name" =~ ^[A-Za-z0-9_.-]+$ && "$name" != '.' && "$name" != '..' ]] || { echo 'Enter a repository name without owner or spaces.' >&2; exit 1; }
  login=$(gh api user --jq .login)
  repo="$login/$name"
  # Pushing workflow files needs the workflow scope with GitHub CLI OAuth.
  if [[ -z "${GH_TOKEN:-}${GITHUB_TOKEN:-}" ]]; then
    headers=$(gh api --include user)
    if ! printf '%s\n' "$headers" | grep -i '^x-oauth-scopes:' | grep -qw workflow; then
      gh auth refresh --hostname github.com --scopes workflow
    fi
  fi
  gh auth setup-git --hostname github.com
  if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then git init -b main; fi
  if ! git config user.name >/dev/null; then git config user.name "$login"; fi
  if ! git config user.email >/dev/null; then
    uid=$(gh api user --jq .id)
    git config user.email "$uid+$login@users.noreply.github.com"
  fi
  files=("$workflow" README.md TASKS.md .aiderignore)
  if [[ -f setup.sh ]]; then files+=(setup.sh); fi
  git add -- "${files[@]}"
  if ! git diff --cached --quiet -- "${files[@]}"; then
    git commit --only -m 'Initialize autonomous builder' -- "${files[@]}"
  fi
  # A private repository avoids publishing your code without a separate decision.
  gh repo create "$repo" --private --source=. --remote=origin --push
fi

# Existing repositories must already have the intended workflow committed and pushed.
branch=$(gh repo view "$repo" --json defaultBranchRef --jq '.defaultBranchRef.name')
[[ -n "$branch" && "$branch" != null ]] || { echo 'Push the initial commit first.' >&2; exit 1; }
gh api --method GET "repos/$repo/contents/$workflow" -f ref="$branch" --silent || {
  echo "Push $workflow to $repo's default branch ($branch) first." >&2; exit 1;
}

printf 'Configuring %s (default branch: %s)\n' "$repo" "$branch"
# The explicit permissions in the workflow are enough; keep existing default token permissions.
gh api --method PUT "repos/$repo/actions/permissions" -F enabled=true --silent
default_permissions=$(gh api "repos/$repo/actions/permissions/workflow" --jq .default_workflow_permissions)
gh api --method PUT "repos/$repo/actions/permissions/workflow" \
  -f default_workflow_permissions="$default_permissions" -F can_approve_pull_request_reviews=true --silent
gh api --method PATCH "repos/$repo" -F allow_squash_merge=true -F delete_branch_on_merge=true --silent

if [[ "$(gh secret list --repo "$repo" --json name --jq '[.[] | select(.name == "OPENROUTER_API_KEY")] | length')" == 0 ]]; then
  echo 'Paste your OpenRouter API key when prompted (input is hidden).'
  gh secret set OPENROUTER_API_KEY --repo "$repo"
else
  echo 'OPENROUTER_API_KEY already exists; keeping it unchanged.'
fi

gh workflow enable autonomous-builder.yml --repo "$repo"
echo "Setup complete: https://github.com/$repo"
echo 'The hourly schedule is enabled. Paid models consume your OpenRouter credits.'
read -rp 'Start the first run now? [Y/n] ' start
case "$start" in
  ''|y|Y|yes|YES) gh workflow run autonomous-builder.yml --repo "$repo" --ref "$branch" ;;
  *) echo 'The next scheduled run will start automatically.' ;;
esac
echo "View runs: gh run list --repo $repo --workflow autonomous-builder.yml"
