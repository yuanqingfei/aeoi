//! Robust "does the final answer state this number?" checking.
//!
//! Models write numbers as plain decimals, `0.09516`, `z - 0.9048` (sign separated by a space),
//! LaTeX (`\frac{1}{2}`, `3.2 \times 10^{-3}`, `0{,}9048`, `-\infty`), unicode (`−`, `×10⁻³`),
//! complex pairs (`-0.69 ± 0.97j`) and rounded to 3–4 significant figures. Every number found is a
//! candidate with the resolution it was printed at; a candidate matches the expected value `x` when
//! `|y − x| ≤ max(rel·|x|, ½·ulp(y) (if ≥ 2 significant digits), abs)`, optionally up to sign
//! (`allow_sign_flip`: factor form `z − 0.9048` for a coefficient of −0.9048, phase written as lag).
use regex::Regex;
use std::sync::OnceLock;

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Cand {
    pub value: f64,
    /// Half a unit in the last printed place (0 when not meaningful, e.g. derived values).
    pub half_ulp: f64,
    pub sig_digits: usize,
}

fn re(cell: &'static OnceLock<Regex>, pat: &str) -> &'static Regex {
    cell.get_or_init(|| Regex::new(pat).unwrap())
}

const SUP: [(char, char); 12] = [('⁰', '0'), ('¹', '1'), ('²', '2'), ('³', '3'), ('⁴', '4'), ('⁵', '5'), ('⁶', '6'), ('⁷', '7'), ('⁸', '8'), ('⁹', '9'), ('⁻', '-'), ('⁺', '+')];

/// Normalise unicode/LaTeX number spellings to plain ASCII `1.5e-3` forms.
pub fn normalize(text: &str) -> String {
    let mut t: String = text
        .chars()
        .map(|c| match c {
            '−' | '–' | '—' | '‒' => '-',
            '，' => ',',
            '．' => '.',
            _ => c,
        })
        .collect();
    // superscript exponents: 10⁻³ → 10^-3
    {
        let mut out = String::with_capacity(t.len());
        let mut in_sup = false;
        for c in t.chars() {
            if let Some((_, a)) = SUP.iter().find(|(s, _)| *s == c) {
                if !in_sup {
                    out.push('^');
                    in_sup = true;
                }
                out.push(*a);
            } else {
                in_sup = false;
                out.push(c);
            }
        }
        t = out;
    }
    t = t.replace("{,}", ".").replace("\\,", "").replace("\\!", "").replace("\\;", " ").replace("\\ ", " ").replace("\\left", "").replace("\\right", "");
    t = t.replace("\\infty", "∞").replace("\\pm", "±").replace("\\mp", "±");
    static MANT: OnceLock<Regex> = OnceLock::new();
    // "3.2 \times 10^{-3}", "3.2×10^-3", "3.2 \cdot 10^{-3}", "3.2 x 10^-3", "3.2*10**-3"
    let r = re(&MANT, r"(\d)\s*(?:\\times|×|\\cdot|·|\*|x)\s*10\s*(?:\^|\*\*)\s*\{?\s*([+-]?\d+)\s*\}?");
    t = r.replace_all(&t, "${1}e${2}").into_owned();
    t
}

fn parse_num(s: &str) -> Option<Cand> {
    let value: f64 = s.trim_end_matches('.').parse().ok()?;
    let (mant, exp) = match s.find(['e', 'E']) {
        Some(i) => (&s[..i], s[i + 1..].parse::<i32>().unwrap_or(0)),
        None => (s, 0),
    };
    let mant = mant.trim_start_matches(['-', '+']);
    let decimals = mant.find('.').map(|i| mant.len() - i - 1).unwrap_or(0) as i32;
    let digits: String = mant.chars().filter(|c| c.is_ascii_digit()).collect();
    let sig_digits = digits.trim_start_matches('0').len().max(if digits.chars().all(|c| c == '0') { 1 } else { 0 });
    let half_ulp = 0.5 * 10f64.powi(exp - decimals);
    Some(Cand { value, half_ulp, sig_digits })
}

/// All numeric candidates in `text` (plain numbers, simple fractions, ± pairs, √n).
pub fn candidates(text: &str) -> Vec<Cand> {
    let t = normalize(text);
    static NUM: OnceLock<Regex> = OnceLock::new();
    static FRAC: OnceLock<Regex> = OnceLock::new();
    static SLASH: OnceLock<Regex> = OnceLock::new();
    static SQRT: OnceLock<Regex> = OnceLock::new();
    // a sign counts only when directly attached (−0.9 / =-0.9); "z - 0.9" leaves 0.9 (see allow_sign_flip)
    let num = re(&NUM, r"(?:^|[^A-Za-z0-9_.])(-?)(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)");
    let mut out = vec![];
    for c in num.captures_iter(&t) {
        let s = format!("{}{}", &c[1], &c[2]);
        if let Some(mut n) = parse_num(&s) {
            out.push(n);
            // number following ± also counts with the other sign
            let ns = c.get(1).unwrap().start();
            if t[..ns].trim_end().ends_with('±') {
                n.value = -n.value;
                out.push(n);
            }
        }
    }
    let derived = |v: f64| Cand { value: v, half_ulp: 0.0, sig_digits: 0 };
    let frac = re(&FRAC, r"(-?)\s*\\[dt]?frac\s*\{\s*(-?[\d.]+)\s*\}\s*\{\s*(-?[\d.]+)\s*\}");
    for c in frac.captures_iter(&t) {
        if let (Ok(a), Ok(b)) = (c[2].parse::<f64>(), c[3].parse::<f64>()) {
            if b != 0.0 {
                let v = a / b;
                out.push(derived(if &c[1] == "-" { -v } else { v }));
            }
        }
    }
    let slash = re(&SLASH, r"(-?\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)(?:[^\d.(]|$)");
    for c in slash.captures_iter(&t) {
        if let (Ok(a), Ok(b)) = (c[1].parse::<f64>(), c[2].parse::<f64>()) {
            if b != 0.0 {
                out.push(derived(a / b));
            }
        }
    }
    let sqrt = re(&SQRT, r"(?:\\sqrt\s*\{\s*([\d.]+)\s*\}|√\s*([\d.]+))");
    for c in sqrt.captures_iter(&t) {
        if let Ok(a) = c.get(1).or(c.get(2)).unwrap().as_str().parse::<f64>() {
            out.push(derived(a.sqrt()));
        }
    }
    out
}

pub struct Tol {
    pub rel: f64,
    /// Absolute tolerance; applied for any expected value (explicit) or only near zero (default).
    pub abs: Option<f64>,
    pub allow_sign_flip: bool,
}

impl Default for Tol {
    fn default() -> Self {
        Tol { rel: 0.02, abs: None, allow_sign_flip: false }
    }
}

pub fn matches(c: &Cand, x: f64, tol: &Tol) -> bool {
    let near_zero_abs = if x.abs() < 1e-9 { 1e-3 } else { 0.0 };
    let ulp = if c.sig_digits >= 2 { c.half_ulp * 1.000001 } else { 0.0 };
    let t = (tol.rel * x.abs()).max(ulp).max(tol.abs.unwrap_or(near_zero_abs));
    (c.value - x).abs() <= t || (tol.allow_sign_flip && (c.value + x).abs() <= t)
}

pub fn text_has(text: &str, x: f64, tol: &Tol) -> bool {
    candidates(text).iter().any(|c| matches(c, x, tol))
}

pub const INF_WORDS: [&str; 9] = ["∞", "\\infty", "无穷", "Inf", "inf", "无限", "无相位穿越", "不存在相位穿越", "没有相位穿越"];

/// Scale implied by a unit suffix immediately after a number (F-5(c), v0.4.29).
/// Recognised units: Hz, s / sec / 秒, rad/s. Prefixes: k/K, M, m, µ/μ/u, G, n, and
/// the spellings kilo/mega/milli/micro. `M` vs `m` is significant (`MHz` vs `mHz`).
/// Returns `None` when no recognised unit follows (the number is already in the target unit).
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum QtyUnit {
    Hz,
    RadS,
    Seconds,
}

impl QtyUnit {
    pub fn parse(s: &str) -> Option<Self> {
        let s = s.trim();
        let lc = s.to_ascii_lowercase().replace('_', "/").replace('·', "/");
        if lc == "hz" || lc == "hertz" {
            Some(QtyUnit::Hz)
        } else if lc == "rad/s" || lc == "rad/sec" || lc == "rads" || lc == "radian/s" || lc == "radians/s" {
            Some(QtyUnit::RadS)
        } else if lc == "s" || lc == "sec" || lc == "second" || lc == "seconds" || s == "秒" {
            Some(QtyUnit::Seconds)
        } else {
            None
        }
    }
}

/// Declared unit of a parameter: `x-aeoi-unit` if present, otherwise a field-name suffix (`_hz`, `_rad_s`).
pub fn declared_unit(field: &str, schema_unit: Option<&str>) -> Option<QtyUnit> {
    if let Some(u) = schema_unit.map(str::trim).filter(|s| !s.is_empty()) {
        if let Some(q) = QtyUnit::parse(u) {
            return Some(q);
        }
    }
    unit_from_field_suffix(field)
}

pub fn unit_from_field_suffix(field: &str) -> Option<QtyUnit> {
    if field.ends_with("_rad_s") || field.ends_with("_rad_per_s") {
        Some(QtyUnit::RadS)
    } else if field.ends_with("_hz") {
        Some(QtyUnit::Hz)
    } else {
        None
    }
}

/// Factor that converts a value in `from` into `to`. `None` if the quantities are incompatible.
pub fn conversion_factor(from: QtyUnit, to: QtyUnit) -> Option<f64> {
    use QtyUnit::*;
    match (from, to) {
        (a, b) if a == b => Some(1.0),
        (Hz, RadS) => Some(std::f64::consts::TAU),
        (RadS, Hz) => Some(1.0 / std::f64::consts::TAU),
        _ => None,
    }
}

/// After converting a quoted number into the parameter unit, accept `x` when it agrees
/// to relative 1e-6, or equals `y` rounded to d decimal places (d = 0..=8) with
/// |x−y| ≤ ½·10^{-d} **and** a relative cap of 1e-4 (so d=0 cannot accept "0" vs 0.1458).
pub fn converted_matches(x: f64, y: f64) -> bool {
    let scale = x.abs().max(y.abs()).max(1e-12);
    if (x - y).abs() <= 1e-6 * scale {
        return true;
    }
    // Integer / decimal rounding covers 85·2π → 534.07 and 3500·2π → 21991, but
    // |x−y| ≤ 0.5 alone would let a lone "0" in the prompt satisfy 0.1458.
    if (x - y).abs() > 1e-4 * scale {
        return false;
    }
    for d in 0..=8 {
        let fac = 10f64.powi(d);
        let rounded = (y * fac).round() / fac;
        let half = 0.5 / fac;
        if (x - rounded).abs() <= 1e-12 * scale.max(1.0) && (x - y).abs() <= half + 1e-15 * scale.max(1.0) {
            return true;
        }
    }
    false
}

/// Parse a leading SI prefix + recognised unit in `suffix`. Returns (si_scale, unit, bytes_consumed).
/// Prefixes without a recognised unit yield `None` (a bare "3.5k" does not scale).
fn starts_ascii_word(s: &str, word: &str) -> bool {
    s.len() >= word.len() && s.is_char_boundary(word.len()) && s[..word.len()].eq_ignore_ascii_case(word)
}

pub fn parse_unit_suffix(suffix: &str) -> Option<(f64, QtyUnit, usize)> {
    let ws = suffix.len() - suffix.trim_start().len();
    let s = &suffix[ws..];
    if s.is_empty() {
        return None;
    }
    let (prefix, rest) = if starts_ascii_word(s, "kilo") {
        (1e3, &s[4..])
    } else if starts_ascii_word(s, "mega") {
        (1e6, &s[4..])
    } else if starts_ascii_word(s, "milli") {
        (1e-3, &s[5..])
    } else if starts_ascii_word(s, "micro") {
        (1e-6, &s[5..])
    } else if s.starts_with('k') || s.starts_with('K') {
        (1e3, &s[1..])
    } else if s.starts_with('M') {
        (1e6, &s[1..])
    } else if s.starts_with('G') {
        (1e9, &s[1..])
    } else if s.starts_with('µ') || s.starts_with('μ') {
        let i = s.chars().next().unwrap().len_utf8();
        (1e-6, &s[i..])
    } else if s.starts_with('u') && !starts_ascii_word(s, "unit") {
        (1e-6, &s[1..])
    } else if s.starts_with('m') {
        (1e-3, &s[1..])
    } else if s.starts_with('n') {
        (1e-9, &s[1..])
    } else {
        (1.0, s)
    };
    let rest = rest.trim_start();
    let consumed_before_rest = ws + (suffix[ws..].len() - rest.len());
    let (unit, unit_len) = parse_unit_token(rest)?;
    Some((prefix, unit, consumed_before_rest + unit_len))
}

fn parse_unit_token(rest: &str) -> Option<(QtyUnit, usize)> {
    let lc = rest.to_ascii_lowercase();
    let candidates: [(&str, QtyUnit); 11] = [
        ("hertz", QtyUnit::Hz),
        ("hz", QtyUnit::Hz),
        ("rad/sec", QtyUnit::RadS),
        ("rad/s", QtyUnit::RadS),
        ("rad_s", QtyUnit::RadS),
        ("rads", QtyUnit::RadS),
        ("sec", QtyUnit::Seconds),
        ("seconds", QtyUnit::Seconds),
        ("second", QtyUnit::Seconds),
        ("秒", QtyUnit::Seconds),
        ("s", QtyUnit::Seconds),
    ];
    for (tok, u) in candidates {
        if rest.starts_with(tok) || lc.starts_with(tok) {
            // "s" must not swallow "sec" already handled; reject "s" followed by a letter ("sample")
            if tok == "s" && lc.as_bytes().get(1).is_some_and(|b| b.is_ascii_alphabetic()) {
                continue;
            }
            // "rads" already listed; bare "rad" (an angle) is not a frequency unit
            let len = if tok == "秒" { "秒".len() } else { tok.len() };
            // for non-ascii 秒
            let len = rest.chars().take(tok.chars().count()).map(|c| c.len_utf8()).sum::<usize>().max(len);
            if tok.chars().all(|c| c.is_ascii()) {
                if !lc.starts_with(tok) {
                    continue;
                }
                return Some((u, tok.len()));
            }
            if rest.starts_with(tok) {
                return Some((u, tok.len()));
            }
            let _ = len;
        }
    }
    None
}

/// Scale implied by a unit suffix immediately after a number (F-5(c)).
/// Returns `None` when no recognised unit follows.
pub fn si_unit_scale(suffix: &str) -> Option<f64> {
    parse_unit_suffix(suffix).map(|(scale, _, _)| scale)
}

#[derive(Clone, Debug)]
pub struct MeasuredNumber {
    pub value: f64,
    pub si_scale: f64,
    pub unit: Option<QtyUnit>,
    pub half_ulp: f64,
    pub span: String,
}

impl MeasuredNumber {
    /// Quoted value expressed in `param` (if any). Unitless quotes never apply a prefix or 2π.
    pub fn in_unit(&self, param: Option<QtyUnit>) -> Option<f64> {
        match (self.unit, param) {
            (None, _) => Some(self.value),
            (Some(_), None) => Some(self.value * self.si_scale),
            (Some(u), Some(p)) => conversion_factor(u, p).map(|c| self.value * self.si_scale * c),
        }
    }

    pub fn matches(&self, x: f64, param: Option<QtyUnit>) -> bool {
        let Some(y) = self.in_unit(param) else { return false };
        if self.unit.is_none() || conversion_factor(self.unit.unwrap(), param.unwrap_or(self.unit.unwrap())).is_some_and(|c| (c - 1.0).abs() < f64::EPSILON) || param.is_none() {
            // same unit / no declared unit / unitless: also honour quoted half-ulp (existing SI rule)
            if param.is_none() || self.unit.is_none() || self.unit == param {
                let scale = if self.unit.is_some() { self.si_scale } else { 1.0 };
                let abs_err = (y - x).abs();
                // half-ulp of a 1-digit integer is 0.5; cap relatively so "0" ≠ 0.1458.
                if abs_err <= 1e-9 * x.abs().max(1e-12) + self.half_ulp * scale.abs()
                    && abs_err <= 1e-4 * x.abs().max(y.abs()).max(1e-12)
                {
                    return true;
                }
            }
        }
        converted_matches(x, y)
    }
}

fn number_regex() -> &'static Regex {
    static NUM: OnceLock<Regex> = OnceLock::new();
    re(&NUM, r"(?:^|[^A-Za-z0-9_.])(-?)(\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)")
}

