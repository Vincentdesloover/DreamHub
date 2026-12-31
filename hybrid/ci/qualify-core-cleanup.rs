//! QA executable: real unchanged distribution Core, exact public production receipts.
//! No synthetic signing key, no UI claims. Run only on a disposable hosted Windows QA runner.
use animyou_distribution_core::{Store,sha_file};
use serde_json::{json,Value};
use std::{env,fs,io::Write,path::{Path,PathBuf}};
const KEY:&str="dc4a94b1b87c60a519190247e4bb638eae338aed2b76192f3a6a0a3cdc1902a4";
const TARGETS:[(&str,&str,&str,&str);2]=[
 ("bitmap","7ca509cf01b34e4699cf32d437c6d1acea8364991afa51d36e0fa1f775ab3754","Bitmap.exe","3712eaf7b5c96b5e6e1e133a9ab28443d2c9409acd9273a6b891ead653bf2ae9"),
 ("vector","54da17c9c74fb9daa96fe680b5242c4a419c226ba0bc3848dd1aed9b9ee18fdc","Vector.exe","79f3096c291213953d37c0de38c3cf5a4ddea56873b6be23c96079d396a92530")];
fn require(ok:bool,what:&str)->Result<(),String>{if ok{Ok(())}else{Err(what.into())}}
fn io<T>(r:std::io::Result<T>)->Result<T,String>{r.map_err(|e|e.to_string())}
fn verify(root:&Path,report:&Path)->Result<(),String>{
 require(cfg!(all(target_os="windows",target_arch="x86_64")),"Real Windows x64 only")?;
 require(env::var("RUNNER_ENVIRONMENT").as_deref()==Ok("github-hosted")&&env::var("ANIMYOU_WINDOWS_QUALIFICATION").as_deref()==Ok("1"),"Disposable hosted runner only")?;
 let profile=PathBuf::from(env::var("LOCALAPPDATA").map_err(|e|e.to_string())?).join("com.animyou.dreamhub");
 require(root.is_absolute()&&root.starts_with(&profile)&&root!=profile,"Refusing non-QA app profile")?;
 require(!report.exists(),"Report already exists")?;
 let mut key=[0;32];hex::decode_to_slice(KEY,&mut key).map_err(|e|e.to_string())?;
 let mut store=Store::open(root,key)?;
 require(store.sequence()==1&&store.active().len()==2,"Expected exact signed fixture state")?;
 let mut results=serde_json::Map::new();let mut witnesses=Vec::new();
 for (app,package,exe,expected_exe) in TARGETS{
  let row=store.active().get(app).cloned().ok_or("Missing actual signed fixture")?;
  require(row.package_sha256==package&&row.executable==exe&&row.version=="0.0.3"&&row.channel=="stable"&&row.files.len()==9,"Wrong signed fixture identity")?;
  let dir=root.join("versions").join(app).join(format!("{}-{}",row.version,&package[..16]));
  require(store.executable(app)?==dir.join(exe)&&sha_file(&dir.join(exe))?.1==expected_exe,"Real core refused initial signed receipt/file tree")?;
  let state=root.join("state.json");let before=io(fs::read(&state))?;
  let denied=store.uninstall(app,false).err().ok_or("Uninstall without confirmation unexpectedly succeeded")?;
  require(denied=="Confirmation nécessaire"&&io(fs::read(&state))?==before&&sha_file(&store.executable(app)?)?.1==expected_exe,"No-confirmation guard mutated state/files")?;
  let receipt=root.join("receipts").join(format!("{package}.json"));let exact=io(fs::read(&receipt))?;
  let mut bad:Value=serde_json::from_slice(&exact).map_err(|e|e.to_string())?;
  let first=bad["signature"][0].as_u64().ok_or("Invalid exact signature byte")?;
  bad["signature"][0]=json!(first^1);
  io(fs::write(&receipt,serde_json::to_vec(&bad).map_err(|e|e.to_string())?))?;
  let bad_launch=store.executable(app).is_err();let bad_delete=store.uninstall(app,true).is_err();let state_unchanged=io(fs::read(&state))?==before;
  io(fs::write(&receipt,&exact))?;
  require(bad_launch&&bad_delete&&state_unchanged&&sha_file(&store.executable(app)?)?.1==expected_exe,"Tampered authentic receipt did not fail closed")?;
  let modified=dir.join("ATTRIBUTION.md");let expected=row.files.get("ATTRIBUTION.md").ok_or("No expected signed witness")?;
  require(sha_file(&modified)?.1==expected.sha256,"Original synthetic fixture attribution mismatch")?;
  io(io(fs::OpenOptions::new().append(true).open(&modified))?.write_all(b"\nSynthetic QA preservation witness."))?;
  let modified_sha=sha_file(&modified)?.1;require(modified_sha!=expected.sha256,"Modified witness unchanged")?;
  let extra=dir.join("QA-user-document.project");io(fs::write(&extra,b"synthetic local project witness"))?;let extra_sha=sha_file(&extra)?.1;
  require(store.executable(app).is_err(),"Modified file unexpectedly considered healthy")?;
  let kept=store.uninstall(app,true)?;
  require(!store.active().contains_key(app)&&kept.iter().any(|x|x=="ATTRIBUTION.md"),"Confirmed uninstall did not remove active registration/record preserved signed file")?;
  let mut removed=0;for name in row.files.keys(){if name!="ATTRIBUTION.md"{require(!dir.join(name).exists(),"Unchanged signed file was not removed")?;removed+=1;}}
  require(removed==8&&sha_file(&modified)?.1==modified_sha&&sha_file(&extra)?.1==extra_sha,"Confirmed uninstall did not preserve modified/extra fixture data")?;
  witnesses.push((modified.clone(),modified_sha.clone()));witnesses.push((extra.clone(),extra_sha.clone()));
  results.insert(app.into(),json!({"package_sha256":package,"exe_sha256":expected_exe,"actual_core_receipt_and_tree_verified":true,"unconfirmed_delete_rejected":true,"tampered_receipt_launch_and_delete_rejected":true,"confirmed_delete_removed_unchanged_signed_files":removed,"modified_file_preserved":true,"extra_file_preserved":true,"witnesses":[{"relative_path":modified.strip_prefix(root).map_err(|e|e.to_string())?.to_string_lossy(),"sha256":modified_sha},{"relative_path":extra.strip_prefix(root).map_err(|e|e.to_string())?.to_string_lossy(),"sha256":extra_sha}]}));
  println!("PASS actual core {app}: receipt/tree, false confirmation and tampered signature rejected, 8 exact files removed, modified/extra preserved");
 }
 require(store.active().is_empty(),"Active records remain")?;drop(store);let reopened=Store::open(root,key)?;require(reopened.active().is_empty()&&reopened.sequence()==1,"Reopened real store state incoherent")?;drop(reopened);
 for (p,s) in witnesses{require(sha_file(&p)?.1==s,"Reopen altered preserved fixture witness")?;}
 let result=json!({"status":"passed","actual_windows":true,"scope":"actual Windows exact unchanged Rust distribution core, real official signed fixture, no UI-specific action claim","sequence":1,"active_empty_after_reopen":true,"apps":results});
 io(fs::write(report,serde_json::to_vec_pretty(&result).map_err(|e|e.to_string())?))?;
 Ok(())
}
fn main(){let args:Vec<_>=env::args_os().collect();if args.len()!=3{eprintln!("Usage: qualify_cleanup <isolated-store> <report-json>");std::process::exit(2);}if let Err(e)=verify(Path::new(&args[1]),Path::new(&args[2])){eprintln!("REFUSED: {e}");std::process::exit(1);}}
