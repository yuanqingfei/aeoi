//! aeoi-bridge — the runtime-free half of the LLM binding (spec §8.4), shared by the native test
//! bench (`aeoi-web`: axum + reqwest) and the browser build (`aeoi-wasm`: wasm-bindgen, fetch in JS).
//!
//! Everything here is synchronous and I/O-free: function-declaration generation and the Gemini
//! OpenAPI-subset converter (`schema_conv`), the in-process tool bridge with the F-5 grounding check
//! (`tools`), the provider wire formats and the offline demo script (`llm`), answer-number
//! parsing (`answer`), and per-question tool selection (`select`).
pub mod answer;
pub mod llm;
pub mod schema_conv;
pub mod select;
pub mod tools;

/// Chinese system prompt explaining AEOI conventions to the model.
pub const SYSTEM_PROMPT: &str = include_str!("system_prompt.zh.md");
/// English translation of [`SYSTEM_PROMPT`]; same rules, UI language English.
pub const SYSTEM_PROMPT_EN: &str = include_str!("system_prompt.en.md");

/// UI language for the test bench: `"en"` selects the English prompt, anything else Chinese.
pub fn system_prompt_for(lang: &str) -> &'static str {
    if lang.eq_ignore_ascii_case("en") {
        SYSTEM_PROMPT_EN
    } else {
        SYSTEM_PROMPT
    }
}

/// Normalise a UI language tag to `"en"` or `"zh"`.
pub fn ui_lang(lang: Option<&str>) -> &'static str {
    match lang {
        Some(s) if s.eq_ignore_ascii_case("en") || s.to_ascii_lowercase().starts_with("en-") => "en",
        _ => "zh",
    }
}