/// Numbers in `text` together with the SI scale and unit written after each one.
pub fn numbers_with_si(quote: &str) -> Vec<MeasuredNumber> {
    measured_in(quote).0
}

/// Like `numbers_with_si`, but keep the original (unsquashed) substring of `text` as `span`.
pub fn measured_in(text: &str) -> (Vec<MeasuredNumber>, ) {
    let t = normalize(text);
    let mut out = vec![];
    let num = number_regex();
    for c in num.captures_iter(&t) {
        let s = format!("{}{}", &c[1], &c[2]);
        let Some(n) = parse_num(&s) else { continue };
        let start = c.get(1).unwrap().start();
        let end = c.get(2).unwrap().end();
        let (si_scale, unit, consume) = match parse_unit_suffix(&t[end..]) {
            Some((sc, u, n)) => (sc, Some(u), n),
            None => (1.0, None, 0),
        };
        let span = t[start..end + consume].trim().to_string();
        out.push(MeasuredNumber { value: n.value, si_scale, unit, half_ulp: n.half_ulp, span });
    }
    (out,)
}

/// Whether `quote` states the number `x`. When `param_unit` is `Some`, honour Hz↔rad/s (2π)
/// provided the quote carries an explicit unit. Unitless quotes never convert.
pub fn quote_states_number_in(quote: &str, x: f64, param_unit: Option<&str>) -> bool {
    let pu = param_unit.and_then(QtyUnit::parse);
    measured_in(quote).0.iter().any(|m| m.matches(x, pu))
}

