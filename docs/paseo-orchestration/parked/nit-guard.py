#!/usr/bin/env python3
"""Reject any nit-fixer change that could alter behavior.

The nit-fixer (roles/nit-fixer.md) runs on a cheap model with no review
after it, so this is the enforcement: it may change only comments, docs,
markdown and prose. When in doubt, this rejects; it would rather send a
finding back unfixed than lex cleverly.

Usage:
  nit-guard.py --worktree <path> --against <sha>    committed mode (enforcement)
  nit-guard.py --worktree <path> --uncommitted      self-check before committing

Committed mode compares the committed trees of <sha> (the nit-fixer's head
when it was spawned) and HEAD, with git plumbing only, so the index, git
attributes and filters can't hide a change. HEAD must descend from <sha>,
and the working tree must be clean (no uncommitted or untracked files), or
that alone is a rejection.

Uncommitted mode checks HEAD against the index (what `git commit` takes), the
working tree (what `git commit -a` takes) and untracked files. It's a
convenience for the nit-fixer; local tricks (skip-worktree, clean filters)
can fool it, which is why committed mode is the gate.

Hunks come from difflib over the old and new file text, never from
`git diff` output, which attributes can suppress.

Allowed:
- Prose in docs files, added or modified: .md, .markdown, .rst, and .txt
  only when the file name is prose (README, CHANGELOG, NOTES, ...; never
  by directory, since docs/requirements.txt is a build input), and
  extensionless prose names (README, CHANGELOG, AUTHORS, ...).
- In code files of a known language (Python, JS/TS without JSX, C/C++, C#,
  Java, Kotlin, Swift, Go, Rust, CSS/SCSS/LESS, shell, YAML, TOML), hunks
  whose every added and removed line is a whole-line comment or blank.
  Lines are classified by tokenizing the whole old and new file (Python
  with the stdlib tokenizer, the rest with a small lexer that knows each
  language's strings, block comments, heredocs, YAML block scalars and JS
  regexes), so a `#` or `//` line inside a string isn't a comment.

Rejected:
- Any line of code, including a comment on a code line, and any line
  inside a string literal. Python docstrings are string literals: doctest
  runs them, docopt parses them into the CLI, --help prints them. Rust
  `///` and `//!` doc comments, for the same reasons (rustdoc doctests,
  clap help).
- Block comments in Rust, Swift and Kotlin, where they nest; only line
  comments may change there. A nested block comment fails the lexer, which
  rejects the whole file.
- Comments that run or that tools read: Go `// Output:` blocks in
  _test.go files, every comment in a cgo file (the comment above
  `import "C"` is C source), `\\u` in Java and Kotlin comments (javac
  decodes it before it sees comments), and tool directives (shebangs,
  noqa, `type:` at the start of a comment, pragma, eslint, @ts-, go:build,
  go:embed, shellcheck, webpack magic comments, ...).
- Any change to, or move of, an encoding declaration on lines 1-2
  (Python's `coding[:=]` pattern; `# encoding: utf-7` makes later
  comments run).
- A comment that ends in a backslash, or a hunk right after a line ending
  in a backslash: a continuation changes what the next line means.
- A comment change that changes how unchanged lines parse (an added `/*`
  that swallows code): the code lines of the old and new file must match
  exactly, or the whole file is rejected.
- In docs: fenced code blocks, >>> examples, reST code directives (code,
  code-block, testcode, doctest, include, raw, ...) and `::` literal
  blocks (doctest, rustdoc's include_str! and Sphinx run these), and front
  matter (`---` or `+++` at the top; a SKILL.md description is data).
- Any changed file whose old or new text holds a lone carriage return,
  U+2028, U+2029 or U+0085: compilers and this script disagree on where
  those lines end.
- Unknown file types (including .json, .sql, .html, .jsx/.tsx, .adoc,
  Ruby, Makefiles), binary and non-UTF-8 files, new code files, deleted
  files (docs too), renames, copies, mode and type changes, symlinks,
  submodules, licence files (LICENSE, COPYING, NOTICE, any extension) and
  docs inside test-data directories (fixtures, testdata, __snapshots__,
  golden).

Output: one line per rejected hunk or file, `<path>:<lines>: <reason>`
(new-file line numbers; `old N-M` for a hunk that only removes lines),
prefixed `[staged] ` in uncommitted mode when only the staged version has
it; then one summary line saying what to do.

Exit codes: 0 every change allowed | 1 something rejected |
2 usage error, or git failed (not a repo, unknown commit).
"""
import argparse
import ast
import bisect
import difflib
import io
import os
import re
import subprocess
import sys
import tokenize

