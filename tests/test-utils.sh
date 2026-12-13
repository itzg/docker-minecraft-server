#!/bin/bash

fail() {
  echo "FAIL: $*" >&2
  exit 1
}

assertEqual() {
  local expected=${1?Missing expected value}
  local actual=${2?Missing actual value}
  local description=${3?Missing description}
  [[ $expected == "$actual" ]] || fail "$description: expected '$expected', got '$actual'"
}

isTrue() {
  [[ "${1,,}" == true || "${1,,}" == yes || "${1,,}" == 1 ]]
}