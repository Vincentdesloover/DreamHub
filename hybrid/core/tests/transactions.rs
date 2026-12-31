use animyou_distribution_core::*;
use ed25519_dalek::{Signer, SigningKey};
use sha2::{Digest, Sha256};
use std::{
    collections::BTreeMap,
    fs,
    io::{Cursor, Write},
    path::Path,
};
use tempfile::tempdir;
use zip::{ZipWriter, write::SimpleFileOptions};
const NOW: u64 = 1_798_567_000;
fn key() -> SigningKey {
    SigningKey::from_bytes(&[7; 32])
} // deterministic test-only, never a production key
fn digest(b: &[u8]) -> String {
    hex::encode(Sha256::digest(b))
}
fn index(packages: Vec<Package>, seq: u64) -> (Vec<u8>, Vec<u8>) {
    let x = Index {
        schema: 1,
        sequence: seq,
        issued_at: NOW - 10,
        expires_at: NOW + 3600,
        packages,
    };
    let raw = serde_json::to_vec(&x).unwrap();
    let sig = key().sign(&raw).to_bytes().to_vec();
    (raw, sig)
}
fn verified(packages: Vec<Package>, seq: u64) -> VerifiedIndex {
    let (raw, sig) = index(packages, seq);
    verify_index(&raw, &sig, &key().verifying_key().to_bytes(), NOW, seq).unwrap()
}
fn zip_bytes(files: &[(&str, &[u8])]) -> Vec<u8> {
    let mut z = ZipWriter::new(Cursor::new(Vec::new()));
    for (n, b) in files {
        z.start_file(*n, SimpleFileOptions::default()).unwrap();
        z.write_all(b).unwrap();
    }
    z.finish().unwrap().into_inner()
}
fn package(v: &str, archive: &[u8], files: &[(&str, &[u8])]) -> Package {
    let split = (archive.len() / 2).max(1);
    let chunks = archive
        .chunks(split)
        .map(|b| Chunk {
            bytes: b.len() as u64,
            sha256: digest(b),
        })
        .collect();
    let records = files
        .iter()
        .map(|(n, b)| {
            (
                n.to_string(),
                FileRecord {
                    bytes: b.len() as u64,
                    sha256: digest(b),
                },
            )
        })
        .collect::<BTreeMap<_, _>>();
    Package {
        app: "bitmap".into(),
        version: v.into(),
        display_version: v.into(),
        channel: "stable".into(),
        platform: "windows-x86_64".into(),
        executable: "Bitmap.exe".into(),
        bytes: archive.len() as u64,
        expanded_bytes: records.values().map(|x| x.bytes).sum(),
        sha256: digest(archive),
        chunks,
        files: records,
    }
}
fn fixture(v: &str, text: &[u8]) -> (Package, Vec<u8>) {
    let files: [(&str, &[u8]); 2] = [("Bitmap.exe", text), ("resources/config.json", b"{}")];
    let archive = zip_bytes(&files);
    (package(v, &archive, &files), archive)
}
fn save(path: &Path, name: &str, data: &[u8]) -> std::path::PathBuf {
    let p = path.join(name);
    fs::write(&p, data).unwrap();
    p
}
#[test]
fn signature_expiry_and_anti_rollback() {
    let (p, _) = fixture("0.0.3", b"test exe bytes");
    let (mut raw, sig) = index(vec![p], 2);
    let k = key().verifying_key().to_bytes();
    assert!(verify_index(&raw, &sig, &k, NOW, 2).is_ok());
    assert!(verify_index(&raw, &sig, &k, NOW + 3601, 2).is_err());
    assert!(verify_index(&raw, &sig, &k, NOW, 3).is_err());
    raw[10] ^= 1;
    assert!(verify_index(&raw, &sig, &k, NOW, 2).is_err());
}
#[test]
fn real_install_reopen_upgrade_rollback_and_uninstall_preserve_documents() {
    let root = tempdir().unwrap();
    let scratch = tempdir().unwrap();
    let profile = tempdir().unwrap();
    let document = save(profile.path(), "illustration.bitmap", b"original document");
    let k = key().verifying_key().to_bytes();
    let (p1, a1) = fixture("0.0.3", b"fixture executable v3");
    let file1 = save(scratch.path(), "v3.zip", &a1);
    let idx1 = verified(vec![p1.clone()], 1);
    let mut store = Store::open(root.path(), k).unwrap();
    let _ = store.install(&idx1, &p1, &file1).unwrap();
    assert_eq!(
        fs::read(store.executable("bitmap").unwrap()).unwrap(),
        b"fixture executable v3"
    );
    assert!(Store::open(root.path(), k).is_err());
    drop(store);
    let mut store = Store::open(root.path(), k).unwrap();
    assert_eq!(store.sequence(), 1);
    assert_eq!(store.active()["bitmap"].version, "0.0.3");
    let (p2, a2) = fixture("0.0.4", b"fixture executable v4");
    let file2 = save(scratch.path(), "v4.zip", &a2);
    let idx2 = verified(vec![p1.clone(), p2.clone()], 2);
    store.install(&idx2, &p2, &file2).unwrap();
    assert_eq!(store.active()["bitmap"].version, "0.0.4");
    assert!(store.install(&idx2, &p1, &file1).is_err());
    assert!(store.rollback("bitmap", "0.0.3", false).is_err());
    store.rollback("bitmap", "0.0.3", true).unwrap();
    assert_eq!(
        fs::read(store.executable("bitmap").unwrap()).unwrap(),
        b"fixture executable v3"
    );
    let installed = store.executable("bitmap").unwrap();
    let unexpected = save(
        installed.parent().unwrap(),
        "extra.bitmap",
        b"user data mistakenly saved here",
    );
    assert!(store.executable("bitmap").is_err());
    assert!(store.uninstall("bitmap", false).is_err());
    store.uninstall("bitmap", true).unwrap();
    assert!(store.active().is_empty());
    assert!(!installed.exists());
    assert_eq!(fs::read(document).unwrap(), b"original document");
    assert_eq!(
        fs::read(unexpected).unwrap(),
        b"user data mistakenly saved here"
    );
}
#[test]
fn archive_tampering_and_signed_inventory_fail_closed() {
    let root = tempdir().unwrap();
    let scratch = tempdir().unwrap();
    let k = key().verifying_key().to_bytes();
    let (p, a) = fixture("0.0.3", b"valid");
    let idx = verified(vec![p.clone()], 1);
    let mut store = Store::open(root.path(), k).unwrap();
    let path = save(scratch.path(), "good.zip", &a);
    store.install(&idx, &p, &path).unwrap();
    let (p2, mut a2) = fixture("0.0.4", b"update");
    let idx2 = verified(vec![p2.clone()], 2);
    a2[4] ^= 1;
    assert!(
        store
            .install(&idx2, &p2, &save(scratch.path(), "bad.zip", &a2))
            .is_err()
    );
    let evil = zip_bytes(&[
        ("Bitmap.exe", b"update"),
        ("../escape.txt", b"not permitted"),
    ]);
    let malicious = package("0.0.4", &evil, &[("Bitmap.exe", b"update")]);
    let eidx = verified(vec![malicious.clone()], 3);
    assert!(
        store
            .install(
                &eidx,
                &malicious,
                &save(scratch.path(), "unsafe.zip", &evil)
            )
            .is_err()
    );
    assert!(!root.path().join("escape.txt").exists());
    assert_eq!(store.active()["bitmap"].version, "0.0.3");
    assert_eq!(
        fs::read(store.executable("bitmap").unwrap()).unwrap(),
        b"valid"
    );
}
#[test]
fn catalog_forbids_unknown_apps_case_collisions_and_invalid_paths() {
    let (p, _) = fixture("0.0.3", b"test");
    let k = key().verifying_key().to_bytes();
    for change in 0..5 {
        let mut p = p.clone();
        match change {
            0 => p.app = "pvp".into(),
            1 => p
                .files
                .insert("bitmap.EXE".into(), p.files["Bitmap.exe"].clone())
                .map(|_| ())
                .unwrap_or_default(),
            2 => p.executable = "../Bitmap.exe".into(),
            3 => p.channel = "nightly".into(),
            4 => p
                .files
                .insert(
                    "CON.txt".into(),
                    FileRecord {
                        bytes: 0,
                        sha256: digest(b""),
                    },
                )
                .map(|_| ())
                .unwrap_or_default(),
            _ => unreachable!(),
        }
        let (raw, sig) = index(vec![p], 1);
        assert!(
            verify_index(&raw, &sig, &k, NOW, 0).is_err(),
            "change {change}"
        );
    }
}
#[test]
fn partial_download_reuses_verified_chunks() {
    let tmp = tempdir().unwrap();
    let (p, a) = fixture("0.0.3", b"fixture");
    let mut chunks = BTreeMap::new();
    let mut offset = 0;
    for c in &p.chunks {
        let end = offset + c.bytes as usize;
        chunks.insert(c.sha256.clone(), a[offset..end].to_vec());
        offset = end;
    }
    let mut attempts = 0;
    assert!(
        assemble_package(
            &p,
            tmp.path(),
            |c, w| {
                attempts += 1;
                if attempts == 2 {
                    return Err("network interrupted".into());
                }
                w.write_all(&chunks[&c.sha256]).map_err(|e| e.to_string())
            },
            |_, _| {}
        )
        .is_err()
    );
    assert!(
        tmp.path()
            .join(format!("{}.part", p.chunks[0].sha256))
            .exists()
    );
    let mut used = Vec::new();
    let result = assemble_package(
        &p,
        tmp.path(),
        |c, w| {
            used.push(c.sha256.clone());
            w.write_all(&chunks[&c.sha256]).map_err(|e| e.to_string())
        },
        |_, _| {},
    )
    .unwrap();
    assert!(!used.contains(&p.chunks[0].sha256));
    assert_eq!(fs::read(result).unwrap(), a);
}
#[test]
fn no_unsigned_replay_with_forged_local_state() {
    let root = tempdir().unwrap();
    let scratch = tempdir().unwrap();
    let k = key().verifying_key().to_bytes();
    let (p, a) = fixture("0.0.3", b"valid");
    let idx = verified(vec![p.clone()], 1);
    let path = save(scratch.path(), "good.zip", &a);
    let mut store = Store::open(root.path(), k).unwrap();
    store.install(&idx, &p, &path).unwrap();
    let exe = store.executable("bitmap").unwrap();
    drop(store);
    fs::write(&exe, b"untrusted").unwrap();
    let state_path = root.path().join("state.json");
    let mut state: serde_json::Value =
        serde_json::from_slice(&fs::read(&state_path).unwrap()).unwrap();
    state["active"]["bitmap"]["files"]["Bitmap.exe"]["bytes"] = serde_json::json!(9);
    state["active"]["bitmap"]["files"]["Bitmap.exe"]["sha256"] =
        serde_json::json!(digest(b"untrusted"));
    fs::write(&state_path, serde_json::to_vec(&state).unwrap()).unwrap();
    let store = Store::open(root.path(), k).unwrap();
    assert!(store.executable("bitmap").is_err());
}
#[test]
fn nonempty_unrelated_store_refused() {
    let tmp = tempdir().unwrap();
    let doc = save(tmp.path(), "project.toon", b"precious");
    assert!(Store::open(tmp.path(), key().verifying_key().to_bytes()).is_err());
    assert_eq!(fs::read(doc).unwrap(), b"precious");
}
#[cfg(unix)]
#[test]
fn symlink_in_versions_cannot_escape() {
    use std::os::unix::fs::symlink;
    let root = tempdir().unwrap();
    let scratch = tempdir().unwrap();
    let outside = tempdir().unwrap();
    let mut store = Store::open(root.path(), key().verifying_key().to_bytes()).unwrap();
    symlink(outside.path(), root.path().join("versions/bitmap")).unwrap();
    let (p, a) = fixture("0.0.3", b"valid");
    let idx = verified(vec![p.clone()], 1);
    assert!(
        store
            .install(&idx, &p, &save(scratch.path(), "package.zip", &a))
            .is_err()
    );
    assert_eq!(fs::read_dir(outside.path()).unwrap().count(), 0);
}