# ------------------------------------------------------------- file kinds

DOC_EXTS = {".md", ".markdown", ".rst"}
PROSE_STEMS = {"readme", "changelog", "changes", "history", "news", "authors",
               "contributors", "contributing", "notes", "todo", "thanks", "credits"}
LEGAL_RE = re.compile(r"^(?:un)?(?:license|licence|copying|notice|patents|copyright)(?:$|[-_.])")
DATA_DIRS = {"fixtures", "__fixtures__", "testdata", "test-data", "test_data",
             "__snapshots__", "snapshots", "golden", "goldens"}

DIRECTIVE_RE = re.compile(r"""(?x)
    ^\s*\#!                                  # shebang
  | -\*- | coding[:=] | \bvim?:\s             # encoding line, editor modeline
  | \b(?:noqa|nosec|nolint|NOLINT\w*|NOSONAR|pragma)\b
  | \b(?:pylint|mypy|pyright|pyre|ruff|isort|yapf|fmt|flake8|typed):
  | eslint | jshint | tslint | prettier-ignore | biome-ignore | deno-lint
  | (?:istanbul|c8|v8)\s+ignore
  | @(?:ts-|flow\b|jsx|jest-|vitest-|license|preserve|internal|refresh|vite-ignore)
  | __PURE__ | __NO_SIDE_EFFECTS__ | webpack[A-Z]\w*: | sourceMappingURL
  | <reference\b | <amd-
  | \bgo:\w | \+build\b | ^\s*//(?:export|line|extern)\s | \#cgo
  | shellcheck\s | swiftlint: | clang-(?:format|tidy) | cppcheck- | fall\s?through
  | yamllint | yaml-language-server | \#:schema | ^\s*\#cloud-config | ^\s*\#compdef
  | stylelint | autoprefixer
  | ^\s*(?:\#+|//+!?|/\*+|\*+)\s*type:         # mypy type comment, only at the start
""")
CODING_RE = re.compile(r"^[ \t\f]*#.*?coding[:=]")   # Python's own declaration pattern
ODD_BREAK_RE = re.compile("\r(?!\n)|[  \u0085]")
GO_OUTPUT_RE = re.compile(r"^\s*//\s*(?:Unordered output|Output):")
CGO_RE = re.compile(r'^\s*import\s+"C"', re.MULTILINE)
RUST_DOC_RE = re.compile(r"^\s*//(?:/(?!/)|!)")
DOC_FENCE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
DOCTEST_RE = re.compile(r"^\s*>>>")
RST_DIRECTIVE_RE = re.compile(r"^(\s*)\.\.\s+([\w:-]+)::")
RST_CODE_DIRECTIVES = {
    "code", "code-block", "sourcecode", "testcode", "testsetup", "testcleanup",
    "testoutput", "doctest", "literalinclude", "include", "raw", "ipython",
    "jupyter-execute", "plot", "exec", "program-output", "command-output", "runblock"}
ALLOWED_KINDS = ("blank", "comment", "prose")
NULL_SHA_RE = re.compile(r"^0+$")


class GitError(Exception):
    pass


class LexError(Exception):
    pass


# ------------------------------------------------------------------ lexer

def S(delim, multi=False, esc=True, tmpl=False):
    return (delim, multi, esc, tmpl)


class Lang:
    def __init__(self, name, line=(), block=(), strings=(), hash_after=None,
                 code_escape=False, heredoc=False, regex=False, rust=False,
                 yaml=False, go=False, nested=False, uescape=False, continuation=True):
        self.name, self.line, self.block = name, line, block
        self.strings = sorted(strings, key=lambda s: -len(s[0]))
        self.hash_after = hash_after      # `#` starts a comment only after these
        self.code_escape = code_escape    # backslash escapes a char outside strings
        self.heredoc, self.regex, self.rust = heredoc, regex, rust
        self.yaml, self.go = yaml, go
        self.nested = nested              # block comments nest: only line comments may change
        self.uescape = uescape            # \uXXXX is decoded before comments are found
        self.continuation = continuation  # a trailing backslash continues a line


