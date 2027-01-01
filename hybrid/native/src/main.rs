#![cfg_attr(all(windows, not(debug_assertions)), windows_subsystem = "windows")]
#[cfg(windows)]
mod windows_integration;
#[cfg(windows)]
mod self_update;
use animyou_distribution_core::{
    Store, VerifiedIndex, VerifiedHubIntegrity, assemble_package, is_hub_installer, verify_index, verify_hub_integrity, hub_transition,
};
use animyou_distribution_core::catalog_auth::{
    CatalogCache, CATALOG_PATH, CATALOG_SIGNATURE_PATH, MAX_CATALOG_BYTES,
};
const HUB_VERSION: &str = env!("CARGO_PKG_VERSION");
use serde::{Deserialize, Serialize};
use std::{
    collections::BTreeMap,
    fs,
    io::{Read, Write},
    path::{Path, PathBuf},
    sync::{Arc, Mutex},
    time::{Duration, SystemTime, UNIX_EPOCH},
};
use tauri::{AppHandle, Emitter, Manager, State};
use tauri_plugin_dialog::DialogExt;
use tauri_plugin_opener::OpenerExt;
const ORIGIN: &str = "https://dreamhub.animyou.workers.dev";
const CATALOG: &str = include_str!("../frontend/catalog.json");
fn catalog_rows() -> Result<Vec<serde_json::Value>, String> {
    let rows: Vec<serde_json::Value> = serde_json::from_str(CATALOG).map_err(e)?;
    if rows.is_empty() {
        return Err("Catalogue local embarqué vide".into());
    }
    Ok(rows)
}
// Independent, authenticated presentation metadata. Never installation authority.
fn bundled_catalog_snapshot(message: &str) -> Result<serde_json::Value, String> {
    Ok(serde_json::json!({"rows": catalog_rows()?, "status": {
        "source": "bundled", "sequence": 0, "issued_at": null, "expires_at": null,
        "stale": true, "message": message
    }}))
}
fn catalog_snapshot(state: &AppState) -> Result<serde_json::Value, String> {
    if let Some(cache) = &state.catalog_cache {
        let cache=cache.try_lock().map_err(|_| "Actualisation catalogue en cours")?;
        serde_json::to_value(cache.snapshot(now()?)).map_err(e)
    } else {
        bundled_catalog_snapshot("Catalogue embarqué ; cache authentifié indisponible")
    }
}
#[tauri::command]
fn native_catalog(window: tauri::WebviewWindow,state: State<'_,AppState>) -> Result<Vec<serde_json::Value>, String> {
    if window.label() != "main" {
        return Err("Catalogue local réservé à la fenêtre principale".into());
    }
    serde_json::from_value(catalog_snapshot(&state)?["rows"].clone()).map_err(e)
}
#[tauri::command]
fn native_catalog_snapshot(window:tauri::WebviewWindow,state:State<'_,AppState>)->Result<serde_json::Value,String>{
    if window.label()!="main" {return Err("Catalogue réservé à la fenêtre principale".into());}
    catalog_snapshot(&state)
}
#[tauri::command]
async fn native_catalog_refresh(window:tauri::WebviewWindow,state:State<'_,AppState>)->Result<serde_json::Value,String>{
    if window.label()!="main"{return Err("Actualisation réservée à la fenêtre principale".into());}
    let Some(cache)=state.catalog_cache.clone() else{
        return bundled_catalog_snapshot("Catalogue embarqué ; cache authentifié indisponible");
    };
    let request=state.catalog_request.clone();
    tauri::async_runtime::spawn_blocking(move||{
        // Metadata and package feeds have separate locks and never share sequence authority.
        let _fetch=request.try_lock().map_err(|_|"Actualisation catalogue déjà en cours")?;
        let fetched=remote_get(CATALOG_PATH,MAX_CATALOG_BYTES as u64)
            .and_then(|raw|remote_get(CATALOG_SIGNATURE_PATH,64).map(|sig|(raw,sig)));
        let mut cache=cache.lock().map_err(e)?;
        let at=now()?;
        match fetched{
            Ok((raw,sig))=>{let _=cache.accept(&raw,&sig,at);}
            Err(_)=>cache.mark_unavailable(),
        }
        // Failed validation retains the last verified snapshot and reports its true status.
        serde_json::to_value(cache.snapshot(at)).map_err(e)
    }).await.map_err(e)?
}
const PUBLIC_KEY: Option<&str> = option_env!("ANIMYOU_RELEASE_PUBLIC_KEY_HEX");
fn e(x: impl std::fmt::Display) -> String {
    x.to_string()
}
fn key() -> Result<[u8; 32], String> {
    let value =
        PUBLIC_KEY.ok_or("Aucune clé de publication officielle intégrée à cette compilation")?;
    let mut key = [0; 32];
    hex::decode_to_slice(value, &mut key).map_err(e)?;
    Ok(key)
}
fn now() -> Result<u64, String> {
    Ok(SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map_err(e)?
        .as_secs())
}
fn catalog_id(id: &str) -> &str {
    match id {
        "photolab" => "bitmap",
        "vectorlab" => "vector",
        "dreamtoon" => "anitoon",
        _ => id,
    }
}
fn ui_id(id: &str) -> &str {
    match id {
        "bitmap" => "photolab",
        "vector" => "vectorlab",
        "anitoon" => "dreamtoon",
        _ => id,
    }
}
#[derive(Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Preferences {
    store: PathBuf,
    channel: String,
    auto_update: bool,
}
#[derive(Default)]
struct Runtime {
    store: Option<Store>,
    prefs: Option<Preferences>,
    index: Option<VerifiedIndex>,
    hub_integrity: Option<VerifiedHubIntegrity>,
    hub_auto_update: bool,
    hub_update_message: String,
    hub_check_at: Option<u64>,
    message: String,
    children: BTreeMap<String, std::process::Child>,
    busy: bool,
}
struct AppState {
    inner: Arc<Mutex<Runtime>>,
    config: PathBuf,
    catalog_cache: Option<Arc<Mutex<CatalogCache>>>,
    catalog_request: Arc<Mutex<()>>,
}
#[derive(Clone, Serialize)]
struct InstalledSummary {
    version: String,
    display_version: String,
    channel: String,
    healthy: bool,
}
#[derive(Clone, Serialize)]
struct AvailableSummary {
    version: String,
    display_version: String,
    channel: String,
    bytes: u64,
    restore: bool,
}
#[derive(Serialize)]
struct Status {
    installed: BTreeMap<String, InstalledSummary>,
    available: BTreeMap<String, AvailableSummary>,
    history: BTreeMap<String, Vec<String>>,
    standalone: BTreeMap<String, String>,
    hub_version: String,
    hub_updates: Vec<AvailableSummary>,
    hub_auto_update: bool,
    hub_update_message: String,
    hub_check_at: Option<u64>,
    hub_latest_version: Option<String>,
    hub_update_history: Vec<serde_json::Value>,
    hub_failed_version: Option<String>,
    hub_relaunch_pending: bool,
    store: Option<String>,
    channel: String,
    auto_update: bool,
    message: String,
    busy: bool,
    release_key: bool,
}
#[derive(Clone, Serialize)]
struct Progress {
    app: String,
    phase: String,
    done: u64,
    total: u64,
}
fn status_of(r: &Runtime) -> Status {
    let mut installed = BTreeMap::new();
    let mut history = BTreeMap::new();
    let mut available = BTreeMap::new();
    let c = r
        .prefs
        .as_ref()
        .map(|p| p.channel.as_str())
        .unwrap_or("stable");
    if let Some(store) = &r.store {
        for (id, v) in store.active() {
            installed.insert(
                ui_id(id).into(),
                InstalledSummary {
                    version: v.version.clone(),
                    display_version: v.display_version.clone(),
                    channel: v.channel.clone(),
                    healthy: store.executable(id).is_ok(),
                },
            );
            if let Ok(rows) = store.history(id) {
                history.insert(
                    ui_id(id).into(),
                    rows.iter().map(|x| x.version.clone()).collect(),
                );
            }
        }
    }
    let mut hub_updates = Vec::new();
    if let Some(idx) = r
        .index
        .as_ref()
        .filter(|idx| now().is_ok_and(|at| idx.fresh_at(at)))
    {
        for p in idx.packages().iter().filter(|x| x.channel == c) {
            if p.app == "dreamhub" {
                if is_hub_installer(p) && p.version != HUB_VERSION && r.hub_integrity.as_ref().is_some_and(|proof|hub_transition(idx,proof,c,HUB_VERSION,&p.version,semver::Version::parse(&p.version).ok()<semver::Version::parse(HUB_VERSION).ok(),now().unwrap_or(u64::MAX)).is_ok()) {
                    hub_updates.push(AvailableSummary {
                        version: p.version.clone(),
                        display_version: p.display_version.clone(),
                        channel: p.channel.clone(),
                        bytes: p.bytes,
                        restore: semver::Version::parse(&p.version).ok()
                            < semver::Version::parse(HUB_VERSION).ok(),
                    });
                }
                continue;
            }
            let i = ui_id(&p.app);
            let replace = available
                .get(i)
                .map(|old: &AvailableSummary| {
                    semver::Version::parse(&p.version).ok()
                        > semver::Version::parse(&old.version).ok()
                })
                .unwrap_or(true);
            if replace {
                available.insert(
                    i.into(),
                    AvailableSummary {
                        version: p.version.clone(),
                        display_version: p.display_version.clone(),
                        channel: p.channel.clone(),
                        bytes: p.bytes,
                        restore: false,
                    },
                );
            }
        }
    }
    #[cfg(windows)]
    let standalone = windows_integration::standalone_installations()
        .into_iter()
        .filter(|(id, _)| !installed.contains_key(ui_id(id)))
        .map(|(id, version)| (ui_id(&id).to_string(), version))
        .collect();
    #[cfg(not(windows))]
    let standalone = BTreeMap::new();
    hub_updates.sort_by_key(|p| std::cmp::Reverse(semver::Version::parse(&p.version).ok()));
    #[cfg(windows)]
    let last=self_update::last_result();
    #[cfg(not(windows))]
    let last:Option<HubLastResult>=None;
    // Availability comes exclusively from the fresh signed index and its
    // companion signed installer proof. An empty transition list alone
    // does not mean up-to-date (missing recovery, wrong channel, offline).
    let hub_latest_version = r.index.as_ref()
        .filter(|idx| now().is_ok_and(|at| idx.fresh_at(at)))
        .and_then(|idx| r.hub_integrity.as_ref().and_then(|proof|
            idx.packages().iter()
                .filter(|p| p.channel == c && is_hub_installer(p) && proof.entry(p).is_ok())
                .max_by_key(|p| semver::Version::parse(&p.version).ok())
                .map(|p| p.version.clone())));
    let current_recovery = r.index.as_ref()
        .filter(|idx| now().is_ok_and(|at| idx.fresh_at(at)))
        .is_some_and(|idx| r.hub_integrity.as_ref().is_some_and(|proof|
            idx.packages().iter().any(|p| p.channel==c && p.version==HUB_VERSION
                && is_hub_installer(p) && proof.entry(p).is_ok())));
    let hub_update_message = if !r.hub_update_message.is_empty(){
        r.hub_update_message.clone()
    } else if r.hub_check_at.is_some() && !current_recovery{
        "Mise à jour de Forge indisponible : preuve signée du programme ou version de secours absente pour ce canal".into()
    } else {String::new()};
    #[cfg(windows)]
    let hub_update_history = self_update::history();
    #[cfg(not(windows))]
    let hub_update_history = Vec::new();
    let failed=last.as_ref().filter(|x|matches!(x.status.as_str(),"failed"|"rolled_back"|"rollback_pending")).map(|x|x.target.clone());
    Status {
        installed,
        available,
        history,
        standalone,
        hub_version: HUB_VERSION.into(),
        hub_updates,
        hub_auto_update:r.hub_auto_update,
        hub_update_message,
        hub_check_at:r.hub_check_at,
        hub_latest_version,
        hub_update_history,
        hub_failed_version:failed,
        hub_relaunch_pending:std::env::var_os("ANIMYOU_SELF_UPDATE_JOB").is_some(),
        store: r
            .prefs
            .as_ref()
            .map(|x| x.store.to_string_lossy().into_owned()),
        channel: c.into(),
        auto_update: r.prefs.as_ref().is_some_and(|p| p.auto_update),
        message: r.message.clone(),
        busy: r.busy,
        release_key: PUBLIC_KEY.is_some(),
    }
}
#[cfg(not(windows))]
struct HubLastResult {status:String,target:String,message:String}
#[derive(Serialize,Deserialize)]
#[serde(deny_unknown_fields)]
struct HubAutoPreference {enabled:bool}
fn hub_pref_path(config:&Path)->Result<PathBuf,String>{Ok(config.parent().ok_or("Configuration absente")?.join("hub-auto-update.json"))}
fn hub_pref_read(config:&Path)->bool {
    hub_pref_path(config).ok().and_then(|p| {
        #[cfg(windows)] {self_update::validate_profile_parent(p.parent()?).ok()?;}
        let m=fs::symlink_metadata(&p).ok()?; if !m.is_file() || m.file_type().is_symlink() || m.len()>1024 {return None;}
        #[cfg(windows)] {use std::os::windows::fs::MetadataExt;if m.file_attributes()&0x400!=0{return None;}}
        serde_json::from_slice::<HubAutoPreference>(&fs::read(p).ok()?).ok()
    }).is_some_and(|p|p.enabled)
}
#[tauri::command]
fn native_hub_settings(window:tauri::WebviewWindow,state:State<'_,AppState>,enabled:bool)->Result<Status,String>{
    if window.label()!="main"{return Err("Réglage réservé à la fenêtre principale".into());}
    let mut r=state.inner.try_lock().map_err(|_|"Opération Windows en cours")?;
    if r.busy{return Err("Opération Windows en cours".into());}
    let path=hub_pref_path(&state.config)?;
    #[cfg(windows)] {self_update::validate_profile_parent(path.parent().ok_or("Configuration absente")?)?;}
    if path.exists(){let m=fs::symlink_metadata(&path).map_err(e)?;if !m.is_file()||m.file_type().is_symlink(){return Err("Réglage local invalide".into());}#[cfg(windows)]{use std::os::windows::fs::MetadataExt;if m.file_attributes()&0x400!=0{return Err("Réglage local lié".into());}}}
    let mut f=tempfile::NamedTempFile::new_in(path.parent().ok_or("Configuration absente")?).map_err(e)?;
    f.write_all(&serde_json::to_vec(&HubAutoPreference{enabled}).map_err(e)?).map_err(e)?;f.as_file().sync_all().map_err(e)?;f.persist(&path).map_err(e)?;
    r.hub_auto_update=enabled;Ok(status_of(&r))
}
#[tauri::command]
fn native_update_ready(window:tauri::WebviewWindow)->Result<bool,String>{
    if window.label()!="main"{return Err("Confirmation de démarrage réservée à la fenêtre principale".into());}
    #[cfg(windows)] {self_update::mark_ready()?;}
    Ok(std::env::var_os("ANIMYOU_SELF_UPDATE_JOB").is_some())
}
#[tauri::command]
fn native_update_result(window:tauri::WebviewWindow)->Result<Option<serde_json::Value>,String>{
    if window.label()!="main"{return Err("Résultat réservé à la fenêtre principale".into());}
    #[cfg(windows)] {return self_update::last_result().map(serde_json::to_value).transpose().map_err(e);}
    #[cfg(not(windows))] {Ok(None)}
}
fn config_write(path: &Path, p: &Preferences) -> Result<(), String> {
    let parent = path.parent().ok_or("Dossier de configuration invalide")?;
    fs::create_dir_all(parent).map_err(e)?;
    let mut f = tempfile::NamedTempFile::new_in(parent).map_err(e)?;
    f.write_all(&serde_json::to_vec(p).map_err(e)?).map_err(e)?;
    f.as_file().sync_all().map_err(e)?;
    f.persist(path).map_err(e)?;
    Ok(())
}
fn remote_get(path: &str, max: u64) -> Result<Vec<u8>, String> {
    let agent = ureq::Agent::new_with_config(
        ureq::config::Config::builder()
            .max_redirects(0)
            .timeout_global(Some(Duration::from_secs(30)))
            .build(),
    );
    let target = format!("{ORIGIN}{path}");
    let mut resp = agent.get(&target).call().map_err(e)?;
    let mut body = Vec::new();
    resp.body_mut()
        .as_reader()
        .take(max + 1)
        .read_to_end(&mut body)
        .map_err(e)?;
    if body.len() as u64 > max {
        return Err("Réponse trop volumineuse".into());
    }
    Ok(body)
}
fn get_index(min_sequence: u64) -> Result<VerifiedIndex, String> {
    let k = key()?;
    let body = remote_get("/distribution/index.json", 2 * 1024 * 1024)?;
    let sig = remote_get("/distribution/index.sig", 64)?;
    verify_index(&body, &sig, &k, now()?, min_sequence)
}
fn get_hub_integrity(idx:&VerifiedIndex)->Result<VerifiedHubIntegrity,String>{
    let raw=remote_get("/distribution/hub-integrity.json",2*1024*1024)?;
    let sig=remote_get("/distribution/hub-integrity.sig",64)?;
    verify_hub_integrity(&raw,&sig,&key()?,idx)
}
fn fetch_chunk(c: &animyou_distribution_core::Chunk, out: &mut dyn Write) -> Result<(), String> {
    let agent = ureq::Agent::new_with_config(
        ureq::config::Config::builder()
            .max_redirects(0)
            .timeout_global(Some(Duration::from_secs(120)))
            .build(),
    );
    let url = format!("{ORIGIN}/distribution/chunks/{}.bin", c.sha256);
    let mut r = agent.get(&url).call().map_err(e)?;
    let mut reader = r.body_mut().as_reader().take(c.bytes + 1);
    std::io::copy(&mut reader, out).map_err(e)?;
    Ok(())
}
fn allowed_id(id: &str) -> Result<String, String> {
    let a = catalog_id(id);
    if a != "dreamhub" && animyou_distribution_core::APPS.contains(&a) {
        Ok(a.into())
    } else {
        Err("Logiciel Windows hors catalogue signé".into())
    }
}
fn with_busy<F, R>(shared: Arc<Mutex<Runtime>>, work: F) -> Result<R, String>
where
    F: FnOnce(&mut Runtime) -> Result<R, String>,
{
    let mut r = shared.lock().map_err(e)?;
    if r.busy {
        return Err("Une tâche Windows est déjà en cours".into());
    }
    r.busy = true;
    let result = work(&mut r);
    r.busy = false;
    if let Err(ref err) = result {
        r.message = err.clone()
    }
    result
}
#[tauri::command]
async fn native_status(state: State<'_, AppState>) -> Result<Status, String> {
    let shared = state.inner.clone();
    tauri::async_runtime::spawn_blocking(move || {
        let r = shared
            .try_lock()
            .map_err(|_| "Opération Windows en cours".to_string())?;
        Ok(status_of(&r))
    })
    .await
    .map_err(e)?
}
#[tauri::command]
async fn native_choose_store(app: AppHandle, state: State<'_, AppState>) -> Result<Status, String> {
    key()?; // No setup side effects in a build without a trusted release key.
    let shared = state.inner.clone();
    let config = state.config.clone();
    tauri::async_runtime::spawn_blocking(move||{let chosen=app.dialog().file().set_title("Choisir le dossier des logiciels Animyou").blocking_pick_folder().ok_or("Sélection annulée")?.into_path().map_err(e)?;let path=chosen.join("Animyou-Applications");if !path.exists(){fs::create_dir(&path).map_err(e)?;}with_busy(shared,|r|{if r.store.as_ref().is_some_and(|s|!s.active().is_empty()){return Err("Désinstalle ou sauvegarde d’abord les logiciels gérés par ce dossier ; aucun déplacement automatique".into())}let store=Store::open(&path,key()?)?;let prefs=Preferences{store:path,channel:r.prefs.as_ref().map(|x|x.channel.clone()).unwrap_or("stable".into()),auto_update:r.prefs.as_ref().is_some_and(|x|x.auto_update)};config_write(&config,&prefs)?;r.store=Some(store);r.prefs=Some(prefs);r.message="Dossier d’installation enregistré".into();Ok(status_of(r))})}).await.map_err(e)?
}
#[tauri::command]
async fn native_refresh(state: State<'_, AppState>) -> Result<Status, String> {
    let shared = state.inner.clone();
    tauri::async_runtime::spawn_blocking(move || {
        let min = {
            let mut r = shared
                .try_lock()
                .map_err(|_| "Opération Windows en cours".to_string())?;
            if r.busy {
                return Err("Opération Windows en cours".into());
            }
            r.busy = true;
            r.store.as_ref().map(Store::sequence).unwrap_or(0)
        };
        let fetched = get_index(min).map(|idx|{let proof=get_hub_integrity(&idx);(idx,proof)});
        let mut r = shared.lock().map_err(e)?;
        r.busy = false;
        r.hub_check_at = now().ok();
        match fetched {
            Ok((idx,proof)) => {
                if let Some(store) = r.store.as_mut() {
                    if let Err(err) = store.accept_index(&idx) {
                        r.index = None;
                        r.hub_integrity=None;
                        r.hub_update_message="Catalogue signé refusé".into();
                        r.message = format!("Catalogue Windows signé refusé : {err}");
                        return Err(r.message.clone());
                    }
                }
                r.hub_update_message=if proof.is_ok(){String::new()}else{"Mise à jour de Forge indisponible : preuve signée inaccessible ou refusée".into()};
                r.hub_integrity=proof.ok();
                r.index = Some(idx);
                r.message = "Catalogue Windows signé vérifié".into();
                Ok(status_of(&r))
            }
            Err(err) => {
                r.index = None;
                r.hub_integrity=None;
                r.hub_update_message="Mise à jour Forge indisponible : catalogue signé inaccessible".into();
                let message = format!("Vérification des paquets Windows indisponible ; catalogue local conservé : {err}");
                r.message = message.clone();
                Err(message)
            }
        }
    })
    .await
    .map_err(e)?
}
#[tauri::command]
fn native_settings(
    state: State<'_, AppState>,
    channel: String,
    auto_update: bool,
) -> Result<Status, String> {
    if !matches!(channel.as_str(), "stable" | "beta") {
        return Err("Canal invalide".into());
    }
    let mut r = state
        .inner
        .try_lock()
        .map_err(|_| "Opération Windows en cours".to_string())?;
    if r.busy {
        return Err("Opération Windows en cours".into());
    }
    let p = r
        .prefs
        .as_mut()
        .ok_or("Choisir d’abord le dossier d’installation")?;
    let previous = p.clone();
    p.channel = channel;
    p.auto_update = auto_update;
    if let Err(err) = config_write(&state.config, p) {
        *p = previous;
        return Err(err);
    }
    Ok(status_of(&r))
}
fn running(r: &mut Runtime, app: &str) -> bool {
    if let Some(child) = r.children.get_mut(app) {
        match child.try_wait() {
            Ok(Some(_)) => {
                r.children.remove(app);
                false
            }
            _ => true,
        }
    } else {
        false
    }
}
#[tauri::command]
async fn native_install(
    app: AppHandle,
    state: State<'_, AppState>,
    id: String,
) -> Result<Status, String> {
    let id = allowed_id(&id)?;
    let shared = state.inner.clone();
    tauri::async_runtime::spawn_blocking(move || {
        // Hold the mutex only for state transitions, not for network I/O. Existing installed
        // applications can still launch while the new version is being downloaded.
        let (channel, min, cache) = {
            let mut r = shared
                .try_lock()
                .map_err(|_| "Opération Windows en cours".to_string())?;
            if r.busy {
                return Err("Opération Windows en cours".into());
            }
            let c = r
                .prefs
                .as_ref()
                .ok_or("Choisir le dossier d’installation")?
                .channel
                .clone();
            let store = r.store.as_ref().ok_or("Dossier absent")?;
            #[cfg(windows)]
            if !store.active().contains_key(&id) && windows_integration::standalone_installations().contains_key(&id) {
                return Err("Installation indépendante détectée ; aucune deuxième installation automatique. Conserve ses documents et utilise son propre programme de mise à jour.".into());
            }
            let min = store.sequence();
            let cache = store.download_dir()?;
            r.busy = true;
            (c, min, cache)
        };
        let downloaded = (|| {
            let idx = get_index(min)?;
            let p = idx
                .packages()
                .iter()
                .filter(|p| p.app == id && p.channel == channel)
                .max_by_key(|p| semver::Version::parse(&p.version).ok())
                .cloned()
                .ok_or("Aucune distribution Windows signée disponible")?;
            let archive = assemble_package(&p, &cache, fetch_chunk, |done, total| {
                let _ = app.emit(
                    "native-progress",
                    Progress {
                        app: ui_id(&id).into(),
                        phase: "Téléchargement vérifié".into(),
                        done,
                        total,
                    },
                );
            })?;
            Ok::<_, String>((idx, p, archive))
        })();
        let mut r = shared.lock().map_err(e)?;
        let result = (|| {
            let (idx, p, archive) = downloaded?;
            let _ = app.emit(
                "native-progress",
                Progress {
                    app: ui_id(&id).into(),
                    phase: "Installation et contrôle".into(),
                    done: p.bytes,
                    total: p.bytes,
                },
            );
            let store = r.store.as_mut().ok_or("Dossier absent")?;
            store.install(&idx, &p, &archive)?;
            let mut warning = String::new();
            #[cfg(windows)]
            {
                let exe = store.executable(&id)?;
                let work = app.path().document_dir().map_err(e)?;
                if let Err(err) = windows_integration::register(store.root(), &id, &exe, &work) {
                    warning = format!(" · Raccourcis/associations : {}", err);
                }
            }
            r.index = Some(idx);
            r.message = format!(
                "{} V{} installée et vérifiée{}",
                id, p.display_version, warning
            );
            let _ = app.emit(
                "native-progress",
                Progress {
                    app: ui_id(&id).into(),
                    phase: "Terminé".into(),
                    done: p.bytes,
                    total: p.bytes,
                },
            );
            Ok::<(), String>(())
        })();
        r.busy = false;
        match result {
            Ok(()) => Ok(status_of(&r)),
            Err(err) => {
                r.message = err.clone();
                Err(err)
            }
        }
    })
    .await
    .map_err(e)?
}
/// A dedicated worker runs the existing official installer after the old Hub
/// exits. Exact target and current recovery installer are verified and staged
/// first; no path or command is supplied by the frontend.
#[tauri::command]
async fn native_self_update(app:AppHandle,window:tauri::WebviewWindow,state:State<'_,AppState>,version:String,restore:bool,confirmed:bool)->Result<(),String>{
    if window.label()!="main"{return Err("Mise à jour réservée à la fenêtre principale".into());}
    key()?;
    #[cfg(not(windows))]
    return Err("Installateur Windows uniquement".into());
    #[cfg(windows)] {
        let shared=state.inner.clone();
        let base=app.path().app_local_data_dir().map_err(e)?.join("hub-update-cache");
        tauri::async_runtime::spawn_blocking(move||{
            let (channel,min)={
                let mut r=shared.try_lock().map_err(|_|"Opération Windows en cours")?;
                if r.busy{return Err("Opération Windows en cours".into());}
                if !confirmed && (restore||!r.hub_auto_update||!r.children.is_empty()||std::env::var_os("ANIMYOU_SELF_UPDATE_JOB").is_some()||self_update::last_result().is_some_and(|x|x.target==version&&matches!(x.status.as_str(),"failed"|"rolled_back"|"rollback_pending"))){return Err("Confirmation nécessaire".into());}
                let channel=r.prefs.as_ref().ok_or("Configuration absente")?.channel.clone();let min=r.store.as_ref().ok_or("Dossier absent")?.sequence();r.busy=true;(channel,min)
            };
            let prepared=(||{
                let idx=get_index(min)?;let proof=get_hub_integrity(&idx)?;
                let t=hub_transition(&idx,&proof,&channel,HUB_VERSION,&version,restore,now()?)?;
                let target=t.target.clone();let recovery=t.recovery.clone();
                if animyou_distribution_core::sha_file(&std::env::current_exe().map_err(e)?)?.1!=t.recovery_integrity.installed_exe_sha256{return Err("L’exécutable DreamHub actuel ne correspond pas à la version officielle".into());}
                {
                    let mut r=shared.lock().map_err(e)?;r.store.as_mut().ok_or("Dossier absent")?.accept_index(&idx)?;r.index=Some(idx.clone());r.hub_integrity=Some(proof.clone());
                }
                // The worker has the same cache root, rejects all reparse paths.
                let safe_base=self_update::prepare_cache()?;if safe_base!=base{return Err("Cache de mise à jour inattendu".into());}
                let job=tempfile::Builder::new().prefix("job-").tempdir_in(&safe_base).map_err(e)?;
                let total=target.bytes.checked_add(recovery.bytes).ok_or("Taille invalide")?;
                let mut offset=0;
                for (name,p,phase) in [("target",target,"Téléchargement de Forge"),("recovery",recovery,"Vérification du secours officiel")] {
                    let root=job.path().join(name);fs::create_dir(&root).map_err(e)?;
                    let mut stage=Store::open(&root,key()?)?;let cache=stage.download_dir()?;
                    let archive=assemble_package(&p,&cache,fetch_chunk,|done,_|{let _=app.emit("native-progress",Progress{app:"dreamhub".into(),phase:phase.into(),done:offset+done,total});})?;
                    stage.install(&idx,&p,&archive)?;stage.executable("dreamhub")?;offset+=p.bytes;
                }
                let _=app.emit("native-progress",Progress{app:"dreamhub".into(),phase:"Installation Windows préparée".into(),done:total,total});
                self_update::launch_worker(job.path(),&idx,&proof,&channel,&version,restore)?;
                let _=job.keep();Ok::<(),String>(())
            })();
            let mut r=shared.lock().map_err(e)?;
            if let Err(err)=prepared{r.busy=false;r.hub_update_message=err.clone();return Err(err);}
            r.hub_update_message="Installation Windows en cours ; Forge se relancera après vérification".into();drop(r);app.exit(0);Ok(())
        }).await.map_err(e)?
    }
}
#[tauri::command]
async fn native_uninstall(
    state: State<'_, AppState>,
    id: String,
    confirmed: bool,
) -> Result<Status, String> {
    let id = allowed_id(&id)?;
    if id == "dreamhub" {
        return Err("Utilise la désinstallation normale de DreamHub Windows ; tes projets ne sont pas dans l’installation".into());
    }
    let shared = state.inner.clone();
    tauri::async_runtime::spawn_blocking(move || {
        with_busy(shared, |r| {
            if running(r, &id) {
                return Err("Ferme le logiciel avant de le désinstaller".into());
            }
            let store = r.store.as_mut().ok_or("Dossier absent")?;
            let kept = store.uninstall(&id, confirmed)?;
            #[cfg(windows)]
            let registration = windows_integration::unregister(store.root(), &id).err();
            r.message = if kept.is_empty() {
                "Logiciel désinstallé, profils et projets conservés".into()
            } else {
                format!(
                    "Logiciel désactivé ; {} fichier(s) modifiés ou occupés conservés",
                    kept.len()
                )
            };
            #[cfg(windows)]
            if let Some(err) = registration {
                r.message
                    .push_str(&format!(" · Raccourcis/associations : {}", err));
            }
            Ok(status_of(r))
        })
    })
    .await
    .map_err(e)?
}
#[tauri::command]
async fn native_rollback(
    app: AppHandle,
    state: State<'_, AppState>,
    id: String,
    version: String,
    confirmed: bool,
) -> Result<Status, String> {
    let id = allowed_id(&id)?;
    let shared = state.inner.clone();
    tauri::async_runtime::spawn_blocking(move || {
        with_busy(shared, |r| {
            if running(r, &id) {
                return Err("Ferme le logiciel avant de restaurer la version précédente".into());
            }
            let store = r.store.as_mut().ok_or("Dossier absent")?;
            store.rollback(&id, &version, confirmed)?;
            r.message = "Version précédente restaurée, données utilisateur conservées".into();
            #[cfg(windows)]
            {
                let working = app.path().document_dir().map_err(e)?;
                let exe = store.executable(&id)?;
                if let Err(err) = windows_integration::register(store.root(), &id, &exe, &working) {
                    r.message
                        .push_str(&format!(" · Raccourcis/associations : {}", err));
                }
            }
            Ok(status_of(r))
        })
    })
    .await
    .map_err(e)?
}
#[tauri::command]
async fn native_launch(
    app: AppHandle,
    state: State<'_, AppState>,
    id: String,
) -> Result<Status, String> {
    let id = allowed_id(&id)?;
    let shared = state.inner.clone();
    tauri::async_runtime::spawn_blocking(move || {
        let mut r = shared.try_lock().map_err(|_| {
            "Installation en cours de validation, réessaie dans un instant".to_string()
        })?;
        if running(&mut r, &id) {
            return Err("Le logiciel est déjà ouvert".into());
        }
        let exe = r.store.as_ref().ok_or("Dossier absent")?.executable(&id)?;
        let work = app.path().document_dir().map_err(e)?;
        let child = std::process::Command::new(exe)
            .current_dir(work)
            .spawn()
            .map_err(e)?;
        r.children.insert(id, child);
        r.message = "Logiciel lancé".into();
        Ok(status_of(&r))
    })
    .await
    .map_err(e)?
}
#[tauri::command]
fn native_open_web(app:AppHandle,window:tauri::WebviewWindow,state:State<'_,AppState>,id:String)->Result<(),String>{
    if window.label()!="main"{return Err("Ouverture réservée à la fenêtre principale".into());}
    // Select the official URL from the same verified snapshot as the launcher.
    // The renderer supplies only the stable app ID, never a URL/path/command.
    let list:Vec<serde_json::Value>=serde_json::from_value(catalog_snapshot(&state)?["rows"].clone()).map_err(e)?;
    let row = list
        .iter()
        .find(|x| x.get("id").and_then(|v| v.as_str()) == Some(&id))
        .ok_or("Application inconnue")?;
    let url = ["url", "projectUrl", "download"]
        .iter()
        .filter_map(|k| row.get(k).and_then(|v| v.as_str()))
        .find(|s| s.starts_with("https://"))
        .ok_or("Pas de lien officiel")?;
    app.opener().open_url(url, None::<&str>).map_err(e)
}
fn main() {
    #[cfg(windows)]
    if self_update::is_worker(){if let Err(err)=self_update::worker_main(){self_update::notify_failure(&err);std::process::exit(1);}return;}
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .setup(|app| {
            let config = app.path().app_config_dir()?.join("native-prefs.json");
            let mut runtime = Runtime::default();
            runtime.hub_auto_update=hub_pref_read(&config);
            if let Ok(b) = fs::read(&config) {
                if let Ok(p) = serde_json::from_slice::<Preferences>(&b) {
                    if let Ok(k) = key() {
                        match Store::open(&p.store, k) {
                            Ok(store) => {
                                runtime.store = Some(store);
                                runtime.prefs = Some(p);
                            }
                            Err(err) => runtime.message = err,
                        }
                    }
                }
            }
            if runtime.prefs.is_none() && !config.exists() {
                if let Ok(k) = key() {
                    let root = app
                        .path()
                        .app_local_data_dir()?
                        .join("managed-applications");
                    let created = fs::create_dir_all(&root)
                        .map_err(e)
                        .and_then(|_| Store::open(&root, k));
                    match created {
                        Ok(store) => {
                            let prefs = Preferences {
                                store: root,
                                channel: "stable".into(),
                                auto_update: false,
                            };
                            if let Err(err) = config_write(&config, &prefs) {
                                runtime.message = err;
                            } else {
                                runtime.prefs = Some(prefs);
                                runtime.store = Some(store);
                            }
                        }
                        Err(err) => runtime.message = err,
                    }
                }
            }
            if PUBLIC_KEY.is_none() {
                runtime.message =
                    "Clé de publication officielle absente : installation Windows désactivée"
                        .into();
            }
            let catalog_cache=(||->Result<CatalogCache,String>{
                let public_key=key()?;
                let local=app.path().app_local_data_dir().map_err(e)?;
                // Existing technical app profile only. Never migrate, clear or write preferences.
                if !local.exists(){
                    let parent=local.parent().ok_or("Profil local absent")?;
                    #[cfg(windows)] {self_update::validate_profile_parent(parent)?;}
                    #[cfg(not(windows))] {if !parent.is_dir(){return Err("Profil local absent".into());}}
                    fs::create_dir(&local).map_err(e)?;
                }
                #[cfg(windows)] {self_update::validate_profile_parent(&local)?;}
                CatalogCache::open(local.join("catalogue-v1.cache"), public_key, CATALOG.as_bytes())
            })().ok().map(|cache|Arc::new(Mutex::new(cache)));
            app.manage(AppState {
                inner: Arc::new(Mutex::new(runtime)),
                config,
                catalog_cache,
                catalog_request:Arc::new(Mutex::new(())),
            });
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            native_status,
            native_catalog,
            native_catalog_snapshot,
            native_catalog_refresh,
            native_choose_store,
            native_refresh,
            native_settings,
            native_hub_settings,
            native_update_ready,
            native_update_result,
            native_install,
            native_self_update,
            native_uninstall,
            native_rollback,
            native_launch,
            native_open_web
        ])
        .run(tauri::generate_context!())
        .expect("DreamHub startup failed");
}
