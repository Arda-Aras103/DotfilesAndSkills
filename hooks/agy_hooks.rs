//! Zero-dependency Rust lifecycle hooks for Antigravity:
//!   - `agy-hooks posttool`      (PostToolUse validator + friction logger)
//!   - `agy-hooks preinvocation` (PreInvocation validation error injector)
//!   - `agy-hooks stop`          (Stop verification gate + friction logger)
//!
//! Build:
//!   rustc -O -C strip=symbols -D warnings scripts/hooks/agy_hooks.rs -o scripts/hooks/agy-hooks
//! Test:
//!   rustc --test -D warnings scripts/hooks/agy_hooks.rs -o /tmp/agy_hooks_test && /tmp/agy_hooks_test

use std::collections::BTreeMap;
use std::env;
use std::fs::{self, OpenOptions};
use std::io::{self, Read, Write};
use std::os::unix::fs::PermissionsExt;
use std::path::{Path, PathBuf};
use std::process::{Command, Stdio};
use std::thread;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

const MAX_LOG_LINES: usize = 2000;
const TRIM_KEEP_LINES: usize = 1000;

const WRITE_FILE_TOOLS: &[&str] = &[
    "write_file",
    "edit_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
];

const ALL_FILE_TOOLS: &[&str] = &[
    "write_file",
    "edit_file",
    "write_to_file",
    "replace_file_content",
    "multi_replace_file_content",
    "read_file",
    "view_file",
];

const DICT_FILENAMES: &[&str] = &["kelimeler.md", "vocabulary.md", "dictionary.md", "words.md"];

const ABNORMAL_STOP_REASONS: &[&str] = &[
    "ERROR",
    "MAX_INVOCATIONS",
    "MAX_FORCED_INVOCATIONS",
    "MAX_TOKEN_BUDGET_EXCEEDED",
];

// ---------------------------------------------------------------------------
// Minimal JSON parser & serializer (zero external crates)
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, PartialEq)]
enum Json {
    Null,
    Bool(bool),
    Num(f64),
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
    fn as_i64(&self) -> Option<i64> {
        match self {
            Json::Num(n) if n.is_finite() => Some(*n as i64),
            _ => None,
        }
    }
    fn as_obj(&self) -> Option<&BTreeMap<String, Json>> {
        match self {
            Json::Obj(m) => Some(m),
            _ => None,
        }
    }
    fn as_arr(&self) -> Option<&Vec<Json>> {
        match self {
            Json::Arr(a) => Some(a),
            _ => None,
        }
    }
    fn get(&self, key: &str) -> Option<&Json> {
        self.as_obj()?.get(key)
    }
    fn to_json_string(&self) -> String {
        let mut out = String::new();
        self.write_json(&mut out);
        out
    }
    fn write_json(&self, out: &mut String) {
        match self {
            Json::Null => out.push_str("null"),
            Json::Bool(b) => out.push_str(if *b { "true" } else { "false" }),
            Json::Num(n) => {
                if n.is_finite() {
                    if n.fract() == 0.0 && *n >= (i64::MIN as f64) && *n <= (i64::MAX as f64) {
                        out.push_str(&(*n as i64).to_string());
                    } else {
                        out.push_str(&n.to_string());
                    }
                } else {
                    out.push_str("null");
                }
            }
            Json::Str(s) => write_json_str(s, out),
            Json::Arr(a) => {
                out.push('[');
                for (i, v) in a.iter().enumerate() {
                    if i > 0 {
                        out.push(',');
                    }
                    v.write_json(out);
                }
                out.push(']');
            }
            Json::Obj(m) => {
                out.push('{');
                for (i, (k, v)) in m.iter().enumerate() {
                    if i > 0 {
                        out.push(',');
                    }
                    write_json_str(k, out);
                    out.push(':');
                    v.write_json(out);
                }
                out.push('}');
            }
        }
    }
}

fn write_json_str(s: &str, out: &mut String) {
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
}

struct JsonParser<'a> {
    bytes: &'a [u8],
    pos: usize,
}