DOCS = Lang("docs", continuation=False)
C_COMMENTS = dict(line=("//",), block=(("/*", "*/"),))
DQ, SQ = S('"'), S("'")
PYTHON = Lang("Python")
LANGS = {}
for exts, lang in (
    ((".py", ".pyi"), PYTHON),
    ((".c", ".h", ".cc", ".cpp", ".cxx", ".hpp", ".hh", ".hxx", ".proto"),
     Lang("C", **C_COMMENTS, strings=(DQ, SQ))),
    ((".cs",), Lang("C#", **C_COMMENTS, strings=(DQ, SQ))),
    ((".java",), Lang("Java", **C_COMMENTS, strings=(S('"""', multi=True), DQ, SQ),
                      uescape=True)),
    ((".kt", ".kts"), Lang("Kotlin", **C_COMMENTS, nested=True, uescape=True,
                           strings=(S('"""', multi=True, esc=False), DQ, SQ))),
    ((".swift",), Lang("Swift", **C_COMMENTS, strings=(S('"""', multi=True), DQ),
                       nested=True)),
    ((".go",), Lang("Go", **C_COMMENTS, strings=(DQ, SQ, S("`", multi=True, esc=False)),
                    go=True)),
    ((".rs",), Lang("Rust", **C_COMMENTS, strings=(S('"', multi=True),), rust=True,
                    nested=True)),
    ((".js", ".mjs", ".cjs", ".ts", ".mts", ".cts"),
     Lang("JavaScript", **C_COMMENTS, strings=(DQ, SQ, S("`", multi=True, tmpl=True)),
          regex=True, code_escape=True)),
    ((".css",), Lang("CSS", block=(("/*", "*/"),), strings=(DQ, SQ))),
    ((".scss", ".less"), Lang("SCSS", **C_COMMENTS, strings=(DQ, SQ))),
    ((".sh", ".bash", ".zsh"),
     Lang("shell", line=("#",), hash_after=" \t;&|()", code_escape=True, heredoc=True,
          strings=(S('"', multi=True), S("'", multi=True, esc=False), S("`", multi=True)))),
    ((".yml", ".yaml"),
     Lang("YAML", line=("#",), hash_after=" \t", yaml=True,
          strings=(S('"', multi=True), S("'", multi=True, esc=False)))),
    ((".toml",), Lang("TOML", line=("#",), strings=(
        S('"""', multi=True), S("'''", multi=True, esc=False), DQ, S("'", esc=False)))),
):
    for ext in exts:
        LANGS[ext] = lang

RUST_CHAR_RE = re.compile(r"'(?:\\(?:x[0-9a-fA-F]{2}|u\{[0-9a-fA-F]{1,6}\}|.)|[^\\'\n])'")
RUST_RAW_RE = re.compile(r'b?r(#*)"')
HEREDOC_RE = re.compile(r"<<(-?)[ \t]*\\?(['\"]?)([A-Za-z_]\w*)\2")
REGEX_AFTER = set("(,=:[!&|?{};+-*%<>~^")
REGEX_KEYWORD_RE = re.compile(
    r"(?:^|[^\w$])(?:return|typeof|instanceof|in|of|new|delete|void|throw|case|do|else|"
    r"yield|await)\s*$")
YAML_BLOCK_RE = re.compile(
    r"^( *)((?:-[ \t]+)*)(?:([^#]*?:)[ \t]+)?[|>][0-9+-]{0,2}[ \t]*(?:#.*)?\r?$")


