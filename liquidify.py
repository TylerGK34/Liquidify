"""Serve Liquidify and transcribe speech on the loopback interface."""
import ctypes
import os
import shutil
import json
import re
import subprocess
import sys
import tempfile
import threading
import urllib.request
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from voice_filter import voice_filter

ROOT = Path(__file__).resolve().parent
MODEL_DIR = Path(os.environ.get('LIQUIDIFY_MODEL_DIR', Path.home() / '.liquidify' / 'models')).expanduser()
MODEL = MODEL_DIR / 'ggml-small.en.bin'
SEARCH_PATH = os.pathsep.join([os.environ.get('PATH', ''), '/opt/homebrew/bin', '/usr/local/bin'])


def binary(name):
    return shutil.which(name, path=SEARCH_PATH)


def ready():
    return bool(binary('ffmpeg') and binary('whisper-cli') and MODEL.is_file() and PREVIEW_MODEL.is_file())

HOST = '127.0.0.1:8767'
URL = 'http://' + HOST
BUSY = threading.Lock()
PREVIEW_BUSY = threading.Lock()
PREVIEW_MODEL = MODEL.with_name('ggml-base.en.bin')


# Whisper passes version-specific C structs by value. Compile a small adapter
# against the local headers instead of duplicating their binary layout in Python.
ADAPTER = r"""
#include <whisper.h>
#include <string.h>
#include <stdlib.h>

struct whisper_context *load_model(const char *path) {
    ggml_backend_load_all();
    struct whisper_context_params options = whisper_context_default_params();
    options.use_gpu = false;
    return whisper_init_from_file_with_params(path, options);
}

int decode(struct whisper_context *ctx, const int16_t *pcm, int count,
           char *text, int capacity) {
    if (count <= 0 || count > 16 * 16000) return -1;
    float *samples = malloc(count * sizeof(float));
    if (!samples) return -1;
    int peak = 0;
    for (int i = 0; i < count; i++) {
        if (abs(pcm[i]) > peak) peak = abs(pcm[i]);
        samples[i] = pcm[i] / 32768.0f;
    }
    if (peak < 32) {
        free(samples);
        text[0] = 0;
        return 0;
    }
    struct whisper_full_params params = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    params.language = "en";
    params.no_context = true;
    params.no_timestamps = true;
    params.single_segment = true;
    params.print_progress = params.print_timestamps = false;
    params.greedy.best_of = 1;
    params.suppress_nst = true;
    params.temperature_inc = 0;
    params.n_threads = 4;
    // Whisper uses 50 audio positions per second. Keep enough padding to
    // avoid clipping the tail without encoding a full 30-second window.
    params.audio_ctx = 320 + (count + 319) / 320;
    int status = whisper_full(ctx, params, samples, count);
    free(samples);
    if (status != 0) return -1;
    int used = 0;
    for (int i = 0; i < whisper_full_n_segments(ctx); i++) {
        const char *segment = whisper_full_get_segment_text(ctx, i);
        int length = strlen(segment);
        if (used + length >= capacity) return -1;
        memcpy(text + used, segment, length);
        used += length;
    }
    text[used] = 0;
    return 0;
}
"""


