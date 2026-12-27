//! Desktop sidecar: data-dir resolution and the gateway spawn command.
//!
//! Two responsibilities, deliberately kept together so there is exactly ONE
//! computation of the data directory:
//!
//! 1. [`data_dir`] resolves the backend data directory — `CHESS_COACH_DATA_DIR`
//!    if set, else the per-platform default. The GUI uses it to find the
//!    connection descriptor; the spawn command passes it to the child as
//!    `CHESS_COACH_DATA_DIR`, so both sides agree by construction.
//!
//! 2. [`spawn_backend`] launches the bundled `chess-coach-gateway` sidecar.
//!    The child is pinned to loopback (`CHESS_COACH_HOST=127.0.0.1`) unless
//!    the caller already set `CHESS_COACH_HOST` — the gateway's default
//!    bind (`0.0.0.0`) is for Docker and triggers a Windows Firewall prompt
//!    in a desktop install.
//!
//! Protocol note (`specs/v1.0/chess-coach-protocol-v1.md` §1.5, "No Co-process
//! Coupling"): the protocol does NOT require either side to spawn or supervise
//! the other. Spawning is a convenience — the GUI must keep working against an
//! already-running backend, which it does via the descriptor re-read.

use std::path::PathBuf;
use std::process::{Command, Stdio};

use serde::Serialize;
use specta::Type;
use tauri::Manager;

#[cfg(target_os = "windows")]
use std::os::windows::process::CommandExt;

/// The environment variable the Python gateway reads to locate its data dir.
///
/// The gateway uses `SettingsConfigDict(env_prefix="CHESS_COACH_")`, so this is
/// the exact variable that overrides its `data_dir` setting.
pub const DATA_DIR_ENV: &str = "CHESS_COACH_DATA_DIR";

/// The environment variable the Python gateway reads for the address it binds.
///
/// Like [`DATA_DIR_ENV`], the gateway's `SettingsConfigDict(env_prefix =
/// "CHESS_COACH_")` maps `CHESS_COACH_HOST` onto its `host` setting. That
/// setting defaults to `0.0.0.0` — right for Docker, wrong for a desktop
/// install: it exposes the API on the LAN and makes Windows Firewall prompt
/// the tester. The spawned sidecar is pinned to loopback unless the user set
/// `CHESS_COACH_HOST` themselves.
pub const HOST_ENV: &str = "CHESS_COACH_HOST";

/// The address a desktop-spawned sidecar binds when the user set no
/// `CHESS_COACH_HOST` of their own.
pub const LOOPBACK_HOST: &str = "127.0.0.1";

/// The sidecar executable's base name, without the platform target triple.
///
/// The Tauri `externalBin` convention is `<name>-<target-triple>`; the bare
/// `<name>` is what the Python packaging produces.
pub const SIDECAR_BIN_NAME: &str = "chess-coach-gateway";

/// The connection-descriptor file name, relative to `<data_dir>/runtime/`.
pub const DESCRIPTOR_FILE: &str = "backend.json";

/// Resolve the backend data directory.
///
/// Precedence:
/// 1. `CHESS_COACH_DATA_DIR` (also honoured by the Python gateway).
/// 2. The per-platform default, matching `services/chess_coach/gateway/config.py`:
///    - Linux: `~/.local/share/chess-coach`
///    - macOS: `~/Library/Application Support/chess-coach`
///    - Windows: `~/AppData/Local/chess-coach`
///
/// The GUI MUST be able to override this directory (protocol §1.4), which is
/// why the env override comes first.
///
/// The override is applied **exactly as the gateway applies it**: any value
/// present in the environment is used verbatim, including an empty string and
/// surrounding whitespace. `pydantic-settings` does not ignore empty values
/// (`env_ignore_empty` defaults to false) and does not trim, so an empty
/// override makes the gateway resolve to the current directory. Treating an
/// empty value as "unset" here would point the GUI at a different directory
/// than the gateway writes to — the exact divergence this resolver exists to
/// prevent.
pub fn data_dir() -> Option<PathBuf> {
    if let Some(raw) = std::env::var_os(DATA_DIR_ENV) {
        return Some(PathBuf::from(raw));
    }
    default_data_dir()
}

