#!/usr/bin/env bash
# Prepares a release of the public repository from the committed state of `main`, without the paths
# listed in .publicignore. It changes neither the working tree nor `main`, and pushes nothing:
#
#   scripts/publish.sh "What this release adds"
#   git --no-pager show --stat release   # check what will be published
#   git push public release:main
#
# Remotes: origin = the private development repository, public = the public one.
set -euo pipefail
message=${1:?usage: scripts/publish.sh "what this release adds"}
cd "$(git rev-parse --show-toplevel)"

git fetch --quiet public
workdir=$(mktemp -d)
trap 'rm -rf "$workdir"' EXIT

# build the public tree in a separate index: main's files minus the private paths
export GIT_INDEX_FILE="$workdir/index"
git read-tree main
git show main:.publicignore | grep -vE '^[[:space:]]*(#|$)' | while IFS= read -r path; do
  git rm -r --cached --quiet --ignore-unmatch -- "$path"
done
tree=$(git write-tree)
unset GIT_INDEX_FILE

# the public repository's last release; none yet when it is new and empty
parent=$(git rev-parse --verify --quiet 'public/main^{commit}' || true)
if [ -n "$parent" ] && [ "$tree" = "$(git rev-parse "$parent^{tree}")" ]; then
  echo "Nothing new to publish."
  exit 0
fi
commit=$(git commit-tree "$tree" ${parent:+-p "$parent"} -m "$message")
git update-ref refs/heads/release "$commit"
echo "Branch 'release' is ready: $(git log --oneline -1 release)"
git diff --shortstat "${parent:-$(git hash-object -t tree /dev/null)}" release
echo "Check it:   git --no-pager show --stat --format='%h %ae %s' release"
echo "Publish it: git push public release:main"
