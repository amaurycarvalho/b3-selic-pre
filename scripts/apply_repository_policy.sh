#!/usr/bin/env bash
set -euo pipefail

if ! command -v gh >/dev/null 2>&1; then
  echo "ERROR: the GitHub CLI (gh) is required." >&2
  exit 1
fi

REPO="${1:-$(gh repo view --json nameWithOwner -q .nameWithOwner)}"
RULESET_NAME="main-protection"

echo "Applying repository policy to $REPO"

gh api --method PATCH "repos/$REPO" \
  -F allow_squash_merge=true \
  -F allow_merge_commit=false \
  -F allow_rebase_merge=false \
  -F allow_auto_merge=true \
  -F delete_branch_on_merge=true >/dev/null
echo "  ✓ Squash-only merges, auto-merge enabled, branches deleted on merge"

RULESET_ID="$(
  gh api "repos/$REPO/rulesets" \
    --jq ".[] | select(.name == \"$RULESET_NAME\") | .id" \
    | head -n1 || true
)"

PAYLOAD="$(mktemp)"
trap 'rm -f "$PAYLOAD"' EXIT

cat >"$PAYLOAD" <<'JSON'
{
  "name": "main-protection",
  "target": "branch",
  "enforcement": "active",
  "conditions": {
    "ref_name": {
      "include": ["refs/heads/main"],
      "exclude": []
    }
  },
  "rules": [
    { "type": "deletion" },
    { "type": "non_fast_forward" },
    { "type": "required_linear_history" },
    {
      "type": "pull_request",
      "parameters": {
        "required_approving_review_count": 0,
        "dismiss_stale_reviews_on_push": true,
        "require_code_owner_review": false,
        "require_last_push_approval": false,
        "required_review_thread_resolution": true,
        "allowed_merge_methods": ["squash"]
      }
    },
    {
      "type": "required_status_checks",
      "parameters": {
        "strict_required_status_checks_policy": true,
        "do_not_enforce_on_create": false,
        "required_status_checks": [
          { "context": "commit-lint" },
          { "context": "lint" },
          { "context": "test (3.12)" },
          { "context": "test (3.13)" },
          { "context": "quality-gate (3.12)" },
          { "context": "quality-gate (3.13)" }
        ]
      }
    }
  ]
}
JSON

if [ -n "$RULESET_ID" ]; then
  gh api --method PUT "repos/$REPO/rulesets/$RULESET_ID" --input "$PAYLOAD" >/dev/null
  echo "  ✓ Ruleset $RULESET_NAME updated (id $RULESET_ID)"
else
  gh api --method POST "repos/$REPO/rulesets" --input "$PAYLOAD" >/dev/null
  echo "  ✓ Ruleset $RULESET_NAME created"
fi

echo
echo "Repository policy applied. Configure a fine-grained RELEASE_TOKEN secret"
echo "with contents and pull-requests write access for fully automatic releases."
