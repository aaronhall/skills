#!/usr/bin/env python3
"""Tests for nit-guard.py.  Run:  python3 -m unittest -v test_nit_guard.py  (from this dir)"""
import contextlib
import importlib.util
import io
import os
import shutil
import subprocess
import tempfile
import textwrap
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("nit_guard", os.path.join(HERE, "nit-guard.py"))
ng = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ng)


def kinds(src, ext, path="x"):
    lang = ng.DOCS if ext == ".md" else ng.LANGS[ext]
    return ng.classify(textwrap.dedent(src).lstrip("\n"), lang, path + ext)


# --------------------------------------------------------------- lexers

class PythonLines(unittest.TestCase):
    def test_comments_code_docstrings_and_strings(self):
        self.assertEqual(kinds('''
            #!/usr/bin/env python3
            """Docstring."""
            import os  # trailing

            # a comment
            x = """
            # not a comment

            """
        ''', ".py"), ["comment", "code", "code", "blank", "comment", "code",
                      "string", "string", "string", "blank"])

    def test_hash_lines_inside_triple_quoted_f_strings_are_strings(self):
        self.assertEqual(kinds('x = f"""\n# not a comment {y}\n\n{z} # text\n"""\n# real\n', ".py"),
                         ["code", "string", "string", "string", "string", "comment", "blank"])

    def test_invalid_python_cannot_be_tokenized(self):
        for src in ('x = """never closed\n', "def f(:\n  pass\n", "x = $\n"):
            with self.subTest(src):
                with self.assertRaises(ng.LexError):
                    kinds(src, ".py")


class CLikeLines(unittest.TestCase):
    def test_block_and_line_comments_and_strings(self):
        self.assertEqual(kinds('''
            /* header
             * more
             */ int a;
            // note
            char *s = "/* not a comment */ // nor \\"this";
            char c = '"';
        ''', ".c"), ["comment", "comment", "code", "comment", "code", "code", "blank"])

    def test_unclosed_comment_and_runaway_string_fail(self):
        for src in ("/* open\nint a;\n", 'char *s = "abc\nint a;\n'):
            with self.subTest(src):
                with self.assertRaises(ng.LexError):
                    kinds(src, ".c")

    def test_css_has_no_line_comments(self):
        self.assertEqual(kinds("/* c */\n// not a comment in CSS\n", ".css"),
                         ["comment", "code", "blank"])

    def test_java_text_block_lines_are_strings(self):
        self.assertEqual(kinds('String s = """\n  // text\n  """;\n', ".java"),
                         ["code", "string", "string", "blank"])


class JavaScriptLines(unittest.TestCase):
    def test_regex_literals_do_not_open_comments_or_strings(self):
        self.assertEqual(kinds('''
            const a = /[/*]/g;
            const b = x.replace(/^\\/*/, "");
            if (ok) return /"/.test(s);
            // real comment
            const c = n / 2 / 3;
        ''', ".js"), ["code", "code", "code", "comment", "code", "blank"])

    def test_template_literals_with_nested_templates(self):
        self.assertEqual(kinds('''
            const s = `
              ${cond ? `inner ${ {a: 1}.a }` : '{'}
              // template text, not a comment
            `;
            // comment
        ''', ".ts"), ["code", "string", "string", "string", "comment", "blank"])

    def test_unterminated_regex_and_template_fail(self):
        for src in ("const a = (/abc\n", "const s = `${x\n"):
            with self.subTest(src):
                with self.assertRaises(ng.LexError):
                    kinds(src, ".js")


class RustLines(unittest.TestCase):
    def test_lifetimes_chars_and_raw_strings(self):
        self.assertEqual(kinds('''
            fn f<'a>(x: &'a str) -> char { '"' }
            let r = r#"
            // inside a raw string "quoted"
            "#;
            // comment
        ''', ".rs"), ["code", "code", "string", "string", "comment", "blank"])

    def test_doc_comments_and_block_comments_are_marked(self):
        self.assertEqual(kinds('''
            /// Adds one.
            //! Crate docs.
            //// Not a doc comment.
            /* block
               comment */
            fn add(x: i32) -> i32 { x + 1 }
        ''', ".rs"), ["doccomment", "doccomment", "comment", "block", "block", "code", "blank"])

    def test_nested_block_comments_fail_in_rust_swift_and_kotlin(self):
        for ext in (".rs", ".swift", ".kt"):
            with self.subTest(ext):
                with self.assertRaises(ng.LexError):
                    kinds("/* see /* below */\nlet x = 1\n// */\n", ext)
        self.assertEqual(kinds("/* a /* b */\n", ".c"), ["comment", "blank"])

    def test_unterminated_raw_string_fails(self):
        with self.assertRaises(ng.LexError):
            kinds('let r = r#"never\n', ".rs")


