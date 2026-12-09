"""Plans and merges /spec-verify runs: only rows whose spec item or cited code changed are judged.

  plan <spec>   prints the spec items and report rows to judge; prints nothing when all carry;
                refuses while a FAIL's cited code is unchanged, unless --anyway
  merge <spec>  merges <report>.partial.md, the rows the agent judged, with the rows that carry

A row carries while its spec item's text (whitespace aside), every function, class or module-level
statement its Reason cites (compared by `ast.unparse`, so comments and formatting do not count) and
every fact it cites are unchanged. The hashes live in <report>.json next to the report; how a
citation is hashed lives in spec_verify_citations.py.
"""

import json
import re
import sys
from pathlib import Path

from spec_verify_citations import (
    CITED_FACT,
    FACTS_FILE,
    ROOT,
    cited_symbols,
    current_symbol_hash,
    short_hash,
)

REPORTS_FOLDER = ROOT / '.claude' / 'spec-verify-reports'
UNVERIFIED_SECTIONS = {'purpose', 'out of scope'}
CARRIED_VERDICTS = {'PASS', 'ACCEPTED'}
VERDICTS = ('PASS', 'FAIL', 'UNCLEAR', 'ACCEPTED')
# Items that a new file anywhere in `context` can break without touching the code they cite.
EXCLUSIVE_WORDING = re.compile(r'\b(only|never|no other|unauthori[sz]ed)\b', re.IGNORECASE)


def say(*, text: str) -> None:
    sys.stdout.write(f'{text}\n')


def report_path_of(*, spec: str) -> Path:
    """The spec's path under `specs/`, in `<app>/` for `apps|src/<app>/specs/...`: names never clash."""
    top, package, *_ = spec.split('/')
    parts = Path(spec).parts
    app_folder = REPORTS_FOLDER / ('' if top == 'specs' else package)
    report_path = app_folder / Path(*parts[parts.index('specs') + 1 :])
    # ponytail: moves a report from the old flat path; drop once no repo keeps one there.
    legacy_path = app_folder / Path(spec).name
    if (
        not report_path.is_file()
        and legacy_path.is_file()
        and f'File: `{spec}`' in legacy_path.read_text()
    ):
        report_path.parent.mkdir(parents=True, exist_ok=True)
        for suffix in ('.md', '.json'):
            if legacy_path.with_suffix(suffix).is_file():
                legacy_path.with_suffix(suffix).rename(report_path.with_suffix(suffix))
    return report_path


# --- the spec ---------------------------------------------------------------------------------


def split_frontmatter(*, spec: str) -> tuple[str, str]:
    text = (ROOT / spec).read_text()
    if text.startswith('---\n'):
        frontmatter, _, body = text[4:].partition('\n---\n')
        return frontmatter, body
    return '', text


def spec_context(*, spec: str) -> list[str]:
    frontmatter, _ = split_frontmatter(spec=spec)
    context_block = re.search(r'^context:\n((?:\s+- .*\n?)*)', frontmatter, re.MULTILINE)
    return re.findall(r'- (\S+)', context_block.group(1)) if context_block else []


def spec_name(*, spec: str) -> str:
    frontmatter, _ = split_frontmatter(spec=spec)
    name_line = re.search(r'^name:\s*(.+)$', frontmatter, re.MULTILINE)
    return name_line.group(1).strip() if name_line else Path(spec).stem


def spec_items(*, spec: str) -> list[dict[str, str | bool]]:
    """Each `###` block, and each top-level bullet or paragraph of a list section, in order."""
    _, body = split_frontmatter(spec=spec)
    items: list[dict[str, str | bool]] = []
    section = ''
    item_lines: list[str] = []
    in_block = False

    def close_item() -> None:
        text = '\n'.join(item_lines).strip()
        if text and section.lower() not in UNVERIFIED_SECTIONS:
            # Whitespace aside: reflowing an item keeps its id, rewording gives it a new one.
            text_hash = short_hash(text=' '.join(text.split()))[:6]
            items.append(
                {
                    'id': f'{section[:1].upper() or "X"}-{text_hash}',
                    'section': section,
                    'text': text,
                    'exclusive': section.lower() == 'invariants'
                    or bool(EXCLUSIVE_WORDING.search(text)),
                }
            )
        item_lines.clear()

    for line in body.splitlines():
        if line.startswith('## '):
            close_item()
            section, in_block = line[3:].strip(), False
        elif line.startswith('### '):
            close_item()
            item_lines.append(line)
            in_block = True
        elif in_block:
            item_lines.append(line)
        elif line.startswith('- ') or (line.strip() and not line[0].isspace() and not item_lines):
            close_item()
            item_lines.append(line)
        elif line.strip():
            item_lines.append(line)
    close_item()
    return items


# --- reports ----------------------------------------------------------------------------------