impl<'a> JsonParser<'a> {
    fn new(s: &'a str) -> Self {
        Self {
            bytes: s.as_bytes(),
            pos: 0,
        }
    }
    fn line_col(&self) -> (usize, usize) {
        let mut line = 1usize;
        let mut col = 1usize;
        for &b in &self.bytes[..self.pos.min(self.bytes.len())] {
            if b == b'\n' {
                line += 1;
                col = 1;
            } else {
                col += 1;
            }
        }
        (line, col)
    }
    fn err(&self, msg: &str) -> String {
        let (line, col) = self.line_col();
        format!("{} at line {}, col {}", msg, line, col)
    }
    fn skip_ws(&mut self) {
        while self.pos < self.bytes.len() && self.bytes[self.pos].is_ascii_whitespace() {
            self.pos += 1;
        }
    }
    fn peek(&self) -> Option<u8> {
        self.bytes.get(self.pos).copied()
    }
    fn parse_value(&mut self) -> Result<Json, String> {
        self.skip_ws();
        match self.peek() {
            Some(b'{') => self.parse_obj(),
            Some(b'[') => self.parse_arr(),
            Some(b'"') => self.parse_str().map(Json::Str),
            Some(b't') => self.expect_kw(b"true", Json::Bool(true)),
            Some(b'f') => self.expect_kw(b"false", Json::Bool(false)),
            Some(b'n') => self.expect_kw(b"null", Json::Null),
            Some(b'-') | Some(b'0'..=b'9') => self.parse_num(),
            _ => Err(self.err("Expecting value")),
        }
    }
    fn expect_kw(&mut self, kw: &[u8], val: Json) -> Result<Json, String> {
        if self.bytes[self.pos..].starts_with(kw) {
            self.pos += kw.len();
            Ok(val)
        } else {
            Err(self.err("Unexpected token"))
        }
    }
    fn parse_str(&mut self) -> Result<String, String> {
        if self.peek() != Some(b'"') {
            return Err(self.err("Expecting property name enclosed in double quotes"));
        }
        self.pos += 1;
        let mut out = String::new();
        while self.pos < self.bytes.len() {
            let b = self.bytes[self.pos];
            if b == b'"' {
                self.pos += 1;
                return Ok(out);
            }
            if b < 0x20 {
                return Err(self.err("Invalid control character"));
            }
            if b == b'\\' {
                self.pos += 1;
                if self.pos >= self.bytes.len() {
                    return Err(self.err("Unterminated escape"));
                }
                match self.bytes[self.pos] {
                    b'"' => out.push('"'),
                    b'\\' => out.push('\\'),
                    b'/' => out.push('/'),
                    b'b' => out.push('\u{0008}'),
                    b'f' => out.push('\u{000C}'),
                    b'n' => out.push('\n'),
                    b'r' => out.push('\r'),
                    b't' => out.push('\t'),
                    b'u' => {
                        if self.pos + 4 >= self.bytes.len() {
                            return Err(self.err("Invalid \\uXXXX escape"));
                        }
                        let hex = std::str::from_utf8(&self.bytes[self.pos + 1..self.pos + 5])
                            .map_err(|_| self.err("Invalid \\uXXXX escape"))?;
                        let code = u32::from_str_radix(hex, 16)
                            .map_err(|_| self.err("Invalid \\uXXXX escape"))?;
                        self.pos += 4;
                        if (0xD800..=0xDBFF).contains(&code)
                            && self.pos + 6 < self.bytes.len()
                            && self.bytes[self.pos + 1] == b'\\'
                            && self.bytes[self.pos + 2] == b'u'
                        {
                            if let Ok(hex2) =
                                std::str::from_utf8(&self.bytes[self.pos + 3..self.pos + 7])
                            {
                                if let Ok(low) = u32::from_str_radix(hex2, 16) {
                                    if (0xDC00..=0xDFFF).contains(&low) {
                                        let cp =
                                            0x10000 + (((code - 0xD800) << 10) | (low - 0xDC00));
                                        if let Some(ch) = char::from_u32(cp) {
                                            out.push(ch);
                                            self.pos += 6;
                                            self.pos += 1;
                                            continue;
                                        }
                                    }
                                }
                            }
                        }
                        if let Some(ch) = char::from_u32(code) {
                            out.push(ch);
                        }
                    }
                    _ => return Err(self.err("Invalid \\escape")),
                }
                self.pos += 1;
            } else {
                let start = self.pos;
                while self.pos < self.bytes.len()
                    && self.bytes[self.pos] != b'"'
                    && self.bytes[self.pos] != b'\\'
                    && self.bytes[self.pos] >= 0x20
                {
                    self.pos += 1;
                }
                let slice = std::str::from_utf8(&self.bytes[start..self.pos])
                    .map_err(|_| self.err("Invalid UTF-8"))?;
                out.push_str(slice);
            }
        }
        Err(self.err("Unterminated string"))
    }
    fn parse_num(&mut self) -> Result<Json, String> {
        let start = self.pos;
        if self.peek() == Some(b'-') {
            self.pos += 1;
        }
        match self.peek() {
            Some(b'0') => self.pos += 1,
            Some(b'1'..=b'9') => {
                while matches!(self.peek(), Some(b'0'..=b'9')) {
                    self.pos += 1;
                }
            }
            _ => return Err(self.err("Invalid number")),
        }
        if self.peek() == Some(b'.') {
            self.pos += 1;
            if !matches!(self.peek(), Some(b'0'..=b'9')) {
                return Err(self.err("Invalid fractional number"));
            }
            while matches!(self.peek(), Some(b'0'..=b'9')) {
                self.pos += 1;
            }
        }
        if matches!(self.peek(), Some(b'e' | b'E')) {
            self.pos += 1;
            if matches!(self.peek(), Some(b'+' | b'-')) {
                self.pos += 1;
            }
            if !matches!(self.peek(), Some(b'0'..=b'9')) {
                return Err(self.err("Invalid exponent"));
            }
            while matches!(self.peek(), Some(b'0'..=b'9')) {
                self.pos += 1;
            }
        }
        let s = std::str::from_utf8(&self.bytes[start..self.pos])
            .map_err(|_| self.err("Invalid number"))?;
        let n: f64 = s.parse().map_err(|_| self.err("Invalid number"))?;
        Ok(Json::Num(n))
    }
    fn parse_arr(&mut self) -> Result<Json, String> {
        self.pos += 1;
        let mut items = Vec::new();
        self.skip_ws();
        if self.peek() == Some(b']') {
            self.pos += 1;
            return Ok(Json::Arr(items));
        }
        loop {
            items.push(self.parse_value()?);
            self.skip_ws();
            match self.peek() {
                Some(b',') => self.pos += 1,
                Some(b']') => {
                    self.pos += 1;
                    return Ok(Json::Arr(items));
                }
                _ => return Err(self.err("Expecting ',' delimiter")),
            }
        }
    }
    fn parse_obj(&mut self) -> Result<Json, String> {
        self.pos += 1;
        let mut map = BTreeMap::new();
        self.skip_ws();
        if self.peek() == Some(b'}') {
            self.pos += 1;
            return Ok(Json::Obj(map));
        }
        loop {
            self.skip_ws();
            let k = self.parse_str()?;
            self.skip_ws();
            if self.peek() != Some(b':') {
                return Err(self.err("Expecting ':' delimiter"));
            }
            self.pos += 1;
            let v = self.parse_value()?;
            map.insert(k, v);
            self.skip_ws();
            match self.peek() {
                Some(b',') => self.pos += 1,
                Some(b'}') => {
                    self.pos += 1;
                    return Ok(Json::Obj(map));
                }
                _ => return Err(self.err("Expecting ',' delimiter")),
            }
        }
    }
}

fn parse_json(s: &str) -> Result<Json, String> {
    let mut p = JsonParser::new(s);
    let v = p.parse_value()?;
    p.skip_ws();
    if p.pos != p.bytes.len() {
        return Err(p.err("Extra data"));
    }
    Ok(v)
}

// ---------------------------------------------------------------------------
// Shared Hook State & Utilities
// ---------------------------------------------------------------------------

#[derive(Clone, Debug, Default)]
struct HookState {
    errors: BTreeMap<String, Vec<String>>,
    surfaced_errors: BTreeMap<String, Vec<String>>,
    pending_cargo: Vec<String>,
}

impl HookState {
    fn from_json(v: &Json) -> Self {
        let mut st = Self::default();
        if let Some(m) = v.get("errors").and_then(Json::as_obj) {
            for (k, val) in m {
                if let Some(arr) = val.as_arr() {
                    let list: Vec<String> = arr
                        .iter()
                        .filter_map(|x| x.as_str().map(String::from))
                        .collect();
                    if !list.is_empty() {
                        st.errors.insert(k.clone(), list);
                    }
                }
            }
        }
        if let Some(m) = v.get("surfaced_errors").and_then(Json::as_obj) {
            for (k, val) in m {
                if let Some(arr) = val.as_arr() {
                    let list: Vec<String> = arr
                        .iter()
                        .filter_map(|x| x.as_str().map(String::from))
                        .collect();
                    if !list.is_empty() {
                        st.surfaced_errors.insert(k.clone(), list);
                    }
                }
            }
        }
        if let Some(arr) = v.get("pending_cargo").and_then(Json::as_arr) {
            for x in arr {
                if let Some(s) = x.as_str() {
                    st.pending_cargo.push(s.to_string());
                }
            }
        }
        st
    }

