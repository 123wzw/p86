import re
import pdfplumber
import networkx as nx
from typing import List, Dict, Any, Tuple, Optional
from dataclasses import dataclass
import uuid
import asyncio
from functools import lru_cache
from neo4j import Session as Neo4jSession, Transaction, Result
import gc

from app.schemas.document import CitationGraph, CitationReference
from app.core.database import Neo4jDriver

@dataclass
class Section:
    id: str
    title: str
    page: int
    level: int
    content: str

@dataclass
class SubGraphResult:
    chunk_id: str
    start_page: int
    end_page: int
    sections: List[Section]
    references: List[CitationReference]
    graph: nx.DiGraph

class CitationTracker:
    def __init__(self, use_neo4j: bool = True, chunk_size: int = 10):
        self.graph = nx.DiGraph()
        self.use_neo4j = use_neo4j
        self.chunk_size = chunk_size
        self._driver = None
        if use_neo4j:
            self._driver = Neo4jDriver.get_driver()
    
    async def build_citation_graph(self, pdf_path: str, document_id: Optional[str] = None) -> CitationGraph:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self._build_citation_graph_sync, pdf_path, document_id)
    
    def _build_citation_graph_sync(self, pdf_path: str, document_id: Optional[str] = None) -> CitationGraph:
        if not document_id:
            document_id = pdf_path.split('/')[-1].replace('.pdf', '')
        
        with pdfplumber.open(pdf_path) as pdf:
            total_pages = len(pdf.pages)
        
        if total_pages <= self.chunk_size:
            return self._build_small_document_graph(pdf_path, document_id, total_pages)
        
        return self._build_large_document_graph_incremental(pdf_path, document_id, total_pages)
    
    def _build_small_document_graph(
        self, 
        pdf_path: str, 
        document_id: str,
        total_pages: int
    ) -> CitationGraph:
        sections = self._extract_sections_range(pdf_path, 0, total_pages)
        references = self._extract_references_range(pdf_path, sections, 0, total_pages)
        
        for section in sections:
            self.graph.add_node(
                section.id,
                type='section',
                title=section.title,
                page=section.page,
                level=section.level
            )
        
        for ref in references:
            self.graph.add_edge(
                ref.source_block,
                ref.target_section,
                type=ref.reference_type,
                text=ref.text,
                confidence=ref.confidence
            )
        
        if self.use_neo4j and self._driver:
            self._save_to_neo4j_incremental(document_id, sections, references, 0, total_pages - 1)
        
        return self._create_citation_graph_result(document_id)
    
    def _build_large_document_graph_incremental(
        self,
        pdf_path: str,
        document_id: str,
        total_pages: int
    ) -> CitationGraph:
        subgraphs: List[SubGraphResult] = []
        
        if self.use_neo4j and self._driver:
            with self._driver.session() as session:
                session.execute_write(self._create_document_node, document_id)
        
        for start_page in range(0, total_pages, self.chunk_size):
            end_page = min(start_page + self.chunk_size, total_pages)
            chunk_id = f"{document_id}_chunk_{start_page}_{end_page}"
            
            print(f"Processing pages {start_page + 1}-{end_page}...")
            
            subgraph = self._process_page_chunk(
                pdf_path, document_id, chunk_id, start_page, end_page
            )
            subgraphs.append(subgraph)
            
            if self.use_neo4j and self._driver:
                self._save_to_neo4j_incremental(
                    document_id, 
                    subgraph.sections, 
                    subgraph.references,
                    start_page,
                    end_page - 1
                )
            
            gc.collect()
        
        self._merge_subgraphs(subgraphs)
        
        self._resolve_cross_chunk_references(pdf_path, document_id, subgraphs, total_pages)
        
        return self._create_citation_graph_result(document_id)
    
    def _process_page_chunk(
        self,
        pdf_path: str,
        document_id: str,
        chunk_id: str,
        start_page: int,
        end_page: int
    ) -> SubGraphResult:
        sections = self._extract_sections_range(pdf_path, start_page, end_page)
        references = self._extract_references_range(pdf_path, sections, start_page, end_page)
        
        chunk_graph = nx.DiGraph()
        
        for section in sections:
            chunk_graph.add_node(
                section.id,
                type='section',
                title=section.title,
                page=section.page,
                level=section.level
            )
        
        for ref in references:
            chunk_graph.add_edge(
                ref.source_block,
                ref.target_section,
                type=ref.reference_type,
                text=ref.text,
                confidence=ref.confidence
            )
        
        return SubGraphResult(
            chunk_id=chunk_id,
            start_page=start_page,
            end_page=end_page,
            sections=sections,
            references=references,
            graph=chunk_graph
        )
    
    def _merge_subgraphs(self, subgraphs: List[SubGraphResult]):
        for subgraph in subgraphs:
            self.graph = nx.compose(self.graph, subgraph.graph)
    
    def _resolve_cross_chunk_references(
        self,
        pdf_path: str,
        document_id: str,
        subgraphs: List[SubGraphResult],
        total_pages: int
    ):
        all_sections = []
        for sg in subgraphs:
            all_sections.extend(sg.sections)
        
        section_lookup = self._build_section_lookup(all_sections)
        
        cross_references: List[CitationReference] = []
        
        for subgraph in subgraphs:
            chunk_start = subgraph.start_page
            chunk_end = subgraph.end_page
            
            with pdfplumber.open(pdf_path) as pdf:
                for page_num in range(chunk_start, chunk_end):
                    page = pdf.pages[page_num]
                    text = page.extract_text()
                    if not text:
                        continue
                    
                    current_section = self._find_current_section(all_sections, page_num + 1)
                    if not current_section:
                        continue
                    
                    cross_refs = self._extract_cross_chunk_references(
                        text, current_section, section_lookup, chunk_start, chunk_end
                    )
                    cross_references.extend(cross_refs)
        
        for ref in cross_references:
            if ref.source_block in self.graph and ref.target_section in self.graph:
                if not self.graph.has_edge(ref.source_block, ref.target_section):
                    self.graph.add_edge(
                        ref.source_block,
                        ref.target_section,
                        type=ref.reference_type,
                        text=ref.text,
                        confidence=ref.confidence
                    )
                    
                    if self.use_neo4j and self._driver:
                        with self._driver.session() as session:
                            session.execute_write(
                                self._create_single_citation_edge,
                                document_id, ref
                            )
    
    def _extract_cross_chunk_references(
        self,
        text: str,
        current_section: Section,
        section_lookup: Dict[str, Section],
        chunk_start: int,
        chunk_end: int
    ) -> List[CitationReference]:
        references = []
        
        implicit_patterns = [
            r'(?:see|refer to|cf\.?|see also)\s+(?:Section|section|Sec\.?|sec\.?|§)\s*(\d+(?:\.\d+)*)',
            r'(?:as shown|described|discussed|noted)\s+in\s+(?:Section|section|Sec\.?|sec\.?|§)\s*(\d+(?:\.\d+)*)',
            r'参见上文第\s*([一二三四五六七八九十\d]+)\s*[章节]',
            r'详见第\s*([一二三四五六七八九十\d]+)\s*[章节]',
        ]
        
        for pattern in implicit_patterns:
            for match in re.finditer(pattern, text, re.IGNORECASE):
                target_section = self._find_target_section_fast(section_lookup, match.group(0))
                
                if target_section and target_section.page > 0:
                    target_page = target_section.page
                    if target_page <= chunk_start or target_page > chunk_end:
                        references.append(CitationReference(
                            id=f"ref-{uuid.uuid4().hex[:8]}",
                            source_block=current_section.id,
                            target_section=target_section.id,
                            reference_type='cross_chunk',
                            text=match.group(0),
                            confidence=self._calculate_confidence(match.group(0))
                        ))
        
        return references
    
    def _extract_sections_range(
        self, 
        pdf_path: str, 
        start_page: int, 
        end_page: int
    ) -> List[Section]:
        sections = []
        
        with pdfplumber.open(pdf_path) as pdf:
            for page_num in range(start_page, end_page):
                page = pdf.pages[page_num]
                text = page.extract_text()
                if not text:
                    continue
                
                lines = text.split('\n')
                
                for line in lines:
                    section_match = self._match_section_header(line)
                    if section_match:
                        level, title = section_match
                        sections.append(Section(
                            id=f"section-{uuid.uuid4().hex[:8]}",
                            title=title,
                            page=page_num + 1,
                            level=level,
                            content=''
                        ))
        
        return sections
    
    def _extract_references_range(
        self,
        pdf_path: str,
        sections: List[Section],
        start_page: int,
        end_page: int
    ) -> List[CitationReference]:
        references = []
        
        implicit_patterns = [
            r'(?:see|refer to|cf\.?|see also)\s+(?:Section|section|Sec\.?|sec\.?|§)\s*(\d+(?:\.\d+)*)',
            r'(?:as shown|described|discussed|noted)\s+in\s+(?:Section|section|Sec\.?|sec\.?|§)\s*(\d+(?:\.\d+)*)',
            r'(?:above|earlier|previous|preceding)\s+(?:Section|section)',
            r'(?:below|later|following|next)\s+(?:Section|section)',
            r'参见上文第\s*([一二三四五六七八九十\d]+)\s*[章节]',
            r'详见第\s*([一二三四五六七八九十\d]+)\s*[章节]',
        ]
        
        section_lookup = self._build_section_lookup(sections)
        
        with pdfplumber.open(pdf_path) as pdf:
            for page_num in range(start_page, end_page):
                page = pdf.pages[page_num]
                text = page.extract_text()
                if not text:
                    continue
                
                current_section = self._find_current_section(sections, page_num + 1)
                if not current_section:
                    continue
                
                for pattern in implicit_patterns:
                    for match in re.finditer(pattern, text, re.IGNORECASE):
                        target_section = self._find_target_section_fast(section_lookup, match.group(0))
                        
                        if target_section:
                            references.append(CitationReference(
                                id=f"ref-{uuid.uuid4().hex[:8]}",
                                source_block=current_section.id,
                                target_section=target_section.id,
                                reference_type='implicit',
                                text=match.group(0),
                                confidence=self._calculate_confidence(match.group(0))
                            ))
        
        return references
    
    def _save_to_neo4j_incremental(
        self,
        document_id: str,
        sections: List[Section],
        references: List[CitationReference],
        start_page: int,
        end_page: int,
        batch_size: int = 50
    ):
        if not self._driver:
            return
        
        with self._driver.session() as session:
            session.execute_write(
                self._create_chunk_metadata,
                document_id, start_page, end_page
            )
            
            for i in range(0, len(sections), batch_size):
                batch = sections[i:i+batch_size]
                session.execute_write(self._create_section_nodes_batch, document_id, batch)
            
            for i in range(0, len(references), batch_size):
                batch = references[i:i+batch_size]
                session.execute_write(self._create_citation_edges_batch, document_id, batch)
    
    @staticmethod
    def _create_chunk_metadata(
        tx: Transaction, 
        document_id: str, 
        start_page: int, 
        end_page: int
    ):
        tx.run("""
            MERGE (c:Chunk {
                id: $chunk_id,
                document_id: $document_id,
                start_page: $start_page,
                end_page: $end_page
            })
            WITH c
            MATCH (d:Document {id: $document_id})
            MERGE (d)-[:HAS_CHUNK]->(c)
        """,
        chunk_id=f"{document_id}_{start_page}_{end_page}",
        document_id=document_id,
        start_page=start_page,
        end_page=end_page
        )
    
    @staticmethod
    def _create_single_citation_edge(
        tx: Transaction,
        document_id: str,
        ref: CitationReference
    ):
        tx.run("""
            MATCH (source:Section {id: $source_id})
            MATCH (target:Section {id: $target_id})
            MERGE (source)-[r:CITES {
                type: $type,
                text: $text,
                confidence: $confidence,
                is_cross_chunk: true
            }]->(target)
        """,
        source_id=ref.source_block,
        target_id=ref.target_section,
        type=ref.reference_type,
        text=ref.text,
        confidence=ref.confidence
        )
    
    @staticmethod
    def _create_document_node(tx: Transaction, document_id: str):
        tx.run("""
            MERGE (d:Document {id: $document_id})
            SET d.processed_at = datetime()
        """, document_id=document_id)
    
    @staticmethod
    def _create_section_nodes_batch(tx: Transaction, document_id: str, sections: List[Section]):
        for section in sections:
            tx.run("""
                MERGE (s:Section {id: $section_id})
                SET s.title = $title,
                    s.page = $page,
                    s.level = $level,
                    s.document_id = $document_id
                WITH s
                MATCH (d:Document {id: $document_id})
                MERGE (d)-[:CONTAINS]->(s)
            """,
            section_id=section.id,
            title=section.title,
            page=section.page,
            level=section.level,
            document_id=document_id
        )
    
    @staticmethod
    def _create_citation_edges_batch(tx: Transaction, document_id: str, references: List[CitationReference]):
        for ref in references:
            tx.run("""
                MATCH (source:Section {id: $source_id})
                MATCH (target:Section {id: $target_id})
                MERGE (source)-[r:CITES {
                    type: $type, text: $text, confidence: $confidence}]->(target)
            """,
            source_id=ref.source_block,
            target_id=ref.target_section,
            type=ref.reference_type,
            text=ref.text,
            confidence=ref.confidence
        )
    
    def _create_citation_graph_result(self, document_id: str) -> CitationGraph:
        nodes = [
            {
                'id': node,
                'type': data.get('type'),
                'title': data.get('title'),
                'page': data.get('page')
            }
            for node, data in self.graph.nodes(data=True)
        ]
        
        edges = [
            {
                'source': u,
                'target': v,
                'type': data.get('type'),
                'text': data.get('text')
            }
            for u, v, data in self.graph.edges(data=True)
        ]
        
        return CitationGraph(
            document_id=document_id,
            nodes=nodes,
            edges=edges
        )
    
    def query_citation_graph_from_neo4j(
        self, 
        document_id: str, 
        page: int = 1, 
        page_size: int = 100
    ) -> Dict[str, Any]:
        if not self._driver:
            return {"nodes": [], "edges": []}
        
        with self._driver.session() as session:
            result = session.execute_read(
                self._query_paginated_graph, document_id, page, page_size
            )
        
        return result
    
    @staticmethod
    def _query_paginated_graph(
        tx: Transaction, 
        document_id: str, 
        page: int, 
        page_size: int
    ) -> Dict[str, Any]:
        skip = (page - 1) * page_size
        
        count_query = """
            MATCH (d:Document {id: $document_id})-[:CONTAINS]->(s:Section)
            USING INDEX s:Section(document_id)
            RETURN count(s) as total
        """
        
        total = tx.run(count_query, document_id=document_id).single()['total']
        
        nodes_query = """
            MATCH (d:Document {id: $document_id})-[:CONTAINS]->(s:Section)
            USING INDEX s:Section(document_id)
            RETURN s.id as id, s.title as title, s.page as page, s.level as level
            ORDER BY s.page
            SKIP $skip
            LIMIT $limit
        """
        
        nodes_result = tx.run(
            nodes_query, 
            document_id=document_id, 
            skip=skip, 
            limit=page_size
        )
        
        nodes = [dict(record) for record in nodes_result]
        
        if not nodes:
            return {
                "document_id": document_id,
                "nodes": [],
                "edges": [],
                "pagination": {
                    "page": page,
                    "page_size": page_size,
                    "total": total,
                    "total_pages": 0
                }
            }
        
        node_ids = [node['id'] for node in nodes]
        node_id_set = set(node_ids)
        
        min_page = min(node['page'] for node in nodes)
        max_page = max(node['page'] for node in nodes)
        
        edges_query = """
            MATCH (source:Section)-[r:CITES]->(target:Section)
            WHERE source.id IN $node_ids
              AND target.id IN $node_ids
              AND source.page >= $min_page
              AND source.page <= $max_page
            RETURN source.id as source, target.id as target, 
                   r.type as type, r.text as text, r.confidence as confidence
        """
        
        edges_result = tx.run(
            edges_query,
            node_ids=list(node_id_set),
            min_page=min_page,
            max_page=max_page
        )
        
        edges = [dict(record) for record in edges_result]
        
        return {
            "document_id": document_id,
            "nodes": nodes,
            "edges": edges,
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total": total,
                "total_pages": (total + page_size - 1) // page_size
            }
        }
    
    def _extract_sections(self, pdf_path: str, page_batch_size: int = 10) -> List[Section]:
        sections = []
        
        with pdfplumber.open(pdf_path) as pdf:
            total_pages = len(pdf.pages)
            
            for start_page in range(0, total_pages, page_batch_size):
                end_page = min(start_page + page_batch_size, total_pages)
                
                for page_num in range(start_page, end_page):
                    page = pdf.pages[page_num]
                    text = page.extract_text()
                    if not text:
                        continue
                    
                    lines = text.split('\n')
                    
                    for line in lines:
                        section_match = self._match_section_header(line)
                        if section_match:
                            level, title = section_match
                            sections.append(Section(
                                id=f"section-{uuid.uuid4().hex[:8]}",
                                title=title,
                                page=page_num + 1,
                                level=level,
                                content=''
                            ))
        
        return sections
    
    def _match_section_header(self, line: str) -> Optional[Tuple[int, str]]:
        patterns = [
            (r'^(\d+)\.\s+(.+)$', 1),
            (r'^(\d+\.\d+)\s+(.+)$', 2),
            (r'^(\d+\.\d+\.\d+)\s+(.+)$', 3),
            (r'^([IVX]+)\.\s+(.+)$', 1),
        ]
        
        for pattern, level in patterns:
            match = re.match(pattern, line.strip())
            if match:
                return level, match.group(2).strip()
        
        return None
    
    def _extract_references(self, pdf_path: str, sections: List[Section]) -> List[CitationReference]:
        references = []
        
        implicit_patterns = [
            r'(?:see|refer to|cf\.?|see also)\s+(?:Section|section|Sec\.?|sec\.?|§)\s*(\d+(?:\.\d+)*)',
            r'(?:as shown|described|discussed|noted)\s+in\s+(?:Section|section|Sec\.?|sec\.?|§)\s*(\d+(?:\.\d+)*)',
            r'(?:above|earlier|previous|preceding)\s+(?:Section|section)',
            r'(?:below|later|following|next)\s+(?:Section|section)',
            r'参见上文第\s*([一二三四五六七八九十\d]+)\s*[章节]',
            r'详见第\s*([一二三四五六七八九十\d]+)\s*[章节]',
        ]
        
        section_lookup = self._build_section_lookup(sections)
        
        with pdfplumber.open(pdf_path) as pdf:
            for page_num, page in enumerate(pdf.pages):
                text = page.extract_text()
                if not text:
                    continue
                
                current_section = self._find_current_section(sections, page_num + 1)
                if not current_section:
                    continue
                
                for pattern in implicit_patterns:
                    for match in re.finditer(pattern, text, re.IGNORECASE):
                        target_section = self._find_target_section_fast(section_lookup, match.group(0))
                        
                        if target_section:
                            references.append(CitationReference(
                                id=f"ref-{uuid.uuid4().hex[:8]}",
                                source_block=current_section.id,
                                target_section=target_section.id,
                                reference_type='implicit',
                                text=match.group(0),
                                confidence=self._calculate_confidence(match.group(0))
                            ))
        
        return references
    
    def _build_section_lookup(self, sections: List[Section]) -> Dict[str, Section]:
        lookup = {}
        
        for section in sections:
            lookup[section.title.lower()] = section
            
            num_match = re.match(r'^(\d+(?:\.\d+)*)', section.title)
            if num_match:
                lookup[num_match.group(1)] = section
        
        return lookup
    
    def _find_current_section(self, sections: List[Section], page: int) -> Optional[Section]:
        valid_sections = [s for s in sections if s.page <= page]
        if valid_sections:
            return max(valid_sections, key=lambda s: s.page)
        return None
    
    @lru_cache(maxsize=128)
    def _find_target_section_fast(self, section_lookup: Dict[str, Section], reference_text: str) -> Optional[Section]:
        number_match = re.search(r'(\d+(?:\.\d+)*)', reference_text)
        if number_match:
            section_num = number_match.group(1)
            if section_num in section_lookup:
                return section_lookup[section_num]
        
        ref_lower = reference_text.lower()
        for title, section in section_lookup.items():
            if title in ref_lower:
                return section
        
        if section_lookup:
            return next(iter(section_lookup.values()))
        
        return None
    
    def _calculate_confidence(self, reference_text: str) -> float:
        confidence = 0.5
        
        explicit_indicators = ['Section', 'section', 'Sec.', '§', '第', '节', '章']
        for indicator in explicit_indicators:
            if indicator in reference_text:
                confidence += 0.1
        
        if re.search(r'\d+', reference_text):
            confidence += 0.15
        
        if 'see' in reference_text.lower() or 'refer' in reference_text.lower():
            confidence += 0.1
        
        return min(confidence, 0.95)
    
    def get_incoming_references(self, section_id: str) -> List[Dict[str, Any]]:
        if section_id not in self.graph:
            return []
        
        incoming = self.graph.in_edges(section_id, data=True)
        return [
            {
                'source': u,
                'type': data.get('type'),
                'text': data.get('text'),
                'confidence': data.get('confidence')
            }
            for u, v, data in incoming
        ]
    
    def get_outgoing_references(self, section_id: str) -> List[Dict[str, Any]]:
        if section_id not in self.graph:
            return []
        
        outgoing = self.graph.out_edges(section_id, data=True)
        return [
            {
                'target': v,
                'type': data.get('type'),
                'text': data.get('text'),
                'confidence': data.get('confidence')
            }
            for u, v, data in outgoing
        ]
    
    def get_section_references_neo4j(self, section_id: str, direction: str = 'both') -> Dict[str, Any]:
        if not self._driver:
            return {"references": []}
        
        with self._driver.session() as session:
            if direction == 'incoming':
                result = session.execute_read(self._query_incoming_refs, section_id)
            elif direction == 'outgoing':
                result = session.execute_read(self._query_outgoing_refs, section_id)
            else:
                incoming = session.execute_read(self._query_incoming_refs, section_id)
                outgoing = session.execute_read(self._query_outgoing_refs, section_id)
                result = {**incoming, **outgoing}
        
        return result
    
    @staticmethod
    def _query_incoming_refs(tx: Transaction, section_id: str) -> Dict[str, Any]:
        result = tx.run("""
            MATCH (source:Section)-[r:CITES]->(target:Section {id: $section_id})
            RETURN source.id as id, source.title as title, r.type as type, r.text as text, r.confidence as confidence
            LIMIT 100
        """, section_id=section_id)
        
        return {"incoming": [dict(record) for record in result]}
    
    @staticmethod
    def _query_outgoing_refs(tx: Transaction, section_id: str) -> Dict[str, Any]:
        result = tx.run("""
            MATCH (source:Section {id: $section_id})-[r:CITES]->(target:Section)
            RETURN target.id as id, target.title as title, r.type as type, r.text as text, r.confidence as confidence
            LIMIT 100
        """, section_id=section_id)
        
        return {"outgoing": [dict(record) for record in result]}
    
    def close(self):
        if self._driver:
            self._driver.close()
