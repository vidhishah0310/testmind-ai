import ast
import posixpath
from typing import Any, Dict, List, Optional, Set, Tuple

from app.analysis.base import (
    FileAnalysisResult,
    ParameterInfo,
    ParsedClass,
    ParsedFunction,
    ParsedImport,
    SourceFileInput,
    StaticFindingRecord,
)

_BRANCH_NODES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.ExceptHandler,
    ast.With,
    ast.AsyncWith,
    ast.IfExp,
    ast.Match,
)

_NESTING_NODES = (
    ast.If,
    ast.For,
    ast.AsyncFor,
    ast.While,
    ast.Try,
    ast.With,
    ast.AsyncWith,
    ast.Match,
)


def _safe_unparse(node: Optional[ast.AST]) -> Optional[str]:
    if node is None:
        return None
    try:
        return ast.unparse(node)
    except Exception:
        return None


def _get_line_text(lines: List[str], line_no: int) -> str:
    if 1 <= line_no <= len(lines):
        return lines[line_no - 1].strip()
    return ""


def _compute_complexity_and_nesting(func_node: ast.AST) -> Tuple[int, int]:
    complexity = 1
    max_depth = 0

    def walk(node: ast.AST, depth: int) -> None:
        nonlocal complexity, max_depth
        for child in ast.iter_child_nodes(node):
            # Do not count nested function/class definitions into outer function complexity
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            child_depth = depth + 1 if isinstance(child, _NESTING_NODES) else depth
            if child_depth > max_depth:
                max_depth = child_depth
            if isinstance(child, _BRANCH_NODES):
                complexity += 1
            elif isinstance(child, ast.BoolOp):
                complexity += max(len(child.values) - 1, 0)
            elif isinstance(child, ast.comprehension):
                complexity += 1 + len(child.ifs)
            walk(child, child_depth)

    walk(func_node, 0)
    return complexity, max_depth