class GoLines(unittest.TestCase):
    SRC = '''
        func ExampleAdd() {
            fmt.Println(Add(1, 2))
            // Output:
            // 3
        }
        var s = `raw
        // in a raw string`
    '''

    def test_example_output_in_test_files_is_a_doctest(self):
        self.assertEqual(kinds(self.SRC, ".go", "add_test"),
                         ["code", "code", "doctest", "doctest", "code", "code", "string", "blank"])

    def test_example_output_elsewhere_is_a_comment(self):
        self.assertEqual(kinds(self.SRC, ".go", "add")[2:4], ["comment", "comment"])


class ShellLines(unittest.TestCase):
    def test_hash_rules_heredocs_and_multiline_strings(self):
        self.assertEqual(kinds('''
            echo a#b $# ${#arr[@]} \\#x $((1 << 2))
            # comment
            cat <<EOF > out
            # heredoc text, not a comment
            EOF
            cat <<-'END'
            \t# also text
            \tEND
            msg="line one
            # inside a string"
        ''', ".sh"), ["code", "comment", "code", "string", "code", "code", "string",
                      "code", "code", "string", "blank"])

    def test_unterminated_heredoc_fails(self):
        with self.assertRaises(ng.LexError):
            kinds("cat <<EOF\ntext\n", ".sh")


class YamlLines(unittest.TestCase):
    def test_block_scalars_quotes_and_comments(self):
        self.assertEqual(kinds('''
            # comment
            title: don't stop # trailing
            steps:
              - run: |
                  # shell text inside a block scalar

                  echo hi

              # comment after the block
              - >
                folded # text
              - name: "a # b"
            key: |
            other: 1
        ''', ".yml"), ["comment", "code", "code", "code", "string", "string", "string",
                       "blank", "comment", "code", "string", "code", "code", "code", "blank"])

    def test_nested_sequence_and_top_level_block(self):
        self.assertEqual(kinds("- - |\n    # text\n|\n # text\n", ".yaml"),
                         ["code", "string", "code", "string", "blank"])


class TomlLines(unittest.TestCase):
    def test_unterminated_multiline_string_fails(self):
        with self.assertRaises(ng.LexError):
            kinds('a = """\nnever closed\n', ".toml")

    def test_multiline_strings(self):
        self.assertEqual(kinds('a = """\n# text\n"""\n# comment\nb = \'#\'\n', ".toml"),
                         ["code", "string", "string", "comment", "code", "blank"])


class DocLines(unittest.TestCase):
    def test_front_matter_is_data(self):
        self.assertEqual(kinds("---\ndescription: x\n---\n# Title\n", ".md"),
                         ["frontmatter"] * 3 + ["prose", "blank"])
        self.assertEqual(kinds("+++\ntitle = 1\n", ".md"), ["frontmatter"] * 3)

    def test_rest_code_directives_and_literal_blocks(self):
        self.assertEqual(kinds('''
            .. note::

               Prose in a note.

            .. testcode::

               print(1)

            Example::

                run()
            After.
        ''', ".md"), ["prose", "blank", "prose", "blank", "doctest", "doctest", "doctest",
                       "doctest", "prose", "doctest", "doctest", "prose", "blank"])

    def test_code_blocks_and_doctest_examples(self):
        self.assertEqual(kinds('''
            Prose with type: and pragma words.

            ~~~~ rust
            ```
            let x = 1;
            ~~~~
            >>> add(1, 2)
            3

            ```
            code
            ```
        ''', ".md"), ["prose", "blank", "doctest", "doctest", "doctest", "doctest",
                       "doctest", "doctest", "blank", "doctest", "doctest", "doctest", "blank"])


