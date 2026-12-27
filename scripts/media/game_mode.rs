// Automatic Game Mode controller & low-CPU watcher for Fedora / ASUS TUF A15.
// Zero-dependency Rust replacement for scripts/media/game_mode.py.
//
// Build:
//   rustc -O -C strip=symbols scripts/media/game_mode.rs -o ~/.local/bin/game-mode
// Test:
//   rustc --test scripts/media/game_mode.rs -o /tmp/test_game_mode && /tmp/test_game_mode

use std::collections::BTreeMap;
use std::env;
use std::ffi::CString;
use std::fs;
use std::io::Read;
use std::os::unix::ffi::OsStrExt;
use std::os::unix::fs::{MetadataExt, PermissionsExt};
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::sync::atomic::{AtomicBool, Ordering};
use std::thread;
use std::time::Duration;

const VALID_MODES: &[&str] = &["perf", "cool", "audio", "off"];
const DEFAULT_MODE: &str = "perf";
const GAME_AUDIO_PRESET: &str = "CMF-Buds-2-Cinema-Game";
const DEFAULT_RESTORE_PRESET: &str = "CMF-Buds-2-Clarity";
const CMF_SINK_MATCH: &str = "cmf buds 2";
const DEFAULT_POLL_SEC: f64 = 6.0;
const DEFAULT_COOLDOWN_POLLS: usize = 2;

const CMDLINE_COMM_PREFIXES: &[&[u8]] = &[b"reaper", b"python", b"java", b"umu", b"prismlauncher"];

const SHORTCUT_DESKTOP_NAME: &str = "game-mode-toggle.desktop";
const SHORTCUT_QT_KEY: &str = "301989959";
const SHORTCUT_KEY_STR: &str = "Meta+Shift+G";

static STOP_FLAG: AtomicBool = AtomicBool::new(false);

extern "C" {
    fn signal(sig: i32, handler: extern "C" fn(i32)) -> usize;
    fn access(pathname: *const i8, mode: i32) -> i32;
}

extern "C" fn handle_stop_signal(_sig: i32) {
    STOP_FLAG.store(true, Ordering::SeqCst);
}

fn install_signal_handlers() {
    const SIGINT: i32 = 2;
    const SIGTERM: i32 = 15;
    unsafe {
        signal(SIGINT, handle_stop_signal);
        signal(SIGTERM, handle_stop_signal);
    }
}

fn path_is_writable(path: &Path) -> bool {
    if !path.exists() {
        return false;
    }
    const W_OK: i32 = 2;
    match CString::new(path.as_os_str().as_bytes()) {
        Ok(cstr) => unsafe { access(cstr.as_ptr(), W_OK) == 0 },
        Err(_) => false,
    }
}

// --- Minimal RFC 8259 JSON parser & pretty serializer ---

#[derive(Debug, Clone, PartialEq)]
enum Json {
    Null,
    Bool(bool),
    Num(f64, bool), // (value, is_int)
    Str(String),
    Arr(Vec<Json>),
    Obj(BTreeMap<String, Json>),
}

impl Json {
    fn as_str(&self) -> Option<&str> {
        match self {
            Json::Str(s) => Some(s),
            _ => None,
        }
    }
    fn as_bool(&self) -> Option<bool> {
        match self {
            Json::Bool(b) => Some(*b),
            _ => None,
        }
    }
    fn as_f64(&self) -> Option<f64> {
        match self {
            Json::Num(n, _) => Some(*n),
            _ => None,
        }
    }
    fn as_arr(&self) -> Option<&Vec<Json>> {
        match self {
            Json::Arr(a) => Some(a),
            _ => None,
        }
    }
}

struct JsonParser<'a> {
    b: &'a [u8],
    i: usize,
}

impl<'a> JsonParser<'a> {
    fn new(s: &'a str) -> Self {
        Self {
            b: s.as_bytes(),
            i: 0,
        }
    }
    fn skip_ws(&mut self) {
        while self.i < self.b.len() && matches!(self.b[self.i], b' ' | b'\t' | b'\r' | b'\n') {
            self.i += 1;
        }
    }
    fn peek(&self) -> Option<u8> {
        self.b.get(self.i).copied()
    }
    fn parse_value(&mut self) -> Result<Json, String> {
        self.skip_ws();
        match self.peek() {
            Some(b'"') => self.parse_string().map(Json::Str),
            Some(b'{') => self.parse_object(),
            Some(b'[') => self.parse_array(),
            Some(b't') => {
                self.expect(b"true")?;
                Ok(Json::Bool(true))
            }
            Some(b'f') => {
                self.expect(b"false")?;
                Ok(Json::Bool(false))
            }
            Some(b'n') => {
                self.expect(b"null")?;
                Ok(Json::Null)
            }
            Some(c) if c == b'-' || c.is_ascii_digit() => self.parse_number(),
            _ => Err("Invalid JSON".to_string()),
        }
    }
    fn expect(&mut self, lit: &[u8]) -> Result<(), String> {
        if self.b[self.i..].starts_with(lit) {
            self.i += lit.len();
            Ok(())
        } else {
            Err("Unexpected JSON token".to_string())
        }
    }
    fn parse_number(&mut self) -> Result<Json, String> {
        let start = self.i;
        if self.peek() == Some(b'-') {
            self.i += 1;
        }
        let mut is_float = false;
        while let Some(c) = self.peek() {
            if c.is_ascii_digit() {
                self.i += 1;
            } else if matches!(c, b'.' | b'e' | b'E' | b'+' | b'-') {
                is_float = true;
                self.i += 1;
            } else {
                break;
            }
        }
        let s = std::str::from_utf8(&self.b[start..self.i]).map_err(|_| "Bad UTF-8")?;
        let val: f64 = s.parse().map_err(|_| "Bad number")?;
        Ok(Json::Num(val, !is_float))
    }
    fn parse_hex4(&mut self) -> Result<u16, String> {
        if self.i + 4 > self.b.len() {
            return Err("Truncated \\u".to_string());
        }
        let s = std::str::from_utf8(&self.b[self.i..self.i + 4]).map_err(|_| "Bad hex")?;
        let val = u16::from_str_radix(s, 16).map_err(|_| "Bad hex")?;
        self.i += 4;
        Ok(val)
    }
    fn parse_string(&mut self) -> Result<String, String> {
        self.i += 1;
        let mut out = String::new();
        while self.i < self.b.len() {
            let c = self.b[self.i];
            if c == b'"' {
                self.i += 1;
                return Ok(out);
            }
            if c == b'\\' {
                self.i += 1;
                let esc = *self.b.get(self.i).ok_or("Truncated escape")?;
                self.i += 1;
                match esc {
                    b'"' => out.push('"'),
                    b'\\' => out.push('\\'),
                    b'/' => out.push('/'),
                    b'b' => out.push('\u{0008}'),
                    b'f' => out.push('\u{000c}'),
                    b'n' => out.push('\n'),
                    b'r' => out.push('\r'),
                    b't' => out.push('\t'),
                    b'u' => {
                        let code = self.parse_hex4()?;
                        if (0xD800..=0xDBFF).contains(&code)
                            && self.b[self.i..].starts_with(b"\\u")
                        {
                            self.i += 2;
                            let low = self.parse_hex4()?;
                            let comb =
                                0x10000 + (((code as u32 - 0xD800) << 10) | (low as u32 - 0xDC00));
                            if let Some(ch) = char::from_u32(comb) {
                                out.push(ch);
                            }
                        } else if let Some(ch) = char::from_u32(code as u32) {
                            out.push(ch);
                        }
                    }
                    _ => return Err("Bad escape".to_string()),
                }
            } else {
                let rest = std::str::from_utf8(&self.b[self.i..]).map_err(|_| "Bad UTF-8")?;
                let ch = rest.chars().next().ok_or("EOF")?;
                out.push(ch);
                self.i += ch.len_utf8();
            }
        }
        Err("Unterminated string".to_string())
    }
    fn parse_array(&mut self) -> Result<Json, String> {
        self.i += 1;
        let mut arr = Vec::new();
        self.skip_ws();
        if self.peek() == Some(b']') {
            self.i += 1;
            return Ok(Json::Arr(arr));
        }
        loop {
            arr.push(self.parse_value()?);
            self.skip_ws();
            match self.peek() {
                Some(b',') => self.i += 1,
                Some(b']') => {
                    self.i += 1;
                    return Ok(Json::Arr(arr));
                }
                _ => return Err("Bad array".to_string()),
            }
        }
    }
    fn parse_object(&mut self) -> Result<Json, String> {
        self.i += 1;
        let mut map = BTreeMap::new();
        self.skip_ws();
        if self.peek() == Some(b'}') {
            self.i += 1;
            return Ok(Json::Obj(map));
        }
        loop {
            self.skip_ws();
            let k = self.parse_string()?;
            self.skip_ws();
            if self.peek() != Some(b':') {
                return Err("Expected ':'".to_string());
            }
            self.i += 1;
            let v = self.parse_value()?;
            map.insert(k, v);
            self.skip_ws();
            match self.peek() {
                Some(b',') => self.i += 1,
                Some(b'}') => {
                    self.i += 1;
                    return Ok(Json::Obj(map));
                }
                _ => return Err("Bad object".to_string()),
            }
        }
    }
}

