# The `rich` observation for pikapro (Rust sources)

`vendor/` is not tracked, so the Rust change lives here. It applies to the pikapro checkout in `vendor/pikapro/repo` (0.3.0, Rust 1.94.1 from its `rust-toolchain.toml`):

1. copy `rich.rs` and `rich_tests.rs` to `vendor/pikapro/repo/crates/pikapro-rl/src/encode/`
2. `git apply register.patch` inside `vendor/pikapro/repo` (adds `pub mod rich; pub use rich::Rich;` and the `mod rich_tests;` test module in `encode/mod.rs`, and the `"rich"` observation name in `crates/pikapro-py/src/rl.rs`)
3. tests: `cargo test -p pikapro-rl` (114 tests: 106 existing + 8 new, one of them a negative control)
4. the Python extension, without maturin: `cargo build -p pikapro-py --profile release-py --features python,pyo3/abi3-py310`, then copy `target/release-py/pikapro_py.dll` over `<venv>/Lib/site-packages/pikapro/_pikapro.pyd` (keep the original as `_pikapro.pyd.orig`).

Then `DBL_OBS=rich` makes the doubles scripts use the new observation (6,819 values; `dbl_common.OBS` reads the size from the engine).
