// Runs only on an isolated disposable Windows runner. Never writes another publisher's keys.
#![cfg(windows)]
#[path = "../src/windows_integration.rs"]
mod windows_integration;

#[test]
#[ignore = "explicitly run only on a disposable Windows qualification runner"]
fn real_shortcut_and_openwith_lifecycle() {
    use std::{env, fs, path::{Path, PathBuf}};
    use winreg::{RegKey, enums::HKEY_CURRENT_USER};
    assert_eq!(
        env::var("ANIMYOU_WINDOWS_QUALIFICATION").as_deref(),
        Ok("1")
    );
    // Lexical tests are run in the same genuine Windows runner so std::path
    // uses Windows drive semantics. The confirmed failure was the actual shell
    // round-trip, not this parser; these guard potential alias/traversal changes.
    let sample_root = Path::new(r"c:/AY Test/Store");
    assert!(windows_integration::verify_managed_path_syntax(Path::new(r"\\?\C:\AY Test\Store\versions\BITMAP\0.0.3-0123456789abcdef\Bitmap.exe"), sample_root, "bitmap"));
    for foreign in [
        r"C:\AY Test\StoreElse\versions\bitmap\0.0.3\Bitmap.exe",
        r"C:\AY Test\Store\versions-other\bitmap\0.0.3\Bitmap.exe",
        r"C:\AY Test\Store\versions\vector\0.0.3\Vector.exe",
        r"C:\AY Test\Store\versions\bitmap\0.0.3\..\..\..\Other.exe",
        r"C:\AY Test\Store\versions\bitmap\0.0.3\Bitmap.exe:stream",
        r"\\server\AY Test\Store\versions\bitmap\0.0.3\Bitmap.exe",
        r"C:AY Test\Store\versions\bitmap\0.0.3\Bitmap.exe",
    ] {
        assert!(!windows_integration::verify_managed_path_syntax(Path::new(foreign), sample_root, "bitmap"), "unexpected ownership: {foreign}");
    }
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

        // The app may remove the installed executable before unregistering the shell
        // integration. A valid stale .lnk must still be identifiable by its stored
        // raw target, while the actual moved synthetic witness is untouched.
        windows_integration::register(root.path(), "bitmap", &exe, root.path()).unwrap();
        let kept = root.path().join("preserved-fixture.exe");
        fs::rename(&exe, &kept).unwrap();
        assert!(windows_integration::verify_shortcut(root.path(), "bitmap").unwrap(),
            "a stale owned shortcut must still be recognized after removing its target");
        windows_integration::unregister(root.path(), "bitmap").unwrap();
        assert!(!windows_integration::verify_shortcut(root.path(), "bitmap").unwrap());
        assert!(hkcu.open_subkey(path).is_err());
        assert!(kept.is_file(), "unregister must not delete the moved witness");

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