    fn to_json(&self) -> Json {
        let mut errs = BTreeMap::new();
        for (k, v) in &self.errors {
            errs.insert(k.clone(), Json::Arr(v.iter().cloned().map(Json::Str).collect()));
        }
        let mut surf = BTreeMap::new();
        for (k, v) in &self.surfaced_errors {
            surf.insert(k.clone(), Json::Arr(v.iter().cloned().map(Json::Str).collect()));
        }
        let mut root = BTreeMap::new();
        root.insert("errors".into(), Json::Obj(errs));
        root.insert("surfaced_errors".into(), Json::Obj(surf));
        root.insert(
            "pending_cargo".into(),
            Json::Arr(self.pending_cargo.iter().cloned().map(Json::Str).collect()),
        );
        Json::Obj(root)
    }
}

fn state_dir_path() -> PathBuf {
    env::var("AGY_HOOK_STATE_DIR")
        .ok()
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from("/tmp"))
}

fn state_file_for(payload: &Json, base_dir: &Path) -> PathBuf {
    let raw_conv = payload
        .get("conversationId")
        .and_then(Json::as_str)
        .filter(|s| !s.is_empty())
        .unwrap_or("default");
    let mut safe = String::new();
    let mut prev_us = false;
    for ch in raw_conv.chars() {
        if ch.is_ascii_alphanumeric() || matches!(ch, '_' | '.' | '-') {
            safe.push(ch);
            prev_us = false;
        } else if !prev_us {
            safe.push('_');
            prev_us = true;
        }
        if safe.len() >= 80 {
            break;
        }
    }
    if safe.is_empty() {
        safe.push_str("default");
    }
    base_dir.join(format!("agy-hook-state-{}.json", safe))
}

fn load_state(path: &Path) -> HookState {
    let Ok(txt) = fs::read_to_string(path) else {
        return HookState::default();
    };
    parse_json(&txt)
        .map(|v| HookState::from_json(&v))
        .unwrap_or_default()
}

fn save_state(path: &Path, st: &HookState) {
    if st.errors.is_empty() && st.pending_cargo.is_empty() {
        let _ = fs::remove_file(path);
        return;
    }
    if let Some(parent) = path.parent() {
        let _ = fs::create_dir_all(parent);
    }
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .subsec_nanos();
    let fname = path
        .file_name()
        .and_then(|s| s.to_str())
        .unwrap_or("state.json");
    let tmp = path.with_file_name(format!(".{}.{}.{}.tmp", fname, std::process::id(), nanos));
    if fs::write(&tmp, st.to_json().to_json_string()).is_ok() {
        let _ = fs::rename(&tmp, path);
    }
    let _ = fs::remove_file(&tmp);
}

fn extract_file_path(args: &Json) -> String {
    for key in ["Path", "TargetFile", "AbsolutePath", "path"] {
        if let Some(s) = args.get(key).and_then(Json::as_str) {
            let t = s.trim();
            if !t.is_empty() {
                return t.to_string();
            }
        }
    }
    String::new()
}

fn extract_command_line(args: &Json) -> String {
    for key in ["CommandLine", "command"] {
        if let Some(s) = args.get(key).and_then(Json::as_str) {
            if !s.trim().is_empty() {
                return s.to_string();
            }
        }
    }
    String::new()
}

fn resolve_path(raw: &str, cwd: Option<&str>) -> PathBuf {
    let p = PathBuf::from(raw);
    if !p.is_absolute() {
        if let Some(c) = cwd {
            if !c.is_empty() {
                return PathBuf::from(c).join(p);
            }
        }
    }
    p
}

fn workspace_root() -> PathBuf {
    if let Ok(exe) = env::current_exe() {
        if let Some(hooks_dir) = exe.parent() {
            if let Some(scripts_dir) = hooks_dir.parent() {
                if let Some(ws) = scripts_dir.parent() {
                    if ws.join(".agents").is_dir() {
                        return ws.to_path_buf();
                    }
                }
            }
        }
    }
    PathBuf::from(env::var("HOME").unwrap_or_else(|_| "/tmp".into())).join("antigravity")
}

fn which_bin(name: &str) -> Option<String> {
    if let Some(path_var) = env::var_os("PATH") {
        for dir in env::split_paths(&path_var) {
            let cand = dir.join(name);
            if let Ok(meta) = fs::metadata(&cand) {
                if meta.is_file() && (meta.permissions().mode() & 0o111 != 0) {
                    return Some(cand.to_string_lossy().into_owned());
                }
            }
        }
    }
    None
}

fn find_ruff_bin() -> Option<String> {
    if let Some(p) = which_bin("ruff") {
        return Some(p);
    }
    if let Ok(home) = env::var("HOME") {
        let local = PathBuf::from(home).join(".local/bin/ruff");
        if let Ok(meta) = fs::metadata(&local) {
            if meta.is_file() && (meta.permissions().mode() & 0o111 != 0) {
                return Some(local.to_string_lossy().into_owned());
            }
        }
    }
    None
}

fn run_cmd_timeout(bin: &str, args: &[&str], timeout: Duration) -> Result<(i32, String, String), String> {
    let mut child = Command::new(bin)
        .args(args)
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::piped())
        .spawn()
        .map_err(|e| e.to_string())?;
    let mut out_p = child.stdout.take();
    let mut err_p = child.stderr.take();
    let h_out = thread::spawn(move || {
        let mut s = String::new();
        if let Some(ref mut p) = out_p {
            let _ = p.read_to_string(&mut s);
        }
        s
    });
    let h_err = thread::spawn(move || {
        let mut s = String::new();
        if let Some(ref mut p) = err_p {
            let _ = p.read_to_string(&mut s);
        }
        s
    });
    let start = Instant::now();
    let status = loop {
        match child.try_wait() {
            Ok(Some(st)) => break st,
            Ok(None) => {
                if start.elapsed() >= timeout {
                    let _ = child.kill();
                    let _ = child.wait();
                    return Err("timeout".into());
                }
                thread::sleep(Duration::from_millis(8));
            }
            Err(e) => return Err(e.to_string()),
        }
    };
    let stdout = h_out.join().unwrap_or_default();
    let stderr = h_err.join().unwrap_or_default();
    Ok((status.code().unwrap_or(-1), stdout, stderr))
}

