// Antigravity PreToolUse safety guard (zero-dependency Rust implementation).
// Parity-tested against scripts/hooks/pretool_safety_guard.py and
// scripts/tests/test_pretool_safety_guard.py.
//
// Build:
//   rustc -O -C strip=symbols scripts/hooks/safety_guard.rs -o scripts/hooks/agy-safety-guard

use std::collections::BTreeMap;
use std::io::{self, Read, Write};

// --- Minimal RFC 8259 JSON parser & serializer ---

#[derive(Debug, Clone)]
enum Json {
    Other,
    Str(String),
    Obj(BTreeMap<String, Json>),
}

impl Json {
    fn as_obj(&self) -> Option<&BTreeMap<String, Json>> {
        match self {
            Json::Obj(m) => Some(m),
            _ => None,
        }
    }
    fn as_str(&self) -> Option<&str> {
        match self {
            Json::Str(s) => Some(s),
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
        Self { b: s.as_bytes(), i: 0 }
    }

    fn skip_ws(&mut self) {
        while self.i < self.b.len() && matches!(self.b[self.i], b' ' | b'\t' | b'\r' | b'\n') {
            self.i += 1;
        }
    }

    fn parse_root(&mut self) -> Result<Json, String> {
        self.skip_ws();
        if self.i >= self.b.len() {
            return Ok(Json::Obj(BTreeMap::new()));
        }
        let val = self.parse_value(0)?;
        self.skip_ws();
        if self.i != self.b.len() {
            return Err("trailing characters".into());
        }
        Ok(val)
    }

    fn parse_value(&mut self, depth: usize) -> Result<Json, String> {
        if depth > 64 {
            return Err("json nesting too deep".into());
        }
        self.skip_ws();
        if self.i >= self.b.len() {
            return Err("unexpected EOF".into());
        }
        match self.b[self.i] {
            b'{' => self.parse_obj(depth + 1),
            b'[' => self.parse_arr(depth + 1),
            b'"' => self.parse_str().map(Json::Str),
            b't' => self.expect_lit(b"true", Json::Other),
            b'f' => self.expect_lit(b"false", Json::Other),
            b'n' => self.expect_lit(b"null", Json::Other),
            b'-' | b'0'..=b'9' => self.parse_num(),
            _ => Err(format!("unexpected byte at {}", self.i)),
        }
    }

    fn expect_lit(&mut self, lit: &[u8], val: Json) -> Result<Json, String> {
        if self.b[self.i..].starts_with(lit) {
            self.i += lit.len();
            Ok(val)
        } else {
            Err("invalid literal".into())
        }
    }

    fn parse_num(&mut self) -> Result<Json, String> {
        let start = self.i;
        if self.i < self.b.len() && self.b[self.i] == b'-' {
            self.i += 1;
        }
        let digits_start = self.i;
        while self.i < self.b.len() && self.b[self.i].is_ascii_digit() {
            self.i += 1;
        }
        if self.i == digits_start {
            return Err("invalid number".into());
        }
        if self.i < self.b.len() && self.b[self.i] == b'.' {
            self.i += 1;
            let frac_start = self.i;
            while self.i < self.b.len() && self.b[self.i].is_ascii_digit() {
                self.i += 1;
            }
            if self.i == frac_start {
                return Err("invalid fraction".into());
            }
        }
        if self.i < self.b.len() && matches!(self.b[self.i], b'e' | b'E') {
            self.i += 1;
            if self.i < self.b.len() && matches!(self.b[self.i], b'+' | b'-') {
                self.i += 1;
            }
            let exp_start = self.i;
            while self.i < self.b.len() && self.b[self.i].is_ascii_digit() {
                self.i += 1;
            }
            if self.i == exp_start {
                return Err("invalid exponent".into());
            }
        }
        let slice = std::str::from_utf8(&self.b[start..self.i]).map_err(|_| "utf8")?;
        let _: f64 = slice.parse().map_err(|_| "parse f64")?;
        Ok(Json::Other)
    }

    fn parse_hex4(&mut self) -> Result<u16, String> {
        if self.i + 4 > self.b.len() {
            return Err("truncated unicode escape".into());
        }
        let s = std::str::from_utf8(&self.b[self.i..self.i + 4]).map_err(|_| "utf8")?;
        self.i += 4;
        u16::from_str_radix(s, 16).map_err(|_| "bad hex".into())
    }

    fn parse_str(&mut self) -> Result<String, String> {
        if self.i >= self.b.len() || self.b[self.i] != b'"' {
            return Err("expected quote".into());
        }
        self.i += 1;
        let mut out = String::new();
        while self.i < self.b.len() {
            let start = self.i;
            while self.i < self.b.len() && self.b[self.i] != b'"' && self.b[self.i] != b'\\' {
                if self.b[self.i] < 0x20 {
                    return Err("unescaped control char".into());
                }
                self.i += 1;
            }
            if self.i > start {
                let seg = std::str::from_utf8(&self.b[start..self.i]).map_err(|_| "utf8")?;
                out.push_str(seg);
            }
            if self.i >= self.b.len() {
                return Err("unterminated string".into());
            }
            let ch = self.b[self.i];
            self.i += 1;
            if ch == b'"' {
                return Ok(out);
            }
            // Escape sequence
            if self.i >= self.b.len() {
                return Err("unterminated escape".into());
            }
            let esc = self.b[self.i];
            self.i += 1;
            match esc {
                b'"' => out.push('"'),
                b'\\' => out.push('\\'),
                b'/' => out.push('/'),
                b'b' => out.push('\u{0008}'),
                b'f' => out.push('\u{000C}'),
                b'n' => out.push('\n'),
                b'r' => out.push('\r'),
                b't' => out.push('\t'),
                b'u' => {
                    let u1 = self.parse_hex4()?;
                    if (0xD800..=0xDBFF).contains(&u1) {
                        if self.i + 2 <= self.b.len() && &self.b[self.i..self.i + 2] == b"\\u" {
                            self.i += 2;
                            let u2 = self.parse_hex4()?;
                            if (0xDC00..=0xDFFF).contains(&u2) {
                                let cp = 0x10000 + (((u1 as u32 - 0xD800) << 10) | (u2 as u32 - 0xDC00));
                                out.push(char::from_u32(cp).ok_or("bad surrogate")?);
                            } else {
                                return Err("invalid low surrogate".into());
                            }
                        } else {
                            return Err("missing low surrogate".into());
                        }
                    } else {
                        out.push(char::from_u32(u1 as u32).ok_or("bad codepoint")?);
                    }
                }
                _ => return Err("unknown escape".into()),
            }
        }
        Err("unterminated string".into())
    }

    fn parse_arr(&mut self, depth: usize) -> Result<Json, String> {
        self.i += 1;
        self.skip_ws();
        if self.i < self.b.len() && self.b[self.i] == b']' {
            self.i += 1;
            return Ok(Json::Other);
        }
        loop {
            let _ = self.parse_value(depth)?;
            self.skip_ws();
            if self.i >= self.b.len() {
                return Err("unterminated array".into());
            }
            match self.b[self.i] {
                b',' => self.i += 1,
                b']' => {
                    self.i += 1;
                    return Ok(Json::Other);
                }
                _ => return Err("expected , or ]".into()),
            }
        }
    }

    fn parse_obj(&mut self, depth: usize) -> Result<Json, String> {
        self.i += 1;
        let mut map = BTreeMap::new();
        self.skip_ws();
        if self.i < self.b.len() && self.b[self.i] == b'}' {
            self.i += 1;
            return Ok(Json::Obj(map));
        }
        loop {
            self.skip_ws();
            let key = self.parse_str()?;
            self.skip_ws();
            if self.i >= self.b.len() || self.b[self.i] != b':' {
                return Err("expected :".into());
            }
            self.i += 1;
            let val = self.parse_value(depth)?;
            map.insert(key, val);
            self.skip_ws();
            if self.i >= self.b.len() {
                return Err("unterminated object".into());
            }
            match self.b[self.i] {
                b',' => self.i += 1,
                b'}' => {
                    self.i += 1;
                    return Ok(Json::Obj(map));
                }
                _ => return Err("expected , or }".into()),
            }
        }
    }
}

fn json_escape(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for c in s.chars() {
        match c {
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

fn emit_decision(decision: &str, reason: &str) {
    let mut out = String::with_capacity(64 + reason.len());
    out.push_str("{\"decision\": ");
    out.push_str(&json_escape(decision));
    if !reason.is_empty() {
        out.push_str(", \"reason\": ");
        out.push_str(&json_escape(reason));
    }
    out.push_str("}\n");
    let _ = io::stdout().write_all(out.as_bytes());
}

// --- Safety Policy Constants ---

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

const WRAPPERS: &[&str] = &["sudo", "env", "nohup", "command", "time", "rtk"];
const SHELL_INTERPRETERS: &[&str] = &["sh", "bash", "zsh", "dash", "ksh"];
const ENV_SAFE_SUFFIXES: &[&str] = &[".example", ".sample", ".template", ".dist"];

const DANGEROUS_RM_ROOTS: &[&str] = &[
    "/",
    "/*",
    ".",
    "..",
    "./",
    "../",
    "~",
    "~/",
    "~/*",
    "$HOME",
    "$HOME/",
    "$HOME/*",
    "${HOME}",
    "${HOME}/",
    "${HOME}/*",
    "/home",
    "/root",
    "/etc",
    "/usr",
    "/var",
    "/boot",
    "/bin",
    "/sbin",
    "/lib",
    "/lib64",
    "/opt",
    "/sys",
    "/proc",
    "/dev",
    "/workspace",
    "/home/ardaaras/antigravity",
    "/home/ardaaras/agy-docker/workspace",
];

const PROTECTED_GLOB_PARENTS: &[&str] = &[
    "/home",
    "/root",
    "/etc",
    "/usr",
    "/var",
    "/boot",
    "/workspace",
    "/home/ardaaras/antigravity",
    "/home/ardaaras/agy-docker/workspace",
];

const NET_TOOLS: &[&str] = &["curl", "wget", "nc", "ncat", "socat", "scp", "rsync", "ssh"];
const SECRET_ENVS: &[&str] = &[
    "OPENAI_API_KEY",
    "GEMINI_API_KEY",
    "ANTHROPIC_API_KEY",
    "AWS_SECRET_ACCESS_KEY",
    "GH_TOKEN",
    "GITHUB_TOKEN",
];

const HOOK_SELF_SUFFIXES: &[&str] = &[
    "/.agents/hooks.json",
    "/scripts/hooks/pretool_safety_guard.py",
    "/scripts/hooks/safety_guard.rs",
    "/scripts/hooks/agy-safety-guard",
    "/scripts/hooks/posttool_validator.py",
    "/scripts/hooks/preinvocation_feedback.py",
    "/scripts/hooks/stop_verification_gate.py",
    "/scripts/hooks/session_start_context.py",
    "/scripts/hooks/hook_common.py",
    "/scripts/hooks/friction_logger.py",
    "/scripts/hooks/posttool_dispatch.py",
    "/scripts/hooks/stop_dispatch.py",
    "/scripts/hooks/fast_preinvocation.sh",
    "/scripts/hooks/fast_posttool.sh",
    "/scripts/hooks/fast_stop.sh",
    "/scripts/agent/opencode_worker.py",
];

const HOOK_MUTATION_NAMES: &[&str] = &[
    ".agents/hooks.json",
    "pretool_safety_guard.py",
    "safety_guard.rs",
    "agy-safety-guard",
    "posttool_validator.py",
    "preinvocation_feedback.py",
    "stop_verification_gate.py",
    "session_start_context.py",
    "hook_common.py",
    "friction_logger.py",
    "posttool_dispatch.py",
    "stop_dispatch.py",
    "fast_preinvocation.sh",
    "fast_posttool.sh",
    "fast_stop.sh",
    "opencode_worker.py",
];

// --- Path & Word Helpers ---

fn is_word_byte(b: u8) -> bool {
    b.is_ascii_alphanumeric() || b == b'_'
}

fn contains_word(haystack: &str, word: &str) -> bool {
    let hb = haystack.as_bytes();
    let wb = word.as_bytes();
    if wb.is_empty() || wb.len() > hb.len() {
        return false;
    }
    let mut start = 0;
    while let Some(pos) = haystack[start..].find(word) {
        let abs = start + pos;
        let left_ok = abs == 0 || !is_word_byte(hb[abs - 1]);
        let right_idx = abs + wb.len();
        let right_ok = right_idx == hb.len() || !is_word_byte(hb[right_idx]);
        if left_ok && right_ok {
            return true;
        }
        start = abs + 1;
    }
    false
}

fn posix_basename(p: &str) -> &str {
    match p.rfind('/') {
        Some(idx) => &p[idx + 1..],
        None => p,
    }
}

fn posix_normpath(path: &str) -> String {
    if path.is_empty() {
        return ".".into();
    }
    let initial_slashes = if path.starts_with("//") && !path.starts_with("///") {
        2
    } else if path.starts_with('/') {
        1
    } else {
        0
    };
    let mut comps: Vec<&str> = Vec::new();
    for comp in path.split('/') {
        if comp.is_empty() || comp == "." {
            continue;
        }
        if comp != ".." || (initial_slashes == 0 && comps.is_empty()) || comps.last() == Some(&"..") {
            comps.push(comp);
        } else if !comps.is_empty() {
            comps.pop();
        }
    }
    let mut res = String::new();
    for _ in 0..initial_slashes {
        res.push('/');
    }
    res.push_str(&comps.join("/"));
    if res.is_empty() {
        ".".into()
    } else {
        res
    }
}

fn is_identifier(s: &str) -> bool {
    let mut chars = s.chars();
    match chars.next() {
        Some(c) if c.is_ascii_alphabetic() || c == '_' => {}
        _ => return false,
    }
    chars.all(|c| c.is_ascii_alphanumeric() || c == '_')
}

// --- Pattern Detectors (Parity with Regexes in pretool_safety_guard.py) ---

fn is_fork_bomb(cmd: &str) -> bool {
    let bytes = cmd.as_bytes();
    let mut i = 0;
    while let Some(pos) = cmd[i..].find(":()") {
        let mut j = i + pos + 3;
        while j < bytes.len() && bytes[j].is_ascii_whitespace() {
            j += 1;
        }
        if j < bytes.len() && bytes[j] == b'{' {
            j += 1;
            let body_start = j;
            while j < bytes.len() && bytes[j] != b'}' {
                j += 1;
            }
            if j < bytes.len() && bytes[j] == b'}' {
                let body = &cmd[body_start..j];
                let bb = body.as_bytes();
                for k in 0..bb.len() {
                    if bb[k] == b':' {
                        let mut m = k + 1;
                        while m < bb.len() && bb[m].is_ascii_whitespace() {
                            m += 1;
                        }
                        if m < bb.len() && bb[m] == b'|' {
                            m += 1;
                            while m < bb.len() && bb[m].is_ascii_whitespace() {
                                m += 1;
                            }
                            if m < bb.len() && bb[m] == b':' {
                                return true;
                            }
                        }
                    }
                }
            }
        }
        i = i + pos + 1;
    }
    false
}

fn is_raw_disk_cmd(cmd: &str) -> bool {
    if contains_word(cmd, "wipefs") {
        return true;
    }
    // \bmkfs(?:\.[a-z0-9_]+)?\b
    let hb = cmd.as_bytes();
    let mut start = 0;
    while let Some(pos) = cmd[start..].find("mkfs") {
        let abs = start + pos;
        let left_ok = abs == 0 || !is_word_byte(hb[abs - 1]);
        if left_ok {
            let mut end = abs + 4;
            if end < hb.len() && hb[end] == b'.' {
                let fs_start = end + 1;
                let mut fs_end = fs_start;
                while fs_end < hb.len()
                    && (hb[fs_end].is_ascii_lowercase()
                        || hb[fs_end].is_ascii_digit()
                        || hb[fs_end] == b'_')
                {
                    fs_end += 1;
                }
                if fs_end > fs_start {
                    end = fs_end;
                }
            }
            if end == hb.len() || !is_word_byte(hb[end]) {
                return true;
            }
        }
        start = abs + 1;
    }
    // \bdd\b[^\n]*\bof=/dev/(?:sd|nvme|vd|hd|xvd|mmcblk|disk)
    for line in cmd.split('\n') {
        let mut s = 0;
        let lb = line.as_bytes();
        while let Some(pos) = line[s..].find("dd") {
            let abs = s + pos;
            let left_ok = abs == 0 || !is_word_byte(lb[abs - 1]);
            let right_ok = abs + 2 == lb.len() || !is_word_byte(lb[abs + 2]);
            if left_ok && right_ok {
                let rest = &line[abs + 2..];
                for dev in &["sd", "nvme", "vd", "hd", "xvd", "mmcblk", "disk"] {
                    let needle = format!("of=/dev/{}", dev);
                    let mut rs = 0;
                    let rb = rest.as_bytes();
                    while let Some(p2) = rest[rs..].find(&needle) {
                        let a2 = rs + p2;
                        if a2 == 0 || !is_word_byte(rb[a2 - 1]) {
                            return true;
                        }
                        rs = a2 + 1;
                    }
                }
            }
            s = abs + 1;
        }
    }
    false
}

fn is_delim_after(bytes: &[u8], idx: usize) -> bool {
    if idx >= bytes.len() {
        return true;
    }
    let b = bytes[idx];
    b.is_ascii_whitespace() || matches!(b, b'"' | b'\'' | b';' | b'|' | b'&' | b')' | b'>' | b'\n')
}

fn has_home_prefix_before(s: &str, slash_idx: usize) -> bool {
    let before = &s[..slash_idx];
    if before.ends_with('~')
        || before.ends_with("/root")
        || before.ends_with("$HOME")
        || before.ends_with("${HOME}")
    {
        return true;
    }
    if let Some(hpos) = before.rfind("/home/") {
        let user_part = &before[hpos + 6..];
        if !user_part.is_empty() && !user_part.bytes().any(|b| b == b'/' || b.is_ascii_whitespace()) {
            return true;
        }
    }
    false
}

fn has_secret_file_cmd(s: &str) -> bool {
    let bytes = s.as_bytes();

    // /.ssh/id_[a-zA-Z0-9_.-]+(?<!\.pub)(?=$|delim)
    let mut start = 0;
    while let Some(pos) = s[start..].find("/.ssh/id_") {
        let abs = start + pos;
        let mut end = abs + "/.ssh/id_".len();
        let name_start = end;
        while end < bytes.len()
            && (bytes[end].is_ascii_alphanumeric() || matches!(bytes[end], b'_' | b'.' | b'-'))
        {
            end += 1;
        }
        if end > name_start && is_delim_after(bytes, end) {
            let token = &s[abs..end];
            if !token.ends_with(".pub") {
                return true;
            }
        }
        start = abs + 1;
    }

    // /etc/shadow or /etc/gshadow
    for pat in &["/etc/shadow", "/etc/gshadow"] {
        let mut st = 0;
        while let Some(pos) = s[st..].find(pat) {
            let end = st + pos + pat.len();
            if is_delim_after(bytes, end) {
                return true;
            }
            st = st + pos + 1;
        }
    }

    // <home_prefix>/.gnupg/private-keys
    {
        let pat = "/.gnupg/private-keys";
        let mut st = 0;
        while let Some(pos) = s[st..].find(pat) {
            let abs = st + pos;
            if has_home_prefix_before(s, abs) {
                return true;
            }
            st = abs + 1;
        }
    }

    // <home_prefix> + exact suffix + delim
    for pat in &[
        "/.aws/credentials",
        "/.netrc",
        "/.git-credentials",
        "/.gemini/antigravity-cli/antigravity-oauth-token",
    ] {
        let mut st = 0;
        while let Some(pos) = s[st..].find(pat) {
            let abs = st + pos;
            let end = abs + pat.len();
            if has_home_prefix_before(s, abs) && is_delim_after(bytes, end) {
                return true;
            }
            st = abs + 1;
        }
    }

    false
}

fn has_net_tool_and_secret_env(cmd: &str) -> bool {
    let has_net = NET_TOOLS.iter().any(|t| contains_word(cmd, t));
    if !has_net {
        return false;
    }
    SECRET_ENVS.iter().any(|e| contains_word(cmd, e))
}

fn is_pipe_to_shell(cmd: &str) -> bool {
    let interpreters = [
        "sh", "bash", "zsh", "dash", "ksh", "python", "python3", "perl", "ruby",
    ];
    for line in cmd.split('\n') {
        for stmt in line.split(';') {
            let parts: Vec<&str> = stmt.split('|').collect();
            if parts.len() < 2 {
                continue;
            }
            for win in parts.windows(2) {
                let left = win[0];
                let right = win[1].trim_start();
                if !(contains_word(left, "curl") || contains_word(left, "wget")) {
                    continue;
                }
                let mut r = right;
                if let Some(after) = r.strip_prefix("sudo") {
                    if after.starts_with(char::is_whitespace) {
                        r = after.trim_start();
                    }
                } else if let Some(after) = r.strip_prefix("env") {
                    if after.starts_with(char::is_whitespace) {
                        r = after.trim_start();
                    }
                }
                let first_word: String = r.chars().take_while(|c| c.is_ascii_alphanumeric() || *c == '_').collect();
                if interpreters.contains(&first_word.as_str()) {
                    return true;
                }
            }
        }
    }
    false
}

fn is_hook_mutation_cmd(cmd: &str) -> bool {
    for line in cmd.split('\n') {
        // Check if any protected hook name appears on this line
        let mut earliest_target: Option<usize> = None;
        for name in HOOK_MUTATION_NAMES {
            if let Some(pos) = line.rfind(name) {
                earliest_target = Some(match earliest_target {
                    Some(prev) => prev.max(pos),
                    None => pos,
                });
            }
        }
        let Some(target_pos) = earliest_target else {
            continue;
        };
        let prefix = &line[..target_pos];
        if prefix.contains('>') {
            return true;
        }
        if ["rm", "mv", "cp", "tee", "truncate"]
            .iter()
            .any(|w| contains_word(prefix, w))
        {
            return true;
        }
        // sed\s+-i
        let mut st = 0;
        let pb = prefix.as_bytes();
        while let Some(pos) = prefix[st..].find("sed") {
            let abs = st + pos;
            let left_ok = abs == 0 || !is_word_byte(pb[abs - 1]);
            let right_ok = abs + 3 < pb.len() && pb[abs + 3].is_ascii_whitespace();
            if left_ok && right_ok {
                let after = prefix[abs + 3..].trim_start();
                if after.starts_with("-i") {
                    return true;
                }
            }
            st = abs + 1;
        }
    }
    false
}

// --- Shell Lexer (POSIX shlex equivalent) ---

fn split_shell_segments(command: &str) -> Vec<Vec<String>> {
    match split_shell_segments_posix(command) {
        Ok(segs) => segs,
        Err(()) => {
            // Fallback split on &&, ||, ;, \n, |
            let mut segs = Vec::new();
            let mut cur_part = String::new();
            let bytes = command.as_bytes();
            let mut i = 0;
            while i < bytes.len() {
                let is_sep = matches!(bytes[i], b';' | b'\n' | b'|')
                    || (bytes[i] == b'&' && i + 1 < bytes.len() && bytes[i + 1] == b'&');
                if is_sep {
                    let toks: Vec<String> = cur_part.split_whitespace().map(String::from).collect();
                    if !toks.is_empty() {
                        segs.push(toks);
                    }
                    cur_part.clear();
                    if bytes[i] == b'&' {
                        i += 2;
                    } else {
                        i += 1;
                    }
                } else {
                    cur_part.push(bytes[i] as char);
                    i += 1;
                }
            }
            let toks: Vec<String> = cur_part.split_whitespace().map(String::from).collect();
            if !toks.is_empty() {
                segs.push(toks);
            }
            segs
        }
    }
}

fn split_shell_segments_posix(command: &str) -> Result<Vec<Vec<String>>, ()> {
    let mut segments: Vec<Vec<String>> = Vec::new();
    let mut current: Vec<String> = Vec::new();
    let mut tok = String::new();
    let mut in_tok = false;
    let chars: Vec<char> = command.chars().collect();
    let n = chars.len();
    let mut i = 0;

    let flush_tok = |tok: &mut String, in_tok: &mut bool, current: &mut Vec<String>| {
        if *in_tok {
            current.push(std::mem::take(tok));
            *in_tok = false;
        }
    };
    let flush_seg = |current: &mut Vec<String>, segments: &mut Vec<Vec<String>>| {
        if !current.is_empty() {
            segments.push(std::mem::take(current));
        }
    };

    while i < n {
        let c = chars[i];
        match c {
            ' ' | '\t' | '\r' => {
                flush_tok(&mut tok, &mut in_tok, &mut current);
                i += 1;
            }
            '\n' => {
                flush_tok(&mut tok, &mut in_tok, &mut current);
                flush_seg(&mut current, &mut segments);
                i += 1;
            }
            ';' | '|' | '&' => {
                flush_tok(&mut tok, &mut in_tok, &mut current);
                let mut op = String::new();
                while i < n && matches!(chars[i], ';' | '|' | '&') {
                    op.push(chars[i]);
                    i += 1;
                }
                if matches!(op.as_str(), ";" | "&&" | "||" | "|") {
                    flush_seg(&mut current, &mut segments);
                } else {
                    current.push(op);
                }
            }
            '\'' => {
                in_tok = true;
                i += 1;
                let mut closed = false;
                while i < n {
                    if chars[i] == '\'' {
                        i += 1;
                        closed = true;
                        break;
                    }
                    tok.push(chars[i]);
                    i += 1;
                }
                if !closed {
                    return Err(());
                }
            }
            '"' => {
                in_tok = true;
                i += 1;
                let mut closed = false;
                while i < n {
                    if chars[i] == '"' {
                        i += 1;
                        closed = true;
                        break;
                    }
                    if chars[i] == '\\' && i + 1 < n {
                        let nxt = chars[i + 1];
                        if matches!(nxt, '"' | '\\') {
                            tok.push(nxt);
                            i += 2;
                            continue;
                        }
                    }
                    tok.push(chars[i]);
                    i += 1;
                }
                if !closed {
                    return Err(());
                }
            }
            '\\' => {
                in_tok = true;
                if i + 1 < n {
                    tok.push(chars[i + 1]);
                    i += 2;
                } else {
                    return Err(());
                }
            }
            _ => {
                in_tok = true;
                tok.push(c);
                i += 1;
            }
        }
    }
    flush_tok(&mut tok, &mut in_tok, &mut current);
    flush_seg(&mut current, &mut segments);
    Ok(segments)
}

// --- Command & File Policy Evaluation ---

fn unwrap_command(tokens: &[String]) -> (bool, &[String]) {
    let mut idx = 0;
    let mut saw_sudo = false;
    while idx < tokens.len() {
        let tok = &tokens[idx];
        if let Some((lhs, _)) = tok.split_once('=') {
            if !tok.starts_with('/') && !tok.starts_with('.') && !tok.starts_with('-') && is_identifier(lhs) {
                idx += 1;
                continue;
            }
        }
        let base = posix_basename(tok);
        if WRAPPERS.contains(&base) {
            if base == "sudo" {
                saw_sudo = true;
            }
            idx += 1;
            while idx < tokens.len() && tokens[idx].starts_with('-') {
                let flag = tokens[idx].as_str();
                idx += 1;
                if base == "sudo" && matches!(flag, "-u" | "-g" | "-C") && idx < tokens.len() {
                    idx += 1;
                } else if base == "env"
                    && matches!(flag, "-u" | "-C" | "-S" | "--unset" | "--chdir")
                    && idx < tokens.len()
                {
                    idx += 1;
                }
            }
            if base == "rtk"
                && idx < tokens.len()
                && matches!(
                    tokens[idx].as_str(),
                    "bypass" | "proxy" | "err" | "test" | "summary"
                )
            {
                idx += 1;
            }
            continue;
        }
        break;
    }
    (saw_sudo, &tokens[idx..])
}

fn is_dangerous_rm_target(raw_target: &str) -> bool {
    if raw_target.is_empty() {
        return false;
    }
    let stripped = raw_target.trim().trim_matches(|c| c == '"' || c == '\'');
    if DANGEROUS_RM_ROOTS.contains(&stripped) || matches!(stripped, "*" | "./*") {
        return true;
    }
    if let Some(prefix) = stripped.strip_suffix("/*") {
        let norm_parent = posix_normpath(if prefix.is_empty() { "/" } else { prefix });
        if PROTECTED_GLOB_PARENTS.contains(&norm_parent.as_str()) {
            return true;
        }
    }
    for prefix in &["$HOME/", "${HOME}/", "~/"] {
        if let Some(rel) = stripped.strip_prefix(prefix) {
            let norm_rel = if rel.is_empty() {
                ".".to_string()
            } else {
                posix_normpath(rel)
            };
            if matches!(norm_rel.as_str(), "." | ".." | "*" | ".ssh" | ".gnupg" | ".aws")
                || norm_rel.starts_with("../")
                || norm_rel.starts_with('*')
            {
                return true;
            }
            return false;
        }
    }
    if stripped.starts_with('/') {
        let norm = posix_normpath(stripped);
        if DANGEROUS_RM_ROOTS.contains(&norm.as_str()) {
            return true;
        }
        let parts: Vec<&str> = norm.split('/').filter(|p| !p.is_empty()).collect();
        if parts.len() == 2 && parts[0] == "home" {
            return true;
        }
        if parts.len() == 3 && parts[0] == "home" && parts[2] == "*" {
            return true;
        }
    }
    false
}

fn evaluate_rm_segment(cmd_tokens: &[String], saw_sudo: bool) -> Option<(&'static str, String)> {
    let mut recursive = false;
    let mut targets: Vec<&str> = Vec::new();
    let mut end_of_opts = false;
    for tok in &cmd_tokens[1..] {
        if !end_of_opts && tok == "--" {
            end_of_opts = true;
            continue;
        }
        if !end_of_opts && tok.starts_with('-') {
            if tok == "--recursive"
                || (!tok.starts_with("--") && tok[1..].chars().any(|c| c == 'r' || c == 'R'))
            {
                recursive = true;
            }
            continue;
        }
        targets.push(tok.as_str());
    }
    if recursive {
        for target in targets {
            if is_dangerous_rm_target(target) {
                return Some(("deny", format!("Blocked recursive rm on protected path: {}", target)));
            }
        }
    }
    if saw_sudo {
        return Some(("force_ask", "Confirm privileged rm command explicitly.".into()));
    }
    None
}

fn is_sensitive_env_file(path_str: &str) -> bool {
    let name = posix_basename(path_str.trim_end_matches('/'));
    if !(name == ".env" || name.starts_with(".env.")) {
        return false;
    }
    !ENV_SAFE_SUFFIXES.iter().any(|s| name.ends_with(s))
}

fn is_destructive_git(cmd_tokens: &[String]) -> bool {
    if cmd_tokens.len() < 2 {
        return false;
    }
    let mut idx = 1;
    while idx < cmd_tokens.len() && cmd_tokens[idx].starts_with('-') {
        let flag = cmd_tokens[idx].as_str();
        idx += 1;
        if matches!(
            flag,
            "-C" | "-c" | "--git-dir" | "--work-tree" | "--namespace" | "--super-prefix" | "--config-env"
        ) && idx < cmd_tokens.len()
        {
            idx += 1;
        }
    }
    if idx >= cmd_tokens.len() {
        return false;
    }
    let sub = cmd_tokens[idx].as_str();
    let rest = &cmd_tokens[idx + 1..];
    match sub {
        "push" => rest
            .iter()
            .any(|t| matches!(t.as_str(), "--force" | "-f") || (t.starts_with('+') && t.len() > 1)),
        "reset" => rest.iter().any(|t| t == "--hard"),
        "branch" => rest.iter().any(|t| t == "-D"),
        "clean" => {
            let has_f = rest.iter().any(|t| {
                t == "--force" || (t.starts_with('-') && !t.starts_with("--") && t[1..].contains('f'))
            });
            let has_d = rest
                .iter()
                .any(|t| t.starts_with('-') && !t.starts_with("--") && t[1..].contains('d'));
            has_f && has_d
        }
        _ => false,
    }
}

fn extract_shell_c_payload(cmd_tokens: &[String]) -> Option<&str> {
    let mut idx = 1;
    while idx < cmd_tokens.len() {
        let tok = cmd_tokens[idx].as_str();
        if tok == "--" {
            return None;
        }
        if matches!(tok, "-o" | "+o") {
            idx += 2;
            continue;
        }
        if tok.starts_with('-') && !tok.starts_with("--") && tok[1..].contains('c') {
            return cmd_tokens.get(idx + 1).map(|s| s.as_str());
        }
        if !tok.starts_with('-') && !tok.starts_with('+') {
            return None;
        }
        idx += 1;
    }
    None
}

fn check_command(command: &str, depth: usize) -> (&'static str, String) {
    if command.trim().is_empty() {
        return ("allow", String::new());
    }
    if depth > 3 {
        return ("force_ask", "Confirm deeply nested shell command.".into());
    }
    if is_fork_bomb(command) {
        return ("deny", "Blocked fork-bomb pattern.".into());
    }
    if is_raw_disk_cmd(command) {
        return (
            "deny",
            "Blocked raw disk formatting or block-device overwrite command.".into(),
        );
    }
    if has_secret_file_cmd(command) {
        return (
            "deny",
            "Blocked direct access to private keys, OAuth tokens, or system shadow credentials.".into(),
        );
    }
    if has_net_tool_and_secret_env(command) {
        return (
            "deny",
            "Blocked potential network exfiltration of sensitive API keys/tokens.".into(),
        );
    }

    let segments = split_shell_segments(command);
    let mut needs_force_ask: Option<String> = None;

    for seg in &segments {
        let (saw_sudo, cmd_tokens) = unwrap_command(seg);
        if cmd_tokens.is_empty() {
            continue;
        }
        let cmd_name = posix_basename(&cmd_tokens[0]);

        if cmd_name == "rm" {
            if let Some((dec, reason)) = evaluate_rm_segment(cmd_tokens, saw_sudo) {
                if dec == "deny" {
                    return (dec, reason);
                }
                if needs_force_ask.is_none() {
                    needs_force_ask = Some(reason);
                }
            }
        }

        if SHELL_INTERPRETERS.contains(&cmd_name) {
            if let Some(inner) = extract_shell_c_payload(cmd_tokens) {
                let (inner_dec, inner_reason) = check_command(inner, depth + 1);
                if inner_dec == "deny" {
                    return (inner_dec, inner_reason);
                }
                if inner_dec == "force_ask" && needs_force_ask.is_none() {
                    needs_force_ask = Some(inner_reason);
                }
            }
        }

        if cmd_name == "git" && is_destructive_git(cmd_tokens) && needs_force_ask.is_none() {
            needs_force_ask = Some(
                "Confirm destructive git operation (--force / --hard / clean -fd / -D).".into(),
            );
        }

        if cmd_name == "chmod" {
            let joined = cmd_tokens.join(" ");
            let targets: Vec<&str> = cmd_tokens[1..]
                .iter()
                .filter(|t| !t.starts_with('-'))
                .map(|s| s.as_str())
                .collect();
            let is_777 = contains_word(&joined, "777")
                || contains_word(&joined, "0777")
                || contains_word(&joined, "a+rwx")
                || joined.split_whitespace().any(|t| t == "a+rwx");
            if is_777 {
                if targets.iter().any(|t| is_dangerous_rm_target(t)) {
                    return (
                        "deny",
                        "Blocked 777 permissions on protected system or workspace root path.".into(),
                    );
                }
                if needs_force_ask.is_none() {
                    needs_force_ask = Some("Confirm overly permissive chmod (777 / a+rwx).".into());
                }
            }
        }

        if matches!(cmd_name, "printenv" | "env") && cmd_tokens.len() == 1 {
            if needs_force_ask.is_none() {
                needs_force_ask = Some("Confirm dumping full environment variables.".into());
            }
        } else if cmd_name == "printenv"
            && cmd_tokens[1..]
                .iter()
                .any(|t| SECRET_ENVS.iter().any(|e| contains_word(t, e)))
        {
            if needs_force_ask.is_none() {
                needs_force_ask = Some("Confirm reading sensitive environment variable.".into());
            }
        }

        if matches!(
            cmd_name,
            "cat" | "head" | "tail" | "less" | "more" | "grep" | "rg" | "sed" | "awk"
        ) {
            for tok in &cmd_tokens[1..] {
                if !tok.starts_with('-') && is_sensitive_env_file(tok) && needs_force_ask.is_none() {
                    needs_force_ask = Some(format!("Confirm reading sensitive env file: {}", tok));
                }
            }
        }
    }

    if is_pipe_to_shell(command) && needs_force_ask.is_none() {
        needs_force_ask = Some("Confirm piping remote script directly into an interpreter.".into());
    }
    if is_hook_mutation_cmd(command) && needs_force_ask.is_none() {
        needs_force_ask =
            Some("Confirm modifying safety hook configuration or guard scripts.".into());
    }

    if let Some(reason) = needs_force_ask {
        ("force_ask", reason)
    } else {
        ("allow", String::new())
    }
}

fn check_file_tool(tool_name: &str, path_str: &str) -> (&'static str, String) {
    if path_str.trim().is_empty() {
        return ("allow", String::new());
    }
    let replaced = path_str.trim().replace('\\', "/");
    let norm = posix_normpath(&replaced);
    let norm_with_slash = if norm.starts_with('/') {
        norm.clone()
    } else {
        format!("/{}", norm)
    };

    if has_secret_file_cmd(&norm_with_slash)
        || (norm_with_slash.contains("/.ssh/id_") && !norm_with_slash.ends_with(".pub"))
    {
        return (
            "deny",
            format!("Blocked file access to protected credential path: {}", path_str),
        );
    }
    if is_sensitive_env_file(&norm) {
        return (
            "force_ask",
            format!("Confirm access to sensitive environment file: {}", path_str),
        );
    }
    if WRITE_FILE_TOOLS.contains(&tool_name) {
        if norm_with_slash.ends_with("/.gemini/config/mcp_config.json") {
            return ("force_ask", "Confirm modifying global mcp_config.json.".into());
        }
        if HOOK_SELF_SUFFIXES
            .iter()
            .any(|suf| norm_with_slash.ends_with(suf))
        {
            return (
                "force_ask",
                format!("Confirm modifying safety/validation hook file: {}", path_str),
            );
        }
    }
    ("allow", String::new())
}

fn extract_str_arg<'a>(args: &'a BTreeMap<String, Json>, keys: &[&str]) -> &'a str {
    for k in keys {
        if let Some(s) = args.get(*k).and_then(|v| v.as_str()) {
            let trimmed = s.trim();
            if !trimmed.is_empty() {
                return s;
            }
        }
    }
    ""
}

fn evaluate_payload(root: &Json) -> (&'static str, String) {
    let Some(obj) = root.as_obj() else {
        return (
            "ask",
            "Missing toolCall field; deferring to interactive prompt.".into(),
        );
    };
    let Some(tool_call) = obj.get("toolCall").and_then(|v| v.as_obj()) else {
        return (
            "ask",
            "Missing toolCall field; deferring to interactive prompt.".into(),
        );
    };
    let tool_name = tool_call
        .get("name")
        .and_then(|v| v.as_str())
        .unwrap_or("");
    let empty_args = BTreeMap::new();
    let args = tool_call
        .get("args")
        .and_then(|v| v.as_obj())
        .unwrap_or(&empty_args);

    if tool_name == "run_command" {
        let cmd = extract_str_arg(args, &["CommandLine", "command"]);
        check_command(cmd, 0)
    } else if ALL_FILE_TOOLS.contains(&tool_name) {
        let target = extract_str_arg(args, &["Path", "TargetFile", "AbsolutePath", "path"]).trim();
        check_file_tool(tool_name, target)
    } else {
        ("allow", String::new())
    }
}

fn main() {
    let mut raw = String::new();
    if let Err(err) = io::stdin().read_to_string(&mut raw) {
        emit_decision(
            "ask",
            &format!("Safety guard fallback ({}); deferring to prompt.", err),
        );
        return;
    }
    let mut parser = JsonParser::new(&raw);
    match parser.parse_root() {
        Ok(val) => {
            if !matches!(val, Json::Obj(_)) {
                emit_decision(
                    "ask",
                    "Safety guard fallback (Payload must be a JSON object.); deferring to prompt.",
                );
                return;
            }
            let (dec, reason) = evaluate_payload(&val);
            emit_decision(dec, &reason);
        }
        Err(err) => {
            emit_decision(
                "ask",
                &format!("Safety guard fallback ({}); deferring to prompt.", err),
            );
        }
    }
}
