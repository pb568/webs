import app from '../current/dist/server/index.js'
import assert from 'node:assert/strict'
const m=new Map()
const e={RUNPOD_ENDPOINT_ID:'test',STUDIO_WRAP_KEY:Buffer.from(crypto.getRandomValues(new Uint8Array(32))).toString('base64'),BUCKET:{async head(k){return m.has(k)},async get(k){return {arrayBuffer:()=>m.get(k)}},async put(k,v){m.set(k,v)},list(){return {objects:[]}}}}
let origin='https://example.com',send=(path,body)=>app.fetch(new Request(origin+'/api/'+path,{method:body?'POST':'GET',headers:{Origin:origin,'Content-Length':String(body?.length||0)},body}),e)
global.fetch=async(u,o)=>{assert.equal(o.headers.Authorization,'Bearer example');return Response.json(u.endsWith('/health')?{workers:{}}:{status:'COMPLETED',output:{saved:JSON.parse(o.body).input.part,ready:true}})}
assert.equal((await send('connect','example')).status,200)
assert.equal((await send('install/0','start')).status,200)
assert.equal((await send('install/18',new Uint8Array(74328442-17*4194304))).status,200)
assert.equal((await (await send('jobs')).json()).connected,true)
console.log('Mock setup verified')
