'use client';

import {
  X,
  BookOpen,
  MessageSquare,
  GitBranch,
  FileText,
  ChevronRight,
} from 'lucide-react';
import { useDocumentStore } from '@/lib/store';
import { useMemo } from 'react';

interface SidebarProps {
  isOpen: boolean;
  onClose: () => void;
}

type TabType = 'outline' | 'comments' | 'references' | 'history';

export default function Sidebar({ isOpen, onClose }: SidebarProps) {
  const { layoutAnalysis, comments } = useDocumentStore();
  const [activeTab, setActiveTab] = useState<TabType>('outline');

  const tabs = [
    { id: 'outline' as TabType, label: 'Outline', icon: BookOpen },
    { id: 'comments' as TabType, label: 'Comments', icon: MessageSquare },
    { id: 'references' as TabType, label: 'References', icon: GitBranch },
    { id: 'history' as TabType, label: 'History', icon: FileText },
  ];

  const outline = useMemo(() => {
    if (!layoutAnalysis) return [];

    const titles: { level: number; text: string; page: number }[] = [];
    layoutAnalysis.pages.forEach((page) => {
      page.blocks.forEach((block) => {
        if (block.type === 'title') {
          titles.push({
            level: 1,
            text: block.content || 'Untitled',
            page: page.pageNum,
          });
        }
      });
    });
    return titles;
  }, [layoutAnalysis]);

  if (!isOpen) return null;

  return (
    <aside className="w-80 bg-white border-r flex flex-col">
      <div className="flex items-center justify-between p-4 border-b">
        <h2 className="font-semibold text-gray-800">Document Panel</h2>
        <button
          onClick={onClose}
          className="p-1 rounded hover:bg-gray-100"
        >
          <X className="w-5 h-5" />
        </button>
      </div>

      <div className="flex border-b">
        {tabs.map((tab) => {
          const Icon = tab.icon;
          return (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`flex-1 p-2 flex flex-col items-center text-xs ${
                activeTab === tab.id
                  ? 'text-primary-600 border-b-2 border-primary-600'
                  : 'text-gray-500 hover:text-gray-700'
              }`}
            >
              <Icon className="w-5 h-5 mb-1" />
              {tab.label}
            </button>
          );
        })}
      </div>

      <div className="flex-1 overflow-y-auto p-4">
        {activeTab === 'outline' && (
          <div className="space-y-1">
            {outline.length === 0 ? (
              <p className="text-sm text-gray-500">No outline available</p>
            ) : (
              outline.map((item, index) => (
                <button
                  key={index}
                  className="w-full text-left px-2 py-1.5 rounded hover:bg-gray-100 flex items-center text-sm"
                >
                  <ChevronRight
                    className={`w-4 h-4 mr-1 text-gray-400 ${
                      item.level > 1 ? 'ml-4' : ''
                    }`}
                  />
                  <span className="flex-1 truncate">{item.text}</span>
                  <span className="text-xs text-gray-400 ml-2">
                    p.{item.page}
                  </span>
                </button>
              ))
            )}
          </div>
        )}

        {activeTab === 'comments' && (
          <div className="space-y-3">
            {comments.length === 0 ? (
              <p className="text-sm text-gray-500">No comments yet</p>
            ) : (
              comments.map((comment) => (
                <div
                  key={comment.id}
                  className={`p-3 rounded-lg border ${
                    comment.resolved
                      ? 'bg-gray-50 border-gray-200'
                      : 'bg-yellow-50 border-yellow-200'
                  }`}
                >
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-sm font-medium text-gray-700">
                      {comment.author}
                    </span>
                    <span className="text-xs text-gray-400">
                      p.{comment.position.page}
                    </span>
                  </div>
                  <p className="text-sm text-gray-600">{comment.content}</p>
                </div>
              ))
            )}
          </div>
        )}

        {activeTab === 'references' && (
          <div className="space-y-2">
            <p className="text-sm text-gray-500">
              Citation graph analysis will appear here
            </p>
            <div className="mt-4 p-4 bg-gray-50 rounded-lg">
              <p className="text-xs text-gray-500 text-center">
                Reference Network
              </p>
              <div className="mt-2 flex justify-center">
                <div className="w-24 h-24 border-2 border-dashed border-gray-300 rounded-lg flex items-center justify-center">
                  <GitBranch className="w-8 h-8 text-gray-300" />
                </div>
              </div>
            </div>
          </div>
        )}

        {activeTab === 'history' && (
          <div className="space-y-2">
            <p className="text-sm text-gray-500">Version history</p>
            <div className="mt-2 space-y-2">
              {[1, 2, 3].map((v) => (
                <div
                  key={v}
                  className="p-3 rounded-lg border border-gray-200 hover:bg-gray-50 cursor-pointer"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-medium">Version {v}</span>
                    <span className="text-xs text-gray-400">
                      {v === 1 ? 'Just now' : `${v}h ago`}
                    </span>
                  </div>
                  <p className="text-xs text-gray-500 mt-1">
                    {v === 1 ? 'Layout analysis completed' : 'Minor edits'}
                  </p>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </aside>
  );
}

function useState<T>(initial: T): [T, (v: T) => void] {
  const [value, setValue] = React.useState(initial);
  return [value, setValue];
}

import * as React from 'react';