class LiveWhisper:
    def __init__(self):
        with tempfile.TemporaryDirectory(prefix='liquidify-') as folder:
            adapter = str(Path(folder) / 'live.dylib')
            prefix = Path(binary('whisper-cli')).parent.parent
            subprocess.run(['/usr/bin/clang', '-dynamiclib', '-O2', '-I' + str(prefix / 'include'),
                            '-L' + str(prefix / 'lib'), '-lwhisper', '-lggml', '-x', 'c', '-', '-o', adapter],
                           input=ADAPTER.encode(), check=True, timeout=30)
            self.lib = ctypes.CDLL(adapter)
        self.lib.load_model.argtypes = [ctypes.c_char_p]
        self.lib.load_model.restype = ctypes.c_void_p
        self.lib.decode.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int,
                                    ctypes.c_char_p, ctypes.c_int]
        self.ctx = self.lib.load_model(bytes(PREVIEW_MODEL))
        if not self.ctx:
            raise OSError('Cannot load local dictation model')

    def decode(self, audio):
        text = ctypes.create_string_buffer(8192)
        if self.lib.decode(self.ctx, audio, len(audio) // 2, text, len(text)):
            raise OSError('Whisper decode failed')
        return text.value.decode('utf-8', errors='replace').strip()


live_model = None


def prepare_model():
    global live_model
    if sys.platform != 'darwin':
        live_model = False
        return
    try:
        live_model = LiveWhisper()
    except (OSError, subprocess.SubprocessError) as error:
        print('Using CLI for live dictation:', error, file=sys.stderr)
        live_model = False


FILLER = re.compile(r"(?<![\w’'-])u+(?:m+|h+)(?![\w’'-]),?", re.I)


def clean(raw):
    # Keep repetitions, compound words such as "uh-huh", and ambiguous fillers.
    result = FILLER.sub('', raw)
    if result == raw:
        return raw.strip()
    result = re.sub(r' +([.,!?;:])', r'\1', result)
    result = re.sub(r'[,;:]+(?=[.?!])', '', result)
    result = re.sub(r' {2,}', ' ', result).strip()
    result = re.sub(r'^[.,!?;:]+\s*', '', result)
    return result if re.search(r'\w', result) else ''


def transcribe(audio, offset=None, pcm=False):
    if pcm:
        samples = audio
    else:
        decoded = subprocess.run(
            [binary('ffmpeg'), '-loglevel', 'error', '-f', 'webm',
             '-i', 'pipe:0', '-t', '301', '-ac', '1', '-ar', '16000', '-f', 's16le', 'pipe:1'],
            input=audio, timeout=25, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        samples = decoded.stdout
    end = len(samples) // 2
    model = MODEL
    if offset is not None:
        if not pcm:
            samples = samples[offset * 2:(offset + 16 * 16000) * 2]
        end = offset + len(samples) // 2
        if live_model is None:
            prepare_model()
        if live_model:
            raw = live_model.decode(samples)
            return {'raw': raw, 'clean': clean(raw), 'end': end}
        model = PREVIEW_MODEL
    with tempfile.TemporaryDirectory(prefix='liquidify-') as folder:
        wav = str(Path(folder) / 'voice.wav')
        with wave.open(wav, 'wb') as out:
            out.setparams((1, 2, 16000, 0, 'NONE', ''))
            out.writeframes(samples)
        result = subprocess.run([binary('whisper-cli'), '-m', str(model),
                                 '-f', wav, '-l', 'en', '-nt', '-np', '-ng'],
                                capture_output=True, text=True, timeout=300, check=True)
        raw = ' '.join(line.strip() for line in result.stdout.splitlines() if line.strip())
        return {'raw': raw, 'clean': clean(raw), 'end': end}


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, data, mime='application/json'):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header('Content-Type', mime + '; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Frame-Options', 'DENY')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.headers.get('Host') != HOST:
            return self.send_error(403)
        path = self.path.partition('?')[0]
        if path in ('/', '/Liquidify.html', '/index.html'):
            return self.reply(200, (ROOT / 'Liquidify.html').read_bytes(), 'text/html')
        if path == '/health':
            return self.reply(200, {'liquidify': True, 'voiceMatch': voice_filter is not None, 'dictation': ready()})
        self.send_error(404)

    def do_POST(self):
        if self.path not in ('/transcribe', '/preview', '/voiceprint') or self.headers.get('Host') != HOST or self.headers.get('Origin') != URL:
            return self.send_error(403)
        if not ready():
            return self.reply(503, {'error': 'Run setup.py in the Liquidify folder to enable dictation.'})
        size = self.headers.get('Content-Length', '')
        if len(size) > 9 or not size.isdecimal() or not 0 < int(size) <= 12000000:
            return self.reply(413, {'error': 'Try a shorter recording.'})
        pcm = self.headers.get_content_type() == 'audio/pcm'
        limit_seconds = 305 if self.path == '/transcribe' else 16
        if pcm and (int(size) % 2 or int(size) > limit_seconds * 32000):
            return self.reply(400, {'error': 'Expected mono 16 kHz PCM within the recording limit.'})
        offset = None
        lock = BUSY
        if self.path == '/preview':
            start = self.headers.get('X-Start-Sample', '0')
            if not start.isdecimal() or len(start) > 8:
                return self.send_error(400)
            offset = int(start)
            lock = PREVIEW_BUSY
        # A previous recording can still be decoding after its browser tab closes.
        # Let final recordings wait for the decoder. Stale previews can be skipped.
        wait = 300 if self.path == '/transcribe' else 1
        if not lock.acquire(timeout=wait):
            return self.reply(409, {'error': 'Whisper is busy. Retry in a moment.'})
        try:
            self.connection.settimeout(30)
            audio = self.rfile.read(int(size))
            if len(audio) != int(size):
                return self.send_error(400)
            profile = self.headers.get('X-Liquidify-Voice')
            if profile or self.path == '/voiceprint':
                if not voice_filter or not pcm:
                    return self.reply(503, {'error': 'Voice matching unavailable. Check your local models.'})
            if self.path == '/voiceprint':
                return self.reply(200, {'profile': voice_filter.enroll(audio)})
            if pcm and voice_filter:
                audio = voice_filter.filter(audio, profile)
                if not audio:
                    return self.reply(200, {'clean': '', 'raw': '', 'end': int(size) // 2})
            self.reply(200, transcribe(audio, offset, pcm))
        except ValueError as error:
            self.reply(400, {'error': str(error)})
        except (BrokenPipeError, ConnectionResetError):
            return
        except (OSError, subprocess.SubprocessError):
            self.reply(500, {'error': 'Could not transcribe this recording. Check Whisper and retry.'})
        finally:
            lock.release()


if __name__ == '__main__':
    launch = '--open' in sys.argv and sys.platform == 'darwin'
    try:
        server = ThreadingHTTPServer(('127.0.0.1', 8767), Handler)
    except OSError:
        if not launch:
            raise
        with urllib.request.urlopen(URL + '/health', timeout=2) as response:
            if not json.load(response).get('liquidify'):
                raise
        subprocess.run(['open', '-a', 'Google Chrome', URL], check=True)
    else:
        if ready():
            prepare_model()
        else:
            print('Writing mode. Run setup.py to enable local dictation.')
        if launch:
            subprocess.Popen(['open', '-a', 'Google Chrome', URL])
        print('Liquidify is running at', URL, '— keep this window open.')
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            server.server_close()