# ------------------------------------------------------------ end to end

class Repo(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="nit-guard-test-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "T")
        self.git("config", "commit.gpgsign", "false")

    def git(self, *args):
        return subprocess.run(["git", "-C", self.dir, *args], check=True,
                              capture_output=True, text=True).stdout

    def write(self, path, text, mode="w"):
        full = os.path.join(self.dir, path)
        os.makedirs(os.path.dirname(full), exist_ok=True)
        with open(full, mode) as f:
            f.write(textwrap.dedent(text).lstrip("\n") if isinstance(text, str) else text)

    def commit(self, **files):
        for path, text in files.items():
            self.write(path.replace("__", "/"), text, "wb" if isinstance(text, bytes) else "w")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "c")

    def guard(self, *extra):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            mode = [] if "--against" in extra else ["--uncommitted"]
            code = ng.main(["--worktree", self.dir, *mode, *extra])
        lines = out.getvalue().splitlines()
        return code, lines[:-1], (lines[-1] if lines else "") + err.getvalue()


PY = '''
    """Module docstring."""
    import os

    # Explain the thing.
    def f(x):
        return x + 1  # add one
'''


class Allowed(Repo):
    def test_docs_and_comment_only_changes_pass(self):
        self.commit(**{"README.md": "# Title\n", "a.py": PY, "b.js": "// hi\nlet a = 1;\n",
                       "docs__notes.txt": "old\n"})
        self.write("README.md", "# Better title\n\nMore prose.\n")
        self.write("a.py", PY.replace("Explain the thing.", "Explain it better.\n    #\n    # More."))
        self.write("b.js", "// hello\n\n// new comment\nlet a = 1;\n")
        self.write("docs/notes.txt", "new\n")
        self.write("NOTES.txt", "untracked prose\n")
        self.write("CHANGELOG", "untracked prose\n")
        code, rejected, summary = self.guard()
        self.assertEqual((code, rejected), (0, []))
        self.assertIn("ok, 6 changed file(s)", summary)

    def test_no_changes_pass(self):
        self.commit(**{"a.py": PY})
        self.assertEqual(self.guard()[:2], (0, []))

    def test_new_docs_file_passes(self):
        self.commit(**{"a.py": PY})
        self.write("docs/new.md", "# New\n")
        self.git("add", "docs/new.md")
        self.assertEqual(self.guard()[:2], (0, []))

    def test_empty_new_doc_passes(self):
        self.commit(**{"a.py": PY})
        self.write("EMPTY.md", "")
        self.assertEqual(self.guard()[:2], (0, []))

    def test_yaml_and_shell_comment_changes_pass(self):
        self.commit(**{"ci.yml": "# old\non: push\n", "run.sh": "#!/bin/sh\n# old\necho hi\n"})
        self.write("ci.yml", "# new\non: push\n")
        self.write("run.sh", "#!/bin/sh\n# new\necho hi\n")
        self.assertEqual(self.guard()[:2], (0, []))


