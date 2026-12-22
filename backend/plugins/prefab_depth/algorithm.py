"""Namespaced ERP entry for the preserved source algorithm."""
from pathlib import Path


def run(input_file, output, policy_file=None, jobs=1, line_attribute='ATTRIBUTE136',
        stock_cs_m=12., stock_ss_m=6., external_table=None, external_sheet=0):
    from plugins.prefab_depth.engine.source_run import run_source
    return run_source(input_file, output, policy_file or Path(__file__).with_name('policy.json'),
                      jobs, line_attribute, stock_cs_m, stock_ss_m, external_table, external_sheet)