#[cfg(unix)]
#[test]
fn dangling_lock_symlink_cannot_create_outside_file() {
    use std::os::unix::fs::symlink;
    let root = tempdir().unwrap();
    let outside = tempdir().unwrap();
    let k = key().verifying_key().to_bytes();
    drop(Store::open(root.path(), k).unwrap());
    fs::remove_file(root.path().join(".lock")).unwrap();
    let target = outside.path().join("unexpected");
    symlink(&target, root.path().join(".lock")).unwrap();
    assert!(Store::open(root.path(), k).is_err());
    assert!(!target.exists());
}

#[cfg(unix)]
#[test]
fn openssl_release_signer_interoperability() {
    use std::process::Command;
    let dir = tempdir().unwrap();
    let keyfile = dir.path().join("test-only.pem");
    let pubfile = dir.path().join("public.der");
    let sigfile = dir.path().join("index.sig");
    assert!(
        Command::new("openssl")
            .args(["genpkey", "-algorithm", "ED25519", "-out"])
            .arg(&keyfile)
            .output()
            .unwrap()
            .status
            .success()
    );
    assert!(
        Command::new("openssl")
            .args(["pkey", "-in"])
            .arg(&keyfile)
            .args(["-pubout", "-outform", "DER", "-out"])
            .arg(&pubfile)
            .output()
            .unwrap()
            .status
            .success()
    );
    let der = fs::read(pubfile).unwrap();
    assert_eq!(
        &der[..12],
        &[
            0x30, 0x2a, 0x30, 0x05, 0x06, 0x03, 0x2b, 0x65, 0x70, 0x03, 0x21, 0x00
        ]
    );
    let pubkey: [u8; 32] = der[12..].try_into().unwrap();
    let (p, _) = fixture("0.0.3", b"test only");
    let (raw, _) = index(vec![p], 1);
    let indexfile = save(dir.path(), "index.json", &raw);
    assert!(
        Command::new("openssl")
            .args(["pkeyutl", "-sign", "-rawin", "-inkey"])
            .arg(&keyfile)
            .args(["-in"])
            .arg(&indexfile)
            .args(["-out"])
            .arg(&sigfile)
            .output()
            .unwrap()
            .status
            .success()
    );
    assert!(verify_index(&raw, &fs::read(sigfile).unwrap(), &pubkey, NOW, 1).is_ok());
}

