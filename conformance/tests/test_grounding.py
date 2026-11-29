#!/usr/bin/env python3
"""F-5(c) second-implementation tests, including the AV_03 EngDesign prompt case."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from aeoi_grounding import check_grounding, quote_states_number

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
    # Vendored wording (spaces stripped by squash): 48kHz, 3.5kHz.
    prompt = ("The input signal is sampled at 48kHz. The useful frequency bandwidth of the "
              "original signal is between 0 and 3.5kHz.")
    fields = ["cutoff_hz", "sample_rate_hz"]
    args = {"cutoff_hz": 3500, "sample_rate_hz": 48000}
    quotes = {"cutoff_hz": "3.5kHz", "sample_rate_hz": "48kHz"}
    assert check_grounding(args, quotes, prompt, fields) is None
    # 3.5kHz is in the prompt, but 10 kHz is a different number.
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
    # A single quote that is not a substring and cannot be split into in-text pieces fails.
    err = check_grounding(args, {"cutoff_hz": "the 115–125 Hz band", "sample_rate_hz": "2000Hz"}, prompt, fields)
    assert err is not None

if __name__ == "__main__":
    test_si_prefixes()
    test_av03_prompt()
    test_av02_array_element_quotes()
    print("ok")
