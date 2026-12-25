"""Generate local Docker credentials without printing them or replacing existing files."""
import argparse
from pathlib import Path
import secrets

ROOT = Path(__file__).resolve().parents[1]


def create(output):
    content = (ROOT / '.env.docker.example').read_text(encoding='utf-8')
    for key in ('DJANGO_SECRET_KEY', 'MYSQL_PASSWORD', 'MYSQL_ROOT_PASSWORD', 'ERP_ADMIN_PASSWORD'):
        content = content.replace(f'{key}=\n', f'{key}={secrets.token_urlsafe(48)}\n')
    with Path(output).open('x', encoding='utf-8', newline='\n') as stream:
        stream.write(content)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / '.env.docker')
    args = parser.parse_args()
    try:
        create(args.output)
    except FileExistsError:
        parser.exit(1, 'Refusing to overwrite existing credentials.\n')
    print(f'Created {args.output}. Keep this file private.')