// This test uses real Windows executables built on the Windows runner.
// It is intentionally ignored in the ordinary suite and must be run explicitly.
#[cfg(windows)]
#[test]
#[ignore = "requires two compiled Windows fixture executables; Windows CI runs explicitly"]
fn signed_windows_executable_install_update_launch_rollback() {
    use std::{env, process::Command};
    let root = tempdir().unwrap();
    let scratch = tempdir().unwrap();
    let profile = tempdir().unwrap();
    let doc = save(
        profile.path(),
        "preserve.vector",
        b"user document must survive",
    );
    let fixtures: Vec<_> = ["V1", "V2"]
        .iter()
        .map(|name| {
            let path = env::var_os(format!("ANIMYOU_FIXTURE_{name}"))
                .expect("Windows fixture path is required");
            let binary = fs::read(path).unwrap();
            assert_eq!(&binary[..2], b"MZ");
            let offset = u32::from_le_bytes(binary[0x3c..0x40].try_into().unwrap()) as usize;
            assert_eq!(&binary[offset..offset + 6], b"PE\0\0\x64\x86");
            binary
        })
        .collect();
    let (p1, a1) = fixture("0.0.3", &fixtures[0]);
    let (p2, a2) = fixture("0.0.4", &fixtures[1]);
    let i1 = verified(vec![p1.clone()], 1);
    let i2 = verified(vec![p1.clone(), p2.clone()], 2);
    let key = key().verifying_key().to_bytes();
    let mut store = Store::open(root.path(), key).unwrap();
    let launch = |store: &Store, expected: &str| {
        let exe = store.executable("bitmap").unwrap();
        let process = Command::new(exe)
            .current_dir(profile.path())
            .output()
            .unwrap();
        assert!(process.status.success());
        assert_eq!(String::from_utf8_lossy(&process.stdout).trim(), expected);
    };
    store
        .install(&i1, &p1, &save(scratch.path(), "1.zip", &a1))
        .unwrap();
    launch(&store, "1.0.0");
    store
        .install(&i2, &p2, &save(scratch.path(), "2.zip", &a2))
        .unwrap();
    launch(&store, "2.0.0");
    drop(store);
    let mut store = Store::open(root.path(), key).unwrap();
    launch(&store, "2.0.0");
    store.rollback("bitmap", "0.0.3", true).unwrap();
    launch(&store, "1.0.0");
    store.uninstall("bitmap", true).unwrap();
    assert!(store.executable("bitmap").is_err());
    assert_eq!(fs::read(doc).unwrap(), b"user document must survive");
}

