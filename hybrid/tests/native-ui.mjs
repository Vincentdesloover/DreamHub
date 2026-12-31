// Compatibility entry point: managed actions, native navigation and self-update
// browser tests use the exact current production CSP. IPC is a fixture only.
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
const chromium=process.env.CHROMIUM_PATH;
if(!chromium)throw Error('Set CHROMIUM_PATH to an existing Chromium. Generate native assets with hybrid/tools/sync-frontend.py first.');
for(const name of ['native-catalog-csp.py','native-self-update-csp.py']){
 const script=fileURLToPath(new URL('./'+name,import.meta.url));const result=spawnSync(process.env.PYTHON||'python3',[script,'--chromium',chromium],{stdio:'inherit'});
 if(result.error)throw result.error;if(result.status!==0){process.exitCode=result.status??1;break;}
}
