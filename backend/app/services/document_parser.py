import pdfplumber
import fitz
import numpy as np
import uuid
from typing import List, Dict, Any, Tuple, Optional
import asyncio
from collections import defaultdict
from dataclasses import dataclass

from app.schemas.document import LayoutBlock, PageLayout, LayoutAnalysisResult

BLOCK_TYPES = [
    "title", "paragraph", "equation", "figure", 
    "table", "reference", "header", "footer"
]

@dataclass
class ColumnInfo:
    index: int
    x_start: float
    x_end: float
    words: List[Dict]
    blocks: List[LayoutBlock]

@dataclass
class ReadingOrderNode:
    block: LayoutBlock
    col_index: int
    order: int

class DocumentParser:
    def __init__(self, pdf_path: str):
        self.pdf_path = pdf_path
        self.document_id = None
    
    async def analyze_layout(self) -> LayoutAnalysisResult:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._analyze_layout_sync)
    
    def _analyze_layout_sync(self) -> LayoutAnalysisResult:
        import os
        self.document_id = os.path.basename(self.pdf_path).replace('.pdf', '')
        
        pages = []
        
        with pdfplumber.open(self.pdf_path) as plumber_pdf:
            doc = fitz.open(self.pdf_path)
            
            for page_num, page in enumerate(plumber_pdf.pages):
                page_width = page.width
                page_height = page.height
                
                blocks = self._extract_blocks_with_reading_order(page, page_num)
                
                pages.append(PageLayout(
                    page_num=page_num + 1,
                    width=page_width,
                    height=page_height,
                    blocks=blocks
                ))
            
            doc.close()
        
        return LayoutAnalysisResult(
            document_id=self.document_id,
            pages=pages
        )
    
    def _detect_columns(self, words: List[Dict], page_width: float) -> List[Tuple[float, float]]:
        if not words:
            return [(0, page_width)]
        
        x_coords = np.array([w['x0'] for w in words])
        
        hist, bin_edges = np.histogram(x_coords, bins=50, range=(0, page_width))
        
        from scipy.signal import find_peaks
        peaks, _ = find_peaks(hist, height=max(hist) * 0.3, distance=5)
        
        peak_x = sorted([bin_edges[p] for p in peaks])
        
        if len(peak_x) >= 2:
            gaps = [peak_x[i+1] - peak_x[i] for i in range(len(peak_x)-1)]
            large_gap_indices = [i for i, g in enumerate(gaps) if g > page_width * 0.15]
            
            if large_gap_indices:
                column_boundaries = []
                for i in large_gap_indices:
                    mid_point = (peak_x[i] + peak_x[i+1]) / 2
                    column_boundaries.append(mid_point)
                
                columns = []
                prev = 0
                for boundary in sorted(column_boundaries):
                    columns.append((prev, boundary))
                    prev = boundary
                columns.append((prev, page_width))
                
                return columns
        
        return [(0, page_width)]
    
    def _assign_words_to_columns(
        self, 
        words: List[Dict], 
        columns: List[Tuple[float, float]],
        page_width: float
    ) -> List[ColumnInfo]:
        column_infos = []
        
        for col_idx, (x_start, x_end) in enumerate(columns):
            column_infos.append(ColumnInfo(
                index=col_idx,
                x_start=x_start,
                x_end=x_end,
                words=[],
                blocks=[]
            ))
        
        column_centers = [(x_start + x_end) / 2 for x_start, x_end in columns]
        
        for word in words:
            word_center = (word['x0'] + word['x1']) / 2
            
            distances = [abs(word_center - center) for center in column_centers]
            best_col = np.argmin(distances)
            
            if distances[best_col] < page_width * 0.25:
                column_infos[best_col].words.append(word)
        
        return column_infos
    
    def _topological_sort_by_reading_order(
        self, 
        columns: List[ColumnInfo], 
        page_height: float
    ) -> List[LayoutBlock]:
        reading_order_nodes = []
        
        for col in columns:
            if not col.blocks:
                continue
            
            col_blocks_sorted = sorted(
                col.blocks, 
                key=lambda b: (b.bbox[1] + b.bbox[3]) / 2
            )
            
            for order, block in enumerate(col_blocks_sorted):
                node = ReadingOrderNode(
                    block=block,
                    col_index=col.index,
                    order=order
                )
                reading_order_nodes.append(node)
        
        sorted_nodes = sorted(
            reading_order_nodes,
            key=lambda node: (node.col_index, node.order)
        )
        
        return [node.block for node in sorted_nodes]
    
    def _extract_blocks_with_reading_order(
        self, 
        page: pdfplumber.page.Page, 
        page_num: int
    ) -> List[LayoutBlock]:
        blocks = []
        
        text_blocks = page.extract_words()
        
        if text_blocks:
            columns = self._detect_columns(text_blocks, page.width)
            
            column_infos = self._assign_words_to_columns(text_blocks, columns, page.width)
            
            for col_info in column_infos:
                if col_info.words:
                    col_blocks = self._group_words_into_paragraphs(col_info.words, page_num)
                    col_info.blocks = col_blocks
            
            sorted_blocks = self._topological_sort_by_reading_order(column_infos, page.height)
            blocks.extend(sorted_blocks)
        
        lines = page.lines
        curves = page.curves
        images = page.images
        
        if images:
            for img in images:
                blocks.append(LayoutBlock(
                    id=f"img-{uuid.uuid4().hex[:8]}",
                    type="figure",
                    bbox=[img.get('x0', 0), img.get('top', 0), img.get('x1', 0), img.get('bottom', 0)],
                    confidence=0.85
                ))
        
        tables = page.find_tables()
        if tables:
            for table in tables:
                bbox = table.bbox
                blocks.append(LayoutBlock(
                    id=f"table-{uuid.uuid4().hex[:8]}",
                    type="table",
                    bbox=list(bbox),
                    confidence=0.9
                ))
        
        blocks = self._classify_block_types(blocks, page)
        
        return blocks
    
    def _group_words_into_paragraphs(self, words: List[Dict], page_num: int) -> List[LayoutBlock]:
        if not words:
            return []
        
        words_sorted = sorted(words, key=lambda w: (w['top'], w['x0']))
        
        current_line = []
        lines = []
        last_top = None
        last_x1 = None
        
        for word in words_sorted:
            top = word['top']
            x0 = word['x0']
            
            if last_top is None or abs(top - last_top) > 5:
                if current_line:
                    lines.append(current_line)
                current_line = [word]
                last_top = top
                last_x1 = word['x1']
            else:
                if last_x1 is not None and x0 - last_x1 > 30:
                    if current_line:
                        lines.append(current_line)
                    current_line = [word]
                else:
                    current_line.append(word)
                last_x1 = max(last_x1, word['x1']) if last_x1 else word['x1']
                last_top = top
        
        if current_line:
            lines.append(current_line)
        
        blocks = []
        current_paragraph = []
        last_font_size = None
        last_line_bottom = None
        
        for line in lines:
            if not line:
                continue
            
            line_top = min(w['top'] for w in line)
            line_bottom = max(w['bottom'] for w in line)
            avg_font_size = np.mean([w.get('height', 12) for w in line])
            is_title = avg_font_size > 14
            
            line_gap = line_top - last_line_bottom if last_line_bottom else 0
            is_new_paragraph = line_gap > avg_font_size * 0.5 or is_title
            
            if is_new_paragraph and current_paragraph:
                blocks.append(self._create_paragraph_block(current_paragraph, "paragraph", page_num))
                current_paragraph = []
            
            if is_title and not current_paragraph:
                blocks.append(self._create_paragraph_block(line, "title", page_num))
            else:
                current_paragraph.extend(line)
            
            last_font_size = avg_font_size
            last_line_bottom = line_bottom
        
        if current_paragraph:
            blocks.append(self._create_paragraph_block(current_paragraph, "paragraph", page_num))
        
        return blocks
    
    def _create_paragraph_block(self, words: List[Dict], block_type: str, page_num: int) -> LayoutBlock:
        if not words:
            return None
        
        x0 = min(w['x0'] for w in words)
        y0 = min(w['top'] for w in words)
        x1 = max(w['x1'] for w in words)
        y1 = max(w['bottom'] for w in words)
        text = ' '.join(w['text'] for w in words)
        
        return LayoutBlock(
            id=f"{block_type}-{uuid.uuid4().hex[:8]}",
            type=block_type,
            bbox=[x0, y0, x1, y1],
            content=text,
            confidence=0.8
        )
    
    def _classify_block_types(self, blocks: List[LayoutBlock], page: pdfplumber.page.Page) -> List[LayoutBlock]:
        for block in blocks:
            if block.type in ["figure", "table"]:
                continue
            
            content = block.content or ""
            bbox = block.bbox
            
            if self._is_equation(content, bbox):
                block.type = "equation"
            
            elif self._is_reference(content):
                block.type = "reference"
            
            elif self._is_header_or_footer(bbox, page.width, page.height):
                if bbox[1] < page.height * 0.1:
                    block.type = "header"
                else:
                    block.type = "footer"
        
        return blocks
    
    def _is_equation(self, text: str, bbox: List[float]) -> bool:
        equation_patterns = [
            r'=', r'\+', r'-', r'×', r'÷', r'±',
            r'[a-zA-Z]\s*[_^]\s*[a-zA-Z0-9]',
            r'\\[a-z]+',
            r'\[.+\]', r'\(.+\)',
        ]
        
        import re
        pattern_count = sum(1 for p in equation_patterns if re.search(p, text))
        return pattern_count >= 2 and len(text) < 200
    
    def _is_reference(self, text: str) -> bool:
        import re
        reference_patterns = [
            r'^\[\d+\]',
            r'^[A-Z][a-z]+ et al\.',
            r'References?|Bibliography',
            r'\(\d{4}\)',
        ]
        
        return any(re.search(p, text) for p in reference_patterns)
    
    def _is_header_or_footer(self, bbox: List[float], page_width: float, page_height: float) -> bool:
        top_margin = page_height * 0.1
        bottom_margin = page_height * 0.9
        
        return bbox[1] < top_margin or bbox[3] > bottom_margin
    
    def extract_text_with_layout(self) -> Dict[str, Any]:
        result = {
            "document_id": self.document_id,
            "pages": []
        }
        
        with pdfplumber.open(self.pdf_path) as pdf:
            for page_num, page in enumerate(pdf.pages):
                page_data = {
                    "page_num": page_num + 1,
                    "text": page.extract_text(),
                    "words": page.extract_words(),
                    "layout": self._get_page_layout(page)
                }
                result["pages"].append(page_data)
        
        return result
    
    def _get_page_layout(self, page: pdfplumber.page.Page) -> Dict[str, Any]:
        return {
            "width": page.width,
            "height": page.height,
            "rotation": page.rotation if hasattr(page, 'rotation') else 0,
            "margins": {
                "top": getattr(page, 'top_margin', 0),
                "bottom": getattr(page, 'bottom_margin', 0),
                "left": getattr(page, 'left_margin', 0),
                "right": getattr(page, 'right_margin', 0),
            }
        }