fn utc_now_sec_iso() -> String {
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs() as i64;
    let days = secs.div_euclid(86_400);
    let sod = secs.rem_euclid(86_400);
    let hour = sod / 3600;
    let min = (sod % 3600) / 60;
    let sec = sod % 60;
    let z = days + 719_468;
    let era = if z >= 0 { z } else { z - 146_096 } / 146_097;
    let doe = (z - era * 146_097) as u64;
    let yoe = (doe - doe / 1460 + doe / 36_524 - doe / 146_096) / 365;
    let y = (yoe as i64) + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let year = y + if m <= 2 { 1 } else { 0 };
    format!(
        "{:04}-{:02}-{:02}T{:02}:{:02}:{:02}Z",
        year, m, d, hour, min, sec
    )
}

// ---------------------------------------------------------------------------
// PostToolUse Validator
// ---------------------------------------------------------------------------

fn find_cargo_root(path: &Path) -> Option<PathBuf> {
    let mut cur = if path.is_dir() {
        path.to_path_buf()
    } else {
        path.parent()?.to_path_buf()
    };
    loop {
        if cur.join("Cargo.toml").is_file() {
            return Some(fs::canonicalize(&cur).unwrap_or(cur));
        }
        if !cur.pop() {
            return None;
        }
    }
}

fn is_valid_skill_name(s: &str) -> bool {
    if s.is_empty() || s.starts_with('-') || s.ends_with('-') {
        return false;
    }
    let mut prev_dash = false;
    for b in s.bytes() {
        if b == b'-' {
            if prev_dash {
                return false;
            }
            prev_dash = true;
        } else if b.is_ascii_lowercase() || b.is_ascii_digit() {
            prev_dash = false;
        } else {
            return false;
        }
    }
    true
}

fn validate_skill_md(path: &Path) -> Vec<String> {
    let Ok(text) = fs::read_to_string(path) else {
        return Vec::new();
    };
    let Some(rest) = text.strip_prefix("---\n") else {
        return vec!["Missing YAML frontmatter block (`--- ... ---`).".into()];
    };
    let end_pos = rest
        .find("\n---\n")
        .or_else(|| if rest.ends_with("\n---") { Some(rest.len() - 4) } else { None });
    let Some(end) = end_pos else {
        return vec!["Missing YAML frontmatter block (`--- ... ---`).".into()];
    };
    let fm = &rest[..end];
    let lines: Vec<&str> = fm.lines().collect();
    let mut errors = Vec::new();

    if let Some(nl) = lines.iter().find(|l| l.starts_with("name:")) {
        let name_val = nl.split_once(':').map(|(_, v)| v.trim()).unwrap_or("");
        if !is_valid_skill_name(name_val) {
            errors.push(format!(
                "Invalid skill `name` ('{}'); must be lowercase-hyphen.",
                name_val
            ));
        }
    } else {
        errors.push("Missing required `name:` field in frontmatter.".into());
    }

    if let Some(idx) = lines.iter().position(|l| l.starts_with("description:")) {
        let desc_val = lines[idx].split_once(':').map(|(_, v)| v.trim()).unwrap_or("");
        if desc_val.is_empty() || matches!(desc_val, ">" | ">-" | "|" | "|-") {
            errors.push("`description:` must be a single non-empty line (no block scalars).".into());
        }
        if idx + 1 < lines.len() && lines[idx + 1].starts_with(' ') {
            errors.push("`description:` must not span multiple lines.".into());
        }
        if desc_val.contains('"') || desc_val.contains('\'') {
            errors.push("`description:` must not contain quotes (`\"` or `'`).".into());
        }
        if desc_val.contains(": ") {
            errors.push("`description:` must not contain `: `.".into());
        }
        if desc_val.contains('<') || desc_val.contains('>') {
            errors.push("`description:` must not contain `<` or `>`.".into());
        }
    } else {
        errors.push("Missing required `description:` field in frontmatter.".into());
    }
    errors
}

fn is_zen_manifest_path(norm: &str) -> bool {
    if !norm.ends_with("/manifest.json") {
        return false;
    }
    let without_manifest = &norm[..norm.len() - "/manifest.json".len()];
    let Some((parent, ext_dir)) = without_manifest.rsplit_once('/') else {
        return false;
    };
    if !ext_dir.starts_with("zen-") || ext_dir.len() <= 4 {
        return false;
    }
    parent.ends_with("/projects") || parent.ends_with("/projects/desktop/zen-extensions")
}

fn validate_json_file(path: &Path) -> Vec<String> {
    let Ok(txt) = fs::read_to_string(path) else {
        return Vec::new();
    };
    let data = match parse_json(&txt) {
        Ok(d) => d,
        Err(e) => return vec![format!("Invalid JSON ({}).", e)],
    };
    let norm = path.to_string_lossy();
    if is_zen_manifest_path(&norm) {
        let gecko_id = data
            .get("browser_specific_settings")
            .and_then(|v| v.get("gecko"))
            .and_then(|v| v.get("id"))
            .and_then(Json::as_str)
            .map(str::trim)
            .unwrap_or("");
        if gecko_id.is_empty() {
            return vec![
                "Zen WebExtension manifest.json must preserve non-empty `browser_specific_settings.gecko.id`."
                    .into(),
            ];
        }
    }
    Vec::new()
}

fn validate_shell_file(path: &Path) -> Vec<String> {
    let p_str = path.to_string_lossy();
    match run_cmd_timeout("bash", &["-n", &p_str], Duration::from_secs(2)) {
        Ok((0, _, _)) => Vec::new(),
        Ok((_, out, err)) => {
            let combined = if !err.trim().is_empty() { err } else { out };
            let detail = combined
                .trim()
                .lines()
                .last()
                .unwrap_or("bash -n failed");
            vec![format!("Shell syntax error: {}", detail)]
        }
        Err(e) => vec![format!("Shell syntax check failed: {}", e)],
    }
}

fn validate_python_file(path: &Path) -> Vec<String> {
    let p_str = path.to_string_lossy();
    if let Some(ruff) = find_ruff_bin() {
        match run_cmd_timeout(
            &ruff,
            &[
                "check",
                "--no-cache",
                "--output-format",
                "concise",
                "--select",
                "E9,F63,F7,F82",
                &p_str,
            ],
            Duration::from_secs(2),
        ) {
            Ok((0, _, _)) => return Vec::new(),
            Ok((_, out, err)) => {
                let first = out
                    .lines()
                    .map(str::trim)
                    .find(|l| !l.is_empty() && !l.starts_with("Found "))
                    .or_else(|| err.lines().map(str::trim).find(|l| !l.is_empty()));
                if let Some(issue) = first {
                    return vec![format!("Ruff: {}", issue)];
                }
                return Vec::new();
            }
            Err(_) => return Vec::new(),
        }
    }
    match run_cmd_timeout("python3", &["-m", "py_compile", &p_str], Duration::from_secs(2)) {
        Ok((0, _, _)) => Vec::new(),
        Ok((_, _, err)) => {
            let detail = err.trim().lines().last().unwrap_or("SyntaxError");
            vec![format!("Python SyntaxError: {}", detail)]
        }
        Err(_) => Vec::new(),
    }
}

