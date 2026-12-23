"""An agent in .claude/worktrees/<name> is judged by its worktree, not by the main checkout.

Claude Code gives hooks the worktree as `cwd` but keeps CLAUDE_PROJECT_DIR on the main checkout."""

import json
import os
import subprocess
import tempfile
from pathlib import Path
from unittest import TestCase

PLUGIN = Path(__file__).resolve().parents[1]
SPEC = '---\ntype: unit\ncontext:\n  - src/demo/models.py\n---\n'


class WorktreeHooksTest(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.main = Path(tmp.name).resolve() / 'repo'
        self.worktree = self.main / '.claude' / 'worktrees' / 'agent-1'
        self.data = Path(tmp.name) / 'data'

    def write(self, path, text=''):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def run_hook(self, name, cwd=None, **fields):
        payload = json.dumps({'session_id': 'abc-1', 'cwd': str(cwd or self.worktree), **fields})
        env = {
            **os.environ,
            'CLAUDE_PROJECT_DIR': str(self.main),
            'CLAUDE_PLUGIN_ROOT': str(PLUGIN),
            'CLAUDE_PLUGIN_DATA': str(self.data),
        }
        return subprocess.run(
            ['bash', PLUGIN / 'hooks' / name], input=payload, env=env, capture_output=True, text=True, check=True
        ).stdout

    def test_staleness_reads_the_specs_of_the_checkout_the_file_is_in(self):
        for root, other in ((self.worktree, self.main), (self.main, self.worktree)):
            with self.subTest(root=root):
                source = self.write(root / 'src/demo/models.py')
                spec = self.write(root / 'src/demo/specs/unit/demo.md', SPEC)
                output = self.run_hook('spec-staleness-check.sh', tool_input={'file_path': str(source)})
                self.assertIn('plan src/demo/specs/unit/demo.md', output)
                spec.unlink()
                self.write(other / 'src/demo/specs/unit/demo.md', SPEC)
                output = self.run_hook('spec-staleness-check.sh', tool_input={'file_path': str(source)})
                self.assertEqual(output, '')
                (other / 'src/demo/specs/unit/demo.md').unlink()

    def test_file_size_script_runs_in_the_checkout_the_file_is_in(self):
        for root in (self.worktree, self.main):
            with self.subTest(root=root):
                self.write(root / 'code_quality/check_file_size.py', 'import os, sys; sys.exit(os.getcwd())')
                source = self.write(root / 'src/demo/models.py')
                output = self.run_hook('file-size-check.sh', tool_input={'file_path': str(source)})
                self.assertIn(f'\n{root}\n', json.loads(output)['hookSpecificOutput']['additionalContext'])

    def test_commit_grant_follows_the_branch_of_the_worktree(self):
        git = ['git', '-c', 'user.name=t', '-c', 'user.email=t@example.com', '-c', 'commit.gpgsign=false']
        subprocess.run(['git', 'init', '-q', '-b', 'dev', self.main], check=True)
        subprocess.run([*git, 'commit', '-q', '--allow-empty', '-m', 'x'], cwd=self.main, check=True)
        subprocess.run(
            ['git', 'worktree', 'add', '-q', '-b', 'bug/#7-Test', self.worktree], cwd=self.main, check=True
        )
        self.run_hook('grant-git-write.sh', command_name='spec-workflow:strict-vibe')
        push = {'command': 'git push -u origin HEAD'}
        self.assertEqual(self.run_hook('block-git-write.sh', tool_input=push), '')
        self.assertIn('deny', self.run_hook('block-git-write.sh', cwd=self.main, tool_input=push))
