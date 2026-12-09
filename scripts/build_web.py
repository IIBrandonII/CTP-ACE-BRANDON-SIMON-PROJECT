"""Build the browser assets from explicitly ordered, dependency-free source sections.

One native ES module and one CSS cascade remain the serving contract. The
sections share that module's lexical scope; their order is part of the build.
Do not load them separately in a browser. No Node or bundler is required.
"""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
TARGETS = ('web/assets/app.js', 'theme/scholytics.css')


def assemble(root=ROOT):
    source = root / 'frontend'
    manifest = json.loads((source / 'bundles.json').read_text(encoding='utf-8'))
    if set(manifest) != set(TARGETS):
        raise ValueError('Bundle manifest must declare exactly the served JS and CSS assets.')
    used = set()
    outputs = {}
    for target in TARGETS:
        suffix = Path(target).suffix
        parts = manifest[target]
        if not isinstance(parts, list) or not parts:
            raise ValueError(f'No source sections declared for {target}')
        chunks = []
        for part in parts:
            rel = Path(part)
            path = (source / rel).resolve()
            if rel.is_absolute() or not path.is_relative_to(source.resolve()) or path.suffix != suffix or path in used:
                raise ValueError(f'Invalid or duplicate source section: {part}')
            used.add(path)
            chunks.append(path.read_bytes())
        outputs[target] = b''.join(chunks)
    discovered = {p.resolve() for p in source.rglob('*') if p.is_file() and p.suffix in ('.js', '.css')}
    if used != discovered:
        raise ValueError('All JS and CSS source sections must occur exactly once in the manifest.')
    return outputs


def build(check=False):
    from scripts.preview import build as build_preview

    outputs = assemble(ROOT)
    stale = []
    for target, content in outputs.items():
        path = ROOT / target
        if not path.exists() or path.read_bytes() != content:
            if check:
                stale.append(target)
            else:
                path.write_bytes(content)
    if stale:
        print('Stale frontend assets: ' + ', '.join(stale))
        return 1
    preview = ROOT / 'artifacts/preview.html'
    if check:
        with TemporaryDirectory() as tmp:
            generated = Path(tmp) / 'preview.html'
            build_preview(generated)
            if not preview.exists() or preview.read_bytes() != generated.read_bytes():
                print('Stale offline preview: artifacts/preview.html')
                return 1
    else:
        build_preview(preview)
    print('Frontend bundles and fictional offline preview ' + ('verified.' if check else 'built.'))
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='Verify generated output without writing.')
    return build(parser.parse_args().check)


if __name__ == '__main__':
    raise SystemExit(main())
