#!/usr/bin/env bash
# Check Mermaid diagrams parse before they are written to Notion.
# Usage: check_mermaid.sh FILE...   (.mmd = one diagram; .md = every ```mermaid block)
# Uses `node` from PATH, else a Node bundled in the nodejs-wheel-binaries Python wheel via uv.
# Mermaid and jsdom are installed once into ${XDG_CACHE_HOME:-~/.cache}/ttl/mermaid-check.
# Exit codes: 0 all parse; 1 a diagram failed (or a .md file has no mermaid blocks);
#   2 usage error or unreadable input file (fix the call); 3 cannot run (no node and no uv,
#   npm install failed, uv failed, or mermaid could not be imported). 2 and 3 print one line on stderr.
set -uo pipefail

cannot_run() { echo "check_mermaid: $1" >&2; exit 3; }

if [[ $# -eq 0 ]]; then echo "check_mermaid: usage: check_mermaid.sh FILE..." >&2; exit 2; fi
for f in "$@"; do
  [[ -r "$f" && -f "$f" ]] || { echo "check_mermaid: cannot read $f" >&2; exit 2; }
done

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cache="${XDG_CACHE_HOME:-$HOME/.cache}/ttl/mermaid-check"

if command -v node >/dev/null 2>&1; then
  node_bin="$(command -v node)"
  npm_cmd=(npm)
elif command -v uv >/dev/null 2>&1; then
  wheel_dir="$(uv run -q --no-project --with nodejs-wheel-binaries python -c \
    'import nodejs_wheel, os; print(os.path.dirname(nodejs_wheel.__file__))')" \
    || cannot_run "uv could not provide Node"
  node_bin="$wheel_dir/bin/node"
  npm_cmd=("$node_bin" "$wheel_dir/lib/node_modules/npm/bin/npm-cli.js")
else
  cannot_run "no node and no uv; cannot check diagrams"
fi

mkdir -p "$cache" || cannot_run "cannot create $cache"
if [[ ! -d "$cache/node_modules/mermaid" || ! -d "$cache/node_modules/jsdom" ]]; then
  PATH="$(dirname "$node_bin"):$PATH" "${npm_cmd[@]}" --prefix "$cache" install --silent \
    mermaid@11 jsdom@25 >&2 || cannot_run "npm install of mermaid failed"
fi
cp "$here/check_mermaid.mjs" "$cache/check_mermaid.mjs" || cannot_run "cannot write to $cache"
exec "$node_bin" "$cache/check_mermaid.mjs" "$@"
