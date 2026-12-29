export const recordSample = [
 ['DEMO-001','示例材料','教程练习'],
 ['DEMO-002','示例设备','可自行修改'],
]
export async function createSample(kind) {
 if (kind === 'idf') {
  return new File(['-6 LINE-100\n100 0 0 100 100000 0 100 100 1 0 0 0 0 0\n-20 PIPE-A\n-21 PIPE CS\n'],'tutorial.idf',{type:'text/plain'})
 }
 const ExcelJS = (await import('exceljs')).default
 const book = new ExcelJS.Workbook(), sheet = book.addWorksheet('练习数据')
 if (kind === 'initial') {
  sheet.addRow(['单元号','管线号','焊接区域','材质代号','接头类型','壁厚','寸径'])
  sheet.addRow(['U1','P1','S','CS','BW',10,12])
  sheet.addRow(['U1','P2','S','CS','BW',10,8])
 } else if (kind === 'arrival') {
  sheet.addRow(['材料代码（NCC文本）','发货数量（米/根）','实际到货数量','管子支数','材料分类','名称','规格','壁厚','单位','是否需防腐'])
  sheet.addRow(['P-001',12,12,2,'直管','管子','114','6','米','否'])
 } else {
  sheet.addRow(['编号','名称','备注'])
  sheet.addRows(recordSample)
 }
 return new File([await book.xlsx.writeBuffer()], kind === 'initial' ? '教程焊口初始化.xlsx' : kind === 'arrival' ? '教程入库单.xlsx' : '教程练习台账.xlsx', {type:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'})
}
