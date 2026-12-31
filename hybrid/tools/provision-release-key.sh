#!/usr/bin/env bash
# Run locally, by the owner, in Git Bash only after the release branch/environment are protected.
# No private key in arguments, clipboard, repo, logs, remote shell, or chat.
set +x
set -euo pipefail
umask 077
REPO='Vincentdesloover/DreamHub'
BRANCH='release/animyou-production'
ENC_BRANCH='release%2Fanimyou-production'
ENVIRONMENT='animyou-release-signing'
KEY_SECRET='ANIMYOU_RELEASE_PRIVATE_KEY_PEM'
KEY_VARIABLE='ANIMYOU_RELEASE_PUBLIC_KEY_HEX'
CHECK='animyou-release-preflight'
die(){ printf '%s\n' "$*" >&2; exit 1; }
[[ $# == 1 ]] || die 'Usage: bash provision-release-key.sh /c/chemin/local/prive/non-synchronise'
command -v openssl >/dev/null || die 'OpenSSL is required.'
command -v gh >/dev/null || die 'Official GitHub CLI (gh) is required.'
login=$(gh api user --jq .login)
[[ "${login,,}" == 'vincentdesloover' ]] || die 'Authenticate locally as the repository owner before proceeding.'
[[ "$(gh api "repos/$REPO" --jq .private)" == true ]] || die 'Expected a private repository.'
[[ "$(gh api "repos/$REPO/environments/$ENVIRONMENT" --jq '.deployment_branch_policy.custom_branch_policies')" == true ]] || die 'The signing environment must use a custom deployment-branch restriction.'
[[ "$(gh api "repos/$REPO/environments/$ENVIRONMENT/deployment-branch-policies" --jq '.branch_policies | length')" == 1 ]] || die 'Expected exactly one environment branch rule.'
[[ "$(gh api "repos/$REPO/environments/$ENVIRONMENT/deployment-branch-policies" --jq '.branch_policies[0] | .type + ":" + .name')" == "branch:$BRANCH" ]] || die 'Signing environment must allow only the production release branch.'
[[ "$(gh api "repos/$REPO/branches/$ENC_BRANCH/protection" --jq '.required_status_checks.strict == true and (.required_status_checks.contexts | index("animyou-release-preflight") != null) and .required_pull_request_reviews != null and .enforce_admins.enabled == true and .allow_force_pushes.enabled == false and .allow_deletions.enabled == false')" == true ]] || die 'The exact protected release branch/required preflight checks are not configured. Do not create the key yet.'
secret_names=$(gh secret list --repo "$REPO" --env "$ENVIRONMENT" --json name --jq '.[].name')
variable_names=$(gh variable list --repo "$REPO" --json name --jq '.[].name')
if grep -Fxq "$KEY_SECRET" <<<"$secret_names"; then die 'Existing signing secret found; do not overwrite or rotate a production key.'; fi
if grep -Fxq "$KEY_VARIABLE" <<<"$variable_names"; then die 'Existing public key found; stop and verify the existing signing identity.'; fi
# User-provided location must be local, private, outside source repositories, and not a synced folder.
mkdir -p -- "$1"; dir=$(cd -- "$1" && pwd -P)
if git -C "$dir" rev-parse --is-inside-work-tree >/dev/null 2>&1; then die 'Choose a location outside all Git checkouts.'; fi
key="$dir/animyou-release-owner-encrypted.pem"
pub="$dir/animyou-release-public.pem"
[[ ! -e "$key" && ! -e "$pub" ]] || die 'Key material already exists. Never overwrite it; recover the existing key instead.'
printf '%s\n' 'OpenSSL will ask for a strong passphrase locally. Save it in your password manager and keep a separate encrypted recovery backup.'
openssl genpkey -algorithm ED25519 -aes-256-cbc -out "$key"
[[ -s "$key" ]] || die 'No encrypted recovery key created.'
openssl pkey -in "$key" -pubout -out "$pub"
derhex=$(openssl pkey -pubin -in "$pub" -pubout -outform DER | od -An -v -tx1 | tr -d ' \r\n')
# RFC 8410 subjectPublicKeyInfo: Ed25519 OID 1.3.101.112; 32 raw public bytes.
[[ "$derhex" =~ ^302a300506032b6570032100[0-9a-f]{64}$ ]] || die 'Unexpected public-key algorithm or serialization.'
publichex="${derhex:24}"
[[ "${#publichex}" == 64 ]] || die 'Invalid Ed25519 public key.'
printf '%s\n' 'Verify that you have the encrypted recovery PEM and its separately stored passphrase before continuing.'
read -r -p 'Type YES to provision only the protected CI environment: ' answer
[[ "$answer" == YES ]] || die 'Stopped. The encrypted local key remains available; have the signing identity reviewed before resuming.'
# Decrypted PKCS#8 private PEM is streamed directly from OpenSSL into GitHub CLI encryption. Never displayed or saved.
openssl pkey -in "$key" | gh secret set "$KEY_SECRET" --repo "$REPO" --env "$ENVIRONMENT"
gh variable set "$KEY_VARIABLE" --repo "$REPO" --body "$publichex"
printf 'Provisioned public signing identity (safe to share): %s\n' "$publichex"
printf '%s\n' 'Keep encrypted recovery PEM and passphrase offline. Never send the PEM, passphrase or decrypted key to anyone.'
