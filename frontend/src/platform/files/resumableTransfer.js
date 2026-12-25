export async function transferFile(file,{begin,status,send,finish,onProgress,signal,fingerprint}) {
 const check=()=>{if(signal?.aborted)throw new DOMException('Aborted','AbortError')}
 check()
 let session=await begin({name:file.name,size:file.size,fingerprint})
 onProgress?.({loaded:session.offset,total:file.size,resumed:session.offset>0})
 while(session.offset<file.size){
  check()
  const offset=session.offset,chunk=file.slice(offset,Math.min(file.size,offset+session.chunk_size))
  try{session=await send(session.id,offset,chunk)}
  catch(error){
   check()
   // The response may have been lost after a committed chunk. Never append blindly.
   const latest=await status(session.id)
   if(latest.offset<offset+chunk.size)throw error
   session=latest
  }
  if(session.offset<=offset)throw Error('Upload made no progress')
  onProgress?.({loaded:session.offset,total:file.size,resumed:offset>0})
 }
 check()
 try{return await finish(session.id)}
 catch(error){
  check()
  const latest=await status(session.id)
  if(latest.status==='completed'&&latest.result)return {file:latest.result}
  throw error
 }
}

export async function fileFingerprint(file){
 const metadata=`${file.size}:${file.lastModified}:${file.name}`
 if(!globalThis.crypto?.subtle)return metadata.slice(0,160)
 const edges=new Uint8Array(await new Blob([metadata,file.slice(0,1024*1024),file.slice(Math.max(0,file.size-1024*1024))]).arrayBuffer())
 const digest=await crypto.subtle.digest('SHA-256',edges)
 return [...new Uint8Array(digest)].map(value=>value.toString(16).padStart(2,'0')).join('')
}