fn parse_json(s: &str) -> Result<Json, String> {
    let mut p = JsonParser::new(s);
    let val = p.parse_value()?;
    p.skip_ws();
    Ok(val)
}

fn escape_json_str(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

fn format_json(val: &Json, indent: usize) -> String {
    let pad = "  ".repeat(indent);
    let inner_pad = "  ".repeat(indent + 1);
    match val {
        Json::Null => "null".to_string(),
        Json::Bool(b) => if *b { "true" } else { "false" }.to_string(),
        Json::Num(n, is_int) => {
            if *is_int {
                format!("{}", *n as i64)
            } else if n.fract() == 0.0 {
                format!("{n:.1}")
            } else {
                format!("{n}")
            }
        }
        Json::Str(s) => escape_json_str(s),
        Json::Arr(items) => {
            if items.is_empty() {
                "[]".to_string()
            } else {
                let mut out = String::from("[\n");
                for (idx, it) in items.iter().enumerate() {
                    out.push_str(&inner_pad);
                    out.push_str(&format_json(it, indent + 1));
                    if idx + 1 < items.len() {
                        out.push(',');
                    }
                    out.push('\n');
                }
                out.push_str(&pad);
                out.push(']');
                out
            }
        }
        Json::Obj(map) => {
            if map.is_empty() {
                "{}".to_string()
            } else {
                let mut out = String::from("{\n");
                let len = map.len();
                for (idx, (k, v)) in map.iter().enumerate() {
                    out.push_str(&inner_pad);
                    out.push_str(&escape_json_str(k));
                    out.push_str(": ");
                    out.push_str(&format_json(v, indent + 1));
                    if idx + 1 < len {
                        out.push(',');
                    }
                    out.push('\n');
                }
                out.push_str(&pad);
                out.push('}');
                out
            }
        }
    }
}

fn read_json_map(path: &Path) -> BTreeMap<String, Json> {
    let Ok(text) = fs::read_to_string(path) else {
        return BTreeMap::new();
    };
    match parse_json(&text) {
        Ok(Json::Obj(m)) => m,
        _ => BTreeMap::new(),
    }
}

fn atomic_write_json(path: &Path, map: &BTreeMap<String, Json>) -> std::io::Result<()> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent)?;
    }
    let tmp = PathBuf::from(format!("{}.tmp", path.display()));
    let content = format!("{}\n", format_json(&Json::Obj(map.clone()), 0));
    fs::write(&tmp, content)?;
    fs::rename(&tmp, path)?;
    Ok(())
}

// --- Core data types ---

#[derive(Clone, Debug)]
struct GameModePaths {
    state_dir: PathBuf,
    ee_state_path: PathBuf,
    ac_online_path: PathBuf,
    cpu_boost_path: PathBuf,
    proc_root: PathBuf,
}

impl GameModePaths {
    fn config_path(&self) -> PathBuf {
        self.state_dir.join("config.json")
    }
    fn runtime_path(&self) -> PathBuf {
        self.state_dir.join("runtime.json")
    }
}

fn default_paths() -> GameModePaths {
    let home = PathBuf::from(env::var("HOME").unwrap_or_else(|_| "/home/ardaaras".to_string()));
    let xdg_state = env::var("XDG_STATE_HOME")
        .ok()
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| home.join(".local/state"));

    let state_dir = env::var("GAME_MODE_STATE_DIR")
        .ok()
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| xdg_state.join("game-mode"));

    let ee_state_dir = env::var("EASYEFFECTS_PANEL_STATE_DIR")
        .ok()
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| xdg_state.join("easyeffects-panel"));

    let ac_online_path = env::var("GAME_MODE_AC_ONLINE_PATH")
        .ok()
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("/sys/class/power_supply/ACAD/online"));

    let cpu_boost_path = env::var("GAME_MODE_CPU_BOOST_PATH")
        .ok()
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("/sys/devices/system/cpu/cpufreq/boost"));

    let proc_root = env::var("GAME_MODE_PROC_ROOT")
        .ok()
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("/proc"));

    GameModePaths {
        state_dir,
        ee_state_path: ee_state_dir.join("state.json"),
        ac_online_path,
        cpu_boost_path,
        proc_root,
    }
}

#[derive(Clone, Debug, PartialEq)]
struct Config {
    mode: String,
    game_preset: String,
    sink_match: String,
    poll_sec: f64,
    cooldown_polls: usize,
    pause_kmusic: bool,
    resume_kmusic_on_exit: bool,
}

impl Config {
    fn to_json_map(&self) -> BTreeMap<String, Json> {
        let mut m = BTreeMap::new();
        m.insert("mode".into(), Json::Str(self.mode.clone()));
        m.insert("game_preset".into(), Json::Str(self.game_preset.clone()));
        m.insert("sink_match".into(), Json::Str(self.sink_match.clone()));
        m.insert("poll_sec".into(), Json::Num(self.poll_sec, false));
        m.insert(
            "cooldown_polls".into(),
            Json::Num(self.cooldown_polls as f64, true),
        );
        m.insert("pause_kmusic".into(), Json::Bool(self.pause_kmusic));
        m.insert(
            "resume_kmusic_on_exit".into(),
            Json::Bool(self.resume_kmusic_on_exit),
        );
        m
    }
}

