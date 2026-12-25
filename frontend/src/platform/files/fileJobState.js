export function reconcileUnits(nextFiles, previousFiles, previousUnits) {
  const known = new Map(previousFiles.map((file, index) => [file, previousUnits[index]]))
  return nextFiles.map(file => known.get(file) || '未指定单元')
}
