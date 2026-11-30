mod process;
mod types;
mod uci;

pub use process::{BaseEngine, EngineLog, EngineReader};
// `CREATE_NO_WINDOW` is itself `#[cfg(target_os = "windows")]` in
// `process.rs`, so this re-export must carry the same gate — an ungated
// re-export would name a non-existent item on Linux/macOS and break the
// crate's build on every non-Windows target.
#[cfg(target_os = "windows")]
pub use process::CREATE_NO_WINDOW;
pub use types::*;
pub use uci::*;