fn validate_vocabulary_file(path: &Path) -> Vec<String> {
    let script = workspace_root().join(".agents/skills/english/scripts/validate_dict.py");
    if !script.is_file() {
        return Vec::new();
    }
    let s_str = script.to_string_lossy();
    let p_str = path.to_string_lossy();
    match run_cmd_timeout("python3", &[&s_str, &p_str], Duration::from_secs(3)) {
        Ok((0, out, _)) => {
            if out.contains("Tekrar Eden Kelimeler") {
                vec!["Duplicate vocabulary entries detected by validate_dict.py.".into()]
            } else {
                Vec::new()
            }
        }
        Ok((_, out, err)) => {
            let combined = if !err.trim().is_empty() { err } else { out };
            let detail = combined
                .trim()
                .lines()
                .last()
                .unwrap_or("validate_dict.py failed");
            vec![format!("Dictionary validation failed: {}", detail)]
        }
        Err(e) => vec![format!("Dictionary validation failed: {}", e)],
    }
}

fn validate_edited_file(path: &Path) -> (Vec<String>, bool) {
    if !path.is_file() {
        return (Vec::new(), false);
    }
    let norm = path.to_string_lossy();
    let name = path.file_name().and_then(|s| s.to_str()).unwrap_or("");
    let ext = path.extension().and_then(|s| s.to_str()).unwrap_or("");

    if norm.ends_with("/SKILL.md") && norm.contains("/.agents/skills/") {
        return (validate_skill_md(path), false);
    }
    if ext == "json" {
        return (validate_json_file(path), false);
    }
    if ext == "py" {
        return (validate_python_file(path), false);
    }
    if ext == "sh" {
        return (validate_shell_file(path), false);
    }
    if DICT_FILENAMES.contains(&name) {
        return (validate_vocabulary_file(path), false);
    }
    if ext == "rs" {
        return (Vec::new(), true);
    }
    (Vec::new(), false)
}

fn split_shell_segments(cmd: &str) -> Vec<&str> {
    let mut segs = Vec::new();
    let mut start = 0;
    let bytes = cmd.as_bytes();
    let mut in_single = false;
    let mut in_double = false;
    let mut i = 0;
    while i < bytes.len() {
        match bytes[i] {
            b'\'' if !in_double => in_single = !in_single,
            b'"' if !in_single => in_double = !in_double,
            b'\\' if !in_single && i + 1 < bytes.len() => i += 1,
            b';' | b'&' | b'|' | b'\n' if !in_single && !in_double => {
                segs.push(&cmd[start..i]);
                start = i + 1;
            }
            _ => {}
        }
        i += 1;
    }
    segs.push(&cmd[start..]);
    segs
}

fn is_env_assignment(tok: &str) -> bool {
    if let Some((k, _)) = tok.split_once('=') {
        !k.is_empty() && k.bytes().all(|b| b.is_ascii_alphanumeric() || b == b'_')
    } else {
        false
    }
}

fn skip_verify_wrappers<'a>(toks: &mut std::iter::Peekable<std::str::SplitWhitespace<'a>>) {
    while let Some(&t) = toks.peek() {
        if t == "sudo" || t == "env" || is_env_assignment(t) {
            toks.next();
        } else if t == "rtk" {
            toks.next();
            while let Some(&f) = toks.peek() {
                if f.starts_with('-') {
                    toks.next();
                } else {
                    break;
                }
            }
            if matches!(
                toks.peek(),
                Some(&"bypass" | &"proxy" | &"err" | &"test" | &"summary")
            ) {
                toks.next();
            }
        } else {
            break;
        }
    }
}

fn cmd_has_cargo_verify(cmd: &str) -> bool {
    for seg in split_shell_segments(cmd) {
        let mut toks = seg.split_whitespace().peekable();
        skip_verify_wrappers(&mut toks);
        if toks.next() == Some("cargo") {
            if let Some(sub) = toks.next() {
                if matches!(sub, "check" | "test" | "clippy" | "build" | "nextest") {
                    return true;
                }
            }
        }
    }
    false
}

fn cmd_has_rustc(cmd: &str) -> bool {
    for seg in split_shell_segments(cmd) {
        let mut toks = seg.split_whitespace().peekable();
        skip_verify_wrappers(&mut toks);
        if toks.next() == Some("rustc") {
            return true;
        }
    }
    false
}

fn extract_manifest_path_arg(cmd: &str) -> Option<String> {
    let toks: Vec<&str> = cmd.split_whitespace().collect();
    for (i, t) in toks.iter().enumerate() {
        if let Some(val) = t.strip_prefix("--manifest-path=") {
            return Some(val.trim_matches(|c| c == '"' || c == '\'').to_string());
        }
        if *t == "--manifest-path" {
            if let Some(val) = toks.get(i + 1) {
                return Some(val.trim_matches(|c| c == '"' || c == '\'').to_string());
            }
        }
    }
    None
}

fn process_posttool_payload(payload: &Json, state_dir: &Path) {
    if payload
        .get("error")
        .and_then(Json::as_str)
        .map(|s| !s.trim().is_empty())
        .unwrap_or(false)
    {
        return;
    }

    let Some(tool_call) = payload.get("toolCall") else {
        return;
    };
    let tool_name = tool_call.get("name").and_then(Json::as_str).unwrap_or("");
    let empty_obj = Json::Obj(BTreeMap::new());
    let args = tool_call.get("args").unwrap_or(&empty_obj);
    let cwd = payload.get("cwd").and_then(Json::as_str);

    if !WRITE_FILE_TOOLS.contains(&tool_name) && tool_name != "run_command" {
        return;
    }

    let state_path = state_file_for(payload, state_dir);
    let mut state = load_state(&state_path);

    if WRITE_FILE_TOOLS.contains(&tool_name) {
        let raw_path = extract_file_path(args);
        if raw_path.is_empty() {
            return;
        }
        let target = resolve_path(&raw_path, cwd);
        let key = fs::canonicalize(&target)
            .unwrap_or_else(|_| target.clone())
            .to_string_lossy()
            .into_owned();
        let (errors, needs_cargo) = validate_edited_file(&target);
        if !errors.is_empty() {
            state.errors.insert(key.clone(), errors);
            state.surfaced_errors.remove(&key);
        } else {
            state.errors.remove(&key);
            state.surfaced_errors.remove(&key);
        }
        if needs_cargo && !state.pending_cargo.contains(&key) {
            state.pending_cargo.push(key);
        }
        save_state(&state_path, &state);
    } else if tool_name == "run_command" && !state.pending_cargo.is_empty() {
        let cmd = extract_command_line(args);
        if cmd_has_cargo_verify(&cmd) {
            let verified_root = if let Some(mp) = extract_manifest_path_arg(&cmd) {
                find_cargo_root(&resolve_path(&mp, cwd))
            } else if let Some(c) = cwd {
                find_cargo_root(Path::new(c))
            } else {
                None
            };
            if let Some(vroot) = verified_root {
                state
                    .pending_cargo
                    .retain(|p| find_cargo_root(Path::new(p)).as_ref() != Some(&vroot));
            } else {
                state.pending_cargo.clear();
            }
            save_state(&state_path, &state);
        } else if cmd_has_rustc(&cmd) {
            let before = state.pending_cargo.len();
            state.pending_cargo.retain(|p| {
                let path = Path::new(p);
                if find_cargo_root(path).is_some() {
                    return true;
                }
                let fname = path.file_name().and_then(|s| s.to_str()).unwrap_or("");
                fname.is_empty() || !cmd.contains(fname)
            });
            if state.pending_cargo.len() != before {
                save_state(&state_path, &state);
            }
        }
    }
}

