"""The /spec-verify planner: only rows whose spec item or cited code changed are judged again."""

import importlib.util
import io
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from textwrap import dedent
from unittest import TestCase

SCRIPT = Path(__file__).resolve().parents[1] / 'scripts' / 'spec-verify.py'
SPEC = 'apps/demo/specs/unit/demo.md'
MODELS = dedent(
    """\
    class Video:
        url = 'link'

        def name(self):
            return self.url


    class DownloadProxy:
        address = 'proxy'

        def public_address(self):
            return self.address
    """
)
SPEC_TEXT = dedent(
    """\
    ---
    type: unit
    name: Demo
    context:
      - apps/demo/models.py
    ---

    ## Purpose

    Not verified.

    ## Behaviors

    ### A video has a link

    - **Then** it is stored

    ### A proxy hides its address

    - **Then** only the host is shown

    ## Edge Cases

    - An empty link is refused.
    - A proxy without a port is refused.

    ## Out of Scope

    - Not verified either.
    """
)


class SpecVerifyPlanTests(TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        if str(SCRIPT.parent) not in sys.path:
            sys.path.insert(0, str(SCRIPT.parent))
        specification = importlib.util.spec_from_file_location('spec_verify', SCRIPT)
        self.script = importlib.util.module_from_spec(specification)
        specification.loader.exec_module(self.script)
        self.citations = importlib.import_module('spec_verify_citations')
        for module in (self.script, self.citations):
            module.ROOT = self.root
            module.FACTS_FILE = self.root / 'facts.md'
        self.script.REPORTS_FOLDER = self.root / '.claude' / 'spec-verify-reports'
        self.citations.UV_LOCK_FILE = self.root / 'uv.lock'
        self.citations.NPM_LOCK_FILE = self.root / 'package-lock.json'
        self.write(path='apps/demo/models.py', text=MODELS)
        self.write(path=SPEC, text=SPEC_TEXT)
        self.write(
            path='facts.md',
            text='| # | Fact | Library@version | Settled by | Date |\n'
            '| F1 | Links are strings | linklib@1.0 | source | 2026-12-01 |\n',
        )
        self.write(path='uv.lock', text='[[package]]\nname = "linklib"\nversion = "1.0"\n')
        self.verify_everything()

    def write(self, *, path, text):
        (self.root / path).parent.mkdir(parents=True, exist_ok=True)
        (self.root / path).write_text(text)
        for cached in (
            self.citations.file_symbols,
            self.citations.fact_hashes,
            self.citations.locked_versions,
            self.citations.tracked_paths_by_name,
        ):
            cached.cache_clear()

    def plan(self):
        return self.script.build_plan(spec=SPEC)

    def items(self):
        return {item['text'].splitlines()[0]: item['id'] for item in self.script.spec_items(spec=SPEC)}

    def verify_everything(self):
        items = self.items()
        self.write(
            path='.claude/spec-verify-reports/demo/unit/demo.partial.md',
            text=(
                f'| 1 | {items["### A video has a link"]} | Video link | PASS | '
                'apps/demo/models.py:2; F1 |\n'
                f'| 2 | {items["### A proxy hides its address"]} | Proxy host | PASS | '
                'apps/demo/models.py:11-12 |\n'
                f'| 3 | {items["- An empty link is refused."]} | Empty link | PASS | '
                'apps/demo/models.py:4-5 |\n'
                f'| 4 | {items["- A proxy without a port is refused."]} | No port | PASS | '
                'apps/demo/models.py:9 |\n'
            ),
        )
        self.assertEqual(self.script.merge(spec=SPEC), 0)

    def stale_numbers(self):
        return sorted(row['number'] for row, _ in self.plan()['stale'])

    def test_only_spec_items_are_rows_and_a_verified_spec_needs_nothing(self):
        self.assertEqual(len(self.script.spec_items(spec=SPEC)), 4)
        plan = self.plan()
        self.assertEqual((plan['new_items'], plan['stale'], plan['dropped']), ([], [], []))
        self.assertEqual(len(plan['carried']), 4)

    def test_a_new_field_on_one_class_leaves_the_other_class_alone(self):
        self.write(
            path='apps/demo/models.py',
            text=MODELS.replace("url = 'link'", "url = 'link'\n    quality = 1080"),
        )

        self.assertEqual(self.stale_numbers(), ['1'])

    def test_a_changed_method_re_judges_only_rows_citing_it(self):
        self.write(path='apps/demo/models.py', text=MODELS.replace('return self.url', 'return ""'))

        self.assertEqual(self.stale_numbers(), ['3'])

    def test_comments_and_formatting_change_nothing(self):
        self.write(
            path='apps/demo/models.py',
            text='# A note\n\n' + MODELS.replace('return self.url', 'return (self.url)  # why'),
        )

        self.assertEqual(self.stale_numbers(), [])

    def test_reflowing_a_spec_item_changes_nothing(self):
        self.write(
            path=SPEC,
            text=SPEC_TEXT.replace('- An empty link is refused.', '- An empty link\n  is refused.'),
        )

        plan = self.plan()
        self.assertEqual((plan['new_items'], plan['dropped']), ([], []))

    def test_rewording_a_spec_item_judges_only_that_item_and_drops_its_rows(self):
        self.write(
            path=SPEC, text=SPEC_TEXT.replace('An empty link is refused.', 'A blank link is refused.')
        )

        plan = self.plan()
        self.assertEqual([item['text'] for item in plan['new_items']], ['- A blank link is refused.'])
        self.assertEqual([row['number'] for row in plan['dropped']], ['3'])
        self.assertEqual(len(plan['carried']), 3)

    def test_a_library_version_bump_re_judges_rows_citing_its_facts(self):
        self.write(path='uv.lock', text='[[package]]\nname = "linklib"\nversion = "2.0"\n')

        self.assertEqual(self.stale_numbers(), ['1'])

    def test_a_fact_of_several_libraries_is_current_until_one_of_them_is_bumped(self):
        fact = '| F1 | Links are strings | linklib@1.0, @scope/urls@3.1 | source | 2026-12-01 |\n'
        self.write(path='package-lock.json', text='{"packages": {"node_modules/@scope/urls": {"version": "3.1"}}}')
        self.write(path='facts.md', text=fact)
        for report in (self.root / '.claude/spec-verify-reports/demo/unit').glob('demo.*'):
            report.unlink()
        self.verify_everything()

        self.assertEqual(self.stale_numbers(), [])
        self.write(path='package-lock.json', text='{"packages": {"node_modules/@scope/urls": {"version": "3.2"}}}')
        self.assertEqual(self.stale_numbers(), ['1'])

    def test_the_plan_prints_a_stale_item_once_with_the_facts_its_rows_cite(self):
        self.write(
            path='apps/demo/models.py',
            text=MODELS.replace("url = 'link'", "url = 'link'\n    quality = 1080"),
        )
        output = io.StringIO()
        with redirect_stdout(output):
            self.script.print_plan(spec=SPEC)

        self.assertEqual(output.getvalue().count('### A video has a link'), 1)
        self.assertIn('| F1 | Links are strings |', output.getvalue())

    def test_a_merge_missing_a_stale_row_is_refused(self):
        self.write(path='apps/demo/models.py', text=MODELS.replace('return self.url', 'return ""'))
        self.write(path='.claude/spec-verify-reports/demo/unit/demo.partial.md', text='')

        self.assertEqual(self.script.merge(spec=SPEC), 1)

    def test_a_merge_keeps_carried_rows_and_replaces_re_judged_ones(self):
        self.write(path='apps/demo/models.py', text=MODELS.replace('return self.url', 'return ""'))
        item = self.items()['- An empty link is refused.']
        self.write(
            path='.claude/spec-verify-reports/demo/unit/demo.partial.md',
            text=f'| 3 | {item} | Empty link | FAIL | apps/demo/models.py:4-5 |\n\n### Failures\n- 3\n',
        )

        self.assertEqual(self.script.merge(spec=SPEC), 0)

        report = (self.root / '.claude/spec-verify-reports/demo/unit/demo.md').read_text()
        self.assertIn('PASS: 3/4 | FAIL: 1/4 | UNCLEAR: 0/4 | ACCEPTED: 0/4', report)
        self.assertIn('### Failures', report)
        self.assertEqual(self.stale_numbers(), ['3'])

    def test_a_fail_whose_cited_code_is_unchanged_is_not_planned_unless_anyway(self):
        self.write(path='apps/demo/models.py', text=MODELS.replace('return self.url', 'return ""'))
        item = self.items()['- An empty link is refused.']
        self.write(
            path='.claude/spec-verify-reports/demo/unit/demo.partial.md',
            text=f'| 3 | {item} | Empty link | FAIL | apps/demo/models.py:4-5 |\n',
        )
        self.script.merge(spec=SPEC)
        output = io.StringIO()
        with redirect_stdout(output):
            refused = self.script.print_plan(spec=SPEC)
            planned = self.script.print_plan(spec=SPEC, anyway=True)

        self.assertEqual((refused, planned), (1, 0))
        self.assertIn('FAIL 3', output.getvalue())
        self.assertIn('ROW 3', output.getvalue())

    def test_a_fail_whose_cited_code_changed_is_planned(self):
        self.write(path='apps/demo/models.py', text=MODELS.replace('return self.url', 'return ""'))
        item = self.items()['- An empty link is refused.']
        self.write(
            path='.claude/spec-verify-reports/demo/unit/demo.partial.md',
            text=f'| 3 | {item} | Empty link | FAIL | apps/demo/models.py:4-5 |\n',
        )
        self.script.merge(spec=SPEC)
        self.write(path='apps/demo/models.py', text=MODELS.replace('return self.url', 'return 1'))

        with redirect_stdout(io.StringIO()):
            self.assertEqual(self.script.print_plan(spec=SPEC), 0)

    def test_two_specs_of_one_name_in_different_types_keep_their_own_reports(self):
        contract_spec = 'apps/demo/specs/contract/demo.md'
        self.write(path=contract_spec, text=SPEC_TEXT)

        self.assertEqual(len(self.script.build_plan(spec=contract_spec)['new_items']), 4)
        self.assertEqual(len(self.plan()['carried']), 4)

    def test_a_report_at_the_old_flat_path_moves_only_to_the_spec_it_names(self):
        reports = self.root / '.claude/spec-verify-reports/demo'
        for suffix in ('.md', '.json'):
            (reports / f'unit/demo{suffix}').rename(reports / f'demo{suffix}')
        self.write(path='apps/demo/specs/contract/demo.md', text=SPEC_TEXT)

        self.script.report_path_of(spec='apps/demo/specs/contract/demo.md')
        self.assertTrue((reports / 'demo.md').is_file())

        self.assertEqual(len(self.plan()['carried']), 4)
        self.assertFalse((reports / 'demo.md').exists())

    def test_a_root_specs_folder_reports_by_its_path_and_hashes_css_by_rule(self):
        spec = 'specs/component/demo/buttons.md'
        css = '.primary {\n  color: red;\n}\n\n.ghost {\n  color: gray;\n}\n'
        self.write(path='src/buttons.css', text=css)
        self.write(
            path=spec,
            text='---\nname: Buttons\ncontext:\n  - src/buttons.css\n---\n\n## Behaviors\n\n'
            '- The primary button is red.\n- The ghost button is gray.\n',
        )
        primary, ghost = (item['id'] for item in self.script.spec_items(spec=spec))
        self.write(
            path='.claude/spec-verify-reports/component/demo/buttons.partial.md',
            text=f'| 1 | {primary} | Red | PASS | src/buttons.css:1-3 |\n'
            f'| 2 | {ghost} | Gray | PASS | src/buttons.css:5-7 |\n',
        )
        with redirect_stdout(io.StringIO()):
            self.assertEqual(self.script.merge(spec=spec), 0)
        self.assertTrue((self.root / '.claude/spec-verify-reports/component/demo/buttons.md').is_file())

        self.write(path='src/buttons.css', text=css.replace('gray', 'silver').replace('  color', 'color'))

        self.assertEqual(
            sorted(row['number'] for row, _ in self.script.build_plan(spec=spec)['stale']), ['2']
        )

    def changed_keys(self, *, symbols):
        return sorted(
            key
            for key, stored in symbols.items()
            if self.citations.current_symbol_hash(key=key) != stored
        )

    def test_a_path_with_a_route_group_or_param_is_cited_whole(self):
        reason = (
            '`src/app/(tabs)/index.tsx:12`, `src/app/[screen].tsx:9-20`, `[...slug].tsx`; '
            'see [api.ts](src/lib/api.ts:5)'
        )
        cited = [
            (match.group('path'), match.group('start'))
            for match in self.citations.CITATION.finditer(reason)
            if match.group('path')
        ]

        self.assertEqual(
            cited,
            [
                ('src/app/(tabs)/index.tsx', '12'),
                ('src/app/[screen].tsx', '9'),
                ('[...slug].tsx', None),
                ('api.ts', None),
                ('src/lib/api.ts', '5'),
            ],
        )

    def test_a_makefile_and_a_file_not_there_yet_carry_until_they_change(self):
        self.write(path='Makefile', text='worker:\n\tcelery worker -Q celery\n')
        symbols = self.citations.cited_symbols(
            reason='`Makefile:1-2`; `apps/demo/` has no `admin.py`'
        )

        self.assertEqual([key for key in symbols if key.startswith('unresolved')], [])
        self.assertEqual(self.changed_keys(symbols=symbols), [])

        self.write(path='Makefile', text='worker:\n\tcelery worker -Q celery,merges\n')
        self.write(path='apps/demo/admin.py', text='registered = True\n')

        self.assertEqual(
            self.changed_keys(symbols=symbols),
            ['Makefile::<file>', 'apps/demo/admin.py::<entries>', 'apps/demo::<entries>'],
        )
