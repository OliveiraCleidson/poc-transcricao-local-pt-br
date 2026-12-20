# Local transcription benchmark for Brazilian Portuguese

[Português (Brasil)](README.md) · [English](README.en.md) · [Español](README.es.md)

This proof of concept compares four transcription engines on macOS. For each recording, FFmpeg creates a mono 16 kHz, 16-bit WAV and preserves the pauses. [FluidAudio](https://github.com/FluidInference/FluidAudio) runs Community-1 speaker diarization once. Diarization groups time intervals by voice without identifying anyone by name.

The queue runs one engine at a time in this order.

1. Whisper Large V3 Turbo via whisper.cpp with Portuguese selected.
2. SpeechTranscriber with the macOS pt-BR speech resources.
3. Parakeet PT-BR with an INT8 encoder on Core ML.
4. TAGARELA V2 INT8 with ONNX Runtime on CPU and Silero for voice activity detection.

The [alignment code](scripts/alignment.py) assigns each word or segment to the voice with the longest overlap. Ties and simultaneous voices get the label `ambíguo` (ambiguous). Unmatched passages get `sem atribuição` (unassigned).

## Set up the environment

Use an Apple Silicon Mac with macOS 26 or later, Swift 6.2 or later, Python 3.12 or later, Git, uv, curl, ffmpeg, ffprobe, sandbox-exec and [whisper-cli](https://github.com/ggml-org/whisper.cpp). Use a Git clone because the queue records the current commit. Commands, filenames and output labels are in Portuguese.

```sh
git clone https://github.com/OliveiraCleidson/poc-transcricao-local-pt-br.git
cd poc-transcricao-local-pt-br
mkdir -p "$HOME/whisper-models"
model="$HOME/whisper-models/ggml-large-v3-turbo.bin"
if [ ! -f "$model" ]; then
  curl -fL 'https://huggingface.co/ggerganov/whisper.cpp/resolve/5359861c739e955e79d9a303bcbc70fb988958b1/ggml-large-v3-turbo.bin' -o "$model"
fi
echo "1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69  $model" | shasum -a 256 -c - &&
  python3 scripts/benchmark.py preparar
```

Setup uses the internet to install dependencies, build the Swift executable and fetch models. [models.lock.json](models.lock.json) pins revisions and hashes for the additional weights. macOS manages its native speech model. The queue blocks outbound IP connections from inference processes.

## Run with your own files

Use two recordings you have permission to process. Each folder needs a final mix with all voices on one track and a reference transcript for manual comparison. Keep the names below and use the extensions that match your files.

```text
.local/entradas/
  reuniao-01/
    audio.mp4
    referencia.vtt
  reuniao-02/
    audio.m4a
    referencia.docx
```

For multiple audio tracks, use `ffprobe` to find the absolute stream index of the final mix and write it to `trilha.txt` in the same folder. The queue checks for the reference file and verifies the container structure for DOCX files. The engines never receive the reference text.

```sh
python3 scripts/benchmark.py verificar
python3 scripts/benchmark.py executar --rodada r01
```

Open `.local/resultados/r01/indice.md`. Each engine produces `original.json`, `transcricao.json`, `diarizada.json` and `diarizada.md`. Normalized times are in milliseconds. Speaker numbers apply only within each recording. Evaluate quality separately by comparing the outputs with the audio and reference.

- **Standalone time** includes conversion, diarization and one engine. Adding all four totals would count the shared steps four times.
- **RTF** divides standalone time by audio duration. A value below 1 means processing was faster than playback.
- **RSS** measures the child process's peak resident memory. System services may use additional memory.

After an interruption, check `execucao.json` and run `python3 scripts/benchmark.py retomar --rodada r01`. The queue checks the environment, recordings and completed outputs before resuming. Use a new run ID if the code or inputs change. System updates can affect results.

## Tests and privacy

Tests use temporary synthetic media and require no models. Media tests need FFmpeg and the macOS sandbox.

```sh
python3 -m unittest discover -s tests -v
```

Keep recordings, references, results and logs in `.local/`, outside Git. Logs may contain local paths and speech excerpts. Use synthetic examples when reporting issues. This repository contains code, tests, dependency files and documentation.
