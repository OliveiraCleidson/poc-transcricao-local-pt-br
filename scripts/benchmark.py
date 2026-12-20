"""Local, single-worker meeting benchmark. No reference text enters the workers."""
import argparse
from contextlib import contextmanager
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time

from alignment import turns
from media import CASES, OFFLINE, decode_command, duration, inputs
from models import LOCAL, LOCK, NATIVE, PYTHON, ROOT, WHISPER, WHISPER_HASH, assets, digest, prepare
from results import ENGINES, WHISPER_FLAGS, command, export, save

STEPS = ('audio', 'diarizacao', *ENGINES)


def capture(*args):
    return subprocess.check_output(args, text=True, cwd=ROOT).strip()


@contextmanager
def exclusive(local):
    with (local / 'fila.lock').open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('Outra fila já está ativa nesta PoC.') from None
        yield handle.fileno()


def environment():
    assets()
    if digest(WHISPER) != WHISPER_HASH:
        raise ValueError('Whisper Large V3 Turbo divergente')
    capture(*OFFLINE, NATIVE, 'check')
    packages = capture('uv', 'pip', 'freeze', '--offline', '--python', PYTHON)
    if packages != (ROOT / 'requirements.txt').read_text().strip():
        raise ValueError('Dependências diferentes do lock. Execute preparar.')
    versions = {}
    for name in ('whisper-cli', 'ffmpeg', 'ffprobe'):
        binary = Path(shutil.which(name) or name).resolve(strict=True)
        versions[name] = dict(path=str(binary), sha256=digest(binary))
    code = [*ROOT.glob('scripts/*.py'), *ROOT.glob('swift/Sources/Audio/*.swift'),
            ROOT / 'swift/Package.swift', ROOT / 'swift/Package.resolved', ROOT / 'models.lock.json']
    return dict(macOS=capture('sw_vers'), chip=capture('sysctl', '-n', 'machdep.cpu.brand_string'),
                ram_bytes=int(capture('sysctl', '-n', 'hw.memsize')), python=platform.python_version(),
                worker_python=capture(PYTHON, '-V'), packages=packages.splitlines(),
                git=capture('git', 'rev-parse', 'HEAD'), binaries=versions, swift_binary=digest(NATIVE),
                code={str(p.relative_to(ROOT)): digest(p) for p in sorted(code)},
                fluid=json.loads((ROOT / 'swift/Package.resolved').read_text())['pins'][0]['state'],
                weights={k: v['repo'] + '@' + v['rev'] for k, v in LOCK.items()},
                whisper=dict(path=str(WHISPER), sha256=WHISPER_HASH, flags=WHISPER_FLAGS),
                locale='pt-BR', order=list(STEPS), tagarela='int8 CPU 4 threads, Silero 20s',
                parakeet='ptBR int8 CoreML, 1 chunk', diarizer='offline Community-1',
                audio='PCM mono 16 kHz 16 bits')


def pressure():
    return int(capture('sysctl', '-n', 'kern.memorystatus_vm_pressure_level'))


class CriticalMemory(RuntimeError):
    pass


def worker(args, fd, stats, logfile):
    level = pressure()
    stats['pressure'] = level
    if level >= 4:
        raise CriticalMemory('Pressão de memória crítica. Retome quando normalizar.')
    start = time.monotonic()
    next_check = start + 1
    with logfile.open('wb') as log:
        proc = subprocess.Popen(OFFLINE + args, pass_fds=(fd,), stdout=log, stderr=log,
                                env=dict(os.environ, HF_HUB_OFFLINE='1', OMP_NUM_THREADS='4',
                                         OPENBLAS_NUM_THREADS='1', PYTHONHASHSEED='0'))
        try:
            while True:
                pid, status, usage = os.wait4(proc.pid, os.WNOHANG)
                if pid:
                    proc.returncode = os.waitstatus_to_exitcode(status)
                    break
                time.sleep(0.02)
                if time.monotonic() >= next_check:
                    next_check = time.monotonic() + 1
                    stats['pressure'] = max(stats['pressure'], pressure())
                    if stats['pressure'] >= 4:
                        raise CriticalMemory('Pressão crítica durante a tarefa. Execução suspensa.')
        finally:
            if proc.returncode is None:
                proc.terminate()
                try:
                    proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()
    stats.update(worker_s=round(time.monotonic() - start, 4), rss_bytes=usage.ru_maxrss)
    if proc.returncode:
        raise RuntimeError(f'Processo terminou com código {proc.returncode}. Consulte o log local.')
    with logfile.open(errors='replace') as stream:
        stats.update(load_timing(stream))
    logfile.unlink()


