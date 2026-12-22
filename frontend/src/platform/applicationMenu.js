function locate(nodes, id) {
  for (const node of nodes) {
    if (node.id === id) return { node, list: nodes }
    if (node.kind === 'group') {
      const found = locate(node.children || [], id)
      if (found) return found
    }
  }
  return null
}

function checkDepth(nodes, depth = 0) {
  if (depth > 8) throw new Error('菜单最多支持八层分组')
  for (const node of nodes) {
    if (node.kind === 'group') checkDepth(node.children || [], depth + 1)
  }
}

function appendIndex(nodes, node) {
  if (node.kind === 'group') return nodes.length
  const firstGroup = nodes.findIndex(item => item.kind === 'group')
  return firstGroup < 0 ? nodes.length : firstGroup
}

export function moveMenuNode(nodes, sourceId, targetId, position) {
  if (sourceId === targetId) return null
  if (!['before', 'after', 'inside'].includes(position)) return null
  const next = JSON.parse(JSON.stringify(nodes))
  const source = locate(next, sourceId), target = locate(next, targetId)
  if (!source || !target) return null
  if (locate(source.node.children || [], targetId)) throw new Error('不能将分组移动到它自己的子层级中')
  if (position === 'inside' && target.node.kind !== 'group') return null
  source.list.splice(source.list.indexOf(source.node), 1)
  if (position === 'inside') {
    target.node.children ||= []
    target.node.children.splice(appendIndex(target.node.children, source.node), 0, source.node)
  } else {
    const index = target.list.indexOf(target.node) + (position === 'after' ? 1 : 0)
    target.list.splice(index, 0, source.node)
  }
  checkDepth(next)
  return JSON.stringify(next) === JSON.stringify(nodes) ? null : next
}

export function placeMenuNode(nodes, node, parentId = '') {
  const next = JSON.parse(JSON.stringify(nodes))
  const item = JSON.parse(JSON.stringify(node))
  const existing = locate(next, item.id)
  const parent = parentId ? locate(next, parentId)?.node : null
  if (parentId && (!parent || parent.kind !== 'group')) throw new Error('目标分组不存在')
  if (parentId === item.id || locate(item.children || [], parentId)) throw new Error('不能将分组移动到它自己的子层级中')
  const target = parent ? (parent.children ||= []) : next
  const index = existing ? existing.list.indexOf(existing.node) : -1
  if (existing) existing.list.splice(index, 1)
  if (existing && existing.list === target) target.splice(index, 0, item)
  else target.splice(appendIndex(target, item), 0, item)
  checkDepth(next)
  return next
}
