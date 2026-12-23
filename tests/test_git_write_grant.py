"""Commits and pushes stay blocked unless the user typed strict-vibe, and then only on an issue branch."""

import json
import os
import subprocess
import tempfile
from pathlib import Path
from unittest import TestCase

HOOKS = Path(__file__).resolve().parents[1] / 'hooks'
COMMIT = 'git commit -F /tmp/message.txt'
PUSH = 'git push -u origin HEAD'


class GitWriteGrantTest(TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name) / 'repo'
        self.data = Path(tmp.name) / 'data'
        subprocess.run(['git', 'init', '-q', '-b', 'feature/#1-Demo', self.repo], check=True)

    def run_hook(self, name, **fields):
        payload = json.dumps({'session_id': 'abc-1', 'cwd': str(self.repo), **fields})
        env = {**os.environ, 'CLAUDE_PLUGIN_DATA': str(self.data)}
        return subprocess.run(
            ['bash', HOOKS / name], input=payload, env=env, capture_output=True, text=True, check=True
        ).stdout

    def grant(self, command='spec-workflow:strict-vibe'):
        self.run_hook('grant-git-write.sh', command_name=command)

    def denied(self, command, **fields):
        return 'deny' in self.run_hook('block-git-write.sh', tool_input={'command': command}, **fields)

    def test_blocked_without_grant(self):
        self.grant('spec-workflow:vibe-check')
        self.assertTrue(self.denied(COMMIT))
        self.assertTrue(self.denied(PUSH))

    def test_granted_session_commits_and_pushes_its_issue_branch(self):
        self.grant()
        for command in (COMMIT, 'git commit --allow-empty -F /tmp/m.txt', PUSH, 'git push origin HEAD'):
            self.assertFalse(self.denied(command), command)

    def test_grant_does_not_reach_another_session(self):
        self.grant()
        self.assertTrue(self.denied(PUSH, session_id='other'))

    def test_grant_does_not_cover_other_forms(self):
        self.grant()
        for command in (
            'git push --force origin HEAD',
            'git push origin HEAD:dev',
            'git push origin dev',
            f'git switch dev && {PUSH}',
            f'{PUSH}\ngit push --force origin HEAD',
            'git commit --no-verify -F /tmp/m.txt',
        ):
            self.assertTrue(self.denied(command), command)

    def test_grant_does_not_cover_the_integration_branch(self):
        self.grant()
        subprocess.run(['git', '-C', self.repo, 'symbolic-ref', 'HEAD', 'refs/heads/dev'], check=True)
        self.assertTrue(self.denied(COMMIT))
        self.assertTrue(self.denied(PUSH))
