#!/usr/bin/env python3
"""F-5(c) second-implementation tests, including the AV_03 and XG_02 EngDesign cases."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from aeoi_grounding import check_grounding, quote_states_number, unique_source_span

def test_si_prefixes():
    assert quote_states_number("3.5kHz", 3500.0)
    assert quote_states_number("3.5 kHz", 3500.0)
    assert quote_states_number("48kHz", 48000.0)
    assert quote_states_number("T=20ms", 0.02)
    assert quote_states_number("5 µs", 5e-6)
    assert quote_states_number("2.0 krad/s", 2000.0)
    assert quote_states_number("1 MHz", 1e6)
    assert quote_states_number("10 mHz", 0.01)
    assert not quote_states_number("3.5kHz", 3.5)
    assert not quote_states_number("3.5", 3500.0)

def test_av03_prompt():
    prompt = ("The input signal is sampled at 48kHz. The useful frequency bandwidth of the "
              "original signal is between 0 and 3.5kHz.")
    fields = ["cutoff_hz", "sample_rate_hz"]
    args = {"cutoff_hz": 3500, "sample_rate_hz": 48000}
    quotes = {"cutoff_hz": "3.5kHz", "sample_rate_hz": "48kHz"}
    assert check_grounding(args, quotes, prompt, fields) is None
    err = check_grounding({"cutoff_hz": 3500, "sample_rate_hz": 10000},
                          {"cutoff_hz": "3.5kHz", "sample_rate_hz": "48kHz"}, prompt, fields)
    assert err and err["field"] == "sample_rate_hz"

def test_av02_array_element_quotes():
    prompt = ("The sensor signal is being sampled at a rate of 2000Hz. "
              "Attenuation less than 3dB at 115Hz. Attenuation less than 3dB at 125Hz.")
    fields = ["cutoff_hz", "sample_rate_hz"]
    args = {"cutoff_hz": [115, 125], "sample_rate_hz": 2000}
    assert check_grounding(args, {"cutoff_hz": "115Hz, 125Hz", "sample_rate_hz": "2000Hz"}, prompt, fields) is None
    assert check_grounding(args, {"cutoff_hz": ["115Hz", "125Hz"], "sample_rate_hz": "2000Hz"}, prompt, fields) is None
    err = check_grounding(args, {"cutoff_hz": "the 115–125 Hz band", "sample_rate_hz": "2000Hz"}, prompt, fields)
    assert err is not None

def test_hz_rad_s_conversion():
    assert quote_states_number("85 Hz", 534.07, "rad/s")
    assert quote_states_number("3.5kHz", 21991.0, "rad/s")
    assert quote_states_number("534.07 rad/s", 85.0, "Hz")
    assert not quote_states_number("85", 534.07, "rad/s")
    assert not quote_states_number("85 k", 534.07, "rad/s")
    assert not quote_states_number("85 Hz", 85.0, "rad/s")
    assert quote_states_number("85 Hz", 85.0, "Hz")

def test_quote_patch_av03_and_xg02():
    av03 = ("The input signal is sampled at 48kHz. The useful frequency bandwidth of the "
            "original signal is between 0 and 3.5kHz.")
    fields = ["cutoff_hz", "sample_rate_hz"]
    err = check_grounding({"cutoff_hz": 3500, "sample_rate_hz": 48000},
                          {"cutoff_hz": "3500", "sample_rate_hz": "48kHz"}, av03, fields)
    assert err and err["field"] == "cutoff_hz"
    assert err["remediation"][0]["id"] == "replace_quote_with_source_span"
    assert err["remediation"][0]["patch"][0]["value"] == "3.5kHz"
    assert err["remediation"][0]["requires_user_confirmation"] is False
    xg02 = "The gain crossover should be 85 Hz."
    err = check_grounding({"wc_rad_s": 534.07}, {"wc_rad_s": "534.07"}, xg02, ["wc_rad_s"])
    assert err and err["field"] == "wc_rad_s"
    assert err["remediation"][0]["patch"][0]["path"] == "/_user_quote/wc_rad_s"
    assert err["remediation"][0]["patch"][0]["value"] == "85 Hz"
    assert check_grounding({"wc_rad_s": 534.07}, {"wc_rad_s": "85 Hz"}, xg02, ["wc_rad_s"]) is None
    assert unique_source_span(av03, 3500.0, "Hz") == "3.5kHz"
    # "between 0 and 3.5kHz" must not supply a unique span for Nyquist-normalized 3.5/24.
    assert unique_source_span(av03, 0.14583333333333334, None) is None
    err = check_grounding(
        {"cutoff_normalized": 0.14583333333333334},
        {"cutoff_normalized": "0.14583333333333334"},
        av03,
        ["cutoff_normalized"],
    )
    assert err and err["field"] == "cutoff_normalized"
    assert not any(
        (r.get("id") == "replace_quote_with_source_span" and r.get("patch", [{}])[0].get("value") == "0")
        for r in err.get("remediation") or []
    )
    assert not quote_states_number("0", 0.14583333333333334)

if __name__ == "__main__":
    test_si_prefixes()
    test_av03_prompt()
    test_av02_array_element_quotes()
    test_hz_rad_s_conversion()
    test_quote_patch_av03_and_xg02()
    print("ok")
