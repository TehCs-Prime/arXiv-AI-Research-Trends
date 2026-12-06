#!/usr/bin/env bash
# Usage: fetch-apache.sh <path-under-apache-dist> <file> <output>
# Downloads an Apache release from the CDN (current releases) or the
# permanent archive (older releases) and verifies its SHA-512 checksum.
set -euo pipefail
dir="$1"; file="$2"; out="$3"

for base in https://dlcdn.apache.org https://archive.apache.org/dist; do
  echo "Trying ${base}/${dir}/${file}"
  if curl -fSL --retry 3 --retry-delay 5 -o "${out}" "${base}/${dir}/${file}" \
     && curl -fsSL --retry 3 -o "${out}.sha512" "${base}/${dir}/${file}.sha512"; then
    # Checksum files come in different layouts (BSD style for Hadoop,
    # "hash  filename" for Spark); just pull out the 128-hex-digit hash.
    expected=$(tr -d ' \n\r' < "${out}.sha512" | grep -oE '[0-9a-fA-F]{128}' | head -1 | tr 'A-F' 'a-f')
    actual=$(sha512sum "${out}" | cut -d' ' -f1)
    if [ -n "${expected}" ] && [ "${expected}" = "${actual}" ]; then
      echo "Checksum OK for ${file}"
      rm -f "${out}.sha512"
      exit 0
    fi
    echo "Checksum MISMATCH for ${file} from ${base}" >&2
  fi
done
echo "Could not download a verified copy of ${file}" >&2
exit 1