def _extract_calls(func_node: ast.AST) -> List[str]:
    calls: Set[str] = set()

    def walk(node: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                continue
            if isinstance(child, ast.Call):
                name = _safe_unparse(child.func)
                if name and len(name) <= 80:
                    calls.add(name)
            walk(child)

    walk(func_node)
    return sorted(calls)[:40]


def _extract_parameters(args: ast.arguments) -> Tuple[List[ParameterInfo], str]:
    params: List[ParameterInfo] = []
    parts: List[str] = []

    positional_all = list(args.posonlyargs) + list(args.args)
    default_offset = len(positional_all) - len(args.defaults)

    for idx, arg in enumerate(args.posonlyargs):
        has_default = idx >= default_offset
        ann = _safe_unparse(arg.annotation)
        params.append(ParameterInfo(name=arg.arg, kind="pos_only", annotation=ann, has_default=has_default))
        parts.append(f"{arg.arg}: {ann}" if ann else arg.arg)
    if args.posonlyargs:
        parts.append("/")

    for idx, arg in enumerate(args.args, start=len(args.posonlyargs)):
        has_default = idx >= default_offset
        ann = _safe_unparse(arg.annotation)
        default_str = ""
        if has_default:
            default_expr = _safe_unparse(args.defaults[idx - default_offset])
            default_str = f" = {default_expr}" if default_expr is not None else " = ..."
        params.append(ParameterInfo(name=arg.arg, kind="positional_or_keyword", annotation=ann, has_default=has_default))
        parts.append((f"{arg.arg}: {ann}" if ann else arg.arg) + default_str)

    if args.vararg:
        ann = _safe_unparse(args.vararg.annotation)
        params.append(ParameterInfo(name=args.vararg.arg, kind="var_positional", annotation=ann))
        parts.append(f"*{args.vararg.arg}: {ann}" if ann else f"*{args.vararg.arg}")
    elif args.kwonlyargs:
        parts.append("*")

    for arg, default_node in zip(args.kwonlyargs, args.kw_defaults):
        has_default = default_node is not None
        ann = _safe_unparse(arg.annotation)
        default_str = ""
        if has_default:
            default_expr = _safe_unparse(default_node)
            default_str = f" = {default_expr}" if default_expr is not None else " = ..."
        params.append(ParameterInfo(name=arg.arg, kind="keyword_only", annotation=ann, has_default=has_default))
        parts.append((f"{arg.arg}: {ann}" if ann else arg.arg) + default_str)

    if args.kwarg:
        ann = _safe_unparse(args.kwarg.annotation)
        params.append(ParameterInfo(name=args.kwarg.arg, kind="var_keyword", annotation=ann))
        parts.append(f"**{args.kwarg.arg}: {ann}" if ann else f"**{args.kwarg.arg}")

    return params, ", ".join(parts)


def _resolve_local_import(
    file_path: str,
    module: Optional[str],
    level: int,
    names: List[str],
    known_module_paths: Dict[str, str],
) -> Optional[str]:
    if level > 0:
        base_dir = posixpath.dirname(file_path)
        parts = [p for p in base_dir.split("/") if p]
        ascend = level - 1
        if ascend > len(parts):
            return None
        base_parts = parts[: len(parts) - ascend] if ascend > 0 else parts
        if module:
            target = ".".join(base_parts + module.split("."))
            if target in known_module_paths:
                return known_module_paths[target]
        for name in names:
            target = ".".join(base_parts + ([module] if module else []) + [name])
            if target in known_module_paths:
                return known_module_paths[target]
        return None

    if module:
        if module in known_module_paths:
            return known_module_paths[module]
        for name in names:
            candidate = f"{module}.{name}"
            if candidate in known_module_paths:
                return known_module_paths[candidate]
    return None


class PythonASTAnalyzer:
    language = "python"

    def supports(self, file_path: str) -> bool:
        return file_path.lower().endswith(".py")

    def analyze_file(
        self,
        source_file: SourceFileInput,
        known_module_paths: Dict[str, str],
    ) -> FileAnalysisResult:
        lines = source_file.content.split("\n") if source_file.content else []
        total_lines = source_file.line_count
        non_empty_lines = sum(1 for line in lines if line.strip())
        comment_lines = sum(1 for line in lines if line.strip().startswith("#"))

        try:
            tree = ast.parse(source_file.content, filename=source_file.path)
        except SyntaxError as exc:
            err_line = exc.lineno or 1
            err_col = exc.offset or 1
            message = f"SyntaxError: {exc.msg}"
            finding = StaticFindingRecord(
                finding_id=f"ast:SYNTAX_ERROR:{source_file.path}:{err_line}:{err_col}",
                file_path=source_file.path,
                line=err_line,
                column=err_col,
                end_line=err_line,
                severity="HIGH",
                raw_severity="ERROR",
                detection_source="ast",
                rule_id="SYNTAX_ERROR",
                description=message,
                evidence=_get_line_text(lines, err_line),
                suggested_remediation="Fix the Python syntax error before generating or executing tests.",
            )
            return FileAnalysisResult(
                file_path=source_file.path,
                language=self.language,
                parse_ok=False,
                syntax_error=message,
                total_lines=total_lines,
                non_empty_lines=non_empty_lines,
                comment_lines=comment_lines,
                findings=[finding],
                metrics={
                    "total_lines": total_lines,
                    "non_empty_lines": non_empty_lines,
                    "comment_lines": comment_lines,
                    "function_count": 0,
                    "class_count": 0,
                    "max_cyclomatic_complexity": 0,
                    "avg_cyclomatic_complexity": 0.0,
                },
            )

        functions: List[ParsedFunction] = []
        classes: List[ParsedClass] = []
        imports: List[ParsedImport] = []
        findings: List[StaticFindingRecord] = []

        def process_function(
            node: ast.FunctionDef | ast.AsyncFunctionDef,
            class_name: Optional[str] = None,
        ) -> None:
            params, param_sig = _extract_parameters(node.args)
            ret_ann = _safe_unparse(node.returns)
            prefix = "async def" if isinstance(node, ast.AsyncFunctionDef) else "def"
            signature = f"{prefix} {node.name}({param_sig})"
            if ret_ann:
                signature += f" -> {ret_ann}"
            kind: Any = (
                ("async_method" if isinstance(node, ast.AsyncFunctionDef) else "method")
                if class_name
                else ("async_function" if isinstance(node, ast.AsyncFunctionDef) else "function")
            )
            start_line = node.lineno
            end_line = node.end_lineno or node.lineno
            complexity, max_depth = _compute_complexity_and_nesting(node)
            decorators = [d for dec in node.decorator_list if (d := _safe_unparse(dec))]
            qualified_name = f"{class_name}.{node.name}" if class_name else node.name

            functions.append(
                ParsedFunction(
                    file_path=source_file.path,
                    name=node.name,
                    qualified_name=qualified_name,
                    kind=kind,
                    class_name=class_name,
                    signature=signature,
                    parameters=params,
                    return_annotation=ret_ann,
                    decorators=decorators,
                    docstring=ast.get_docstring(node),
                    start_line=start_line,
                    end_line=end_line,
                    loc=max(end_line - start_line + 1, 1),
                    cyclomatic_complexity=complexity,
                    max_nesting_depth=max_depth,
                    calls=_extract_calls(node),
                )
            )

            # Structural AST findings (purely deterministic static observations)
            if complexity >= 10:
                sev = "HIGH" if complexity >= 15 else "MEDIUM"
                findings.append(
                    StaticFindingRecord(
                        finding_id=f"ast:AST_HIGH_COMPLEXITY:{source_file.path}:{start_line}:1",
                        file_path=source_file.path,
                        line=start_line,
                        column=1,
                        end_line=end_line,
                        severity=sev,
                        raw_severity=f"CC={complexity}",
                        detection_source="ast",
                        rule_id="AST_HIGH_COMPLEXITY",
                        description=(
                            f"'{qualified_name}' has cyclomatic complexity {complexity} "
                            f"(nesting depth {max_depth}), making thorough branch testing harder."
                        ),
                        evidence=signature,
                        suggested_remediation="Consider splitting conditional branches into smaller testable helper functions.",
                    )
                )

            all_defaults = list(node.args.defaults) + [d for d in node.args.kw_defaults if d is not None]
            for default_expr in all_defaults:
                if isinstance(default_expr, (ast.List, ast.Dict, ast.Set)):
                    findings.append(
                        StaticFindingRecord(
                            finding_id=(
                                f"ast:AST_MUTABLE_DEFAULT:{source_file.path}:"
                                f"{default_expr.lineno}:{default_expr.col_offset + 1}"
                            ),
                            file_path=source_file.path,
                            line=default_expr.lineno,
                            column=default_expr.col_offset + 1,
                            end_line=default_expr.end_lineno or default_expr.lineno,
                            severity="MEDIUM",
                            raw_severity="WARNING",
                            detection_source="ast",
                            rule_id="AST_MUTABLE_DEFAULT",
                            description=f"Function '{qualified_name}' uses a mutable default argument.",
                            evidence=_get_line_text(lines, default_expr.lineno),
                            suggested_remediation="Use None as the default value and initialize the mutable container inside the function body.",
                        )
                    )

        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                process_function(node)
            elif isinstance(node, ast.ClassDef):
                method_names: List[str] = []
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        method_names.append(child.name)
                        process_function(child, class_name=node.name)
                classes.append(
                    ParsedClass(
                        file_path=source_file.path,
                        name=node.name,
                        bases=[b for base in node.bases if (b := _safe_unparse(base))],
                        docstring=ast.get_docstring(node),
                        start_line=node.lineno,
                        end_line=node.end_lineno or node.lineno,
                        method_names=method_names,
                    )
                )

        # Imports and bare except checks across the module
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    resolved = known_module_paths.get(alias.name)
                    imports.append(
                        ParsedImport(
                            file_path=source_file.path,
                            module=alias.name,
                            names=[alias.asname or alias.name],
                            level=0,
                            line=node.lineno,
                            is_local_dependency=resolved is not None,
                            resolved_path=resolved,
                        )
                    )
            elif isinstance(node, ast.ImportFrom):
                imported_names = [alias.name for alias in node.names]
                resolved = _resolve_local_import(
                    file_path=source_file.path,
                    module=node.module,
                    level=node.level,
                    names=imported_names,
                    known_module_paths=known_module_paths,
                )
                imports.append(
                    ParsedImport(
                        file_path=source_file.path,
                        module=node.module,
                        names=imported_names,
                        level=node.level,
                        line=node.lineno,
                        is_local_dependency=resolved is not None,
                        resolved_path=resolved,
                    )
                )
            elif isinstance(node, ast.ExceptHandler) and node.type is None:
                findings.append(
                    StaticFindingRecord(
                        finding_id=f"ast:AST_BARE_EXCEPT:{source_file.path}:{node.lineno}:{node.col_offset + 1}",
                        file_path=source_file.path,
                        line=node.lineno,
                        column=node.col_offset + 1,
                        end_line=node.end_lineno or node.lineno,
                        severity="MEDIUM",
                        raw_severity="WARNING",
                        detection_source="ast",
                        rule_id="AST_BARE_EXCEPT",
                        description="Bare 'except:' catches system-exiting exceptions such as KeyboardInterrupt and SystemExit.",
                        evidence=_get_line_text(lines, node.lineno),
                        suggested_remediation="Catch a specific exception type (or at minimum 'except Exception:').",
                    )
                )

        complexities = [f.cyclomatic_complexity for f in functions]
        metrics = {
            "total_lines": total_lines,
            "non_empty_lines": non_empty_lines,
            "comment_lines": comment_lines,
            "function_count": len(functions),
            "class_count": len(classes),
            "max_cyclomatic_complexity": max(complexities) if complexities else 0,
            "avg_cyclomatic_complexity": round(sum(complexities) / len(complexities), 2) if complexities else 0.0,
        }

        return FileAnalysisResult(
            file_path=source_file.path,
            language=self.language,
            parse_ok=True,
            syntax_error=None,
            total_lines=total_lines,
            non_empty_lines=non_empty_lines,
            comment_lines=comment_lines,
            functions=functions,
            classes=classes,
            imports=imports,
            findings=findings,
            metrics=metrics,
        )
