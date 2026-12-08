#!/usr/bin/env bash
# Ephemeral CI only: official signed Ubuntu repositories, no system source edits.
set -euo pipefail
test "$(dpkg --print-architecture)" = amd64
. /etc/os-release
test "$VERSION_CODENAME" = noble
test -r /usr/share/keyrings/ubuntu-archive-keyring.gpg
sources=$(mktemp /tmp/deckbild-ubuntu.XXXXXX.sources)
trap 'rm -f "$sources"' EXIT
chmod 644 "$sources"
cat > "$sources" <<'SOURCES'
Types: deb
URIs: https://archive.ubuntu.com/ubuntu/
Suites: noble noble-updates noble-backports
Components: main restricted universe multiverse
Architectures: amd64
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg

Types: deb
URIs: https://security.ubuntu.com/ubuntu/
Suites: noble-security
Components: main restricted universe multiverse
Architectures: amd64
Signed-By: /usr/share/keyrings/ubuntu-archive-keyring.gpg
SOURCES
opts=(-o "Dir::Etc::sourcelist=$sources" -o Dir::Etc::sourceparts=- -o APT::Get::List-Cleanup=0 -o Acquire::Languages=none -o Acquire::http::Timeout=20 -o Acquire::https::Timeout=20 -o Acquire::Retries=1 -o DPkg::Lock::Timeout=30)
echo "V2_OFFICIAL_APT_UPDATE_START $(date -u +%FT%TZ)"
sudo timeout --kill-after=10s 180s apt-get "${opts[@]}" -o APT::Update::Error-Mode=any update
echo "V2_OFFICIAL_APT_UPDATE_PASS $(date -u +%FT%TZ)"
sudo timeout --kill-after=10s 240s apt-get "${opts[@]}" install -y --no-install-recommends wine64 mesa-vulkan-drivers vulkan-tools xvfb xauth zstd
test -x /usr/lib/wine/wine64
test -n "$(find /usr/share/vulkan/icd.d -maxdepth 1 -name '*lvp*.json' -print -quit)"
echo "V2_OFFICIAL_APT_INSTALL_PASS $(date -u +%FT%TZ)"
