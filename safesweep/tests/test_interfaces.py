import asyncio

import pytest

from safesweep.agent import RecoveryAgent


def test_mcp_tools_plan_but_cannot_move(workspace, monkeypatch):
    mcp = pytest.importorskip("mcp")
    from safesweep.mcp_server import build_server
    root, _ = workspace
    monkeypatch.setenv("SAFESWEEP_WORKSPACE", str(root))

    async def talk():
        async with mcp.Client(build_server()) as client:
            names = {t.name for t in (await client.list_tools()).tools}
            plan = await client.call_tool("propose_plan", {"profile": "cautious"})
            return names, plan

    names, plan = asyncio.run(talk())
    assert names == {"scan_workspace", "propose_plan", "explain_item", "list_quarantine"}
    assert plan.structured_content["needs_human_approval"] is True
    assert RecoveryAgent(root).quarantined() == []


def test_dashboard_workflow(workspace):
    testing = pytest.importorskip("streamlit.testing.v1")
    root, _ = workspace
    app = testing.AppTest.from_file("../app.py", default_timeout=60).run()
    app.text_input(key="folder").set_value(str(root)).run()

    def press(text):
        next(b for b in app.button if text in b.label).click().run()
        assert not app.exception

    press("Scan and plan")
    press("Approve and quarantine")
    assert RecoveryAgent(root).quarantined()
    press("Restore")
    assert any("restored" in s.value for s in app.success)
