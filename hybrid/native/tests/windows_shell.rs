// Runs only on an isolated disposable Windows runner. Never writes another publisher's keys.
#![cfg(windows)]
#[path = "../src/windows_integration.rs"]
mod windows_integration;

#[test]
#[ignore = "explicitly run only on a disposable Windows qualification runner"]
fn real_shortcut_and_openwith_lifecycle() {
    use std::{env, fs, path::PathBuf};
    use winreg::{RegKey, enums::HKEY_CURRENT_USER};
    assert_eq!(
        env::var("ANIMYOU_WINDOWS_QUALIFICATION").as_deref(),
        Ok("1")
    );
    let root = tempfile::tempdir().unwrap();
    let exe = root
        .path()
        .join("versions")
        .join("bitmap")
        .join("0.0.3")
        .join("Bitmap.exe");
    fs::create_dir_all(exe.parent().unwrap()).unwrap();
    fs::copy(
        PathBuf::from(env::var_os("ANIMYOU_FIXTURE_V1").unwrap()),
        &exe,
    )
    .unwrap();
    let hkcu = RegKey::predef(HKEY_CURRENT_USER);
    let path = "Software\\Classes\\Animyou.DreamHub.Managed.bitmap";
    assert!(
        hkcu.open_subkey(path).is_err(),
        "Refuse to alter an existing association"
    );
    let result = std::panic::catch_unwind(|| {
        windows_integration::register(root.path(), "bitmap", &exe, root.path()).unwrap();
        assert!(windows_integration::verify_shortcut(root.path(), "bitmap").unwrap());
        let reg = hkcu.open_subkey(path).unwrap();
        let command = reg.open_subkey("shell\\open\\command").unwrap();
        let actual: String = command.get_value("").unwrap();
        assert_eq!(actual, format!("\"{}\" \"%1\"", exe.display()));
        let ext = hkcu
            .open_subkey("Software\\Classes\\.bitmap\\OpenWithProgids")
            .unwrap();
        assert!(
            ext.get_value::<String, _>("Animyou.DreamHub.Managed.bitmap")
                .is_ok()
        );
        windows_integration::unregister(root.path(), "bitmap").unwrap();
        assert!(hkcu.open_subkey(path).is_err());
        assert!(!windows_integration::verify_shortcut(root.path(), "bitmap").unwrap());
        assert!(
            ext.get_value::<String, _>("Animyou.DreamHub.Managed.bitmap")
                .is_err()
        );
        assert!(exe.exists());
    });
    let _ = windows_integration::unregister(root.path(), "bitmap");
    result.unwrap();
}

#[test]
#[ignore = "requires a genuine installer run on the Windows qualification machine"]
fn real_standalone_hub_detection() {
    let found = windows_integration::standalone_installations();
    match std::env::var("ANIMYOU_EXPECT_HUB_INSTALLATION").as_deref() {
        Ok("installed") => assert_eq!(found.get("dreamhub").map(String::as_str), Some("0.90.0")),
        Ok("removed") => assert!(!found.contains_key("dreamhub")),
        _ => panic!("Run in the actual installer qualification only"),
    }
}
