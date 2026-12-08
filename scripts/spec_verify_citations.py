"""Hashes for what a /spec-verify Reason cites: code symbols, and facts by row.

Python is hashed here by `ast.unparse`; TS, TSX, JS and CSS by spec_verify_symbols.mjs, with the
project's own Vite parser."""

import ast
import hashlib
import json
import os
import re
import subprocess
from functools import cache
from pathlib import Path

# The project being verified, not this plugin: Claude Code sets it, a CI step runs from it.
ROOT = Path(os.environ.get('CLAUDE_PROJECT_DIR') or Path.cwd()).resolve()
FACTS_FILE = ROOT / '.claude' / 'spec-verify-facts.md'
UV_LOCK_FILE = ROOT / 'uv.lock'
NPM_LOCK_FILE = ROOT / 'package-lock.json'
SYMBOLS_SCRIPT = Path(__file__).resolve().with_name('spec_verify_symbols.mjs')
NODE_PARSED = ('.ts', '.tsx', '.js', '.jsx', '.mjs', '.css')
# A whole `(group)` or `[param]` segment counts as a name, as Expo Router and Next.js write files;
# a lone bracket does not, so a Markdown link `[api.ts](src/api.ts)` still cites `api.ts`.
CITED_NAME = r'(?:[\w-]|\([\w-]+\)|\[[\w.-]+\])'
CITED_PATH = (
    rf'(?:(?:apps|src|core|docker_files|docker|scripts|public|\.github)/(?:{CITED_NAME}|[./])*[\w-]'
    rf'|{CITED_NAME}+(?:\.[\w-]+)*\.(?:py|ya?ml|toml|tsx?|mjs|css|html|conf|json|sh)'
    r'|\bMakefile\b|\bDockerfile\b)'
)
CITATION = re.compile(
    rf'(?P<path>{CITED_PATH})(?::(?P<start>\d+)(?:-(?P<end>\d+))?)?'
    r'|(?<![\w.:]):(?P<bare_start>\d+)(?:-(?P<bare_end>\d+))?'
)
CITED_FACT = re.compile(r'\bF(\d+)\b')
# An npm scope keeps its own `@`: `@testing-library/react@16.3.0`.
LIBRARY_AT_VERSION = re.compile(r'(@?[\w.-]+(?:/[\w.-]+)?)@([\w.+-]*\w)')
FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)
WHOLE_FILE = '<file>'
# What stands at a cited path that is no file: a folder's entries, or nothing there yet.
NOT_A_FILE = '<entries>'


def short_hash(*, text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:12]


@cache
def tracked_paths_by_name() -> dict[str, list[str]]:
    listed = subprocess.run(
        ['git', 'ls-files'], cwd=ROOT, capture_output=True, text=True, check=False
    ).stdout.split()
    paths_by_name: dict[str, list[str]] = {}
    for path in listed:
        paths_by_name.setdefault(Path(path).name, []).append(path)
    return paths_by_name


def resolve_path(*, cited: str) -> str | None:
    if (ROOT / cited).is_file():
        return cited
    candidates = tracked_paths_by_name().get(Path(cited).name, [])
    if len(candidates) == 1:
        return candidates[0]
    # A path with a folder is taken as written: a Reason may cite a folder or a file not there.
    return cited if '/' in cited else None


def node_lines(*, node: ast.stmt) -> tuple[int, int]:
    decorators = getattr(node, 'decorator_list', [])
    first_line = min([node.lineno, *(decorator.lineno for decorator in decorators)])
    return first_line, node.end_lineno or node.lineno


def statement_key(*, statement: ast.stmt) -> str:
    """A name that survives the statement moving: its targets, or its own text."""
    if isinstance(statement, ast.Assign):
        return '=' + ','.join(ast.unparse(target) for target in statement.targets)
    if isinstance(statement, ast.AnnAssign):
        return '=' + ast.unparse(statement.target)
    return '@' + short_hash(text=ast.unparse(statement))


def node_symbols(*, path: str) -> list[tuple[str, int, int, str]] | None:
    """A TS, JS or CSS file's symbols from spec_verify_symbols.mjs; None: hash the whole file."""
    # ponytail: one node process per file; batch the paths if a plan ever gets slow.
    listed = subprocess.run(
        ['node', str(SYMBOLS_SCRIPT), path], cwd=ROOT, capture_output=True, text=True, check=False
    )
    symbols = json.loads(listed.stdout or '{}').get(path)
    return [tuple(symbol) for symbol in symbols] if symbols else None


@cache
def file_symbols(*, path: str) -> list[tuple[str, int, int, str]]:
    """(key, first line, last line, hash) for every top-level statement, class body and method."""
    source = (ROOT / path).read_text()
    if path.endswith(NODE_PARSED) and (symbols := node_symbols(path=path)):
        return symbols
    if not path.endswith('.py'):
        return [(WHOLE_FILE, 1, source.count('\n') + 1, short_hash(text=source))]
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return [(WHOLE_FILE, 1, source.count('\n') + 1, short_hash(text=source))]
    symbols = []
    for statement in tree.body:
        first_line, last_line = node_lines(node=statement)
        if isinstance(statement, ast.ClassDef):
            methods = [node for node in statement.body if isinstance(node, FUNCTION_NODES)]
            for method in methods:
                method_first, method_last = node_lines(node=method)
                symbols.append(
                    (
                        f'{statement.name}.{method.name}',
                        method_first,
                        method_last,
                        short_hash(text=ast.unparse(method)),
                    )
                )
            # The class's own lines: bases, decorators, fields, Meta; not its methods.
            own_statements = [node for node in statement.body if node not in methods]
            own_class = ast.ClassDef(
                name=statement.name,
                bases=statement.bases,
                keywords=statement.keywords,
                body=own_statements or [ast.Pass()],
                decorator_list=statement.decorator_list,
                type_params=getattr(statement, 'type_params', []),
            )
            symbols.append(
                (statement.name, first_line, last_line, short_hash(text=ast.unparse(own_class)))
            )
        elif isinstance(statement, FUNCTION_NODES):
            symbols.append(
                (statement.name, first_line, last_line, short_hash(text=ast.unparse(statement)))
            )
        else:
            symbols.append(
                (
                    statement_key(statement=statement),
                    first_line,
                    last_line,
                    short_hash(text=ast.unparse(statement)),
                )
            )
    return symbols


