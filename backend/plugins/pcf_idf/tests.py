from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from plugins.pcf_idf.api import parse_files, idf, parser_session

IDF = '-6 LINE-100\n100 0 0 100 100000 0 100 100 1 0 0 0 0 0\n-20 PIPE-A\n-21 PIPE CS\n'
PCF = '''PIPELINE-REFERENCE LINE-100
UNITS-BORE MM
UNITS-CO-ORDS MM
PIPE
    END-POINT 0 0 0 100
    END-POINT 1000 0 0 100
    ITEM-CODE PIPE-A
    SKEY PIPE
MATERIALS
ITEM-CODE PIPE-A
        DESCRIPTION PIPE CS
'''


class ParsingTests(TestCase):
    def test_idf_and_pcf_share_viewer_shape(self):
        with TemporaryDirectory() as directory:
            for extension, content in [('idf', IDF), ('pcf', PCF)]:
                path = Path(directory) / ('LINE-100.' + extension)
                path.write_text(content, encoding='utf-8')
                result = parse_files([path], '测试')
                self.assertTrue(result['model']['components'])
                self.assertTrue(result['sheets']['材料表'])
                self.assertIn('焊口表', result['sheets'])
                self.assertEqual(result['schema'], 1)

    def test_unknown_options_and_empty_files_rejected(self):
        with self.assertRaisesRegex(ValueError, '请选择至少一个设计文件'):
            parse_files([], '测试')
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'empty.idf'
            path.write_text('invalid', encoding='utf-8')
            with self.assertRaises(ValueError):
                parse_files([path], '测试')
            with self.assertRaises(ValueError):
                parse_files([path], '测试', {'arbitrary': 1})

    def test_options_are_restored_on_error(self):
        previous = idf.CURRENT_PARSE_OPTIONS
        try:
            with parser_session():
                self.assertIsNot(idf.CURRENT_PARSE_OPTIONS, previous)
                idf.CURRENT_PARSE_OPTIONS.shop_weld_suffix = 'CHANGED'
                raise ValueError('stop')
        except ValueError:
            pass
        self.assertIs(idf.CURRENT_PARSE_OPTIONS, previous)
        with parser_session():
            self.assertEqual(idf.CURRENT_PARSE_OPTIONS.shop_weld_suffix, 'S')

    def test_same_named_files_in_different_units_keep_both_models(self):
        with TemporaryDirectory() as directory:
            paths = []
            for unit in ('U1', 'U2'):
                path = Path(directory)/unit/'LINE-100.idf'
                path.parent.mkdir()
                path.write_text(IDF, encoding='utf-8')
                paths.append(path)
            result = parse_files(paths, '测试', units=['U1', 'U2'])
            components = result['model']['components']
            self.assertEqual({row['unitName'] for row in components}, {'U1', 'U2'})
            self.assertEqual(len({row['id'] for row in components}), len(components))

    def test_multi_pipeline_idf_preserves_each_pipeline(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)/'combined.idf'
            path.write_text(IDF + IDF.replace('LINE-100', 'LINE-200') + '999\n', encoding='utf-8')
            result = parse_files([path], '测试')
            self.assertEqual({row['pipelineName'] for row in result['model']['components']}, {'LINE-100', 'LINE-200'})

    def test_malformed_multi_pipeline_idf_raises_validation_error_not_process_exit(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)/'combined.idf'
            path.write_text(IDF + IDF.replace('LINE-100', 'LINE-200'), encoding='utf-8')
            with self.assertRaises(ValueError):
                parse_files([path], '测试')

    def test_multiple_multi_pipeline_files_have_unique_source_identity_and_references(self):
        with TemporaryDirectory() as directory:
            paths = []
            for name in ('A.idf', 'B.idf'):
                path = Path(directory)/name
                path.write_text(IDF + IDF.replace('LINE-100', 'LINE-200') + '999\n', encoding='utf-8')
                paths.append(path)
            result = parse_files(paths, '测试', units=['U', 'U'])
            components = result['model']['components']
            ids = {component['id'] for component in components}
            self.assertEqual(len(ids), len(components))
            self.assertEqual(len({row['pipelineId'] for row in components}), 4)
            self.assertEqual({row['originalSourceFile'] for row in components}, {'A.idf', 'B.idf'})
            for node in result['model']['nodes']:
                self.assertTrue(set(node.get('componentIds', [])) <= ids)

    def test_overlapping_coordinates_in_different_units_do_not_create_a_shared_weld(self):
        with TemporaryDirectory() as directory:
            a, b = Path(directory)/'A.pcf', Path(directory)/'B.pcf'
            a.write_text(PCF, encoding='utf-8')
            b.write_text(PCF.replace('1000 0 0', '0 1000 0').replace('LINE-100', 'LINE-200'), encoding='utf-8')
            result = parse_files([a, b], '测试', units=['U1', 'U2'])
            self.assertFalse([row for row in result['model']['components'] if row.get('type') == 'weld'])