pub fn quote_states_number(quote: &str, x: f64) -> bool {
    quote_states_number_in(quote, x, None)
}

/// Spans in `user_text` whose measured number matches `x` in `param_unit`.
pub fn matching_source_spans(user_text: &str, x: f64, param_unit: Option<&str>) -> Vec<String> {
    let pu = param_unit.and_then(QtyUnit::parse);
    let mut spans = Vec::new();
    for m in measured_in(user_text).0 {
        if m.matches(x, pu) && !spans.contains(&m.span) {
            spans.push(m.span);
        }
    }
    spans
}

/// All number+unit spans in `user_text` compatible with `param_unit` (or any recognised unit if none).
pub fn candidate_source_spans(user_text: &str, param_unit: Option<&str>) -> Vec<String> {
    let pu = param_unit.and_then(QtyUnit::parse);
    let mut spans = Vec::new();
    for m in measured_in(user_text).0 {
        if m.unit.is_none() {
            continue;
        }
        if let Some(p) = pu {
            if conversion_factor(m.unit.unwrap(), p).is_none() {
                continue;
            }
        }
        if !spans.contains(&m.span) {
            spans.push(m.span);
        }
    }
    spans
}

/// Pick a unique original substring that states `x`, preferring spans with an explicit unit.
/// Several different matching spans → `None` (caller should list candidates).
pub fn unique_source_span(user_text: &str, x: f64, param_unit: Option<&str>) -> Option<String> {
    let matches = matching_source_spans(user_text, x, param_unit);
    if matches.is_empty() {
        return None;
    }
    let pu = param_unit.and_then(QtyUnit::parse);
    let with_unit: Vec<String> = measured_in(user_text)
        .0
        .into_iter()
        .filter(|m| m.matches(x, pu) && m.unit.is_some())
        .map(|m| m.span)
        .fold(Vec::new(), |mut acc, s| {
            if !acc.contains(&s) {
                acc.push(s);
            }
            acc
        });
    let pool = if with_unit.len() == 1 {
        with_unit
    } else if with_unit.is_empty() {
        matches
    } else {
        with_unit
    };
    if pool.len() == 1 { Some(pool.into_iter().next().unwrap()) } else { None }
}

