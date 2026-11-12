import json, os, shutil, subprocess, sys, tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ORIG_HN = ['claude code', 'claude', 'anthropic', 'mcp server', 'model context protocol', 'codex cli', 'cursor',
           'coding agent', 'agentic coding', 'llm coding', 'ai agents', 'subagents', 'context window',
           'prompt caching', 'aider', 'opencode']
ORIG_SUBS = ['ClaudeCode', 'ClaudeAI', 'mcp', 'cursor', 'codex', 'LocalLLaMA', 'AI_Agents', 'vibecoding',
             'PromptEngineering', 'BestGitHubRepos']


def shipped_config():
    return json.load(open(os.path.join(REPO, "brief.config.json")))


def filled(cfg=None):
    cfg = cfg or shipped_config()
    cfg["repo"] = "someone/my-news"
    cfg["reader"].update(name="Test Friend", github_user="someone", git_name="Test Friend", git_email="t@example.com")
    cfg["schedule"].update(timezone="America/Los_Angeles", time="06:00")
    return cfg


def temp_root(cfg):
    """A temp repo root holding brief.config.json; returns its path."""
    d = tempfile.mkdtemp()
    json.dump(cfg, open(os.path.join(d, "brief.config.json"), "w"))
    return d


def run_config_cli(root, *args):
    env = {**os.environ, "AGENT_BRIEF_ROOT": root}
    return subprocess.run([sys.executable, os.path.join(REPO, "scripts", "config.py"), *args],
                          capture_output=True, text=True, env=env)