#[derive(Clone, Debug, Default, PartialEq)]
struct SessionSnapshot {
    active: bool,
    applied_mode: Option<String>,
    game_label: Option<String>,
    prev_audio_preset: Option<String>,
    switched_audio: bool,
    switched_power: bool,
    prev_cpu_boost: Option<String>,
    switched_boost: bool,
    paused_kmusic: bool,
    actions: Vec<String>,
}

impl SessionSnapshot {
    fn to_json_map(&self) -> BTreeMap<String, Json> {
        let mut m = BTreeMap::new();
        m.insert("active".into(), Json::Bool(self.active));
        m.insert(
            "applied_mode".into(),
            self.applied_mode
                .as_ref()
                .map(|s| Json::Str(s.clone()))
                .unwrap_or(Json::Null),
        );
        m.insert(
            "game_label".into(),
            self.game_label
                .as_ref()
                .map(|s| Json::Str(s.clone()))
                .unwrap_or(Json::Null),
        );
        m.insert(
            "prev_audio_preset".into(),
            self.prev_audio_preset
                .as_ref()
                .map(|s| Json::Str(s.clone()))
                .unwrap_or(Json::Null),
        );
        m.insert("switched_audio".into(), Json::Bool(self.switched_audio));
        m.insert("switched_power".into(), Json::Bool(self.switched_power));
        m.insert(
            "prev_cpu_boost".into(),
            self.prev_cpu_boost
                .as_ref()
                .map(|s| Json::Str(s.clone()))
                .unwrap_or(Json::Null),
        );
        m.insert("switched_boost".into(), Json::Bool(self.switched_boost));
        m.insert("paused_kmusic".into(), Json::Bool(self.paused_kmusic));
        m.insert(
            "actions".into(),
            Json::Arr(self.actions.iter().cloned().map(Json::Str).collect()),
        );
        m
    }

    fn from_json_map(m: &BTreeMap<String, Json>) -> Self {
        Self {
            active: m.get("active").and_then(|v| v.as_bool()).unwrap_or(false),
            applied_mode: m
                .get("applied_mode")
                .and_then(|v| v.as_str())
                .map(|s| s.to_string()),
            game_label: m
                .get("game_label")
                .and_then(|v| v.as_str())
                .map(|s| s.to_string()),
            prev_audio_preset: m
                .get("prev_audio_preset")
                .and_then(|v| v.as_str())
                .map(|s| s.to_string()),
            switched_audio: m
                .get("switched_audio")
                .and_then(|v| v.as_bool())
                .unwrap_or(false),
            switched_power: m
                .get("switched_power")
                .and_then(|v| v.as_bool())
                .unwrap_or(false),
            prev_cpu_boost: m
                .get("prev_cpu_boost")
                .and_then(|v| v.as_str())
                .map(|s| s.to_string()),
            switched_boost: m
                .get("switched_boost")
                .and_then(|v| v.as_bool())
                .unwrap_or(false),
            paused_kmusic: m
                .get("paused_kmusic")
                .and_then(|v| v.as_bool())
                .unwrap_or(false),
            actions: m
                .get("actions")
                .and_then(|v| v.as_arr())
                .map(|arr| {
                    arr.iter()
                        .filter_map(|v| v.as_str().map(|s| s.to_string()))
                        .collect()
                })
                .unwrap_or_default(),
        }
    }
}

// --- Direct /proc scanner (zero subprocess forks per poll) ---

fn bytes_contains(haystack: &[u8], needle: &[u8]) -> bool {
    if needle.is_empty() || needle.len() > haystack.len() {
        return false;
    }
    haystack.windows(needle.len()).any(|w| w == needle)
}

fn trim_ascii(bytes: &[u8]) -> &[u8] {
    let start = bytes
        .iter()
        .position(|b| !matches!(b, b' ' | b'\t' | b'\r' | b'\n'))
        .unwrap_or(bytes.len());
    let end = bytes
        .iter()
        .rposition(|b| !matches!(b, b' ' | b'\t' | b'\r' | b'\n'))
        .map(|i| i + 1)
        .unwrap_or(start);
    &bytes[start..end]
}

fn read_prefix(path: &Path, limit: usize) -> Option<Vec<u8>> {
    let mut f = fs::File::open(path).ok()?;
    let mut buf = vec![0u8; limit];
    let n = f.read(&mut buf).ok()?;
    buf.truncate(n);
    Some(buf)
}

fn detect_activity(proc_root: &Path, self_pid: Option<u32>) -> (Option<&'static str>, Option<String>) {
    let ignore_pid = self_pid.unwrap_or_else(std::process::id);
    let Ok(entries) = fs::read_dir(proc_root) else {
        return (None, None);
    };
    let mut media_match: Option<String> = None;

    for entry in entries.flatten() {
        let name_os = entry.file_name();
        let Some(name) = name_os.to_str() else {
            continue;
        };
        if name.is_empty() || !name.bytes().all(|b| b.is_ascii_digit()) {
            continue;
        }
        let Ok(pid) = name.parse::<u32>() else {
            continue;
        };
        if pid == ignore_pid {
            continue;
        }
        let pdir = proc_root.join(name);
        let Some(raw_comm) = read_prefix(&pdir.join("comm"), 32) else {
            continue;
        };
        let comm = trim_ascii(&raw_comm);
        if comm == b"wineserver" {
            return (Some("game"), Some(format!("wineserver (pid {pid})")));
        }
        if comm == b"mpv" {
            if media_match.is_none() {
                media_match = Some(format!("mpv (pid {pid})"));
            }
            continue;
        }
        if !CMDLINE_COMM_PREFIXES.iter().any(|p| comm.starts_with(p)) {
            continue;
        }
        let Some(mut cmdline) = read_prefix(&pdir.join("cmdline"), 4096) else {
            continue;
        };
        if cmdline.is_empty() {
            continue;
        }
        for b in &mut cmdline {
            if *b == 0 {
                *b = b' ';
            }
        }
        if bytes_contains(&cmdline, b"reaper SteamLaunch") {
            return (Some("game"), Some(format!("SteamLaunch (pid {pid})")));
        }
        if bytes_contains(&cmdline, b"umu-run") {
            return (Some("game"), Some(format!("umu-run (pid {pid})")));
        }
        if bytes_contains(&cmdline, b"net.minecraft")
            || (bytes_contains(&cmdline, b"org.prismlauncher") && bytes_contains(&cmdline, b"java"))
        {
            return (Some("game"), Some(format!("Minecraft (pid {pid})")));
        }
    }

    if let Some(m) = media_match {
        return (Some("media"), Some(m));
    }
    (None, None)
}

// --- Command runner abstraction (for unit tests) ---

struct CmdOut {
    code: i32,
    stdout: String,
}

trait SystemOps {
    fn which(&self, name: &str) -> bool;
    fn run_cmd(&self, args: &[&str]) -> Option<CmdOut>;
}

struct RealOps;

