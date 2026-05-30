import { useEffect, useRef, useCallback, useState } from 'react';
import { io, Socket } from 'socket.io-client';

interface CursorPosition {
  x: number;
  y: number;
  page: number;
}

interface RemoteCursor {
  userId: string;
  userName: string;
  color: string;
  x: number;
  y: number;
  page: number;
}

interface OTAction {
  type: 'insert' | 'delete' | 'update';
  position: number;
  text?: string;
  length?: number;
  timestamp: number;
  userId: string;
}

interface CollaborationState {
  connected: boolean;
  users: string[];
  remoteCursors: RemoteCursor[];
}

const USER_COLORS = [
  '#ef4444', '#f97316', '#eab308', '#22c55e', '#06b6d4',
  '#3b82f6', '#8b5cf6', '#ec4899', '#14b8a6', '#84cc16',
];

export function useCollaboration(documentId?: string, userId?: string) {
  const socketRef = useRef<Socket | null>(null);
  const [state, setState] = useState<CollaborationState>({
    connected: false,
    users: [],
    remoteCursors: [],
  });
  const [operations, setOperations] = useState<OTAction[]>([]);
  const lastSyncRef = useRef<number>(0);

  const connect = useCallback(() => {
    if (socketRef.current?.connected) return;

    const socket = io(process.env.NEXT_PUBLIC_WS_URL || 'ws://localhost:8000', {
      query: { documentId, userId },
    });

    socket.on('connect', () => {
      setState((prev) => ({ ...prev, connected: true }));
      socket.emit('join-document', { documentId, userId });
    });

    socket.on('disconnect', () => {
      setState((prev) => ({ ...prev, connected: false }));
    });

    socket.on('user-joined', (data) => {
      setState((prev) => ({
        ...prev,
        users: [...new Set([...prev.users, data.userId])],
      }));
    });

    socket.on('user-left', (data) => {
      setState((prev) => ({
        ...prev,
        users: prev.users.filter((u) => u !== data.userId),
        remoteCursors: prev.remoteCursors.filter((c) => c.userId !== data.userId),
      }));
    });

    socket.on('cursor-update', (data: RemoteCursor) => {
      setState((prev) => ({
        ...prev,
        remoteCursors: prev.remoteCursors
          .filter((c) => c.userId !== data.userId)
          .concat(data),
      }));
    });

    socket.on('operation', (op: OTAction) => {
      handleRemoteOperation(op);
    });

    socket.on('document-sync', (data: { operations: OTAction[]; version: number }) => {
      setOperations(data.operations);
      lastSyncRef.current = data.version;
    });

    socketRef.current = socket;
  }, [documentId, userId]);

  const disconnect = useCallback(() => {
    if (socketRef.current) {
      socketRef.current.disconnect();
      socketRef.current = null;
      setState({ connected: false, users: [], remoteCursors: [] });
    }
  }, []);

  const sendCursorPosition = useCallback((position: CursorPosition) => {
    if (!socketRef.current?.connected) return;

    const color = USER_COLORS[Math.abs((userId || '').charCodeAt(0)) % USER_COLORS.length];

    socketRef.current.emit('cursor-update', {
      userId,
      ...position,
      color,
    });
  }, [userId]);

  const transformOperation = useCallback(
    (op1: OTAction, op2: OTAction): OTAction => {
      if (op1.type === 'insert' && op2.type === 'insert') {
        if (op1.position < op2.position) {
          return op2;
        }
        return { ...op2, position: op2.position + (op1.text?.length || 0) };
      }

      if (op1.type === 'delete' && op2.type === 'insert') {
        if (op1.position >= op2.position) {
          return op2;
        }
        return { ...op2, position: Math.max(0, op2.position - (op1.length || 0)) };
      }

      if (op1.type === 'insert' && op2.type === 'delete') {
        if (op1.position <= op2.position) {
          return { ...op2, position: op2.position + (op1.text?.length || 0) };
        }
        if (op1.position >= op2.position + (op2.length || 0)) {
          return op2;
        }
        return {
          ...op2,
          length: (op2.length || 0) + (op1.text?.length || 0),
        };
      }

      if (op1.type === 'delete' && op2.type === 'delete') {
        if (op1.position + (op1.length || 0) <= op2.position) {
          return op2;
        }
        if (op2.position + (op2.length || 0) <= op1.position) {
          return { ...op2, position: op2.position - (op1.length || 0) };
        }

        const overlapStart = Math.max(op1.position, op2.position);
        const overlapEnd = Math.min(
          op1.position + (op1.length || 0),
          op2.position + (op2.length || 0)
        );
        const overlap = overlapEnd - overlapStart;

        if (op1.position <= op2.position) {
          return {
            ...op2,
            position: op1.position,
            length: Math.max(0, (op2.length || 0) - overlap),
          };
        }
        return {
          ...op2,
          length: Math.max(0, (op2.length || 0) - overlap),
        };
      }

      return op2;
    },
    []
  );

  const handleRemoteOperation = useCallback(
    (remoteOp: OTAction) => {
      setOperations((prev) => {
        const localOps = prev.filter((op) => op.timestamp > lastSyncRef.current);
        let transformedOp = remoteOp;

        for (const localOp of localOps) {
          transformedOp = transformOperation(localOp, transformedOp);
        }

        return [...prev, transformedOp];
      });

      lastSyncRef.current = Math.max(lastSyncRef.current, remoteOp.timestamp);
    },
    [transformOperation]
  );

  const sendOperation = useCallback(
    (op: Omit<OTAction, 'timestamp' | 'userId'>) => {
      if (!socketRef.current?.connected) return;

      const fullOp: OTAction = {
        ...op,
        timestamp: Date.now(),
        userId: userId || 'anonymous',
      };

      setOperations((prev) => [...prev, fullOp]);
      socketRef.current.emit('operation', fullOp);
    },
    [userId]
  );

  useEffect(() => {
    if (documentId) {
      connect();
    }
    return () => disconnect();
  }, [documentId, connect, disconnect]);

  return {
    connected: state.connected,
    users: state.users,
    remoteCursors: state.remoteCursors,
    operations,
    sendCursorPosition,
    sendOperation,
    connect,
    disconnect,
  };
}
