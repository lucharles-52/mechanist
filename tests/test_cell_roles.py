from mechanist import investigate as inv
from mechanist.records import Circuit, Hypothesis, Question, Role, RoleVerdict, Step, ToolResult, role_text


def _res(rid, tool, **args):
    return ToolResult(id=rid, tool=tool, args=args, ok=True, summary="")


def _chain_results():
    return [_res("R1", "state_composition", lineage="B cell"),
            _res("R2", "lineage_changes", lineage="B cell"),
            _res("R3", "state_markers", state="ITGAX+@B cell"),
            _res("R4", "program_score", lineage="B cell", genes=["HLA-DRA", "CD74", "CD86"])]


def test_role_kinds_are_normalised():
    assert Role(cell="B cell", role="Antigen presentation").role == "antigen_presentation"
    assert Role(cell="B cell", role="niche-support").role == "niche_support"
    assert Role(cell="B cell", role="something new").role == "other"
    assert RoleVerdict(cell="B cell", role="bystander").role == "bystander"
    assert role_text([Role(cell="B cell", state="ABC-like", role="antibody")]) == "B cell [ABC-like] = antibody"


def test_a_role_only_hypothesis_makes_function_a_key_question():
    h = Hypothesis(id="H1", title="B cells present antigen", disease="Sarc",
                   roles=[Role(cell="B cell", state="activated memory", role="antigen_presentation")])
    reqs = inv.requirements([h])
    fn = [r for r in reqs if r.kind == "function"]
    assert [(r.cell, r.priority) for r in fn] == [("B cell", 1)]
    assert any(r.kind == "presence" and r.cell == "B cell" for r in reqs)
    assert any(r.kind == "disease_link" and "B cell" in r.cells for r in reqs)


def test_function_chain_walks_states_changes_program_then_roles():
    res = _chain_results()
    st = inv.function_chain("B cell", res[:1])
    assert st["steps"] == {"states": True, "changes": False, "program": False}
    assert "lineage_changes" in st["next"]
    st = inv.function_chain("B cell", res[:2])
    assert not st["steps"]["program"] and "state_markers" in st["next"]
    assert inv.function_chain("B cell", res)["complete"]  # descriptive steps only, when no questions are given
    q = Question(id="Q01", kind="function", text="What are B cells doing?", cells=["B cell"], status="answered",
                 result_ids=["R3", "R4"])
    st = inv.function_chain("B cell", res, [q])
    assert not st["complete"] and "JUDGE competing roles" in st["next"]


def test_one_supported_role_is_not_an_answer_two_tested_are():
    res = _chain_results()
    q = Question(id="Q01", kind="function", text="What are B cells doing?", cells=["B cell"], status="answered",
                 result_ids=["R4"],
                 roles=[RoleVerdict(cell="B cell", role="antigen_presentation", verdict="supported", reason="HLA up")])
    assert not inv.function_chain("B cell", res, [q])["steps"]["roles_judged"]
    q.roles.append(RoleVerdict(cell="B cell", role="bystander", verdict="rejected", reason="state shifts"))
    st = inv.function_chain("B cell", res, [q])
    assert st["complete"] and {j["role"] for j in st["judged"]} == {"antigen_presentation", "bystander"}
    assert st["judged"][0]["tests"] == ["R4"]


def test_rejecting_every_role_does_not_settle_what_the_cells_do():
    res = _chain_results()
    q = Question(id="Q01", kind="function", text="Do B cells recruit macrophages?", cells=["B cell"],
                 status="answered", result_ids=["R4"],
                 roles=[RoleVerdict(cell="B cell", role="organizer", verdict="rejected"),
                        RoleVerdict(cell="B cell", role="cytokine_source", verdict="weakened")])
    st = inv.function_chain("B cell", res, [q])
    assert not st["complete"] and "at least one must be supported" in st["next"]


def test_role_verdicts_need_a_test_on_that_cell():
    res = [*_chain_results(), _res("R5", "program_score", lineage="Myeloid", genes=["CHIT1"])]
    q = Question(id="Q01", kind="function", text="What are B cells doing?", cells=["B cell"], status="answered",
                 result_ids=["R5"],
                 roles=[RoleVerdict(cell="B cell", role="antigen_presentation", verdict="supported"),
                        RoleVerdict(cell="B cell", role="bystander", verdict="rejected")])
    st = inv.function_chain("B cell", res, [q])
    assert not st["steps"]["roles_judged"] and len(st["unbacked"]) == 2
    # the test may sit elsewhere in the thread: a follow-up question that ran it counts
    follow = Question(id="Q02", kind="function", text="ABC program?", cells=["B cell"], parent_id="Q01",
                      result_ids=["R4"])
    assert inv.function_chain("B cell", res, [q, follow])["steps"]["roles_judged"]


def test_steps_on_another_lineage_do_not_count():
    res = [_res("R1", "state_composition", lineage="Myeloid"), _res("R2", "lineage_changes", lineage=["Myeloid"]),
           _res("R3", "state_markers", state="CHIT1+@Myeloid")]
    assert inv.function_chain("B cell", res)["steps"] == {"states": False, "changes": False, "program": False}
    assert inv.function_chain("Macrophage", res)["steps"]["changes"]  # same family as Myeloid


