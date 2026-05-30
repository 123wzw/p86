from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session
from docx import Document as DocxDocument
from docx.shared import Pt, RGBColor
from docx.enum.text import WD_COLOR_INDEX
import os
import tempfile
from datetime import datetime

from app.core.database import get_db
from app.core.config import settings
from app.models.document import Document as DocumentModel, Review
from app.services.document_parser import DocumentParser
from app.services.version_control import VersionController

router = APIRouter()

@router.post("/documents/{document_id}/docx")
async def export_to_docx(
    document_id: str,
    include_revisions: bool = True,
    db: Session = Depends(get_db)
):
    document = db.query(DocumentModel).filter(DocumentModel.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    pdf_path = document.file_path
    if not os.path.exists(pdf_path):
        raise HTTPException(status_code=404, detail="PDF file not found")
    
    try:
        parser = DocumentParser(pdf_path)
        extracted_text = parser.extract_text_with_layout()
        
        output_path = os.path.join(settings.UPLOAD_DIR, f"{document_id}_exported.docx")
        
        doc = DocxDocument()
        
        style = doc.styles['Normal']
        style.font.name = 'Times New Roman'
        style.font.size = Pt(12)
        
        for page in extracted_text['pages']:
            doc.add_heading(f"Page {page['page_num']}", level=2)
            
            if page['text']:
                p = doc.add_paragraph()
                
                if include_revisions:
                    run = p.add_run(page['text'])
                    run.font.size = Pt(12)
                else:
                    p.add_run(page['text'])
            
            doc.add_page_break()
        
        comments = db.query(Review).filter(
            Review.document_id == document_id,
            Review.resolved == False
        ).all()
        
        if comments:
            doc.add_heading("Review Comments", level=1)
            for comment in comments:
                p = doc.add_paragraph()
                author_run = p.add_run(f"{comment.author}: ")
                author_run.bold = True
                author_run.font.color.rgb = RGBColor(0, 51, 102)
                p.add_run(comment.content)
                p.add_run(f" (Page {comment.page})").italic = True
        
        doc.save(output_path)
        
        return FileResponse(
            output_path,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            filename=f"{document.name.replace('.pdf', '')}_reviewed.docx"
        )
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Export failed: {str(e)}")

@router.get("/documents/{document_id}/diff")
def get_version_diff(
    document_id: str,
    version_a: int = None,
    version_b: int = None,
    db: Session = Depends(get_db)
):
    document = db.query(DocumentModel).filter(DocumentModel.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    try:
        controller = VersionController()
        diff_result = controller.compare_versions(
            document_id,
            version_a,
            version_b
        )
        
        return diff_result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Diff generation failed: {str(e)}")

@router.get("/documents/{document_id}/versions")
def list_versions(document_id: str, db: Session = Depends(get_db)):
    document = db.query(DocumentModel).filter(DocumentModel.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    versions = sorted(document.versions, key=lambda v: v.version_number, reverse=True)
    
    return [
        {
            "id": v.id,
            "version_number": v.version_number,
            "description": v.description,
            "created_by": v.created_by,
            "created_at": v.created_at,
            "content_hash": v.content_hash
        }
        for v in versions
    ]