impl SystemOps for RealOps {
    fn which(&self, name: &str) -> bool {
        let Ok(path_var) = env::var("PATH") else {
            return false;
        };
        for dir in path_var.split(':') {
            let p = Path::new(dir).join(name);
            if let Ok(meta) = fs::metadata(&p) {
                if meta.is_file() && (meta.permissions().mode() & 0o111 != 0) {
                    return true;
                }
            }
        }
        false
    }

    fn run_cmd(&self, args: &[&str]) -> Option<CmdOut> {
        let (&prog, rest) = args.split_first()?;
        let out = Command::new(prog)
            .args(rest)
            .stdin(Stdio::null())
            .output()
            .ok()?;
        Some(CmdOut {
            code: out.status.code().unwrap_or(1),
            stdout: String::from_utf8_lossy(&out.stdout).into_owned(),
        })
    }
}

fn parse_node_description(stdout: &str) -> String {
    for line in stdout.lines() {
        if let Some(pos) = line.find("node.description") {
            let rest = &line[pos + "node.description".len()..];
            if let Some(eq) = rest.find('=') {
                let after = rest[eq + 1..].trim();
                if let Some(stripped) = after.strip_prefix('"') {
                    if let Some(end) = stripped.find('"') {
                        return stripped[..end].trim().to_string();
                    }
                }
            }
        }
    }
    String::new()
}

fn parse_active_profile(stdout: &str) -> String {
    for line in stdout.lines() {
        if let Some(pos) = line.find("Active profile:") {
            let rest = line[pos + "Active profile:".len()..].trim();
            if let Some(tok) = rest.split_whitespace().next() {
                if !tok.is_empty() {
                    return tok.to_string();
                }
            }
        }
    }
    "unknown".to_string()
}

// --- Controller ---

struct GameModeController<O: SystemOps> {
    paths: GameModePaths,
    ops: O,
    dry_run: bool,
    quiet: bool,
    cfg_sig: Option<(i64, i64, u64)>,
    cfg_cache: Option<Config>,
}

impl<O: SystemOps> GameModeController<O> {
    fn new(paths: GameModePaths, ops: O, dry_run: bool, quiet: bool) -> Self {
        Self {
            paths,
            ops,
            dry_run,
            quiet,
            cfg_sig: None,
            cfg_cache: None,
        }
    }

    fn log(&self, msg: &str) {
        if !self.quiet {
            println!("[game-mode] {msg}");
        }
    }

    fn load_config(&mut self) -> Config {
        let sig = match fs::metadata(self.paths.config_path()) {
            Ok(st) => (st.mtime(), st.mtime_nsec(), st.size()),
            Err(_) => (-1, -1, 0),
        };
        if self.cfg_sig == Some(sig) {
            if let Some(ref c) = self.cfg_cache {
                return c.clone();
            }
        }

        let raw = if sig.0 != -1 {
            read_json_map(&self.paths.config_path())
        } else {
            BTreeMap::new()
        };

        let mode_raw = raw
            .get("mode")
            .and_then(|v| v.as_str())
            .unwrap_or(DEFAULT_MODE);
        let mode = if VALID_MODES.contains(&mode_raw) {
            mode_raw.to_string()
        } else {
            DEFAULT_MODE.to_string()
        };

        let game_preset = raw
            .get("game_preset")
            .and_then(|v| v.as_str())
            .filter(|s| !s.is_empty())
            .unwrap_or(GAME_AUDIO_PRESET)
            .to_string();

        let sink_match = raw
            .get("sink_match")
            .and_then(|v| v.as_str())
            .filter(|s| !s.is_empty())
            .unwrap_or(CMF_SINK_MATCH)
            .to_string();

        let poll_sec = raw
            .get("poll_sec")
            .and_then(|v| v.as_f64())
            .filter(|v| *v > 0.0)
            .unwrap_or(DEFAULT_POLL_SEC);

        let cooldown_polls = raw
            .get("cooldown_polls")
            .and_then(|v| v.as_f64())
            .map(|v| v as usize)
            .filter(|v| *v > 0)
            .unwrap_or(DEFAULT_COOLDOWN_POLLS);

        let pause_kmusic = raw
            .get("pause_kmusic")
            .and_then(|v| v.as_bool())
            .unwrap_or(true);

        let resume_kmusic_on_exit = raw
            .get("resume_kmusic_on_exit")
            .and_then(|v| v.as_bool())
            .unwrap_or(false);

        let cfg = Config {
            mode,
            game_preset,
            sink_match,
            poll_sec,
            cooldown_polls,
            pause_kmusic,
            resume_kmusic_on_exit,
        };
        self.cfg_sig = Some(sig);
        self.cfg_cache = Some(cfg.clone());
        cfg
    }

    fn save_mode(&mut self, mode: &str) -> Result<Config, String> {
        if !VALID_MODES.contains(&mode) {
            return Err(format!(
                "Invalid mode '{mode}'. Choose from: {}",
                VALID_MODES.join(", ")
            ));
        }
        let mut cfg = self.load_config();
        cfg.mode = mode.to_string();
        if !self.dry_run {
            let _ = atomic_write_json(&self.paths.config_path(), &cfg.to_json_map());
            self.cfg_sig = None;
        }
        Ok(cfg)
    }

    fn load_runtime(&self) -> SessionSnapshot {
        SessionSnapshot::from_json_map(&read_json_map(&self.paths.runtime_path()))
    }

    fn save_runtime(&self, snap: &SessionSnapshot) {
        if !self.dry_run {
            let _ = atomic_write_json(&self.paths.runtime_path(), &snap.to_json_map());
        }
    }

    fn is_on_ac(&self) -> bool {
        fs::read_to_string(&self.paths.ac_online_path)
            .map(|s| s.trim() == "1")
            .unwrap_or(false)
    }

    fn get_default_sink_description(&self) -> String {
        if !self.ops.which("wpctl") {
            return String::new();
        }
        match self.ops.run_cmd(&["wpctl", "inspect", "@DEFAULT_AUDIO_SINK@"]) {
            Some(out) if out.code == 0 => parse_node_description(&out.stdout),
            _ => String::new(),
        }
    }

    fn get_asus_profile(&self) -> String {
        if !self.ops.which("asusctl") {
            return "unknown".to_string();
        }
        match self.ops.run_cmd(&["asusctl", "profile", "get"]) {
            Some(out) if out.code == 0 => parse_active_profile(&out.stdout),
            _ => "unknown".to_string(),
        }
    }

    fn set_asus_profile(&self, profile: &str) -> bool {
        if !self.ops.which("asusctl") {
            return false;
        }
        if self.dry_run {
            self.log(&format!("[dry-run] asusctl profile set {profile}"));
            return true;
        }
        self.ops
            .run_cmd(&["asusctl", "profile", "set", profile])
            .is_some_and(|o| o.code == 0)
    }

    fn get_cpu_boost(&self) -> Option<String> {
        fs::read_to_string(&self.paths.cpu_boost_path)
            .ok()
            .map(|s| s.trim().to_string())
    }

    fn is_cpu_boost_writable(&self) -> bool {
        path_is_writable(&self.paths.cpu_boost_path)
    }

