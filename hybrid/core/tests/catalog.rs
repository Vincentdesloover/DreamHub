use animyou_distribution_core::catalog_auth::*;
use ed25519_dalek::{SigningKey, Signer};
use serde_json::{json, Value};
use std::fs;
const BUNDLED:&[u8]=include_bytes!("catalog-v092.json");
const NOW:u64=1_800_000_000;
fn key()->SigningKey{SigningKey::from_bytes(&[0x72;32])} // deterministic isolated test-only public key
fn data(seq:u64)->Value{json!({"format":"animyou.forge-catalogue","schema":1,"sequence":seq,"issued_at":NOW-10,"expires_at":NOW+600,"rows":serde_json::from_slice::<Value>(BUNDLED).unwrap()})}
fn signed(v:&Value)->(Vec<u8>,[u8;64]){let raw=serde_json::to_vec(v).unwrap();let sig=sign(&raw);(raw,sig)}
fn sign(raw:&[u8])->[u8;64]{let mut message=CATALOG_DOMAIN.to_vec();message.extend_from_slice(raw);key().sign(&message).to_bytes()}
fn verify(v:&Value)->bool{let(r,s)=signed(v);verify_catalog(&r,&s,&key().verifying_key().to_bytes(),1,NOW).is_ok()}
fn new_app()->Value{json!({"id":"qa-newapp","name":"QA New app","initials":"QN","color":"#75a6ea","category":"Animation","description":"Synthetic independently listed application","version":"0.1.0","kind":"web","section":"production","categories":["Animation"],"url":"https://qa-newapp.animyou.workers.dev/","published":true,"pwa":true})}
#[test]
fn actual_pwa_rows_signed_and_new_app() {
 let mut v=data(1);v["rows"].as_array_mut().unwrap().push(new_app());
 let(r,s)=signed(&v);let c=verify_catalog(&r,&s,&key().verifying_key().to_bytes(),1,NOW).unwrap();assert_eq!(c.rows().len(),24);
 assert_eq!(serde_json::to_value(c.rows()).unwrap(),v["rows"]);
}
#[test]
fn real_crypto_reject_wrong_domain_wrong_key_and_mutation(){
 let(r,s)=signed(&data(1));let k=key().verifying_key().to_bytes();
 assert!(verify_catalog(&r,&s,&k,1,NOW).is_ok());
 assert!(verify_catalog(&r,&key().sign(&r).to_bytes(),&k,1,NOW).is_err());
 assert!(verify_catalog(&r,&s,&SigningKey::from_bytes(&[0x33;32]).verifying_key().to_bytes(),1,NOW).is_err());
 let mut r=r;r[0]^=1;assert!(verify_catalog(&r,&s,&k,1,NOW).is_err());
}
#[test]
fn schema_rejects_duplicate_unknown_null_expired_and_id_aliases(){
 for (field,val) in [("format",json!("animyou.distribution")),("schema",json!(2)),("sequence",json!(0)),("expires_at",json!(NOW)),("issued_at",json!(NOW+1000)),("secret",json!("x"))] {
  let mut v=data(1);v[field]=val;assert!(!verify(&v),"{field}");
 }
 let(r,_)=signed(&data(1));let raw=[b"{\"schema\":1,".as_slice(),&r[1..]].concat();assert!(verify_catalog(&raw,&sign(&raw),&key().verifying_key().to_bytes(),1,NOW).is_err());
 for (field,val) in [("url",json!(null)),("url",json!("https://example.com/")),("url",json!("https://qa-newapp.animyou.workers.dev.evil/")),("url",json!("https://qa-newapp.animyou.workers.dev:443/")),("url",json!("https://qa-newapp.animyou.workers.dev@evil/")),("url",json!("https://qa-newapp.animyou.workers.dev/execute.exe")),("download",json!("https://qa-newapp.animyou.workers.dev/setup.exe")),("id",json!("bitmap")),("id",json!("constructor")),("id",json!("prototype")),("id",json!("dreamtoon")),("description",json!("<img src=x>")),("windows_version",json!("10.0.0")),("sourcePath",json!("../x"))] {
  let mut v=data(1);let mut a=new_app();a[field]=val;v["rows"].as_array_mut().unwrap().push(a);assert!(!verify(&v),"{field}={}",v["rows"][23][field]);
 }
}
#[test]
fn actual_cache_atomic_restart_replay_offline_and_expiry(){
 let t=tempfile::tempdir().unwrap();let p=t.path().join("catalog.bin");let k=key().verifying_key().to_bytes();let mut c=CatalogCache::open(p.clone(),k,BUNDLED).unwrap();
 assert_eq!(c.snapshot(NOW).rows.len(),23);assert_eq!(c.snapshot(NOW).status.source,"bundled");
 let mut v=data(8);v["rows"].as_array_mut().unwrap().push(new_app());let(r,s)=signed(&v);
 assert_eq!(c.accept(&r,&s,NOW).unwrap().rows.len(),24);
 let b=fs::read(&p).unwrap();assert_eq!(c.accept(&r,&s,NOW).unwrap().status.sequence,8);assert_eq!(fs::read(&p).unwrap(),b);
 let(r7,s7)=signed(&data(7));assert!(c.accept(&r7,&s7,NOW).is_err());assert_eq!(c.snapshot(NOW).rows.len(),24);assert_eq!(fs::read(&p).unwrap(),b);
 let(r8,s8)=signed(&data(8));assert!(c.accept(&r8,&s8,NOW).is_err());assert_eq!(fs::read(&p).unwrap(),b);
 assert!(c.accept(&r,&[0;64],NOW).is_err());c.mark_unavailable();assert_eq!(c.snapshot(NOW).rows.len(),24);
 drop(c);let c=CatalogCache::open(p.clone(),k,BUNDLED).unwrap();let shot=c.snapshot(NOW+601);assert_eq!(shot.status.source,"signed-cache-stale");assert_eq!(shot.status.sequence,8);assert_eq!(shot.rows.len(),24);assert_eq!(fs::read(&p).unwrap(),b);
}
#[test]
fn invalid_updates_never_remove_existing_apps_or_redirect_old_urls(){
 let t=tempfile::tempdir().unwrap();let p=t.path().join("catalog.bin");let mut c=CatalogCache::open(p.clone(),key().verifying_key().to_bytes(),BUNDLED).unwrap();
 let(r,s)=signed(&data(1));c.accept(&r,&s,NOW).unwrap();let b=fs::read(&p).unwrap();
 let mut v=data(2);v["rows"].as_array_mut().unwrap().pop();let(r,s)=signed(&v);assert!(c.accept(&r,&s,NOW).is_err());
 let mut v=data(2);v["rows"][0]["url"]=json!("https://another.animyou.workers.dev/");let(r,s)=signed(&v);assert!(c.accept(&r,&s,NOW).is_err());assert_eq!(fs::read(&p).unwrap(),b);assert_eq!(c.snapshot(NOW).rows.len(),23);
}
#[test]
fn corrupt_cache_preserved_and_update_refused(){
 let t=tempfile::tempdir().unwrap();let p=t.path().join("catalog.bin");fs::write(&p,b"corrupt").unwrap();
 let mut c=CatalogCache::open(p.clone(),key().verifying_key().to_bytes(),BUNDLED).unwrap();assert_eq!(c.snapshot(NOW).status.source,"bundled");
 let(r,s)=signed(&data(1));assert!(c.accept(&r,&s,NOW).is_err());assert_eq!(fs::read(&p).unwrap(),b"corrupt");
}
#[cfg(unix)]
#[test]
fn symlink_cache_not_read_or_replaced(){
 use std::os::unix::fs::symlink;
 let t=tempfile::tempdir().unwrap();let p=t.path().join("catalog.bin");let outside=t.path().join("outside");fs::write(&outside,b"outside").unwrap();symlink(&outside,&p).unwrap();
 let mut c=CatalogCache::open(p.clone(),key().verifying_key().to_bytes(),BUNDLED).unwrap();let(r,s)=signed(&data(1));assert!(c.accept(&r,&s,NOW).is_err());assert!(fs::symlink_metadata(&p).unwrap().is_symlink());assert_eq!(fs::read(&outside).unwrap(),b"outside");
}
#[test]
fn concurrent_durable_change_fails_closed_instead_of_overwrite(){
 let t=tempfile::tempdir().unwrap();let p=t.path().join("catalog.bin");let k=key().verifying_key().to_bytes();let mut a=CatalogCache::open(p.clone(),k,BUNDLED).unwrap();let mut b=CatalogCache::open(p.clone(),k,BUNDLED).unwrap();
 let(r4,s4)=signed(&data(4));a.accept(&r4,&s4,NOW).unwrap();let old=fs::read(&p).unwrap();
 let(r3,s3)=signed(&data(3));assert!(b.accept(&r3,&s3,NOW).is_err());assert_eq!(fs::read(&p).unwrap(),old);
}
#[test]
fn refresh_lock_blocks_other_instance_before_write(){
 let t=tempfile::tempdir().unwrap();let p=t.path().join("catalog.bin");let k=key().verifying_key().to_bytes();
 let mut c=CatalogCache::open(p.clone(),k,BUNDLED).unwrap();
 let lock=fs::OpenOptions::new().read(true).write(true).create_new(true).open(p.with_extension("refresh.lock")).unwrap();
 lock.try_lock().unwrap();
 let(r,s)=signed(&data(1));assert!(c.accept(&r,&s,NOW).is_err());assert!(!p.exists());assert_eq!(c.snapshot(NOW).rows.len(),23);
 drop(lock);assert_eq!(c.accept(&r,&s,NOW).unwrap().status.sequence,1);
}
