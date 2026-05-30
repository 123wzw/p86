from fastapi import APIRouter, UploadFile, File, Depends, HTTPException
from sqlalchemy.orm import Session
import os
import uuid
import aiofiles
import fitz

from app.core.database import get_db
from app.core.config import settings
from app.models.document import Document as DocumentModel
from app.schemas.document import DocumentUploadResponse
from app.services.document_parser import DocumentParser

router = APIRouter()

@router.post("/upload", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db)
):
    if not file.filename.endswith('.pdf'):
        raise HTTPException(status_code=400, detail="Only PDF files are allowed")
    
    file_id = str(uuid.uuid4())
    file_path = os.path.join(settings.UPLOAD_DIR, f"{file_id}.pdf")
    
    async with aiofiles.open(file_path, 'wb') as out_file:
        content = await file.read()
        await out_file.write(content)
    
    try:
        pdf_document = fitz.open(file_path)
        num_pages = len(pdf_document)
        pdf_document.close()
    except Exception as e:
        os.remove(file_path)
        raise HTTPException(status_code=400, detail=f"Invalid PDF file: {str(e)}")
    
    document = DocumentModel(
        id=file_id,
        name=file.filename,
        file_path=file_path,
        pages=num_pages,
        status="uploaded"
    )
    
    db.add(document)
    db.commit()
    db.refresh(document)
    
    return DocumentUploadResponse(
        id=document.id,
        name=document.name,
        pages=document.pages,
        url=f"/uploads/{file_id}.pdf",
        uploaded_at=document.uploaded_at
    )

@router.get("/{document_id}")
def get_document(document_id: str, db: Session = Depends(get_db)):
    document = db.query(DocumentModel).filter(DocumentModel.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    return {
        "id": document.id,
        "name": document.name,
        "pages": document.pages,
        "status": document.status,
        "url": f"/uploads/{document_id}.pdf",
        "uploaded_at": document.uploaded_at
    }

@router.post("/{document_id}/analyze")
async def analyze_document(
    document_id: str,
    db: Session = Depends(get_db)
):
    document = db.query(DocumentModel).filter(DocumentModel.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    parser = DocumentParser(document.file_path)
    
    try:
        result = await parser.analyze_layout()
        
        document.status = "analyzed"
        db.commit()
        
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Analysis failed: {str(e)}")

@router.get("/")
def list_documents(skip: int = 0, limit: int = 100, db: Session = Depends(get_db)):
    documents = db.query(DocumentModel).offset(skip).limit(limit).all()
    return [
        {
            "id": doc.id,
            "name": doc.name,
            "pages": doc.pages,
            "status": doc.status,
            "uploaded_at": doc.uploaded_at
        }
        for doc in documents
    ]

@router.delete("/{document_id}")
def delete_document(document_id: str, db: Session = Depends(get_db)):
    document = db.query(DocumentModel).filter(DocumentModel.id == document_id).first()
    if not document:
        raise HTTPException(status_code=404, detail="Document not found")
    
    if os.path.exists(document.file_path):
        os.remove(document.file_path)
    
    db.delete(document)
    db.commit()
    
    return {"message": "Document deleted successfully"}