#[test]
fn hub_update_requires_exact_signed_installer_version_channel_and_fresh_index() {
    fn hub(v: &str, channel: &str, name: &str) -> (Package, Vec<u8>) {
        let files = [(name, b"installer fixture".as_slice())];
        let archive = zip_bytes(&files);
        let mut p = package(v, &archive, &files);
        p.app = "dreamhub".into();
        p.channel = channel.into();
        p.executable = name.into();
        (p, archive)
    }
    let (old, _) = hub("0.89.0", "stable", HUB_INSTALLER);
    let (new, archive) = hub("0.91.0", "stable", HUB_INSTALLER);
    let (beta, _) = hub("0.92.0-beta.1", "beta", HUB_INSTALLER);
    let (wrong, _) = hub("0.93.0", "stable", "DreamHub.exe");
    let idx = verified(vec![old.clone(), new.clone(), beta, wrong], 7);
    assert_eq!(
        idx.hub_installer("stable", "0.90.0", "0.91.0", false, NOW)
            .unwrap(),
        &new
    );
    assert_eq!(
        idx.hub_installer("stable", "0.90.0", "0.89.0", true, NOW)
            .unwrap(),
        &old
    );
    for (channel, v, restore, now) in [
        ("stable", "0.89.0", false, NOW),
        ("stable", "0.91.0", true, NOW),
        ("stable", "0.90.0", false, NOW),
        ("stable", "0.92.0-beta.1", false, NOW),
        ("stable", "0.93.0", false, NOW),
        ("stable", "0.94.0", false, NOW),
        ("stable", "0.91.0", false, NOW + 3601),
    ] {
        assert!(
            idx.hub_installer(channel, "0.90.0", v, restore, now)
                .is_err()
        );
    }
    let root = tempdir().unwrap();
    let scratch = tempdir().unwrap();
    let mut store = Store::open(root.path(), key().verifying_key().to_bytes()).unwrap();
    store
        .install(&idx, &new, &save(scratch.path(), "hub.zip", &archive))
        .unwrap();
    let installer = store.executable("dreamhub").unwrap();
    assert_eq!(fs::read(&installer).unwrap(), b"installer fixture");
    fs::write(&installer, b"tampered").unwrap();
    assert!(store.executable("dreamhub").is_err());
}

