"""Install the two English dictation models after confirming their SHA-256 hashes."""
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from urllib.request import urlopen

from liquidify import MODEL_DIR, binary

BASE_URL = 'https://huggingface.co/ggerganov/whisper.cpp/resolve/main/'
MODELS = {
    'ggml-base.en.bin': 'a03779c86df3323075f5e796cb2ce5029f00ec8869eee3fdfb897afe36c6d002',
    'ggml-small.en.bin': 'c6138d6d58ecc8322097e0f987c32f1be8bb0a18532a3f88f734d1bbf9c41e5d',
}


def digest(path):
    checksum = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            checksum.update(chunk)
    return checksum.hexdigest()


def install_model(name, expected):
    dest = MODEL_DIR / name
    if dest.exists():
        if digest(dest) == expected:
            print(name, 'verified')
            return
        raise SystemExit(f'Unexpected contents at {dest}. Move the file aside and run setup again.')
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    print('Downloading', name, flush=True)
    with tempfile.TemporaryDirectory(dir=MODEL_DIR) as folder:
        incoming = Path(folder) / name
        if binary('curl'):
            subprocess.run([binary('curl'), '--fail', '--location', '--retry', '3',
                            '--progress-bar', '--output', str(incoming), BASE_URL + name], check=True)
        else:
            with urlopen(BASE_URL + name, timeout=90) as response, incoming.open('wb') as out:
                shutil.copyfileobj(response, out)
        if digest(incoming) != expected:
            raise SystemExit(f'{name} did not pass verification. Run setup again to retry.')
        os.replace(incoming, dest)


def main():
    missing = [pkg for exe, pkg in [('ffmpeg', 'ffmpeg'), ('whisper-cli', 'whisper.cpp')]
               if not binary(exe)]
    if missing and sys.platform == 'darwin' and binary('brew'):
        print('Installing with Homebrew:', ', '.join(missing), flush=True)
        subprocess.run([binary('brew'), 'install', *missing], check=True)
    if not binary('ffmpeg') or not binary('whisper-cli'):
        raise SystemExit('Install ffmpeg and whisper-cli (whisper.cpp) on PATH, then rerun setup. See README.md.')
    for name, expected in MODELS.items():
        install_model(name, expected)
    print('Dictation is ready. Start Liquidify, or restart it if it is already running.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, subprocess.CalledProcessError) as error:
        sys.exit(f'Setup stopped: {error}. Your drafts are unaffected. See README.md to retry.')