def load_timing(stream):
    for line in stream:
        match = re.search(r'load_seconds=([0-9.e+-]+)|load time\s*=\s*([.0-9]+) ms', line)
        if match:
            return dict(load_s=float(match[1]) if match[1] else float(match[2]) / 1000)
    return {}


def task(folder, step, case, ms, fd, stats):
    audio = folder / 'audio.wav'
    with tempfile.TemporaryDirectory(dir=folder, prefix='.pendente-') as tmp:
        work = Path(tmp)
        raw = work / 'original.json'
        args = (decode_command(case, work / 'audio.wav') if step == 'audio'
                else command(step, audio, raw))
        worker(args, fd, stats, folder / (step + '.log'))
        start = time.monotonic()
        try:
            if step == 'audio':
                stats['duration_ms'] = duration(work / 'audio.wav', case)
            elif step == 'diarizacao':
                rows = turns(json.loads(raw.read_text()), ms)
                save(work / 'diarizacao.json', rows)
                raw.rename(work / 'diarizacao.original.json')
            else:
                export(step, work, json.loads((folder / 'diarizacao.json').read_text()), ms)
        except Exception:
            if raw.exists():
                failed = folder / f'falha-{step}-{time.time_ns()}.json'
                raw.rename(failed)
                stats['raw_failure'] = failed.name
            raise
        files = sorted(work.iterdir())
        target = folder if step in STEPS[:2] else folder / step
        stats['files'] = {str((target / p.name).relative_to(folder)): digest(p) for p in files}
        if target == folder:
            for p in files:
                p.replace(folder / p.name)
        else:
            if target.exists():  # Published just before an interruption, still unconfirmed.
                target.rename(folder / f'.anterior-{step}-{time.time_ns()}')
            work.rename(target)
        stats['export_s'] = round(time.monotonic() - start, 4)


def checkpoint(folder, report):
    tmp = folder / '.execucao.tmp'
    save(tmp, report)
    tmp.replace(folder / 'execucao.json')
    lines = [f"# {folder.name} — {report['status']}", '',
             f"Tempo da fila sem pausas entre retomadas: {report['elapsed_s']:.2f} s.", '',
             'RSS do processo em MiB. Total isolado inclui conversão e diarização uma vez.',
             'RTF é o total isolado dividido pela duração do áudio.']
    for name, tasks in report['tasks'].items():
        lines.extend(['', f'## {name}', '', '| Tarefa | Estado | Tempo (s) | RSS | Total isolado (s) | RTF |',
                      '|---|---|---:|---:|---:|---:|'])
        for step in STEPS:
            row = tasks.get(step, {})
            state = row.get('status', 'pendente')
            label = step
            total = rtf = '—'
            if state == 'ok' and step in ENGINES:
                label = f'[{step}]({name}/{step}/diarizada.md) · [JSON]({name}/{step}/diarizada.json)'
                seconds = sum(tasks[k]['seconds'] for k in ('audio', 'diarizacao', step))
                total = f'{seconds:.3f}'
                rtf = f"{seconds * 1000 / tasks['audio']['duration_ms']:.4f}"
            elif state == 'ok':
                path = 'audio.wav' if step == 'audio' else 'diarizacao.json'
                label = f'[{step}]({name}/{path})'
            rss = round(row['rss_bytes'] / 2**20, 1) if 'rss_bytes' in row else '—'
            lines.append(f"| {label} | {state} | {row.get('seconds', '—')} | {rss} | {total} | {rtf} |")
        for step, row in tasks.items():
            if 'error' in row:
                lines.append(f"\n- {step} — {row['error']}")
    tmp.write_text('\n'.join(lines) + '\n')
    tmp.replace(folder / 'indice.md')


