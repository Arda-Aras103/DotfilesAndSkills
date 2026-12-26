// Minimal localhost HTTP server & CLI for Zen Opportunity Hider & uBlock Origin.
// Zero-dependency Rust replacement for scripts/career/opportunity_hider_server.py
// and scripts/career/hide-opportunity.py.
//
// Build:
//   rustc -O -C strip=symbols scripts/career/opportunity_hider.rs -o ~/.local/bin/opportunity-hider
// Test:
//   rustc --test scripts/career/opportunity_hider.rs -o /tmp/test_opportunity_hider && /tmp/test_opportunity_hider

use std::collections::{BTreeMap, HashSet};
use std::env;
use std::fs::{self, OpenOptions};
use std::io::{BufRead, BufReader, Read, Write};
use std::net::{TcpListener, TcpStream};
use std::path::{Path, PathBuf};
use std::process::Command;
use std::sync::{Arc, Mutex};
use std::thread;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

const HEADER: &str = "\
! Title: Zen Hidden Opportunities
! Description: Reviewed or skipped opportunities hidden via uBlock Origin cosmetic filters (SSOT: ~/antigravity/configs/zen/hidden-opportunities.txt)
! Expires: 1 hours
! Homepage: http://127.0.0.1:48921/hidden-opportunities.txt
!
! Managed by: opportunity-hider add \"<url>\"
";

const GENERIC_SUBDOMAINS: &[&str] = &[
    "www",
    "app",
    "api",
    "auth",
    "blog",
    "discover",
    "docs",
    "explore",
    "hackathons",
    "help",
    "info",
    "login",
    "secure",
    "status",
    "support",
];

fn default_filter_file() -> PathBuf {
    if let Ok(p) = env::var("OPPORTUNITY_HIDER_FILE") {
        if !p.trim().is_empty() {
            return PathBuf::from(p);
        }
    }
    let home = env::var("HOME").unwrap_or_else(|_| "/home/ardaaras".to_string());
    PathBuf::from(home).join("antigravity/configs/zen/hidden-opportunities.txt")
}

// --- Minimal RFC 8259 JSON parser & serializer ---

#[derive(Debug, Clone, PartialEq)]
enum Json {
    Null,
    Bool(bool),
    Num(String),
    Str(String),
    Arr(Vec<Json>),
    Obj(BTreeMap<String, Json>),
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
                self.expect_bytes(b"true")?;
                Ok(Json::Bool(true))
            }
            Some(b'f') => {
                self.expect_bytes(b"false")?;
                Ok(Json::Bool(false))
            }
            Some(b'n') => {
                self.expect_bytes(b"null")?;
                Ok(Json::Null)
            }
            Some(c) if c == b'-' || c.is_ascii_digit() => self.parse_number(),
            _ => Err("Invalid JSON value".to_string()),
        }
    }

    fn expect_bytes(&mut self, lit: &[u8]) -> Result<(), String> {
        if self.b[self.i..].starts_with(lit) {
            self.i += lit.len();
            Ok(())
        } else {
            Err("Unexpected token in JSON".to_string())
        }
    }

    fn parse_number(&mut self) -> Result<Json, String> {
        let start = self.i;
        if self.peek() == Some(b'-') {
            self.i += 1;
        }
        while let Some(c) = self.peek() {
            if c.is_ascii_digit() || matches!(c, b'.' | b'e' | b'E' | b'+' | b'-') {
                self.i += 1;
            } else {
                break;
            }
        }
        let s = std::str::from_utf8(&self.b[start..self.i]).map_err(|_| "Bad UTF-8")?;
        Ok(Json::Num(s.to_string()))
    }

    fn parse_hex4(&mut self) -> Result<u16, String> {
        if self.i + 4 > self.b.len() {
            return Err("Truncated \\u escape".to_string());
        }
        let s = std::str::from_utf8(&self.b[self.i..self.i + 4]).map_err(|_| "Bad hex")?;
        let val = u16::from_str_radix(s, 16).map_err(|_| "Invalid \\u hex")?;
        self.i += 4;
        Ok(val)
    }

    fn parse_string(&mut self) -> Result<String, String> {
        if self.peek() != Some(b'"') {
            return Err("Expected string".to_string());
        }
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
                            let combined =
                                0x10000 + (((code as u32 - 0xD800) << 10) | (low as u32 - 0xDC00));
                            if let Some(ch) = char::from_u32(combined) {
                                out.push(ch);
                            }
                        } else if let Some(ch) = char::from_u32(code as u32) {
                            out.push(ch);
                        }
                    }
                    _ => return Err("Invalid escape".to_string()),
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
                _ => return Err("Expected ',' or ']'".to_string()),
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
                _ => return Err("Expected ',' or '}'".to_string()),
            }
        }
    }
}

fn parse_json(s: &str) -> Result<Json, String> {
    let mut p = JsonParser::new(s);
    let val = p.parse_value()?;
    p.skip_ws();
    if p.i != p.b.len() {
        return Err("Trailing characters in JSON".to_string());
    }
    Ok(val)
}