def not_a_file_hash(*, path: str) -> str:
    """A folder's entry names; `absent` while nothing is there; the file's text once one is."""
    cited = ROOT / path
    if cited.is_file():
        return short_hash(text=cited.read_text())
    if not cited.is_dir():
        return 'absent'
    entries = sorted(entry.name for entry in cited.iterdir() if entry.name != '__pycache__')
    return short_hash(text='\n'.join(entries))


def symbols_at(*, path: str, first_line: int | None, last_line: int | None) -> dict[str, str]:
    if not (ROOT / path).is_file():
        return {f'{path}::{NOT_A_FILE}': not_a_file_hash(path=path)}
    symbols = file_symbols(path=path)
    if first_line is None:
        return {f'{path}::{WHOLE_FILE}': short_hash(text=(ROOT / path).read_text())}
    last_line = last_line or first_line
    touched: dict[str, str] = {}
    for key, symbol_first, symbol_last, symbol_hash in symbols:
        if symbol_first <= last_line and first_line <= symbol_last:
            touched[f'{path}::{key}'] = symbol_hash
    # A method's line is also inside its class: keep the class only for lines outside methods.
    methods = {key.split('::')[1].split('.')[0] for key in touched if '.' in key.split('::')[1]}
    for class_name in methods:
        class_key = f'{path}::{class_name}'
        method_lines = {
            line
            for key, symbol_first, symbol_last, _ in symbols
            if key.startswith(f'{class_name}.')
            for line in range(symbol_first, symbol_last + 1)
        }
        if class_key in touched and set(range(first_line, last_line + 1)) <= method_lines:
            del touched[class_key]
    return touched or {f'{path}:{first_line}': 'outside-any-statement'}


def current_symbol_hash(*, key: str) -> str | None:
    if key.startswith('F'):
        return fact_hashes().get(key)
    path, _, symbol = key.partition('::')
    if symbol == NOT_A_FILE:
        return not_a_file_hash(path=path)
    if not symbol or not (ROOT / path).is_file():
        return None
    if symbol == WHOLE_FILE:
        return short_hash(text=(ROOT / path).read_text())
    return next((found for name, _, _, found in file_symbols(path=path) if name == symbol), None)


@cache
def locked_versions() -> dict[str, str]:
    lock_text = UV_LOCK_FILE.read_text() if UV_LOCK_FILE.is_file() else ''
    package = re.compile(r'^name = "([^"]+)"\nversion = "([^"]+)"', re.MULTILINE)
    versions = {name.lower(): version for name, version in package.findall(lock_text)}
    npm_packages = (
        json.loads(NPM_LOCK_FILE.read_text()).get('packages', {}) if NPM_LOCK_FILE.is_file() else {}
    )
    for path, entry in npm_packages.items():
        if path.startswith('node_modules/'):
            versions[path.rpartition('node_modules/')[2].lower()] = entry.get('version', '')
    return versions


@cache
def fact_hashes() -> dict[str, str]:
    """F<n> -> hash of its row; a fact whose library version left the lock file is outdated."""
    hashes = {}
    for row in re.findall(r'^\| (F\d+) \|(.*)$', FACTS_FILE.read_text(), re.MULTILINE):
        fact_id, rest = row
        cells = [cell.strip() for cell in rest.split('|')]
        cell = cells[1] if len(cells) > 1 else ''
        # Every `library@version` of the cell: `pyjwt@2.15.1, djangorestframework-simplejwt@5.5.1`.
        outdated = any(
            locked_versions().get(library.lower()) not in (None, version)
            for library, version in LIBRARY_AT_VERSION.findall(cell)
        )
        hashes[fact_id] = 'outdated' if outdated else short_hash(text=rest)
    return hashes


def cited_symbols(*, reason: str) -> dict[str, str]:
    """Every symbol and fact a Reason cites; an unresolved path has the row judged every run."""
    symbols: dict[str, str] = {}
    last_path: str | None = None
    for match in CITATION.finditer(reason):
        if match.group('path'):
            cited = match.group('path')
            # A bare file name right after a folder names a file in it: "`apps/x/` has no `admin.py`".
            if last_path is not None and '/' not in cited and (ROOT / last_path).is_dir():
                last_path = f'{last_path}/{cited}'
            else:
                last_path = resolve_path(cited=cited)
            if last_path is None:
                symbols[f'unresolved:{match.group("path")}'] = 'unresolved'
                continue
            first_line = int(match.group('start')) if match.group('start') else None
            last_line = int(match.group('end')) if match.group('end') else None
        elif last_path is not None:
            first_line = int(match.group('bare_start'))
            last_line = int(match.group('bare_end')) if match.group('bare_end') else None
        else:
            continue
        symbols |= symbols_at(path=last_path, first_line=first_line, last_line=last_line)
    for fact_number in CITED_FACT.findall(reason):
        fact_id = f'F{fact_number}'
        symbols[fact_id] = fact_hashes().get(fact_id, 'unknown fact')
    return symbols