def test_coverage_holds_function_open_until_its_chain_is_complete():
    h = Hypothesis(id="H1", title="t", disease="Sarc",
                   steps=[Step(source_cell="Fibroblast", target_cell="B cell", mediator="CXCL13", genes=["CXCL13"])])
    reqs = inv.requirements([h])
    ligand_scoring = Question(id="Q03", kind="function", text="Score B-cell ligands on macrophages", cells=["B cell"],
                              status="answered", result_ids=["R9"])
    res = [_res("R9", "gene_profile", gene=["TNF", "MIF"], lineage="B cell")]

    def fn_row(qs, results, strict):
        return next(c for c in inv.coverage(reqs, qs, results, strict_function=strict)
                    if c["requirement"]["kind"] == "function" and c["requirement"]["cell"] == "B cell")

    assert fn_row([ligand_scoring], res, False)["resolved_by"] == ["Q03"]  # without the single-cell tools: as before
    row = fn_row([ligand_scoring], res, True)
    assert row["resolved_by"] == [] and row["function_chain"]["steps"]["states"] is False
    q = Question(id="Q04", kind="function", text="What are B cells doing?", cells=["B cell"], status="answered",
                 result_ids=["R1", "R2", "R3", "R4"],
                 roles=[RoleVerdict(cell="B cell", role="antigen_presentation", verdict="supported"),
                        RoleVerdict(cell="B cell", role="bystander", verdict="weakened")])
    row = fn_row([ligand_scoring, q], [*res, *_chain_results()], True)
    assert row["resolved_by"] == ["Q03", "Q04"] and row["function_chain"]["complete"]


def test_untested_function_names_the_next_step():
    reqs = inv.requirements([Hypothesis(id="H1", title="t", disease="Sarc",
                                        roles=[Role(cell="B cell", role="antibody")])])
    q = Question(id="Q01", kind="function", text="What are B cells doing?", cells=["B cell"], status="answered")
    gaps = inv.untested_function(reqs, [q], [_res("R1", "state_composition", lineage="B cell")])
    assert len(gaps) == 1 and "lineage_changes(lineage='B cell')" in gaps[0][1]
    assert inv.untested_function(reqs, [], []) == []  # never asked: that is a missing question, not a chain gap


def test_circuits_carry_roles():
    c = Circuit.model_validate({"title": "t", "edges": [], "roles": [
        {"cell": "B cell", "state": "CD11c+ T-bet+", "role": "Antigen presentation", "does": "primes CD4 T cells",
         "status": "likely", "ids": ["R4"]}]})
    assert c.roles[0].role == "antigen_presentation" and c.roles[0].status == "likely"


def test_circuits_rebuilt_from_voted_arms_keep_the_roles_attempts_agreed_on():
    built = {"title": "IFN spine", "edges": [{"source": "Fibroblast", "target": "B cell"}, {"source": "T cell", "target": "Myeloid"}]}
    attempts = [
        {"circuits": [{"title": "IFN spine", "roles": [{"cell": "B cell", "role": "bystander", "status": "likely", "does": "sits there"},
                                 {"cell": "B cells", "role": "antigen presentation", "status": "speculative", "does": "x"},
                                 {"cell": "Keratinocyte", "role": "effector", "status": "likely"}]}]},
        {"circuits": [{"title": "IFN spine", "roles": [{"cell": "B cell", "role": "Bystander", "status": "likely",
                                  "does": "co-infiltrate of the IFN field, no sender edge", "ids": ["R1"]},
                                 {"cell": "Myeloid", "role": "effector", "status": "observed"}]},
                      {"title": "B cells organize", "roles": [{"cell": "B cell", "role": "organizer", "status": "likely"}]}]},
        {"circuits": [{"title": "IFN spine", "roles": [{"cell": "B cell", "role": "bystander", "status": "speculative"},
                                 {"cell": "Macrophage", "role": "effector", "status": "observed"}]}]}]
    got = inv.voted_roles(built, attempts)
    assert [(r["role"], r["support"], r["status"]) for r in got] == [("bystander", "3 of 3", "likely"),
                                                                    ("effector", "2 of 3", "observed")]
    assert got[0]["does"] == "co-infiltrate of the IFN field, no sender edge" and got[0]["ids"] == ["R1"]
    # one attempt alone, a rival circuit of the same cells, and roles outside the circuit's cells do not carry
    assert all(r["role"] != "organizer" for r in got)
    assert all(r["role"] != "antigen_presentation" for r in got) and all(r["cell"] != "Keratinocyte" for r in got)
    assert {r["role"] for r in inv.voted_roles(built, attempts[:1])} == {"bystander", "antigen_presentation"}


def test_every_persona_is_told_it_is_a_scientist():
    from mechanist import agents
    from mechanist.records import Persona
    for name in ("GATE_SYSTEM", "CIRCUIT_SYSTEM", "DOSSIER_SYSTEM", "EXPERIMENT_SYSTEM", "NOVELTY_SYSTEM", "MERGE_SYSTEM",
                 "GENERATE_SYSTEM", "SYNTH_SYSTEM", "RULED_OUT_SYSTEM", "ANSWER_SYSTEM"):
        assert "what is new here?" in getattr(agents, name), name
    assert "what is new here?" in agents.METHOD  # the investigators' threads
    assert "As PI, ask of every stage: what is new here" in agents.GATE_SYSTEM
    calls = []

    class LLM:
        def complete(self, tag, system, user, temperature=None):
            calls.append(system)
            return '{"hypotheses": []}'
    agents.panel_propose(LLM(), Persona(title="Adaptive immunologist", expertise="lymphocytes", goal="g", role="r"),
                         "ctx", "Sarcoidosis", 2, 0.8)
    assert "what is new here?" in calls[0] and "Adaptive immunologist" in calls[0]