/// Only the disposable Windows qualification runner supplies real NSIS installers.
/// We exercise the exact signed selection, staging and launch-path verification
/// used by the app. The runner then runs these paths and checks install/restore.
#[cfg(windows)]
#[test]
#[ignore = "requires two genuine NSIS installers; Windows qualification only"]
fn stage_signed_real_hub_installers_for_windows_qualification() {
    let root = std::path::PathBuf::from(std::env::var_os("ANIMYOU_HUB_QUALIFICATION_DIR").unwrap());
    assert!(root.is_dir() && fs::read_dir(&root).unwrap().next().is_none());
    let mut records = Vec::new();
    for (version, var) in [
        ("0.90.0", "ANIMYOU_HUB_FIXTURE_OLD"),
        ("0.90.1", "ANIMYOU_HUB_FIXTURE_NEW"),
    ] {
        let bytes = fs::read(std::env::var_os(var).unwrap()).unwrap();
        assert_eq!(&bytes[..2], b"MZ");
        let files = [(HUB_INSTALLER, bytes.as_slice())];
        let archive = zip_bytes(&files);
        let mut p = package(version, &archive, &files);
        p.app = "dreamhub".into();
        p.executable = HUB_INSTALLER.into();
        records.push((p, archive));
    }
    let idx = verified(records.iter().map(|(p, _)| p.clone()).collect(), 9);
    let mut paths = Vec::new();
    for (p, a) in records {
        let restore = p.version == "0.90.0";
        let current = if restore { "0.90.1" } else { "0.90.0" };
        assert_eq!(
            idx.hub_installer("stable", current, &p.version, restore, NOW)
                .unwrap(),
            &p
        );
        let dir = root.join(&p.version);
        fs::create_dir(&dir).unwrap();
        let mut store = Store::open(&dir, key().verifying_key().to_bytes()).unwrap();
        let a = save(&root, &format!("{}.zip", p.version), &a);
        store.install(&idx, &p, &a).unwrap();
        paths.push(
            store
                .executable("dreamhub")
                .unwrap()
                .to_string_lossy()
                .into_owned(),
        );
    }
    fs::write(root.join("installer-paths.txt"), paths.join("\n")).unwrap();
}

