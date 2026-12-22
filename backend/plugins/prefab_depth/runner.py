"""Bounded single-process algorithm execution, terminated by the job supervisor."""
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from plugins.pcf_idf.api import runner_main
from .algorithm import run
from .options import validate


def execute(config):
    import pandas as pd
    output = Path(config['output'])
    options = validate(config['options'])
    policy = json.loads(Path(__file__).with_name('policy.json').read_text(encoding='utf-8'))
    policy.update(options.pop('policy'))
    policy_path = output.parent/'policy.json'
    policy_path.write_text(json.dumps(policy, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    report = run(config['input'], output, policy_path, jobs=1, external_table=config['external'], **options)
    book = output/('result-外部补充.xlsx' if config['external'] else 'result-运行后.xlsx')
    frames = pd.read_excel(book, sheet_name=None, dtype=object, keep_default_na=False)
    sheets = {name: frame.to_dict(orient='records') for name, frame in frames.items()}
    (output/'result.json').write_text(json.dumps({'schema': 1, 'sheets': sheets}, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    summary = {key: report[key] for key in ('rows', 'total_inches', 'prefab_inches', 'rate',
                                          'implemented_constraints_passed', 'source_weld_coverage_complete', 'human_review')}
    (output/'summary.json').write_text(json.dumps(summary, ensure_ascii=False, allow_nan=False), encoding='utf-8')
    with ZipFile(output/'audit.zip', 'w', ZIP_DEFLATED) as archive:
        for path in sorted(output.rglob('*')):
            if path.is_file() and path.name not in ('audit.zip', 'result.json'):
                archive.write(path, path.relative_to(output).as_posix())


if __name__ == '__main__':
    runner_main(execute)
