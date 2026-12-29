#!/bin/sh
# Run from any workspace, including a Codex plugin cache with spaces in its path.
set -eu
script_dir=$(CDPATH= cd -P "$(dirname "$0")" && pwd)
script=start-reader.py
if [ "${1:-}" = inline ]; then
    script=inline_reader.py
    shift
elif [ "${1:-}" = collect ]; then
    script=collect-context.py
    shift
fi

# macOS may ship an older python3 alongside a versioned Homebrew Python.
for candidate in python3 python python3.15 python3.14 python3.13 python3.12 python3.11; do
    if command -v "$candidate" >/dev/null 2>&1 &&
       "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
        exec "$candidate" "$script_dir/$script" "$@"
    fi
done
echo "Python 3.11 or newer is required. Install it and add it to PATH." >&2
exit 1
