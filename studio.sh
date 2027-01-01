#!/usr/bin/env bash
# The same as studio.cmd, for Git Bash. cmd.exe breaks arguments that contain spaces when this folder's path has one.
cd "$(dirname "$0")" || exit 1
root="$(cygpath -w "$PWD")"
for name in USERPROFILE APPDATA LOCALAPPDATA HOME TEMP TMP; do
  keep="STUDIO_ORIG_$name"
  [ -z "${!keep}" ] && [ -n "${!name}" ] && export "$keep=${!name}"
done
export TEMP="$root\\.tools\\temp" TMP="$root\\.tools\\temp" HOME="$root\\.tools\\home" USERPROFILE="$root\\.tools\\home"
export APPDATA="$HOME\\Roaming" LOCALAPPDATA="$HOME\\Local" XDG_CACHE_HOME="$root\\.tools\\cache"
export UV_CACHE_DIR="$root\\.tools\\cache\\uv" PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUTF8=1
export PATH="$PWD/.venv/Scripts:$PWD/.tools:$PATH"
mkdir -p .tools/temp .tools/home/Roaming .tools/home/Local .tools/cache
if [ "$1" = test ]; then   # every test file at once: ./studio.sh test
  export PYTHONPATH="$root\\src;$root\\tests"
  shift
  logs="$(mktemp -d)"
  ls tests/test_*.py | xargs -P 6 -I{} bash -c '.venv/Scripts/python.exe -m unittest discover -s tests -p "$(basename {})" > "$1/$(basename {}).log" 2>&1; code=$?; echo "$([ $code = 0 ] && echo ok || echo FAILED)  $(basename {})"; exit 0' _ "$logs"
  failed=$(grep -lE '^(FAILED|ERROR|ImportError)' "$logs"/*.log)
  [ -z "$failed" ] && exit 0
  grep -hE '^(FAIL|ERROR|[A-Za-z]*Error|AssertionError)' $failed
  exit 1
fi
exec .venv/Scripts/python.exe "$@"