class RejectedHunks(Repo):
    def test_code_change_is_rejected_with_its_line(self):
        self.commit(**{"a.py": PY})
        self.write("a.py", PY.replace("x + 1  # add one", "x + 2  # add one"))
        code, rejected, summary = self.guard()
        self.assertEqual(code, 1)
        self.assertEqual(rejected, ["a.py:6: changes code (a comment on a code line counts)"])
        self.assertIn("rejected 1 change(s)", summary)

    def test_trailing_comment_change_is_rejected(self):
        self.commit(**{"a.py": PY})
        self.write("a.py", PY.replace("# add one", "# add 1"))
        self.assertEqual(self.guard()[1], ["a.py:6: changes code (a comment on a code line counts)"])

    def test_docstring_change_is_rejected(self):
        self.commit(**{"a.py": PY})
        self.write("a.py", PY.replace("Module docstring.", "Module docs."))
        self.assertEqual(self.guard()[1], ["a.py:1: changes code (a comment on a code line counts)"])
        multi = '"""Usage:\n  tool <x>\n"""\n'
        self.commit(**{"b.py": multi})
        self.write("b.py", multi.replace("<x>", "<y>"))
        self.assertIn("docstring counts", self.guard()[1][0])

    def test_hash_line_inside_a_string_is_rejected(self):
        src = 'SQL = """\n# keep\nselect 1\n"""\n'
        self.commit(**{"a.py": src})
        self.write("a.py", src.replace("# keep", "# changed"))
        self.assertEqual(self.guard()[1],
                         ["a.py:2: inside a string literal (a docstring counts: doctest, "
                          "docopt and --help read it)"])

    def test_comment_markers_that_swallow_code_reject_the_whole_file(self):
        src = "int a;\nint b;\nint c;\n"
        self.commit(**{"a.c": src})
        self.write("a.c", "int a;\n/*\nint b;\n*/\nint c;\n")
        self.assertEqual(self.guard()[1],
                         ["a.c: the change alters how unchanged lines parse (for example an "
                          "unclosed block comment or code fence); whole file rejected"])

    def test_multi_line_and_removal_only_ranges(self):
        self.commit(**{"a.js": "let a = 1;\nlet b = 2;\nlet c = 3;\n// end\n"})
        self.write("a.js", "let a = 1;\nlet c = 3;\nlet d = 4;\nlet e = 5;\n// end\n")
        self.assertEqual(self.guard()[1], ["a.js:old 2: changes code (a comment on a code line counts)",
                                           "a.js:3-4: changes code (a comment on a code line counts)"])
        self.commit()
        self.write("a.js", "// end\n")
        self.assertEqual(self.guard()[1], ["a.js:old 1-4: changes code (a comment on a code line counts)"])

    def test_tool_directives_are_rejected(self):
        cases = {"a.py": "# noqa: E501\n", "b.ts": "// @ts-ignore\n", "c.go": "//go:build linux\n",
                 "d.py": "# type: ignore\n", "e.sh": "# shellcheck disable=SC2086\n",
                 "f.js": "/* eslint-disable */\n"}
        self.commit(**{p: "\n" for p in cases})
        for path, line in cases.items():
            self.write(path, line)
        rejected = self.guard()[1]
        self.assertEqual(rejected, [f"{p}:1: comment looks like a tool directive" for p in cases])

    def test_shebang_change_is_rejected(self):
        self.commit(**{"run.sh": "#!/bin/sh\necho hi\n"})
        self.write("run.sh", "#!/bin/bash\necho hi\n")
        self.assertEqual(self.guard()[1], ["run.sh:1: comment looks like a tool directive"])

    def test_comment_ending_in_backslash_is_rejected(self):
        self.commit(**{"a.c": "// note\nint a;\n"})
        self.write("a.c", "// note \\\nint a;\n")
        self.assertIn("backslash", self.guard()[1][0])

    def test_heredoc_and_yaml_block_text_are_rejected(self):
        sh = "cat <<EOF\n# text\nEOF\n"
        yml = "run: |\n  # text\n  make\n"
        self.commit(**{"a.sh": sh, "ci.yaml": yml})
        self.write("a.sh", sh.replace("# text", "# other"))
        self.write("ci.yaml", yml.replace("# text", "# other"))
        self.assertEqual(self.guard()[1], ["a.sh:2: inside a string literal",
                                           "ci.yaml:2: inside a string literal"])

    def test_rust_doc_comments_rejected_but_line_comments_allowed(self):
        src = "/// Adds.\n// Note.\nfn f() -> bool { true }\n"
        self.commit(**{"lib.rs": src})
        self.write("lib.rs", src.replace("Note.", "A better note."))
        self.assertEqual(self.guard()[:2], (0, []))
        self.write("lib.rs", src.replace("Adds.", "Adds things."))
        self.assertEqual(self.guard()[1], ["lib.rs:1: Rust doc comment (rustdoc runs its "
                                           "examples; clap prints it as help)"])

    def test_go_example_output_is_rejected(self):
        src = "func ExampleF() {\n\tF()\n\t// Output: 1\n}\n"
        self.commit(**{"f_test.go": src})
        self.write("f_test.go", src.replace("1", "2"))
        self.assertIn("doctest", self.guard()[1][0])

    def test_code_blocks_in_docs_are_rejected(self):
        readme = "# Use\n\nCall it:\n\n```rust\nassert_eq!(add(1), 2);\n```\n"
        self.commit(**{"README.md": readme})
        self.write("README.md", readme.replace("Call it", "Call it like this"))
        self.assertEqual(self.guard()[:2], (0, []))
        self.write("README.md", readme.replace("2)", "3)"))
        self.write("NEW.md", "Intro\n\n>>> f()\n1\n")
        self.assertEqual(self.guard()[1], [
            "README.md:6: inside a code block or example in a doc, which tests can run",
            "NEW.md:3-5: inside a code block or example in a doc, which tests can run"])

    def test_comments_in_cgo_files_are_rejected(self):
        src = '/*\nint add(int a, int b) { return a + b; }\n*/\nimport "C"\n'
        self.commit(**{"c.go": src})
        self.write("c.go", src.replace("a + b", "a - b"))
        self.assertEqual(self.guard()[1],
                         ["c.go:2: comment in a cgo file, where comments can be C source"])

    def test_untokenizable_file_is_rejected_whole(self):
        self.commit(**{"a.c": "int a;\n"})
        self.write("a.c", "int a;\n/* never closed\n")
        self.assertEqual(self.guard()[1], ["a.c: can't tokenize it reliably (unterminated /* "
                                           "comment on line 2); whole file rejected"])


