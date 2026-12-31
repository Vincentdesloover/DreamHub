//! Qualification of the real managed Bitmap/Vector payloads through DreamHub's actual
//! signed index, chunk assembler, installation store and Windows shell integration.
//! Runs only on an explicitly authorized disposable GitHub-hosted Windows runner.
#![cfg(windows)]
#[path = "../src/windows_integration.rs"]
mod windows_integration;

use animyou_distribution_core::{assemble_package, verify_index, Store};
use std::{
    env, fs, io, path::{Path, PathBuf}, process::{Child, Command, Stdio},
    thread, time::{Duration, SystemTime, UNIX_EPOCH},
};

fn visible_window(pid: u32, title: &str) -> bool {
    // All values are fixed synthetic names and a numeric process ID, not user input.
    assert!(matches!(title, "Bitmap" | "Vector"));
    let cmd = format!("$p=Get-Process -Id {pid} -ErrorAction SilentlyContinue; if($p -and $p.MainWindowHandle -ne 0 -and $p.MainWindowTitle -like '{title}*'){{exit 0}};exit 1");
    Command::new("pwsh").args(["-NoProfile", "-NonInteractive", "-Command", &cmd])
        .stdout(Stdio::null()).stderr(Stdio::null()).status().is_ok_and(|s| s.success())
}
fn close(mut child: Child) {
    if child.try_wait().ok().flatten().is_some() { return; }
    let pid = child.id();
    let cmd=format!("$p=Get-Process -Id {pid} -ErrorAction SilentlyContinue; if($p){{[void]$p.CloseMainWindow()}}");
    let _=Command::new("pwsh").args(["-NoProfile","-NonInteractive","-Command",&cmd]).status();
    for _ in 0..15 {
        if child.try_wait().ok().flatten().is_some() { return; }
        thread::sleep(Duration::from_secs(1));
    }
    let _=child.kill();
    let _=child.wait();
}
fn launch(exe: &Path, app: &str, profile: &Path) {
    fs::create_dir(profile).unwrap();
    let mut cmd=Command::new(exe);
    cmd.current_dir(exe.parent().unwrap()).arg("--new-instance")
        .env(if app=="bitmap" {"PHOTOCRAFT_CONFIG_DIR"} else {"VECTORCRAFT_CONFIG_DIR"},profile);
    if app=="bitmap" { cmd.arg("--safe-gpu"); }
    let mut child=cmd.spawn().expect("Launch exact managed executable");
    let title=if app=="bitmap" {"Bitmap"} else {"Vector"};
    let mut found=false;
    for _ in 0..45 {
        if child.try_wait().unwrap().is_some() {break;}
        if visible_window(child.id(),title) {found=true;break;}
        thread::sleep(Duration::from_secs(1));
    }
    close(child);
    assert!(found,"Actual managed {app} native window was not observed");
}
#[test]
#[ignore = "real managed payloads, production public key only, disposable Windows runner"]
fn real_signed_managed_bitmap_vector() {
    assert_eq!(env::var("ANIMYOU_WINDOWS_QUALIFICATION").as_deref(),Ok("1"));
    assert_eq!(env::var("RUNNER_ENVIRONMENT").as_deref(),Ok("github-hosted"));
    let stage=PathBuf::from(env::var_os("ANIMYOU_SIGNED_STAGE").unwrap());
    let public=env::var("ANIMYOU_RELEASE_PUBLIC_KEY_HEX").unwrap();
    let key:[u8;32]=hex::decode(public).unwrap().try_into().unwrap();
    let raw=fs::read(stage.join("index.json")).unwrap();
    let sig=fs::read(stage.join("index.sig")).unwrap();
    let now=SystemTime::now().duration_since(UNIX_EPOCH).unwrap().as_secs();
    let index=verify_index(&raw,&sig,&key,now,1).expect("Official public key must authenticate test distribution");
    let mut invalid=sig.clone(); invalid[0]^=1;
    assert!(verify_index(&raw,&invalid,&key,now,1).is_err(),"Invalid signature accepted");
    let temp=tempfile::tempdir().unwrap();
    let root=temp.path().join("store"); fs::create_dir(&root).unwrap();
    let project=temp.path().join("preserve.project");fs::write(&project,b"synthetic project witness").unwrap();
    let mut store=Store::open(&root,key).unwrap();
    let apps=[
        ("bitmap","Bitmap.exe","3712eaf7b5c96b5e6e1e133a9ab28443d2c9409acd9273a6b891ead653bf2ae9"),
        ("vector","Vector.exe","79f3096c291213953d37c0de38c3cf5a4ddea56873b6be23c96079d396a92530"),
    ];
    // The Hub self-update uses a separate staging store, never a managed duplicate.
    let hub_package=index.hub_installer("stable","0.89.0","0.90.0",false,now).unwrap();
    assert_eq!(hub_package.executable,"DreamHubSetup.exe");
    let expected_setup=env::var("ANIMYOU_EXPECT_HUB_SETUP_SHA256").unwrap();
    assert_eq!(hub_package.files["DreamHubSetup.exe"].sha256,expected_setup);
    let hub_root=temp.path().join("hub-update-cache");fs::create_dir(&hub_root).unwrap();
    {
        let mut hub_stage=Store::open(&hub_root,key).unwrap();
        let archive=assemble_package(hub_package,&hub_stage.download_dir().unwrap(),|chunk,out|{
            let mut src=fs::File::open(stage.join("chunks").join(format!("{}.bin",chunk.sha256))).map_err(|e|e.to_string())?;
            io::copy(&mut src,out).map_err(|e|e.to_string())?;Ok(())
        },|_,_|{}).unwrap();
        hub_stage.install(&index,hub_package,&archive).unwrap();
        assert_eq!(hub_stage.executable("dreamhub").unwrap().file_name().unwrap(),"DreamHubSetup.exe");
        assert!(!store.active().contains_key("dreamhub"));
        println!("PASS signed exact Hub installer selected, verified and staged separately");
    }
    let outcome=std::panic::catch_unwind(std::panic::AssertUnwindSafe(||{
        for (app,exe,digest) in apps {
            assert!(!windows_integration::standalone_installations().contains_key(app),
                "Refuse to install a duplicate standalone application");
            assert!(!windows_integration::verify_shortcut(store.root(),app).unwrap(),
                "Refuse to alter an existing managed shortcut");
            let package=index.packages().iter().find(|p| p.app==app && p.version=="0.0.3" && p.channel=="stable").unwrap();
            assert_eq!(package.executable,exe);
            assert_eq!(package.files[exe].sha256,digest);
            let archive=assemble_package(package,&store.download_dir().unwrap(),|chunk,out|{
                let mut src=fs::File::open(stage.join("chunks").join(format!("{}.bin",chunk.sha256))).map_err(|e|e.to_string())?;
                io::copy(&mut src,out).map_err(|e|e.to_string())?;
                Ok(())
            },|_,_|{}).expect("Assemble actual exact signed package");
            store.install(&index,package,&archive).unwrap();
            let exe=store.executable(app).expect("Verify entire installed inventory and receipt");
            windows_integration::register(store.root(),app,&exe,temp.path()).unwrap();
            assert!(windows_integration::verify_shortcut(store.root(),app).unwrap());
            assert!(!windows_integration::standalone_installations().contains_key(app),
                "Managed install must not create standalone duplicate");
            println!("PASS signed exact managed payload, registry and shortcut: {app}");
        }
        // Verify persistently installed receipt and executable path in a fresh store view.
        drop(store);
        let mut store=Store::open(&root,key).unwrap();
        for (app,_,_) in apps {
            let exe=store.executable(app).unwrap();
            launch(&exe,app,&temp.path().join(format!("{app}-profile")));
            println!("PASS actual managed native window: {app}");
            let witness=exe.parent().unwrap().join("user-note.txt");fs::write(&witness,b"must survive").unwrap();
            store.uninstall(app,true).unwrap();
            windows_integration::unregister(store.root(),app).unwrap();
            assert!(store.executable(app).is_err());
            assert!(!windows_integration::verify_shortcut(store.root(),app).unwrap());
            assert_eq!(fs::read(witness).unwrap(),b"must survive");
            println!("PASS actual managed uninstall preserves unrelated file: {app}");
        }
        assert_eq!(fs::read(&project).unwrap(),b"synthetic project witness");
    }));
    for (app,_,_) in apps { let _=windows_integration::unregister(&root,app); }
    outcome.unwrap();
    let report=serde_json::json!({"actual_windows":true,"status":"passed","signed_index_sequence":index.sequence(),"qualified_payloads":{"bitmap":apps[0].2,"vector":apps[1].2},"native_visible_windows":true,"managed_shell":true,"hub_installer_signature_and_stage_verified":true,"managed_uninstall_preserves_data":true,"physical_gpu_qualified":false,"production_published":false});
    fs::write(PathBuf::from(env::var_os("ANIMYOU_MANAGED_REPORT").unwrap()),serde_json::to_vec_pretty(&report).unwrap()).unwrap();
}