/// The per-platform default data directory.
///
/// `None` when the home directory cannot be resolved — see [`home_dir`].
fn default_data_dir() -> Option<PathBuf> {
    let home = home_dir()?;
    Some(if cfg!(target_os = "windows") {
        home.join("AppData").join("Local").join("chess-coach")
    } else if cfg!(target_os = "macos") {
        home.join("Library")
            .join("Application Support")
            .join("chess-coach")
    } else {
        home.join(".local").join("share").join("chess-coach")
    })
}

/// The user's home directory.
///
/// This mirrors CPython's `os.path.expanduser("~")`, which the gateway uses
/// via `pathlib.Path.home()`. The two platforms differ, and mirroring the
/// wrong one would point the GUI at a different data directory than the
/// gateway writes to:
///
/// * **Windows** (`ntpath.expanduser`): `USERPROFILE`; else `HOMEDRIVE` +
///   `HOMEPATH`; else the path is left unexpanded. `HOME` is **never**
///   consulted.
/// * **POSIX** (`posixpath.expanduser`): `HOME`; else the password database.
///
/// When the home directory cannot be resolved the result is `None` rather
/// than a fallback. Python leaves `~` unexpanded in that case, so the
/// gateway would fail to start rather than silently use the current
/// directory; resolving to `"."` here would instead point the GUI at a
/// relative path under whatever the app's working directory happens to be.
fn home_dir() -> Option<PathBuf> {
    if cfg!(target_os = "windows") {
        windows_home_dir(
            std::env::var_os("USERPROFILE"),
            std::env::var_os("HOMEDRIVE"),
            std::env::var_os("HOMEPATH"),
        )
    } else {
        std::env::var_os("HOME").map(PathBuf::from)
    }
}

/// The Windows home directory, as `ntpath.expanduser` resolves it.
///
/// Split out from [`home_dir`] so the Windows branch is testable on any
/// host: a `cfg!(target_os)` branch is never exercised by a test running on
/// another platform.
///
/// * `userprofile` — `USERPROFILE`; used verbatim when present.
/// * `homedrive` + `homedpath` — the fallback pair; joined the way
///   `ntpath.join` joins them, so `HOMEDRIVE="C:"` with `HOMEPATH="\Users\me"`
///   yields `C:\Users\me`.
/// * neither — `None`, which is what `ntpath.expanduser` signals by leaving
///   the path unexpanded.
fn windows_home_dir(
    userprofile: Option<std::ffi::OsString>,
    homedrive: Option<std::ffi::OsString>,
    homedpath: Option<std::ffi::OsString>,
) -> Option<PathBuf> {
    if let Some(profile) = userprofile {
        return Some(PathBuf::from(profile));
    }
    let homedpath = homedpath?;
    match homedrive {
        // `ntpath.join` ignores an empty drive: the path is still rooted.
        Some(drive) if !drive.is_empty() => {
            // `ntpath.join("C:", "\\Users\\bob")` -> `C:\\Users\\bob`.
            let mut joined = PathBuf::from(drive);
            joined.push(&*homedpath);
            Some(joined)
        }
        _ => Some(PathBuf::from(homedpath)),
    }
}

/// The resolved descriptor path, as the GUI's JS layer needs it.
///
/// Exposed to JS so the frontend reads the descriptor from exactly the
/// directory the child was told to use.
#[derive(Debug, Clone, Serialize, Type)]
#[serde(rename_all = "camelCase")]
pub struct BackendPaths {
    /// The resolved backend data directory.
    pub data_dir: String,
    /// The connection-descriptor path inside that directory.
    pub descriptor_path: String,
}

