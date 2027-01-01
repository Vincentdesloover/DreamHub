//! Verified, per-user distribution. No network trust, shell execution or UI in this crate.
pub mod catalog_auth;
use ed25519_dalek::{Signature, VerifyingKey};
use semver::Version;
use serde::{Deserialize, Serialize};
use sha2::{Digest, Sha256};
use std::{
    collections::{BTreeMap, BTreeSet},
    fs,
    io::{self, Read, Write},
    path::{Path, PathBuf},
};
use tempfile::NamedTempFile;

pub type Result<T> = std::result::Result<T, String>;
const MAX_INDEX: usize = 2 * 1024 * 1024;
const MAX_PACKAGE: u64 = 4 * 1024 * 1024 * 1024;
const MAX_EXPANDED: u64 = 8 * 1024 * 1024 * 1024;
const MAX_CHUNK: u64 = 24 * 1024 * 1024;
const MAX_FILES: usize = 30_000;
pub const APPS: &[&str] = &[
    "dreamhub",
    "bitmap",
    "vector",
    "anitoon",
    "motioneffect",
    "dreamstopmotion",
    "project",
];
const MARKER: &str = "Animyou Distribution Store v1\n";
fn err(e: impl std::fmt::Display) -> String {
    e.to_string()
}
fn require(condition: bool, message: &str) -> Result<()> {
    if condition {
        Ok(())
    } else {
        Err(message.into())
    }
}
fn app_id(s: &str) -> Result<()> {
    require(APPS.contains(&s), "Logiciel hors catalogue")
}
fn channel(s: &str) -> Result<()> {
    require(matches!(s, "stable" | "beta"), "Canal inconnu")
}
fn version(s: &str) -> Result<Version> {
    let v = Version::parse(s).map_err(err)?;
    require(
        v.to_string() == s && v.build.is_empty(),
        "Version non canonique",
    )?;
    Ok(v)
}
fn hash(s: &str) -> Result<()> {
    require(
        s.len() == 64
            && s.bytes()
                .all(|b| b.is_ascii_digit() || matches!(b, b'a'..=b'f')),
        "SHA-256 invalide",
    )
}
fn sha_reader(mut r: impl Read) -> Result<(u64, String)> {
    let mut h = Sha256::new();
    let mut n = 0u64;
    let mut buf = [0; 65536];
    loop {
        let k = r.read(&mut buf).map_err(err)?;
        if k == 0 {
            break;
        }
        n = n.checked_add(k as u64).ok_or("Taille invalide")?;
        h.update(&buf[..k]);
    }
    Ok((n, hex::encode(h.finalize())))
}
pub fn sha_file(p: &Path) -> Result<(u64, String)> {
    let m = fs::symlink_metadata(p).map_err(err)?;
    require(m.is_file() && !is_link(&m), "Fichier régulier attendu")?;
    sha_reader(fs::File::open(p).map_err(err)?)
}
fn is_link(m: &fs::Metadata) -> bool {
    if m.file_type().is_symlink() {
        return true;
    }
    #[cfg(windows)]
    {
        use std::os::windows::fs::MetadataExt;
        if m.file_attributes() & 0x400 != 0 {
            return true;
        }
    }
    false
}
fn clean_segment(s: &str) -> Result<()> {
    require(
        !s.is_empty()
            && s.len() <= 200
            && s != "."
            && s != ".."
            && !s.ends_with(['.', ' '])
            && s.bytes()
                .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'_' | b'-' | b'.' | b' ')),
        "Nom de fichier interdit",
    )?;
    let stem = s.split('.').next().unwrap_or("").to_ascii_uppercase();
    require(
        !matches!(
            stem.as_str(),
            "CON"
                | "PRN"
                | "AUX"
                | "NUL"
                | "COM1"
                | "COM2"
                | "COM3"
                | "COM4"
                | "COM5"
                | "COM6"
                | "COM7"
                | "COM8"
                | "COM9"
                | "LPT1"
                | "LPT2"
                | "LPT3"
                | "LPT4"
                | "LPT5"
                | "LPT6"
                | "LPT7"
                | "LPT8"
                | "LPT9"
        ),
        "Nom Windows réservé",
    )
}
fn clean_relative(p: &str) -> Result<PathBuf> {
    require(
        p.len() <= 1024 && !p.starts_with('/') && !p.ends_with('/') && !p.contains('\\'),
        "Chemin relatif attendu",
    )?;
    let parts: Vec<_> = p.split('/').collect();
    require(parts.len() <= 24, "Chemin trop profond")?;
    let mut target = PathBuf::new();
    for part in parts {
        clean_segment(part)?;
        target.push(part);
    }
    Ok(target)
}
fn exists_regular(p: &Path) -> Result<bool> {
    match fs::symlink_metadata(p) {
        Ok(m) => {
            require(!is_link(&m) && m.is_file(), "Lien ou fichier non régulier")?;
            Ok(true)
        }
        Err(e) if e.kind() == io::ErrorKind::NotFound => Ok(false),
        Err(e) => Err(err(e)),
    }
}
fn safe_dir(p: &Path) -> Result<()> {
    let m = fs::symlink_metadata(p).map_err(err)?;
    require(
        m.is_dir() && !is_link(&m),
        "Dossier ou point de jonction non autorisé",
    )
}
fn ensure_dir(p: &Path) -> Result<()> {
    match fs::symlink_metadata(p) {
        Ok(_) => safe_dir(p),
        Err(e) if e.kind() == io::ErrorKind::NotFound => {
            fs::create_dir(p).map_err(err)?;
            safe_dir(p)
        }
        Err(e) => Err(err(e)),
    }
}
fn safe_path_chain(root: &Path, rel: &Path) -> Result<PathBuf> {
    let mut p = root.to_owned();
    safe_dir(&p)?;
    for c in rel.components() {
        match c {
            std::path::Component::Normal(s) => {
                p.push(s);
                match fs::symlink_metadata(&p) {
                    Ok(m) => require(!is_link(&m), "Lien interdit")?,
                    Err(e) if e.kind() == io::ErrorKind::NotFound => {}
                    Err(e) => return Err(err(e)),
                }
            }
            _ => return Err("Chemin non relatif".into()),
        }
    }
    Ok(p)
}
fn atomic_write(p: &Path, bytes: &[u8]) -> Result<()> {
    let parent = p.parent().ok_or("Dossier invalide")?;
    safe_dir(parent)?;
    if p.exists() {
        require(exists_regular(p)?, "Destination invalide")?;
    }
    let mut tmp = NamedTempFile::new_in(parent).map_err(err)?;
    tmp.write_all(bytes).map_err(err)?;
    tmp.as_file().sync_all().map_err(err)?;
    tmp.persist(p).map_err(err)?;
    Ok(())
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Chunk {
    pub sha256: String,
    pub bytes: u64,
}
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Package {
    pub app: String,
    pub version: String,
    pub display_version: String,
    pub channel: String,
    pub platform: String,
    pub executable: String,
    pub bytes: u64,
    pub expanded_bytes: u64,
    pub sha256: String,
    pub chunks: Vec<Chunk>,
    pub files: BTreeMap<String, FileRecord>,
}
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct FileRecord {
    pub bytes: u64,
    pub sha256: String,
}
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Index {
    pub schema: u32,
    pub sequence: u64,
    pub issued_at: u64,
    pub expires_at: u64,
    pub packages: Vec<Package>,
}
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct Receipt {
    raw: Vec<u8>,
    signature: Vec<u8>,
}
#[derive(Debug, Clone)]
pub struct VerifiedIndex {
    index: Index,
    receipt: Receipt,
    key: [u8; 32],
}
impl VerifiedIndex {
    pub fn sequence(&self) -> u64 {
        self.index.sequence
    }
    pub fn packages(&self) -> &[Package] {
        &self.index.packages
    }
}
/// Supplemental signed installed-PE identities. Kept outside Index schema 1 so
/// older authenticated DreamHub clients continue to read the same index.
#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct HubIntegrityEntry {
    pub version: String,
    pub channel: String,
    pub package_sha256: String,
    pub setup_sha256: String,
    pub installed_exe_sha256: String,
}
#[derive(Debug, Clone, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
struct HubIntegrityManifest {
    schema: u32,
    sequence: u64,
    entries: Vec<HubIntegrityEntry>,
}
#[derive(Debug, Clone)]
pub struct VerifiedHubIntegrity {
    manifest: HubIntegrityManifest,
    raw: Vec<u8>,
    signature: Vec<u8>,
}
impl VerifiedIndex {
    /// Original authenticated bytes, never reserialized or re-signed by clients.
    pub fn signed_bytes(&self) -> (&[u8], &[u8]) {
        (&self.receipt.raw, &self.receipt.signature)
    }
}
impl VerifiedHubIntegrity {
    pub fn signed_bytes(&self) -> (&[u8], &[u8]) { (&self.raw, &self.signature) }
    pub fn entry(&self, p: &Package) -> Result<&HubIntegrityEntry> {
        require(is_hub_installer(p), "Installateur DreamHub requis")?;
        self.manifest.entries.iter().find(|r| r.version==p.version && r.channel==p.channel && r.package_sha256==p.sha256 && r.setup_sha256==p.files[HUB_INSTALLER].sha256).ok_or_else(|| "Empreinte de l’exécutable installé non authentifiée".into())
    }
}
pub fn verify_hub_integrity(raw:&[u8], signature:&[u8], key:&[u8;32], index:&VerifiedIndex)->Result<VerifiedHubIntegrity>{
    require(index.key==*key && !raw.is_empty() && raw.len()<=MAX_INDEX && signature.len()==64,"Preuve DreamHub invalide")?;
    let vk=VerifyingKey::from_bytes(key).map_err(err)?;
    let sig=Signature::from_slice(signature).map_err(err)?;
    vk.verify_strict(raw,&sig).map_err(err)?;
    let m:HubIntegrityManifest=serde_json::from_slice(raw).map_err(err)?;
    require(m.schema==1 && m.sequence==index.sequence(),"Séquence de preuve DreamHub incohérente")?;
    let expected:Vec<_>=index.packages().iter().filter(|p|is_hub_installer(p) && version(&p.version).is_ok_and(|v|v>=Version::new(0,90,1))).collect();
    require(!expected.is_empty() && expected.len()==m.entries.len(),"Inventaire DreamHub incomplet")?;
    let mut seen=BTreeSet::new();
    for r in &m.entries {
        version(&r.version)?;channel(&r.channel)?;hash(&r.package_sha256)?;hash(&r.setup_sha256)?;hash(&r.installed_exe_sha256)?;
        require(seen.insert((r.version.clone(),r.channel.clone())),"Preuve DreamHub dupliquée")?;
        require(expected.iter().any(|p|p.version==r.version&&p.channel==r.channel&&p.sha256==r.package_sha256&&p.files[HUB_INSTALLER].sha256==r.setup_sha256),"Preuve DreamHub étrangère au catalogue signé")?;
    }
    Ok(VerifiedHubIntegrity{manifest:m,raw:raw.to_vec(),signature:signature.to_vec()})
}
/// A transition requires both the target installer and the exact currently
/// running release as a signed prevalidated recovery source. The sequence is
/// never lowered, even when restoring the current/previous binary.
pub struct HubTransition<'a> {
    pub target: &'a Package,
    pub recovery: &'a Package,
    pub target_integrity: &'a HubIntegrityEntry,
    pub recovery_integrity: &'a HubIntegrityEntry,
}
pub fn hub_transition<'a>(index:&'a VerifiedIndex, integrity:&'a VerifiedHubIntegrity, channel_name:&str,current:&str,wanted:&str,restore:bool,at:u64)->Result<HubTransition<'a>>{
    require(integrity.manifest.sequence==index.sequence(),"Séquence DreamHub incohérente")?;
    let target=index.hub_installer(channel_name,current,wanted,restore,at)?;
    let recovery=index.packages().iter().find(|p|is_hub_installer(p)&&p.channel==channel_name&&p.version==current).ok_or("Installateur de secours officiel absent")?;
    let target_integrity=integrity.entry(target)?;
    let recovery_integrity=integrity.entry(recovery)?;
    Ok(HubTransition{target,recovery,target_integrity,recovery_integrity})
}
/// DreamHub uses the standard signed index, but its own update is an installer,
/// never a second managed copy of the running application.
pub const HUB_INSTALLER: &str = "DreamHubSetup.exe";
pub fn is_hub_installer(p: &Package) -> bool {
    p.app == "dreamhub"
        && p.executable == HUB_INSTALLER
        && p.files.len() == 1
        && p.files.contains_key(HUB_INSTALLER)
}
impl VerifiedIndex {
    pub fn fresh_at(&self, now: u64) -> bool {
        self.index.issued_at <= now.saturating_add(300) && self.index.expires_at > now
    }
    /// The caller must pass the exact version the user confirmed. A newer
    /// catalog cannot silently replace that selection. Restores are explicit.
    pub fn hub_installer(
        &self,
        channel_name: &str,
        current: &str,
        expected: &str,
        restore: bool,
        at: u64,
    ) -> Result<&Package> {
        require(self.fresh_at(at), "Catalogue expiré")?;
        channel(channel_name)?;
        let current = version(current)?;
        let wanted = version(expected)?;
        require(
            if restore {
                wanted < current
            } else {
                wanted > current
            },
            "Mise à jour ou restauration de version invalide",
        )?;
        let p = self
            .packages()
            .iter()
            .find(|p| is_hub_installer(p) && p.channel == channel_name && p.version == expected)
            .ok_or("Installateur DreamHub signé indisponible")?;
        Ok(p)
    }
}
fn validate_package(p: &Package) -> Result<()> {
    app_id(&p.app)?;
    channel(&p.channel)?;
    let v = version(&p.version)?;
    require(
        p.channel != "stable" || v.pre.is_empty(),
        "Préversion hors canal Beta",
    )?;
    require(
        p.platform == "windows-x86_64",
        "Plateforme non prise en charge",
    )?;
    require(
        !p.display_version.is_empty()
            && p.display_version.len() <= 40
            && p.display_version
                .bytes()
                .all(|b| b.is_ascii_alphanumeric() || matches!(b, b'.' | b'-' | b' ')),
        "Version affichée invalide",
    )?;
    clean_relative(&p.executable)?;
    require(
        p.executable.to_ascii_lowercase().ends_with(".exe") && p.files.contains_key(&p.executable),
        "Exécutable non déclaré",
    )?;
    hash(&p.sha256)?;
    require(
        p.bytes > 0
            && p.bytes <= MAX_PACKAGE
            && p.expanded_bytes > 0
            && p.expanded_bytes <= MAX_EXPANDED,
        "Taille archive interdite",
    )?;
    require(
        !p.chunks.is_empty() && p.chunks.len() <= 512,
        "Liste de segments invalide",
    )?;
    let mut n = 0u64;
    for c in &p.chunks {
        hash(&c.sha256)?;
        require(
            c.bytes > 0 && c.bytes <= MAX_CHUNK,
            "Taille segment invalide",
        )?;
        n = n.checked_add(c.bytes).ok_or("Taille excessive")?;
    }
    require(n == p.bytes, "Taille archive incohérente")?;
    require(
        !p.files.is_empty() && p.files.len() <= MAX_FILES,
        "Inventaire des fichiers invalide",
    )?;
    let mut names = BTreeSet::new();
    let mut total = 0u64;
    for (path, f) in &p.files {
        clean_relative(path)?;
        hash(&f.sha256)?;
        require(names.insert(path.to_ascii_lowercase()), "Conflit de casse")?;
        total = total.checked_add(f.bytes).ok_or("Taille excessive")?;
    }
    require(total == p.expanded_bytes, "Taille extraite incohérente")?;
    for n in &names {
        let parts: Vec<_> = n.split('/').collect();
        for i in 1..parts.len() {
            require(
                !names.contains(&parts[..i].join("/")),
                "Conflit dossier/fichier",
            )?;
        }
    }
    Ok(())
}
pub fn verify_index(
    raw: &[u8],
    signature: &[u8],
    key: &[u8; 32],
    now: u64,
    min_sequence: u64,
) -> Result<VerifiedIndex> {
    let x = parse_signed(raw, signature, key)?;
    require(x.sequence >= min_sequence, "Catalogue obsolète ou inconnu")?;
    require(
        x.issued_at <= now.saturating_add(300)
            && x.expires_at > now
            && x.expires_at > x.issued_at
            && x.expires_at - x.issued_at <= 31 * 86400,
        "Catalogue expiré ou date invalide",
    )?;
    Ok(VerifiedIndex {
        index: x,
        receipt: Receipt {
            raw: raw.to_vec(),
            signature: signature.to_vec(),
        },
        key: *key,
    })
}