def parse_rows(*, text: str) -> list[dict[str, str]]:
    rows = []
    for line in text.splitlines():
        cells = [cell.strip() for cell in line.strip().strip('|').split('|')]
        if len(cells) >= 5 and cells[0].isdigit() and cells[3] in VERDICTS:
            rows.append(
                {
                    'number': cells[0],
                    'item': cells[1],
                    'behavior': cells[2],
                    'verdict': cells[3],
                    'reason': '|'.join(cells[4:]).strip(),
                }
            )
    return rows


def read_previous(*, spec: str) -> tuple[list[dict[str, str]], dict]:
    report_path = report_path_of(spec=spec)
    manifest_path = report_path.with_suffix('.json')
    if not report_path.is_file() or not manifest_path.is_file():
        return [], {}
    # No reset on a Python upgrade: a changed `ast.unparse` only re-judges the rows it touches.
    return parse_rows(text=report_path.read_text()), json.loads(manifest_path.read_text())


def build_plan(*, spec: str) -> dict:
    items = spec_items(spec=spec)
    item_ids = {item['id'] for item in items}
    previous_rows, manifest = read_previous(spec=spec)
    exclusive_ids = {item['id'] for item in items if item['exclusive']}
    gained_context = set(spec_context(spec=spec)) - set(manifest.get('context', []))
    carried, stale, dropped, unfixed = [], [], [], []
    for row in previous_rows:
        stored = manifest['rows'].get(row['number'], {})
        changed = [
            key
            for key, stored_hash in stored.get('symbols', {}).items()
            if current_symbol_hash(key=key) != stored_hash
        ]
        if row['item'] not in item_ids:
            dropped.append(row)
        elif row['verdict'] == 'FAIL' and stored.get('symbols') and not changed:
            stale.append((row, 'was FAIL and the code it cites is unchanged'))
            unfixed.append(row)
        elif row['verdict'] not in CARRIED_VERDICTS:
            stale.append((row, f'was {row["verdict"]}'))
        elif not stored.get('symbols'):
            stale.append((row, 'its Reason cites no code or fact this script can resolve'))
        elif changed:
            stale.append((row, 'changed: ' + ', '.join(changed)))
        elif gained_context and row['item'] in exclusive_ids:
            stale.append((row, 'context gained ' + ', '.join(sorted(gained_context))))
        else:
            carried.append(row)
    judged_item_ids = {row['item'] for row in previous_rows if row['item'] in item_ids}
    next_number = max([int(row['number']) for row in previous_rows] + [0]) + 1
    return {
        'items': items,
        'new_items': [item for item in items if item['id'] not in judged_item_ids],
        'carried': carried,
        'stale': stale,
        'dropped': dropped,
        'unfixed': unfixed,
        'next_number': next_number,
        'manifest': manifest,
    }


def print_plan(*, spec: str, anyway: bool = False) -> int:
    plan = build_plan(spec=spec)
    if plan['unfixed'] and not anyway:
        # A FAIL whose code did not change would only be found again: fix the class, then verify once.
        say(
            text=f'{spec}: not planned — open FAIL rows whose cited code is unchanged:\n'
            + '\n'.join(
                f'FAIL {row["number"]} [{row["item"]}] {row["behavior"]}: {row["reason"]}'
                for row in plan['unfixed']
            )
            + '\nFix each, and every path with the same flaw, then plan again; if the fix lies'
            ' outside the cited code, or the spec item is to be re-judged as is, add --anyway.'
        )
        return 1
    if not plan['new_items'] and not plan['stale'] and not plan['dropped']:
        return 0
    items_by_id = {item['id']: item for item in plan['items']}
    say(
        text=f'{spec}: carry {len(plan["carried"])} rows; judge {len(plan["new_items"])} new or '
        f'changed items and re-judge {len(plan["stale"])} rows; drop {len(plan["dropped"])}; '
        f'number new rows from {plan["next_number"]}\n'
        f'context: {", ".join(spec_context(spec=spec)) or "none"}\n'
        f'partial: {report_path_of(spec=spec).with_suffix(".partial.md").relative_to(ROOT)}'
    )
    for item in plan['new_items']:
        say(text=f'\nITEM {item["id"]} ({item["section"]}) — derive its rows:\n{item["text"]}')
    stale_by_item: dict[str, list[tuple[dict[str, str], str]]] = {}
    for row, why in plan['stale']:
        stale_by_item.setdefault(row['item'], []).append((row, why))
    for item_id, stale_rows in stale_by_item.items():
        item = items_by_id[item_id]
        say(text=f'\nSpec item {item_id} ({item["section"]}):\n{item["text"]}')
        for row, why in stale_rows:
            say(
                text=f'ROW {row["number"]} [{item_id}] {row["behavior"]} — {why}; '
                f'keep its number.\nWas {row["verdict"]}: {row["reason"]}'
            )
    cited_facts = {
        f'F{number}' for row, _ in plan['stale'] for number in CITED_FACT.findall(row['reason'])
    }
    fact_lines = [
        line
        for line in FACTS_FILE.read_text().splitlines()
        if (fact := re.match(r'\| (F\d+) \|', line)) and fact.group(1) in cited_facts
    ]
    if fact_lines:
        say(text='\nFacts these rows cite:\n' + '\n'.join(fact_lines))
    if plan['dropped']:
        numbers = ', '.join(row['number'] for row in plan['dropped'])
        say(text=f'\nDROP rows {numbers}: their spec item changed or is gone.')
    return 0


