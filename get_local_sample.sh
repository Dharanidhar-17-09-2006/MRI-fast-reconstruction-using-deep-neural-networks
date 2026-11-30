#!/usr/bin/env bash
# Downloads a SMALL local sample of fastMRI (a few volumes per set) for testing the code on the laptop.
# The laptop -> fastMRI (Amazon S3) link is ~40 KB/s per connection, so this fetches
# 25 MB byte-ranges 8 at a time (~2 MB/s total). The full data is downloaded in Kaggle/Colab instead.
# Links are read from links.txt and never printed. Safe to re-run: finished chunks are kept.
# Usage (Git Bash):  bash get_local_sample.sh

cd "$(dirname "$0")" || exit 1
mkdir -p data_sample logs
export CHUNK=25000000   # bytes per request
JOBS=8

get_url() { grep -o "https://[^\"]*/$1\.tar\.xz[^\"]*" links.txt | head -1; }

fetch_chunk() {   # uses $URL, $TMP, $CHUNK
  local i=$1 a b f
  a=$((i * CHUNK)); b=$((a + CHUNK - 1)); f="$TMP/$(printf %05d "$i")"
  [ -f "$f" ] && [ "$(stat -c %s "$f")" -eq "$CHUNK" ] && return 0
  curl -sS --fail --retry 5 --retry-delay 2 -r "$a-$b" -o "$f" "$URL"
}
export -f fetch_chunk

# sample <file name> <MB from the start of the archive>
sample() {
  local name=$1 mb=$2 dir=data_sample/$1
  if [ -f "$dir/.done" ]; then echo "[$name] already done"; return 0; fi
  URL=$(get_url "$name"); export URL
  if [ -z "$URL" ]; then echo "[$name] link missing in links.txt"; return 1; fi
  export TMP=data_sample/.parts_$name
  mkdir -p "$dir" "$TMP"
  local n=$(( mb * 1000000 / CHUNK ))
  echo "[$name] fetching first $mb MB in $n chunks, started $(date +%H:%M:%S)"
  seq 0 $((n - 1)) | xargs -P "$JOBS" -I{} bash -c 'fetch_chunk {}'

  local bad; bad=$(find "$TMP" -type f ! -size "${CHUNK}c" | wc -l)
  local got; got=$(find "$TMP" -type f -size "${CHUNK}c" | wc -l)
  if [ "$got" -ne "$n" ]; then echo "[$name] only $got/$n chunks complete ($bad bad). Re-run to retry."; return 1; fi

  cat "$TMP"/* | tar -xJvf - -C "$dir" >"logs/$name.sample.files" 2>/dev/null
  # The archive is cut off mid-file, so the last file listed is incomplete: remove it.
  local last; last=$(grep -v '/$' "logs/$name.sample.files" | tail -1)
  [ -n "$last" ] && rm -f "$dir/$last"
  rm -rf "$TMP"
  echo "[$name] done $(date +%H:%M:%S): $(find "$dir" -name '*.h5' | wc -l) complete .h5 files, $(du -sh "$dir" | cut -f1)"
  touch "$dir/.done"
}

sample knee_singlecoil_val          400
sample knee_singlecoil_train        300
sample brain_multicoil_val_batch_0 1000
echo "ALL DONE $(date +%H:%M:%S)"
