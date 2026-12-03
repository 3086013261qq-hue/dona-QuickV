"""Strict integration of the user-supplied stream-exp.1 source delta.

The attachment is reviewed input, never an executable installer. Existing dona
theme/observability are applied first; no whole-file upstream UI replacement.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def apply(files, patch, replace):
    lines = patch.splitlines(keepends=True)
    current, i = None, 0
    while i < len(lines):
        if lines[i].startswith('--- a/'):
            current = lines[i][6:].strip()
            if lines[i + 1].strip() != '+++ b/' + current: raise ValueError('Unexpected stream patch path')
            i += 2
        elif lines[i].startswith('@@ '):
            if current not in files: raise ValueError('Unexpected stream patch target')
            old, new = [], []
            i += 1
            while i < len(lines) and not lines[i].startswith(('@@ ', '--- a/')):
                line = lines[i]
                if line[0] in ' -': old.append(line[1:])
                if line[0] in ' +': new.append(line[1:])
                if line[0] not in ' +-': raise ValueError('Unexpected stream patch syntax')
                i += 1
            files[current] = replace(files[current].decode(), ''.join(old), ''.join(new)).encode()
        else: raise ValueError('Unexpected stream patch header')
    return files


def integrate(assets, overlay, original, original_overlay, *, verified, digest, replace):
    baseline = json.loads((ROOT / 'integration/stream-baseline-sha256.json').read_text())
    raw = {**{n: verified(m) for n, m in original['files'].items()},
           **{n: d for n, (d, _) in original_overlay.items()}}
    for name, sha in baseline.items():
        if digest(raw[name]) != sha: raise ValueError('Stream patch baseline mismatch: ' + name)
    patch = (ROOT / 'integration/stream-timeouts.patch').read_text(encoding='utf-8')
    apply(dict(raw), patch, replace)  # Audit against the exact attachment baseline.
    files = {**assets, **{n: d for n, (d, _) in overlay.items()}}
    apply(files, patch, replace)
    for name in assets: assets[name] = files[name]
    for name in overlay: overlay[name] = (files[name], overlay[name][1])
    # In aiohttp the SDK timeout is a total response timer, not an idle timer.
    # Let the existing RequestBudget enforce 900s instead of truncating at 600s.
    data, mode = overlay['app/http_options.py']
    data = replace(data.decode(), 'DEFAULT_TIMEOUT_MS = 600_000', 'DEFAULT_TIMEOUT_MS = 900_000')
    data = replace(data, '（600_000 ms = 10 分钟）', '（900_000 ms = 15 分钟）')
    overlay['app/http_options.py'] = (data.encode(), mode)