    fn set_cpu_boost(&self, value: &str) -> bool {
        if self.dry_run {
            self.log(&format!(
                "[dry-run] write '{value}' -> {}",
                self.paths.cpu_boost_path.display()
            ));
            return true;
        }
        fs::write(&self.paths.cpu_boost_path, format!("{value}\n")).is_ok()
    }

    fn get_cached_audio_preset(&self) -> String {
        let data = read_json_map(&self.paths.ee_state_path);
        data.get("active_output_preset")
            .and_then(|v| v.as_str())
            .filter(|s| !s.is_empty())
            .unwrap_or(DEFAULT_RESTORE_PRESET)
            .to_string()
    }

    fn sync_ee_panel_cache(&self, preset: &str) {
        if self.dry_run {
            return;
        }
        let mut data = read_json_map(&self.paths.ee_state_path);
        data.insert("active_output_preset".into(), Json::Str(preset.to_string()));
        let _ = atomic_write_json(&self.paths.ee_state_path, &data);
    }

    fn load_easyeffects_preset(&self, preset: &str) -> bool {
        if !self.ops.which("easyeffects") {
            return false;
        }
        if self.dry_run {
            self.log(&format!("[dry-run] easyeffects -l {preset}"));
            return true;
        }
        if self
            .ops
            .run_cmd(&["easyeffects", "-l", preset])
            .is_some_and(|o| o.code == 0)
        {
            self.sync_ee_panel_cache(preset);
            return true;
        }
        false
    }

    fn is_kmusic_playing(&self) -> bool {
        if !self.ops.which("busctl") {
            return false;
        }
        self.ops
            .run_cmd(&[
                "busctl",
                "--user",
                "get-property",
                "org.mpris.MediaPlayer2.kmusic",
                "/org/mpris/MediaPlayer2",
                "org.mpris.MediaPlayer2.Player",
                "PlaybackStatus",
            ])
            .is_some_and(|o| o.code == 0 && o.stdout.contains("\"Playing\""))
    }

    fn call_kmusic_mpris(&self, method: &str) -> bool {
        if !self.ops.which("busctl") {
            return false;
        }
        if self.dry_run {
            self.log(&format!("[dry-run] KMusic MPRIS {method}"));
            return true;
        }
        self.ops
            .run_cmd(&[
                "busctl",
                "--user",
                "call",
                "org.mpris.MediaPlayer2.kmusic",
                "/org/mpris/MediaPlayer2",
                "org.mpris.MediaPlayer2.Player",
                method,
            ])
            .is_some_and(|o| o.code == 0)
    }

    fn enter_game(&mut self, game_label: &str, mode_override: Option<&str>) -> SessionSnapshot {
        let cfg = self.load_config();
        let mode = mode_override.unwrap_or(&cfg.mode).to_string();
        if mode == "off" {
            let snap = SessionSnapshot {
                active: false,
                applied_mode: Some("off".to_string()),
                game_label: Some(game_label.to_string()),
                ..Default::default()
            };
            self.save_runtime(&snap);
            return snap;
        }

        let mut snap = SessionSnapshot {
            active: true,
            applied_mode: Some(mode.clone()),
            game_label: Some(game_label.to_string()),
            ..Default::default()
        };

        // 1. Audio preset (only when matching headset sink is active)
        let sink_desc = self.get_default_sink_description();
        let sink_match = cfg.sink_match.to_lowercase();
        if !sink_match.is_empty() && sink_desc.to_lowercase().contains(&sink_match) {
            let current_preset = self.get_cached_audio_preset();
            if current_preset != cfg.game_preset && self.load_easyeffects_preset(&cfg.game_preset) {
                snap.prev_audio_preset = Some(current_preset.clone());
                snap.switched_audio = true;
                snap.actions
                    .push(format!("audio: {current_preset} -> {}", cfg.game_preset));
            }
        }

        // 1b. Pause KMusic when entering a real game session (not mpv media-only mode)
        if mode != "audio" && cfg.pause_kmusic && self.is_kmusic_playing() {
            if self.call_kmusic_mpris("Pause") {
                snap.paused_kmusic = true;
                snap.actions.push("kmusic: paused".to_string());
            }
        }

        // 2. Power & thermal profile
        let on_ac = self.is_on_ac();
        if mode == "perf" {
            if on_ac && self.set_asus_profile("Performance") {
                snap.switched_power = true;
                snap.actions.push("power: Performance".to_string());
            }
        } else if mode == "cool" {
            if on_ac && self.set_asus_profile("Balanced") {
                snap.switched_power = true;
                snap.actions.push("power: Balanced (cool)".to_string());
            }
            if let Some(cur_boost) = self.get_cpu_boost() {
                if cur_boost == "1"
                    && (self.dry_run || self.is_cpu_boost_writable())
                    && self.set_cpu_boost("0")
                {
                    snap.prev_cpu_boost = Some(cur_boost);
                    snap.switched_boost = true;
                    snap.actions.push("cpu_boost: 1 -> 0".to_string());
                }
            }
        }

        self.save_runtime(&snap);
        let summary = if snap.actions.is_empty() {
            "no changes needed".to_string()
        } else {
            snap.actions.join(", ")
        };
        self.log(&format!("ENTER [{mode}] ({game_label}): {summary}"));
        snap
    }

    fn exit_game(&mut self, snap_opt: Option<SessionSnapshot>) -> SessionSnapshot {
        let current = snap_opt.unwrap_or_else(|| self.load_runtime());
        if !current.active {
            return current;
        }
        let cfg = self.load_config();
        let mut restored: Vec<String> = Vec::new();

        // 1. Restore EasyEffects preset only if matching headset is still active
        if current.switched_audio {
            if let Some(ref prev) = current.prev_audio_preset {
                let sink_desc = self.get_default_sink_description();
                if sink_desc
                    .to_lowercase()
                    .contains(&cfg.sink_match.to_lowercase())
                {
                    if self.load_easyeffects_preset(prev) {
                        restored.push(format!("audio: -> {prev}"));
                    }
                } else {
                    restored.push("audio: skipped (sink changed)".to_string());
                }
            }
        }

        // 2. Restore CPU boost
        if current.switched_boost {
            if let Some(ref prev) = current.prev_cpu_boost {
                if self.set_cpu_boost(prev) {
                    restored.push(format!("cpu_boost: -> {prev}"));
                }
            }
        }

        // 3. Restore ASUS power profile
        if current.switched_power {
            let target = if self.is_on_ac() { "Balanced" } else { "Quiet" };
            if self.set_asus_profile(target) {
                restored.push(format!("power: -> {target}"));
            }
        }

        // 4. Optional KMusic resume on game exit
        if current.paused_kmusic && cfg.resume_kmusic_on_exit && self.call_kmusic_mpris("Play") {
            restored.push("kmusic: resumed".to_string());
        }

        let cleared = SessionSnapshot {
            active: false,
            actions: restored.clone(),
            ..Default::default()
        };
        self.save_runtime(&cleared);
        let summary = if restored.is_empty() {
            "nothing to restore".to_string()
        } else {
            restored.join(", ")
        };
        self.log(&format!(
            "EXIT ({}): {summary}",
            current.game_label.as_deref().unwrap_or("game")
        ));
        cleared
    }

