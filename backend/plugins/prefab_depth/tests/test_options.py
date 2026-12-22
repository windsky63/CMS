import unittest

from plugins.prefab_depth.options import validate


class OptionsTests(unittest.TestCase):
    def test_rejects_nonfinite_types_and_unbounded_policy(self):
        for options in ({'jobs': 99}, {'stock_cs_m': True}, {'stock_ss_m': float('nan')},
                        {'line_attribute': '../path'}, {'policy': {'max_rounds': 10000}},
                        {'policy': {'transport_max_mm': 99999}}, {'policy': {'plane_check_enabled': 'false'}}):
            with self.subTest(options=options), self.assertRaises(ValueError):
                validate(options)

    def test_keeps_confirmed_rule_limits_and_default_stock(self):
        result = validate({'policy': {'plane_check_enabled': False, 'plane_tolerance_mm': 5}})
        self.assertFalse(result['policy']['plane_check_enabled'])
        self.assertEqual(result['stock_cs_m'], 12.)
        self.assertEqual(result['stock_ss_m'], 6.)