def merge(*, spec: str) -> int:
    plan = build_plan(spec=spec)
    report_path = report_path_of(spec=spec)
    partial_path = report_path.with_suffix('.partial.md')
    partial_text = partial_path.read_text() if partial_path.is_file() else ''
    judged_rows = parse_rows(text=partial_text)
    item_order = {item['id']: position for position, item in enumerate(plan['items'])}
    problems = []
    judged_numbers = {row['number'] for row in judged_rows}
    judged_items = {row['item'] for row in judged_rows}
    problems += [
        f'item {item["id"]} has no row'
        for item in plan['new_items']
        if item['id'] not in judged_items
    ]
    problems += [
        f'row {row["number"]} was not re-judged'
        for row, _ in plan['stale']
        if row['number'] not in judged_numbers
    ]
    problems += [
        f'row {row["number"]} names item {row["item"]}, which is not in the spec'
        for row in judged_rows
        if row['item'] not in item_order
    ]
    if len(judged_numbers) != len(judged_rows):
        problems.append('two judged rows share a number')
    stale_numbers = {row['number'] for row, _ in plan['stale']}
    problems += [
        f'row {row["number"]} takes the number of a row that carries; number new rows from '
        f'{plan["next_number"]}'
        for row in plan['carried']
        if row['number'] in judged_numbers and row['number'] not in stale_numbers
    ]
    if problems:
        say(text=f'Not merged, fix {partial_path.relative_to(ROOT)}:\n- ' + '\n- '.join(problems))
        return 1

    carried = plan['carried']
    carried_numbers = {row['number'] for row in carried}
    rows = sorted(
        carried + judged_rows, key=lambda row: (item_order[row['item']], int(row['number']))
    )
    counts = {verdict: sum(row['verdict'] == verdict for row in rows) for verdict in VERDICTS}
    total = len(rows)
    stored_rows = plan['manifest'].get('rows', {})
    table = [
        '| # | Item | Behavior | Verdict | Reason |',
        '|---|------|----------|---------|--------|',
        *(
            f'| {row["number"]} | {row["item"]} | {row["behavior"]} | {row["verdict"]} | '
            f'{row["reason"]} |'
            for row in rows
        ),
    ]
    totals = ' | '.join(f'{verdict}: {counts[verdict]}/{total}' for verdict in VERDICTS)
    # What follows the partial's table: its Failures and Unclear sections.
    sections = partial_text.split('\n### ', 1)
    details = f'\n### {sections[1].strip()}\n' if len(sections) == 2 else ''
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(
        f'## Spec: {spec_name(spec=spec)}\nFile: `{spec}`\n\n'
        + '\n'.join(table)
        + f'\n\n{totals}\n{details}'
    )
    report_path.with_suffix('.json').write_text(
        json.dumps(
            {
                'context': spec_context(spec=spec),
                'rows': {
                    row['number']: {
                        'item': row['item'],
                        'verdict': row['verdict'],
                        # A carried row keeps the hashes it was judged on; its lines may move.
                        'symbols': stored_rows[row['number']]['symbols']
                        if row['number'] in carried_numbers
                        else cited_symbols(reason=row['reason']),
                    }
                    for row in rows
                },
            },
            indent=1,
        )
        + '\n'
    )
    partial_path.unlink(missing_ok=True)
    say(
        text=f'{spec} — PASS {counts["PASS"]}/{total}, FAIL {counts["FAIL"]}, '
        f'UNCLEAR {counts["UNCLEAR"]}, ACCEPTED {counts["ACCEPTED"]} '
        f'(carried {len(carried)}, judged {len(judged_rows)}) → {report_path.relative_to(ROOT)}'
    )
    return 0


def main() -> int:
    arguments = [argument for argument in sys.argv[1:] if argument != '--anyway']
    if len(arguments) != 2 or arguments[0] not in ('plan', 'merge'):
        sys.stderr.write(
            'usage: spec-verify.py plan [--anyway]|merge apps|src/<app>/specs/<type>/<name>.md'
            ' | specs/<type>/<area>/<name>.md\n'
        )
        return 2
    spec = str(Path(arguments[1]).resolve().relative_to(ROOT))
    if arguments[0] == 'plan':
        return print_plan(spec=spec, anyway='--anyway' in sys.argv)
    return merge(spec=spec)


if __name__ == '__main__':
    sys.exit(main())