/// Return the resolved data directory and descriptor path to the JS layer.
#[tauri::command]
#[specta::specta]
pub fn backend_paths() -> Result<BackendPaths, String> {
    let dir = data_dir().ok_or_else(|| {
        "the home directory could not be resolved, so the backend data directory is unknown; \
         set CHESS_COACH_DATA_DIR to choose it explicitly"
            .to_string()
    })?;
    Ok(BackendPaths {
        descriptor_path: dir
            .join("runtime")
            .join(DESCRIPTOR_FILE)
            .to_string_lossy()
            .to_string(),
        data_dir: dir.to_string_lossy().to_string(),
    })
}

/// Read the connection descriptor and hand its contents to the JS layer.
///
/// The read happens here, in Rust, rather than through the `fs` plugin's
/// `read_text_file`.
///
/// That plugin command is gated by the Tauri capability scope. The gateway's
/// data directory is reachable through the `**` grant in the capability file
/// only because a bare `**` reaches the glob matcher as a wildcard that
/// matches every path; the read here does not depend on that grant at all.
///
/// It also uses the same resolved path the spawn tells the child to write
/// to, so the path the GUI reads and the path the child writes cannot
/// disagree.
///
/// Returns `Ok(None)` when the descriptor does not exist yet — that is the
/// normal state when no backend is running, and the caller treats it the same
/// way it treated a failed read before.
#[tauri::command]
#[specta::specta]
pub fn read_backend_descriptor() -> Result<Option<String>, String> {
    let dir = data_dir().ok_or_else(|| {
        "the home directory could not be resolved, so the backend descriptor path is unknown; \
         set CHESS_COACH_DATA_DIR to choose it explicitly"
            .to_string()
    })?;
    let path = dir.join("runtime").join(DESCRIPTOR_FILE);
    match std::fs::read_to_string(&path) {
        Ok(contents) => Ok(Some(contents)),
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => Ok(None),
        Err(e) => Err(format!(
            "cannot read the backend descriptor at {}: {e}",
            path.display()
        )),
    }
}

/// Locate the bundled sidecar executable.
///
/// Tauri v2's `copy_binaries` places the `externalBin` payload **next to the
/// app executable**, with the target triple stripped from its name — so the
/// current-exe directory is the primary location in BOTH the bundle and the
/// development layout. The resource dir is searched second, because in a
/// development build it resolves to the crate's resource directory, which
/// does not hold the payload.
///
/// Both names are tried in each root: the triple-suffixed name is what the
/// build produces, the bare name is what the bundle ends up with.
fn sidecar_path(app_handle: &tauri::AppHandle) -> Option<PathBuf> {
    let exe_suffix = if cfg!(target_os = "windows") {
        ".exe"
    } else {
        ""
    };
    let bare = format!("{SIDECAR_BIN_NAME}{exe_suffix}");
    let triple = format!("{SIDECAR_BIN_NAME}-{}{exe_suffix}", target_triple());

    let mut roots: Vec<PathBuf> = Vec::new();
    // The app executable's own directory comes FIRST: that is where
    // `copy_binaries` puts the payload, in the bundle and in development alike.
    if let Ok(exe) = std::env::current_exe() {
        if let Some(parent) = exe.parent() {
            roots.push(parent.to_path_buf());
        }
    }
    // The resource dir is the fallback for an installed layout whose
    // executable directory is not writable or does not hold the payload.
    if let Ok(dir) = app_handle.path().resource_dir() {
        if !roots.contains(&dir) {
            roots.push(dir);
        }
    }

    for root in roots {
        for candidate in [root.join(&triple), root.join(&bare)] {
            if candidate.is_file() {
                return Some(candidate);
            }
        }
    }
    None
}

/// The Rust target triple, as Tauri names `externalBin` payloads.
///
/// Tauri's build script exports the authoritative triple as
/// `TAURI_ENV_TARGET_TRIPLE`; using it rather than a hand-written mapping
/// keeps the lookup correct on triples this file does not enumerate (musl
/// targets, custom toolchains).
fn target_triple() -> &'static str {
    env!("TAURI_ENV_TARGET_TRIPLE")
}