mod tests {
    use super::*;
    fn vals(s: &str) -> Vec<f64> {
        candidates(s).iter().map(|c| c.value).collect()
    }
    #[test]
    fn formats() {
        assert_eq!(vals("K = [1, 1.732]，S≈−0.5e-3；超调 37.2%"), vec![1.0, 1.732, -0.0005, 37.2]);
        assert_eq!(vals("x2 = 3×10^-2"), vec![0.03]);
        assert_eq!(vals("3.2 \\times 10^{-3}"), vec![0.0032]);
        assert_eq!(vals("1.5×10⁻³"), vec![0.0015]);
        assert_eq!(vals("0{,}9048"), vec![0.9048]);
        assert!(vals("$$G(z) = \\frac{0.09516}{z - 0.9048}$$").contains(&0.9048));
        assert!(vals("\\frac{1}{4}").contains(&0.25));
        assert!(vals("p = -0.6943 \\pm 0.9655i").contains(&-0.9655));
        assert!(vals("√2").iter().any(|v| (v - 2f64.sqrt()).abs() < 1e-12));
        assert_eq!(vals("超调37.2%，x1 a2"), vec![37.2]); // digits glued to identifiers are not numbers
    }
    #[test]
    fn rounding_and_sign() {
        let d = Tol::default();
        // c2d-01: 0.09516/(z − 0.9048)
        let ans = "$$G(z) = \\frac{0.09516}{z - 0.9048}$$";
        assert!(text_has(ans, 0.09516258196404048, &d));
        assert!(!text_has(ans, -0.9048374180359595, &d));
        assert!(text_has(ans, -0.9048374180359595, &Tol { allow_sign_flip: true, ..Tol::default() }));
        // 3 significant figures of a small value: 0.00483 for 0.004833
        assert!(text_has("0.00483", 0.0048330, &d));
        // a 1-significant-figure "0.1" does not count for 0.0952 (rel 2% fails, ulp rule needs ≥2 digits)
        assert!(!text_has("约 0.1", 0.0952, &d));
        // rounding to printed resolution beyond 2%: 0.012 for 0.01245 (half ulp 0.0005)
        assert!(text_has("0.012", 0.01245, &d));
        // zero expected
        assert!(text_has("实部 0.000", 1e-12, &d));
        // the old absolute 1e-3 floor no longer makes tiny values match anything nearby
        assert!(!text_has("0.004", 0.0048, &d));
    }

