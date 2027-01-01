//! Verified per-user updater. The copied current binary is a short-lived worker;
//! it never accepts arbitrary paths or commands from the WebView.
use super::{e,key,now,Preferences,HUB_VERSION};
use animyou_distribution_core::{Store,VerifiedIndex,VerifiedHubIntegrity,hub_transition,sha_file,verify_index,verify_hub_integrity};
use serde::{Deserialize,Serialize};
use std::{fs,io::{Read,Write},path::{Path,PathBuf,Component,Prefix},process::{Child,Command},time::{Duration,Instant},thread};
use std::os::windows::{fs::{MetadataExt,OpenOptionsExt},process::CommandExt};
use windows::{core::PWSTR,Win32::{Foundation::{CloseHandle,HANDLE,WAIT_OBJECT_0},System::Threading::{OpenProcess,QueryFullProcessImageNameW,WaitForSingleObject,PROCESS_NAME_WIN32,PROCESS_QUERY_LIMITED_INFORMATION,PROCESS_SYNCHRONIZE}}};
use winreg::{RegKey,enums::{HKEY_CURRENT_USER,KEY_READ,KEY_WOW64_32KEY,KEY_WOW64_64KEY}};
const WORKER_FLAG:&str="--animyou-self-update-worker";
const WORKER_NAME:&str="DreamHubUpdateWorker.exe";
const JOB_ENV:&str="ANIMYOU_SELF_UPDATE_JOB";
const MODE_ENV:&str="ANIMYOU_SELF_UPDATE_MODE";
#[derive(Clone,Serialize,Deserialize)]
#[serde(deny_unknown_fields)]
struct Plan {schema:u32,parent_pid:u32,current:String,target:String,channel:String,restore:bool,sequence:u64}
#[derive(Clone,Serialize,Deserialize)]
#[serde(deny_unknown_fields)]
pub struct LastResult {pub status:String,pub target:String,pub running:String,pub package_sha256:String,pub message:String,pub target_installed_exact:bool,pub failure_stage:Option<String>}
fn require(b:bool,m:&str)->Result<(),String>{if b{Ok(())}else{Err(m.into())}}
fn plain_dir(p:&Path)->Result<(),String>{
    require(p.is_absolute(),"Dossier absolu requis")?;
    for a in p.ancestors(){let m=fs::symlink_metadata(a).map_err(e)?;require(m.is_dir()&&!m.file_type().is_symlink()&&m.file_attributes()&0x400==0,"Dossier de mise à jour lié ou invalide")?;}Ok(())
}
fn plain_file(p:&Path)->Result<(),String>{plain_dir(p.parent().ok_or("Fichier sans parent")?)?;let m=fs::symlink_metadata(p).map_err(e)?;require(m.is_file()&&!m.file_type().is_symlink()&&m.file_attributes()&0x400==0,"Fichier de mise à jour lié ou invalide")}
pub(super) fn validate_profile_parent(path:&Path)->Result<(),String>{plain_dir(path)}
pub(super) fn prepare_cache()->Result<PathBuf,String> {local_base()}
fn local_base()->Result<PathBuf,String>{let p=PathBuf::from(std::env::var_os("LOCALAPPDATA").ok_or("Profil local absent")?).join("com.animyou.dreamhub").join("hub-update-cache");plain_dir(p.parent().ok_or("Profil invalide")?)?;if !p.exists(){fs::create_dir(&p).map_err(e)?;}plain_dir(&p)?;Ok(p)}
fn config()->Result<PathBuf,String>{let p=PathBuf::from(std::env::var_os("APPDATA").ok_or("Profil absent")?).join("com.animyou.dreamhub").join("native-prefs.json");plain_file(&p)?;Ok(p)}
fn same_path(a:&Path,b:&Path)->Result<bool,String>{Ok(fs::canonicalize(a).map_err(e)?.to_string_lossy().eq_ignore_ascii_case(&fs::canonicalize(b).map_err(e)?.to_string_lossy()))}
fn read_small(p:&Path,max:usize)->Result<Vec<u8>,String>{plain_file(p)?;let mut data=Vec::new();fs::File::open(p).map_err(e)?.take((max+1) as u64).read_to_end(&mut data).map_err(e)?;require(data.len()<=max,"Preuve locale trop volumineuse")?;Ok(data)}
fn write_atomic(p:&Path,data:&[u8])->Result<(),String>{plain_dir(p.parent().ok_or("Parent absent")?)?;if p.exists(){plain_file(p)?;}let mut f=tempfile::NamedTempFile::new_in(p.parent().unwrap()).map_err(e)?;f.write_all(data).map_err(e)?;f.as_file().sync_all().map_err(e)?;f.persist(p).map_err(e)?;Ok(())}
fn json_write<T:Serialize>(p:&Path,data:&T)->Result<(),String>{write_atomic(p,&serde_json::to_vec(data).map_err(e)?)}
fn valid_job(s:&str)->bool{s.starts_with("job-")&&s.len()>=8&&s.len()<=80&&s.bytes().all(|c|c.is_ascii_alphanumeric()||c==b'-'||c==b'_')}
fn get_job(id:&str)->Result<PathBuf,String>{require(valid_job(id),"Identifiant de mise à jour invalide")?;let p=local_base()?.join(id);plain_dir(&p)?;Ok(p)}
fn read_plan(job:&Path)->Result<Plan,String>{let p:Plan=serde_json::from_slice(&read_small(&job.join("plan.json"),4096)?).map_err(e)?;require(p.schema==1&&p.parent_pid!=0,"Plan de mise à jour invalide")?;Ok(p)}
fn check_drive(p:&Path)->Result<(),String>{
    require(matches!(p.components().next(),Some(Component::Prefix(x)) if matches!(x.kind(),Prefix::Disk(_)))&&p.is_absolute()&&!p.components().any(|c|matches!(c,Component::CurDir|Component::ParentDir)),"Installation locale Windows requise")?;
    let display=p.to_str().ok_or("Chemin Unicode invalide")?;require(!display.chars().any(|c|c=='\u{22}'||c.is_control())&&!display[2..].contains(':'),"Chemin d’installation ambigu")?;plain_dir(p)
}
/// Registry only identifies current official per-user installation. Never run
/// registry commands, accept UNC/reparse paths or silently install elsewhere.
fn installed_dir(expected_version:&str)->Result<PathBuf,String>{
    let mut found:Option<PathBuf>=None;
    for view in [KEY_WOW64_64KEY,KEY_WOW64_32KEY]{
        let Ok(r)=RegKey::predef(HKEY_CURRENT_USER).open_subkey_with_flags("Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\DreamHub",KEY_READ|view)else{continue};
        let get=|k|r.get_value::<String,_>(k).unwrap_or_default();
        if get("DisplayName")!="DreamHub"||!get("Publisher").eq_ignore_ascii_case("Animyou")||!get("MainBinaryName").eq_ignore_ascii_case("DreamHub.exe")||get("DisplayVersion")!=expected_version{continue;}
        let p=PathBuf::from(get("InstallLocation").trim_matches('"'));check_drive(&p)?;
        if let Some(old)=&found{require(same_path(old,&p)?,"Installations DreamHub ambiguës")?;}
        found=Some(p);
    }
    found.ok_or_else(||"Installation officielle Windows par utilisateur non identifiée ; utilise l’installateur officiel".into())
}
fn pid_handle(pid:u32,exe:&Path)->Result<HANDLE,String>{
    let h=unsafe{OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION|PROCESS_SYNCHRONIZE,false,pid)}.map_err(e)?;
    let check=(||{let mut buf=vec![0u16;32768];let mut len=buf.len() as u32;unsafe{QueryFullProcessImageNameW(h,PROCESS_NAME_WIN32,PWSTR(buf.as_mut_ptr()),&mut len)}.map_err(e)?;
        let p=PathBuf::from(String::from_utf16(&buf[..len as usize]).map_err(e)?);require(same_path(&p,exe)?,"Processus de départ différent")})();
    if let Err(x)=check{let _=unsafe{CloseHandle(h)};return Err(x);}Ok(h)
}
struct ProcessHandle(HANDLE);impl Drop for ProcessHandle {fn drop(&mut self){let _=unsafe{CloseHandle(self.0)};}}
fn verified(job:&Path,plan:&Plan,min:u64)->Result<(VerifiedIndex,VerifiedHubIntegrity),String>{
    let k=key()?;let idx=verify_index(&read_small(&job.join("index.json"),2*1024*1024)?,&read_small(&job.join("index.sig"),64)?,&k,now()?,min)?;
    require(idx.sequence()==plan.sequence,"Séquence de plan modifiée")?;
    let integrity=verify_hub_integrity(&read_small(&job.join("hub-integrity.json"),2*1024*1024)?,&read_small(&job.join("hub-integrity.sig"),64)?,&k,&idx)?;
    Ok((idx,integrity))
}
fn prefs()->Result<Preferences,String>{serde_json::from_slice(&read_small(&config()?,64*1024)?).map_err(e)}
fn stage_exe(job:&Path,name:&str,expected:&str)->Result<PathBuf,String>{let store=Store::open(&job.join(name),key()?)?;let p=store.executable("dreamhub")?;require(sha_file(&p)?.1==expected,"Installateur mis en cache modifié")?;Ok(p)}
/// Parent only exits after the worker independently verifies its staged inputs
/// and acquires a handle for this exact running process.
pub fn launch_worker(job:&Path,idx:&VerifiedIndex,integrity:&VerifiedHubIntegrity,channel:&str,target:&str,restore:bool)->Result<(),String>{
    let base=local_base()?;require(same_path(job.parent().ok_or("Job sans parent")?,&base)?,"Job hors cache de mise à jour")?;let id=job.file_name().and_then(|s|s.to_str()).ok_or("Identifiant absent")?;require(valid_job(id),"Job invalide")?;
    let transition=hub_transition(idx,integrity,channel,HUB_VERSION,target,restore,now()?)?;
    let dir=installed_dir(HUB_VERSION)?;let current=dir.join("DreamHub.exe");plain_file(&current)?;
    require(same_path(&std::env::current_exe().map_err(e)?,&current)?&&sha_file(&current)?.1==transition.recovery_integrity.installed_exe_sha256,"Exécutable DreamHub actuel non authentifié")?;
    let worker=job.join(WORKER_NAME);require(!worker.exists(),"Worker existant")?;fs::copy(&current,&worker).map_err(e)?;plain_file(&worker)?;require(sha_file(&worker)?.1==transition.recovery_integrity.installed_exe_sha256,"Copie du worker corrompue")?;
    let (a,b)=idx.signed_bytes();write_atomic(&job.join("index.json"),a)?;write_atomic(&job.join("index.sig"),b)?;let(a,b)=integrity.signed_bytes();write_atomic(&job.join("hub-integrity.json"),a)?;write_atomic(&job.join("hub-integrity.sig"),b)?;
    let plan=Plan{schema:1,parent_pid:std::process::id(),current:HUB_VERSION.into(),target:target.into(),channel:channel.into(),restore,sequence:idx.sequence()};json_write(&job.join("plan.json"),&plan)?;
    let plan_sha=sha_file(&job.join("plan.json"))?.1;
    let mut child=Command::new(&worker).arg(WORKER_FLAG).arg(plan_sha).current_dir(job).spawn().map_err(e)?;
    let deadline=Instant::now()+Duration::from_secs(30);
    while Instant::now()<deadline{if child.try_wait().map_err(e)?.is_some(){return Err("Le processus de mise à jour n’a pas validé la préparation".into())}if job.join("worker-ready").exists(){let d=read_small(&job.join("worker-ready"),64)?;require(d==b"ready", "Réponse worker invalide")?;return Ok(());}thread::sleep(Duration::from_millis(150));}
    let _=child.kill();let _=child.wait();Err("Préparation du processus de mise à jour interrompue ; DreamHub conservé".into())
}
fn run_installer(installer:&Path,dir:&Path,expected_sha:&str)->Result<(),String>{
    // NSIS /P shows genuine progress. /UPDATE keeps the installer’s update
    // semantics; no /S, no elevated shell or SmartScreen bypass. /D must be
    // the final unquoted NSIS argument; it is derived from validated registry.
    plain_file(installer)?;
    if !dir.exists(){plain_dir(dir.parent().ok_or("Dossier de récupération invalide")?)?;fs::create_dir(dir).map_err(e)?;}
    check_drive(dir)?;
    // Deny concurrent write/delete while hashing and executing the exact setup.
    let _locked=fs::OpenOptions::new().read(true).share_mode(1).open(installer).map_err(e)?;
    require(sha_file(installer)?.1==expected_sha,"Installateur modifié avant lancement")?;
    let status=Command::new(installer).args(["/P","/UPDATE"]).raw_arg(format!("/D={}",dir.display())).current_dir(installer.parent().ok_or("Installateur sans parent")?).status().map_err(e)?;
    require(status.success(),"Installation Windows interrompue ou refusée")
}
fn check_installed(dir:&Path,version:&str,hash:&str)->Result<PathBuf,String>{let actual=installed_dir(version)?;require(same_path(dir,&actual)?,"L’installateur a changé de dossier")?;let exe=actual.join("DreamHub.exe");plain_file(&exe)?;require(sha_file(&exe)?.1==hash,"Empreinte de l’exécutable installé incorrecte")?;Ok(exe)}
fn wait_health(mut child:Child,job:&Path,mode:&str,version:&str)->Result<(),String>{
    let result=(||{
        // V0.90.1 predates the readiness command. Explicit rollback to it still
        // requires an exact PE and live process, but cannot provide the new ACK.
        let legacy=version=="0.90.1";let deadline=Instant::now()+Duration::from_secs(if legacy{4}else{60});
        while Instant::now()<deadline{if child.try_wait().map_err(e)?.is_some(){return Err("DreamHub n’a pas redémarré correctement".into());}if !legacy{
            let p=job.join(format!("health-{mode}.json"));if p.exists(){let v:serde_json::Value=serde_json::from_slice(&read_small(&p,1024)?).map_err(e)?;if v.get("pid").and_then(|x|x.as_u64())==Some(child.id() as u64)&&v.get("version").and_then(|x|x.as_str())==Some(version){return Ok(());}}}
            thread::sleep(Duration::from_millis(150));}
        if legacy{return Ok(());}Err("La nouvelle version n’a pas confirmé le démarrage de son interface".into())
    })();
    if result.is_err(){let _=child.kill();let _=child.wait();}result
}
fn relaunch(exe:&Path,job:&Path,mode:&str,version:&str)->Result<(),String>{let id=job.file_name().and_then(|x|x.to_str()).ok_or("Job invalide")?;let child=Command::new(exe).env(JOB_ENV,id).env(MODE_ENV,mode).current_dir(exe.parent().ok_or("Parent absent")?).spawn().map_err(e)?;wait_health(child,job,mode,version)}
// Preserve the legacy last-result schema for older workers and rollback.
// The separate bounded display-only history can never authorize an installer.
#[derive(Clone,Serialize,Deserialize)]
#[serde(deny_unknown_fields)]
struct HistoryEntry {at:Option<u64>,result:LastResult}
fn read_history(base:&Path)->Vec<HistoryEntry>{
    read_small(&base.join("history.json"),256*1024).ok()
        .and_then(|b|serde_json::from_slice::<Vec<HistoryEntry>>(&b).ok())
        .filter(|v|v.len()<=20).unwrap_or_default()
}
fn persist_result(r:&LastResult)->Result<(),String>{
    let base=local_base()?;
    // The existing durable result remains the authoritative outcome/ACK.
    let previous=last_result();
    json_write(&base.join("last-result.json"),r)?;
    let mut rows=read_history(&base);
    if let Some(old)=previous.filter(|x|x.status!="rollback_pending"){
        if !rows.iter().any(|x|same_result(&x.result,&old)){rows.push(HistoryEntry{at:None,result:old});}
    }
    if r.status!="rollback_pending"{rows.push(HistoryEntry{at:now().ok(),result:r.clone()});}
    if rows.len()>20 {rows.drain(..rows.len()-20);}
    // Non-authoritative log failure must never turn a valid install into a failure.
    let _=json_write(&base.join("history.json"),&rows);
    Ok(())
}
fn same_result(a:&LastResult,b:&LastResult)->bool{
    a.status==b.status && a.target==b.target && a.running==b.running && a.package_sha256==b.package_sha256 && a.failure_stage==b.failure_stage
}
pub fn last_result()->Option<LastResult>{let base=local_base().ok()?;serde_json::from_slice(&read_small(&base.join("last-result.json"),8192).ok()?).ok()}
pub fn history()->Vec<serde_json::Value>{
    let mut rows=local_base().ok().map(|base|read_history(&base)).unwrap_or_default();
    if let Some(last)=last_result(){
        if !rows.last().is_some_and(|x|same_result(&x.result,&last)){
            rows.push(HistoryEntry{at:None,result:last});
        }
    }
    rows.into_iter().rev().take(20).filter_map(|x|serde_json::to_value(x).ok()).collect()
}
/// Internal startup ACK. No filesystem destination is accepted from frontend.
pub fn mark_ready()->Result<(),String>{
    let Ok(id)=std::env::var(JOB_ENV)else{return Ok(())};let mode=std::env::var(MODE_ENV).map_err(e)?;require(matches!(mode.as_str(),"target"|"recovery"),"Démarrage de mise à jour invalide")?;
    let job=get_job(&id)?;let p=read_plan(&job)?;let (idx,integrity)=verified(&job,&p,p.sequence)?;let t=hub_transition(&idx,&integrity,&p.channel,&p.current,&p.target,p.restore,now()?)?;
    let (v,sha)=if mode=="target"{(&p.target,&t.target_integrity.installed_exe_sha256)}else{(&p.current,&t.recovery_integrity.installed_exe_sha256)};
    require(v==HUB_VERSION&&sha_file(&std::env::current_exe().map_err(e)?)?.1==*sha,"Exécutable relancé non authentifié")?;
    json_write(&job.join(format!("health-{mode}.json")),&serde_json::json!({"pid":std::process::id(),"version":HUB_VERSION}))
}
pub fn is_worker()->bool{std::env::args_os().nth(1).is_some_and(|x|x==WORKER_FLAG)}
pub fn worker_main()->Result<(),String>{
    require(std::env::args_os().count()==3,"Arguments worker invalides")?;
    let expected_plan=std::env::args().nth(2).ok_or("Preuve du plan absente")?;require(expected_plan.len()==64&&expected_plan.bytes().all(|b|b.is_ascii_digit()||matches!(b,b'a'..=b'f')),"Preuve du plan invalide")?;
    let me=std::env::current_exe().map_err(e)?;plain_file(&me)?;require(me.file_name().and_then(|s|s.to_str())==Some(WORKER_NAME),"Worker hors emplacement dédié")?;
    let rawjob=me.parent().ok_or("Job absent")?;let id=rawjob.file_name().and_then(|x|x.to_str()).ok_or("Job invalide")?;let job=get_job(id)?;require(same_path(rawjob,&job)?,"Worker hors cache")?;
    require(sha_file(&job.join("plan.json"))?.1==expected_plan,"Plan de mise à jour modifié")?;let plan=read_plan(&job)?;require(plan.current==HUB_VERSION,"Worker d’une autre version")?;let p=prefs()?;require(p.channel==plan.channel,"Canal de mise à jour modifié")?;
    let (idx,integrity)=verified(&job,&plan,plan.sequence)?;let t=hub_transition(&idx,&integrity,&plan.channel,&plan.current,&plan.target,plan.restore,now()?)?;
    let dir=installed_dir(&plan.current)?;let old=check_installed(&dir,&plan.current,&t.recovery_integrity.installed_exe_sha256)?;require(sha_file(&me)?.1==t.recovery_integrity.installed_exe_sha256,"Worker modifié")?;
    let target=stage_exe(&job,"target",&t.target_integrity.setup_sha256)?;let recovery=stage_exe(&job,"recovery",&t.recovery_integrity.setup_sha256)?;
    let parent=ProcessHandle(pid_handle(plan.parent_pid,&old)?);write_atomic(&job.join("worker-ready"),b"ready")?;
    require(unsafe{WaitForSingleObject(parent.0,45_000)}==WAIT_OBJECT_0,"DreamHub de départ ne s’est pas fermé")?;
    // Open the real managed store only after the parent releases its lock.
    // The highest accepted sequence is retained even during binary rollback.
    let install=(||{
        let store=Store::open(&p.store,key()?)?;require(store.sequence()==plan.sequence,"Séquence du catalogue local changée")?;
        let _=hub_transition(&idx,&integrity,&plan.channel,&plan.current,&plan.target,plan.restore,now()?)?;
        let result=run_installer(&target,&dir,&t.target_integrity.setup_sha256).and_then(|_|check_installed(&dir,&plan.target,&t.target_integrity.installed_exe_sha256));drop(store);result
    })();
    let target_installed_exact=install.is_ok();
    let update=install.and_then(|exe|relaunch(&exe,&job,"target",&plan.target));
    let failure_stage=if target_installed_exact {"startup_health"} else {"installer_or_integrity"};
    match update{
        Ok(())=>persist_result(&LastResult{status:"installed".into(),target:plan.target.clone(),running:plan.target,package_sha256:t.target.sha256.clone(),message:"Forge mis à jour et redémarré".into(),target_installed_exact:true,failure_stage:None}),
        Err(_)=>{
            // If Windows has left the previous exact version intact, do not
            // reinstall it redundantly. Otherwise use only the signed and
            // prevalidated recovery installer. Do not retry the target.
            let restored=check_installed(&dir,&plan.current,&t.recovery_integrity.installed_exe_sha256).or_else(|_|{
                require(sha_file(&recovery)?.1==t.recovery_integrity.setup_sha256,"Installateur de secours modifié")?;
                run_installer(&recovery,&dir,&t.recovery_integrity.setup_sha256)?;check_installed(&dir,&plan.current,&t.recovery_integrity.installed_exe_sha256)
            });
            persist_result(&LastResult{status:"rollback_pending".into(),target:plan.target.clone(),running:plan.current.clone(),package_sha256:t.target.sha256.clone(),message:"Mise à jour interrompue ; restauration de la version précédente".into(),target_installed_exact,failure_stage:Some(failure_stage.into())})?;
            match restored.and_then(|exe|relaunch(&exe,&job,"recovery",&plan.current)){
                Ok(())=>persist_result(&LastResult{status:"rolled_back".into(),target:plan.target,running:plan.current,package_sha256:t.target.sha256.clone(),message:"Mise à jour interrompue ; version précédente authentifiée rétablie".into(),target_installed_exact,failure_stage:Some(failure_stage.into())}),
                Err(err)=>{let _=persist_result(&LastResult{status:"failed".into(),target:plan.target,running:plan.current,package_sha256:t.target.sha256.clone(),message:"Restauration automatique impossible ; utiliser l’installateur officiel précédent".into(),target_installed_exact,failure_stage:Some(failure_stage.into())});Err(err)}
            }
        }
    }
}

pub fn notify_failure(err:&str){
    // Before ready the parent remains active and reports preparation failure.
    let active=std::env::current_exe().ok().and_then(|p|p.parent().map(|p|p.join("worker-ready").exists())).unwrap_or(false);
    if !active{return;}
    use windows::{core::PCWSTR,Win32::UI::WindowsAndMessaging::{MessageBoxW,MB_ICONERROR,MB_OK}};
    let msg:Vec<u16>=format!("Forge — Mise à jour interrompue.\n{err}\nUtilise l’installateur officiel si le programme ne se relance pas.").encode_utf16().chain(Some(0)).collect();let title:Vec<u16>="Forge".encode_utf16().chain(Some(0)).collect();
    unsafe{let _=MessageBoxW(None,PCWSTR(msg.as_ptr()),PCWSTR(title.as_ptr()),MB_OK|MB_ICONERROR);}
}
