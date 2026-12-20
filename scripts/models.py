"""Pinned Hugging Face assets. Only the prepare command downloads files."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
LOCAL = ROOT / '.local'
MODELS = LOCAL / 'modelos'
WHISPER = Path.home() / 'whisper-models/ggml-large-v3-turbo.bin'
LOCK = json.loads((ROOT / 'models.lock.json').read_text())


def digest(path, git_blob=False):
    h = hashlib.sha1(f'blob {path.stat().st_size}\0'.encode()) if git_blob else hashlib.sha256()
    with path.open('rb') as stream:
        while data := stream.read(1024 * 1024):
            h.update(data)
    return h.hexdigest()


def assets(download=False):
    for folder, item in LOCK.items():
        for name, expected in item['files'].items():
            path = MODELS / folder / name
            if path.is_file() and digest(path, len(expected) == 40) == expected:
                continue
            if not download:
                raise ValueError(f'Arquivo ausente ou divergente: {path}')
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_name(path.name + '.part')
            url = f"https://huggingface.co/{item['repo']}/resolve/{item['rev']}/{name}"
            print('Baixando', folder, name, flush=True)
            subprocess.run(['curl', '-fsSL', '--retry', '4', '--connect-timeout', '30',
                            '--max-time', '1800', '-o', tmp, url], check=True)
            if digest(tmp, len(expected) == 40) != expected:
                raise ValueError(f'Falha de integridade: {path}')
            tmp.replace(path)


NATIVE = ROOT / 'swift/.build/release/Audio'
PYTHON = ROOT / '.venv/bin/python'
WHISPER_HASH = '1fc70f774d38eb169993ac391eea357ef47c88757ef72ee5943879b7e8e2bc69'


def prepare():
    if not PYTHON.exists():
        subprocess.run(['uv', 'venv', '--python', '3.12', ROOT / '.venv'], check=True)
    subprocess.run(['uv', 'pip', 'sync', '--python', PYTHON, ROOT / 'requirements.txt'], check=True)
    subprocess.run(['swift', 'build', '--package-path', ROOT / 'swift', '--force-resolved-versions',
                    '-c', 'release', '-j', '3'], check=True)
    subprocess.run([NATIVE, 'install'], check=True)
    assets(download=True)