class Lexer:
    """Marks each line as holding code, comment text, or starting inside a string."""

    def __init__(self, text, lang):
        self.t, self.lang = text, lang
        self.lines = text.split("\n")
        n = len(self.lines)
        self.code, self.comment, self.inside = [False] * n, [False] * n, [False] * n
        self.block = [False] * n
        self.starts = [0]
        for line in self.lines[:-1]:
            self.starts.append(self.starts[-1] + len(line) + 1)
        self.pending = []   # heredoc terminators waiting for the end of the line
        self.prev = None    # last code character, for JS regex detection

    def line_of(self, i):
        return bisect.bisect_right(self.starts, i) - 1

    def mark(self, start, end, arr):
        """Mark chars [start, end) in arr; for strings, later lines start inside one."""
        a, b = self.line_of(start), self.line_of(max(start, end - 1))
        for ln in range(a, b + 1):
            arr[ln] = True
            if arr is self.code and ln > a:
                self.inside[ln] = True

    def run(self):
        self.lex(0, nested=False)
        return self

    def lex(self, i, nested):
        """Lex code from i. Nested (inside a JS `${`): return after its `}`."""
        t, lang, depth = self.t, self.lang, 0
        while i < len(t):
            c = t[i]
            if c == "\n":
                i = self.newline(i)
                continue
            if c in " \t\r\f\v":
                i += 1
                continue
            j = self.comment_at(i)
            if j is None:
                j = self.string_at(i)
            if j is not None:
                i = j
                continue
            if nested and c == "{":
                depth += 1
            elif nested and c == "}":
                if depth == 0:
                    self.code[self.line_of(i)] = True
                    return i + 1
                depth -= 1
            self.code[self.line_of(i)] = True
            if lang.code_escape and c == "\\":
                i += 2
                continue
            if lang.heredoc and t.startswith("<<", i) and not t.startswith("<<<", i):
                m = HEREDOC_RE.match(t, i)
                if m:
                    self.pending.append((m[3], m[1] == "-"))
                    i = m.end()
                    continue
            if lang.regex and c == "/" and self.regex_starts(i):
                i = self.skip_regex(i)
                continue
            self.prev = c
            i += 1
        if nested:
            raise LexError("unterminated ${ in a template string")
        return i

    def comment_at(self, i):
        t = self.t
        for open_, close in self.lang.block:
            if t.startswith(open_, i):
                j = t.find(close, i + len(open_))
                if j < 0:
                    raise LexError(f"unterminated {open_} comment on line {self.line_of(i) + 1}")
                if self.lang.nested and t.find(open_, i + len(open_), j) >= 0:
                    raise LexError(f"nested block comment on line {self.line_of(i) + 1}")
                self.mark(i, j + len(close), self.comment)
                self.mark(i, j + len(close), self.block)
                return j + len(close)
        for marker in self.lang.line:
            if t.startswith(marker, i):
                after = self.lang.hash_after
                if after and i > 0 and t[i - 1] not in after + "\n":
                    return None
                j = t.find("\n", i)
                j = len(t) if j < 0 else j
                self.comment[self.line_of(i)] = True
                return j
        return None

    def string_at(self, i):
        t, lang = self.t, self.lang
        if lang.rust:
            if t[i] in "br" and (i == 0 or not (t[i - 1].isalnum() or t[i - 1] == "_")):
                m = RUST_RAW_RE.match(t, i)
                if m:
                    close = '"' + m[1]
                    j = t.find(close, m.end())
                    if j < 0:
                        raise LexError(f"unterminated raw string on line {self.line_of(i) + 1}")
                    self.mark(i, j + len(close), self.code)
                    return j + len(close)
            if t[i] == "'":
                m = RUST_CHAR_RE.match(t, i)
                if m:  # a char literal; otherwise a lifetime, which is plain code
                    self.code[self.line_of(i)] = True
                    return m.end()
        for delim, multi, esc, tmpl in lang.strings:
            if not t.startswith(delim, i):
                continue
            if lang.yaml and not self.yaml_value_start(i):
                return None
            j = i + len(delim)
            while True:
                if j >= len(t):
                    raise LexError(f"unterminated string on line {self.line_of(i) + 1}")
                if esc and t[j] == "\\":
                    j += 2
                elif t.startswith(delim, j):
                    j += len(delim)
                    break
                elif t[j] == "\n" and not multi:
                    raise LexError(f"string on line {self.line_of(i) + 1} runs past the line end")
                elif tmpl and t.startswith("${", j):
                    j = self.lex(j + 2, nested=True)
                else:
                    j += 1
            self.mark(i, j, self.code)
            self.prev = '"'
            return j
        return None

    def yaml_value_start(self, i):
        """In YAML a quote opens a string only where a value starts (`don't` isn't one)."""
        k = i - 1
        while k >= 0 and self.t[k] in " \t":
            k -= 1
        return k < 0 or self.t[k] in "\n:-[{,?"

    def regex_starts(self, i):
        if self.prev is None or self.prev in REGEX_AFTER:
            return True
        return bool(REGEX_KEYWORD_RE.search(self.t, max(0, i - 16), i))

    def skip_regex(self, i):
        t, j, in_class = self.t, i + 1, False
        while j < len(t) and t[j] != "\n":
            c = t[j]
            if c == "\\":
                j += 2
                continue
            if c == "[":
                in_class = True
            elif c == "]":
                in_class = False
            elif c == "/" and not in_class:
                self.prev = "a"  # after a regex, `/` is division
                return j + 1
            j += 1
        raise LexError(f"unterminated regex on line {self.line_of(i) + 1}")

    def newline(self, i):
        """Handle the end of a code line: heredoc bodies, YAML block scalars."""
        ln = self.line_of(i)
        if self.pending:
            j = i + 1
            for name, dash in self.pending:
                j = self.heredoc_body(j, name, dash)
            self.pending = []
            return j
        if self.lang.yaml:
            return self.yaml_block(ln, i + 1)
        return i + 1

    def heredoc_body(self, j, name, dash):
        ln = self.line_of(j) if j < len(self.t) else len(self.lines)
        while ln < len(self.lines):
            line = self.lines[ln].rstrip("\r")
            self.code[ln] = True
            if (line.lstrip("\t") if dash else line) == name:
                return self.starts[ln + 1] if ln + 1 < len(self.lines) else len(self.t)
            self.inside[ln] = True
            ln += 1
        raise LexError(f"heredoc {name} never ends")

    def yaml_block(self, ln, j):
        m = YAML_BLOCK_RE.match(self.lines[ln])
        if not m or not self.code[ln]:
            return j
        indent, dashes, key = m[1], m[2], m[3]
        if key:
            limit = len(indent) + len(dashes)
        elif dashes:
            limit = len(indent) + len(dashes.rstrip()) - 1
        else:
            limit = len(indent) - 1
        last = None
        k = ln + 1
        while k < len(self.lines):
            line = self.lines[k].rstrip("\r")
            if line.strip():
                if len(line) - len(line.lstrip(" ")) <= limit:
                    break
                last = k
            k += 1
        if last is None:
            return j
        for k in range(ln + 1, last + 1):
            self.code[k] = self.inside[k] = True
        return self.starts[last + 1] if last + 1 < len(self.lines) else len(self.t)


