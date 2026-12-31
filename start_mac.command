#!/bin/zsh
cd "${0:A:h}"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
for py in .venv/bin/python python3; do
  if "$py" -c 'import pypdfium2, docx, PIL' 2>/dev/null; then
    exec "$py" server.py --open
  fi
done
echo 'Please follow the setup instructions in docs/guide.md.'
exit 1
