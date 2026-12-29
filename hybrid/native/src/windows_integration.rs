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
            FOLDERID_Programs, IShellLinkW, KF_FLAG_DEFAULT, SHCNE_ASSOCCHANGED, SHCNF_IDLIST,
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
fn is_within_store(path: &Path, root: &Path) -> bool {
    let r = root.to_string_lossy().to_ascii_lowercase();
    let p = path.to_string_lossy().to_ascii_lowercase();
    p.starts_with(&(r.trim_end_matches('\\').to_string() + "\\versions\\"))
}
fn owned_link(path: &Path, root: &Path, id: &str) -> Result<bool, String> {
    if !path.exists() {
        return Ok(false);
    };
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
        let mut target = [0u16; 32768];
        link.GetPath(&mut target, std::ptr::null_mut(), 0)
            .map_err(e)?;
        let target = PathBuf::from(String::from_utf16_lossy(
            &target[..target.iter().position(|&x| x == 0).unwrap_or(target.len())],
        ));
        Ok(description == tag(id) && is_within_store(&target, root))
    }
}
fn create_shortcut(root: &Path, id: &str, exe: &Path, working: &Path) -> Result<(), String> {
    let _com = Com::init()?;
    let path = link_path(id)?;
    let dir = path.parent().ok_or("Dossier raccourcis invalide")?;
    fs::create_dir_all(dir).map_err(e)?;
    if path.exists() && !owned_link(&path, root, id)? {
        return Err("Un raccourci existant non géré a été conservé".into());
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
    if !is_within_store(exe, root) {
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