    fn step_watch(
        &mut self,
        mut snap: SessionSnapshot,
        mut miss_count: usize,
        detected_game: Option<&str>,
        activity_kind: &str,
    ) -> (SessionSnapshot, usize) {
        let cfg = self.load_config();
        let mode = cfg.mode.clone();
        let cooldown = cfg.cooldown_polls.max(1);

        if mode == "off" {
            if snap.active {
                snap = self.exit_game(Some(snap));
            }
            return (snap, 0);
        }

        if let Some(label) = detected_game {
            miss_count = 0;
            let effective_mode = if activity_kind == "media" {
                "audio"
            } else {
                mode.as_str()
            };
            if !snap.active {
                snap = self.enter_game(label, Some(effective_mode));
            } else if snap.applied_mode.as_deref() != Some(effective_mode) {
                let _ = self.exit_game(Some(snap));
                snap = self.enter_game(label, Some(effective_mode));
            }
            return (snap, miss_count);
        }

        if snap.active {
            miss_count += 1;
            if miss_count >= cooldown {
                snap = self.exit_game(Some(snap));
                miss_count = 0;
            }
        }
        (snap, miss_count)
    }

    fn watch_loop(&mut self) -> i32 {
        let mut snap = self.load_runtime();
        let (_, init_label) = detect_activity(&self.paths.proc_root, None);
        if snap.active && init_label.is_none() {
            snap = self.exit_game(Some(snap));
        }

        let mut miss_count = 0usize;
        install_signal_handlers();

        let cfg = self.load_config();
        self.log(&format!(
            "Watcher started (mode={}, poll={}s)",
            cfg.mode, cfg.poll_sec
        ));

        while !STOP_FLAG.load(Ordering::SeqCst) {
            let (kind, label) = detect_activity(&self.paths.proc_root, None);
            let (next_snap, next_miss) =
                self.step_watch(snap, miss_count, label.as_deref(), kind.unwrap_or("game"));
            snap = next_snap;
            miss_count = next_miss;

            let poll_ms = (self.load_config().poll_sec.max(1.0) * 1000.0) as u64;
            let mut slept = 0u64;
            while slept < poll_ms && !STOP_FLAG.load(Ordering::SeqCst) {
                let step = (poll_ms - slept).min(250);
                thread::sleep(Duration::from_millis(step));
                slept += step;
            }
        }

        if snap.active {
            self.exit_game(Some(snap));
        }
        self.log("Watcher stopped cleanly");
        0
    }

    fn toggle_perf_cool(&mut self) -> String {
        let cur = self.load_config().mode;
        let new_mode = if cur == "perf" { "cool" } else { "perf" };
        let _ = self.save_mode(new_mode);
        if !self.dry_run && self.ops.which("notify-send") {
            let (body, icon) = if new_mode == "cool" {
                (
                    "Balanced profil + sessiz/serin mod (Cinema-Game ses)",
                    "weather-clear-night",
                )
            } else {
                (
                    "Performance profil (AC) + Cinema-Game ses",
                    "preferences-system-performance",
                )
            };
            let title = format!("Game Mode: {}", new_mode.to_ascii_uppercase());
            let _ = self.ops.run_cmd(&[
                "notify-send",
                "-a",
                "Game Mode",
                "-i",
                icon,
                "-t",
                "2500",
                "-h",
                "string:x-canonical-private-synchronous:game-mode",
                &title,
                body,
            ]);
        }
        new_mode.to_string()
    }

    fn status_json(&mut self) -> BTreeMap<String, Json> {
        let cfg = self.load_config();
        let snap = self.load_runtime();
        let (kind, detected) = detect_activity(&self.paths.proc_root, None);
        let sink = self.get_default_sink_description();
        let mut m = BTreeMap::new();
        m.insert("mode".into(), Json::Str(cfg.mode));
        m.insert("in_game".into(), Json::Bool(snap.active));
        m.insert(
            "activity_kind".into(),
            kind.map(|k| Json::Str(k.to_string())).unwrap_or(Json::Null),
        );
        m.insert(
            "detected_game".into(),
            detected.map(Json::Str).unwrap_or(Json::Null),
        );
        m.insert("ac_online".into(), Json::Bool(self.is_on_ac()));
        m.insert("asus_profile".into(), Json::Str(self.get_asus_profile()));
        m.insert(
            "cpu_boost".into(),
            self.get_cpu_boost().map(Json::Str).unwrap_or(Json::Null),
        );
        m.insert(
            "cpu_boost_writable".into(),
            Json::Bool(self.is_cpu_boost_writable()),
        );
        m.insert(
            "audio_sink".into(),
            Json::Str(if sink.is_empty() {
                "unknown".to_string()
            } else {
                sink
            }),
        );
        m.insert(
            "audio_preset".into(),
            Json::Str(self.get_cached_audio_preset()),
        );
        m.insert("game_audio_preset".into(), Json::Str(cfg.game_preset));
        m.insert("runtime".into(), Json::Obj(snap.to_json_map()));
        m
    }
}

fn print_status(report: &BTreeMap<String, Json>) {
    let mode = report.get("mode").and_then(|v| v.as_str()).unwrap_or("perf");
    let in_game = report
        .get("in_game")
        .and_then(|v| v.as_bool())
        .unwrap_or(false);
    let detected = report.get("detected_game").and_then(|v| v.as_str());
    let ac = report
        .get("ac_online")
        .and_then(|v| v.as_bool())
        .unwrap_or(false);
    let asus = report
        .get("asus_profile")
        .and_then(|v| v.as_str())
        .unwrap_or("unknown");
    let boost = report
        .get("cpu_boost")
        .and_then(|v| v.as_str())
        .unwrap_or("n/a");
    let writable = report
        .get("cpu_boost_writable")
        .and_then(|v| v.as_bool())
        .unwrap_or(false);
    let sink = report
        .get("audio_sink")
        .and_then(|v| v.as_str())
        .unwrap_or("unknown");
    let preset = report
        .get("audio_preset")
        .and_then(|v| v.as_str())
        .unwrap_or(DEFAULT_RESTORE_PRESET);

    let boost_note = if writable {
        "writable"
    } else {
        "read-only (optional udev rule for cool mode)"
    };
    let det_str = detected.map(|d| format!(" [{d}]")).unwrap_or_default();

    println!("Mode          : {mode} (perf | cool | audio | off)");
    println!(
        "Session       : {}{det_str}",
        if in_game { "IN GAME" } else { "idle" }
    );
    println!(
        "Power         : {} · ASUS={asus}",
        if ac { "AC" } else { "Battery" }
    );
    println!("CPU Boost     : {boost} ({boost_note})");
    println!("Audio         : {sink} · Preset={preset}");
}

fn run_quiet(prog: &str, args: &[&str]) {
    let _ = Command::new(prog)
        .args(args)
        .stdout(Stdio::null())
        .stderr(Stdio::null())
        .status();
}

