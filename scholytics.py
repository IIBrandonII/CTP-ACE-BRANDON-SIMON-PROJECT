#!/usr/bin/env python3
"""Cross-platform operator CLI. Run from any directory with Python 3.13+."""
import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
import venv

ROOT = Path(__file__).resolve().parent
ENV = ROOT / '.venv'
PY = ENV / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')


def run(args, *, env=None):
    return subprocess.call([str(x) for x in args], cwd=ROOT, env=env)


def dependency_requirements(*, runtime_only=False, research=False):
    """Select pinned groups from the single requirements.txt source of truth."""
    groups = {'01': [], '02': [], '03': []}
    section = None
    for raw in (ROOT / 'requirements.txt').read_text(encoding='utf-8').splitlines():
        line = raw.strip()
        if line.startswith('# ') and line[2:4] in groups and line[4:7] == ' | ':
            section = line[2:4]
        elif line and not line.startswith('#'):
            if section is None:
                raise ValueError('Dependency must be inside a numbered requirements section.')
            groups[section].append(line)
    if not all(groups.values()):
        raise ValueError('requirements.txt must contain all three dependency sections.')
    selected = ['01']
    if not runtime_only:
        selected.append('02')
    if research:
        selected.append('03')
    return [requirement for group in selected for requirement in groups[group]]


def launch_server(py, mode, host, port):
    """Use one foreground server process on POSIX (no waiting launcher traceback)."""
    env = dict(os.environ, PYTHONUTF8='1', SCHOLYTICS_MODE=mode)
    command = [str(py), '-m', 'uvicorn', 'app.main:app', '--host', host,
               '--port', str(port), '--no-access-log', '--timeout-graceful-shutdown', '10']
    if os.name == 'posix':
        os.chdir(ROOT)
        os.execve(command[0], command, env)
    # Windows console sends Ctrl+C to both processes. Let Uvicorn finish its shutdown.
    with subprocess.Popen(command, cwd=ROOT, env=env) as child:
        try:
            return child.wait()
        except KeyboardInterrupt:
            try:
                return child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                child.terminate()
                return child.wait()


def main():
    try:
        return _main()
    except KeyboardInterrupt:
        print('Operation cancelled.', file=sys.stderr, flush=True)
        return 130


