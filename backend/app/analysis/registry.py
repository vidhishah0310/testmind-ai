from typing import List, Optional

from app.analysis.base import CodeAnalyzer
from app.analysis.python_ast import PythonASTAnalyzer

_ANALYZERS: List[CodeAnalyzer] = [PythonASTAnalyzer()]


def get_analyzer_for_file(file_path: str) -> Optional[CodeAnalyzer]:
    for analyzer in _ANALYZERS:
        if analyzer.supports(file_path):
            return analyzer
    return None
