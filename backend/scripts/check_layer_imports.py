import ast
import sys
from importlib.util import resolve_name
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "pdf_tools"
FORBIDDEN_IMPORTS = {
    "config": ("domain", "integrations", "use_cases", "api"),
    "domain": ("config", "integrations", "use_cases", "api"),
    "integrations": ("use_cases", "api"),
    "use_cases": ("api",),
}


def imported_modules(node: ast.Import | ast.ImportFrom, package: str) -> list[str]:
    """Resolve absolute and relative imports to fully qualified names."""
    if isinstance(node, ast.Import):
        return [alias.name for alias in node.names]

    module = resolve_name("." * node.level + (node.module or ""), package)
    return [f"{module}.{alias.name}" for alias in node.names]


def forbidden_import(relative: Path, module: str) -> bool:
    """Return whether an import violates the source file's layer rules."""
    layer = relative.parts[0]
    schema = relative.parts[:2] == ("api", "schemas")
    root, _, suffix = module.partition(".")

    # Keep dependencies between application layers pointing inward.
    if root == "pdf_tools" and suffix.split(".", 1)[0] in FORBIDDEN_IMPORTS.get(layer, ()):
        return True

    # Restrict framework imports to the layers that use them.
    if root in {"fastapi", "starlette", "uvicorn", "jinja2"}:
        return layer != "api"
    if root == "pydantic_settings" and layer != "config":
        return True
    if root == "pydantic":
        return layer in {"domain", "use_cases", "integrations"} or (layer == "api" and not schema)

    # Keep request schemas independent of routes and service implementations.
    if schema:
        return root == "dataclasses" or (module + ".").startswith(
            ("pdf_tools.integrations.", "pdf_tools.use_cases.", "pdf_tools.api.routes.")
        )
    return False


def main() -> int:
    """Report all forbidden imports and return status 1 if any are found."""
    violations: list[str] = []

    for path in sorted(PACKAGE.rglob("*.py")):
        relative = path.relative_to(PACKAGE)
        package = ".".join(path.parent.relative_to(PACKAGE.parent).parts)
        tree = ast.parse(path.read_text(), filename=str(path))

        # Include imports inside functions and conditional blocks.
        for node in ast.walk(tree):
            if not isinstance(node, ast.Import | ast.ImportFrom):
                continue

            violations.extend(
                f"{path}:{node.lineno}: forbidden import {module}"
                for module in imported_modules(node, package)
                if forbidden_import(relative, module)
            )

    if violations:
        print("Layer import violations detected:", *violations, sep="\n")
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(main())