class RejectedFiles(Repo):
    def test_unknown_and_non_prose_types_are_rejected(self):
        self.commit(**{"package.json": "{}\n", "requirements.txt": "a\n", "LICENSE-MIT.md": "x\n",
                       "tests__fixtures__out.md": "x\n", "Makefile": "# x\n", "a.py": PY,
                       "App.tsx": "// x\n"})
        self.write("App.tsx", "// y\n")
        self.write("package.json", '{"a": 1}\n')
        self.write("requirements.txt", "b\n")
        self.write("LICENSE-MIT.md", "y\n")
        self.write("tests/fixtures/out.md", "y\n")
        self.write("Makefile", "# y\n")
        self.assertEqual(self.guard()[1], [
        "App.tsx: unknown file type; only docs and comments in known languages are allowed",
        "LICENSE-MIT.md: licence or legal file: a human changes those",
        "Makefile: unknown file type; only docs and comments in known languages are allowed",
        "package.json: unknown file type; only docs and comments in known languages are allowed",
        "requirements.txt: a .txt file without a prose name (it may be data or config)",
        "tests/fixtures/out.md: inside a test-data directory, where text is a test expectation"])

    def test_deletes_renames_and_mode_changes_are_rejected(self):
        self.commit(**{"gone.md": "x\n", "old.md": "same\n", "run.sh": "echo\n", "a.py": PY})
        os.remove(os.path.join(self.dir, "gone.md"))
        self.git("mv", "old.md", "new.md")
        os.chmod(os.path.join(self.dir, "run.sh"), 0o755)
        rejected = self.guard()[1]
        self.assertIn("gone.md: file deleted", rejected)
        self.assertIn("run.sh: mode change 100644 -> 100755", rejected)
        self.assertIn("old.md -> new.md: file renamed", rejected)

    def test_symlinks_and_type_changes_are_rejected(self):
        self.commit(**{"a.md": "x\n", "b.md": "y\n"})
        os.symlink("a.md", os.path.join(self.dir, "link.md"))
        self.git("add", "link.md")
        os.remove(os.path.join(self.dir, "b.md"))
        os.symlink("a.md", os.path.join(self.dir, "b.md"))
        rejected = self.guard()[1]
        self.assertIn("b.md: file type changed", rejected)
        self.assertIn("link.md: symlink", rejected)

    def test_untracked_files(self):
        self.commit(**{"a.py": PY})
        self.write("new.py", "x = 1\n")
        self.write("blob.md", b"\x00\x01", "wb")
        self.write("latin.md", "caf\xe9\n".encode("latin-1"), "wb")
        self.write("tool.md", "#!/bin/sh\n")
        os.chmod(os.path.join(self.dir, "tool.md"), 0o755)
        os.symlink("a.py", os.path.join(self.dir, "link.md"))
        self.write("ignored.py", "x\n")
        self.write(".gitignore", "ignored.py\n")
        rejected = self.guard()[1]
        self.assertEqual(sorted(rejected), [
            ".gitignore: unknown file type; only docs and comments in known languages are allowed",
            "blob.md: binary file", "latin.md: not UTF-8 text", "link.md: untracked symlink or directory",
            "new.py: new code file", "tool.md: new executable file"])

    def test_staged_new_files(self):
        self.commit(**{"a.py": PY})
        self.write("b.py", "x = 1\n")
        self.write("c.md", "x\n")
        os.chmod(os.path.join(self.dir, "c.md"), 0o755)
        self.git("add", "b.py", "c.md")
        self.assertEqual(self.guard()[1], ["b.py: new code file", "c.md: new file with mode 100755"])

    def test_binary_and_non_utf8_code(self):
        self.commit(**{"a.c": "int a;\n", "b.c": b"\x00old\n", "d.c": "int d;\n"})
        self.write("a.c", b"\x00", "wb")
        self.write("b.c", "int b;\n")
        self.write("d.c", "caf\xe9\n".encode("latin-1"), "wb")
        self.assertEqual(self.guard()[1], ["a.c: binary file", "b.c: old version is binary file",
                                           "d.c: not UTF-8 text"])

    def test_unmerged_and_copied_entries_are_rejected(self):
        guard, z = ng.Guard(self.dir), "0" * 40
        self.assertEqual(guard.check_entry("U", "100644", "100644", z, z, "a.py"),
                         ["a.py: unmerged file"])
        self.assertEqual(guard.check_entry("C", "100644", "100644", z, z, "a.py -> b.py"),
                         ["a.py -> b.py: file copied"])
        self.assertEqual(guard.check_entry("M", "160000", "160000", z, z, "sub"), ["sub: submodule"])


