import { useConfirmation } from '../confirmation'
import { translateUi } from '../../i18n'

export function useRecordDeletion() {
  const confirm = useConfirmation()
  return (table, count = 1, detail = false) => {
    const trash = table.recycleBinEnabled
    const title = detail ? '删除这条明细？' : count === 1 ? '删除这条记录？' : '删除选中的 {count} 条记录？'
    const text = trash
      ? (detail ? '保存后将移入子表回收站，可以恢复。' : '记录将移入回收站，可以恢复。')
      : (detail ? '保存后将永久删除这条明细，无法恢复。' : '记录将被永久删除，无法恢复。')
    return confirm({title:translateUi(title,{count}), text, confirmText:trash ? '移入回收站' : '永久删除',
      color:'error', icon:'mdi-delete-outline'})
  }
}