    #[test]
    fn si_prefixes_and_units() {
        assert!(quote_states_number("3.5kHz", 3500.0));
        assert!(quote_states_number("3.5 kHz", 3500.0));
        assert!(quote_states_number("48kHz", 48000.0));
        assert!(quote_states_number("T=20ms", 0.02));
        assert!(quote_states_number("5 µs", 5e-6));
        assert!(quote_states_number("2.0 krad/s", 2000.0));
        assert!(quote_states_number("1 MHz", 1e6));
        assert!(quote_states_number("10 mHz", 0.01));
        assert!(quote_states_number("3500 Hz", 3500.0));
        assert!(!quote_states_number("3.5kHz", 3.5));
        assert!(!quote_states_number("3.5", 3500.0));
        // A: Hz ↔ rad/s only with an explicit unit on the quote and a declared parameter unit
        assert!(quote_states_number_in("85 Hz", 534.07, Some("rad/s")));
        assert!(quote_states_number_in("3.5kHz", 21991.0, Some("rad/s")));
        assert!(quote_states_number_in("534.07 rad/s", 85.0, Some("Hz")));
        assert!(!quote_states_number_in("85", 534.07, Some("rad/s")));
        assert!(!quote_states_number_in("85 k", 534.07, Some("rad/s")));
        assert!(!quote_states_number_in("85 Hz", 85.0, Some("rad/s")));
        assert!(quote_states_number_in("85 Hz", 85.0, Some("Hz")));
        assert!(!converted_matches(0.14583333333333334, 0.0));
        assert!(!quote_states_number("0", 0.14583333333333334));
        // B: unique original span
        let av03 = "The input signal is sampled at 48kHz. The useful frequency bandwidth of the original signal is between 0 and 3.5kHz.";
        assert_eq!(unique_source_span(av03, 3500.0, Some("Hz")).as_deref(), Some("3.5kHz"));
        assert_eq!(unique_source_span("crossover at 85 Hz and a 2 Hz ripple", 534.07, Some("rad/s")).as_deref(), Some("85 Hz"));
        // The "0" in "between 0 and 3.5kHz" must not be taken as 3.5kHz / (48kHz/2).
        assert_eq!(unique_source_span(av03, 0.14583333333333334, None), None);
    }

}
