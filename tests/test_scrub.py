from vault_memory.scrub import REDACTED, Scrubber, is_compaction, scrub


def test_removes_injected_memory_and_route_blocks():
    text = ("Fix the build.\n<memory-context>\nuser likes tea\n</memory-context>\n"
            "<omh-context>route=x</omh-context>\n<system-reminder>be nice</system-reminder>please")
    out = scrub(text)
    assert "tea" not in out and "route" not in out and "be nice" not in out
    assert out.startswith("Fix the build.") and out.endswith("please")


def test_removes_conduit_and_system_notes():
    text = ("[Conduit: the phone shares calendar data]\nConduit notifications: use progress.\n\n"
            "Real question here [System note: recalled context]")
    out = scrub(text)
    assert out == "Real question here"


def test_removes_out_of_band_markers_but_keeps_message():
    out = scrub("[OUT-OF-BAND USER MESSAGE — direct]\nstop the deploy\n[/OUT-OF-BAND USER MESSAGE]")
    assert out == "stop the deploy"


def test_removes_kanban_recent_work_section_only():
    text = "# Task\nbody\n## Recent work by @default\n- t_1 did a thing\n## Acceptance\nkeep me"
    out = scrub(text)
    assert "did a thing" not in out and "## Acceptance\nkeep me" in out


def test_strips_base64_payloads():
    blob = "A" * 300
    out = scrub(f"see image data:image/png;base64,{blob}== and raw {blob} end")
    assert "AAAA" not in out and out.startswith("see image") and out.endswith("end")


def test_short_base64_like_tokens_survive():
    sha = "1a2b3c4d5e6f7a8b9c0d1e2f3a4b5c6d7e8f9a0b"
    assert scrub(f"merged as {sha}") == f"merged as {sha}"


def test_redacts_credentials():
    out = scrub("token ghp_" + "x" * 36 + " and sk-ant-" + "y" * 30 + " key AKIA" + "A" * 16)
    assert out.count(REDACTED) == 3 and "ghp_" not in out


def test_redacts_private_key_block():
    out = scrub("-----BEGIN RSA PRIVATE KEY-----\nMIIabc\n-----END RSA PRIVATE KEY-----")
    assert out == REDACTED


def test_compaction_detection():
    assert is_compaction("[CONTEXT COMPACTION] earlier turns ...")
    assert is_compaction("  Summary of earlier conversation: ...")
    assert not is_compaction("We discussed compaction yesterday")


def test_extra_patterns_and_nul_bytes():
    s = Scrubber(extra_patterns=[r"ACME-\d+"])
    assert s("ticket ACME-42\x00 done") == "ticket  done"


def test_collapses_blank_lines_and_handles_empty():
    assert scrub("a\n\n\n\n\nb") == "a\n\nb"
    assert scrub("") == "" and scrub(None) == ""
