// Real standalone Windows x64 process, used only inside qualification.
fn main() {
    println!(
        "{}",
        option_env!("ANIMYOU_TEST_VERSION").expect("qualification version")
    );
}
