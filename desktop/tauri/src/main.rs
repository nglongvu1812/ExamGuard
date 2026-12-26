#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

mod paths;
mod server;

use std::collections::HashMap;
use std::io::{BufRead, BufReader, Write};
use std::path::{Path, PathBuf};
use std::process::{Child, ChildStdin, Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::sync::mpsc::{self, RecvTimeoutError};
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

use server::{parse_event, server_command, RestartBudget, ServerEvent};
#[cfg(target_os = "macos")]
use tauri::menu::{Menu, MenuItem};
use tauri::webview::DownloadEvent;
use tauri::{
    AppHandle, Manager, RunEvent, Url, WebviewUrl, WebviewWindow, WebviewWindowBuilder, WindowEvent,
};
#[cfg(not(windows))]
use tauri_plugin_dialog::MessageDialogResult;
use tauri_plugin_dialog::{DialogExt, MessageDialogButtons, MessageDialogKind};

const READY_TIMEOUT: Duration = Duration::from_secs(30);
const UPGRADE_TIMEOUT: Duration = Duration::from_secs(300);
const STOP_TIMEOUT: Duration = Duration::from_secs(10);

#[derive(Default)]
struct Shared {
    busy: AtomicBool,
    quitting: AtomicBool,
    asking: AtomicBool,
    admin_port: Mutex<Option<u16>>,
    /// Closing the server's stdin is how it is told to stop.
    stdin: Mutex<Option<ChildStdin>>,
    child: Mutex<Option<Child>>,
    downloads: Mutex<HashMap<String, PathBuf>>,
}

const NOT_WRITABLE: &str = if cfg!(windows) {
    "ExamGuard đang nằm trong một thư mục không ghi được. Hãy đóng app, chuyển cả thư mục ExamGuard sang chỗ khác, \
     ví dụ D:\\ExamGuard, rồi mở lại. Đừng để trong Program Files."
} else {
    "ExamGuard đang chạy từ một thư mục không ghi được. Hãy kéo ExamGuard.app sang thư mục khác, ví dụ thư mục nhà \
     của thầy/cô, rồi mở lại."
};
const NO_SERVER: &str = if cfg!(windows) {
    "ExamGuard chưa khởi động được máy chủ. Nếu thầy/cô mở app ngay trong tệp .zip thì hãy giải nén cả tệp ra một \
     thư mục rồi mở lại."
} else {
    "ExamGuard chưa khởi động được máy chủ."
};

/// Open a folder in Finder or File Explorer.
fn open_folder(dir: &Path) {
    let program = if cfg!(windows) { "explorer" } else { "open" };
    let _ = Command::new(program).arg(dir).spawn();
}

/// Show a saved file in its folder.
fn show_file(file: &Path) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        // Explorer wants the quotes around the path only, not around the whole argument.
        let _ = Command::new("explorer")
            .raw_arg(format!("/select,\"{}\"", file.display()))
            .spawn();
    }
    #[cfg(not(windows))]
    let _ = Command::new("open").arg("-R").arg(file).spawn();
}

/// The page shown until the server is ready. Its address differs between macOS and Windows.
fn is_loading_page(url: &Url) -> bool {
    url.scheme() == "tauri" || (cfg!(windows) && url.host_str() == Some("tauri.localhost"))
}

fn new_app_key() -> Result<String, getrandom::Error> {
    let mut bytes = [0u8; 32];
    getrandom::fill(&mut bytes)?;
    Ok(bytes.iter().map(|b| format!("{b:02x}")).collect())
}

fn fail(app: &AppHandle, shared: &Shared, message: &str, logs: Option<PathBuf>) {
    shared.quitting.store(true, Ordering::SeqCst);
    let app_for_exit = app.clone();
    let dialog = app
        .dialog()
        .message(message)
        .title("ExamGuard")
        .kind(MessageDialogKind::Error);
    let dialog = match logs {
        Some(_) => dialog.buttons(MessageDialogButtons::OkCancelCustom(
            "Mở thư mục nhật ký".into(),
            "Đóng".into(),
        )),
        None => dialog.buttons(MessageDialogButtons::OkCustom("Đóng".into())),
    };
    dialog.show(move |open_logs| {
        if let (true, Some(dir)) = (open_logs, logs) {
            open_folder(&dir);
        }
        app_for_exit.exit(1);
    });
}

