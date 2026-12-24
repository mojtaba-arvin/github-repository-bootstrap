from __future__ import annotations
import json, subprocess, sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"scripts"))
import agent_branch_name_hook as hook  # noqa: E402
class AgentBranchNameHookTests(unittest.TestCase):
    def test_valid_github_create_branch(self):
        e={"tool_name":"mcp__GitHub__create_branch","tool_input":{"branch_name":"feat/issue-123","base_ref":"main"}}
        self.assertEqual(hook.inspect_event(e),(True,"feat/issue-123",None))
    def test_invalid_github_create_branch(self):
        e={"tool_name":"mcp__GitHub__create_branch","tool_input":{"branch_name":"feature/issue-123"}}
        create,name,error=hook.inspect_event(e);self.assertTrue(create);self.assertEqual(name,"feature/issue-123");self.assertIsNone(error);self.assertFalse(hook.valid_name(name))
    def test_create_ref_extracts_heads_ref(self):
        e={"toolName":"mcp__GitHub__create_ref","toolArgs":{"ref":"refs/heads/docs/issue-123"}}
        self.assertEqual(hook.inspect_event(e),(True,"docs/issue-123",None))
    def test_create_ref_tag_is_ignored(self):
        e={"tool_name":"mcp__GitHub__create_ref","tool_input":{"ref":"refs/tags/v1.0.0"}}
        self.assertEqual(hook.inspect_event(e),(False,None,None))
    def test_missing_branch_argument_fails_closed(self):
        e={"tool_name":"mcp__GitHub__create_branch","tool_input":{"base_ref":"main"}}
        create,name,error=hook.inspect_event(e);self.assertTrue(create);self.assertIsNone(name);self.assertIsNotNone(error)
    def test_unrelated_tool_is_ignored(self):
        e={"tool_name":"mcp__GitHub__create_issue","tool_input":{"title":"fix: something"}}
        self.assertEqual(hook.inspect_event(e),(False,None,None))
    def test_git_switch_create(self):
        e={"tool_name":"Bash","tool_input":{"command":"git switch -c feat/issue-123"}}
        self.assertEqual(hook.inspect_event(e),(True,"feat/issue-123",None))
    def test_git_checkout_invalid_name(self):
        e={"tool_name":"Bash","tool_input":{"command":"git checkout -b feature/issue-123"}}
        create,name,error=hook.inspect_event(e);self.assertTrue(create);self.assertEqual(name,"feature/issue-123");self.assertIsNone(error)
    def test_git_push_explicit_invalid_ref(self):
        e={"tool_name":"bash","tool_input":{"command":"git push -u origin feature/issue-123"}}
        create,name,error=hook.inspect_event(e);self.assertTrue(create);self.assertEqual(name,"feature/issue-123");self.assertIsNone(error)
    def test_git_push_all_is_blocked_as_ambiguous(self):
        e={"tool_name":"Bash","tool_input":{"command":"git push --all origin"}}
        create,name,error=hook.inspect_event(e);self.assertTrue(create);self.assertIsNone(name);self.assertIn("multi-branch",error)
    def test_git_switch_create_equals_is_detected(self):
        e={"tool_name":"Bash","tool_input":{"command":"git switch --create=feature/issue-123"}}
        self.assertEqual(hook.inspect_event(e),(True,"feature/issue-123",None))
    def test_host_denial_shapes(self):
        self.assertEqual(hook._deny("codex","invalid")["hookSpecificOutput"]["permissionDecision"],"deny")
        self.assertEqual(hook._deny("copilot","invalid")["permissionDecision"],"deny")
    def test_cli_returns_actionable_pre_tool_denial(self):
        e={"tool_name":"mcp__GitHub__create_branch","tool_input":{"branch_name":"feature/issue-123"}}
        p=subprocess.run([sys.executable,str(ROOT/"scripts/agent_branch_name_hook.py"),"--host","codex"],input=json.dumps(e),capture_output=True,text=True,check=False)
        self.assertEqual(p.returncode,0);out=json.loads(p.stdout)
        self.assertEqual(out["hookSpecificOutput"]["permissionDecision"],"deny")
        self.assertIn("<type>/issue-N",out["hookSpecificOutput"]["permissionDecisionReason"])
if __name__=="__main__":unittest.main()
