# The `rich` observation for pikapro (Rust sources)

`vendor/` is not tracked, so the Rust change lives here. It applies to the pikapro checkout in `vendor/pikapro/repo` (0.3.0, Rust 1.94.1 from its `rust-toolchain.toml`):

1. copy `rich.rs` and `rich_tests.rs` to `vendor/pikapro/repo/crates/pikapro-rl/src/encode/`
2. `git apply register.patch` inside `vendor/pikapro/repo` (adds `pub mod rich; pub use rich::Rich;` and the `mod rich_tests;` test module in `encode/mod.rs`, and the `"rich"` observation name in `crates/pikapro-py/src/rl.rs`)
3. tests: `cargo test -p pikapro-rl` (114 tests with `rich` alone: 106 existing + 8 new, one of them a negative control; 118 with `richer`)
4. the Python extension, without maturin: `cargo build -p pikapro-py --profile release-py --features python,pyo3/abi3-py310`, then copy `target/release-py/pikapro_py.dll` over `<venv>/Lib/site-packages/pikapro/_pikapro.pyd` (keep the original as `_pikapro.pyd.orig`).

Then `DBL_OBS=rich` makes the doubles scripts use the new observation (6,819 values; `dbl_common.OBS` reads the size from the engine).

## The `richer` observation (2026-12-29)

`rich.rs` now also holds `Richer` = the `rich` block + 900 extra values (7,719 in all; `register.patch` registers it as `"richer"`; 118 tests in `pikapro-rl`): identity tokens (species, item, ability, 4 moves for each of the 12 rows, ids from the engine's dex, read as int columns at 6,819..6,903; the net embeds them), KO risk of each own active, what each benched Pokemon would take from / deal to the foe's actives and whether it moves first, how much each own Pokemon matters against what the foe still has (including preview-seen unsent ones), and usage-weighted likely moves/items of each foe (from `PIKAPRO_USAGE`, a text file written by `export_usage.py`; when the variable is unset those blocks are zeros). Only the public record and the player's own request are read (tests: hidden opponent info cannot change the input; foe identity is zero before it is public).