fn install_kde_shortcut() {
    let home = PathBuf::from(env::var("HOME").unwrap_or_else(|_| "/home/ardaaras".to_string()));
    let desktop_path = home
        .join(".local/share/applications")
        .join(SHORTCUT_DESKTOP_NAME);
    let exec_bin = home.join(".local/bin/game-mode");
    if let Some(parent) = desktop_path.parent() {
        let _ = fs::create_dir_all(parent);
    }
    let content = format!(
        "[Desktop Entry]\nType=Application\nName=Toggle Game Mode (Perf / Cool)\nExec={} toggle\nIcon=input-gaming\nNoDisplay=true\nStartupNotify=false\nX-KDE-GlobalAccel-CommandShortcut=true\n",
        exec_bin.display()
    );
    let _ = fs::write(&desktop_path, content);
    run_quiet("kbuildsycoca6", &["--noincremental"]);
    run_quiet(
        "busctl",
        &[
            "--user",
            "call",
            "org.kde.kglobalaccel",
            "/component/game_mode_toggle_desktop",
            "org.kde.kglobalaccel.Component",
            "cleanUp",
        ],
    );
    run_quiet(
        "busctl",
        &[
            "--user",
            "call",
            "org.kde.kglobalaccel",
            "/kglobalaccel",
            "org.kde.KGlobalAccel",
            "doRegister",
            "as",
            "4",
            SHORTCUT_DESKTOP_NAME,
            "_launch",
            "Toggle Game Mode (Perf / Cool)",
            "Toggle Game Mode (Perf / Cool)",
        ],
    );
    run_quiet(
        "busctl",
        &[
            "--user",
            "call",
            "org.kde.kglobalaccel",
            "/kglobalaccel",
            "org.kde.KGlobalAccel",
            "setShortcut",
            "asaiu",
            "4",
            SHORTCUT_DESKTOP_NAME,
            "_launch",
            "Toggle Game Mode (Perf / Cool)",
            "Toggle Game Mode (Perf / Cool)",
            "1",
            SHORTCUT_QT_KEY,
            "6",
        ],
    );
    run_quiet(
        "kwriteconfig6",
        &[
            "--file",
            "kglobalshortcutsrc",
            "--group",
            "services",
            "--group",
            SHORTCUT_DESKTOP_NAME,
            "--key",
            "_launch",
            SHORTCUT_KEY_STR,
        ],
    );
    println!(
        "Installed {SHORTCUT_KEY_STR} shortcut -> {} toggle",
        exec_bin.display()
    );
}

fn remove_kde_shortcut() {
    let home = PathBuf::from(env::var("HOME").unwrap_or_else(|_| "/home/ardaaras".to_string()));
    let desktop_path = home
        .join(".local/share/applications")
        .join(SHORTCUT_DESKTOP_NAME);
    run_quiet(
        "busctl",
        &[
            "--user",
            "call",
            "org.kde.kglobalaccel",
            "/kglobalaccel",
            "org.kde.KGlobalAccel",
            "unregister",
            "ss",
            SHORTCUT_DESKTOP_NAME,
            "_launch",
        ],
    );
    let _ = fs::remove_file(&desktop_path);
    run_quiet(
        "kwriteconfig6",
        &[
            "--file",
            "kglobalshortcutsrc",
            "--group",
            "services",
            "--group",
            SHORTCUT_DESKTOP_NAME,
            "--key",
            "_launch",
            "--delete",
        ],
    );
    run_quiet("kbuildsycoca6", &["--noincremental"]);
    println!("Removed {SHORTCUT_KEY_STR} shortcut.");
}

fn print_usage() {
    println!(
        "usage: game-mode [--dry-run] [--json] [status|watch|enter|exit|set <mode>|toggle|perf|cool|audio|off|install-shortcut|remove-shortcut]"
    );
}