fn stop_server(shared: &Shared) {
    shared.stdin.lock().unwrap().take(); // EOF: the server shuts down cleanly
    let Some(mut child) = shared.child.lock().unwrap().take() else {
        return;
    };
    let give_up = Instant::now() + STOP_TIMEOUT;
    while Instant::now() < give_up {
        if !matches!(child.try_wait(), Ok(None)) {
            return;
        }
        std::thread::sleep(Duration::from_millis(100));
    }
    let _ = child.kill();
    let _ = child.wait();
}

/// Start the server, show the teacher page when it is ready, restart it after a crash (3 times in 5 minutes).
fn supervise(app: AppHandle, shared: Arc<Shared>, data_dir: PathBuf, key: String) {
    let logs = data_dir.join("logs");
    let resources = app.path().resource_dir().unwrap_or_default();
    let mut budget = RestartBudget::new(3, Duration::from_secs(300));
    let mut first_start = true;
    loop {
        if !first_start && !budget.allow(Instant::now()) {
            let text = "Máy chủ ExamGuard dừng 3 lần trong 5 phút nên app không tự chạy lại nữa. \
                        Đáp án đã lưu vẫn còn trong thư mục dữ liệu.";
            return fail(&app, &shared, text, Some(logs));
        }
        first_start = false;
        let _ = std::fs::create_dir_all(&logs);
        let stderr = std::fs::OpenOptions::new()
            .create(true)
            .append(true)
            .open(logs.join("server-stderr.log"));
        let mut cmd = server_command(&resources);
        cmd.arg("--app")
            .arg("--data-dir")
            .arg(&data_dir)
            .stdin(Stdio::piped())
            .stdout(Stdio::piped())
            .stderr(stderr.map(Stdio::from).unwrap_or_else(|_| Stdio::null()));
        let mut child = match cmd.spawn() {
            Ok(child) => child,
            Err(_) => {
                return fail(&app, &shared, NO_SERVER, Some(logs));
            }
        };
        let mut stdin = child.stdin.take().expect("piped stdin");
        if writeln!(stdin, "{key}")
            .and_then(|_| stdin.flush())
            .is_err()
        {
            let _ = child.kill();
            let _ = child.wait();
            continue;
        }
        let stdout = child.stdout.take().expect("piped stdout");
        *shared.stdin.lock().unwrap() = Some(stdin);
        *shared.child.lock().unwrap() = Some(child);

        let (tx, rx) = mpsc::channel::<Option<ServerEvent>>();
        std::thread::spawn(move || {
            for line in BufReader::new(stdout).lines().map_while(Result::ok) {
                if let Some(event) = parse_event(&line) {
                    let _ = tx.send(Some(event));
                }
            }
            let _ = tx.send(None);
        });

        let mut deadline = Instant::now() + READY_TIMEOUT;
        let mut told_about_port = false;
        let mut ready = false;
        while !ready {
            match rx.recv_timeout(deadline.saturating_duration_since(Instant::now())) {
                Ok(Some(ServerEvent::Ready { admin_port, .. })) => {
                    *shared.admin_port.lock().unwrap() = Some(admin_port);
                    let url = format!("http://127.0.0.1:{admin_port}/#app-key={key}");
                    if let (Some(window), Ok(url)) =
                        (app.get_webview_window("main"), Url::parse(&url))
                    {
                        let _ = window.navigate(url);
                    }
                    ready = true;
                }
                Ok(Some(ServerEvent::WaitingForPort(port))) => {
                    deadline = Instant::now() + READY_TIMEOUT; // waiting for the port is not a failed start
                    if !told_about_port {
                        told_about_port = true;
                        let text = format!(
                            "Cổng {port} đang bị chương trình khác dùng. Học sinh đang làm bài cần đúng cổng \
                             này nên ExamGuard sẽ chờ. Hãy tắt chương trình đó."
                        );
                        app.dialog()
                            .message(text)
                            .title("ExamGuard")
                            .kind(MessageDialogKind::Warning)
                            .buttons(MessageDialogButtons::OkCustom("Đã hiểu".into()))
                            .show(|_| {});
                    }
                }
                Ok(Some(ServerEvent::Busy(busy))) => shared.busy.store(busy, Ordering::SeqCst),
                Ok(Some(ServerEvent::Starting)) => deadline = Instant::now() + UPGRADE_TIMEOUT,
                Ok(Some(ServerEvent::DataDirInUse)) => {
                    let text = "Một ExamGuard khác đang dùng thư mục dữ liệu này. Hãy đóng nó, rồi mở lại app.";
                    return fail(&app, &shared, text, None);
                }
                Ok(Some(ServerEvent::QuitForUpdate)) => {} // only ever sent after "ready"
                Ok(None) | Err(RecvTimeoutError::Disconnected) => break,
                Err(RecvTimeoutError::Timeout) => {
                    stop_server(&shared);
                    return fail(
                        &app,
                        &shared,
                        "ExamGuard chưa khởi động được vì máy chủ trả lời quá lâu.",
                        Some(logs),
                    );
                }
            }
        }
        if ready {
            for event in rx.iter() {
                match event {
                    Some(ServerEvent::Busy(busy)) => shared.busy.store(busy, Ordering::SeqCst),
                    Some(ServerEvent::QuitForUpdate) => {
                        shared.quitting.store(true, Ordering::SeqCst);
                        app.exit(0);
                    }
                    Some(_) => {}
                    None => break,
                }
            }
        }
        // stdout closed: the server stopped (or is stopping).
        if let Some(mut child) = shared.child.lock().unwrap().take() {
            let _ = child.wait();
        }
        shared.stdin.lock().unwrap().take();
        if shared.quitting.load(Ordering::SeqCst) {
            return;
        }
    }
}

