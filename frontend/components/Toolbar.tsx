'use client';

import {
  FileUp,
  Save,
  Download,
  GitCompare,
  Users,
  MessageSquare,
  Merge,
  Scissors,
  HelpCircle,
} from 'lucide-react';
import { useDocumentStore } from '@/lib/store';
import { useState } from 'react';

export default function Toolbar() {
  const { document, mergeBlocks, splitBlock, isLoading } = useDocumentStore();
  const [showCollaborators, setShowCollaborators] = useState(false);
  const [selectedBlocks, setSelectedBlocks] = useState<string[]>([]);

  return (
    <header className="bg-white border-b shadow-sm">
      <div className="flex items-center justify-between px-6 py-3">
        <div className="flex items-center space-x-2">
          <h1 className="text-xl font-bold text-gray-800">
            Academic Review System
          </h1>
          {document && (
            <span className="ml-4 text-sm text-gray-500">
              {document.name}
            </span>
          )}
        </div>

        <div className="flex items-center space-x-1">
          <label className="p-2 rounded hover:bg-gray-100 cursor-pointer transition-colors">
            <FileUp className="w-5 h-5 text-gray-600" />
            <input
              type="file"
              accept=".pdf"
              className="hidden"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) {
                  useDocumentStore.getState().uploadDocument(file);
                }
              }}
            />
          </label>

          <button
            disabled={!document}
            className="p-2 rounded hover:bg-gray-100 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            <Save className="w-5 h-5 text-gray-600" />
          </button>

          <button
            disabled={!document}
            className="p-2 rounded hover:bg-gray-100 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
          >
            <Download className="w-5 h-5 text-gray-600" />
          </button>

          <div className="w-px h-6 bg-gray-300 mx-2" />

          <button
            disabled={!document || selectedBlocks.length < 2}
            onClick={() => mergeBlocks(selectedBlocks)}
            className="p-2 rounded hover:bg-gray-100 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            title="Merge Selected Blocks"
          >
            <Merge className="w-5 h-5 text-gray-600" />
          </button>

          <button
            disabled={!document || selectedBlocks.length !== 1}
            onClick={() => selectedBlocks[0] && splitBlock(selectedBlocks[0], 0.5)}
            className="p-2 rounded hover:bg-gray-100 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
            title="Split Block"
          >
            <Scissors className="w-5 h-5 text-gray-600" />
          </button>

          <div className="w-px h-6 bg-gray-300 mx-2" />

          <button
            onClick={() => setShowCollaborators(!showCollaborators)}
            className="p-2 rounded hover:bg-gray-100 transition-colors relative"
          >
            <Users className="w-5 h-5 text-gray-600" />
            <span className="absolute top-1 right-1 w-2 h-2 bg-green-500 rounded-full" />
          </button>

          <button className="p-2 rounded hover:bg-gray-100 transition-colors">
            <MessageSquare className="w-5 h-5 text-gray-600" />
          </button>

          <button className="p-2 rounded hover:bg-gray-100 transition-colors">
            <GitCompare className="w-5 h-5 text-gray-600" />
          </button>

          <div className="w-px h-6 bg-gray-300 mx-2" />

          <button className="p-2 rounded hover:bg-gray-100 transition-colors">
            <HelpCircle className="w-5 h-5 text-gray-600" />
          </button>
        </div>
      </div>

      {isLoading && (
        <div className="bg-blue-50 px-6 py-2">
          <div className="flex items-center">
            <div className="animate-spin w-4 h-4 border-2 border-blue-500 border-t-transparent rounded-full mr-2" />
            <span className="text-sm text-blue-700">Processing document...</span>
          </div>
        </div>
      )}
    </header>
  );
}
