import json
import os
import shutil
import subprocess
import wave
import zipfile

from models import digest

CASES = ('reuniao-01', 'reuniao-02')
OFFLINE = ['/usr/bin/sandbox-exec', '-p', '(version 1)(allow default)(deny network-outbound (remote ip "*:*"))']


def single(folder, stem):
    files = [p for p in folder.glob(stem + '.*') if p.is_file()]
    if len(files) != 1 or not files[0].stat().st_size or not os.access(files[0], os.R_OK):
        raise ValueError(f'Esperado um único arquivo legível {folder}/{stem}.*')
    return files[0]


def inspect_case(folder):
    audio = single(folder, 'audio')
    ref = single(folder, 'referencia')
    # Never parse the reference text. Only check that a DOCX is a Word container.
    if ref.suffix.lower() == '.docx':
        with zipfile.ZipFile(ref) as doc:
            if 'word/document.xml' not in doc.namelist():
                raise ValueError(f'DOCX inválido em {folder.name}')
    probe = subprocess.check_output(OFFLINE + [
        'ffprobe', '-v', 'error', '-protocol_whitelist', 'file', '-select_streams', 'a',
        '-show_entries', 'stream=index,duration,start_time:format=duration', '-of', 'json', audio])
    info = json.loads(probe)
    tracks = info['streams']
    choice = folder / 'trilha.txt'
    if not tracks or (len(tracks) > 1 and not choice.exists()):
        raise ValueError(f'{folder.name}: indique o índice da mixagem em trilha.txt. Opções: {tracks}')
    index = int(choice.read_text().strip()) if choice.exists() else tracks[0]['index']
    track = next((t for t in tracks if t['index'] == index), None)
    if track is None:
        raise ValueError(f'Trilha {index} inválida em {folder.name}')
    seconds = float(track.get('duration', info['format'].get('duration', 0)))
    if not 0 < seconds < float('inf'):
        raise ValueError(f'Duração inválida em {folder.name}')
    return dict(audio=str(audio), reference=str(ref), sha256=digest(audio), track=index,
                source_start=track.get('start_time'), seconds=seconds,
                stream_duration='duration' in track)


def inputs(local):
    cases, errors = {}, []
    for name in CASES:
        try:
            cases[name] = inspect_case(local / 'entradas' / name)
        except (ValueError, OSError, subprocess.CalledProcessError, zipfile.BadZipFile) as exc:
            errors.append(str(exc))
    if errors:
        raise ValueError('\n'.join(errors))
    needed = sum(c['seconds'] * 32000 for c in cases.values()) + 1024**3
    if shutil.disk_usage(local).free < needed:
        raise ValueError('Espaço insuficiente para WAVs e margem de 1 GiB')
    return cases


def decode_command(case, dest):
    return ['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-protocol_whitelist', 'file',
            '-i', case['audio'], '-map', f"0:{case['track']}", '-vn', '-ac', '1',
            '-ar', '16000', '-c:a', 'pcm_s16le', '-f', 'wav', dest]


def duration(path, case):
    with wave.open(str(path), 'rb') as reader:
        if (reader.getnchannels(), reader.getframerate(), reader.getsampwidth()) != (1, 16000, 2):
            raise ValueError('Esperado WAV mono PCM 16 kHz 16 bits')
        ms = round(reader.getnframes() / 16)
    if ms <= 0 or (case['stream_duration'] and abs(ms - case['seconds'] * 1000) > 500):
        raise ValueError('Duração decodificada incompatível com a faixa de origem')
    return ms
