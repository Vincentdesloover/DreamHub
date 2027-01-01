//! Forge signed application metadata. Independent of signed Windows package distribution.
//! No networking, no opener, no shell/installer or executable version authority.
use ed25519_dalek::{Signature, VerifyingKey};
use serde::{Deserialize, Deserializer, Serialize};
use std::{collections::BTreeSet, fs, io::{Read,Write}, path::{Path,PathBuf}};
use tempfile::NamedTempFile;

pub const CATALOG_ORIGIN: &str = "https://dreamhub.animyou.workers.dev";
pub const CATALOG_PATH: &str = "/catalogue/index.json";
pub const CATALOG_SIGNATURE_PATH: &str = "/catalogue/index.sig";
pub const CATALOG_DOMAIN: &[u8] = b"Animyou Forge Catalog v1\n";
pub const MAX_CATALOG_BYTES: usize = 256*1024;
const CACHE_MAGIC: &[u8] = b"Forge Catalog Cache v1\n";
const MAX_AGE: u64 = 31*86400;
type Result<T> = std::result::Result<T,String>;
fn fail(message:&str)->String{message.to_owned()}
fn require(ok:bool,message:&str)->Result<()> { if ok {Ok(())} else {Err(fail(message))} }

fn present_option<'de,D,T>(d:D)->std::result::Result<Option<T>,D::Error> where D:Deserializer<'de>,T:Deserialize<'de>{T::deserialize(d).map(Some)}

#[derive(Clone, Debug, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct CatalogRow {
 pub id:String, pub name:String, pub initials:String, pub color:String, pub category:String,
 pub description:String, pub version:String, pub kind:String, pub section:String,
 pub categories:Vec<String>,
 #[serde(default,deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub url:Option<String>,
 #[serde(default,deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub download:Option<String>,
 #[serde(default,rename="projectUrl",deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub project_url:Option<String>,
 #[serde(default,rename="githubRepo",deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub github_repo:Option<String>,
 #[serde(default,rename="assetName",deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub asset_name:Option<String>,
 #[serde(default,rename="releasedAt",deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub released_at:Option<String>,
 #[serde(default,rename="knownAt",deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub known_at:Option<String>,
 #[serde(default,rename="sourcePath",deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub source_path:Option<String>,
 #[serde(default,rename="sourceFormat",deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub source_format:Option<String>,
 #[serde(default,rename="versionPath",deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub version_path:Option<String>,
 #[serde(default,rename="knownOrigin",deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub known_origin:Option<String>,
 #[serde(default,rename="manualInstall",deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub manual_install:Option<bool>,
 #[serde(default,deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub published:Option<bool>,
 #[serde(default,deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub pwa:Option<bool>,
 #[serde(default,deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub development:Option<bool>,
 #[serde(default,deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub channel:Option<String>,
 #[serde(default,deserialize_with="present_option",skip_serializing_if="Option::is_none")] pub aliases:Option<Vec<String>>,
}
#[derive(Clone,Debug,Deserialize)]
#[serde(deny_unknown_fields)]
struct Manifest {
 format:String, schema:u32, sequence:u64, issued_at:u64, expires_at:u64, rows:Vec<CatalogRow>,
}
#[derive(Clone, Debug)]
pub struct VerifiedCatalog { manifest:Manifest, raw:Vec<u8>, signature:[u8;64] }
impl VerifiedCatalog {
 pub fn sequence(&self)->u64{self.manifest.sequence}
 pub fn rows(&self)->&[CatalogRow]{&self.manifest.rows}
 pub fn expires_at(&self)->u64{self.manifest.expires_at}
 fn fresh(&self,now:u64)->bool{self.manifest.issued_at<=now.saturating_add(300)&&now<self.expires_at()}
}
#[derive(Clone,Debug,Serialize)]
pub struct CatalogStatus {
 pub source:&'static str, pub sequence:u64, pub issued_at:Option<u64>, pub expires_at:Option<u64>,
 pub stale:bool, pub message:String,
}
#[derive(Clone,Debug,Serialize)]
pub struct CatalogSnapshot { pub rows:Vec<CatalogRow>, pub status:CatalogStatus }