def lex_python(text):
    n = len(text.split("\n"))
    code, comment, inside = [False] * n, [False] * n, [False] * n
    skip = {tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT,
            tokenize.ENDMARKER}
    try:
        ast.parse(text)  # the tokenizer alone accepts some invalid input
        for tok in tokenize.generate_tokens(io.StringIO(text).readline):
            (sr, _), (er, _) = tok.start, tok.end
            if tok.type == tokenize.COMMENT:
                comment[sr - 1] = True
            elif tok.type not in skip:
                for r in range(sr, er + 1):
                    code[r - 1] = True
                    if r > sr:
                        inside[r - 1] = True
    except (tokenize.TokenError, SyntaxError) as e:
        raise LexError(f"not valid Python ({e})")
    return code, comment, inside


def classify_doc(text):
    """Docs lines: prose, blank, frontmatter, or doctest (code blocks and examples)."""
    lines = text.split("\n")
    kinds = ["prose" if line.strip() else "blank" for line in lines]
    start = 0
    if lines[0].rstrip() in ("---", "+++"):
        close = lines[0].rstrip()
        end = next((k for k in range(1, len(lines)) if lines[k].rstrip() in (close, "...")),
                   len(lines) - 1)
        for k in range(end + 1):
            kinds[k] = "frontmatter"
        start = end + 1
    fence = block_indent = None
    example = False
    for ln in range(start, len(lines)):
        line = lines[ln]
        indent = len(line) - len(line.lstrip())
        if block_indent is not None:      # inside a reST code directive or :: block
            if not line.strip() or indent > block_indent:
                kinds[ln] = "doctest"
                continue
            block_indent = None
        m = DOC_FENCE_RE.match(line)
        if fence is not None:
            kinds[ln] = "doctest"
            if m and m[1][0] == fence[0] and len(m[1]) >= len(fence) and not m[2].strip():
                fence = None
            continue
        if m:
            fence, kinds[ln] = m[1], "doctest"
            continue
        d = RST_DIRECTIVE_RE.match(line)
        if d and d[2].lower() in RST_CODE_DIRECTIVES:
            kinds[ln], block_indent = "doctest", indent
            continue
        if not d and line.rstrip().endswith("::"):
            block_indent = indent         # the line is prose; the block after it is code
            continue
        if DOCTEST_RE.match(line):
            example = True
        elif not line.strip():
            example = False
        if example:
            kinds[ln] = "doctest"
    return kinds