def run(local, label, resume, cases, env, fd):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,63}', label):
        raise ValueError('Identificador de rodada inválido')
    folder = local / 'resultados' / label
    if resume:
        report = json.loads((folder / 'execucao.json').read_text())
        if report['inputs'] != cases or report['environment'] != env:
            raise ValueError('Entradas ou ambiente mudaram. Use uma nova rodada.')
        for name, tasks in report['tasks'].items():
            for step, row in tasks.items():
                if row['status'] == 'ok':
                    for rel, checksum in row['files'].items():
                        if digest(folder / name / rel) != checksum:
                            raise ValueError(f'Resultado alterado: {name}/{step}. Use nova rodada.')
    else:
        folder.mkdir(parents=True, exist_ok=False)
        report = dict(environment=env, inputs=cases, tasks={k: {} for k in CASES},
                      created=datetime.now().astimezone().isoformat(), elapsed_s=0)
    start, previous = time.monotonic(), report['elapsed_s']
    report['status'] = 'em execução'
    checkpoint(folder, report)
    try:
        for name in CASES:
            case_folder = folder / name
            case_folder.mkdir(exist_ok=True)
            tasks = report['tasks'][name]
            for step in STEPS:
                if tasks.get(step, {}).get('status') == 'ok':
                    continue
                requires = STEPS[:2] if step in ENGINES else (() if step == 'audio' else ('audio',))
                if any(tasks[k]['status'] != 'ok' for k in requires):
                    tasks[step] = dict(status='bloqueado')
                    continue
                print(name, step, flush=True)
                stats = tasks[step] = dict(status='em execução')
                checkpoint(folder, report)
                then = time.monotonic()
                try:
                    ms = tasks['audio'].get('duration_ms')
                    task(case_folder, step, cases[name], ms, fd, stats)
                    stats['status'] = 'ok'
                except (KeyboardInterrupt, CriticalMemory):
                    stats.update(status='interrompido', error='Retomar a fila após a interrupção.')
                    raise
                except Exception as exc:
                    stats.update(status='falha', error=str(exc))
                    print(f'{step}: {exc}', file=sys.stderr)
                finally:
                    stats['seconds'] = round(time.monotonic() - then, 4)
                    report['elapsed_s'] = round(previous + time.monotonic() - start, 4)
                    checkpoint(folder, report)
    finally:
        done = sum(t['status'] == 'ok' for tasks in report['tasks'].values() for t in tasks.values())
        report['status'] = ('completa' if done == len(CASES) * len(STEPS)
                            else 'parcial' if done else 'falha')
        checkpoint(folder, report)
        print(report['status'], folder / 'indice.md')
    return 0 if report['status'] == 'completa' else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    for name in ('preparar', 'verificar', 'executar', 'retomar'):
        sub = commands.add_parser(name)
        if name in ('executar', 'retomar'):
            sub.add_argument('--rodada', required=True)
    args = parser.parse_args()
    os.umask(0o077)
    LOCAL.mkdir(exist_ok=True)
    with exclusive(LOCAL) as fd:
        if args.action == 'preparar':
            for name in CASES:
                (LOCAL / 'entradas' / name).mkdir(parents=True, exist_ok=True)
            (LOCAL / 'resultados').mkdir(exist_ok=True)
            prepare()
        env = environment()
        print('Ambiente local verificado. Ordem:', ' → '.join(STEPS))
        if args.action == 'preparar':
            return 0
        cases = inputs(LOCAL)
        with tempfile.TemporaryFile(dir=LOCAL / 'resultados'):
            pass
        if args.action == 'verificar':
            for name, case in cases.items():
                print(name, case['seconds'], 's / trilha', case['track'])
            return 0
        return run(LOCAL, args.rodada, args.action == 'retomar', cases, env, fd)


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(130)
    except (OSError, RuntimeError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
