#!/usr/bin/env bash
# Refuse to run a pinned deploy tag that is older than the newest release.
#
# Usage: scripts/check_deploy_tag.sh <pinned-tag>
#        scripts/check_deploy_tag.sh --newest   (prints the newest release tag)
#
# --newest is the one definition of "the newest release" in this
# repository; generate_status.py asks it rather than keeping its own.
#
# Run by refresh_pipeline.sh after `git fetch --tags` and before the tag is
# checked out (#681, ADR-054 Implementation Note 2). Twice a merged, released
# change reached no monthly run because nobody edited ~/.views-deploy-tag;
# this makes that a failed run instead of a quiet one.
#
# A release tag is vMAJOR.MINOR.PATCH and nothing else, so an untagged commit
# or a pre-release tag never counts as "newer". Tags are compared in version
# order (git's v:refname), so v1.9.0 is older than v1.10.0.
#
# Exit 0, printing one line "newest=<tag> override=<true|false>", when the
# pinned tag is the newest release, or is older and VIEWS_ALLOW_OLD_TAG=1 is
# set for a deliberate rollback. Exit 1 otherwise — including whenever the
# comparison cannot be made (no release tags, a pinned tag that is not a
# release tag, a pinned tag missing from the tag list). It fails closed: a
# gate that passes when it cannot tell is not a gate.
set -euo pipefail

pinned="${1:?usage: check_deploy_tag.sh <pinned-tag> | --newest}"
release='^v[0-9]+\.[0-9]+\.[0-9]+$'
override="${VIEWS_ALLOW_OLD_TAG:-}"

releases=$(git tag -l 'v*' --sort=-v:refname | grep -E "$release" || true)
newest=$(printf '%s\n' "$releases" | sed -n 1p)

if [ -z "$newest" ]; then
    echo "FATAL: no release tags (vX.Y.Z) in this repository; cannot tell whether '$pinned' is current" >&2
    exit 1
fi
if [ "$pinned" = "--newest" ]; then
    echo "$newest"
    exit 0
fi
if ! [[ "$pinned" =~ $release ]]; then
    echo "FATAL: deploy tag '$pinned' is not a release tag (vX.Y.Z), so it cannot be compared with the newest release, $newest" >&2
    exit 1
fi
if ! printf '%s\n' "$releases" | grep -qxF "$pinned"; then
    echo "FATAL: deploy tag '$pinned' was not found after fetching tags (not pushed yet, or withdrawn), so it cannot be compared with the newest release, $newest" >&2
    exit 1
fi
if [ "$pinned" = "$newest" ]; then
    echo "newest=$newest override=false"
    exit 0
fi

# The pinned tag is in the list and is not its first entry: it is older.
if [ "$override" = "1" ]; then
    echo "WARNING: running $pinned, older than the newest release $newest, because VIEWS_ALLOW_OLD_TAG=1 is set for this run" >&2
    echo "newest=$newest override=true"
    exit 0
fi
echo "FATAL: deploy tag $pinned is older than the newest release, $newest." >&2
echo "  To run the newest release:  echo '$newest' > ~/.views-deploy-tag" >&2
echo "  To run $pinned on purpose (a rollback), set VIEWS_ALLOW_OLD_TAG=1 for that run." >&2
exit 1
