from pydantic import BaseModel
from typing import List, Optional, Dict, Any
from datetime import datetime

class BBox(BaseModel):
    x0: float
    y0: float
    x1: float
    y1: float

class TextBlock(BaseModel):
    id: str
    type: str
    bbox: List[float]
    text: str
    confidence: Optional[float] = None
    page: int

class LayoutBlock(BaseModel):
    id: str
    type: str
    bbox: List[float]
    content: Optional[str] = None
    confidence: float = 1.0

class PageLayout(BaseModel):
    page_num: int
    width: float
    height: float
    blocks: List[LayoutBlock]

class LayoutAnalysisResult(BaseModel):
    document_id: str
    pages: List[PageLayout]

class DocumentBase(BaseModel):
    name: str
    pages: int

class DocumentCreate(DocumentBase):
    pass

class Document(DocumentBase):
    id: str
    file_path: str
    url: str
    uploaded_at: datetime
    status: str
    
    class Config:
        from_attributes = True

class DocumentUploadResponse(BaseModel):
    id: str
    name: str
    pages: int
    url: str
    uploaded_at: datetime

class EquationRecognitionRequest(BaseModel):
    image_data: str

class EquationRecognitionResponse(BaseModel):
    latex: str
    confidence: float

class CitationReference(BaseModel):
    id: str
    source_block: str
    target_section: str
    reference_type: str
    text: str
    confidence: float

class CitationGraph(BaseModel):
    document_id: str
    nodes: List[Dict[str, Any]]
    edges: List[Dict[str, Any]]