// ---------------------------------------------------------------------------
// Friction Logger (redacted JSONL with rotation)
// ---------------------------------------------------------------------------

fn redact_token_prefix(s: &str, prefix: &str, min_tail: usize, repl: &str, is_tok: fn(u8) -> bool) -> String {
    let mut out = String::with_capacity(s.len());
    let bytes = s.as_bytes();
    let mut i = 0;
    while i < bytes.len() {
        let boundary = i == 0 || !bytes[i - 1].is_ascii_alphanumeric();
        if boundary && s[i..].starts_with(prefix) {
            let tail_start = i + prefix.len();
            let mut j = tail_start;
            while j < bytes.len() && is_tok(bytes[j]) {
                j += 1;
            }
            if j - tail_start >= min_tail {
                out.push_str(repl);
                i = j;
                continue;
            }
        }
        let ch = s[i..].chars().next().unwrap();
        out.push(ch);
        i += ch.len_utf8();
    }
    out
}

fn is_url_tok(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b == b'_' || b == b'-'
}

fn is_alnum(b: u8) -> bool {
    b.is_ascii_alphanumeric()
}

fn is_upper_alnum(b: u8) -> bool {
    b.is_ascii_uppercase() || b.is_ascii_digit()
}

fn redact_text(raw: &str, max_len: usize) -> String {
    let mut s = raw.split_whitespace().collect::<Vec<_>>().join(" ");

    // Private key blocks
    while let Some(b_idx) = s.find("-----BEGIN ") {
        if let Some(end_rel) = s[b_idx..].find("PRIVATE KEY-----") {
            let after_first = b_idx + end_rel + 16;
            if let Some(e2) = s[after_first..].find("-----END ") {
                if let Some(e3) = s[after_first + e2..].find("PRIVATE KEY-----") {
                    let end = after_first + e2 + e3 + 16;
                    s.replace_range(b_idx..end, "[REDACTED_KEY]");
                    continue;
                }
            }
        }
        break;
    }

    s = redact_token_prefix(&s, "AIza", 8, "AIza***", is_url_tok);
    for sk_pre in ["sk-ant-", "sk-proj-", "sk-or-", "sk-live-", "sk-test-", "sk-"] {
        s = redact_token_prefix(&s, sk_pre, 8, "sk-***", is_url_tok);
    }
    for gh_pre in ["ghp_", "gho_", "ghu_", "ghs_", "ghr_"] {
        s = redact_token_prefix(&s, gh_pre, 8, "gh***", is_alnum);
    }
    s = redact_token_prefix(&s, "AKIA", 8, "AKIA***", is_upper_alnum);

    // Bearer tokens & KEY=val secrets
    let words: Vec<&str> = s.split(' ').collect();
    let mut out_words: Vec<String> = Vec::with_capacity(words.len());
    let mut i = 0;
    while i < words.len() {
        let w = words[i];
        let trimmed_w = w.trim_start_matches(|c| matches!(c, '\'' | '"' | '(' | '['));
        if trimmed_w.eq_ignore_ascii_case("bearer") && i + 1 < words.len() {
            let next_raw = words[i + 1];
            let next_clean = next_raw.trim_matches(|c| matches!(c, '\'' | '"' | ')' | ']' | ',' | ';'));
            if next_clean.len() >= 8 {
                let trail = &next_raw[next_raw.len() - (next_raw.len() - next_raw.trim_end_matches(|c| matches!(c, '\'' | '"' | ')' | ']' | ',' | ';')).len())..];
                out_words.push(format!("{} ***{}", w, trail));
                i += 2;
                continue;
            }
        }
        if let Some((k, v)) = w.split_once('=') {
            let ku = k.to_ascii_uppercase();
            let sensitive = ["TOKEN", "SECRET", "PASSWORD", "API_KEY", "PASSWD", "AUTH"]
                .iter()
                .any(|kw| ku.contains(kw));
            if sensitive && !v.is_empty() {
                out_words.push(format!("{}=***", k));
                i += 1;
                continue;
            }
        }
        out_words.push(w.to_string());
        i += 1;
    }
    let cleaned = out_words.join(" ");
    if cleaned.chars().count() > max_len {
        let mut trunc: String = cleaned.chars().take(max_len.saturating_sub(3)).collect();
        trunc.push_str("...");
        trunc
    } else {
        cleaned
    }
}

fn summarize_target(tool_name: &str, args: &Json) -> String {
    if tool_name == "run_command" {
        return redact_text(&extract_command_line(args), 160);
    }
    if ALL_FILE_TOOLS.contains(&tool_name) {
        return redact_text(&extract_file_path(args), 160);
    }
    if let Some(obj) = args.as_obj() {
        if !obj.is_empty() {
            let keys: Vec<&str> = obj.keys().take(8).map(String::as_str).collect();
            return format!("keys:{}", keys.join(","));
        }
    }
    String::new()
}