def _main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--system-python', action='store_true', help='Use current Python instead of .venv (advanced).')
    sub = parser.add_subparsers(dest='command', required=True)
    start = sub.add_parser('start', help='Fresh setup, verify bundled data, test and run evidence locally')
    start.add_argument('--skip-data', action='store_true', help='Deprecated: bundled snapshot requires no downloads')
    start.add_argument('--skip-tests', action='store_true', help='Skip regression checks (not recommended)')
    start.add_argument('--no-serve', action='store_true', help='Finish after checks without starting the server')
    start.add_argument('--port', type=int, default=8000)
    start.add_argument('--mode', choices=['evidence','research'], default='evidence')
    setup = sub.add_parser('setup', help='Create isolated virtual environment and install dependencies')
    setup.add_argument('--runtime-only', action='store_true')
    setup.add_argument('--research',action='store_true',help='Also install scientific rebuild dependencies (Python 3.13 recommended)')
    serve = sub.add_parser('run', help='Start local application')
    serve.add_argument('--mode', choices=['demo','live','research','evidence'], default='evidence')
    serve.add_argument('--host', default='127.0.0.1')
    serve.add_argument('--port', type=int, default=8000)
    sub.add_parser('test', help='Run automated regression suite')
    sub.add_parser('smoke', help='Run HTTP server smoke test')
    process = sub.add_parser('process-data', help='Verify receipts and process inputs');process.add_argument('--reviewed',type=Path)
    workflow = sub.add_parser('data', help='Download and process official sources');workflow.add_argument('--reviewed',type=Path)
    sub.add_parser('rebuild-research',help='Recompute bundled research evidence (run setup --research first)')
    sub.add_parser('check-data', help='Verify source file receipts and checksums')
    sub.add_parser('verify-release', help='Verify distributed file integrity before installation')
    migrate = sub.add_parser('migrate-data', help='Copy verified data from a previous release into this fresh project')
    migrate.add_argument('old_project', type=Path)
    sub.add_parser('preview', help='Rebuild frontend bundles and offline preview')
    build = sub.add_parser('build-web', help='Build deterministic frontend bundles and offline preview')
    build.add_argument('--check', action='store_true', help='Check generated artifacts without modifying them')
    acquire = sub.add_parser('download', help='Acquire official source snapshots')
    acquire.add_argument('--only', nargs='+')
    acquire.add_argument('--missing', action='store_true', help='Skip checksum-verified source families')
    register = sub.add_parser('register-source', help='Register a manually obtained official file')
    register.add_argument('source');register.add_argument('file',type=Path);register.add_argument('--publisher-url',required=True);register.add_argument('--period',required=True);register.add_argument('--attest',action='store_true',required=True)
    backup = sub.add_parser('backup', help='Back up database using SQLite online backup')
    backup.add_argument('output', type=Path)
    backup.add_argument('--mode', choices=['demo','live'], default='live')
    args = parser.parse_args()
    if sys.version_info < (3, 13):
        parser.error('Python 3.13 or newer is required.')
    if args.command == 'verify-release':
        return run([sys.executable,'-m','scripts.verify_release'])
    if args.command == 'migrate-data':
        return run([sys.executable,'-m','scripts.operations','migrate-data',args.old_project.resolve()])
    if args.command == 'build-web':
        return run([sys.executable,'-m','scripts.build_web',*(['--check'] if args.check else [])])
    py = Path(sys.executable) if args.system_python else PY
    if args.command == 'start':
        if not 1 <= args.port <= 65535:parser.error('Port must be between 1 and 65535.')
        prefix=[sys.executable,ROOT/'scholytics.py',*(['--system-python'] if args.system_python else [])]
        steps=[['setup'],['check-data']]
        if not args.skip_tests:steps += [['test'],['smoke']]
        for step in steps:
            status=run([*prefix,*step])
            if status:return status
        if args.no_serve:return 0
        print(f'Bundled real evidence; no new downloads. Open http://127.0.0.1:{args.port}. Research indices are not approved safety scores.',flush=True)
        return launch_server(py, args.mode, '127.0.0.1', args.port)
    if args.command == 'setup':
        if not args.system_python and not PY.exists():
            venv.EnvBuilder(with_pip=True).create(ENV)
        try:
            requirements = dependency_requirements(runtime_only=args.runtime_only, research=args.research)
        except (OSError, ValueError) as error:
            parser.error(str(error))
        status = run([py, '-m', 'pip', 'install', '-c', ROOT / 'constraints-runtime.txt', *requirements])
        if status:return status
        if args.runtime_only:return 0
        return run([py,'-m','playwright','install','chromium'])
    if not py.exists():
        parser.error('Run python3 scholytics.py setup first (macOS/Linux), or py scholytics.py setup (Windows).')
    env = os.environ.copy()
    env['PYTHONUTF8'] = '1'
    if args.command == 'run':
        env['SCHOLYTICS_MODE'] = args.mode
        if not 1 <= args.port <= 65535:
            parser.error('Port must be between 1 and 65535.')
        if args.mode in ('demo','research') and args.host not in ('127.0.0.1','localhost','::1'):
            parser.error('Demo and research modes are for local evaluation; use a private staging container for remote review.')
        return launch_server(py, args.mode, args.host, args.port)
    if args.command == 'test':
        return run([py,'-m','scripts.test_cinematic','--junitxml=artifacts/qa/test-results.xml'],env=env)
    if args.command == 'smoke':
        return run([py,'-m','scripts.operations','smoke'],env=env)
    if args.command in ('rebuild-research','process-data','data'):
        if getattr(args,'reviewed',None):parser.error('The bundled snapshot is rebuilt from its own verified sources; reviewed legacy import is separate.')
        return run([py,'-m','scripts.research'],env=env)
    if args.command == 'check-data':
        status=run([py,'-m','scripts.operations','check-data'],env=env)
        if status:return status
        return run([py,'-m','scripts.operations','verify-snapshot'],env=env)
    if args.command == 'preview':
        return run([py,'-m','scripts.build_web'],env=env)
    if args.command == 'download':
        if (ROOT/'data/analytics-data/release_manifest.json').exists():parser.error('This release is a frozen verified snapshot. Do not refresh it in place; use a separate research workspace.')
        return run([py,'-m','scripts.data','download',*(['--only',*args.only] if args.only else []),*(['--missing'] if args.missing else [])],env=env)
    if args.command == 'register-source':
        if (ROOT/'data/analytics-data/release_manifest.json').exists():parser.error('Frozen release: use a separate research workspace for new sources.')
        return run([py,'-m','scripts.data','register-source',args.source,args.file.resolve(),'--publisher-url',args.publisher_url,'--period',args.period,'--attest'],env=env)
    if args.command == 'backup':
        env['SCHOLYTICS_MODE']=args.mode
        return run([py,'-m','scripts.operations','backup',args.output.resolve()],env=env)
    return 2

if __name__ == '__main__':
    raise SystemExit(main())