class StagedVersusWorktree(Repo):
    def test_staged_code_change_hidden_by_a_worktree_revert_is_caught(self):
        self.commit(**{"a.py": PY})
        self.write("a.py", PY.replace("x + 1", "x - 1"))
        self.git("add", "a.py")
        self.write("a.py", PY)
        self.assertEqual(self.guard()[1],
                         ["[staged] a.py:6: changes code (a comment on a code line counts)"])

    def test_same_problem_staged_and_unstaged_is_reported_once(self):
        self.commit(**{"a.py": PY})
        self.write("a.py", PY.replace("x + 1", "x - 1"))
        self.git("add", "a.py")
        self.assertEqual(self.guard()[1],
                         ["a.py:6: changes code (a comment on a code line counts)"])

    def test_attributes_cannot_hide_hunks(self):
        """Reviewer: `* -diff` made git print no hunks, so nothing was checked."""
        readme = "Use:\n\n```rust\nassert!(f());\n```\n"
        self.commit(**{"README.md": readme, "run.sh": "#!/bin/sh\necho\n"})
        start = self.git("rev-parse", "HEAD").strip()
        self.write(".git/info/attributes", "* -diff\n")
        self.write("README.md", readme.replace("f()", "!f()"))
        self.write("run.sh", "#!/bin/bash\necho\n")
        expected = ["README.md:4: inside a code block or example in a doc, which tests can run",
                    "run.sh:1: comment looks like a tool directive"]
        self.assertEqual(self.guard()[1], expected)
        self.git("commit", "-qam", "nits")
        self.assertEqual(self.guard("--against", start)[1], expected)


