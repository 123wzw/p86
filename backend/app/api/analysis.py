from fastapi import APIRouter, HTTPException, Depends, BackgroundTasks
from sqlalchemy.orm import Session
import base64
from PIL import Image
import io

from app.core.database import get_db
from app.services.triton_client import TritonClient
from app.services.citation_tracker import CitationTracker
from app.schemas.document import (
    EquationRecognitionRequest,
    EquationRecognitionResponse,
    CitationGraph,
)

router = APIRouter()

@router.post("/equation/recognize")
async def recognize_equation(
    request: EquationRecognitionRequest,
    model: str = 'auto',
    enable_multi_line: bool = True
):
    try:
        image_data = base64.b64decode(request.image_data)
        image = Image.open(io.BytesIO(image_data)).convert('RGB')
        
        triton_client = TritonClient()
        result = await triton_client.recognize_equation(
            image,
            model=model,
            enable_multi_line=enable_multi_line
        )
        
        return {
            "latex": result['latex'],
            "confidence": result['confidence'],
            "model_used": result.get('model_used', 'unknown'),
            "lines_processed": result.get('lines_processed', 1)
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Equation recognition failed: {str(e)}")

@router.post("/layoutlmv3/infer")
async def layoutlmv3_inference(document_id: str, db: Session = Depends(get_db)):
    from app.models.document import Document as DocumentModel
    
    document = db.query(DocumentModel).filter(DocumentModel.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    try:
        triton_client = TritonClient()
        results = await triton_client.analyze_layout(document.file_path)
        
        return {
            "document_id": document_id,
            "results": results
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Layout analysis failed: {str(e)}")

@router.get("/citations/{document_id}")
async def get_citation_graph(
    document_id: str,
    page: int = 1,
    page_size: int = 100,
    use_neo4j: bool = False,
    db: Session = Depends(get_db)
):
    from app.models.document import Document as DocumentModel
    
    document = db.query(DocumentModel).filter(DocumentModel.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    try:
        if use_neo4j:
            tracker = CitationTracker(use_neo4j=True)
            result = tracker.query_citation_graph_from_neo4j(
                document_id, page, page_size
            )
            
            if result.get("nodes"):
                return result
        
        tracker = CitationTracker(use_neo4j=True)
        graph = await tracker.build_citation_graph(document.file_path, document_id)
        
        return {
            "document_id": document_id,
            "nodes": graph.nodes,
            "edges": graph.edges,
            "pagination": {
                "page": 1,
                "page_size": len(graph.nodes),
                "total": len(graph.nodes),
                "total_pages": 1
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Citation tracking failed: {str(e)}")

@router.post("/citations/track")
async def track_citations(document_id: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    from app.models.document import Document as DocumentModel
    
    document = db.query(DocumentModel).filter(DocumentModel.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    background_tasks.add_task(_build_citation_graph_task, document_id, document.file_path)
    
    return {"message": "Citation tracking started in background", "document_id": document_id}

async def _build_citation_graph_task(document_id: str, file_path: str):
    tracker = CitationTracker()
    await tracker.build_citation_graph(file_path)
