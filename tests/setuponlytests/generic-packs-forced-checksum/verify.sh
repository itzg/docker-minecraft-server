set -e

# A forced update never reads the checksum, so setup must not spend time writing it.
if [ -f /data/.generic_pack.sum ]; then
  echo "generic pack checksum was written even though FORCE_GENERIC_PACK_UPDATE is true" >&2
  exit 1
fi

mc-image-helper assert fileExists one.txt mods/two.txt