/// The `CHESS_COACH_HOST` value to hand the spawned sidecar, or `None` to
/// leave the inherited environment alone.
///
/// `Command` inherits the parent environment, so an explicit override the
/// user set reaches the child without this function touching it. Only when
/// nothing is set do we pin loopback: the gateway's own default (`0.0.0.0`)
/// is for Docker, and a desktop tester is not running Docker.
fn child_host_override() -> Option<&'static str> {
    if std::env::var_os(HOST_ENV).is_some() {
        None
    } else {
        Some(LOOPBACK_HOST)
    }
}

/// Launch the bundled backend sidecar.
///
/// The child's stdout and stderr are redirected to
/// `<data_dir>/runtime/sidecar.log` (the gateway logs to stderr only, so
/// there is no log file of its own). The child is told which data directory
/// to use, so the descriptor it writes lands where the GUI looks for it.
///
/// This is a convenience only: the GUI also works against a backend that was
/// started by other means (protocol §1.5).
#[tauri::command]
#[specta::specta]
pub fn spawn_backend(app_handle: tauri::AppHandle) -> Result<u32, String> {
    let exe = sidecar_path(&app_handle).ok_or_else(|| {
        format!(
            "the bundled '{SIDECAR_BIN_NAME}' sidecar was not found; the desktop app \
             can still connect to a backend started separately"
        )
    })?;

    let dir = data_dir().ok_or_else(|| {
        "the home directory could not be resolved, so the backend data directory is unknown; \
         set CHESS_COACH_DATA_DIR to choose it explicitly"
            .to_string()
    })?;
    std::fs::create_dir_all(dir.join("runtime"))
        .map_err(|e| format!("cannot create the backend runtime directory: {e}"))?;

    // The child's output is captured to a log file next to the descriptor.
    //
    // Discarding it entirely (Stdio::null) makes a sidecar that dies during
    // startup completely invisible: the GUI sees the process was created,
    // waits, and finds no descriptor - with nothing to explain why. The
    // log file gives both the user and the maintainer something to read.
    let log_path = dir.join("runtime").join("sidecar.log");
    let log_file = std::fs::OpenOptions::new()
        .create(true)
        .append(true)
        .open(&log_path)
        .map_err(|e| format!("cannot open the sidecar log at {}: {e}", log_path.display()))?;
    let stderr_file = log_file
        .try_clone()
        .map_err(|e| format!("cannot duplicate the sidecar log handle: {e}"))?;

    let mut command = Command::new(&exe);
    if let Some(host) = child_host_override() {
        command.env(HOST_ENV, host);
    }
    command
        .env(DATA_DIR_ENV, &dir)
        .stdin(Stdio::null())
        .stdout(Stdio::from(log_file))
        .stderr(Stdio::from(stderr_file));
    #[cfg(target_os = "windows")]
    {
        // Hide the console window; precedent: src/engine/process.rs.
        command.creation_flags(crate::engine::CREATE_NO_WINDOW);
    }

    let child = command
        .spawn()
        .map_err(|e| format!("cannot spawn the backend sidecar: {e}"))?;
    Ok(child.id())
}

/// Whether a bundled sidecar is present, for the GUI to decide whether to
/// offer a "start the backend" affordance.
#[tauri::command]
#[specta::specta]
pub fn sidecar_available(app_handle: tauri::AppHandle) -> bool {
    sidecar_path(&app_handle).is_some()
}

#[cfg(test)]
mod tests {
    use super::*;

    /// Serialises the tests that mutate the process-global data-dir override.
    static ENV_LOCK: std::sync::Mutex<()> = std::sync::Mutex::new(());

    /// Run a closure with `CHESS_COACH_DATA_DIR` set to `value`, then restore
    /// the previous value.
    ///
    /// The override is process-global, so the tests that use it must not run
    /// concurrently — hence a mutex rather than plain `set_var`. The previous
    /// value is always restored: leaving the variable set (or unset) would
    /// leak into every other test in this binary.
    fn with_data_dir<T>(value: &std::path::Path, body: impl FnOnce(&std::path::Path) -> T) -> T {
        let _guard = ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let previous = std::env::var_os(DATA_DIR_ENV);
        std::env::set_var(DATA_DIR_ENV, value);
        let result = body(value);
        match previous {
            Some(value) => std::env::set_var(DATA_DIR_ENV, value),
            None => std::env::remove_var(DATA_DIR_ENV),
        }
        result
    }

