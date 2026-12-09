"""Historical typography contract retained for regression triage."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
TYPE_SOURCE = ROOT / 'frontend/css/typography.css'
PROPERTIES = r'(?:font(?:-size|-weight|-family)?|line-height|letter-spacing)'
DECLARATION = re.compile(r'(?<![\w-])' + PROPERTIES + r'\s*:\s*([^;}]+)')
APPROVED = dict(zip(('sm','base','lg','xl','2xl','3xl','4xl','5xl'),
                    ('0.875rem','1rem','1.125rem','1.25rem','1.5rem','1.875rem','2.25rem','2.8125rem')))


def validate(root=ROOT):
    root = Path(root)
    source = root / 'frontend/css/typography.css'
    errors = []
    if not source.is_file():
        return ['Historical typography source is absent from the current theme; this contract requires review.']
    css = source.read_text(encoding='utf-8')
    for name, size in APPROVED.items():
        if not re.search(r'--text-' + name + r'\s*:\s*' + re.escape(size) + r'\s*;', css):
            errors.append(f'Invalid or missing --text-{name}: {size}')
    expected = {'font-family': 'Inter, system-ui, Arial, sans-serif', 'weight-regular': '400', 'weight-medium': '500', 'weight-semibold': '600', 'weight-bold': '700', 'leading-display': '1.15', 'leading-h1': '1.20', 'leading-h2': '1.25', 'leading-h3': '1.30', 'leading-h4': '1.40', 'leading-body': '1.50', 'tracking-display': '-0.03em', 'tracking-h1': '-0.025em', 'tracking-h2': '-0.02em', 'tracking-h3': '-0.015em', 'tracking-h4': '-0.01em', 'tracking-body': '0'}
    for name, value in expected.items():
        if not re.search(r'--' + name + r'\s*:\s*' + re.escape(value) + r'\s*;', css):
            errors.append(f'Invalid or missing --{name}: {value}')
    for match in DECLARATION.finditer(re.sub(r'/\*.*?\*/', '', css, flags=re.S)):
        if not re.fullmatch(r'(?:var\(--[\w-]+\)|inherit)', match.group(1).strip()):
            errors.append(f'Non-token typography in {source.name}: {match.group(0)}')
    for path in (root / 'frontend/css').rglob('*.css'):
        if path != source and DECLARATION.search(re.sub(r'/\*.*?\*/', '', path.read_text(), flags=re.S)):
            errors.append(f'{path.relative_to(root)}: typography must be owned by typography.css')
    for path in [*(root / 'frontend/js').rglob('*.js'), *(root / 'web').glob('*.html')]:
        for style in re.findall(r'style\s*=\s*["\']([^"\']*)', path.read_text()):
            if DECLARATION.search(style):
                errors.append(f'{path.relative_to(root)}: inline typography prohibited')
    return errors


if __name__ == '__main__':
    errors = validate()
    if errors:
        print('\n'.join(errors))
        raise SystemExit(1)
    print('PASS: typography source ownership and approved scale.')
