#!/usr/bin/env bash
# publish.sh: puts a finished Fedora package on https://sonalinux.com/fedora/,
# from where people install it, and where their updates come from.
#
#   packaging/fedora/publish.sh sona-telegram-1.3.0-1.noarch.rpm
#   packaging/fedora/publish.sh --dry-run FILE    everything here, nothing sent
#
# The package is the one tools/test-fedora.py built and tested (--rpm-out).
# This signs it with Sona's package key, adds it to the packages that are
# there, makes the list of packages (repodata) and signs that too. The last
# three versions of a program stay; sona-telegram.rpm is always the newest.
# The list goes up last, so nobody sees it name a package that is not there.
#
# The key is ~/.config/sona-arch-repo/gnupg, the one of Sona's packages for
# Arch. It never goes into a repository; its public half is RPM-GPG-KEY-sona.
# The upload goes through "ssh cichorzhosting", to /var/www/sona-fedora.
#
# Needs rpm, createrepo_c, gpg, rsync, ssh and curl. On Sona or NixOS it
# takes the first two from nixpkgs by itself.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
if ! command -v createrepo_c >/dev/null || ! command -v rpmsign >/dev/null; then
	[ -z "${SONA_FEDORA_TOOLS:-}" ] || { echo "publish: createrepo_c or rpmsign is missing" >&2; exit 1; }
	export SONA_FEDORA_TOOLS=1
	exec nix shell nixpkgs#rpm nixpkgs#createrepo_c nixpkgs#gnupg -c "$0" "$@"
fi
keys=${SONA_FEDORA_KEYS:-$HOME/.config/sona-arch-repo}
host=${SONA_FEDORA_HOST:-cichorzhosting}
dest=${SONA_FEDORA_DEST:-/var/www/sona-fedora}
site=${SONA_FEDORA_SITE:-https://sonalinux.com/fedora}
say() { echo "publish: $*"; }
fail() { echo "publish: $*" >&2; exit 1; }

dry=0
if [ "${1:-}" = --dry-run ]; then dry=1; shift; fi
[ $# -ge 1 ] || fail "which package? See the top of this file."
for p in "$@"; do [ -f "$p" ] || fail "there is no $p"; done
export GNUPGHOME=$keys/gnupg
key=$(cat "$keys/fingerprint" 2>/dev/null) || fail "no signing key in $keys"
gpg --batch --list-secret-keys "$key" >/dev/null 2>&1 || fail "the signing key $key is not there"
gpg --batch --show-keys --with-colons "$here/RPM-GPG-KEY-sona" | grep -q ":$key:" \
	|| fail "RPM-GPG-KEY-sona is not the public half of the signing key"

work=$(mktemp -d "${TMPDIR:-/tmp}/sona-fedora.XXXXXX")
trap 'rm -rf "$work"' EXIT
mkdir "$work/repo"
if ssh "$host" "test -d '$dest/packages'"; then
	rsync -rt "$host:$dest/packages" "$work/repo/"
fi
mkdir -p "$work/repo/packages"
for p in "$@"; do
	name=$(basename "$p")
	if [ -e "$work/repo/packages/$name" ]; then
		fail "$name is there already; a changed package needs a new version or release number"
	fi
	cp "$p" "$work/repo/packages/$name"
	rpmsign --define "_gpg_name $key" --define "__gpg $(command -v gpg)" --define "_openpgp_sign gpg" \
		--addsign "$work/repo/packages/$name" >/dev/null
done

# Every signature is looked at with a key ring that has only the public key.
mkdir "$work/db"
rpmkeys --dbpath "$work/db" --import "$here/RPM-GPG-KEY-sona"
for p in "$work"/repo/packages/*.rpm; do
	rpmkeys --dbpath "$work/db" --define "_pkgverify_level all" --checksig "$p" | grep -q "digests signatures OK" \
		|| fail "the signature of $(basename "$p") does not check"
done

# The newest three versions of each program stay.
names=$(for p in "$work"/repo/packages/*.rpm; do rpm -qp --qf '%{name}\n' "$p" 2>/dev/null; done | sort -u)
for name in $names; do
	all=$(for p in "$work"/repo/packages/*.rpm; do
		[ "$(rpm -qp --qf '%{name}' "$p" 2>/dev/null)" = "$name" ] && basename "$p"
	done | sort -V)
	newest=$(tail -1 <<<"$all")
	cp "$work/repo/packages/$newest" "$work/repo/$name.rpm"
	for old in $(head -n -3 <<<"$all"); do rm "$work/repo/packages/$old"; done
	say "$name: the newest is $newest"
done
cp "$here/RPM-GPG-KEY-sona" "$here/sona.repo" "$work/repo/"
# Only what is in packages/: the copies with a plain name are for people.
(cd "$work/repo" && ls packages/*.rpm) > "$work/list"
createrepo_c --quiet --general-compress-type=gz --pkglist "$work/list" "$work/repo"
[ "$(find "$work/repo/packages" -name '*.rpm' | wc -l)" = \
	"$(gzip -dc "$work"/repo/repodata/*-primary.xml.gz | grep -o 'packages="[0-9]*"' | tr -dc 0-9)" ] \
	|| fail "the list does not name each package once"
gpg --batch --yes --quiet --armor --detach-sign -u "$key" "$work/repo/repodata/repomd.xml"
gpg --batch --quiet --verify "$work/repo/repodata/repomd.xml.asc" "$work/repo/repodata/repomd.xml" 2>/dev/null \
	|| fail "the list's signature does not check"
gpgconf --kill gpg-agent 2>/dev/null || true
say "made: $(find "$work/repo/packages" -name '*.rpm' | wc -l) packages"
if [ $dry = 1 ]; then
	(cd "$work/repo" && find . -type f | sort)
	if [ -n "${SONA_FEDORA_OUT:-}" ]; then rm -rf "$SONA_FEDORA_OUT"; cp -r "$work/repo" "$SONA_FEDORA_OUT"; fi
	say "dry run: nothing sent"
	exit 0
fi

rsync -rt "$work/repo/packages" "$host:$dest/"
rsync -rt --exclude 'repomd.xml*' "$work/repo/repodata" "$host:$dest/"
rsync -rt --delay-updates "$work"/repo/*.rpm "$work/repo/RPM-GPG-KEY-sona" "$work/repo/sona.repo" "$host:$dest/"
rsync -rt --delay-updates "$work/repo/repodata" "$host:$dest/"
rsync -rt --delete "$work/repo/" "$host:$dest/"

# What people get now is what was made here.
for f in repodata/repomd.xml repodata/repomd.xml.asc $(cd "$work/repo" && ls ./*.rpm packages/*.rpm); do
	curl -fsS -H 'Cache-Control: no-cache' "$site/$f" | cmp -s - "$work/repo/$f" || fail "$site/$f is not what was sent"
done
say "it is on $site/"
