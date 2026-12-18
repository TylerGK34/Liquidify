from pathlib import Path
import sys
import base64
import os

class VoiceFilter:
    """Silero speech detection and optional local CAMPPlus speaker matching."""

    def __init__(self, directory):
        import numpy as np
        import onnxruntime as ort
        ort.disable_telemetry_events()
        self.np = np
        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1

        def load(name):
            return ort.InferenceSession(str(directory / name), options, providers=['CPUExecutionProvider'])

        self.vad = load('silero_vad.onnx')
        self.speaker = load('3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx')
        # Kaldi log-mel features at 16 kHz, with 25 ms frames and 10 ms hop.
        self.window = np.hanning(400).astype('f') ** 0.85
        mel = np.log1p(np.fft.rfftfreq(512, 1/16000) / 700)
        edges = np.linspace(np.log1p(20/700), mel[-1], 82)
        distances = (mel[:, None] - edges[None, 1:-1]) / (edges[1] - edges[0])
        self.filters = np.maximum(0, 1 - abs(distances)).astype('f')

    def embedding(self, samples):
        np = self.np
        frames = np.lib.stride_tricks.sliding_window_view(samples, 400)[::160]
        frames = frames - frames.mean(axis=1, keepdims=True)
        frames[:, 1:] -= 0.97 * frames[:, :-1]
        frames[:, 0] *= 0.03
        power = abs(np.fft.rfft(frames * self.window, 512)) ** 2
        features = np.log(np.maximum(power @ self.filters, 1e-7)).astype('f')
        features -= features.mean(axis=0)
        vector = self.speaker.run(None, {'x': features[None]})[0][0]
        return vector / max(float(np.linalg.norm(vector)), 1e-8)

    def speech(self, samples):
        np = self.np
        h = c = np.zeros((2, 1, 64), dtype='f')
        blocks = np.pad(samples, (0, -len(samples) % 512)).reshape(-1, 512)
        scores = []
        for block in blocks:
            prob, h, c = self.vad.run(None, {'x': block[None], 'h': h, 'c': c})
            scores.append(float(prob[0, 0]))
        return np.array(scores) > 0.85

    def enroll(self, audio):
        np = self.np
        samples = np.frombuffer(audio, '<i2').astype('f') / 32768
        speech = self.speech(samples)
        if speech.sum() < 125:
            raise ValueError('Record at least four seconds of clear speech.')
        vector = self.embedding(samples)
        return base64.b64encode(vector.astype('<f4').tobytes()).decode()

    def filter(self, audio, profile):
        np = self.np
        samples = np.frombuffer(audio, '<i2').astype('f') / 32768
        speech = self.speech(samples)
        if speech.sum() < 4:
            return b''
        allowed = np.ones(len(speech), dtype=bool)
        if profile:
            reference = np.frombuffer(base64.b64decode(profile, validate=True), '<f4')
            if reference.size != 192 or not 0.99 < np.linalg.norm(reference) < 1.01:
                raise ValueError('Please record your voice profile again.')
            # Compare short phrases independently so a new speaker cannot
            # inherit a match from the beginning of a long recording.
            for start in range(0, len(speech), 64):
                region = speech[start:start + 64]
                end = min(len(samples), (start + 64) * 512)
                span = samples[start*512:end]
                threshold = 0.38 if len(span) < 18000 else 0.43
                if not region.any() or len(span) < 7200 or self.embedding(span) @ reference < threshold:
                    allowed[start:start + 64] = False
                    region[:] = False
        if not speech.any():
            return b''
        # Retain consonants just before and after detected speech.
        mask = np.convolve(speech.astype(int), np.ones(11), 'full')[5:len(speech)+5] > 0
        keep = np.repeat(mask & allowed, 512)[:len(samples)]
        result = np.frombuffer(audio, '<i2').copy()
        result[~keep] = 0
        return result.tobytes()


def load_filter():
    default = '/Applications/OpenWhispr.app/Contents/Resources/bin/diarization-models'
    directory = Path(os.environ.get('LIQUIDIFY_VOICE_MODELS', default))
    if directory.is_dir():
        try:
            return VoiceFilter(directory)
        except Exception as error:
            print('Optional voice matching unavailable:', error, file=sys.stderr)
    return None


voice_filter = load_filter()