def classify(text, lang, path):
    """One kind per line: blank, comment, prose, code, string, doctest, frontmatter,
    block, doccomment or cgo. Only blank, comment and prose may change."""
    if lang is DOCS:
        return classify_doc(text)
    if lang is PYTHON:
        code, comment, inside = lex_python(text)
        block = [False] * len(code)
    else:
        lx = Lexer(text, lang).run()
        code, comment, inside, block = lx.code, lx.comment, lx.inside, lx.block
    kinds = ["string" if s else "code" if c else
             ("block" if b and lang.nested else "comment") if m else "blank"
             for c, m, s, b in zip(code, comment, inside, block)]
    lines = text.split("\n")
    for ln, kind in enumerate(kinds):
        if kind == "comment" and lang.rust and RUST_DOC_RE.match(lines[ln]):
            kinds[ln] = "doccomment"
    if lang.go and path.endswith("_test.go"):   # example output is asserted
        output = False
        for ln, kind in enumerate(kinds):
            if kind in ("code", "string"):
                output = False
            elif kind == "comment" and (output or GO_OUTPUT_RE.match(lines[ln])):
                kinds[ln], output = "doctest", True
    if lang.go and CGO_RE.search(text):  # comments above import "C" are C source
        kinds = ["cgo" if k == "comment" else k for k in kinds]
    return kinds


REASONS = {
    "code": "changes code (a comment on a code line counts)",
    "doccomment": "Rust doc comment (rustdoc runs its examples; clap prints it as help)",
    "block": "block comment in a language where they nest; only line comments may change",
    "cgo": "comment in a cgo file, where comments can be C source",
    "frontmatter": "inside front matter, which tools read as data",
}


def line_problem(kind, text, lang):
    if kind == "string":
        if lang is PYTHON:
            return "inside a string literal (a docstring counts: doctest, docopt and --help read it)"
        return "inside a string literal"
    if kind == "doctest":
        if lang is DOCS:
            return "inside a code block or example in a doc, which tests can run"
        return "inside a doctest or example output, which runs as a test"
    if kind in REASONS:
        return REASONS[kind]
    if kind == "comment":
        if DIRECTIVE_RE.search(text):
            return "comment looks like a tool directive"
        if text.rstrip().endswith("\\"):
            return "comment ends with a backslash, which can continue it onto the next line"
        if lang.uescape and "\\u" in text:
            return "\\u in a comment, which the compiler decodes before it finds comments"
    return None


def hunks_of(old_lines, new_lines):
    """(old start, old count, new start, new count), 1-based, from difflib."""
    sm = difflib.SequenceMatcher(None, old_lines, new_lines)
    return [(i1 + 1, i2 - i1, j1 + 1, j2 - j1)
            for tag, i1, i2, j1, j2 in sm.get_opcodes() if tag != "equal"]


def ends_in_backslash(lines, ln):
    """Does 1-based line ln exist and end in a backslash?"""
    return 1 <= ln <= len(lines) and lines[ln - 1].rstrip().endswith("\\")


