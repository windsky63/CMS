export function createSessionCache(load,changed,{ttl=15000,now=Date.now}={}) {
 let value=false,ready=false,expires=0,pending=null,generation=0
 function set(next){generation++;pending=null;value=!!next;ready=true;expires=now()+ttl;changed(value);return value}
 async function refresh(force=false){
  if(!force&&ready&&now()<expires)return value
  if(pending)return pending
  const token=generation
  const request=Promise.resolve().then(load).then(next=>{
   if(token===generation){value=!!next;ready=true;expires=now()+ttl;changed(value)}
   return value
  }).finally(()=>{if(pending===request)pending=null})
  pending=request;return request
 }
 return {set,refresh,invalidate(){generation++;expires=0;pending=null}}
}