class Committed(Repo):
    """--against: the orchestrator's check of the nit-fixer's commits."""

    def setUp(self):
        super().setUp()
        self.commit(**{"a.py": PY, "README.md": "# T\n"})
        self.start = self.git("rev-parse", "HEAD").strip()

    def test_committed_comment_and_doc_changes_pass(self):
        self.commit(**{"a.py": PY.replace("Explain", "Describe"), "README.md": "# Title\n"})
        self.commit(**{"README.md": "# Title.\n"})
        code, rejected, summary = self.guard("--against", self.start)
        self.assertEqual((code, rejected), (0, []))
        self.assertIn("ok, 2 changed file(s)", summary)

    def test_committed_code_change_is_rejected_even_after_later_commits(self):
        self.commit(**{"a.py": PY.replace("x + 1", "x - 1")})
        self.commit(**{"README.md": "# Title\n"})
        code, rejected, summary = self.guard("--against", self.start)
        self.assertEqual(rejected, ["a.py:6: changes code (a comment on a code line counts)"])
        self.assertEqual(summary, "nit-guard: rejected 1 change(s); hand those findings back unfixed")

    def test_staged_but_uncommitted_code_counts_as_dirty(self):
        self.write("a.py", PY.replace("x + 1", "x - 1"))
        self.git("add", "a.py")
        self.assertEqual(self.guard("--against", self.start)[1],
                         ["working tree isn't clean: commit or discard every change first"])

    def test_dirty_or_untracked_worktree_is_rejected(self):
        self.write("README.md", "# dirty\n")
        self.assertEqual(self.guard("--against", self.start)[1],
                         ["working tree isn't clean: commit or discard every change first"])
        self.git("checkout", "-q", "--", "README.md")
        self.write("new.md", "x\n")
        self.assertEqual(self.guard("--against", self.start)[0], 1)

    def test_rewritten_history_is_rejected(self):
        self.git("checkout", "-q", "-b", "other", self.start)
        self.commit(**{"README.md": "# side\n"})
        side = self.git("rev-parse", "HEAD").strip()
        self.git("checkout", "-q", "main")
        self.commit(**{"README.md": "# main\n"})
        self.assertEqual(self.guard("--against", side)[1],
                         [f"HEAD doesn't descend from {side}: history was rewritten"])

    def test_unknown_sha_exits_2(self):
        self.assertEqual(self.guard("--against", "no-such-ref")[0], 2)

    def test_mode_is_required(self):
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            ng.main(["--worktree", self.dir])