def check_text(path, lang, old_text, new_text):
    """Rejection lines for one changed file's text (old_text is "" for a new file)."""
    if ODD_BREAK_RE.search(old_text) or ODD_BREAK_RE.search(new_text):
        return [f"{path}: holds a lone carriage return or a Unicode line break, "
                f"where tools disagree on line ends"]
    try:
        old_k = classify(old_text, lang, path)
        new_k = classify(new_text, lang, path)
    except LexError as e:
        return [f"{path}: can't tokenize it reliably ({e}); whole file rejected"]
    old_lines, new_lines = old_text.split("\n"), new_text.split("\n")
    out = []
    if lang is not DOCS:
        has_decl = any(CODING_RE.match(line) for line in old_lines[:2] + new_lines[:2])
        if has_decl and old_lines[:2] != new_lines[:2]:
            out.append(f"{path}:1-2: changes or moves an encoding declaration")
    for a, b, c, d in hunks_of(old_lines, new_lines):
        reason = None
        if lang.continuation and (ends_in_backslash(old_lines, a - 1)
                                  or ends_in_backslash(new_lines, c - 1)):
            reason = "next to a line ending in a backslash, which continues onto it"
        for ln in range(a, a + b):
            reason = reason or line_problem(old_k[ln - 1], old_lines[ln - 1], lang)
        for ln in range(c, c + d):
            reason = reason or line_problem(new_k[ln - 1], new_lines[ln - 1], lang)
        if reason:
            where = (f"{c}" if d == 1 else f"{c}-{c + d - 1}") if d else \
                    (f"old {a}" if b == 1 else f"old {a}-{a + b - 1}")
            out.append(f"{path}:{where}: {reason}")
    if not out:
        def skeleton(lines, kinds):
            return [line.rstrip() for line, k in zip(lines, kinds) if k not in ALLOWED_KINDS]
        if skeleton(old_lines, old_k) != skeleton(new_lines, new_k):
            out.append(f"{path}: the change alters how unchanged lines parse "
                       f"(for example an unclosed block comment or code fence); "
                       f"whole file rejected")
    return out


# -------------------------------------------------------------------- git

def git(top, *args):
    try:
        p = subprocess.run(["git", "-C", top, "--no-optional-locks", *args],
                           capture_output=True)
    except OSError as e:
        raise GitError(f"can't run git: {e}")
    if p.returncode != 0:
        msg = p.stderr.decode("utf-8", "replace").strip()
        raise GitError(f"git {' '.join(args[:2])} failed: {msg}")
    return p.stdout


def parse_raw(out):
    """Raw `-z` diff output -> [(status, old_mode, new_mode, old_sha, new_sha, path)]."""
    parts = os.fsdecode(out).split("\0")
    entries, i = [], 0
    while i < len(parts) and parts[i]:
        old_mode, new_mode, old_sha, new_sha, status = parts[i][1:].split()
        if status[0] in "RC":
            path = f"{parts[i + 1]} -> {parts[i + 2]}"
            i += 3
        else:
            path = parts[i + 1]
            i += 2
        entries.append((status[0], old_mode, new_mode, old_sha, new_sha, path))
    return entries


def doc_verdict(path):
    """(True, None) for a docs file; (False, reason) to reject; (False, None) for code."""
    parts = path.lower().split("/")
    name = parts[-1]
    stem, ext = os.path.splitext(name)
    if LEGAL_RE.match(name):
        return False, "licence or legal file: a human changes those"
    if DATA_DIRS.intersection(parts[:-1]):
        return False, "inside a test-data directory, where text is a test expectation"
    if ext in DOC_EXTS or (ext in ("", ".txt") and stem in PROSE_STEMS):
        return True, None
    if ext == ".txt":
        return False, "a .txt file without a prose name (it may be data or config)"
    return False, None


def text_of(data):
    """Decode file bytes: (text, None) or (None, reason)."""
    if b"\0" in data:
        return None, "binary file"
    try:
        return data.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, "not UTF-8 text"


