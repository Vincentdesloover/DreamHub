//! Per-user shell registration. Never alter UserChoice, system registry, or other publishers.
use std::{
    fs,
    os::windows::ffi::OsStrExt,
    path::{Path, PathBuf},
};
use windows::{
    Win32::{
        System::Com::{
            CLSCTX_INPROC_SERVER, COINIT_APARTMENTTHREADED, CoCreateInstance, CoInitializeEx,
            CoTaskMemFree, CoUninitialize, IPersistFile,
        },
        UI::Shell::{
            FOLDERID_Programs, IShellLinkW, KF_FLAG_DEFAULT, SHCNE_ASSOCCHANGED, SHCNF_IDLIST, SLGP_RAWPATH,
            SHChangeNotify, SHGetKnownFolderPath, ShellLink,
        },
    },
    core::{Interface, PCWSTR},
};
use winreg::{RegKey, enums::HKEY_CURRENT_USER};
fn e(x: impl std::fmt::Display) -> String {
    x.to_string()
}
fn wide(p: impl AsRef<std::ffi::OsStr>) -> Vec<u16> {
    p.as_ref().encode_wide().chain([0]).collect()
}
fn title(id: &str) -> Result<&str, String> {
    match id {
        "dreamhub" => Ok("DreamHub"),
        "bitmap" => Ok("Bitmap"),
        "vector" => Ok("Vector"),
        "anitoon" => Ok("AniToon"),
        "motioneffect" => Ok("MotionEffect"),
        "dreamstopmotion" => Ok("DreamStopMotion"),
        "project" => Ok("Project"),
        _ => Err("Application inconnue".into()),
    }
}
fn extensions(id: &str) -> &[&str] {
    match id {
        "bitmap" => &[".bitmap", ".photolab"],
        "vector" => &[".vector", ".vectorlab"],
        "anitoon" => &[".toon", ".dreamtoon"],
        "motioneffect" => &[".moe"],
        "project" => &[".project"],
        _ => &[],
    }
}
fn tag(id: &str) -> String {
    format!("Animyou DreamHub managed: {id}")
}
struct Com;
impl Com {
    fn init() -> Result<Self, String> {
        unsafe {
            CoInitializeEx(None, COINIT_APARTMENTTHREADED)
                .ok()
                .map_err(e)?;
        }
        Ok(Self)
    }
}
impl Drop for Com {
    fn drop(&mut self) {
        unsafe {
            CoUninitialize();
        }
    }
}
fn start_menu() -> Result<PathBuf, String> {
    unsafe {
        let p = SHGetKnownFolderPath(&FOLDERID_Programs, KF_FLAG_DEFAULT, None).map_err(e)?;
        let value = p.to_string().map_err(e);
        CoTaskMemFree(Some(p.0.cast()));
        Ok(PathBuf::from(value?).join("Animyou (DreamHub)"))
    }
}
fn link_path(id: &str) -> Result<PathBuf, String> {
    Ok(start_menu()?.join(format!("{}.lnk", title(id)?)))
}
/// Compare Windows local drive path components, not a string prefix. Windows ShellLink can
/// return a long/short or verbatim drive path rather than the spelling passed to SetPath.
/// Refuse UNC, relative, traversal, ADS, or ambiguous dot/space components.
fn drive_parts(path: &Path) -> Option<(u8, Vec<String>)> {
    use std::path::{Component, Prefix};
    let mut parts = path.components();
    let drive = match parts.next()? {
        Component::Prefix(prefix) => match prefix.kind() {
            Prefix::Disk(letter) | Prefix::VerbatimDisk(letter) => letter.to_ascii_uppercase(),
            _ => return None,
        },
        _ => return None,
    };
    if parts.next()? != Component::RootDir { return None; }
    let mut tail = Vec::new();
    for component in parts {
        let Component::Normal(value) = component else { return None };
        let value = value.to_str()?;
        if value.is_empty() || value.ends_with(' ') || value.ends_with('.') || value.contains(':') {
            return None;
        }
        tail.push(value.to_string());
    }
    Some((drive, tail))
}
fn under_alias(path: &Path, root: &Path, id: &str) -> bool {
    let Some((drive, path)) = drive_parts(path) else { return false };
    let Some((root_drive, root)) = drive_parts(root) else { return false };
    if drive != root_drive || path.len() < root.len().saturating_add(4) ||
        !root.iter().zip(&path).all(|(a, b)| a.eq_ignore_ascii_case(b)) {
        return false;
    }
    let relative = &path[root.len()..];
    relative[0].eq_ignore_ascii_case("versions")
        && relative[1].eq_ignore_ascii_case(id)
        && relative.last().is_some_and(|name| name.to_ascii_lowercase().ends_with(".exe"))
}
/// Derive aliases ONLY for the already chosen store root, never resolve an untrusted
/// shortcut target. This keeps checks valid after the installed target has been removed.
fn root_aliases(root: &Path) -> Vec<PathBuf> {
    use windows::Win32::Storage::FileSystem::{GetLongPathNameW, GetShortPathNameW};
    let mut aliases = vec![root.to_path_buf()];
    if drive_parts(root).is_none() { return aliases; }
    if let Ok(path) = fs::canonicalize(root) {
        aliases.push(path);
    }
    for path in aliases.clone() {
        let input = wide(path.as_os_str());
        for long in [true, false] {
            let mut out = vec![0u16; 32768];
            let n = unsafe {
                if long {
                    GetLongPathNameW(PCWSTR(input.as_ptr()), Some(&mut out))
                } else {
                    GetShortPathNameW(PCWSTR(input.as_ptr()), Some(&mut out))
                }
            } as usize;
            if n > 0 && n < out.len() {
                if let Ok(spelling) = String::from_utf16(&out[..n]) {
                    aliases.push(PathBuf::from(spelling));
                }
            }
        }
    }
    aliases
}
fn is_within_store(path: &Path, root: &Path, id: &str) -> bool {
    if under_alias(path, root, id) { return true; }
    root_aliases(root).iter().any(|alias| under_alias(path, alias, id))
}
fn shell_target(link: &IShellLinkW, flags: u32) -> Result<Option<PathBuf>, String> {
    let mut target = [0u16; 32768];
    unsafe { link.GetPath(&mut target, std::ptr::null_mut(), flags).map_err(e)?; }
    let end = target.iter().position(|&x| x == 0).unwrap_or(target.len());
    // GetPath may return S_FALSE (successful HRESULT) and an empty buffer.
    if end == 0 { return Ok(None); }
    Ok(Some(PathBuf::from(String::from_utf16(&target[..end]).map_err(e)?)))
}
#[cfg(test)]
pub fn verify_managed_path_syntax(path: &Path, root: &Path, id: &str) -> bool {
    under_alias(path, root, id)
}
fn owned_link(path: &Path, root: &Path, id: &str) -> Result<bool, String> {
    // Never open a registry/shell-controlled reparse point or a foreign non-file.
    use std::os::windows::fs::MetadataExt;
    match fs::symlink_metadata(path) {
        Ok(meta) if meta.is_file() && meta.file_attributes() & 0x400 == 0 => {},
        Ok(_) => return Ok(false),
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => return Ok(false),
        Err(error) => return Err(e(error)),
    }
    let file = wide(path.as_os_str());
    unsafe {
        let link: IShellLinkW =
            CoCreateInstance(&ShellLink, None, CLSCTX_INPROC_SERVER).map_err(e)?;
        let persist: IPersistFile = link.cast().map_err(e)?;
        persist
            .Load(
                PCWSTR(file.as_ptr()),
                windows::Win32::System::Com::STGM_READ,
            )
            .map_err(e)?;
        let mut desc = [0u16; 256];
        link.GetDescription(&mut desc).map_err(e)?;
        let description = String::from_utf16_lossy(
            &desc[..desc.iter().position(|&x| x == 0).unwrap_or(desc.len())],
        );
        // GetPath(0) can normalize the spelling or yield no existing target after
        // uninstall. Also inspect the stored raw target without Resolve (which can
        // search/mutate a shortcut). Never expand an environment string ourselves.
        let resolved = shell_target(&link, 0);
        let matches = |result: &Result<Option<PathBuf>, String>| {
            result.as_ref().ok().and_then(|path| path.as_ref())
                .is_some_and(|target| is_within_store(target, root, id))
        };
        #[cfg(test)]
        if std::env::var("ANIMYOU_WINDOWS_QUALIFICATION").as_deref() == Ok("1") {
            eprintln!("shortcut qualification: expected tag={:?}, description={:?}, resolved={:?}, store={:?}, aliases={:?}",
                tag(id), description, resolved, root, root_aliases(root));
        }
        if description == tag(id) && matches(&resolved) { return Ok(true); }
        let raw = shell_target(&link, SLGP_RAWPATH.0 as u32);
        let owned = description == tag(id) && matches(&raw);
        #[cfg(test)]
        if std::env::var("ANIMYOU_WINDOWS_QUALIFICATION").as_deref() == Ok("1") {
            // The qualification runner uses only an isolated synthetic root and link.
            // Production builds must not print paths or descriptions to logs.
            eprintln!("shortcut raw-target qualification: owned={}, expected tag={:?}, description={:?}, resolved={:?}, raw={:?}, root aliases={:?}",
                owned, tag(id), description, resolved, raw, root_aliases(root));
        }
        if resolved.is_err() && raw.is_err() {
            return Err("La cible du raccourci ne peut pas être vérifiée ; raccourci conservé".into());
        }
        Ok(owned)
    }
}
fn create_shortcut(root: &Path, id: &str, exe: &Path, working: &Path) -> Result<(), String> {
    let _com = Com::init()?;
    let path = link_path(id)?;
    let dir = path.parent().ok_or("Dossier raccourcis invalide")?;
    fs::create_dir_all(dir).map_err(e)?;
    match fs::symlink_metadata(&path) {
        Ok(_) if !owned_link(&path, root, id)? => {
            return Err("Un raccourci existant non géré a été conservé".into());
        },
        Ok(_) => {},
        Err(error) if error.kind() == std::io::ErrorKind::NotFound => {},
        Err(error) => return Err(e(error)),
    }
    let pathw = wide(path.as_os_str());
    let target = wide(exe.as_os_str());
    let work = wide(working.as_os_str());
    let desc = wide(tag(id));
    unsafe {
        let link: IShellLinkW =
            CoCreateInstance(&ShellLink, None, CLSCTX_INPROC_SERVER).map_err(e)?;
        link.SetPath(PCWSTR(target.as_ptr())).map_err(e)?;
        link.SetWorkingDirectory(PCWSTR(work.as_ptr())).map_err(e)?;
        link.SetDescription(PCWSTR(desc.as_ptr())).map_err(e)?;
        link.SetIconLocation(PCWSTR(target.as_ptr()), 0)
            .map_err(e)?;
        let persist: IPersistFile = link.cast().map_err(e)?;
        persist.Save(PCWSTR(pathw.as_ptr()), true).map_err(e)?;
    }
    Ok(())
}
fn progid(id: &str) -> String {
    format!("Animyou.DreamHub.Managed.{id}")
}
fn registry(root: &Path, id: &str, exe: &Path) -> Result<(), String> {
    let exts = extensions(id);
    if exts.is_empty() {
        return Ok(());
    }
    let hkcu = RegKey::predef(HKEY_CURRENT_USER);
    let classes = hkcu
        .open_subkey_with_flags(
            "Software\\Classes",
            winreg::enums::KEY_READ | winreg::enums::KEY_WRITE,
        )
        .map_err(e)?;
    let pid = progid(id);
    if let Ok(prev) = classes.open_subkey(&pid) {
        let owner: String = prev.get_value("DreamHubOwner").unwrap_or_default();
        let prevroot: String = prev.get_value("DreamHubStore").unwrap_or_default();
        if owner != tag(id) || !prevroot.eq_ignore_ascii_case(&root.to_string_lossy()) {
            return Err("Association préexistante non gérée conservée".into());
        }
    }
    let (prog, _) = classes.create_subkey(&pid).map_err(e)?;
    prog.set_value("", &format!("{} – document", title(id)?))
        .map_err(e)?;
    prog.set_value("DreamHubOwner", &tag(id)).map_err(e)?;
    prog.set_value("DreamHubStore", &root.to_string_lossy().into_owned())
        .map_err(e)?;
    let (ico, _) = prog.create_subkey("DefaultIcon").map_err(e)?;
    ico.set_value("", &format!("\"{}\",0", exe.display()))
        .map_err(e)?;
    let (command, _) = prog.create_subkey("shell\\open\\command").map_err(e)?;
    command
        .set_value("", &format!("\"{}\" \"%1\"", exe.display()))
        .map_err(e)?;
    for ext in exts {
        let (k, _) = classes
            .create_subkey(format!("{ext}\\OpenWithProgids"))
            .map_err(e)?;
        k.set_value(&pid, &"").map_err(e)?;
    }
    unsafe { SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, None, None) }
    Ok(())
}
pub fn register(root: &Path, id: &str, exe: &Path, working: &Path) -> Result<(), String> {
    if !is_within_store(exe, root, id) {
        return Err("Exécutable hors installation vérifiée".into());
    }
    create_shortcut(root, id, exe, working)?;
    registry(root, id, exe)
}
pub fn unregister(root: &Path, id: &str) -> Result<(), String> {
    let _com = Com::init()?;
    let path = link_path(id)?;
    if owned_link(&path, root, id)? {
        fs::remove_file(path).map_err(e)?;
    }
    let pid = progid(id);
    let hkcu = RegKey::predef(HKEY_CURRENT_USER);
    let classes = hkcu
        .open_subkey_with_flags(
            "Software\\Classes",
            winreg::enums::KEY_READ | winreg::enums::KEY_WRITE,
        )
        .map_err(e)?;
    if let Ok(p) = classes.open_subkey(&pid) {
        let owner: String = p.get_value("DreamHubOwner").unwrap_or_default();
        let r: String = p.get_value("DreamHubStore").unwrap_or_default();
        if owner == tag(id) && r.eq_ignore_ascii_case(&root.to_string_lossy()) {
            drop(p);
            for ext in extensions(id) {
                if let Ok(k) = classes.open_subkey_with_flags(
                    format!("{ext}\\OpenWithProgids"),
                    winreg::enums::KEY_READ | winreg::enums::KEY_WRITE,
                ) {
                    let _ = k.delete_value(&pid);
                }
            } // Delete only this app's explicit, owner-verified ProgID.
            classes.delete_subkey_all(&pid).map_err(e)?;
            unsafe { SHChangeNotify(SHCNE_ASSOCCHANGED, SHCNF_IDLIST, None, None) }
        }
    }
    Ok(())
}

