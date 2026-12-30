#!/bin/bash
# Download all source videos at once, with short retries instead of long gaps.
#   fetch_sources.sh <out_dir> YT01=<video id> YT02=<video id> ...
# No browser logins by default: reading Chrome's makes macOS ask for the keychain password on every try
# (owner stopped it 2026-12-24). COOKIES=chrome turns it on for one run, only when the owner asks for it.
COOKIES="${COOKIES-}"
out="$1"; shift; mkdir -p "$out"
get() {
  name="${1%%=*}"; id="${1#*=}"
  for wait in 0 10 20 45 90; do
    sleep $wait
    yt-dlp ${COOKIES:+--cookies-from-browser "$COOKIES"} --force-overwrites -q --no-warnings -N 4 \
      -f "bv*[height<=1080][ext=mp4]/bv*[height<=1080]" -o "$out/$name.0.%(ext)s" "https://www.youtube.com/watch?v=$id" 2>/dev/null \
      && { echo "OK $name"; return; }
  done
  echo "FAIL $name"
}
for e in "$@"; do
  while [ "$(jobs -rp | wc -l)" -ge 3 ]; do sleep 2; done
  get "$e" & sleep 1
done
wait; echo ALLDONE