class Guard:
    def __init__(self, top):
        self.top = top

    def blob(self, sha):
        return git(self.top, "cat-file", "blob", sha)

    def new_bytes(self, path, sha):
        if not NULL_SHA_RE.match(sha):
            return self.blob(sha)
        with open(os.path.join(self.top, path), "rb") as f:   # the working tree
            return f.read()

    def check_entry(self, status, old_mode, new_mode, old_sha, new_sha, path):
        what = {"D": "file deleted", "R": "file renamed", "C": "file copied",
                "T": "file type changed", "U": "unmerged file"}
        if status in what:
            return [f"{path}: {what[status]}"]
        if "120000" in (old_mode, new_mode):
            return [f"{path}: symlink"]
        if "160000" in (old_mode, new_mode):
            return [f"{path}: submodule"]
        if status == "M" and old_mode != new_mode:
            return [f"{path}: mode change {old_mode} -> {new_mode}"]
        if status == "A" and new_mode != "100644":
            return [f"{path}: new file with mode {new_mode}"]
        return self.check_content(path, self.new_bytes(path, new_sha),
                                  None if status == "A" else old_sha)

    def check_content(self, path, new_bytes, old_sha):
        is_doc, reason = doc_verdict(path)
        if reason:
            return [f"{path}: {reason}"]
        new_text, bad = text_of(new_bytes)
        if bad:
            return [f"{path}: {bad}"]
        lang = DOCS if is_doc else LANGS.get(os.path.splitext(path)[1].lower())
        if lang is None:
            return [f"{path}: unknown file type; only docs and comments in known languages are allowed"]
        if old_sha is None:
            if not is_doc:
                return [f"{path}: new code file"]
            return check_text(path, DOCS, "", new_text)
        old_text, bad = text_of(self.blob(old_sha))
        if bad:
            return [f"{path}: old version is {bad}"]
        return check_text(path, lang, old_text, new_text)

    def check_raw(self, raw):
        out, files = [], []
        for entry in parse_raw(raw):
            files.append(entry[-1])
            out += self.check_entry(*entry)
        return out, files

    def committed(self, base):
        """Rejections for base..HEAD as committed trees, and the files checked."""
        sha = os.fsdecode(git(self.top, "rev-parse", "--verify", f"{base}^{{commit}}")).strip()
        p = subprocess.run(["git", "-C", self.top, "merge-base", "--is-ancestor", sha, "HEAD"],
                           capture_output=True)
        if p.returncode != 0:
            return [f"HEAD doesn't descend from {base}: history was rewritten"], []
        dirty = git(self.top, "status", "--porcelain", "-z", "--untracked-files=all")
        out, files = self.check_raw(git(self.top, "diff-tree", "-r", "-z", "-M", sha, "HEAD"))
        if dirty:
            out.insert(0, "working tree isn't clean: commit or discard every change first")
        return out, files

    def uncommitted(self):
        """Rejections for HEAD vs the index, the working tree and untracked files."""
        found, files = [], set()
        for staged in (False, True):
            cached = ["--cached"] if staged else []
            lines, names = self.check_raw(git(self.top, "diff-index", *cached, "-z", "-M", "HEAD"))
            files.update(names)
            found += [(line, staged) for line in lines]
        others = git(self.top, "ls-files", "--others", "--exclude-standard", "-z")
        for path in filter(None, os.fsdecode(others).split("\0")):
            files.add(path)
            full = os.path.join(self.top, path)
            if os.path.islink(full) or not os.path.isfile(full):
                found.append((f"{path}: untracked symlink or directory", False))
            elif os.access(full, os.X_OK):
                found.append((f"{path}: new executable file", False))
            else:
                found += [(line, False) for line in
                          self.check_content(path, self.new_bytes(path, "0"), None)]
        unstaged = {line for line, staged in found if not staged}
        out = [line if not staged else "[staged] " + line
               for line, staged in found if not staged or line not in unstaged]
        return list(dict.fromkeys(out)), files


def main(argv=None):
    ap = argparse.ArgumentParser(prog="nit-guard.py", description=__doc__.splitlines()[0])
    ap.add_argument("--worktree", required=True)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--against", metavar="SHA",
                      help="check SHA..HEAD as committed (the enforcement mode)")
    mode.add_argument("--uncommitted", action="store_true",
                      help="check staged, unstaged and untracked changes against HEAD")
    args = ap.parse_args(argv)
    try:
        top = os.fsdecode(git(args.worktree, "rev-parse", "--show-toplevel")).strip()
        guard = Guard(top)
        rejected, files = guard.uncommitted() if args.uncommitted else guard.committed(args.against)
    except GitError as e:
        print(f"nit-guard: {e}", file=sys.stderr)
        return 2
    for line in rejected:
        print(line)
    if rejected:
        print(f"nit-guard: rejected {len(rejected)} change(s); hand those findings back unfixed")
        return 1
    print(f"nit-guard: ok, {len(set(files))} changed file(s), only docs and comments")
    return 0


if __name__ == "__main__":  # pragma: no cover  (entry point; tests call main())
    sys.exit(main())
