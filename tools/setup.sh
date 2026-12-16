#!/bin/sh
set -eu

cd "$(dirname "$0")/.."
. ./tools/versions.env

checkout() {
  upstream=$1
  revision=$2
  dir=$3
  if [ ! -d "$dir/.git" ]; then
    git init -q "$dir"
    git -C "$dir" remote add origin "$upstream"
  fi
  if ! git -C "$dir" cat-file -e "$revision^{commit}" 2>/dev/null; then
    git -C "$dir" fetch --depth 1 origin "$revision"
  fi
  git -C "$dir" checkout --detach "$revision"
}

checkout https://github.com/sorane-dev/mark.git "$MARK_REV" .work/toolchain/mark
checkout https://github.com/sorane-dev/sites.git "$SITES_REV" .work/toolchain/sites
cargo +1.96.0 build --release --locked --manifest-path .work/toolchain/mark/Cargo.toml --bin sorane-render
npm --prefix .work/toolchain/sites ci
npm ci --ignore-scripts
