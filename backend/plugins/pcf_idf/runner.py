"""Pure parsing process, without Django database connections."""
import json
from pathlib import Path
import sys


def execute(config):
    import pandas as pd
    from .api import parse_files
    output = Path(config['output'])
    output.mkdir()
    data = parse_files(config['paths'], config['project_name'], units=config['units'])
    (output/'result.json').write_text(json.dumps(data, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    with pd.ExcelWriter(output/'result.xlsx') as writer:
        for name, rows in data['sheets'].items():
            pd.DataFrame(rows).to_excel(writer, sheet_name=name, index=False)
    summary = {'component_count': len(data['model']['components']),
               'material_count': len(data['sheets']['材料表']), 'weld_count': len(data['sheets']['焊口表'])}
    (output/'summary.json').write_text(json.dumps(summary, ensure_ascii=False), encoding='utf-8')


def main(execute_fn=execute):
    path = Path(sys.argv[1])
    try:
        from .process_guard import watch_parent
        configuration = json.loads(path.read_text(encoding='utf-8'))
        watch_parent(configuration['parent_pid'], path.parent)
        execute_fn(configuration)
    except Exception as exc:
        (path.parent/'error.json').write_text(json.dumps({'error': str(exc)}, ensure_ascii=False), encoding='utf-8')
        raise


if __name__ == '__main__':
    main()