fn parse_signed(raw: &[u8], signature: &[u8], key: &[u8; 32]) -> Result<Index> {
    require(
        !raw.is_empty() && raw.len() <= MAX_INDEX,
        "Manifest trop volumineux",
    )?;
    let sig = Signature::from_slice(signature).map_err(err)?;
    let vk = VerifyingKey::from_bytes(key).map_err(err)?;
    vk.verify_strict(raw, &sig)
        .map_err(|_| "Signature du catalogue invalide".to_string())?;
    let x: Index = serde_json::from_slice(raw).map_err(err)?;
    require(x.schema == 1 && x.sequence > 0, "Catalogue inconnu")?;
    require(x.packages.len() <= 100, "Catalogue trop grand")?;
    let mut seen = BTreeSet::new();
    for p in &x.packages {
        validate_package(p)?;
        require(
            seen.insert((p.app.clone(), p.channel.clone(), p.version.clone())),
            "Version dupliquée",
        )?;
    }
    Ok(x)
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
#[serde(deny_unknown_fields)]
pub struct Installed {
    pub app: String,
    pub version: String,
    pub display_version: String,
    pub channel: String,
    pub executable: String,
    pub package_sha256: String,
    pub files: BTreeMap<String, FileRecord>,
}
impl From<&Package> for Installed {
    fn from(p: &Package) -> Self {
        Self {
            app: p.app.clone(),
            version: p.version.clone(),
            display_version: p.display_version.clone(),
            channel: p.channel.clone(),
            executable: p.executable.clone(),
            package_sha256: p.sha256.clone(),
            files: p.files.clone(),
        }
    }
}
#[derive(Debug, Clone, Serialize, Deserialize, Default)]
#[serde(deny_unknown_fields)]
struct State {
    sequence: u64,
    active: BTreeMap<String, Installed>,
    history: BTreeMap<String, Vec<Installed>>,
}
pub struct Store {
    root: PathBuf,
    state: State,
    key: [u8; 32],
    _lock: fs::File,
}
impl Store {
    /// A chosen empty dedicated directory, or one created and marked by DreamHub.
    pub fn open(root: &Path, key: [u8; 32]) -> Result<Self> {
        VerifyingKey::from_bytes(&key).map_err(err)?;
        require(root.is_absolute(), "Choisir un dossier absolu")?;
        safe_dir(root)?;
        let marker = root.join(".animyou-store");
        if !marker.exists() {
            require(
                fs::read_dir(root).map_err(err)?.next().is_none(),
                "Choisir un dossier vide dédié aux logiciels ; aucun projet ne doit y être placé",
            )?;
            let mut f = fs::OpenOptions::new()
                .create_new(true)
                .write(true)
                .open(&marker)
                .map_err(err)?;
            f.write_all(MARKER.as_bytes()).map_err(err)?;
            f.sync_all().map_err(err)?;
        }
        require(
            exists_regular(&marker)? && fs::read_to_string(&marker).map_err(err)? == MARKER,
            "Dossier DreamHub invalide",
        )?;
        let lock_path = root.join(".lock");
        // symlink_metadata must run even for dangling links; exists() follows links.
        let _ = exists_regular(&lock_path)?;
        let lock = fs::OpenOptions::new()
            .create(true)
            .read(true)
            .write(true)
            .truncate(false)
            .open(&lock_path)
            .map_err(err)?;
        lock.try_lock()
            .map_err(|_| "Un autre DreamHub utilise ce dossier".to_string())?;
        for n in ["versions", "downloads", "receipts"] {
            ensure_dir(&root.join(n))?;
        }
        let state_path = root.join("state.json");
        let state: State = if exists_regular(&state_path)? {
            let m = fs::metadata(&state_path).map_err(err)?;
            require(m.len() < 16 * 1024 * 1024, "État local trop volumineux")?;
            serde_json::from_slice(&fs::read(&state_path).map_err(err)?).map_err(err)?
        } else {
            State::default()
        };
        for (a, v) in &state.active {
            require(a == &v.app, "État incohérent")?;
            validate_installed(v)?;
        }
        for (a, ls) in &state.history {
            app_id(a)?;
            for v in ls {
                require(a == &v.app, "Historique incohérent")?;
                validate_installed(v)?;
            }
        }
        Ok(Self {
            root: root.to_owned(),
            state,
            key,
            _lock: lock,
        })
    }
    pub fn sequence(&self) -> u64 {
        self.state.sequence
    }
    pub fn accept_index(&mut self, x: &VerifiedIndex) -> Result<()> {
        require(
            x.key == self.key && x.sequence() >= self.state.sequence,
            "Catalogue ancien ou clé étrangère",
        )?;
        let mut next = self.state.clone();
        next.sequence = x.sequence();
        self.commit(next)
    }
    pub fn active(&self) -> &BTreeMap<String, Installed> {
        &self.state.active
    }
    pub fn history(&self, app: &str) -> Result<&[Installed]> {
        app_id(app)?;
        Ok(self
            .state
            .history
            .get(app)
            .map(Vec::as_slice)
            .unwrap_or(&[]))
    }
    pub fn root(&self) -> &Path {
        &self.root
    }
    fn commit(&mut self, state: State) -> Result<()> {
        atomic_write(
            &self.root.join("state.json"),
            &serde_json::to_vec(&state).map_err(err)?,
        )?;
        self.state = state;
        Ok(())
    }
    fn verify_receipt(&self, v: &Installed) -> Result<()> {
        let p = self
            .root
            .join("receipts")
            .join(format!("{}.json", v.package_sha256));
        require(
            exists_regular(&p)? && fs::metadata(&p).map_err(err)?.len() < 12 * 1024 * 1024,
            "Preuve d’installation absente ou invalide",
        )?;
        let r: Receipt = serde_json::from_slice(&fs::read(p).map_err(err)?).map_err(err)?;
        let manifest = parse_signed(&r.raw, &r.signature, &self.key)?;
        require(
            manifest.packages.iter().any(|p| Installed::from(p) == *v),
            "Installation non authentifiée",
        )
    }
    fn save_receipt(&self, index: &VerifiedIndex, v: &Installed) -> Result<()> {
        atomic_write(
            &self
                .root
                .join("receipts")
                .join(format!("{}.json", v.package_sha256)),
            &serde_json::to_vec(&index.receipt).map_err(err)?,
        )
    }
    fn version_dir(&self, p: &Installed) -> Result<PathBuf> {
        validate_installed(p)?;
        safe_path_chain(
            &self.root,
            Path::new("versions")
                .join(&p.app)
                .join(format!("{}-{}", p.version, &p.package_sha256[..16]))
                .as_path(),
        )
    }
    pub fn download_dir(&self) -> Result<PathBuf> {
        let p = self.root.join("downloads");
        safe_dir(&p)?;
        Ok(p)
    }
    pub fn executable(&self, app: &str) -> Result<PathBuf> {
        app_id(app)?;
        let v = self.state.active.get(app).ok_or("Logiciel non installé")?;
        self.verify_receipt(v)?;
        let root = self.version_dir(v)?;
        safe_dir(&root)?;
        verify_installed_files(&root, v)?;
        Ok(safe_path_chain(&root, &clean_relative(&v.executable)?)?)
    }
    /// Install only a package present in the authenticated index, staged in the same root.
    /// A failed verification or archive extraction cannot change the active pointer.
    pub fn install(
        &mut self,
        index: &VerifiedIndex,
        package: &Package,
        archive: &Path,
    ) -> Result<Installed> {
        require(
            index.key == self.key
                && index.sequence() >= self.state.sequence
                && index.packages().contains(package),
            "Package absent du catalogue vérifié",
        )?;
        validate_package(package)?;
        let v = Installed::from(package);
        if let Some(current) = self.state.active.get(&v.app) {
            require(
                version(&v.version)? >= version(&current.version)?,
                "Rétrogradation automatique interdite",
            )?;
            if current.version == v.version {
                require(
                    current.package_sha256 == v.package_sha256,
                    "Même version avec package différent",
                )?;
            }
        }
        let (size, digest) = sha_file(archive)?;
        require(
            size == package.bytes && digest == package.sha256,
            "Archive corrompue",
        )?;
        let app_dir = self.root.join("versions").join(&v.app);
        ensure_dir(&app_dir)?;
        let dest = self.version_dir(&v)?;
        if dest.exists() {
            safe_dir(&dest)?;
            verify_installed_files(&dest, &v)?;
        } else {
            let stage = tempfile::Builder::new()
                .prefix(".stage-")
                .tempdir_in(&app_dir)
                .map_err(err)?;
            extract_verified(archive, stage.path(), package)?;
            verify_installed_files(stage.path(), &v)?;
            require(!dest.exists(), "Installation concurrente")?;
            fs::rename(stage.path(), &dest).map_err(err)?;
        }
        self.save_receipt(index, &v)?;
        let mut next = self.state.clone();
        next.sequence = next.sequence.max(index.sequence());
        if let Some(old) = next.active.insert(v.app.clone(), v.clone()) {
            if old != v {
                let h = next.history.entry(v.app.clone()).or_default();
                if !h.contains(&old) {
                    h.push(old);
                }
            }
        }
        self.commit(next)?;
        Ok(v)
    }
    pub fn rollback(&mut self, app: &str, old_version: &str, confirmed: bool) -> Result<Installed> {
        require(confirmed, "Confirmation nécessaire")?;
        app_id(app)?;
        version(old_version)?;
        let old = self
            .state
            .history
            .get(app)
            .and_then(|h| h.iter().find(|p| p.version == old_version))
            .cloned()
            .ok_or("Version de secours absente")?;
        self.verify_receipt(&old)?;
        let root = self.version_dir(&old)?;
        verify_installed_files(&root, &old)?;
        let mut next = self.state.clone();
        let h = next.history.entry(app.into()).or_default();
        h.retain(|x| x != &old);
        if let Some(current) = next.active.insert(app.into(), old.clone()) {
            if current != old && !h.contains(&current) {
                h.push(current);
            }
        }
        self.commit(next)?;
        Ok(old)
    }
    /// Remove the active registration and only files whose bytes match the signed package inventory.
    /// Unrelated/modified user files and all separate profile/project folders are retained.
    pub fn uninstall(&mut self, app: &str, confirmed: bool) -> Result<Vec<String>> {
        require(confirmed, "Confirmation nécessaire")?;
        app_id(app)?;
        let active = self
            .state
            .active
            .get(app)
            .cloned()
            .ok_or("Logiciel non installé")?;
        let mut next = self.state.clone();
        next.active.remove(app);
        let mut versions = next.history.remove(app).unwrap_or_default();
        versions.push(active);
        for v in &versions {
            self.verify_receipt(v)?;
        }
        self.commit(next)?;
        let mut kept = Vec::new();
        for v in versions {
            let root = self.version_dir(&v)?;
            if !root.exists() {
                continue;
            }
            safe_dir(&root)?;
            for (n, record) in &v.files {
                let p = safe_path_chain(&root, &clean_relative(n)?)?;
                match checked_record(&p, record) {
                    Ok(()) => {
                        if let Err(e) = fs::remove_file(&p) {
                            kept.push(format!("{}: {}", n, e));
                        }
                    }
                    _ => kept.push(n.clone()),
                }
            } // Never recurse-delete: remove only empty package directories.
            let mut dirs = BTreeSet::new();
            for n in v.files.keys() {
                let rel = clean_relative(n)?;
                let mut par = rel.parent();
                while let Some(p) = par {
                    if p.as_os_str().is_empty() {
                        break;
                    }
                    dirs.insert(p.to_owned());
                    par = p.parent();
                }
            }
            let mut dirs: Vec<_> = dirs.into_iter().collect();
            dirs.sort_by_key(|d| std::cmp::Reverse(d.components().count()));
            for d in dirs {
                if let Ok(p) = safe_path_chain(&root, &d) {
                    let _ = fs::remove_dir(p);
                }
            }
            let _ = fs::remove_dir(&root);
        }
        Ok(kept)
    }
}
fn validate_installed(v: &Installed) -> Result<()> {
    app_id(&v.app)?;
    version(&v.version)?;
    channel(&v.channel)?;
    hash(&v.package_sha256)?;
    clean_relative(&v.executable)?;
    require(
        v.executable.ends_with(".exe")
            && v.files.contains_key(&v.executable)
            && v.files.len() <= MAX_FILES,
        "État exécutable invalide",
    )?;
    for (n, f) in &v.files {
        clean_relative(n)?;
        hash(&f.sha256)?;
    }
    Ok(())
}
fn checked_record(p: &Path, f: &FileRecord) -> Result<()> {
    let meta = fs::symlink_metadata(p).map_err(err)?;
    require(
        meta.is_file() && !is_link(&meta) && meta.len() == f.bytes,
        "Taille ou type de fichier installé incorrect",
    )?;
    let (n, d) = sha_file(p)?;
    require(
        n == f.bytes && d == f.sha256,
        "Fichier installé modifié ou corrompu",
    )
}
fn verify_installed_files(root: &Path, v: &Installed) -> Result<()> {
    safe_dir(root)?;
    for (n, f) in &v.files {
        let p = safe_path_chain(root, &clean_relative(n)?)?;
        checked_record(&p, f)?;
    }
    let mut stack = vec![(root.to_owned(), String::new())];
    let mut visited = 0;
    while let Some((dir, prefix)) = stack.pop() {
        safe_dir(&dir)?;
        for ent in fs::read_dir(dir).map_err(err)? {
            let ent = ent.map_err(err)?;
            visited += 1;
            require(visited <= MAX_FILES * 3, "Installation trop complexe")?;
            let name = ent.file_name().into_string().map_err(|_| "Nom illisible")?;
            clean_segment(&name)?;
            let rel = if prefix.is_empty() {
                name
            } else {
                format!("{}/{}", prefix, name)
            };
            let m = fs::symlink_metadata(ent.path()).map_err(err)?;
            require(!is_link(&m), "Lien dans l’installation")?;
            if m.is_dir() {
                require(
                    v.files.keys().any(|x| x.starts_with(&(rel.clone() + "/"))),
                    "Dossier inattendu dans l’installation",
                )?;
                stack.push((ent.path(), rel));
            } else {
                require(
                    m.is_file() && v.files.contains_key(&rel),
                    "Fichier inattendu dans l’installation",
                )?;
            }
        }
    }
    Ok(())
}
fn extract_verified(archive: &Path, stage: &Path, p: &Package) -> Result<()> {
    let mut zip = zip::ZipArchive::new(fs::File::open(archive).map_err(err)?).map_err(err)?;
    require(zip.len() <= MAX_FILES * 2, "Archive trop complexe")?;
    let mut found = BTreeSet::new();
    for i in 0..zip.len() {
        let mut f = zip.by_index(i).map_err(err)?;
        let raw = f.name().map_err(err)?.into_owned();
        require(!raw.contains('\\'), "Chemin Windows non canonique")?;
        let dir = f.is_dir();
        let path_str = if dir { raw.trim_end_matches('/') } else { &raw };
        let rel = clean_relative(path_str)?;
        if let Some(mode) = f.unix_mode() {
            require(
                matches!(mode & 0o170000, 0 | 0o100000 | 0o040000),
                "Lien symbolique ou fichier spécial interdit",
            )?;
        }
        if dir {
            require(
                p.files
                    .keys()
                    .any(|k| k.starts_with(&(path_str.to_owned() + "/"))),
                "Dossier non déclaré",
            )?;
            continue;
        }
        let record = p
            .files
            .get(path_str)
            .ok_or("Fichier hors inventaire signé")?;
        require(found.insert(path_str.to_owned()), "Entrée ZIP dupliquée")?;
        require(f.size() == record.bytes, "Taille fichier corrompue")?;
        let dest = stage.join(&rel);
        if let Some(parent) = rel.parent() {
            let mut d = stage.to_owned();
            for c in parent.components() {
                d.push(c);
                ensure_dir(&d)?;
            }
        }
        let mut out = fs::OpenOptions::new()
            .write(true)
            .create_new(true)
            .open(&dest)
            .map_err(err)?;
        let mut hasher = Sha256::new();
        let mut remaining = record.bytes;
        let mut buf = [0u8; 65536];
        while remaining > 0 {
            let cap = remaining.min(buf.len() as u64) as usize;
            let n = f.read(&mut buf[..cap]).map_err(err)?;
            require(n > 0, "Fichier tronqué")?;
            out.write_all(&buf[..n]).map_err(err)?;
            hasher.update(&buf[..n]);
            remaining -= n as u64;
        }
        require(
            f.read(&mut buf[..1]).map_err(err)? == 0,
            "Fichier trop long",
        )?;
        require(
            hex::encode(hasher.finalize()) == record.sha256,
            "Empreinte fichier incorrecte",
        )?;
        out.sync_all().map_err(err)?;
    }
    require(
        found.len() == p.files.len(),
        "Fichiers manquants de l’archive",
    )
}
/// Resume a segmented download. Only locally verified chunks are reused. The caller supplies an
/// HTTPS fetch implementation that must use the official fixed host and disallow redirects.
pub fn assemble_package<F, P>(
    p: &Package,
    cache: &Path,
    mut fetch: F,
    mut progress: P,
) -> Result<PathBuf>
where
    F: FnMut(&Chunk, &mut dyn Write) -> Result<()>,
    P: FnMut(u64, u64),
{
    validate_package(p)?;
    safe_dir(cache)?;
    let output = cache.join(format!("{}.zip", p.sha256));
    if output.exists() && sha_file(&output).ok() == Some((p.bytes, p.sha256.clone())) {
        progress(p.bytes, p.bytes);
        return Ok(output);
    }
    let mut done = 0u64;
    for c in &p.chunks {
        let path = cache.join(format!("{}.part", c.sha256));
        if sha_file(&path).ok() != Some((c.bytes, c.sha256.clone())) {
            if path.exists() {
                require(exists_regular(&path)?, "Segment local invalide")?;
            }
            let mut tmp = NamedTempFile::new_in(cache).map_err(err)?;
            {
                let mut limited = LimitedWriter {
                    inner: &mut tmp,
                    left: c.bytes,
                };
                fetch(c, &mut limited)?;
                require(limited.left == 0, "Segment incomplet")?;
            }
            tmp.as_file().sync_all().map_err(err)?;
            require(
                sha_file(tmp.path())? == (c.bytes, c.sha256.clone()),
                "Empreinte segment incorrecte",
            )?;
            tmp.persist(&path).map_err(err)?;
        }
        done += c.bytes;
        progress(done, p.bytes);
    }
    let mut tmp = NamedTempFile::new_in(cache).map_err(err)?;
    for c in &p.chunks {
        let path = cache.join(format!("{}.part", c.sha256));
        require(
            sha_file(&path)? == (c.bytes, c.sha256.clone()),
            "Segment modifié avant assemblage",
        )?;
        io::copy(&mut fs::File::open(path).map_err(err)?, &mut tmp).map_err(err)?;
    }
    tmp.as_file().sync_all().map_err(err)?;
    require(
        sha_file(tmp.path())? == (p.bytes, p.sha256.clone()),
        "Archive assemblée corrompue",
    )?;
    tmp.persist(&output).map_err(err)?;
    Ok(output)
}
struct LimitedWriter<'a> {
    inner: &'a mut dyn Write,
    left: u64,
}
impl Write for LimitedWriter<'_> {
    fn write(&mut self, b: &[u8]) -> io::Result<usize> {
        if b.len() as u64 > self.left {
            return Err(io::Error::other("Segment trop long"));
        }
        let n = self.inner.write(b)?;
        self.left -= n as u64;
        Ok(n)
    }
    fn flush(&mut self) -> io::Result<()> {
        self.inner.flush()
    }
}
