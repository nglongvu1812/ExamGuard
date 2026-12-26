//! Where ExamGuardData lives: next to ExamGuard.app or ExamGuard.exe, so the folder can be copied as a whole.

use std::path::{Path, PathBuf};

#[derive(Debug, PartialEq, Eq)]
pub enum DataDirError {
    /// macOS runs a downloaded app from a read-only random folder until the user moves it.
    Translocated,
    NotWritable(PathBuf),
}

pub fn data_dir_for(exe: &Path) -> Result<PathBuf, DataDirError> {
    if exe.to_string_lossy().contains("/AppTranslocation/") {
        return Err(DataDirError::Translocated);
    }
    let bundle = exe
        .ancestors()
        .find(|p| p.extension().is_some_and(|ext| ext == "app"));
    let beside = bundle.unwrap_or(exe).parent().unwrap_or(Path::new("."));
    let dir = beside.join("ExamGuardData");
    let probe = dir.join(".write-test");
    let writable = std::fs::create_dir_all(&dir).is_ok() && std::fs::write(&probe, b"ok").is_ok();
    let _ = std::fs::remove_file(&probe);
    if writable {
        Ok(dir)
    } else {
        Err(DataDirError::NotWritable(dir))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::fs;

    #[test]
    fn data_dir_next_to_app_bundle() {
        let root = std::env::temp_dir().join(format!("eg-paths-{}", std::process::id()));
        let exe = root.join("Exam/ExamGuard.app/Contents/MacOS/ExamGuard");
        fs::create_dir_all(exe.parent().unwrap()).unwrap();
        assert_eq!(data_dir_for(&exe), Ok(root.join("Exam/ExamGuardData")));
        assert!(root.join("Exam/ExamGuardData").is_dir());
        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn outside_a_bundle_data_sits_next_to_the_program() {
        let root = std::env::temp_dir().join(format!("eg-dev-{}", std::process::id()));
        fs::create_dir_all(&root).unwrap();
        assert_eq!(
            data_dir_for(&root.join("examguard")),
            Ok(root.join("ExamGuardData"))
        );
        fs::remove_dir_all(&root).unwrap();
    }

    #[test]
    fn translocated_path_is_refused() {
        let exe = Path::new(
            "/private/var/folders/x/T/AppTranslocation/ABC/d/ExamGuard.app/Contents/MacOS/ExamGuard",
        );
        assert_eq!(data_dir_for(exe), Err(DataDirError::Translocated));
    }

    #[cfg(windows)]
    #[test]
    fn folder_that_cannot_be_made_is_refused() {
        // A file is in the place where the folder should be.
        let root = std::env::temp_dir().join(format!("eg-ro-{}", std::process::id()));
        fs::create_dir_all(&root).unwrap();
        fs::write(root.join("ExamGuardData"), b"").unwrap();
        let got = data_dir_for(&root.join("ExamGuard.exe"));
        fs::remove_dir_all(&root).unwrap();
        assert_eq!(got, Err(DataDirError::NotWritable(root.join("ExamGuardData"))));
    }

    #[cfg(unix)]
    #[test]
    fn read_only_dir_is_refused() {
        use std::os::unix::fs::PermissionsExt;
        let root = std::env::temp_dir().join(format!("eg-ro-{}", std::process::id()));
        fs::create_dir_all(&root).unwrap();
        fs::set_permissions(&root, fs::Permissions::from_mode(0o555)).unwrap();
        let got = data_dir_for(&root.join("examguard"));
        fs::set_permissions(&root, fs::Permissions::from_mode(0o755)).unwrap();
        fs::remove_dir_all(&root).unwrap();
        assert_eq!(
            got,
            Err(DataDirError::NotWritable(root.join("ExamGuardData")))
        );
    }
}
