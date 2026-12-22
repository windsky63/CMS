# Copied and namespaced from PipeCloud; see SOURCE.json.
from pathlib import Path
import sys
ROOT_DIR = Path(__file__).resolve().parent.parent
pass
from plugins.pipecloud.algorithms.initialization.init_config import FILES
from plugins.pipecloud.algorithms.initialization.weld_library_maintenance import maintain_weld_library

def run():
    return maintain_weld_library(prefab_source_file=FILES['prefab_filtered_output'], auto_source_file=FILES['weld_library_source'], library_file=FILES['weld_library'], work_order_file=FILES['extract_output_data'])
if __name__ == '__main__':
    run()
