export function parseCells(input,fields,capacity){
  const lines=input.replace(/\r\n?/g,'\n').replace(/\n+$/,'').split('\n')
  if(!input.trim()||lines.length>capacity)throw Error('请填写有效明细且总数不超过 500 行')
  return lines.map((line,index)=>{
    const cells=line.split('\t')
    if(cells.length>fields.length)throw Error('第 '+(index+1)+' 行超出可粘贴列数')
    return Object.fromEntries(cells.map((cell,i)=>{
      const field=fields[i],value=cell.trim()
      if(field.type!=='boolean'||!value)return [field.key,value||null]
      if(!['是','否','1','0','true','false'].includes(value))throw Error('第 '+(index+1)+' 行 '+field.label+' 请填写是或否')
      return [field.key,['是','1','true'].includes(value)]
    }))
  })
}

export function decimalTotal(rows,key){
  const values=rows.map(r=>r.values[key]).filter(v=>v!=null&&v!=='').map(String)
  if(!values.length||values.some(v=>!/^[-+]?\d+(\.\d{1,12})?$/.test(v)||v.length>100))return '—'
  const digits=Math.max(...values.map(v=>v.split('.')[1]?.length||0))
  const total=values.reduce((sum,v)=>sum+BigInt(v.replace('.','')+'0'.repeat(digits-(v.split('.')[1]?.length||0))),0n)
  if(!digits)return String(total)
  const raw=String(total<0n?-total:total).padStart(digits+1,'0')
  return (total<0n?'-':'')+raw.slice(0,-digits)+'.'+raw.slice(-digits)
}
