export function filterOperations(type){
 return [{title:'为空',value:'isnull'},...(!['json','attachment'].includes(type)?[{title:'等于',value:'eq'},{title:'不等于',value:'ne'}]:[]),...(['text'].includes(type)?[{title:'包含',value:'contains'},{title:'开头是',value:'startswith'}]:[]),...(['number','integer','money','date','datetime'].includes(type)?[{title:'大于',value:'gt'},{title:'大于等于',value:'gte'},{title:'小于',value:'lt'},{title:'小于等于',value:'lte'}]:[])]
}
