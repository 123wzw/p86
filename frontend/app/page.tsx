'use client';

import { useState } from 'react';
import DocumentEditor from '@/components/DocumentEditor';
import Sidebar from '@/components/Sidebar';
import Toolbar from '@/components/Toolbar';
import { useDocumentStore } from '@/lib/store';

export default function Home() {
  const { document, isLoading } = useDocumentStore();
  const [sidebarOpen, setSidebarOpen] = useState(true);

  return (
    <div className="h-screen flex flex-col bg-gray-100">
      <Toolbar />
      <div className="flex-1 flex overflow-hidden">
        <Sidebar isOpen={sidebarOpen} onClose={() => setSidebarOpen(false)} />
        <main className="flex-1 overflow-hidden">
          {document ? (
            <DocumentEditor />
          ) : (
            <div className="h-full flex items-center justify-center">
              <div className="text-center p-8 bg-white rounded-lg shadow-lg">
                <h1 className="text-2xl font-bold text-gray-800 mb-4">
                  Academic Document Review System
                </h1>
                <p className="text-gray-600 mb-6">
                  Upload a PDF document to start reviewing
                </p>
                <label className="cursor-pointer inline-flex items-center px-6 py-3 bg-primary-600 text-white rounded-lg hover:bg-primary-700 transition-colors">
                  <svg className="w-5 h-5 mr-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
                  </svg>
                  Upload PDF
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
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
