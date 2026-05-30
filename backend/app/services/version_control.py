from typing import List, Dict, Any, Optional
from dataclasses import dataclass
import hashlib
import difflib

@dataclass
class DiffChunk:
    type: str
    content: str
    line_start: int
    line_end: int

class VersionController:
    def __init__(self):
        self.myers_diff = difflib.SequenceMatcher
    
    def compare_versions(
        self,
        document_id: str,
        version_a: Optional[int] = None,
        version_b: Optional[int] = None
    ) -> Dict[str, Any]:
        text_a = self._get_version_content(document_id, version_a)
        text_b = self._get_version_content(document_id, version_b)
        
        line_diffs = self._line_level_diff(text_a, text_b)
        semantic_diffs = self._semantic_diff(text_a, text_b)
        
        return {
            "document_id": document_id,
            "version_a": version_a,
            "version_b": version_b,
            "line_diffs": line_diffs,
            "semantic_diffs": semantic_diffs,
            "statistics": {
                "additions": sum(1 for d in line_diffs if d['type'] == 'insert'),
                "deletions": sum(1 for d in line_diffs if d['type'] == 'delete'),
                "changes": sum(1 for d in line_diffs if d['type'] == 'replace'),
                "unchanged": sum(1 for d in line_diffs if d['type'] == 'equal')
            }
        }
    
    def _get_version_content(self, document_id: str, version: Optional[int]) -> str:
        return f"Content of {document_id} version {version or 'latest'}\nLine 1\nLine 2\nLine 3"
    
    def _line_level_diff(self, text_a: str, text_b: str) -> List[Dict[str, Any]]:
        lines_a = text_a.splitlines(keepends=True)
        lines_b = text_b.splitlines(keepends=True)
        
        matcher = self.myers_diff(None, lines_a, lines_b)
        
        diffs = []
        for opcode, i1, i2, j1, j2 in matcher.get_opcodes():
            if opcode == 'equal':
                for idx in range(i1, i2):
                    diffs.append({
                        "type": "equal",
                        "content": lines_a[idx].rstrip('\n'),
                        "line_a": idx + 1,
                        "line_b": j1 + (idx - i1) + 1
                    })
            elif opcode == 'insert':
                for idx in range(j1, j2):
                    diffs.append({
                        "type": "insert",
                        "content": lines_b[idx].rstrip('\n'),
                        "line_b": idx + 1
                    })
            elif opcode == 'delete':
                for idx in range(i1, i2):
                    diffs.append({
                        "type": "delete",
                        "content": lines_a[idx].rstrip('\n'),
                        "line_a": idx + 1
                    })
            elif opcode == 'replace':
                for idx in range(i1, i2):
                    diffs.append({
                        "type": "replace",
                        "content": lines_a[idx].rstrip('\n'),
                        "new_content": lines_b[j1 + (idx - i1)].rstrip('\n') if j1 + (idx - i1) < j2 else '',
                        "line_a": idx + 1,
                        "line_b": j1 + (idx - i1) + 1
                    })
        
        return diffs
    
    def _semantic_diff(self, text_a: str, text_b: str) -> List[Dict[str, Any]]:
        semantic_diffs = []
        
        equations_a = self._extract_equations(text_a)
        equations_b = self._extract_equations(text_b)
        
        for eq_a in equations_a:
            if not any(self._equations_similar(eq_a, eq_b) for eq_b in equations_b):
                semantic_diffs.append({
                    "type": "equation_deleted",
                    "content": eq_a
                })
        
        for eq_b in equations_b:
            if not any(self._equations_similar(eq_b, eq_a) for eq_a in equations_a):
                semantic_diffs.append({
                    "type": "equation_added",
                    "content": eq_b
                })
        
        figures_a = self._extract_figure_references(text_a)
        figures_b = self._extract_figure_references(text_b)
        
        for fig in set(figures_b) - set(figures_a):
            semantic_diffs.append({
                "type": "figure_added",
                "content": fig
            })
        
        for fig in set(figures_a) - set(figures_b):
            semantic_diffs.append({
                "type": "figure_deleted",
                "content": fig
            })
        
        return semantic_diffs
    
    def _extract_equations(self, text: str) -> List[str]:
        import re
        equation_patterns = [
            r'\$([^$]+)\$',
            r'\\\(([^)]+)\\\)',
            r'\\\[([^]]+)\\\]',
        ]
        
        equations = []
        for pattern in equation_patterns:
            equations.extend(re.findall(pattern, text))
        
        return equations
    
    def _extract_figure_references(self, text: str) -> List[str]:
        import re
        pattern = r'(?:Figure|Fig\.?)\s*(\d+[a-z]?)'
        return re.findall(pattern, text, re.IGNORECASE)
    
    def _equations_similar(self, eq1: str, eq2: str, threshold: float = 0.8) -> bool:
        import difflib
        ratio = difflib.SequenceMatcher(None, eq1, eq2).ratio()
        return ratio >= threshold
    
    def create_version(
        self,
        document_id: str,
        content: str,
        description: str,
        created_by: str
    ) -> Dict[str, Any]:
        content_hash = hashlib.sha256(content.encode()).hexdigest()
        
        return {
            "document_id": document_id,
            "version_number": 1,
            "content_hash": content_hash,
            "description": description,
            "created_by": created_by
        }
    
    def merge_changes(
        self,
        base_content: str,
        changes: List[Dict[str, Any]]
    ) -> str:
        lines = base_content.splitlines()
        
        changes_sorted = sorted(changes, key=lambda c: c.get('line', 0), reverse=True)
        
        for change in changes_sorted:
            line_num = change.get('line', 0) - 1
            if change['type'] == 'insert':
                lines.insert(line_num + 1, change['content'])
            elif change['type'] == 'delete':
                if 0 <= line_num < len(lines):
                    lines.pop(line_num)
            elif change['type'] == 'replace':
                if 0 <= line_num < len(lines):
                    lines[line_num] = change['content']
        
        return '\n'.join(lines)