fn json_escape_str(s: &str) -> String {
    let mut out = String::with_capacity(s.len() + 2);
    out.push('"');
    for ch in s.chars() {
        match ch {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => {
                out.push_str(&format!("\\u{:04x}", c as u32));
            }
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

fn json_str_array(items: &[String]) -> String {
    let mut out = String::from("[");
    for (idx, item) in items.iter().enumerate() {
        if idx > 0 {
            out.push_str(", ");
        }
        out.push_str(&json_escape_str(item));
    }
    out.push(']');
    out
}

// --- URL parsing & uBlock rule builder (exact parity with hide-opportunity.py) ---

struct ParsedUrl {
    scheme: String,
    host: String,
    path: String,
    query: String,
    fragment: String,
}

fn parse_url(raw: &str) -> Result<ParsedUrl, String> {
    let s = raw.trim();
    let Some(scheme_idx) = s.find("://") else {
        return Err(format!("Invalid http(s) URL: {raw}"));
    };
    let scheme = s[..scheme_idx].to_ascii_lowercase();
    if scheme != "http" && scheme != "https" {
        return Err(format!("Invalid http(s) URL: {raw}"));
    }
    let after_scheme = &s[scheme_idx + 3..];
    let (before_frag, fragment) = match after_scheme.find('#') {
        Some(idx) => (&after_scheme[..idx], after_scheme[idx + 1..].to_string()),
        None => (after_scheme, String::new()),
    };
    let (before_query, query) = match before_frag.find('?') {
        Some(idx) => (&before_frag[..idx], before_frag[idx + 1..].to_string()),
        None => (before_frag, String::new()),
    };
    let (netloc, path_raw) = match before_query.find('/') {
        Some(idx) => (&before_query[..idx], &before_query[idx..]),
        None => (before_query, ""),
    };
    if netloc.is_empty() {
        return Err(format!("Invalid http(s) URL: {raw}"));
    }
    let host_port = match netloc.rfind('@') {
        Some(idx) => &netloc[idx + 1..],
        None => netloc,
    };
    let host = if host_port.starts_with('[') {
        host_port.split(']').next().unwrap_or("").trim_start_matches('[')
    } else {
        host_port.split(':').next().unwrap_or("")
    };
    if host.is_empty() {
        return Err(format!("Invalid http(s) URL: {raw}"));
    }
    Ok(ParsedUrl {
        scheme,
        host: host.to_ascii_lowercase(),
        path: path_raw.to_string(),
        query,
        fragment,
    })
}

fn css_escape_attr(value: &str) -> String {
    value.replace('\\', "\\\\").replace('"', "\\\"")
}

fn ublock_escape_text(value: &str) -> String {
    value
        .replace('\\', "\\\\")
        .replace(')', "\\)")
        .replace(',', "\\,")
        .trim()
        .to_string()
}

fn root_domain(host: &str) -> String {
    let lower = host.to_ascii_lowercase();
    let clean = lower.strip_prefix("www.").unwrap_or(&lower);
    let parts: Vec<&str> = clean.split('.').collect();
    if parts.len() <= 2 {
        return clean.to_string();
    }
    let last = parts[parts.len() - 1];
    let second_last = parts[parts.len() - 2];
    if last.len() == 2 && matches!(second_last, "com" | "org" | "net" | "edu" | "gov" | "co" | "ac") {
        parts[parts.len() - 3..].join(".")
    } else {
        parts[parts.len() - 2..].join(".")
    }
}

fn query_param(query: &str, key: &str) -> Option<String> {
    for pair in query.split('&') {
        if let Some((k, v)) = pair.split_once('=') {
            if k == key && !v.is_empty() {
                return Some(v.to_string());
            }
        }
    }
    None
}

fn extract_linkedin_job_id(path: &str, query: &str) -> Option<String> {
    if let Some(pos) = path.find("/jobs/view/") {
        let rest = &path[pos + "/jobs/view/".len()..];
        let digits: String = rest.chars().take_while(|c| c.is_ascii_digit()).collect();
        if !digits.is_empty() {
            return Some(digits);
        }
    }
    if let Some(val) = query_param(query, "currentJobId") {
        if !val.is_empty() && val.chars().all(|c| c.is_ascii_digit()) {
            return Some(val);
        }
    }
    None
}

fn extract_linkedin_urn(raw_url: &str) -> Option<String> {
    let pos = raw_url.find("urn:li:")?;
    let rest = &raw_url[pos..];
    let end = rest
        .find(|c| matches!(c, '/' | '?' | '#'))
        .unwrap_or(rest.len());
    if end > "urn:li:".len() {
        Some(rest[..end].to_string())
    } else {
        None
    }
}

fn strip_epic_locale_prefix(path: &str) -> String {
    // Matches ^/[a-z]{2}(?:-[A-Z]{2})?(?:/|$)
    let b = path.as_bytes();
    if b.len() >= 3 && b[0] == b'/' && b[1].is_ascii_lowercase() && b[2].is_ascii_lowercase() {
        if b.len() == 3 {
            return "/".to_string();
        }
        if b[3] == b'/' {
            return path[3..].to_string();
        }
        if b.len() >= 6
            && b[3] == b'-'
            && b[4].is_ascii_uppercase()
            && b[5].is_ascii_uppercase()
        {
            if b.len() == 6 {
                return "/".to_string();
            }
            if b[6] == b'/' {
                return path[6..].to_string();
            }
        }
    }
    path.to_string()
}

fn strip_youthall_locale_prefix(path: &str) -> String {
    // Matches ^/(?:tr|en)(?:/|$)
    for prefix in ["/tr", "/en"] {
        if path == prefix {
            return "/".to_string();
        }
        if let Some(rest) = path.strip_prefix(prefix) {
            if rest.starts_with('/') {
                return rest.to_string();
            }
        }
    }
    path.to_string()
}

fn build_rules_from_url(raw_url: &str) -> Result<Vec<String>, String> {
    let parsed = parse_url(raw_url)?;
    let _ = &parsed.scheme;
    let host = parsed
        .host
        .strip_prefix("www.")
        .unwrap_or(&parsed.host)
        .to_string();
    let domain = root_domain(&host);
    let trimmed = parsed.path.trim_end_matches('/');
    let path = if trimmed.is_empty() { "/" } else { trimmed };

    if domain == "linkedin.com" {
        if let Some(job_id) = extract_linkedin_job_id(path, &parsed.query) {
            return Ok(vec![format!(
                "linkedin.com##li[data-occludable-job-id=\"{job_id}\"], div[data-job-id=\"{job_id}\"], a[href*=\"/jobs/view/{job_id}\"]:upward(li, .job-card-container, .jobs-search-results__list-item)"
            )]);
        }
        if let Some(urn_raw) = extract_linkedin_urn(raw_url) {
            let urn = css_escape_attr(&urn_raw);
            return Ok(vec![format!(
                "linkedin.com##div[data-urn=\"{urn}\"], div[data-id=\"{urn}\"], a[href*=\"{urn}\"]:upward(.feed-shared-update-v2, [data-view-name=\"feed-full-update\"])"
            )]);
        }
        if matches!(path, "/" | "/jobs" | "/feed") {
            return Err(format!(
                "URL has no specific LinkedIn job ID, URN, or post path: {raw_url}"
            ));
        }
    }

    if domain == "epicgames.com" {
        let clean_path = strip_epic_locale_prefix(path);
        if clean_path.is_empty() || clean_path == "/" {
            return Err(format!(
                "URL has no specific path/slug to hide safely: {raw_url}"
            ));
        }
        let esc = css_escape_attr(&clean_path);
        return Ok(vec![format!(
            "store.epicgames.com##a[href*=\"{esc}\"]:upward(li, article, [data-testid*=\"card\"], [data-component*=\"Card\"])"
        )]);
    }

    if domain == "devpost.com" {
        if host != "devpost.com" && host.ends_with(".devpost.com") {
            let sub = host.strip_suffix(".devpost.com").unwrap_or("");
            if !sub.is_empty() && !GENERIC_SUBDOMAINS.contains(&sub) {
                let esc = css_escape_attr(&host);
                return Ok(vec![format!(
                    "devpost.com##.hackathon-tile:has(a[href*=\"{esc}\"]), .challenge-listing:has(a[href*=\"{esc}\"]), a[href*=\"{esc}\"]:upward(article, li, [class*=\"tile\"], [class*=\"card\"])"
                )]);
            }
        }
        if path == "/" {
            return Err(format!(
                "URL has no specific path/slug to hide safely: {raw_url}"
            ));
        }
        let esc = css_escape_attr(path);
        return Ok(vec![format!(
            "devpost.com##.hackathon-tile:has(a[href*=\"{esc}\"]), .challenge-listing:has(a[href*=\"{esc}\"]), a[href*=\"{esc}\"]:upward(article, li, [class*=\"tile\"], [class*=\"card\"])"
        )]);
    }

    if domain == "devfolio.co" {
        if host != "devfolio.co" && host.ends_with(".devfolio.co") {
            let sub = host.strip_suffix(".devfolio.co").unwrap_or("");
            if !sub.is_empty() && !GENERIC_SUBDOMAINS.contains(&sub) {
                let esc = css_escape_attr(&host);
                return Ok(vec![format!(
                    "devfolio.co##a[href*=\"{esc}\"]:upward(article, li, [class*=\"card\" i], [class*=\"hackathon\" i])"
                )]);
            }
        }
        if path == "/" {
            return Err(format!(
                "URL has no specific path/slug to hide safely: {raw_url}"
            ));
        }
        let esc = css_escape_attr(path);
        return Ok(vec![format!(
            "devfolio.co##a[href*=\"{esc}\"]:upward(article, li, [class*=\"card\" i], [class*=\"hackathon\" i])"
        )]);
    }

    if domain == "linuxfoundation.org" {
        let frag = parsed.fragment.trim();
        let needle = if frag.contains("project/") { frag } else { path };
        if needle.is_empty() || needle == "/" {
            return Err(format!(
                "URL has no specific path/slug to hide safely: {raw_url}"
            ));
        }
        let esc = css_escape_attr(needle);
        return Ok(vec![format!(
            "linuxfoundation.org##a[href*=\"{esc}\"]:upward(app-project-card, mat-card, .project-card)"
        )]);
    }

    if domain == "youthall.com" {
        let clean_path = strip_youthall_locale_prefix(path);
        if clean_path.is_empty() || clean_path == "/" {
            return Err(format!(
                "URL has no specific path/slug to hide safely: {raw_url}"
            ));
        }
        let esc = css_escape_attr(&clean_path);
        return Ok(vec![format!(
            "youthall.com##a[href*=\"{esc}\" i]:upward(article, li, [class*=\"card\"], [class*=\"job\"], [class*=\"col-\"])"
        )]);
    }

    if domain == "anbeankampus.co" {
        if path == "/" {
            return Err(format!(
                "URL has no specific path/slug to hide safely: {raw_url}"
            ));
        }
        let esc = css_escape_attr(path);
        return Ok(vec![format!(
            "anbeankampus.co##a[href*=\"{esc}\" i]:upward(article, li, .mini-eventCard, .joblistings-jobItem, .companies-companyItem, [class*=\"card\" i], [class*=\"col-\"])"
        )]);
    }

    if domain == "coderspace.io" {
        if path == "/" {
            return Err(format!(
                "URL has no specific path/slug to hide safely: {raw_url}"
            ));
        }
        let esc = css_escape_attr(path);
        return Ok(vec![format!(
            "coderspace.io##a[href*=\"{esc}\" i]:upward(section .grid > div, article, li, [class*=\"card\" i], [class*=\"col-\"])"
        )]);
    }

    if domain == "europa.eu" {
        if path == "/" {
            return Err(format!(
                "URL has no specific path/slug to hide safely: {raw_url}"
            ));
        }
        let esc = css_escape_attr(path);
        return Ok(vec![format!(
            "europa.eu##a[href*=\"{esc}\"]:upward(eui-card, sedia-result-card, .ecl-card, .views-row, tr)"
        )]);
    }

    if path == "/" {
        return Err(format!(
            "URL has no specific path/slug to hide safely: {raw_url}"
        ));
    }

    let esc = css_escape_attr(path);
    Ok(vec![format!(
        "{domain}##a[href*=\"{esc}\"]:upward(article, li, [class*=\"card\"])"
    )])
}

fn build_rules_from_text(domain: &str, text: &str) -> Result<Vec<String>, String> {
    let lower = domain.trim().to_ascii_lowercase();
    let clean_domain = lower.strip_prefix("www.").unwrap_or(&lower);
    let escaped = ublock_escape_text(text);
    if clean_domain.is_empty() || escaped.is_empty() {
        return Err("Both domain and non-empty text are required.".to_string());
    }
    if clean_domain.contains("linuxfoundation.org") {
        return Ok(vec![format!(
            "mentorship.lfx.linuxfoundation.org##app-project-card:has-text({escaped}), mat-card:has-text({escaped})"
        )]);
    }
    if clean_domain.contains("slack.com") {
        return Ok(vec![format!(
            "app.slack.com##[data-qa=\"message_container\"]:has-text({escaped})"
        )]);
    }
    if clean_domain.contains("linkedin.com") {
        return Ok(vec![format!(
            "linkedin.com##.job-card-container:has-text({escaped}), .jobs-search-results__list-item:has-text({escaped}), .feed-shared-update-v2:has-text({escaped})"
        )]);
    }
    Ok(vec![format!(
        "{clean_domain}##article:has-text({escaped}), [class*=\"card\"]:has-text({escaped}), li:has-text({escaped})"
    )])
}

// --- Date / HTTP time formatting ---

fn civil_from_days(z: i64) -> (i64, u32, u32) {
    let z = z + 719468;
    let era = if z >= 0 { z } else { z - 146096 } / 146097;
    let doe = (z - era * 146097) as u64;
    let yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    let y = yoe as i64 + era * 400;
    let doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    let mp = (5 * doy + 2) / 153;
    let d = doy - (153 * mp + 2) / 5 + 1;
    let m = if mp < 10 { mp + 3 } else { mp - 9 };
    let y = if m <= 2 { y + 1 } else { y };
    (y, m as u32, d as u32)
}

fn format_http_date(t: SystemTime) -> String {
    let secs = t.duration_since(UNIX_EPOCH).unwrap_or_default().as_secs() as i64;
    let days = secs.div_euclid(86400);
    let rem = secs.rem_euclid(86400);
    let hh = rem / 3600;
    let mm = (rem % 3600) / 60;
    let ss = rem % 60;
    let (y, m, d) = civil_from_days(days);
    // 1970-01-01 was Thursday (index 4 when Sun=0)
    let wday = ((days + 4).rem_euclid(7)) as usize;
    const WDAYS: [&str; 7] = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
    const MONTHS: [&str; 12] = [
        "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
    ];
    format!(
        "{}, {:02} {} {:04} {:02}:{:02}:{:02} GMT",
        WDAYS[wday],
        d,
        MONTHS[(m.saturating_sub(1) as usize).min(11)],
        y,
        hh,
        mm,
        ss
    )
}

fn today_iso_local() -> String {
    if let Ok(out) = Command::new("date").arg("+%Y-%m-%d").output() {
        if out.status.success() {
            let s = String::from_utf8_lossy(&out.stdout).trim().to_string();
            if s.len() == 10 {
                return s;
            }
        }
    }
    let secs = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs() as i64;
    let (y, m, d) = civil_from_days(secs.div_euclid(86400));
    format!("{y:04}-{m:02}-{d:02}")
}

// --- Filter file operations ---

fn ensure_filter_file(path: &Path) -> Result<(), String> {
    if let Some(parent) = path.parent() {
        fs::create_dir_all(parent).map_err(|e| format!("mkdir failed: {e}"))?;
    }
    if !path.exists() {
        fs::write(path, HEADER).map_err(|e| format!("write header failed: {e}"))?;
    }
    Ok(())
}

fn append_rules(path: &Path, rules: &[String], note: Option<&str>) -> Result<usize, String> {
    ensure_filter_file(path)?;
    let content = fs::read_to_string(path).map_err(|e| format!("read failed: {e}"))?;
    let existing_lines: Vec<&str> = content.lines().collect();
    let existing_set: HashSet<&str> = existing_lines.iter().map(|l| l.trim()).collect();
    let new_rules: Vec<&String> = rules
        .iter()
        .filter(|r| !existing_set.contains(r.trim()))
        .collect();
    if new_rules.is_empty() {
        return Ok(0);
    }

    let mut additions: Vec<String> = Vec::new();
    if existing_lines
        .last()
        .is_some_and(|last| !last.trim().is_empty())
    {
        additions.push(String::new());
    }
    let clean_note = note
        .unwrap_or("")
        .replace('\r', " ")
        .replace('\n', " ")
        .trim()
        .to_string();
    let today = today_iso_local();
    let label = if clean_note.is_empty() {
        format!("! [{today}]")
    } else {
        format!("! [{today}] {clean_note}")
    };
    additions.push(label);
    for r in &new_rules {
        additions.push((*r).clone());
    }

    let mut fh = OpenOptions::new()
        .append(true)
        .open(path)
        .map_err(|e| format!("open append failed: {e}"))?;
    let chunk = format!("{}\n", additions.join("\n"));
    fh.write_all(chunk.as_bytes())
        .map_err(|e| format!("append failed: {e}"))?;
    Ok(new_rules.len())
}

fn remove_exact_rules(path: &Path, target_rules: &[String]) -> Result<usize, String> {
    let targets: HashSet<&str> = target_rules
        .iter()
        .map(|r| r.trim())
        .filter(|r| !r.is_empty())
        .collect();
    if targets.is_empty() || !path.exists() {
        return Ok(0);
    }
    let content = fs::read_to_string(path).map_err(|e| format!("read failed: {e}"))?;
    let mut kept: Vec<&str> = Vec::new();
    let mut removed = 0usize;
    for line in content.lines() {
        if !line.starts_with('!') && targets.contains(line.trim()) {
            removed += 1;
            if kept.last().is_some_and(|l| l.starts_with("! [20")) {
                kept.pop();
                while kept.last().is_some_and(|l| l.is_empty()) {
                    kept.pop();
                }
            }
            continue;
        }
        kept.push(line);
    }
    if removed > 0 {
        let joined = kept.join("\n");
        let trimmed = joined.trim_end();
        let out = if trimmed.is_empty() {
            String::new()
        } else {
            format!("{trimmed}\n")
        };
        fs::write(path, out).map_err(|e| format!("write failed: {e}"))?;
    }
    Ok(removed)
}

fn remove_matching(path: &Path, needle: &str) -> Result<usize, String> {
    if needle.trim().is_empty() {
        return Err("Removal needle cannot be empty.".to_string());
    }
    if !path.exists() {
        return Ok(0);
    }
    let content = fs::read_to_string(path).map_err(|e| format!("read failed: {e}"))?;
    let needle_low = needle.to_lowercase();
    let mut kept: Vec<&str> = Vec::new();
    let mut removed = 0usize;
    for line in content.lines() {
        if !line.starts_with('!') && line.to_lowercase().contains(&needle_low) {
            removed += 1;
            if kept.last().is_some_and(|l| l.starts_with("! [20")) {
                kept.pop();
                while kept.last().is_some_and(|l| l.is_empty()) {
                    kept.pop();
                }
            }
            continue;
        }
        kept.push(line);
    }
    if removed > 0 {
        let joined = kept.join("\n");
        let trimmed = joined.trim_end();
        let out = if trimmed.is_empty() {
            String::new()
        } else {
            format!("{trimmed}\n")
        };
        fs::write(path, out).map_err(|e| format!("write failed: {e}"))?;
    }
    Ok(removed)
}

fn active_rules(path: &Path) -> Result<Vec<String>, String> {
    ensure_filter_file(path)?;
    let content = fs::read_to_string(path).map_err(|e| format!("read failed: {e}"))?;
    Ok(content
        .lines()
        .filter(|l| !l.trim().is_empty() && !l.trim_start().starts_with('!'))
        .map(|l| l.to_string())
        .collect())
}

// --- Minimal HTTP/1.1 Server ---

const CORS_HEADERS: &str = "\
Access-Control-Allow-Origin: *\r\n\
Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n\
Access-Control-Allow-Headers: Content-Type, X-Zen-Hider\r\n";

fn write_response(
    stream: &mut TcpStream,
    status: &str,
    extra_headers: &str,
    body: &[u8],
) {
    let head = format!(
        "HTTP/1.1 {status}\r\n{CORS_HEADERS}{extra_headers}Content-Length: {}\r\nConnection: close\r\n\r\n",
        body.len()
    );
    let _ = stream.write_all(head.as_bytes());
    if !body.is_empty() {
        let _ = stream.write_all(body);
    }
    let _ = stream.flush();
}

fn write_json(stream: &mut TcpStream, status: &str, json_body: &str) {
    write_response(
        stream,
        status,
        "Content-Type: application/json; charset=utf-8\r\nCache-Control: no-store\r\n",
        json_body.as_bytes(),
    );
}

fn handle_client(mut stream: TcpStream, filter_file: Arc<PathBuf>, lock: Arc<Mutex<()>>) {
    let _ = stream.set_read_timeout(Some(Duration::from_secs(5)));
    let _ = stream.set_write_timeout(Some(Duration::from_secs(5)));

    let mut reader = BufReader::new(match stream.try_clone() {
        Ok(s) => s,
        Err(_) => return,
    });

    let mut request_line = String::new();
    if reader.read_line(&mut request_line).unwrap_or(0) == 0 {
        return;
    }
    let parts: Vec<&str> = request_line.split_whitespace().collect();
    if parts.len() < 2 {
        return;
    }
    let method = parts[0];
    let route = parts[1].split('?').next().unwrap_or(parts[1]);

    let mut headers: BTreeMap<String, String> = BTreeMap::new();
    loop {
        let mut line = String::new();
        if reader.read_line(&mut line).unwrap_or(0) == 0 {
            break;
        }
        let trimmed = line.trim_end_matches(&['\r', '\n'][..]);
        if trimmed.is_empty() {
            break;
        }
        if let Some((k, v)) = trimmed.split_once(':') {
            headers.insert(k.trim().to_ascii_lowercase(), v.trim().to_string());
        }
    }

    match method {
        "OPTIONS" => {
            let head = format!("HTTP/1.1 204 No Content\r\n{CORS_HEADERS}Connection: close\r\n\r\n");
            let _ = stream.write_all(head.as_bytes());
        }
        "HEAD" => {
            if route == "/hidden-opportunities.txt" {
                let res = {
                    let _g = lock.lock().unwrap();
                    ensure_filter_file(&filter_file).and_then(|_| {
                        let body = fs::read(&*filter_file).map_err(|e| e.to_string())?;
                        let mtime = fs::metadata(&*filter_file)
                            .and_then(|m| m.modified())
                            .unwrap_or(UNIX_EPOCH);
                        Ok((body.len(), mtime))
                    })
                };
                match res {
                    Ok((len, mtime)) => {
                        let head = format!(
                            "HTTP/1.1 200 OK\r\n{CORS_HEADERS}Content-Type: text/plain; charset=utf-8\r\nContent-Length: {len}\r\nLast-Modified: {}\r\nCache-Control: no-cache, no-store, must-revalidate\r\nConnection: close\r\n\r\n",
                            format_http_date(mtime)
                        );
                        let _ = stream.write_all(head.as_bytes());
                    }
                    Err(e) => write_json(
                        &mut stream,
                        "500 Internal Server Error",
                        &format!("{{\"ok\": false, \"error\": {}}}", json_escape_str(&e)),
                    ),
                }
            } else {
                let head = format!("HTTP/1.1 404 Not Found\r\n{CORS_HEADERS}Connection: close\r\n\r\n");
                let _ = stream.write_all(head.as_bytes());
            }
        }
        "GET" => {
            if route == "/hidden-opportunities.txt" {
                let res = {
                    let _g = lock.lock().unwrap();
                    ensure_filter_file(&filter_file).and_then(|_| {
                        let body = fs::read(&*filter_file).map_err(|e| e.to_string())?;
                        let mtime = fs::metadata(&*filter_file)
                            .and_then(|m| m.modified())
                            .unwrap_or(UNIX_EPOCH);
                        Ok((body, mtime))
                    })
                };
                match res {
                    Ok((body, mtime)) => {
                        let extra = format!(
                            "Content-Type: text/plain; charset=utf-8\r\nLast-Modified: {}\r\nCache-Control: no-cache, no-store, must-revalidate\r\n",
                            format_http_date(mtime)
                        );
                        write_response(&mut stream, "200 OK", &extra, &body);
                    }
                    Err(e) => write_json(
                        &mut stream,
                        "500 Internal Server Error",
                        &format!("{{\"ok\": false, \"error\": {}}}", json_escape_str(&e)),
                    ),
                }
            } else if route == "/health" {
                let count = {
                    let _g = lock.lock().unwrap();
                    active_rules(&filter_file).map(|r| r.len()).unwrap_or(0)
                };
                write_json(
                    &mut stream,
                    "200 OK",
                    &format!(
                        "{{\"ok\": true, \"service\": \"opportunity-hider\", \"rules\": {count}}}"
                    ),
                );
            } else {
                write_json(
                    &mut stream,
                    "404 Not Found",
                    "{\"ok\": false, \"error\": \"not found\"}",
                );
            }
        }
        "POST" => {
            if headers.get("x-zen-hider").map(|s| s.as_str()) != Some("1") {
                write_json(
                    &mut stream,
                    "403 Forbidden",
                    "{\"ok\": false, \"error\": \"missing X-Zen-Hider header\"}",
                );
                return;
            }
            let len: usize = headers
                .get("content-length")
                .and_then(|s| s.parse().ok())
                .unwrap_or(0);
            if len == 0 || len > 65536 {
                write_json(
                    &mut stream,
                    "400 Bad Request",
                    "{\"ok\": false, \"error\": \"Invalid request body size\"}",
                );
                return;
            }
            let mut body_buf = vec![0u8; len];
            if reader.read_exact(&mut body_buf).is_err() {
                write_json(
                    &mut stream,
                    "400 Bad Request",
                    "{\"ok\": false, \"error\": \"Failed to read request body\"}",
                );
                return;
            }
            let body_str = match String::from_utf8(body_buf) {
                Ok(s) => s,
                Err(_) => {
                    write_json(
                        &mut stream,
                        "400 Bad Request",
                        "{\"ok\": false, \"error\": \"Invalid UTF-8\"}",
                    );
                    return;
                }
            };
            let obj = match parse_json(&body_str) {
                Ok(Json::Obj(m)) => m,
                Ok(_) => {
                    write_json(
                        &mut stream,
                        "400 Bad Request",
                        "{\"ok\": false, \"error\": \"JSON object expected\"}",
                    );
                    return;
                }
                Err(e) => {
                    write_json(
                        &mut stream,
                        "400 Bad Request",
                        &format!("{{\"ok\": false, \"error\": {}}}", json_escape_str(&e)),
                    );
                    return;
                }
            };

            if route == "/hide-opportunity" {
                let url = match obj.get("url") {
                    Some(Json::Str(s)) => s.trim().to_string(),
                    _ => String::new(),
                };
                let note = match obj.get("note") {
                    Some(Json::Str(s)) => s.trim().to_string(),
                    _ => String::new(),
                };
                match build_rules_from_url(&url) {
                    Ok(rules) => {
                        let note_eff = if note.is_empty() {
                            url.as_str()
                        } else {
                            note.as_str()
                        };
                        let added_res = {
                            let _g = lock.lock().unwrap();
                            append_rules(&filter_file, &rules, Some(note_eff))
                        };
                        match added_res {
                            Ok(added) => write_json(
                                &mut stream,
                                "200 OK",
                                &format!(
                                    "{{\"ok\": true, \"added\": {added}, \"rules\": {}}}",
                                    json_str_array(&rules)
                                ),
                            ),
                            Err(e) => write_json(
                                &mut stream,
                                "500 Internal Server Error",
                                &format!("{{\"ok\": false, \"error\": {}}}", json_escape_str(&e)),
                            ),
                        }
                    }
                    Err(e) => write_json(
                        &mut stream,
                        "400 Bad Request",
                        &format!("{{\"ok\": false, \"error\": {}}}", json_escape_str(&e)),
                    ),
                }
            } else if route == "/unhide-opportunity" {
                let rules_opt = match obj.get("rules") {
                    Some(Json::Arr(items)) => Some(
                        items
                            .iter()
                            .filter_map(|v| match v {
                                Json::Str(s) => Some(s.clone()),
                                _ => None,
                            })
                            .collect::<Vec<_>>(),
                    ),
                    _ => None,
                };
                let Some(rules) = rules_opt else {
                    write_json(
                        &mut stream,
                        "400 Bad Request",
                        "{\"ok\": false, \"error\": \"rules list required\"}",
                    );
                    return;
                };
                let removed_res = {
                    let _g = lock.lock().unwrap();
                    remove_exact_rules(&filter_file, &rules)
                };
                match removed_res {
                    Ok(removed) => write_json(
                        &mut stream,
                        "200 OK",
                        &format!("{{\"ok\": true, \"removed\": {removed}}}"),
                    ),
                    Err(e) => write_json(
                        &mut stream,
                        "500 Internal Server Error",
                        &format!("{{\"ok\": false, \"error\": {}}}", json_escape_str(&e)),
                    ),
                }
            } else {
                write_json(
                    &mut stream,
                    "404 Not Found",
                    "{\"ok\": false, \"error\": \"not found\"}",
                );
            }
        }
        _ => {
            write_json(
                &mut stream,
                "405 Method Not Allowed",
                "{\"ok\": false, \"error\": \"method not allowed\"}",
            );
        }
    }
}

fn serve(host: &str, port: u16, filter_file: PathBuf) -> Result<(), String> {
    ensure_filter_file(&filter_file)?;
    let addr = format!("{host}:{port}");
    let listener = TcpListener::bind(&addr).map_err(|e| format!("bind {addr} failed: {e}"))?;
    let file_arc = Arc::new(filter_file);
    let lock = Arc::new(Mutex::new(()));

    for incoming in listener.incoming() {
        if let Ok(stream) = incoming {
            let f = Arc::clone(&file_arc);
            let l = Arc::clone(&lock);
            thread::spawn(move || handle_client(stream, f, l));
        }
    }
    Ok(())
}

fn print_usage() {
    eprintln!(
        "Usage:
  opportunity-hider serve [--host 127.0.0.1] [--port 48921] [--file PATH]
  opportunity-hider [--file PATH] add [--note LABEL] <url>...
  opportunity-hider [--file PATH] add-text [--note LABEL] <domain> <text>
  opportunity-hider [--file PATH] remove <needle>
  opportunity-hider [--file PATH] list"
    );
}

fn main() {
    let args: Vec<String> = env::args().skip(1).collect();
    if args.is_empty() || matches!(args[0].as_str(), "-h" | "--help") {
        print_usage();
        return;
    }

    let mut file = default_filter_file();
    let mut i = 0usize;
    if args.get(i).map(|s| s.as_str()) == Some("--file") {
        if let Some(p) = args.get(i + 1) {
            file = PathBuf::from(p);
            i += 2;
        }
    }

    let cmd = args.get(i).map(|s| s.as_str()).unwrap_or("");
    i += 1;

    let res: Result<(), String> = match cmd {
        "serve" => {
            let mut host = "127.0.0.1".to_string();
            let mut port: u16 = 48921;
            while i < args.len() {
                match args[i].as_str() {
                    "--host" => {
                        if let Some(v) = args.get(i + 1) {
                            host = v.clone();
                            i += 2;
                        } else {
                            return;
                        }
                    }
                    "--port" => {
                        if let Some(v) = args.get(i + 1) {
                            port = v.parse().unwrap_or(48921);
                            i += 2;
                        } else {
                            return;
                        }
                    }
                    "--file" => {
                        if let Some(v) = args.get(i + 1) {
                            file = PathBuf::from(v);
                            i += 2;
                        } else {
                            return;
                        }
                    }
                    _ => i += 1,
                }
            }
            serve(&host, port, file)
        }
        "add" => {
            let mut note = String::new();
            let mut urls = Vec::new();
            while i < args.len() {
                match args[i].as_str() {
                    "--note" => {
                        if let Some(v) = args.get(i + 1) {
                            note = v.clone();
                            i += 2;
                        } else {
                            break;
                        }
                    }
                    "--file" => {
                        if let Some(v) = args.get(i + 1) {
                            file = PathBuf::from(v);
                            i += 2;
                        } else {
                            break;
                        }
                    }
                    other => {
                        urls.push(other.to_string());
                        i += 1;
                    }
                }
            }
            if urls.is_empty() {
                Err("add requires at least one URL".to_string())
            } else {
                let mut err = None;
                for url in &urls {
                    match build_rules_from_url(url) {
                        Ok(rules) => {
                            let label = if note.is_empty() {
                                url.as_str()
                            } else {
                                note.as_str()
                            };
                            match append_rules(&file, &rules, Some(label)) {
                                Ok(added) => {
                                    println!("[{}] {url}", if added > 0 { "ADDED" } else { "EXISTS" });
                                }
                                Err(e) => {
                                    err = Some(e);
                                    break;
                                }
                            }
                        }
                        Err(e) => {
                            err = Some(e);
                            break;
                        }
                    }
                }
                match err {
                    Some(e) => Err(e),
                    None => Ok(()),
                }
            }
        }
        "add-text" => {
            let mut note = String::new();
            let mut pos = Vec::new();
            while i < args.len() {
                match args[i].as_str() {
                    "--note" => {
                        if let Some(v) = args.get(i + 1) {
                            note = v.clone();
                            i += 2;
                        } else {
                            break;
                        }
                    }
                    "--file" => {
                        if let Some(v) = args.get(i + 1) {
                            file = PathBuf::from(v);
                            i += 2;
                        } else {
                            break;
                        }
                    }
                    other => {
                        pos.push(other.to_string());
                        i += 1;
                    }
                }
            }
            if pos.len() < 2 {
                Err("add-text requires <domain> <text>".to_string())
            } else {
                let (domain, text) = (&pos[0], &pos[1]);
                build_rules_from_text(domain, text).and_then(|rules| {
                    let fallback = format!("{domain}: {text}");
                    let label = if note.is_empty() {
                        fallback.as_str()
                    } else {
                        note.as_str()
                    };
                    let added = append_rules(&file, &rules, Some(label))?;
                    println!(
                        "[{}] {domain} :: {text}",
                        if added > 0 { "ADDED" } else { "EXISTS" }
                    );
                    Ok(())
                })
            }
        }
        "remove" => {
            let mut needle = None;
            while i < args.len() {
                if args[i] == "--file" {
                    if let Some(v) = args.get(i + 1) {
                        file = PathBuf::from(v);
                        i += 2;
                    } else {
                        break;
                    }
                } else if needle.is_none() {
                    needle = Some(args[i].clone());
                    i += 1;
                } else {
                    i += 1;
                }
            }
            match needle {
                Some(n) => remove_matching(&file, &n).map(|removed| {
                    println!("[REMOVED] {removed} rule(s) matching '{n}'");
                }),
                None => Err("remove requires <needle>".to_string()),
            }
        }
        "list" => active_rules(&file).map(|rules| {
            for r in &rules {
                println!("{r}");
            }
            println!("Total: {} rule(s)", rules.len());
        }),
        _ => {
            print_usage();
            std::process::exit(2);
        }
    };

    if let Err(e) = res {
        eprintln!("Error: {e}");
        std::process::exit(1);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_linkedin_job_and_urn() {
        let r1 = build_rules_from_url("https://www.linkedin.com/jobs/view/4123456789/?ref=abc").unwrap();
        assert_eq!(
            r1[0],
            "linkedin.com##li[data-occludable-job-id=\"4123456789\"], div[data-job-id=\"4123456789\"], a[href*=\"/jobs/view/4123456789\"]:upward(li, .job-card-container, .jobs-search-results__list-item)"
        );
        let r2 = build_rules_from_url("https://www.linkedin.com/jobs/search/?currentJobId=9876543").unwrap();
        assert!(r2[0].contains("data-job-id=\"9876543\""));
        let r3 = build_rules_from_url("https://www.linkedin.com/feed/update/urn:li:activity:712345/").unwrap();
        assert!(r3[0].contains("data-urn=\"urn:li:activity:712345\""));
        assert!(build_rules_from_url("https://www.linkedin.com/jobs/").is_err());
    }

    #[test]
    fn test_domain_specific_rules() {
        let epic = build_rules_from_url("https://store.epicgames.com/en-US/p/hades").unwrap();
        assert_eq!(
            epic[0],
            "store.epicgames.com##a[href*=\"/p/hades\"]:upward(li, article, [data-testid*=\"card\"], [data-component*=\"Card\"])"
        );
        let devpost = build_rules_from_url("https://ai-hack-2026.devpost.com/").unwrap();
        assert!(devpost[0].contains("a[href*=\"ai-hack-2026.devpost.com\"]"));
        let youthall = build_rules_from_url("https://www.youthall.com/tr/jobs/cloud-intern/").unwrap();
        assert!(youthall[0].contains("youthall.com##a[href*=\"/jobs/cloud-intern\" i]"));
        let lfx = build_rules_from_url("https://mentorship.lfx.linuxfoundation.org/#project/abc-123").unwrap();
        assert!(lfx[0].contains("a[href*=\"project/abc-123\"]"));
    }

    #[test]
    fn test_append_and_remove_exact_roundtrip() {
        let tmp = env::temp_dir().join(format!("opp_hider_test_{}.txt", std::process::id()));
        let _ = fs::remove_file(&tmp);
        let rules = build_rules_from_url("https://coderspace.io/etkinlikler/aws-day").unwrap();
        assert_eq!(append_rules(&tmp, &rules, Some("AWS Day")).unwrap(), 1);
        assert_eq!(append_rules(&tmp, &rules, Some("AWS Day")).unwrap(), 0);
        assert_eq!(active_rules(&tmp).unwrap().len(), 1);
        assert_eq!(remove_exact_rules(&tmp, &rules).unwrap(), 1);
        assert_eq!(active_rules(&tmp).unwrap().len(), 0);
        let _ = fs::remove_file(&tmp);
    }

    #[test]
    fn test_json_parser() {
        let j = parse_json(r#"{"url": "https://example.com/job/1", "rules": ["a", "b"]}"#).unwrap();
        if let Json::Obj(m) = j {
            assert_eq!(m.get("url"), Some(&Json::Str("https://example.com/job/1".into())));
        } else {
            panic!("expected obj");
        }
    }
}