#[test]
fn signed_hub_integrity_and_recovery_contract() {
    fn hub(v:&str)->Package {
        let files=[(HUB_INSTALLER,b"setup fixture".as_slice())];
        let archive=zip_bytes(&files);
        let mut p=package(v,&archive,&files);p.app="dreamhub".into();p.executable=HUB_INSTALLER.into();p
    }
    let old=hub("0.90.0");let current=hub("0.90.2");let future=hub("0.90.3");
    let packages=vec![old,current.clone(),future.clone()];let idx=verified(packages,10);
    let entries=vec![&current,&future].into_iter().map(|p|serde_json::json!({"version":p.version,"channel":p.channel,"package_sha256":p.sha256,"setup_sha256":p.files[HUB_INSTALLER].sha256,"installed_exe_sha256":digest(p.version.as_bytes())})).collect::<Vec<_>>();
    let data=serde_json::json!({"schema":1,"sequence":10,"entries":entries});
    let k=key();let public=k.verifying_key().to_bytes();
    let raw=serde_json::to_vec(&data).unwrap();let sig=k.sign(&raw).to_bytes();
    let integrity=verify_hub_integrity(&raw,&sig,&public,&idx).unwrap();
    let plan=hub_transition(&idx,&integrity,"stable","0.90.2","0.90.3",false,NOW).unwrap();
    assert_eq!(plan.target,&future);assert_eq!(plan.recovery,&current);
    assert_eq!(plan.target_integrity.installed_exe_sha256,digest(b"0.90.3"));
    assert!(hub_transition(&idx,&integrity,"stable","0.90.2","0.90.0",true,NOW).is_err());
    assert!(hub_transition(&idx,&integrity,"stable","0.90.1","0.90.3",false,NOW).is_err());
    assert!(hub_transition(&idx,&integrity,"stable","0.90.2","0.90.3",false,NOW+3601).is_err());
    assert!(hub_transition(&idx,&integrity,"beta","0.90.2","0.90.3",false,NOW).is_err());
    let mut broken=raw.clone();broken[0]^=1;assert!(verify_hub_integrity(&broken,&sig,&public,&idx).is_err());
    let mut wrong=data.clone();wrong["sequence"]=serde_json::json!(9);let mut foreign=data.clone();foreign["entries"][0]["package_sha256"]=serde_json::json!(digest(b"foreign"));let mut setup=data.clone();setup["entries"][0]["setup_sha256"]=serde_json::json!(digest(b"foreign"));let mut duplicate=data.clone();duplicate["entries"][1]=duplicate["entries"][0].clone();let mut incomplete=data.clone();incomplete["entries"].as_array_mut().unwrap().pop();let mut extra=data.clone();extra["unexpected"]=serde_json::json!(true);
    for invalid in [wrong,foreign,setup,duplicate,incomplete,extra]{let raw=serde_json::to_vec(&invalid).unwrap();let sig=k.sign(&raw).to_bytes();assert!(verify_hub_integrity(&raw,&sig,&public,&idx).is_err());}
}
