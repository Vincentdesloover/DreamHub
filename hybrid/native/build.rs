fn main() {
    println!("cargo:rerun-if-env-changed=ANIMYOU_RELEASE_PUBLIC_KEY_HEX");
    tauri_build::build()
}
