import socketio
from typing import Dict, Set, List
from datetime import datetime
import json

from app.core.database import SessionLocal
from app.models.document import CollaborationSession

sio = socketio.AsyncServer(cors_allowed_origins="*", async_mode="asgi")

document_rooms: Dict[str, Set[str]] = {}
user_cursors: Dict[str, Dict] = {}
document_operations: Dict[str, List[Dict]] = {}

@sio.event
async def connect(sid, environ):
    print(f"Client connected: {sid}")

@sio.event
async def disconnect(sid):
    print(f"Client disconnected: {sid}")
    
    for doc_id, users in document_rooms.items():
        if sid in users:
            users.remove(sid)
            
            user_info = user_cursors.pop(sid, None)
            if user_info:
                await sio.emit(
                    'user-left',
                    {'userId': user_info.get('userId'), 'userName': user_info.get('userName')},
                    room=doc_id
                )
    
    db = SessionLocal()
    db.query(CollaborationSession).filter(
        CollaborationSession.user_id == sid,
        CollaborationSession.is_active == True
    ).update({
        'is_active': False,
        'disconnected_at': datetime.utcnow()
    })
    db.commit()
    db.close()

@sio.event
async def join_document(sid, data):
    document_id = data.get('documentId')
    user_id = data.get('userId', sid)
    user_name = data.get('userName', 'Anonymous')
    
    if document_id not in document_rooms:
        document_rooms[document_id] = set()
    
    document_rooms[document_id].add(sid)
    sio.enter_room(sid, document_id)
    
    user_cursors[sid] = {
        'userId': user_id,
        'userName': user_name,
        'documentId': document_id,
        'x': 0,
        'y': 0,
        'page': 1,
        'color': data.get('color', '#3b82f6')
    }
    
    db = SessionLocal()
    session = CollaborationSession(
        document_id=document_id,
        user_id=user_id,
        user_name=user_name,
        is_active=True
    )
    db.add(session)
    db.commit()
    db.close()
    
    await sio.emit(
        'user-joined',
        {'userId': user_id, 'userName': user_name},
        room=document_id,
        skip_sid=sid
    )
    
    current_users = [
        user_cursors.get(u, {}).get('userId')
        for u in document_rooms.get(document_id, set())
        if u in user_cursors
    ]
    
    await sio.emit(
        'document-sync',
        {
            'operations': document_operations.get(document_id, []),
            'version': len(document_operations.get(document_id, [])),
            'users': current_users
        },
        to=sid
    )

@sio.event
async def cursor_update(sid, data):
    if sid not in user_cursors:
        return
    
    user_info = user_cursors[sid]
    user_info.update({
        'x': data.get('x', 0),
        'y': data.get('y', 0),
        'page': data.get('page', 1)
    })
    
    document_id = user_info.get('documentId')
    if document_id:
        await sio.emit(
            'cursor-update',
            user_info,
            room=document_id,
            skip_sid=sid
        )

@sio.event
async def operation(sid, data):
    if sid not in user_cursors:
        return
    
    user_info = user_cursors[sid]
    document_id = user_info.get('documentId')
    
    if not document_id:
        return
    
    operation = {
        **data,
        'userId': user_info.get('userId'),
        'timestamp': data.get('timestamp', datetime.utcnow().isoformat())
    }
    
    if document_id not in document_operations:
        document_operations[document_id] = []
    
    document_operations[document_id].append(operation)
    
    await sio.emit(
        'operation',
        operation,
        room=document_id,
        skip_sid=sid
    )

@sio.event
async def selection(sid, data):
    if sid not in user_cursors:
        return
    
    user_info = user_cursors[sid]
    document_id = user_info.get('documentId')
    
    if document_id:
        await sio.emit(
            'selection',
            {
                'userId': user_info.get('userId'),
                'selection': data.get('selection'),
                'page': data.get('page')
            },
            room=document_id,
            skip_sid=sid
        )

@sio.event
async def comment(sid, data):
    if sid not in user_cursors:
        return
    
    user_info = user_cursors[sid]
    document_id = user_info.get('documentId')
    
    if document_id:
        comment_data = {
            **data,
            'author': user_info.get('userName'),
            'userId': user_info.get('userId'),
            'createdAt': datetime.utcnow().isoformat()
        }
        
        await sio.emit(
            'comment',
            comment_data,
            room=document_id
        )

async def broadcast_to_document(document_id: str, event: str, data: dict):
    if document_id in document_rooms:
        await sio.emit(event, data, room=document_id)

def get_active_users(document_id: str) -> List[Dict]:
    users = []
    for sid in document_rooms.get(document_id, set()):
        if sid in user_cursors:
            users.append(user_cursors[sid])
    return users