fn build_friction_record(payload: &Json) -> Option<Json> {
    let mut event = payload
        .get("hookEventName")
        .and_then(Json::as_str)
        .unwrap_or("")
        .to_string();
    if event.is_empty() {
        if payload.get("toolCall").is_some() {
            event = "PostToolUse".into();
        } else if payload.get("terminationReason").is_some() {
            event = "Stop".into();
        }
    }
    let conv_id: String = payload
        .get("conversationId")
        .and_then(Json::as_str)
        .unwrap_or("")
        .chars()
        .take(64)
        .collect();

    if event == "PostToolUse" {
        let err = payload
            .get("error")
            .and_then(Json::as_str)
            .unwrap_or("")
            .trim();
        if err.is_empty() {
            return None;
        }
        let empty = Json::Obj(BTreeMap::new());
        let tc = payload.get("toolCall").unwrap_or(&empty);
        let tool_name = tc.get("name").and_then(Json::as_str).unwrap_or("unknown");
        let args = tc.get("args").unwrap_or(&empty);
        let cwd = payload.get("cwd").and_then(Json::as_str).unwrap_or("");
        let mut m = BTreeMap::new();
        m.insert("ts".into(), Json::Str(utc_now_sec_iso()));
        m.insert("event".into(), Json::Str("PostToolUse".into()));
        m.insert("conversationId".into(), Json::Str(conv_id));
        m.insert("tool".into(), Json::Str(tool_name.into()));
        m.insert("target".into(), Json::Str(summarize_target(tool_name, args)));
        m.insert("error".into(), Json::Str(redact_text(err, 240)));
        m.insert("cwd".into(), Json::Str(redact_text(cwd, 160)));
        return Some(Json::Obj(m));
    }

    if event == "Stop" {
        let reason = payload
            .get("terminationReason")
            .and_then(Json::as_str)
            .unwrap_or("");
        let err = payload
            .get("error")
            .and_then(Json::as_str)
            .unwrap_or("")
            .trim();
        if !ABNORMAL_STOP_REASONS.contains(&reason) && err.is_empty() {
            return None;
        }
        let exec_num = payload.get("executionNum").and_then(Json::as_i64).unwrap_or(0);
        let mut m = BTreeMap::new();
        m.insert("ts".into(), Json::Str(utc_now_sec_iso()));
        m.insert("event".into(), Json::Str("Stop".into()));
        m.insert("conversationId".into(), Json::Str(conv_id));
        m.insert("terminationReason".into(), Json::Str(reason.into()));
        m.insert("error".into(), Json::Str(redact_text(err, 240)));
        m.insert("executionNum".into(), Json::Num(exec_num as f64));
        return Some(Json::Obj(m));
    }

    None
}

fn friction_log_path() -> PathBuf {
    env::var("AGY_FRICTION_LOG")
        .ok()
        .filter(|s| !s.is_empty())
        .map(PathBuf::from)
        .unwrap_or_else(|| workspace_root().join("logs/agent-friction.jsonl"))
}

fn record_friction_payload(payload: &Json, log_path: &Path) {
    let Some(rec) = build_friction_record(payload) else {
        return;
    };
    if let Some(parent) = log_path.parent() {
        let _ = fs::create_dir_all(parent);
    }
    if let Ok(mut f) = OpenOptions::new().create(true).append(true).open(log_path) {
        let _ = writeln!(f, "{}", rec.to_json_string());
    }
    if let Ok(txt) = fs::read_to_string(log_path) {
        let lines: Vec<&str> = txt.lines().collect();
        if lines.len() > MAX_LOG_LINES {
            let kept = format!("{}\n", lines[lines.len() - TRIM_KEEP_LINES..].join("\n"));
            let tmp = log_path.with_file_name(format!(".friction.{}.tmp", std::process::id()));
            if fs::write(&tmp, kept).is_ok() {
                let _ = fs::rename(&tmp, log_path);
            }
            let _ = fs::remove_file(&tmp);
        }
    }
}

// ---------------------------------------------------------------------------
// PreInvocation & Stop Hooks
// ---------------------------------------------------------------------------

fn build_preinvocation_response(payload: &Json, state_dir: &Path) -> Json {
    let state_path = state_file_for(payload, state_dir);
    if !state_path.is_file() {
        return Json::Obj(BTreeMap::new());
    }
    let mut state = load_state(&state_path);
    let mut pending: Vec<(String, Vec<String>)> = Vec::new();
    for (k, v) in &state.errors {
        if state.surfaced_errors.get(k) != Some(v) {
            pending.push((k.clone(), v.clone()));
        }
    }
    if pending.is_empty() {
        return Json::Obj(BTreeMap::new());
    }
    let mut lines = vec![
        "[PostToolUse Validator] Son dosya düzenlemelerinde doğrulama hatası tespit edildi:".to_string(),
    ];
    for (fp, errs) in &pending {
        for err in errs {
            lines.push(format!("- {}: {}", fp, err));
        }
        state.surfaced_errors.insert(fp.clone(), errs.clone());
    }
    save_state(&state_path, &state);

    let mut inner = BTreeMap::new();
    inner.insert("systemMessage".into(), Json::Str(lines.join("\n")));
    let mut step = BTreeMap::new();
    step.insert("systemMessage".into(), Json::Obj(inner));
    let mut resp = BTreeMap::new();
    resp.insert("injectSteps".into(), Json::Arr(vec![Json::Obj(step)]));
    Json::Obj(resp)
}

fn evaluate_stop_payload(payload: &Json, state_dir: &Path) -> Json {
    if payload
        .get("continuationActive")
        .and_then(Json::as_bool)
        .unwrap_or(false)
    {
        return Json::Obj(BTreeMap::new());
    }
    if payload.get("terminationReason").and_then(Json::as_str) != Some("NO_TOOL_CALL") {
        return Json::Obj(BTreeMap::new());
    }
    let state_path = state_file_for(payload, state_dir);
    if !state_path.is_file() {
        return Json::Obj(BTreeMap::new());
    }
    let mut state = load_state(&state_path);
    if state.errors.is_empty() && state.pending_cargo.is_empty() {
        return Json::Obj(BTreeMap::new());
    }

    let mut reasons = Vec::new();
    if !state.errors.is_empty() {
        let keys: Vec<&str> = state.errors.keys().map(String::as_str).collect();
        reasons.push(format!("Doğrulama hatası kalan dosyalar: {}", keys.join(", ")));
    }
    if !state.pending_cargo.is_empty() {
        reasons.push(format!(
            "Henüz cargo check/test çalıştırılmamış Rust dosyaları: {}",
            state.pending_cargo.join(", ")
        ));
    }

    state.errors.clear();
    state.surfaced_errors.clear();
    state.pending_cargo.clear();
    save_state(&state_path, &state);

    let mut resp = BTreeMap::new();
    resp.insert("decision".into(), Json::Str("continue".into()));
    resp.insert(
        "reason".into(),
        Json::Str(format!("Durmadan önce kontrol et: {}", reasons.join(" | "))),
    );
    Json::Obj(resp)
}

// ---------------------------------------------------------------------------
// Entrypoint
// ---------------------------------------------------------------------------

