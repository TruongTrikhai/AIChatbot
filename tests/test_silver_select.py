from src.training import silver_select as sel


def row(uid, split="train", role="scenario", text=None, source=None, failed=()):
    return dict(
        sample_id=uid,
        split=split,
        role=role,
        kind="one",
        messages=[{}, {}, dict(content="answer\n" + (text or f"Reply {uid}"))],
        validation_scores={k: False for k in failed} | dict(chatml=True),
        source=source or uid,
    )


def pick(monkeypatch, rows, links=(), external=None, accepted=(), held=(), extra=()):
    monkeypatch.setattr(sel.s.sc, "source_keys", lambda r: {r["source"]})
    keep, reason = sel.reselect(
        rows, external or {}, list(links), set(accepted), set(held), {sel.key(x) for x in extra}
    )
    names = {rows[i]["sample_id"]: v for i, v in reason.items()}
    return {rows[i]["sample_id"] for i in keep}, names


def test_control_twin_no_longer_removes_a_draft(monkeypatch):
    rows = [row("c", role="lookup_control", text="Same"), row("a", text="Same")]
    assert pick(monkeypatch, rows, [(0, 1)])[0] == {"a"}


def test_train_yields_to_every_validation_row(monkeypatch):
    rows = [
        row("control", "val", "lookup_control"),
        row("rejected", "val", failed=["nli"]),
        row("near_control"),
        row("near_rejected"),
        row("same_source", source="rejected"),
        row("free"),
    ]
    keep, why = pick(monkeypatch, rows, [(0, 2), (1, 3)])
    assert keep == {"free"}
    assert why["near_control"] == why["near_rejected"] == "other_split_similarity"
    assert why["same_source"] == "other_split_source"


def test_failures_holds_and_protected_rows_stay_out(monkeypatch):
    rows = [row("base"), row("nli", failed=["nli"]), row("hold"), row("eval"), row("near")]
    keep, why = pick(monkeypatch, rows, [(0, 4)], {3: {"d17_cosine"}}, {"base"}, {"hold"})
    assert not keep
    assert why == dict(
        nli="failed_checks",
        hold="ai_hold",
        eval="protected_similarity",
        near="similar_to_accepted",
    )


def test_one_of_each_new_cluster_and_answer(monkeypatch):
    rows = [row("a"), row("b"), row("x", text="T"), row("y", text="T"), row("z", text="Old")]
    keep, why = pick(monkeypatch, rows, [(0, 1)], extra=["Old"])
    assert len(keep & {"a", "b"}) == len(keep & {"x", "y"}) == 1
    assert why["z"] == "accepted_answer"