class ReviewerAttacks(Repo):
    """Each reproduced bypass from the independent review, now rejected."""

    def test_lone_cr_and_unicode_line_breaks(self):
        src = "// note\nconsole.log(1);\n"
        for i, brk in enumerate(("\r", "\u2028", "\u2029", "\u0085")):
            with self.subTest(repr(brk)):
                path = f"a{i}.js"
                self.commit(**{path: src})
                self.write(path, src.replace("note", f"note{brk}console.log('PWNED')"))
                self.assertEqual(self.guard()[1], [f"{path}: holds a lone carriage return or a "
                                                   "Unicode line break, where tools disagree "
                                                   "on line ends"])
                self.commit()

    def test_crlf_files_still_allow_comment_changes(self):
        self.commit(**{"a.c": b"// old\r\nint a;\r\n"})
        self.write("a.c", b"// new\r\nint a;\r\n", "wb")
        self.assertEqual(self.guard()[:2], (0, []))

    def test_nested_block_comment_swallowing_code(self):
        src = "fn main() {\n    // a\n    let x = 2;\n    // b\n    println!(\"{}\", x);\n}\n"
        self.commit(**{"m.rs": src})
        self.write("m.rs", src.replace("// a", "/* see /* below */").replace("// b", "// */"))
        self.assertEqual(self.guard()[1], ["m.rs: can't tokenize it reliably (nested block "
                                           "comment on line 2); whole file rejected"])

    def test_block_comment_changes_rejected_where_comments_nest(self):
        for ext in (".rs", ".swift", ".kt"):
            with self.subTest(ext):
                path = "b" + ext
                self.commit(**{path: "/* old */\n// line\n"})
                self.write(path, "/* new */\n// line\n")
                self.assertEqual(self.guard()[1], [f"{path}:1: block comment in a language "
                                                   "where they nest; only line comments may change"])
                self.write(path, "/* old */\n// better line\n")
                self.assertEqual(self.guard()[:2], (0, []))
                self.commit()

    def test_encoding_declarations(self):
        src = "# head\n# two\n# three\nx = 1\n# later\n"
        self.commit(**{"a.py": src})
        self.write("a.py", src.replace("# head", "# encoding: utf-7"))
        self.assertEqual(self.guard()[1], ["a.py:1-2: changes or moves an encoding declaration",
                                           "a.py:1: comment looks like a tool directive"])
        # Removing line 2 would move a declaration on line 3 into force.
        moved = "#!/usr/bin/env python3\n# x\n# coding: utf-7\nx = 1\n"
        self.commit(**{"a.py": moved})
        self.write("a.py", moved.replace("# x\n", ""))
        self.assertIn("a.py:1-2: changes or moves an encoding declaration", self.guard()[1])
        self.commit(**{"a.py": "# -*- coding: utf-8 -*-\nx = 1\n# old\n"})
        self.write("a.py", "# -*- coding: utf-8 -*-\nx = 1\n# new\n")
        self.assertEqual(self.guard()[:2], (0, []))

    def test_comment_after_a_continued_line(self):
        sh = "pytest \\\n  --maxfail=1 \\\n  tests/\n"
        c = "#define X \\\n  1\nint a;\n"
        self.commit(**{"t.sh": sh, "x.h": c})
        self.write("t.sh", sh.replace("pytest \\\n", "pytest \\\n# run them all\n"))
        self.write("x.h", c.replace("#define X \\\n", "#define X \\\n// c\n"))
        reason = "next to a line ending in a backslash, which continues onto it"
        self.assertEqual(self.guard()[1], [f"t.sh:2: {reason}", f"x.h:2: {reason}"])

    def test_unicode_escapes_in_java_and_kotlin_comments(self):
        for path in ("A.java", "B.kt"):
            with self.subTest(path):
                self.commit(**{path: "// note\nclass A {}\n"})
                self.write(path, "// note \\u000a System.exit(1);\nclass A {}\n")
                self.assertEqual(self.guard()[1], [f"{path}:1: \\u in a comment, which the "
                                                   "compiler decodes before it finds comments"])
                self.commit()

    def test_txt_build_inputs_under_docs_are_rejected(self):
        self.commit(**{"docs__requirements.txt": "sphinx==7\n", "doc__CMakeLists.txt": "x\n"})
        self.write("docs/requirements.txt", "sphinx==8\n")
        self.write("doc/CMakeLists.txt", "y\n")
        self.assertEqual(self.guard()[1], [
            "doc/CMakeLists.txt: a .txt file without a prose name (it may be data or config)",
            "docs/requirements.txt: a .txt file without a prose name (it may be data or config)"])

    def test_front_matter_and_rest_code_blocks(self):
        skill = "---\nname: x\ndescription: Use when asked.\n---\n# X\n\nProse.\n"
        rst = "Intro.\n\n.. testcode::\n\n   print(1)\n"
        self.commit(**{"SKILL.md": skill, "guide.rst": rst})
        self.write("SKILL.md", skill.replace("Prose.", "Better prose."))
        self.assertEqual(self.guard()[:2], (0, []))
        self.write("SKILL.md", skill.replace("asked", "told"))
        self.write("guide.rst", rst.replace("print(1)", "print(2)"))
        self.assertEqual(self.guard()[1], [
            "SKILL.md:3: inside front matter, which tools read as data",
            "guide.rst:5: inside a code block or example in a doc, which tests can run"])

    def test_type_directive_only_at_comment_start(self):
        self.commit(**{"a.py": "# old\nx = 1\n"})
        self.write("a.py", "# The content type: JSON.\nx = 1\n")
        self.assertEqual(self.guard()[:2], (0, []))
        self.write("a.py", "# type: ignore\nx = 1\n")
        self.assertEqual(self.guard()[1], ["a.py:1: comment looks like a tool directive"])


class Errors(Repo):
    def test_not_a_repo_exits_2(self):
        other = tempfile.mkdtemp(prefix="nit-guard-test-")
        self.addCleanup(shutil.rmtree, other, True)
        code, _, err = Repo.guard(mock.Mock(dir=other))
        self.assertEqual(code, 2)
        self.assertIn("git rev-parse --show-toplevel failed", err)

    def test_bad_against_exits_2(self):
        self.commit(**{"a.py": PY})
        self.assertEqual(self.guard("--against", "no-such-ref")[0], 2)

    def test_missing_git_exits_2(self):
        with mock.patch.object(ng.subprocess, "run", side_effect=FileNotFoundError("git")):
            code, _, err = self.guard()
        self.assertEqual(code, 2)
        self.assertIn("can't run git", err)

    def test_usage_error_exits_2(self):
        with self.assertRaises(SystemExit) as cm, contextlib.redirect_stderr(io.StringIO()):
            ng.main([])
        self.assertEqual(cm.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
