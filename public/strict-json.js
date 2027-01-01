// Animyou Core DEV M30, pure ES module, browser + Node. No I/O.
// Reject ambiguous or unsafe JSON before native decoding; same parser on every host.
export const STRICT_JSON_VERSION=1;
const profile=(maxBytes,maxDepth,maxNodes)=>Object.freeze({maxBytes,maxDepth,maxNodes});
export const JSON_LIMITS=Object.freeze({
 project:profile(2*1024*1024,64,200000),
 renderProject:profile(2*1024*1024,64,200000),
 job:profile(2*1024*1024,12,10000),
 journal:profile(8192,12,1000),
 request:profile(16*1024,16,10000),
 recovery:profile(64*1024*1024,128,2000000)
});
const MAX=JSON_LIMITS.recovery;
const error=(code,message)=>{const e=new Error(message);e.code=code;throw e;};
const syntax=()=>error('JSON_SYNTAX','Invalid JSON syntax');
const limit=()=>error('JSON_LIMIT','JSON byte, depth or node limit exceeded');
const forbidden=new Set(['__proto__','prototype','constructor']);
const wsChar=c=>c===' '||c==='\t'||c==='\r'||c==='\n';
const digit=c=>c!==undefined&&c>='0'&&c<='9';
const hex=c=>c!==undefined&&(/[0-9a-f]/i).test(c);
export function parseUniqueJSON(input,options=JSON_LIMITS.project){
 const {maxBytes,maxDepth,maxNodes}=options??{};
 if(!Number.isSafeInteger(maxBytes)||maxBytes<1||maxBytes>MAX.maxBytes||!Number.isSafeInteger(maxDepth)||maxDepth<1||maxDepth>MAX.maxDepth||!Number.isSafeInteger(maxNodes)||maxNodes<1||maxNodes>MAX.maxNodes)error('JSON_LIMIT','Invalid JSON parser limits');
 let text;
 if(typeof input==='string'){
  if(input.length>maxBytes||new TextEncoder().encode(input).byteLength>maxBytes)limit();
  text=input;
 }else if(input instanceof Uint8Array){
  if(input.byteLength>maxBytes)limit();
  try{text=new TextDecoder('utf-8',{fatal:true}).decode(input);}catch{error('JSON_UTF8','Invalid UTF-8 JSON');}
 }else error('JSON_SYNTAX','Expected JSON text or UTF-8 bytes');
 let i=0,nodes=0;const len=text.length;
 const ws=()=>{while(i<len&&wsChar(text[i]))i++;};
 function stringToken(){
  if(text[i]!=='"')syntax();const start=i++;
  while(i<len){
   const c=text[i++];
   if(c==='"')return text.slice(start,i);
   if(c==='\\'){
    const e=text[i++];if(e==='u'){for(let k=0;k<4;k++)if(!hex(text[i++]))syntax();}
    else if(e===undefined||!'"\\/bfnrt'.includes(e))syntax();
   }else if(c.charCodeAt(0)<0x20)syntax();
  }
  syntax();
 }
 function numberToken(){
  const start=i;if(text[i]==='-')i++;
  if(text[i]==='0')i++;
  else if(digit(text[i])&&text[i]!=='0'){while(digit(text[i]))i++;}
  else syntax();
  if(text[i]==='.'){i++;if(!digit(text[i]))syntax();while(digit(text[i]))i++;}
  if(text[i]==='e'||text[i]==='E'){i++;if(text[i]==='+'||text[i]==='-')i++;if(!digit(text[i]))syntax();while(digit(text[i]))i++;}
  if(!Number.isFinite(Number(text.slice(start,i))))error('JSON_NUMBER','Non-finite JSON number');
 }
 function value(depth){
  if(depth>maxDepth||++nodes>maxNodes)limit();ws();const c=text[i];
  if(c==='"'){stringToken();return;}
  if(c==='{'||c==='['){
   i++;ws();const obj=c==='{',end=obj?'}':']',seen=obj?new Set():null;
   if(text[i]===end){i++;return;}
   while(i<len){
    if(obj){
     ws();let k;try{k=JSON.parse(stringToken());}catch(e){if(e?.code)throw e;syntax();}
     if(forbidden.has(k))error('JSON_FORBIDDEN_KEY','Forbidden JSON key');
     if(seen.has(k))error('JSON_DUPLICATE_KEY','Duplicate JSON key');
     seen.add(k);ws();if(text[i++]!==':')syntax();
    }
    value(depth+1);ws();const sep=text[i++];
    if(sep===end)return;if(sep!==',')syntax();ws();
   }
   syntax();
  }
  if(c==='t'||c==='f'||c==='n'){
   const t=c==='t'?'true':c==='f'?'false':'null';if(text.slice(i,i+t.length)!==t)syntax();i+=t.length;return;
  }
  if(c==='-'||digit(c)){numberToken();return;}
  syntax();
 }
 value(0);ws();if(i!==len)syntax();
 try{return JSON.parse(text);}catch{syntax();}
}