    /// Run a closure with `CHESS_COACH_HOST` set to `value` (`None` = unset),
    /// then restore the previous value — the override is process-global.
    fn with_host<T>(value: Option<&str>, body: impl FnOnce() -> T) -> T {
        let _guard = ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let previous = std::env::var_os(HOST_ENV);
        match value {
            Some(v) => std::env::set_var(HOST_ENV, v),
            None => std::env::remove_var(HOST_ENV),
        }
        let result = body();
        match previous {
            Some(v) => std::env::set_var(HOST_ENV, v),
            None => std::env::remove_var(HOST_ENV),
        }
        result
    }

    #[test]
    fn the_spawned_sidecar_binds_loopback_by_default() {
        with_host(None, || {
            assert_eq!(child_host_override(), Some(LOOPBACK_HOST));
            assert_eq!(LOOPBACK_HOST, "127.0.0.1");
        });
    }

    #[test]
    fn an_explicit_host_override_is_respected() {
        // Command inherits the parent env: when the user chose a host, the
        // spawn must not overwrite it, so no override is applied.
        with_host(Some("0.0.0.0"), || {
            assert_eq!(child_host_override(), None);
        });
        with_host(Some("192.168.1.20"), || {
            assert_eq!(child_host_override(), None);
        });
    }

    #[test]
    fn data_dir_honours_the_env_override() {
        let tmp = std::env::temp_dir().join("chess-coach-sidecar-test");
        with_data_dir(&tmp, |_| {
            assert_eq!(data_dir().as_deref(), Some(tmp.as_path()))
        });
    }

    #[test]
    fn an_empty_override_is_used_verbatim_like_the_gateway() {
        // `pydantic-settings` does not ignore an empty env value, so the
        // gateway resolves it to the current directory. The GUI must agree,
        // or it would read a different directory than the gateway writes to.
        with_data_dir(std::path::Path::new(""), |_| {
            assert_eq!(data_dir(), Some(std::path::PathBuf::from("")));
        });
    }

    #[test]
    fn an_override_is_not_trimmed() {
        // The gateway does not trim the value either.
        with_data_dir(std::path::Path::new("  /tmp/spaced  "), |_| {
            assert_eq!(
                data_dir(),
                Some(std::path::PathBuf::from("  /tmp/spaced  "))
            );
        });
    }

    #[test]
    fn data_dir_falls_back_to_the_platform_default() {
        let _guard = ENV_LOCK.lock().unwrap_or_else(|e| e.into_inner());
        let previous = std::env::var_os(DATA_DIR_ENV);
        std::env::remove_var(DATA_DIR_ENV);
        let resolved = data_dir().expect("the home directory resolves on this host");
        match previous {
            Some(value) => std::env::set_var(DATA_DIR_ENV, value),
            None => std::env::remove_var(DATA_DIR_ENV),
        }

        // The full per-platform suffix is asserted, not just the leaf: a
        // partial check would pass for the wrong platform's default.
        if cfg!(target_os = "windows") {
            assert!(
                resolved.ends_with(r"AppData\Local\chess-coach"),
                "{resolved:?}"
            );
        } else if cfg!(target_os = "macos") {
            assert!(
                resolved.ends_with(r"Library\Application Support\chess-coach"),
                "{resolved:?}"
            );
        } else {
            assert!(
                resolved.ends_with(r".local\share\chess-coach"),
                "{resolved:?}"
            );
        }
    }

