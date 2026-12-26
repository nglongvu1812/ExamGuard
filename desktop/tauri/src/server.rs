//! The Python server as a child process: its JSON events, and how often it may be restarted.

use std::collections::VecDeque;
use std::path::Path;
use std::process::Command;
use std::time::{Duration, Instant};

#[derive(Debug, PartialEq, Eq, Clone, Copy)]
pub enum ServerEvent {
    /// About to back up and upgrade the database, which may take a while.
    Starting,
    Ready { admin_port: u16, student_port: u16 },
    DataDirInUse,
    Busy(bool),
    WaitingForPort(u16),
    /// A new version is ready and takes this one's place as soon as the app is gone.
    QuitForUpdate,
}

/// One stdout line of `launcher.py --app`; anything else (noise, unknown events) is ignored.
pub fn parse_event(line: &str) -> Option<ServerEvent> {
    let value: serde_json::Value = serde_json::from_str(line.trim()).ok()?;
    let port = |key: &str| value.get(key)?.as_u64().and_then(|n| u16::try_from(n).ok());
    match value.get("event")?.as_str()? {
        "starting" => Some(ServerEvent::Starting),
        "data_dir_in_use" => Some(ServerEvent::DataDirInUse),
        "ready" => Some(ServerEvent::Ready {
            admin_port: port("admin_port")?,
            student_port: port("student_port")?,
        }),
        "quit_for_update" => Some(ServerEvent::QuitForUpdate),
        "busy" => Some(ServerEvent::Busy(value.get("busy")?.as_bool()?)),
        "waiting_for_port" => Some(ServerEvent::WaitingForPort(port("port")?)),
        _ => None,
    }
}

/// Allows at most `max` restarts inside any `window`.
pub struct RestartBudget {
    max: usize,
    window: Duration,
    recent: VecDeque<Instant>,
}

impl RestartBudget {
    pub fn new(max: usize, window: Duration) -> Self {
        Self {
            max,
            window,
            recent: VecDeque::new(),
        }
    }

    pub fn allow(&mut self, now: Instant) -> bool {
        while self
            .recent
            .front()
            .is_some_and(|t| now.duration_since(*t) >= self.window)
        {
            self.recent.pop_front();
        }
        if self.recent.len() >= self.max {
            return false;
        }
        self.recent.push_back(now);
        true
    }
}

/// The packaged server in ExamGuard.app or next to ExamGuard.exe, or (from a source checkout) the Python launcher.
pub fn server_command(resources: &Path) -> Command {
    let packaged = resources
        .join("examguard-server")
        .join(format!("examguard-server{}", std::env::consts::EXE_SUFFIX));
    let mut cmd = if packaged.is_file() {
        Command::new(packaged)
    } else {
        let repo = Path::new(env!("CARGO_MANIFEST_DIR")).join("../..");
        let python = if cfg!(windows) { "Scripts/python.exe" } else { "bin/python" };
        let mut cmd = Command::new(repo.join("backend/.venv").join(python));
        cmd.arg(repo.join("desktop/launcher.py"));
        cmd
    };
    hide_console(&mut cmd);
    cmd
}

/// The server is a console program; on Windows it would open a black window of its own.
fn hide_console(_cmd: &mut Command) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        _cmd.creation_flags(CREATE_NO_WINDOW);
    }
}

/// What a version that updates itself asks of the new ExamGuard.exe. ExamGuard 1.0.0 was the server itself, so
/// these have to go on working under this name. Returns the exit code, or None to open the window as usual.
#[cfg(windows)]
pub fn run_for_updater(resources: &Path, args: &[std::ffi::OsString]) -> Option<i32> {
    let first = args.first()?.to_str()?;
    if first != "--version" && first != "--finish-update" {
        return None;
    }
    let mut cmd = server_command(resources);
    cmd.args(args).stdin(std::process::Stdio::null());
    if first == "--finish-update" {
        // It replaces this very program, so it has to go on alone, and there is no window to print to.
        cmd.stdout(std::process::Stdio::null()).stderr(std::process::Stdio::null());
        return Some(if cmd.spawn().is_ok() { 0 } else { 1 });
    }
    Some(cmd.status().ok().and_then(|s| s.code()).unwrap_or(1))
}

/// Without WebView2 there is no window: the server then opens the teacher page in the browser, as in 1.0.
#[cfg(windows)]
pub fn open_in_browser(resources: &Path, data_dir: &Path) -> std::io::Result<()> {
    use std::os::windows::process::CommandExt;
    const CREATE_NEW_CONSOLE: u32 = 0x0000_0010;
    let mut cmd = server_command(resources);
    cmd.arg("--data-dir").arg(data_dir).creation_flags(CREATE_NEW_CONSOLE);
    cmd.spawn().map(|_| ())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parses_ready_busy_waiting() {
        assert_eq!(
            parse_event(r#"{"event": "ready", "admin_port": 51234, "student_port": 8000}"#),
            Some(ServerEvent::Ready {
                admin_port: 51234,
                student_port: 8000
            })
        );
        assert_eq!(
            parse_event(r#"{"event": "busy", "busy": true}"#),
            Some(ServerEvent::Busy(true))
        );
        assert_eq!(
            parse_event("{\"event\": \"busy\", \"busy\": false}\n"),
            Some(ServerEvent::Busy(false))
        );
        assert_eq!(
            parse_event(r#"{"event": "waiting_for_port", "port": 8000}"#),
            Some(ServerEvent::WaitingForPort(8000))
        );
        assert_eq!(parse_event(r#"{"event": "starting"}"#), Some(ServerEvent::Starting));
        assert_eq!(parse_event(r#"{"event": "quit_for_update"}"#), Some(ServerEvent::QuitForUpdate));
        assert_eq!(parse_event(r#"{"event": "data_dir_in_use"}"#), Some(ServerEvent::DataDirInUse));
    }

    #[test]
    fn ignores_noise() {
        for line in [
            "",
            "ExamGuard đang chạy",
            r#"{"event": "ready", "admin_port": 1}"#,
            r#"{"event": "ready", "admin_port": -1, "student_port": 8000}"#,
            r#"{"event": "ready", "admin_port": 70000, "student_port": 8000}"#,
            r#"{"event": "busy", "busy": "yes"}"#,
            r#"{"event": "launch"}"#,
            r#"[1, 2]"#,
        ] {
            assert_eq!(parse_event(line), None, "{line}");
        }
    }

    #[test]
    fn three_restarts_in_five_minutes_then_stop() {
        let window = Duration::from_secs(300);
        let mut budget = RestartBudget::new(3, window);
        let t0 = Instant::now();
        assert!(budget.allow(t0));
        assert!(budget.allow(t0 + Duration::from_secs(60)));
        assert!(budget.allow(t0 + Duration::from_secs(120)));
        assert!(!budget.allow(t0 + Duration::from_secs(180)));
        // Five minutes after the first restart it counts no more.
        assert!(budget.allow(t0 + Duration::from_secs(301)));
        assert!(!budget.allow(t0 + Duration::from_secs(302)));
        // Crashes far apart never add up.
        let mut spread = RestartBudget::new(3, window);
        for i in 0..10 {
            assert!(spread.allow(t0 + Duration::from_secs(400 * i)));
        }
    }
}