const CLOSE_ANYWAY: &str = "Đóng ExamGuard";

fn bring_forward(window: &WebviewWindow) {
    let _ = window.unminimize();
    let _ = window.show();
    let _ = window.set_focus();
}

const EXAM_RUNNING: &str = "Đang có buổi thi";
const WHAT_CLOSING_DOES: &str =
    "Học sinh sẽ mất kết nối tới khi thầy/cô mở lại ExamGuard. Đáp án đã lưu vẫn còn nguyên.";
const STAY: &str = "Ở lại";

/// Asks without waiting; `then` learns whether the button that closes the app was pressed. Closing the question
/// itself, or a dialog that could not be shown, is not a yes.
#[cfg(not(windows))]
fn ask(app: &AppHandle, then: impl FnOnce(bool) + Send + 'static) {
    let mut dialog = app
        .dialog()
        .message(WHAT_CLOSING_DOES)
        .title(EXAM_RUNNING)
        .kind(MessageDialogKind::Warning)
        // The first button is the default one, so "Ở lại" comes first.
        .buttons(MessageDialogButtons::OkCancelCustom(STAY.into(), CLOSE_ANYWAY.into()));
    if let Some(window) = app.get_webview_window("main") {
        // Attached to the window: a free-standing alert can end up behind other apps.
        bring_forward(&window);
        dialog = dialog.parent(&window);
    }
    // From another thread, so the sheet opens after macOS is done with the close button. Opened
    // inside that press, an accessibility press (VoiceOver) also answered the sheet: "close".
    std::thread::spawn(move || {
        dialog.show_with_result(move |answer| {
            then(answer == MessageDialogResult::Custom(CLOSE_ANYWAY.into()))
        });
    });
}

/// Not through the plugin: on Windows it reports Esc, and a dialog that failed, as the second button.
#[cfg(windows)]
fn ask(app: &AppHandle, then: impl FnOnce(bool) + Send + 'static) {
    let window = app.get_webview_window("main");
    std::thread::spawn(move || {
        let mut dialog = rfd::MessageDialog::new()
            .set_title(EXAM_RUNNING)
            .set_description(WHAT_CLOSING_DOES)
            .set_level(rfd::MessageLevel::Warning)
            .set_buttons(rfd::MessageButtons::OkCancelCustom(STAY.into(), CLOSE_ANYWAY.into()));
        if let Some(window) = &window {
            bring_forward(window);
            dialog = dialog.set_parent(window);
        }
        then(dialog.show() == rfd::MessageDialogResult::Custom(CLOSE_ANYWAY.into()));
    });
}

fn ask_before_closing(app: &AppHandle, shared: &Arc<Shared>) {
    if shared.asking.swap(true, Ordering::SeqCst) {
        return; // already on screen
    }
    let app_for_exit = app.clone();
    let shared = shared.clone();
    ask(app, move |close| {
        shared.asking.store(false, Ordering::SeqCst);
        if close {
            shared.quitting.store(true, Ordering::SeqCst);
            app_for_exit.exit(0);
        }
    });
}

