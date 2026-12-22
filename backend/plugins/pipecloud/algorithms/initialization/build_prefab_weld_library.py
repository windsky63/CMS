# Copied and namespaced from PipeCloud; see SOURCE.json.
from pathlib import Path
import sys
ROOT_DIR = Path(__file__).resolve().parent.parent
pass
from plugins.pipecloud.algorithms.initialization.init_config import FILES
from plugins.pipecloud.algorithms.initialization.main import process_initial_files
from plugins.pipecloud.algorithms.initialization.weld_library_maintenance import maintain_weld_library
from plugins.pipecloud.algorithms.initialization.auto_weld_split.main import main as split_auto_welds

def main():
    print('开始生成预制焊口库')
    if not process_initial_files():
        print('initialization失败，停止生成预制焊口库')
        return False
    if not split_auto_welds():
        print('auto_weld_split失败，停止生成预制焊口库')
        return False
    result = maintain_weld_library(prefab_source_file=FILES['prefab_filtered_output'], auto_source_file=FILES['weld_library_source'], library_file=FILES['weld_library'])
    if result is None or result.empty:
        print('焊口库生成失败')
        return False
    print(f"生成预制焊口库完成：{FILES['weld_library']}")
    return True
if __name__ == '__main__':
    sys.exit(0 if main() else 1)
