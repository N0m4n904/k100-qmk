# SPDX-License-Identifier: GPL-3.0-or-later
# Sourced by the build scripts. Downloads land in a cache directory and are checked against a
# sha256 list on every run, a cached copy included, by the name they are cached under.
#
#   source tools/fetch-checked.sh
#   fetch_checked <url> <name> <cache-dir> <sha256-list>
#   unpack <tarball> <dir>

download() {
    local url="$1" out="$2"
    [ -s "$out" ] && return 0
    mkdir -p "$(dirname "$out")"
    curl -fsSL -o "$out" "$url"
}

fetch_checked() {
    local url="$1" name="$2" cache="$3" sums="$4"
    download "$url" "$cache/$name"
    local expected
    expected="$(awk -v name="$name" '$2 == name { print $1 }' "$sums")"
    if [ -z "$expected" ]; then
        echo "error: $name is not listed in $sums" >&2
        return 1
    fi
    (cd "$cache" && echo "$expected  $name" | sha256sum --check --quiet)
}

unpack() {
    local tarball="$1" dir="$2"
    rm -rf "$dir"
    mkdir -p "$dir"
    tar xzf "$tarball" -C "$dir" --strip-components=1
}
