#!/usr/bin/env bash
# Secret check of the staged changes; run before every commit (AGENTS.md).
# Uses gitleaks when installed, otherwise grep patterns. Installs nothing.
# Prints only file, line and rule name, never the matched value.
# Exit: 0 clean, 1 finding, 2 the check itself failed.
set -uo pipefail
export LC_ALL=C

root=$(git rev-parse --show-toplevel 2>/dev/null) || { echo "check-secrets: not a git repository" >&2; exit 2; }
cd "$root" || exit 2
found=0

report() {
  echo "check-secrets: $1" >&2
  found=1
}

# 1. Forbidden files (always, with or without gitleaks).
names=$(git -c core.quotePath=false diff --cached --name-only --diff-filter=ACMR) || exit 2
while IFS= read -r path; do
  case "${path##*/}" in
    .env.example | .env.required) ;;
    .env | .env.* | *.env) report "$path: env file" ;;
    *.pem | *.key | *.p12 | *.pfx | *.jks | *.crt | *.cer | *.der | id_rsa* | id_ed25519*)
      report "$path: key or certificate file" ;;
    *.dump | *.sql.gz | *.db | *.sqlite | *.sqlite3 | *.bak | *dump*.sql)
      report "$path: database dump or backup" ;;
  esac
done <<<"$names"

# 2. Content: gitleaks if available.
if command -v gitleaks >/dev/null 2>&1; then
  args=(--redact --no-banner)
  [ -f .gitleaks.toml ] && args+=(--config .gitleaks.toml)
  if gitleaks git --help >/dev/null 2>&1; then
    gitleaks git --staged "${args[@]}" || report "gitleaks reported a finding or failed"
  else
    gitleaks protect --staged "${args[@]}" || report "gitleaks reported a finding or failed"
  fi
else
  # 3. Fallback: patterns over the added lines only, as "file:line:text".
  added=$(git -c core.quotePath=false diff --cached -U0 --no-color --no-ext-diff --no-textconv \
    --src-prefix=a/ --dst-prefix=b/ --diff-filter=ACMR | awk '
      /^diff --git / { hunk = 0; next }
      !hunk && /^\+\+\+ / { file = substr($0, 7); sub(/\t$/, "", file); next }
      /^@@ / { split($3, a, ","); line = substr(a[1], 2) + 0; hunk = 1; next }
      hunk && /^\+/ { print file ":" line ":" substr($0, 2); line++ }
    ') || exit 2
  # "gitleaks:allow" marks a reviewed synthetic value, as gitleaks itself does.
  added=$(grep -v 'gitleaks:allow' <<<"$added")

  # scan <rule name> <grep flags> <regex>; the regex applies to the line text.
  scan() {
    local hits
    hits=$(grep $2 -e "$3" <<<"$added" | cut -d: -f1,2)
    [ -z "$hits" ] && return
    while IFS= read -r hit; do report "$hit: $1"; done <<<"$hits"
  }

  scan "OpenRouter/Anthropic/OpenAI/Langfuse key" -E \
    '(sk-(or-|ant-|lf-|proj-|svcacct-)[A-Za-z0-9_-]{16,}|pk-lf-[A-Za-z0-9-]{16,}|(^|[^A-Za-z0-9_-])sk-[A-Za-z0-9]{20,})'
  scan "ElevenLabs key" -E '(^|[^A-Za-z0-9_])sk_[a-f0-9]{32,}'
  scan "Google API key" -E 'AIza[0-9A-Za-z_-]{35}'
  scan "AWS access key" -E '(^|[^A-Z0-9])AKIA[0-9A-Z]{16}'
  scan "GitHub token" -E '(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})'
  scan "private key" -E '-----BEGIN [A-Z ]*PRIVATE KEY'
  # NAME=value in env/YAML style (Cohere and other keys without a prefix).
  scan "secret assignment" -E \
    '^[^:]*:[0-9]+:[[:space:]]*(-[[:space:]]+)?(export[[:space:]]+|ENV[[:space:]]+)?[A-Z0-9_]*(API_KEY|SECRET|SECRET_KEY|ACCESS_KEY|PASSWORD|TOKEN)[[:space:]]*[=:][[:space:]]*["'\'']?[^][:space:]"'\''$<{}()#[]{4,}["'\'']?[[:space:]]*(#.*)?$'
  # Quoted literal in code or config: password = "...", "api_key": "...".
  scan "secret literal" -iE \
    '(api_?key|secret|secret_key|password|passwd|token)["'\'']?[[:space:]]*[:=][[:space:]]*["'\''][^"'\''$<{[:space:]]{8,}["'\'']'
  # Long mixed-case alphanumeric strings in config files (lock files excluded).
  hits=$(grep -E '^[^:]*(\.(ya?ml|json|toml|ini|cfg|conf|properties)|\.env\.[a-z]+):[0-9]+:' <<<"$added" |
    grep -vE '^[^:]*(lock\.(json|ya?ml)|\.lock):' |
    awk '{
      match($0, /^[^:]*:[0-9]+:/); where = substr($0, 1, RLENGTH - 1); rest = substr($0, RLENGTH + 1)
      n = split(rest, words, /[^A-Za-z0-9+_=-]+/)
      for (i = 1; i <= n; i++)
        if (length(words[i]) >= 40 && words[i] ~ /[a-z]/ && words[i] ~ /[A-Z]/ && words[i] ~ /[0-9]/) { print where; break }
    }')
  if [ -n "$hits" ]; then
    while IFS= read -r hit; do report "$hit: high-entropy string"; done <<<"$hits"
  fi
fi

if [ "$found" -ne 0 ]; then
  echo "check-secrets: DO NOT COMMIT. Remove the secret and tell the coordinator, without quoting the value." >&2
  exit 1
fi
echo "check-secrets: ok"
