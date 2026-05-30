import { create } from 'zustand';
import axios from 'axios';

interface Document {
  id: string;
  name: string;
  url: string;
  pages: number;
  uploadedAt: Date;
}

interface LayoutBlock {
  id: string;
  type: string;
  bbox: [number, number, number, number];
  page: number;
  content?: string;
}

interface LayoutAnalysis {
  documentId: string;
  pages: {
    pageNum: number;
    blocks: LayoutBlock[];
  }[];
}

interface ReviewComment {
  id: string;
  author: string;
  content: string;
  position: { page: number; x: number; y: number };
  createdAt: Date;
  resolved: boolean;
}

interface DocumentState {
  document: Document | null;
  layoutAnalysis: LayoutAnalysis | null;
  comments: ReviewComment[];
  isLoading: boolean;
  error: string | null;
  uploadDocument: (file: File) => Promise<void>;
  analyzeLayout: (documentId: string) => Promise<void>;
  updateLayoutBlock: (blockId: string, updates: Partial<LayoutBlock>) => void;
  mergeBlocks: (blockIds: string[]) => void;
  splitBlock: (blockId: string, splitPosition: number) => void;
  addComment: (comment: Omit<ReviewComment, 'id' | 'createdAt'>) => void;
  resolveComment: (commentId: string) => void;
  clearDocument: () => void;
}

export const useDocumentStore = create<DocumentState>((set, get) => ({
  document: null,
  layoutAnalysis: null,
  comments: [],
  isLoading: false,
  error: null,

  uploadDocument: async (file: File) => {
    set({ isLoading: true, error: null });
    try {
      const formData = new FormData();
      formData.append('file', file);

      const response = await axios.post('/api/documents/upload', formData, {
        headers: { 'Content-Type': 'multipart/form-data' },
      });

      set({
        document: {
          ...response.data,
          uploadedAt: new Date(response.data.uploadedAt),
        },
      });

      await get().analyzeLayout(response.data.id);
    } catch (error: any) {
      set({ error: error.message });
    } finally {
      set({ isLoading: false });
    }
  },

  analyzeLayout: async (documentId: string) => {
    set({ isLoading: true });
    try {
      const response = await axios.post(`/api/documents/${documentId}/analyze`);
      set({ layoutAnalysis: response.data });
    } catch (error: any) {
      set({ error: error.message });
    } finally {
      set({ isLoading: false });
    }
  },

  updateLayoutBlock: (blockId: string, updates: Partial<LayoutBlock>) => {
    set((state) => {
      if (!state.layoutAnalysis) return state;

      const newPages = state.layoutAnalysis.pages.map((page) => ({
        ...page,
        blocks: page.blocks.map((block) =>
          block.id === blockId ? { ...block, ...updates } : block
        ),
      }));

      return {
        layoutAnalysis: { ...state.layoutAnalysis, pages: newPages },
      };
    });
  },

  mergeBlocks: (blockIds: string[]) => {
    set((state) => {
      if (!state.layoutAnalysis) return state;

      const allBlocks = state.layoutAnalysis.pages.flatMap((p) => p.blocks);
      const blocksToMerge = allBlocks.filter((b) => blockIds.includes(b.id));

      if (blocksToMerge.length < 2) return state;

      const minX = Math.min(...blocksToMerge.map((b) => b.bbox[0]));
      const minY = Math.min(...blocksToMerge.map((b) => b.bbox[1]));
      const maxX = Math.max(...blocksToMerge.map((b) => b.bbox[2]));
      const maxY = Math.max(...blocksToMerge.map((b) => b.bbox[3]));

      const mergedBlock: LayoutBlock = {
        id: `merged-${Date.now()}`,
        type: blocksToMerge[0].type,
        bbox: [minX, minY, maxX, maxY],
        page: blocksToMerge[0].page,
        content: blocksToMerge.map((b) => b.content).join('\n'),
      };

      const newPages = state.layoutAnalysis.pages.map((page) => ({
        ...page,
        blocks: [
          ...page.blocks.filter((b) => !blockIds.includes(b.id)),
          ...(page.pageNum === mergedBlock.page ? [mergedBlock] : []),
        ],
      }));

      return {
        layoutAnalysis: { ...state.layoutAnalysis, pages: newPages },
      };
    });
  },

  splitBlock: (blockId: string, splitPosition: number) => {
    set((state) => {
      if (!state.layoutAnalysis) return state;

      const page = state.layoutAnalysis.pages.find((p) =>
        p.blocks.some((b) => b.id === blockId)
      );
      const block = page?.blocks.find((b) => b.id === blockId);

      if (!block || !page) return state;

      const midY = block.bbox[1] + (block.bbox[3] - block.bbox[1]) * splitPosition;

      const block1: LayoutBlock = {
        id: `${blockId}-1`,
        type: block.type,
        bbox: [block.bbox[0], block.bbox[1], block.bbox[2], midY],
        page: block.page,
      };

      const block2: LayoutBlock = {
        id: `${blockId}-2`,
        type: block.type,
        bbox: [block.bbox[0], midY, block.bbox[2], block.bbox[3]],
        page: block.page,
      };

      const newPages = state.layoutAnalysis.pages.map((p) =>
        p.pageNum === page.pageNum
          ? {
              ...p,
              blocks: [...p.blocks.filter((b) => b.id !== blockId), block1, block2],
            }
          : p
      );

      return {
        layoutAnalysis: { ...state.layoutAnalysis, pages: newPages },
      };
    });
  },

  addComment: (comment) => {
    set((state) => ({
      comments: [
        ...state.comments,
        {
          ...comment,
          id: `comment-${Date.now()}`,
          createdAt: new Date(),
        },
      ],
    }));
  },

  resolveComment: (commentId: string) => {
    set((state) => ({
      comments: state.comments.map((c) =>
        c.id === commentId ? { ...c, resolved: true } : c
      ),
    }));
  },

  clearDocument: () => {
    set({
      document: null,
      layoutAnalysis: null,
      comments: [],
      error: null,
    });
  },
}));
