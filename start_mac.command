#!/bin/zsh
emulate -L zsh
setopt NO_UNSET
cd -- "${0:A:h}" || exit 1
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
export PYTHONUTF8=1
unset PYTHONHOME PYTHONPATH

fail() {
  print -u2 -- "$1"
  if [[ -t 0 ]]; then
    read -r '?Press Return to close this window.'
  fi
  exit 1
}

url=http://127.0.0.1:18763
# A second double-click should reopen the running app without installing anything.
if /usr/bin/curl --noproxy '*' -fs --max-time 2 "$url/" | /usr/bin/grep -q '<title>CiteTree' &&
   /usr/bin/curl --noproxy '*' -fs --max-time 2 "$url/models" | /usr/bin/grep -q '"Codex"'; then
  version=$(<citetree/VERSION)
  /usr/bin/curl --noproxy '*' -fs --max-time 3 "$url/version/$version" >/dev/null ||
    fail "CiteTree v$version cannot reuse the running version. Finish tasks and close all previous CiteTree tabs. If the old controller is visible, click Quit. Wait a few seconds, then reopen this version."
  print -- "CiteTree is already running at $url (v$version)"
  /usr/bin/open "$url" || fail "Open $url in your browser."
  exit 0
fi

[[ -f server.py && -f requirements.txt ]] || fail 'Extract the full CiteTree ZIP before starting.'
py=.venv/bin/python
supported() {
  [[ -x "$1" ]] && "$1" -c 'import sys; sys.exit(sys.version_info < (3, 10))' >/dev/null 2>&1
}
ready() {
  "$1" -c 'import pypdfium2, docx, PIL' >/dev/null 2>&1
}

if [[ ! -e .venv ]]; then
  # Search every PATH entry, including Conda environments shadowed by older installs.
  typeset -aU candidates
  candidates=("${CONDA_PREFIX:-/opt/anaconda3}/bin/python3" "${path[@]/%//python3}"
    /opt/anaconda3/bin/python3 "$HOME/miniconda3/bin/python3" "$HOME/anaconda3/bin/python3"
    /Library/Frameworks/Python.framework/Versions/*/bin/python3(NOn)
    "$HOME/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3")
  runtime=''
  for candidate in "${candidates[@]}"; do
    [[ "$candidate" != /usr/bin/python3 || -d /Library/Developer/CommandLineTools ]] || continue
    supported "$candidate" || continue
    if ready "$candidate"; then
      py="$candidate"
      break
    fi
    if [[ -z "$runtime" ]] && "$candidate" -c 'import venv, ensurepip' 2>/dev/null; then
      runtime="$candidate"
    fi
  done
  if [[ "$py" == .venv/bin/python ]]; then
    [[ -n "$runtime" ]] || fail 'Install Python 3.12 from https://www.python.org/downloads/macos/ and double-click start_mac.command again.'
    print -- 'Setting up CiteTree in this folder...'
    "$runtime" -m venv .venv || fail 'Could not create .venv. Extract CiteTree into a writable folder and try again.'
  fi
fi
supported "$py" || fail 'The .venv environment is incompatible. Rename .venv and double-click start_mac.command again.'
if ! ready "$py"; then
  print -- 'Installing CiteTree dependencies. Keep this window open and stay online...'
  "$py" -m pip install --disable-pip-version-check -r requirements.txt || fail 'Installation failed. Check the network and the error above, then try again.'
fi
print -- "Opening CiteTree at $url — keep this window open while using the app."
"$py" server.py --open || fail 'CiteTree could not start. Check the error above.'