fn text(s:&str,n:usize,empty:bool)->bool{(empty||!s.is_empty())&&s.len()<=n&&!s.chars().any(|c|c.is_control()||matches!(c,'<'|'>'|'\u{202e}'|'\u{202d}'|'\u{2066}'|'\u{2067}'|'\u{2068}'|'\u{2069}'))}
fn plain_component(s:&str,n:usize)->bool{!s.is_empty()&&s.len()<=n&&s.bytes().all(|c|c.is_ascii_alphanumeric()||matches!(c,b'_'|b'-'|b'.'))&&s!="."&&s!=".."}
fn relpath(s:&str)->bool{s.is_empty()||(s.len()<=256&&s.split('/').all(|c|plain_component(c,100)) )}
fn id(s:&str)->bool{s.len()<=64&&s.as_bytes().first().is_some_and(|c|c.is_ascii_lowercase())&&s.bytes().all(|c|c.is_ascii_lowercase()||c.is_ascii_digit()||c==b'-')}
fn version(s:&str)->bool{s.is_empty()||(s.len()<=32&&s.split('.').count()>=2&&s.split('.').count()<=4&&s.split('.').all(|p|!p.is_empty()&&p.len()<=8&&p.bytes().all(|c|c.is_ascii_digit())))}
fn date(s:&str)->bool{s.is_empty()||(s.len()==10&&s.bytes().enumerate().all(|(i,c)|if i==4||i==7{c==b'-'}else{c.is_ascii_digit()}))}
fn official_url(row:&CatalogRow,s:&str)->bool{
 if s.is_empty(){return true}
 if (row.id=="dwcdb"&&s=="https://app.dreamworkshops.lu/")||(row.id=="dreammail"&&s=="https://dreammail.animyou-mail.workers.dev/"){return true}
 let Some(host)=s.strip_prefix("https://").and_then(|s|s.strip_suffix('/')) else{return false};
 let Some(subdomain)=host.strip_suffix(".animyou.workers.dev")else{return false};
 id(subdomain)&&!subdomain.ends_with('-')
}
fn validate_rows(rows:&[CatalogRow])->Result<()> {
 require(!rows.is_empty()&&rows.len()<=128,"Inventaire catalogue vide ou trop grand")?;
 let mut ids=BTreeSet::new();let mut urls=BTreeSet::new();
 for r in rows {
  require(id(&r.id)&&!matches!(r.id.as_str(),"bitmap"|"vector"|"anitoon"|"forge"|"anvil"|"dreamhub"|"constructor"|"prototype"),"Identifiant catalogue invalide ou réservé")?;
  require(ids.insert(r.id.as_str()),"Identifiant catalogue dupliqué")?;
  require(text(&r.name,100,false)&&text(&r.description,600,false)&&text(&r.initials,12,false)&&text(&r.category,80,false),"Texte catalogue invalide")?;
  require(r.color.len()==7&&r.color.starts_with('#')&&r.color.as_bytes()[1..].iter().all(|c|c.is_ascii_hexdigit()),"Couleur catalogue invalide")?;
  require(version(&r.version)&&matches!(r.kind.as_str(),"web"|"desktop"|"android"|"project")&&matches!(r.section.as_str(),"production"|"web"|"gestion"|"utilitaires"|"prototype"),"Version, type ou section invalide")?;
  require(!r.categories.is_empty()&&r.categories.len()<=8&&r.categories.iter().all(|s|text(s,80,false))&&r.categories.iter().collect::<BTreeSet<_>>().len()==r.categories.len(),"Catégories invalides")?;
  if let Some(u)=&r.url{require(official_url(r,u)&& (u.is_empty()||urls.insert(u.as_str())),"Adresse officielle invalide ou dupliquée")?;}
  if let Some(u)=&r.project_url{require(u.is_empty()||(r.id=="dreamdrive"&&u=="https://github.com/Vincentdesloover/DreamDrive/actions"),"Lien projet non autorisé")?;}
  if let Some(u)=&r.download{require(u.is_empty()||(r.id=="pvp"&&u=="https://drive.google.com/drive/u/0/search?q=PVP%20V1.00%20-%20Installation%20Windows"),"Lien téléchargement non autorisé")?;}
  require(!r.manual_install.unwrap_or(false)||r.id=="pvp","Installation indépendante non autorisée")?;
  require(!r.pwa.unwrap_or(false)||r.kind=="web"&&r.url.as_ref().is_some_and(|s|!s.is_empty()),"PWA sans adresse officielle")?;
  require(!r.published.unwrap_or(false)||r.url.as_ref().is_some_and(|s|!s.is_empty()),"Publication sans adresse officielle")?;
  if let Some(s)=&r.github_repo{require(s.is_empty()||s.strip_prefix("Vincentdesloover/").is_some_and(|s|plain_component(s,100)),"Dépôt origine invalide")?;}
  if let Some(s)=&r.asset_name{require(s.is_empty()||plain_component(s,120),"Nom de ressource invalide")?;}
  for s in [&r.source_path,&r.version_path].into_iter().flatten(){require(relpath(s),"Chemin de provenance invalide")?;}
  if let Some(s)=&r.source_format{require(matches!(s.as_str(),""|"json"|"jsonCompact"|"title"|"release"|"readme"),"Format provenance invalide")?;}
  for s in [&r.known_at,&r.released_at].into_iter().flatten(){require(date(s),"Date de provenance invalide")?;}
  if let Some(s)=&r.known_origin{require(text(s,240,true),"Provenance invalide")?;}
  if let Some(s)=&r.channel{require(matches!(s.as_str(),""|"Stable"|"Beta"|"Preview"|"Development"),"Canal de présentation invalide")?;}
  if let Some(a)=&r.aliases{require(a.len()<=8&&a.iter().all(|s|text(s,100,false))&&a.iter().collect::<BTreeSet<_>>().len()==a.len(),"Alias catalogue invalides")?;}
 }
 Ok(())
}
fn parse_authenticated(raw:&[u8],signature:&[u8],key:&[u8;32])->Result<VerifiedCatalog>{
 require(!raw.is_empty()&&raw.len()<=MAX_CATALOG_BYTES&&signature.len()==64,"Catalogue distant trop grand ou signature invalide")?;
 let vk=VerifyingKey::from_bytes(key).map_err(|_|fail("Clé catalogue invalide"))?;
 let sig=Signature::from_slice(signature).map_err(|_|fail("Signature catalogue invalide"))?;
 let mut message=Vec::with_capacity(CATALOG_DOMAIN.len()+raw.len());message.extend_from_slice(CATALOG_DOMAIN);message.extend_from_slice(raw);
 vk.verify_strict(&message,&sig).map_err(|_|fail("Signature catalogue invalide"))?;
 let m:Manifest=serde_json::from_slice(raw).map_err(|_|fail("Structure catalogue invalide"))?;
 require(m.format=="animyou.forge-catalogue"&&m.schema==1&&m.sequence>0&&m.expires_at>m.issued_at&&m.expires_at-m.issued_at<=MAX_AGE,"Format, séquence ou période catalogue invalide")?;
 validate_rows(&m.rows)?;
 Ok(VerifiedCatalog{manifest:m,raw:raw.to_vec(),signature:signature.try_into().map_err(|_|fail("Signature catalogue invalide"))?})
}
pub fn verify_catalog(raw:&[u8],signature:&[u8],key:&[u8;32],min_seq:u64,now:u64)->Result<VerifiedCatalog>{
 let c=parse_authenticated(raw,signature,key)?;
 require(c.sequence()>=min_seq&&c.fresh(now),"Catalogue distant obsolète ou expiré")?;
 Ok(c)
}
fn preserve_baseline(base:&[CatalogRow],next:&[CatalogRow])->Result<()> {
 // Protect historical favorite IDs and existing link destinations. A newly
 // published signed app may be added, but baseline IDs/legacy URLs cannot be lost.
 for old in base {
  let n=next.iter().find(|r|r.id==old.id).ok_or_else(||fail("Une application existante manque dans le catalogue"))?;
  for (a,b) in [(&old.url,&n.url),(&old.project_url,&n.project_url),(&old.download,&n.download)] {
   if a.as_ref().is_some_and(|s|!s.is_empty()){require(a==b,"Adresse historique modifiée sans migration explicite")?;}
  }
 }
 Ok(())
}
fn safe_regular(m:&fs::Metadata)->bool{
 if !m.is_file()||m.file_type().is_symlink(){return false}
 #[cfg(windows)] {use std::os::windows::fs::MetadataExt; if m.file_attributes()&0x400!=0{return false}}
 true
}
fn safe_dir(m:&fs::Metadata)->bool{
 if !m.is_dir()||m.file_type().is_symlink(){return false}
 #[cfg(windows)] {use std::os::windows::fs::MetadataExt; if m.file_attributes()&0x400!=0{return false}}
 true
}
fn safe_parent(path:&Path)->Result<()> {
 require(path.is_absolute()&&path.file_name().is_some(),"Emplacement cache invalide")?;
 let p=path.parent().ok_or_else(||fail("Emplacement cache invalide"))?;
 require(p.ancestors().all(|d|fs::symlink_metadata(d).is_ok_and(|m|safe_dir(&m))),"Dossier cache non sûr")
}
fn read_cache(path:&Path,key:&[u8;32])->Result<Option<VerifiedCatalog>>{
 safe_parent(path)?;
 let meta=match fs::symlink_metadata(path){Ok(m)=>m,Err(e) if e.kind()==std::io::ErrorKind::NotFound=>return Ok(None),Err(_)=>return Err(fail("Cache catalogue indisponible"))};
 require(safe_regular(&meta)&&meta.len()<= (MAX_CATALOG_BYTES+CACHE_MAGIC.len()+64) as u64,"Cache catalogue non sûr ou trop grand")?;
 let mut b=Vec::new(); fs::File::open(path).map_err(|_|fail("Cache catalogue indisponible"))?.take((MAX_CATALOG_BYTES+CACHE_MAGIC.len()+65)as u64).read_to_end(&mut b).map_err(|_|fail("Lecture cache refusée"))?;
 require(b.starts_with(CACHE_MAGIC)&&b.len()>CACHE_MAGIC.len()+64&&b.len()<=MAX_CATALOG_BYTES+CACHE_MAGIC.len()+64,"Cache catalogue altéré")?;
 let sig_end=CACHE_MAGIC.len()+64;let c=parse_authenticated(&b[sig_end..],&b[CACHE_MAGIC.len()..sig_end],key)?;
 Ok(Some(c))
}
// Cooperating processes serialize durable refreshes. The lock handle is
// released automatically on process exit; it is never used as catalogue data.
fn refresh_lock(path:&Path)->Result<fs::File>{
 safe_parent(path)?;
 let lock=path.with_extension("refresh.lock");
 require(lock!=path,"Emplacement de verrou catalogue invalide")?;
 match fs::symlink_metadata(&lock){Ok(m)=>require(safe_regular(&m),"Verrou catalogue non sûr")?,Err(e) if e.kind()==std::io::ErrorKind::NotFound=>{},Err(_)=>return Err(fail("Verrou catalogue indisponible"))}
 let file=fs::OpenOptions::new().read(true).write(true).create(true).truncate(false).open(&lock).map_err(|_|fail("Verrou catalogue indisponible"))?;
 require(file.metadata().is_ok_and(|m|safe_regular(&m))&&fs::symlink_metadata(&lock).is_ok_and(|m|safe_regular(&m)),"Verrou catalogue non sûr")?;
 file.try_lock().map_err(|_|fail("Une actualisation catalogue est déjà en cours"))?;
 Ok(file)
}
fn save_cache(path:&Path,c:&VerifiedCatalog)->Result<()>{
 safe_parent(path)?;
 match fs::symlink_metadata(path){Ok(m)=>require(safe_regular(&m),"Cache catalogue non sûr")?,Err(e) if e.kind()==std::io::ErrorKind::NotFound=>{},Err(_)=>return Err(fail("Cache catalogue indisponible"))}
 let mut tmp=NamedTempFile::new_in(path.parent().ok_or_else(||fail("Dossier cache invalide"))?).map_err(|_|fail("Cache catalogue indisponible"))?;
 tmp.write_all(CACHE_MAGIC).and_then(|_|tmp.write_all(&c.signature)).and_then(|_|tmp.write_all(&c.raw)).and_then(|_|tmp.as_file().sync_all()).map_err(|_|fail("Écriture cache catalogue échouée"))?;
 tmp.persist(path).map_err(|_|fail("Publication atomique cache catalogue échouée"))?;
 Ok(())
}
/// One application-owned instance, serialize calls through a mutex. Cache is
/// independent of installation receipts and preferences. Corrupt local state
/// fails closed (must review/recover explicitly; do not silently reset sequence).
pub struct CatalogCache { path:PathBuf,key:[u8;32],bundled:Vec<CatalogRow>,current:Option<VerifiedCatalog>,cache_fault:bool,last_error:Option<String> }
impl CatalogCache {
 pub fn open(path:PathBuf,key:[u8;32],bundled_json:&[u8])->Result<Self>{
  require(bundled_json.len()<=MAX_CATALOG_BYTES,"Catalogue embarqué trop grand")?;
  let bundled:Vec<CatalogRow>=serde_json::from_slice(bundled_json).map_err(|_|fail("Catalogue embarqué invalide"))?;validate_rows(&bundled)?;
  let (current,cache_fault,last_error)=match read_cache(&path,&key){
   Ok(Some(c))=>match preserve_baseline(&bundled,c.rows()){Ok(())=>(Some(c),false,None),Err(e)=>(None,true,Some(e))},
   Ok(None)=>(None,false,None),Err(e)=>(None,true,Some(e)),
  };
  Ok(Self{path,key,bundled,current,cache_fault,last_error})
 }
 pub fn snapshot(&self,now:u64)->CatalogSnapshot{
  match &self.current{
   Some(c)=>{let stale=!c.fresh(now);CatalogSnapshot{rows:c.rows().to_vec(),status:CatalogStatus{source:if stale{"signed-cache-stale"}else{"signed-cache"},sequence:c.sequence(),issued_at:Some(c.manifest.issued_at),expires_at:Some(c.expires_at()),stale,message:self.last_error.clone().unwrap_or_else(||if stale{"Dernier catalogue signé conservé ; actualisation nécessaire".into()}else{"Catalogue signé vérifié".into()})}}},
   None=>CatalogSnapshot{rows:self.bundled.clone(),status:CatalogStatus{source:"bundled",sequence:0,issued_at:None,expires_at:None,stale:true,message:self.last_error.clone().unwrap_or_else(||"Catalogue embarqué ; actualisation distante en attente".into())}},
  }
 }
 pub fn mark_unavailable(&mut self){self.last_error=Some("Catalogue distant indisponible ; dernier catalogue conservé".into());}
 pub fn accept(&mut self,raw:&[u8],sig:&[u8],now:u64)->Result<CatalogSnapshot>{
  let result=(||{
   require(!self.cache_fault,"État local catalogue altéré ; contrôle nécessaire avant actualisation")?;
   let _lock=refresh_lock(&self.path)?;
   // Re-read durable state before replacement; a different process or external
   // change must not silently lower the known sequence or select another cache.
   let disk=read_cache(&self.path,&self.key)?;
   match (&self.current,&disk){
    (None,None)=>{},(Some(a),Some(b)) if a.raw==b.raw&&a.signature==b.signature=>{},
    _=>return Err(fail("Cache catalogue modifié hors session ; redémarrage contrôlé nécessaire")),
   }
   let c=verify_catalog(raw,sig,&self.key,self.current.as_ref().map_or(1,|a|a.sequence()),now)?;
   preserve_baseline(&self.bundled,c.rows())?;
   if let Some(old)=&self.current{
    if old.sequence()==c.sequence(){require(old.raw==c.raw&&old.signature==c.signature,"Catalogue différent avec séquence identique")?;return Ok(())}
   }
   save_cache(&self.path,&c)?;self.current=Some(c);Ok(())
  })();
  match result{Ok(())=>{self.last_error=None;Ok(self.snapshot(now))},Err(e)=>{self.last_error=Some(e.clone());Err(e)}}
 }
}
