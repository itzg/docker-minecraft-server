#!/bin/bash
set -euo pipefail
IFS=$'\n\t'

repoRoot=$(cd "$(dirname "$0")/../.." && pwd)
. "$repoRoot/scripts/start-mc-health-config"
. "$repoRoot/tests/test-utils.sh"

testDataDir=$(mktemp -d)
trap 'rm -rf "$testDataDir"' EXIT
modePath="$testDataDir/.mc-health-mode"
legacyJsonConfigPath="$testDataDir/.mc-health.json"
legacyConfigPath="$testDataDir/.mc-health.env"
injectionMarker="$testDataDir/injected"

assertMode() {
  local expected=${1?Missing expected mode}
  printf '%s\n' "$expected" | cmp -s "$modePath" - || fail "generated mode did not match '$expected'"
}

isFamily() {
  [[ ${TEST_FAMILY:-} == "$1" ]]
}

versionLessThan() {
  case "${TEST_VERSION:-}:$1" in
    b1.7:b1.8|1.2:1.3|1.6:1.7)
      return 0
      ;;
    *)
      return 1
      ;;
  esac
}

mc-monitor() {
  MONITOR_CALLS=$((MONITOR_CALLS + 1))
  MONITOR_ARGS=("$@")
  return "${MONITOR_STATUS:-0}"
}

ps() {
  printf 'T java\n'
}

TEST_FAMILY=VANILLA
TEST_VERSION=b1.7
USES_PROXY_PROTOCOL=false
printf 'touch %s\n' "$injectionMarker" > "$legacyConfigPath"
printf '{"mode":"proxy"}\n' > "$legacyJsonConfigPath"
configureMcHealth "$testDataDir"
assertMode disabled
[[ ! -e "$legacyConfigPath" ]] || fail 'legacy env file was not removed'
[[ ! -e "$legacyJsonConfigPath" ]] || fail 'legacy JSON file was not removed'
[[ ! -e "$injectionMarker" ]] || fail 'legacy env file was executed'

TEST_VERSION=1.2
configureMcHealth "$testDataDir"
assertMode old-server-list-ping

TEST_VERSION=1.6
configureMcHealth "$testDataDir"
assertMode server-list-ping

TEST_VERSION=1.20
USES_PROXY_PROTOCOL=true
configureMcHealth "$testDataDir"
assertMode proxy

TEST_FAMILY=NATIVE
configureMcHealth "$testDataDir"
[[ ! -e "$modePath" ]] || fail 'native server did not return to default config'

TEST_FAMILY=VANILLA
USES_PROXY_PROTOCOL=false
TEST_VERSION=1.20
configureMcHealth "$testDataDir"
[[ ! -e "$modePath" ]] || fail 'modern server did not return to default config'

DISABLE_HEALTHCHECK=false
ENABLE_AUTOPAUSE=false
SERVER_HOST=health.example
SERVER_PORT=25570
MONITOR_CALLS=0
MONITOR_ARGS=()
printf 'proxy\n' > "$modePath"
loadMcHealthConfig "$modePath"
runMcHealth >/dev/null
monitorArgs=$(printf '%s ' "${MONITOR_ARGS[@]}")
assertEqual 'status --use-proxy --host health.example --port 25570' "${monitorArgs% }" 'proxy monitor arguments'
assertEqual 1 "$MONITOR_CALLS" 'monitor call count'
printf 'proxy' > "$modePath"
loadMcHealthConfig "$modePath"
assertEqual --use-proxy "${MC_HEALTH_EXTRA_ARGS[*]}" 'mode without trailing newline'
rm -f "$modePath"
loadMcHealthConfig "$modePath"
assertEqual '' "${MC_HEALTH_EXTRA_ARGS[*]}" 'missing mode defaults'

printf 'old-server-list-ping\n' > "$modePath"
loadMcHealthConfig "$modePath"
assertEqual --use-old-server-list-ping "${MC_HEALTH_EXTRA_ARGS[*]}" 'old server-list-ping argument'

printf 'server-list-ping\n' > "$modePath"
loadMcHealthConfig "$modePath"
assertEqual --use-server-list-ping "${MC_HEALTH_EXTRA_ARGS[*]}" 'server-list-ping argument'

printf 'disabled\n' > "$modePath"
DISABLE_HEALTHCHECK=false
loadMcHealthConfig "$modePath"
assertEqual true "$DISABLE_HEALTHCHECK" 'disabled mode environment override'
MONITOR_CALLS=0
runMcHealth >/dev/null
assertEqual 0 "$MONITOR_CALLS" 'disabled mode monitor call count'

printf 'default\n' > "$modePath"
DISABLE_HEALTHCHECK=true
loadMcHealthConfig "$modePath"
MONITOR_CALLS=0
runMcHealth >/dev/null
assertEqual 0 "$MONITOR_CALLS" 'environment disable monitor call count'

DISABLE_HEALTHCHECK=false
ENABLE_AUTOPAUSE=true
MONITOR_CALLS=0
autopauseOutput=$(runMcHealth)
assertEqual 'Java process suspended by Autopause function' "$autopauseOutput" 'autopause behavior'
assertEqual 0 "$MONITOR_CALLS" 'autopause monitor call count'
ENABLE_AUTOPAUSE=false

unset SERVER_HOST SERVER_PORT
MONITOR_STATUS=19
if runMcHealth >/dev/null; then
  fail 'monitor failure status was not propagated'
else
  assertEqual 19 "$?" 'monitor failure status'
fi
monitorArgs=$(printf '%s ' "${MONITOR_ARGS[@]}")
assertEqual 'status --host localhost --port 25565' "${monitorArgs% }" 'default host and port'

for malformedConfig in \
  'unexpected' \
  'proxy extra' \
  ''
do
  printf '%s\n' "$malformedConfig" > "$modePath"
  if loadMcHealthConfig "$modePath" 2>/dev/null; then
    fail "malformed config was accepted: $malformedConfig"
  fi
done

printf 'proxy\n\n' > "$modePath"
if loadMcHealthConfig "$modePath" 2>/dev/null; then
  fail 'mode with an extra line was accepted'
fi
printf 'proxy\nserver-list-ping\n' > "$modePath"
if loadMcHealthConfig "$modePath" 2>/dev/null; then
  fail 'multiple modes were accepted'
fi

printf 'proxy; touch %s; #\n' "$injectionMarker" > "$modePath"
if loadMcHealthConfig "$modePath" 2>/dev/null; then
  fail 'injected mode was accepted'
fi
printf 'proxy\0\n' > "$modePath"
if loadMcHealthConfig "$modePath" 2>/dev/null; then
  fail 'mode containing a NUL byte was accepted'
fi
[[ ! -e "$injectionMarker" ]] || fail 'mode file was executed'

echo 'Health check configuration tests passed'