#[cfg(test)]
pub fn verify_shortcut(root: &Path, id: &str) -> Result<bool, String> {
    let _com = Com::init()?;
    owned_link(&link_path(id)?, root, id)
}

/// Only inspect known per-user/machine installer records. These are not signed
/// installation receipts: never execute an uninstall command or treat them as trusted.
pub fn standalone_installations() -> std::collections::BTreeMap<String, String> {
    use std::{
        os::windows::fs::MetadataExt,
        path::{Component, Prefix},
    };
    use winreg::enums::{HKEY_LOCAL_MACHINE, KEY_READ, KEY_WOW64_32KEY, KEY_WOW64_64KEY};
    let mut found = std::collections::BTreeMap::new();
    for &id in animyou_distribution_core::APPS {
        let Ok(name) = title(id) else { continue };
        let bin = format!("{name}.exe");
        let regpath = format!("Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\{name}");
        for hive in [HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE] {
            for view in [KEY_WOW64_64KEY, KEY_WOW64_32KEY] {
                let Ok(reg) =
                    RegKey::predef(hive).open_subkey_with_flags(&regpath, KEY_READ | view)
                else {
                    continue;
                };
                let get = |k| reg.get_value::<String, _>(k).unwrap_or_default();
                if get("DisplayName") != name
                    || !get("Publisher").eq_ignore_ascii_case("Animyou")
                    || !get("MainBinaryName").eq_ignore_ascii_case(&bin)
                {
                    continue;
                }
                let version = get("DisplayVersion");
                if semver::Version::parse(&version).is_err() {
                    continue;
                }
                let raw = get("InstallLocation");
                let location = PathBuf::from(raw.trim_matches('"'));
                // Local normal drive paths only. Do not follow a registry-controlled UNC
                // path or reparse point, and do not read user documents or launch anything.
                if !location.is_absolute()
                    || !matches!(location.components().next(), Some(Component::Prefix(p)) if matches!(p.kind(), Prefix::Disk(_)))
                    || location
                        .components()
                        .any(|c| matches!(c, Component::ParentDir | Component::CurDir))
                {
                    continue;
                }
                // GetDriveTypeW: DRIVE_REMOVABLE=2, DRIVE_FIXED=3.
                // Avoid network, unknown and disconnected mapped drives entirely.
                let Some(drive) = location.ancestors().last() else {
                    continue;
                };
                let root = wide(drive.as_os_str());
                let kind = unsafe {
                    windows::Win32::Storage::FileSystem::GetDriveTypeW(windows::core::PCWSTR(
                        root.as_ptr(),
                    ))
                };
                if !matches!(kind, 2 | 3) {
                    continue;
                }
                if !location.ancestors().all(|p| {
                    fs::symlink_metadata(p)
                        .is_ok_and(|m| m.is_dir() && m.file_attributes() & 0x400 == 0)
                }) {
                    continue;
                }
                if fs::symlink_metadata(location.join(&bin))
                    .is_ok_and(|m| m.is_file() && m.file_attributes() & 0x400 == 0)
                {
                    found.entry(id.to_string()).or_insert(version);
                }
            }
        }
    }
    found
}
