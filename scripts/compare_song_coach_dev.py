"""Compare identical tracked non-browser coaching tests with an untouched local Dev snapshot.

Never modifies a worktree, git ref, review workspace or cloud configuration.
Snapshot and test outputs are confined to .preview_data/regression-comparison.
"""
import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / '.preview_data' / 'regression-comparison'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('side', choices=['dev', 'branch'])
    args = parser.parse_args()
    commit = subprocess.check_output(['git', 'rev-parse', 'origin/Dev'], cwd=ROOT, text=True).strip()
    OUT.mkdir(parents=True, exist_ok=True)
    snapshot = OUT / ('dev-' + commit[:12])
    if args.side == 'dev' and not (snapshot / '.snapshot-complete').exists():
        snapshot.mkdir(exist_ok=True)
        archive = subprocess.check_output(['git', 'archive', '--format=zip', commit], cwd=ROOT)
        with zipfile.ZipFile(io.BytesIO(archive)) as files:
            for item in files.infolist():
                target = (snapshot / item.filename).resolve()
                if not target.is_relative_to(snapshot.resolve()):
                    raise RuntimeError('Unsafe archive entry')
            files.extractall(snapshot)
        (snapshot / '.snapshot-complete').write_text(commit, encoding='utf-8')
    names = subprocess.check_output(['git', 'ls-tree', '-r', '--name-only', commit, 'tests'], cwd=ROOT, text=True).splitlines()
    tests = [n for n in names if n.startswith('tests/test_song_coach') and n.endswith('.py')
             and '_apptest' not in n and '_browser' not in n]
    # Existing shared-state check; same test source on both sides.
    tests += ['tests/test_groove_choice_kept_20261129.py']
    cwd = snapshot if args.side == 'dev' else ROOT
    data = OUT / (args.side + '-data')
    data.mkdir(exist_ok=True)
    secrets = data / 'empty-secrets.toml'
    secrets.write_text('# No production credentials\n', encoding='utf-8')
    env = {k: v for k, v in os.environ.items() if not k.startswith(('SUITE_SUPABASE_', 'SUPABASE_', 'SUITE_USER_', 'SUITE_AUTH_'))}
    env.update(MUSIC_APP_DATA_DIR=str(data), SUITE_AUTH_ENABLED='false', SUITE_USER_ID='test_user',
               STREAMLIT_SECRETS_FILES=json.dumps([str(secrets)]), PYTHONPATH=str(cwd))
    (OUT / (args.side + '-manifest.json')).write_text(json.dumps(dict(commit=commit, tests=tests, snapshot=str(cwd)), indent=2), encoding='utf-8')
    with (OUT / (args.side + '.log')).open('w', encoding='utf-8') as log:
        # Some legacy files embed a browser class despite their file names.
        # Keep this comparison entirely local/non-browser; full-app acceptance
        # remains a separately recorded manual/CUA activity.
        result = subprocess.run([sys.executable, '-m', 'pytest', '-q', '--tb=short', '-k', 'not TestBrowserTransport',
                                 '--junitxml=' + str(OUT / (args.side + '.xml')), *tests], cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT)
    print(args.side, 'exit', result.returncode, 'report', OUT / (args.side + '.xml'))
    return result.returncode


if __name__ == '__main__':
    raise SystemExit(main())
