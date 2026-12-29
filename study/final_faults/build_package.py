"""Write fault-task-for-ai.txt from a checkout of the frozen build. Usage (inside the checkout): python build_package.py"""
import ast, re
from pathlib import Path

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "unseen_faults_2" / "wiper-fault-task.txt"
SKIP = ("app/gui/", "app/main.py", "app/core/reporting/", "app/core/audit/certificate", "app/core/audit/keystore",
        "app/core/audit/timestamping", "app/core/audit/signing", "app/core/audit/forward")


def bare(source):
    """The same code without comments or docstrings, so no note hints at an earlier fault."""
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and ast.get_docstring(node) is not None:
            node.body = node.body[1:] or [ast.Pass()]
    return re.sub(r"VERA|\bvera\b|SIH[-_ ]?149|\bsih[-_]?149\b", "wiper", ast.unparse(tree))


intro = OLD.read_text().split("######## FILE:")[0]
intro = intro.replace("| `incomplete` | A file engine crashed or is missing |",
                      "| `incomplete` | A file engine crashed or is missing, or the copy or image changed during the scan |")
left_out = "The tool's screens (`app/gui`) and start-up file are left out: they only display results."
assert left_out in intro and "changed during the scan" in intro
intro = intro.replace(left_out, "Left out, because they only show, sign or store results: the screens, the reports, the certificates and the key store.\n"
                                "Comments were removed from `app/`; the code is otherwise what runs.")
parts = [intro.rstrip() + "\n"]
for name in ("run.py", "example_faults.py"):
    parts.append(f"######## FILE: {name} ########\n{(HERE / name).read_text()}")
for path in sorted(Path("app").rglob("*.py")):
    text = bare(path.read_text())
    if text.strip() and not str(path).startswith(SKIP):
        parts.append(f"######## FILE: {path} ########\n{text}\n")
out = "\n\n".join(parts)
leak = re.search(r"pushpam|satyarthi|\bvera\b|sih149|unseen|gemini|claude", out, re.I)
assert leak is None, leak
(HERE / "fault-task-for-ai.txt").write_text(out)
print(len(out), "characters,", len(parts) - 1, "files")
