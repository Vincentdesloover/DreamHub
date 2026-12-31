// Compatibility entry point: current PWA regression is consolidated in actual
// Chromium Python/Playwright tests, including the former list/filter/bridge checks.
import {spawnSync} from 'node:child_process';
import {fileURLToPath} from 'node:url';
const chromium=process.env.CHROMIUM_PATH,baseline=process.env.DREAMHUB_TEST_BASELINE;
if(!chromium||!baseline)throw Error('Set CHROMIUM_PATH and DREAMHUB_TEST_BASELINE to an existing Chromium and exact preceding PWA public directory.');
const script=fileURLToPath(new URL('./catalog-v091-browser.py',import.meta.url));
const result=spawnSync(process.env.PYTHON||'python3',[script,'--chromium',chromium,'--baseline',baseline,...process.argv.slice(2)],{stdio:'inherit'});
if(result.error)throw result.error;process.exitCode=result.status??1;