fn read_stdin_payload() -> Option<Json> {
    let mut raw = String::new();
    if io::stdin().read_to_string(&mut raw).is_err() {
        return None;
    }
    if raw.trim().is_empty() {
        return Some(Json::Obj(BTreeMap::new()));
    }
    match parse_json(&raw) {
        Ok(v @ Json::Obj(_)) => Some(v),
        _ => None,
    }
}

fn main() {
    let mode = env::args().nth(1).unwrap_or_default();
    let state_dir = state_dir_path();
    let log_path = friction_log_path();

    let Some(payload) = read_stdin_payload() else {
        println!("{{}}");
        return;
    };

    match mode.as_str() {
        "posttool" => {
            process_posttool_payload(&payload, &state_dir);
            record_friction_payload(&payload, &log_path);
            println!("{{}}");
        }
        "preinvocation" => {
            let resp = build_preinvocation_response(&payload, &state_dir);
            println!("{}", resp.to_json_string());
        }
        "stop" => {
            record_friction_payload(&payload, &log_path);
            let resp = evaluate_stop_payload(&payload, &state_dir);
            println!("{}", resp.to_json_string());
        }
        _ => {
            eprintln!("Usage: agy-hooks <posttool|preinvocation|stop>");
            std::process::exit(2);
        }
    }
}

// ---------------------------------------------------------------------------
// Unit tests
// ---------------------------------------------------------------------------

#[cfg(test)]
mod tests {
    use super::*;

    fn mk_tmp(tag: &str) -> PathBuf {
        let nanos = SystemTime::now()
            .duration_since(UNIX_EPOCH)
            .unwrap()
            .as_nanos();
        let dir = env::temp_dir().join(format!("agy_hooks_t_{}_{}", tag, nanos));
        fs::create_dir_all(&dir).unwrap();
        dir
    }

    #[test]
    fn test_skill_md_and_zen_manifest_validation() {
        let tmp = mk_tmp("skill");
        let skill_dir = tmp.join(".agents/skills/demo-skill");
        fs::create_dir_all(&skill_dir).unwrap();
        let skill_md = skill_dir.join("SKILL.md");
        fs::write(&skill_md, "---\nname: BadName\ndescription: \"quoted: bad <tag>\"\n---\n").unwrap();
        let (errs, needs_cargo) = validate_edited_file(&skill_md);
        assert!(!needs_cargo);
        assert!(errs.len() >= 3);

        fs::write(&skill_md, "---\nname: demo-skill\ndescription: Clean one line.\n---\n").unwrap();
        assert!(validate_edited_file(&skill_md).0.is_empty());

        let ext_dir = tmp.join("projects/zen-cleanlink");
        fs::create_dir_all(&ext_dir).unwrap();
        let mf = ext_dir.join("manifest.json");
        fs::write(&mf, r#"{"manifest_version":2,"browser_specific_settings":null}"#).unwrap();
        assert_eq!(validate_edited_file(&mf).0.len(), 1);
        fs::write(&mf, r#"{"manifest_version":2,"browser_specific_settings":{"gecko":{"id":"x@local"}}}"#).unwrap();
        assert!(validate_edited_file(&mf).0.is_empty());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_posttool_preinvocation_stop_lifecycle() {
        let tmp = mk_tmp("life");
        let bad_json = tmp.join("broken.json");
        fs::write(&bad_json, "{bad").unwrap();

        let p = parse_json(&format!(
            r#"{{"conversationId":"c1","toolCall":{{"name":"write_file","args":{{"Path":"{}"}}}}}}"#,
            bad_json.display()
        ))
        .unwrap();
        process_posttool_payload(&p, &tmp);

        let pre1 = build_preinvocation_response(&p, &tmp);
        assert!(pre1.get("injectSteps").is_some());
        let pre2 = build_preinvocation_response(&p, &tmp);
        assert!(pre2.get("injectSteps").is_none());

        let stop_p = parse_json(
            r#"{"conversationId":"c1","terminationReason":"NO_TOOL_CALL","continuationActive":false}"#,
        )
        .unwrap();
        let st = evaluate_stop_payload(&stop_p, &tmp);
        assert_eq!(st.get("decision").and_then(Json::as_str), Some("continue"));
        assert!(evaluate_stop_payload(&stop_p, &tmp).get("decision").is_none());
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_cargo_scope_and_rustc_clear() {
        let tmp = mk_tmp("cargo");
        let rs_file = tmp.join("solo.rs");
        fs::write(&rs_file, "fn main() {}\n").unwrap();
        let edit_p = parse_json(&format!(
            r#"{{"conversationId":"c2","toolCall":{{"name":"edit_file","args":{{"Path":"{}"}}}}}}"#,
            rs_file.display()
        ))
        .unwrap();
        process_posttool_payload(&edit_p, &tmp);

        // False positive grep must not clear
        let grep_p = parse_json(
            r#"{"conversationId":"c2","toolCall":{"name":"run_command","args":{"CommandLine":"grep -n 'cargo test' README.md"}}}"#,
        )
        .unwrap();
        process_posttool_payload(&grep_p, &tmp);
        assert!(!load_state(&state_file_for(&edit_p, &tmp)).pending_cargo.is_empty());

        // rustc clears standalone .rs
        let rustc_p = parse_json(&format!(
            r#"{{"conversationId":"c2","toolCall":{{"name":"run_command","args":{{"CommandLine":"rustc -O {} -o /tmp/x"}}}}}}"#,
            rs_file.display()
        ))
        .unwrap();
        process_posttool_payload(&rustc_p, &tmp);
        assert!(load_state(&state_file_for(&edit_p, &tmp)).pending_cargo.is_empty());

        // rtk wrapper & cargo nextest matching
        assert!(cmd_has_cargo_verify("rtk cargo test"));
        assert!(cmd_has_cargo_verify("rtk cargo nextest run"));
        assert!(cmd_has_cargo_verify("rtk bypass cargo clippy -- -D warnings"));
        assert!(cmd_has_cargo_verify("cargo nextest run"));
        assert!(cmd_has_rustc("rtk rustc -O solo.rs"));
        assert!(!cmd_has_cargo_verify("rtk grep -n 'cargo test' README.md"));
        let _ = fs::remove_dir_all(&tmp);
    }

    #[test]
    fn test_redaction() {
        let s = redact_text("curl -H 'Bearer secret12345678' API_KEY=mysecret AIza1234567890abcd", 200);
        assert!(s.contains("Bearer ***"));
        assert!(s.contains("API_KEY=***"));
        assert!(s.contains("AIza***"));
        assert!(!s.contains("secret12345678"));
        assert!(!s.contains("mysecret"));
    }
}