    #[test]
    fn the_descriptor_path_sits_under_the_runtime_dir() {
        let tmp = std::env::temp_dir().join("chess-coach-sidecar-test-2");
        with_data_dir(&tmp, |_| {
            let dir = data_dir().expect("the override resolves");
            assert_eq!(dir.join("runtime").join(DESCRIPTOR_FILE), {
                tmp.join("runtime").join(DESCRIPTOR_FILE)
            });
        });
    }

    #[test]
    fn the_descriptor_read_reports_absence_rather_than_failing() {
        with_data_dir(
            &std::env::temp_dir().join("chess-coach-sidecar-test-absent"),
            |tmp| {
                let _ = std::fs::remove_dir_all(tmp.join("runtime"));
                // No descriptor has been written here: that is the normal state
                // when no backend is running, and it must not be an error.
                assert_eq!(read_backend_descriptor().unwrap(), None);
            },
        );
    }

    #[test]
    fn the_descriptor_read_returns_the_written_contents() {
        // The temp dir is created INSIDE the lock: a concurrent test in this
        // process (or a second `cargo test` run) must not observe it.
        with_data_dir(
            &std::env::temp_dir().join("chess-coach-sidecar-test-present"),
            |tmp| {
                let runtime = tmp.join("runtime");
                std::fs::create_dir_all(&runtime).expect("the runtime dir is creatable");
                std::fs::write(runtime.join(DESCRIPTOR_FILE), "{\"host\":\"127.0.0.1\"}")
                    .expect("the descriptor is writable");
                let contents = read_backend_descriptor().unwrap();
                assert_eq!(contents.as_deref(), Some("{\"host\":\"127.0.0.1\"}"));
                let _ = std::fs::remove_dir_all(tmp);
            },
        );
    }

    /// The Windows home lookup must mirror CPython's `ntpath.expanduser`.
    ///
    /// These cases were measured against CPython's `ntpath.expanduser`:
    /// `USERPROFILE` is used verbatim; otherwise `HOMEDRIVE` + `HOMEPATH` are
    /// joined; `HOME` is never consulted on Windows; and when none of them is
    /// set the path is left unexpanded (signalled here by `None`).
    ///
    /// The function is split out of `home_dir` so this branch is testable on
    /// a host that is not Windows.
    #[test]
    fn the_windows_home_lookup_mirrors_ntpath_expanduser() {
        let s = |v: &str| Some(std::ffi::OsString::from(v));

        // USERPROFILE is used verbatim.
        assert_eq!(
            windows_home_dir(s(r"C:\Users\alice"), s("C:"), s(r"\Users\bob")),
            Some(PathBuf::from(r"C:\Users\alice"))
        );

        // Otherwise HOMEDRIVE + HOMEPATH are joined.
        assert_eq!(
            windows_home_dir(None, s("C:"), s(r"\Users\bob")),
            Some(PathBuf::from(r"C:\Users\bob"))
        );

        // HOMEPATH without a drive is rooted but drive-less.
        assert_eq!(
            windows_home_dir(None, None, s(r"\Users\bob")),
            Some(PathBuf::from(r"\Users\bob"))
        );

        // HOME is NEVER consulted on Windows: it must not change the result.
        // (CPython measures the same: with HOME set and HOMEDRIVE/HOMEPATH
        // set, `expanduser` returns the HOMEDRIVE+HOMEPATH join.)
        assert_eq!(
            windows_home_dir(None, s("C:"), s(r"\Users\carol")),
            Some(PathBuf::from(r"C:\Users\carol"))
        );

        // Nothing set: CPython leaves the path unexpanded, so there is no
        // home directory to resolve.
        assert_eq!(windows_home_dir(None, None, None), None);
    }

    #[test]
    fn the_target_triple_matches_the_host() {
        let triple = target_triple();
        assert!(!triple.is_empty());
        if cfg!(target_os = "windows") {
            assert!(triple.ends_with("pc-windows-msvc"), "{triple}");
        } else if cfg!(target_os = "macos") {
            assert!(triple.ends_with("apple-darwin"), "{triple}");
        } else {
            assert!(triple.contains("linux"), "{triple}");
        }
    }
}
