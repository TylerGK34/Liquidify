# Liquidify

Rewrite a draft one paragraph at a time. Keep the original and your rewrite side by side, type or dictate changes, and pick up where you left off. Your library starts empty.

## Run with ChatGPT or Codex

Give a desktop assistant with local file and terminal access the downloaded ZIP or extracted folder and say “Read AGENTS.md and run Liquidify on my computer.” See [AGENTS.md](AGENTS.md) for the full steps. A web chat alone cannot launch an app on your computer.

## Run a downloaded copy

Unzip the source, open a terminal in the folder containing `liquidify.py`, and run `python3 liquidify.py` with Python 3.9 or newer. Leave it running and open http://127.0.0.1:8767/ in Chrome. Use this exact address for dictation and consistent draft storage. Writing works without speech models. See the source installation section for dictation.

[Download just the source](https://github.com/TylerGK34/Liquidify/archive/refs/heads/main.zip) for a smaller ZIP. No GitHub account is required.

## Open on Mac

1. [Download Liquidify for Mac](https://github.com/TylerGK34/Liquidify/releases/latest/download/Liquidify-Complete-Mac.zip) (638 MB). Use an Apple silicon Mac running macOS 14 or later with [Google Chrome](https://www.google.com/chrome/).
2. Unzip, move **Liquidify.app** to Applications and double-click it. The app is ad hoc signed and has no Apple notarization. macOS may block first launch.
3. Liquidify opens Chrome at [127.0.0.1:8767](http://127.0.0.1:8767/). Choose **Dictate** and allow microphone access when prompted. Both English speech models run locally and are included. No Python, Homebrew or additional speech downloads are needed.
4. Leave the app running while writing. Click its Dock icon to reopen Chrome. Quit Liquidify from the Dock when finished. If upgrading from the script version, stop that server first with Control+C and use the same Chrome profile to keep your library.

## Bring your own writing

- Choose **New essay**. Paste your text, drop in a UTF-8 `.txt` file up to 15 MB, or use **Dictate**. For Word, Google Docs or PDF, copy and paste the text. Each nonempty line becomes a paragraph, even when single and double breaks are mixed. If a paste loses its formatting, blocks over 450 words are split into shorter sections by default. Uncheck the option to preserve long paragraphs. Check the count before starting. Existing essays stay unchanged.
- Select **Start rewriting**. Use **Complete & next** to advance or **Complete & copy** to put a section on the clipboard. Add a Google Doc link in **Tools** to open it when copying, then paste the text yourself.
- Check **Stats** for progress. When finished, select **Copy full essay**.
- Back up each essay with **Tools → Download progress**. To restore a copy, select **Import progress** from the welcome screen or **New essay** dialog.

Chrome saves drafts in this browser profile at the local address above. If you change devices, clear site data or use a private window, you can lose access to your work. Download a backup before making changes. Large essays may exceed browser storage even if they fit the file limit. If a save fails, download progress before closing the page. Keep backups private because they contain the original text, edits and any document link.

## Optional source installation for developers

Skip this section when using the Mac app. For the script version, install Python 3.9+ and run `zsh "Start Liquidify.command"`.

The optional setup installs missing [FFmpeg](https://ffmpeg.org/) and [whisper.cpp](https://github.com/ggml-org/whisper.cpp) tools using Homebrew on macOS. It downloads about 636 MB of [English speech models](https://huggingface.co/ggerganov/whisper.cpp/tree/main) in addition to those tools. Setup verifies both models with SHA-256 and stores them in `~/.liquidify/models`. Set `LIQUIDIFY_MODEL_DIR` before setup and launch to use an existing folder containing `ggml-base.en.bin` and `ggml-small.en.bin`.

Click **Dictate** or press **Control+Shift+Space** and allow Chrome microphone access. Liquidify processes the audio on your computer using a smaller model for live transcription and a larger one as a fallback. Stop recording to insert the transcript at the cursor. Review the result before completing the paragraph. No cloud speech account or API key is needed.

If dictation is unavailable, stop the server, run `python3 setup.py` in the extracted folder and relaunch. Opening the HTML file directly skips the speech server and uses separate browser storage.

### Manual launch

Run `python3 liquidify.py` from the extracted folder and open the local address above in Chrome. The server uses the Python standard library and listens only on the loopback interface. On systems without Homebrew, install `ffmpeg` and `whisper-cli` on your PATH before running the optional `python3 setup.py`. The launcher and testing target macOS.

### Build the Apple silicon app

On Apple silicon with Xcode Command Line Tools, CMake and the two verified models installed, run `mkdir -p ../build` and `bash mac/build.sh ../build` from the repository root. This builds whisper.cpp 1.9.4 and produces an ad hoc signed Liquidify.app. Use an empty build directory on APFS.

### My voice only

The browser filters brief clicks and steady background noise. The Python server also supports local speaker matching when its Python environment includes NumPy and ONNX Runtime and the compatible OpenWhispr models are available. The native Mac launcher uses the browser filter alone.

The server looks in `/Applications/OpenWhispr.app/Contents/Resources/bin/diarization-models`. To use another folder, set `LIQUIDIFY_VOICE_MODELS` to a directory containing `silero_vad.onnx` with x/h/c inputs and `3dspeaker_speech_campplus_sv_zh_en_16k-common_advanced.onnx`. Restart the Python server after changing models.

Open an essay in Chrome and choose **Tools → Set up my voice**. Speak alone for 10 seconds in a quiet room. Liquidify saves a numerical voice profile in this browser and sends it to the local server during dictation. The enrollment recording is discarded. Choose **Remove profile** to turn off matching. Short phrases and overlapping voices or vocals can cause mistakes.
