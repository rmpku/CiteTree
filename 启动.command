#!/bin/zsh
cd "${0:A:h}"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
for py in .venv/bin/python python3; do
  if "$py" -c 'import pypdfium2, docx, PIL' 2>/dev/null; then
    exec "$py" server.py --open
  fi
done
echo '请按 README.md 安装依赖 / Follow README.md to install dependencies.'
exit 1