/// The stock Quit item ends the process with no event we can stop, so Cmd+Q gets our own item.
/// Dock > Quit and logging out still skip the question; the server is stopped cleanly either way.
#[cfg(target_os = "macos")]
fn menu_with_own_quit(app: &AppHandle) -> tauri::Result<Menu<tauri::Wry>> {
    let menu = Menu::default(app)?;
    if let Some(app_menu) = menu.items()?.first().and_then(|item| item.as_submenu()) {
        app_menu.remove_at(app_menu.items()?.len() - 1)?;
        app_menu.append(&MenuItem::with_id(app, "quit", "Thoát ExamGuard", true, Some("CmdOrCtrl+Q"))?)?;
    }
    Ok(menu)
}

/// Everything that happens on Windows before there is a window. Returns the exit code when nothing is left to do.
#[cfg(windows)]
fn before_the_window() -> Option<i32> {
    let exe = std::env::current_exe().ok()?;
    let home = exe.parent()?;
    let args: Vec<_> = std::env::args_os().skip(1).collect();
    if let Some(code) = server::run_for_updater(home, &args) {
        return Some(code);
    }
    if tauri::webview_version().is_ok() {
        return None;
    }
    let data_dir = paths::data_dir_for(&exe).ok()?;
    server::open_in_browser(home, &data_dir).ok().map(|_| 0)
}

fn main() {
    #[cfg(windows)]
    if let Some(code) = before_the_window() {
        std::process::exit(code);
    }

    let shared = Arc::new(Shared::default());
    let on_window = shared.clone();
    let on_run = shared.clone();

    let builder = tauri::Builder::default();
    // Windows gets no menu bar: closing the window is the way out there.
    #[cfg(target_os = "macos")]
    let on_menu = shared.clone();
    #[cfg(target_os = "macos")]
    let builder = builder.menu(menu_with_own_quit).on_menu_event(move |app, event| {
        if event.id() == "quit" {
            if on_menu.busy.load(Ordering::SeqCst) {
                ask_before_closing(app, &on_menu);
            } else {
                app.exit(0);
            }
        }
    });
    let app = builder
        // Opening ExamGuard again brings this window forward instead of a second server.
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                bring_forward(&window);
            }
        }))
        .plugin(tauri_plugin_dialog::init())
        .setup(move |app| {
            let nav = shared.clone();
            let dl = shared.clone();
            let dl_done = shared.clone();
            WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
                .title("ExamGuard")
                .inner_size(1280.0, 820.0)
                .min_inner_size(900.0, 600.0)
                .on_navigation(move |url| {
                    // Only our own loading page and this launch's teacher page; nothing from outside.
                    let admin = *nav.admin_port.lock().unwrap();
                    (is_loading_page(url) && admin.is_none())
                        || (url.scheme() == "http"
                            && url.host_str() == Some("127.0.0.1")
                            && admin.is_some()
                            && url.port() == admin)
                })
                .on_download(move |_webview, event| {
                    match event {
                        // wry already picks ~/Downloads/<name>, adding " (1)", " (2)"... when taken.
                        DownloadEvent::Requested { url, destination } => {
                            dl.downloads.lock().unwrap().insert(url.to_string(), destination.clone());
                        }
                        DownloadEvent::Finished { url, success, .. } => {
                            let saved = dl_done.downloads.lock().unwrap().remove(url.as_str());
                            if let (true, Some(path)) = (success, saved) {
                                show_file(&path);
                            }
                        }
                        _ => {}
                    }
                    true
                })
                .build()?;

            let handle = app.handle().clone();
            let exe = std::env::current_exe().unwrap_or_default();
            match paths::data_dir_for(&exe) {
                Ok(data_dir) => {
                    let key = new_app_key()?;
                    let shared = shared.clone();
                    std::thread::spawn(move || supervise(handle, shared, data_dir, key));
                }
                Err(_) => fail(&handle, &shared, NOT_WRITABLE, None),
            }
            Ok(())
        })
        .on_window_event(move |window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                if on_window.busy.load(Ordering::SeqCst) && !on_window.quitting.load(Ordering::SeqCst) {
                    api.prevent_close();
                    ask_before_closing(window.app_handle(), &on_window);
                }
            }
        })
        .build(tauri::generate_context!())
        .expect("ExamGuard could not start");

    app.run(move |handle, event| match event {
        RunEvent::ExitRequested {
            code: None, api, ..
        } if on_run.busy.load(Ordering::SeqCst) && !on_run.quitting.load(Ordering::SeqCst) => {
            api.prevent_exit();
            ask_before_closing(handle, &on_run);
        }
        RunEvent::Exit => {
            on_run.quitting.store(true, Ordering::SeqCst);
            stop_server(&on_run);
        }
        _ => {}
    });
}
