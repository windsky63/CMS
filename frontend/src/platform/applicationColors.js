export const applicationColors = [
  {name:'浅蓝',value:'#E8F0FF'}, {name:'浅绿',value:'#E8F5E9'},
  {name:'浅橙',value:'#FFF3E0'}, {name:'浅紫',value:'#F0EAFF'},
  {name:'浅粉',value:'#FCE4EC'}, {name:'青色',value:'#E0F4F4'},
  {name:'浅灰',value:'#ECEFF1'}, {name:'白色',value:'#FFFFFF'},
]
export function applicationBackground(app) {
  if (/^#[0-9a-f]{6}$/i.test(app?.icon_background || '')) return app.icon_background
  const id=Number(app?.id)
  return applicationColors[Number.isInteger(id)&&id>0?(id-1)%applicationColors.length:0].value
}