fn main() {
    let mut dry_run = false;
    let mut as_json = false;
    let mut positional: Vec<String> = Vec::new();

    for arg in env::args().skip(1) {
        match arg.as_str() {
            "--dry-run" => dry_run = true,
            "--json" => as_json = true,
            "-h" | "--help" => {
                print_usage();
                return;
            }
            _ => positional.push(arg),
        }
    }

    let cmd = positional.first().map(|s| s.as_str()).unwrap_or("status");
    let mut ctrl = GameModeController::new(default_paths(), RealOps, dry_run, false);

    if VALID_MODES.contains(&cmd) {
        match ctrl.save_mode(cmd) {
            Ok(cfg) => println!("Game mode set to: {}", cfg.mode),
            Err(e) => {
                eprintln!("{e}");
                std::process::exit(2);
            }
        }
        return;
    }

    match cmd {
        "toggle" => {
            let new_mode = ctrl.toggle_perf_cool();
            println!("Game mode toggled to: {new_mode}");
        }
        "install-shortcut" => install_kde_shortcut(),
        "remove-shortcut" => remove_kde_shortcut(),
        "set" => {
            let val = positional.get(1).map(|s| s.as_str()).unwrap_or("");
            if !VALID_MODES.contains(&val) {
                eprintln!("Usage: game-mode set <{}>", VALID_MODES.join("|"));
                std::process::exit(2);
            }
            match ctrl.save_mode(val) {
                Ok(cfg) => println!("Game mode set to: {}", cfg.mode),
                Err(e) => {
                    eprintln!("{e}");
                    std::process::exit(2);
                }
            }
        }
        "status" => {
            let report = ctrl.status_json();
            if as_json {
                println!("{}", format_json(&Json::Obj(report), 0));
            } else {
                print_status(&report);
            }
        }
        "enter" => {
            ctrl.enter_game("manual", None);
        }
        "exit" => {
            ctrl.exit_game(None);
        }
        "watch" => {
            let code = ctrl.watch_loop();
            std::process::exit(code);
        }
        _ => {
            eprintln!("Unknown command: {cmd}");
            print_usage();
            std::process::exit(2);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::cell::RefCell;

    struct FakeOps {
        sink_desc: RefCell<String>,
        kmusic_status: RefCell<String>,
        commands: RefCell<Vec<Vec<String>>>,
    }

    impl FakeOps {
        fn new(sink: &str) -> Self {
            Self {
                sink_desc: RefCell::new(sink.to_string()),
                kmusic_status: RefCell::new("Paused".to_string()),
                commands: RefCell::new(Vec::new()),
            }
        }
    }

    impl SystemOps for FakeOps {
        fn which(&self, _name: &str) -> bool {
            true
        }
        fn run_cmd(&self, args: &[&str]) -> Option<CmdOut> {
            let v: Vec<String> = args.iter().map(|s| s.to_string()).collect();
            self.commands.borrow_mut().push(v);
            if args.len() >= 2 && args[0] == "wpctl" && args[1] == "inspect" {
                return Some(CmdOut {
                    code: 0,
                    stdout: format!("  * node.description = \"{}\"\n", self.sink_desc.borrow()),
                });
            }
            if args.len() >= 3 && args[0] == "asusctl" && args[1] == "profile" && args[2] == "get" {
                return Some(CmdOut {
                    code: 0,
                    stdout: "Active profile: Balanced\n".to_string(),
                });
            }
            if args.len() >= 3 && args[0] == "busctl" && args[2] == "get-property" {
                return Some(CmdOut {
                    code: 0,
                    stdout: format!("s \"{}\"\n", self.kmusic_status.borrow()),
                });
            }
            Some(CmdOut {
                code: 0,
                stdout: String::new(),
            })
        }
    }

    fn make_tmp_dir(tag: &str) -> PathBuf {
        let p = env::temp_dir().join(format!("gm_rust_{}_{}", std::process::id(), tag));
        let _ = fs::remove_dir_all(&p);
        fs::create_dir_all(&p).unwrap();
        p
    }

    fn make_ctrl(
        tmp: &Path,
        sink: &str,
        preset: &str,
        ac: &str,
        boost: &str,
    ) -> GameModeController<FakeOps> {
        let ee_state = tmp.join("ee-panel/state.json");
        fs::create_dir_all(ee_state.parent().unwrap()).unwrap();
        fs::write(
            &ee_state,
            format!("{{\"bypass\": false, \"active_output_preset\": \"{preset}\"}}\n"),
        )
        .unwrap();
        let ac_file = tmp.join("ac_online");
        fs::write(&ac_file, format!("{ac}\n")).unwrap();
        let boost_file = tmp.join("boost");
        fs::write(&boost_file, format!("{boost}\n")).unwrap();
        let proc_root = tmp.join("proc");
        fs::create_dir_all(&proc_root).unwrap();

        let paths = GameModePaths {
            state_dir: tmp.join("game-mode"),
            ee_state_path: ee_state,
            ac_online_path: ac_file,
            cpu_boost_path: boost_file,
            proc_root,
        };
        GameModeController::new(paths, FakeOps::new(sink), false, true)
    }

    #[test]
    fn test_detect_activity_games_and_media() {
        let tmp = make_tmp_dir("proc");
        let p1 = tmp.join("100");
        fs::create_dir_all(&p1).unwrap();
        fs::write(p1.join("comm"), "bash\n").unwrap();
        let p2 = tmp.join("200");
        fs::create_dir_all(&p2).unwrap();
        fs::write(p2.join("comm"), "reaper\n").unwrap();
        fs::write(
            p2.join("cmdline"),
            b"/home/u/.steam/reaper\0SteamLaunch\0AppId=123\0",
        )
        .unwrap();
        let p3 = tmp.join("300");
        fs::create_dir_all(&p3).unwrap();
        fs::write(p3.join("comm"), "mpv\n").unwrap();

        assert_eq!(
            detect_activity(&tmp, Some(999)),
            (Some("game"), Some("SteamLaunch (pid 200)".to_string()))
        );
        assert_eq!(
            detect_activity(&tmp, Some(200)),
            (Some("media"), Some("mpv (pid 300)".to_string()))
        );
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_perf_mode_and_restore_preserves_ee_fields() {
        let tmp = make_tmp_dir("perf");
        let mut ctrl = make_ctrl(&tmp, "CMF Buds 2", "CMF-Buds-2-Clarity", "1", "1");

        let snap = ctrl.enter_game("SteamLaunch (pid 200)", None);
        assert!(snap.active);
        assert!(snap.switched_audio);
        assert!(snap.switched_power);
        assert_eq!(
            read_json_map(&ctrl.paths.ee_state_path)
                .get("active_output_preset")
                .and_then(|v| v.as_str()),
            Some("CMF-Buds-2-Cinema-Game")
        );
        assert_eq!(
            read_json_map(&ctrl.paths.ee_state_path)
                .get("bypass")
                .and_then(|v| v.as_bool()),
            Some(false)
        );

        let cleared = ctrl.exit_game(Some(snap));
        assert!(!cleared.active);
        assert_eq!(
            read_json_map(&ctrl.paths.ee_state_path)
                .get("active_output_preset")
                .and_then(|v| v.as_str()),
            Some("CMF-Buds-2-Clarity")
        );
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_cooldown_and_midgame_mode_switch_and_mpv() {
        let tmp = make_tmp_dir("watch");
        let mut ctrl = make_ctrl(&tmp, "CMF Buds 2", "CMF-Buds-2-Clarity", "1", "1");
        let snap = SessionSnapshot::default();
        let (snap, miss) = ctrl.step_watch(snap, 0, Some("SteamLaunch (pid 10)"), "game");
        assert!(snap.active);
        assert_eq!(snap.applied_mode.as_deref(), Some("perf"));
        let (snap, miss) = ctrl.step_watch(snap, miss, None, "game");
        assert!(snap.active);
        assert_eq!(miss, 1);

        ctrl.save_mode("cool").unwrap();
        let (snap, miss) = ctrl.step_watch(snap, miss, Some("SteamLaunch (pid 10)"), "game");
        assert_eq!(snap.applied_mode.as_deref(), Some("cool"));
        assert!(snap.switched_boost);
        assert_eq!(fs::read_to_string(&ctrl.paths.cpu_boost_path).unwrap().trim(), "0");

        let (snap, miss) = ctrl.step_watch(snap, miss, None, "game");
        assert!(snap.active);
        let (snap, miss) = ctrl.step_watch(snap, miss, None, "game");
        assert!(!snap.active);
        assert_eq!(miss, 0);
        assert_eq!(fs::read_to_string(&ctrl.paths.cpu_boost_path).unwrap().trim(), "1");

        let (snap, _) = ctrl.step_watch(snap, 0, Some("mpv (pid 500)"), "media");
        assert_eq!(snap.applied_mode.as_deref(), Some("audio"));
        assert!(!snap.switched_power);
        assert!(snap.switched_audio);
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_kmusic_autopause_on_game_and_optional_resume() {
        let tmp = make_tmp_dir("kmusic");
        let mut ctrl = make_ctrl(&tmp, "CMF Buds 2", "CMF-Buds-2-Clarity", "1", "1");
        *ctrl.ops.kmusic_status.borrow_mut() = "Playing".to_string();

        let snap = ctrl.enter_game("SteamLaunch (pid 200)", None);
        assert!(snap.paused_kmusic);
        assert!(ctrl
            .ops
            .commands
            .borrow()
            .iter()
            .any(|c| c.first().map(|s| s.as_str()) == Some("busctl") && c.last().map(|s| s.as_str()) == Some("Pause")));

        // Default resume_kmusic_on_exit is false -> no Play call
        ctrl.ops.commands.borrow_mut().clear();
        let _ = ctrl.exit_game(Some(snap.clone()));
        assert!(!ctrl
            .ops
            .commands
            .borrow()
            .iter()
            .any(|c| c.first().map(|s| s.as_str()) == Some("busctl") && c.last().map(|s| s.as_str()) == Some("Play")));

        // Enable resume_kmusic_on_exit -> calls Play on exit
        let mut cfg_map = ctrl.load_config().to_json_map();
        cfg_map.insert("resume_kmusic_on_exit".into(), Json::Bool(true));
        let _ = atomic_write_json(&ctrl.paths.config_path(), &cfg_map);
        ctrl.cfg_sig = None;
        let _ = ctrl.exit_game(Some(snap));
        assert!(ctrl
            .ops
            .commands
            .borrow()
            .iter()
            .any(|c| c.first().map(|s| s.as_str()) == Some("busctl") && c.last().map(|s| s.as_str()) == Some("Play")));
        let _ = fs::remove_dir_all(&tmp);
    }
}
