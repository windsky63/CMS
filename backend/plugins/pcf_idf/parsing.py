"""Versioned source parser adapter. All callers use an isolated option session."""
from contextlib import contextmanager
from pathlib import Path
from threading import RLock
from tempfile import TemporaryDirectory

from .parsers import idf, pcf

_lock = RLock()


@contextmanager
def parser_session(options=None):
    if options not in (None, {}):
        raise ValueError('不支持的解析参数')
    with _lock:
        previous = idf.CURRENT_PARSE_OPTIONS
        try:
            idf.set_current_parse_options(idf.ParserOptions())
            yield
        finally:
            idf.set_current_parse_options(previous)


def parse_files(paths, project_name, options=None, *, units=None):
    paths = [Path(path) for path in paths]
    if not 1 <= len(paths) <= 100:
        raise ValueError('每次解析接受 1 至 100 个文件')
    if units is not None and len(units) != len(paths):
        raise ValueError('单元与文件数量不一致')
    with parser_session(options):
        models, materials, welds = [], [], []
        for index, path in enumerate(paths):
            extension = path.suffix.lower()
            if extension not in ('.idf', '.pcf'):
                raise ValueError('仅支持 PCF/IDF 文件')
            own_models = [pcf.parse_pcf(path)] if extension == '.pcf' else parse_idf_models(path)
            for model in own_models:
                unit = units[index] if units else ''
                # A split pipeline name is only unique within its original file.
                # Reuse the parser's complete reference remapping, then restore
                # the display unit separately from the source identity prefix.
                source = f'{unit}/{path.name}' if unit else path.name
                model = idf.apply_model_unit_context(model, source)
                model['unitName'] = unit
                for group in ('components', 'segments', 'symbolComponents', 'materials', 'drawingSplitMarkers'):
                    for record in model.get(group, []):
                        record['unitName'] = unit
                        record['originalSourceFile'] = path.name
                        if group == 'drawingSplitMarkers' and record.get('id'):
                            record['id'] = f'{source}::{record["id"]}'
                if not model.get('components'):
                    raise ValueError(f'{path.name} 没有可解析的空间元件')
                models.append(model)
        model = merge_units(models, str(project_name))
        idf.assign_material_unique_codes(model)
        # Both parsers use the same viewer shape. PCF's material flags are
        # retained in its dedicated projection, including excluded items.
        if all(path.suffix.lower() == '.pcf' for path in paths):
            materials = pcf.build_pcf_material_table_rows(model)
            welds = pcf.build_pcf_weld_table_rows(model)
        else:
            materials = idf.build_material_table_rows(model)
            welds = idf.build_weld_table_rows(model)
        return {'schema': 1, 'model': model, 'sheets': {'材料表': materials, '焊口表': welds}}


def merge_units(models, project_name):
    """Run geometry connection and stock rules within each explicit unit only."""
    groups = {}
    for model in models:
        groups.setdefault(model.get('unitName', ''), []).append(model)
    merged = []
    for unit, group in groups.items():
        idf.apply_global_pipe_material_rules(group)
        model = idf.merge_models(group, project_name)
        if len(groups) > 1:
            model = qualify_graph(model, f'unit:{unit}::')
        merged.append(model)
    if len(merged) == 1:
        return merged[0]
    result = {**merged[0]}
    for name in ('pipelines', 'materials', 'components', 'nodes', 'segments', 'symbolComponents', 'drawingSplitMarkers'):
        result[name] = [row for model in merged for row in model.get(name, [])]
    result['pipelineCount'] = len(result['pipelines'])
    result['drawingOptionsByPipelineId'] = {key: value for model in merged for key, value in model['drawingOptionsByPipelineId'].items()}
    result['connectionFacts'] = {'coordinate_units': 'mm', **{
        name: [row for model in merged for row in model['connectionFacts'].get(name, [])]
        for name in ('equipment_connections', 'pipeline_connections', 'installation_points', 'pipeline_types', 'warnings', 'interfaces')}}
    return result


def qualify_graph(value, prefix):
    # Derived weld and pipe-group IDs are coordinate/counter based. Namespace
    # their graph references when combining independent unit results.
    singles = {'id', 'componentId', 'sourcePipeComponentId', 'pipelineId', 'weldOwnerPipelineId', 'materialUniqueGroupId'}
    lists = {'componentIds', 'connectedComponentIds', 'sourceComponentIds'}
    if isinstance(value, list):
        return [qualify_graph(item, prefix) for item in value]
    if not isinstance(value, dict):
        return value
    result = {}
    for key, item in value.items():
        if key in singles and isinstance(item, str) and item:
            result[key] = prefix + item
        elif key in lists and isinstance(item, list):
            result[key] = [prefix + str(identifier) for identifier in item]
        elif key == 'drawingOptionsByPipelineId':
            result[key] = {prefix + identifier: options for identifier, options in item.items()}
        elif key == 'connectionFacts':
            result[key] = item  # Raw source identities are audit facts, not graph IDs.
        else:
            result[key] = qualify_graph(item, prefix)
    return result


def parse_idf_models(path):
    lines = idf.read_text(path).splitlines()
    starts = [index for index, line in enumerate(lines) if line.lstrip().startswith('-6 ')]
    if len(starts) <= 1:
        return [idf.parse_idf(path)]
    with TemporaryDirectory(prefix='erp-idf-split-') as directory:
        split = idf.split_multi_pipeline_idf(path, Path(directory))
        models = []
        for index, entry in enumerate(split['files']):
            model = idf.parse_idf(Path(entry['path']))
            for component in model['components']:
                component['originalSourceFile'] = path.name
                component['originalSourceLine'] = component.get('lineNumber', 0) + starts[index] - starts[0]
            models.append(model)
        return models
