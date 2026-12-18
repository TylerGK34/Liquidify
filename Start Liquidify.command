#!/bin/zsh
cd "${0:A:h}" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
if ! command -v python3 >/dev/null; then
  echo "Install Python 3 from python.org, then start Liquidify again."
  exit 1
fi
if ! python3 -c 'import liquidify,sys; sys.exit(not liquidify.ready())'; then
  echo "Optional local English dictation needs FFmpeg, whisper.cpp and about 636 MB of speech models."
  echo "Setup uses Homebrew for missing tools. Press Return to write without dictation."
  read -r "answer?Set up dictation now? [y/N] "
  if [[ "$answer" == [yY] || "$answer" == [yY][eE][sS] ]]; then
    python3 setup.py || echo "Starting in writing mode. See README.md to finish setup."
  fi
fi
exec python3 liquidify.py --open
