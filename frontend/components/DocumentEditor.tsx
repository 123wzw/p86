'use client';

import { useEffect, useRef, useState, useCallback } from 'react';
import { fabric } from 'fabric';
import * as pdfjsLib from 'pdfjs-dist';
import { useDocumentStore } from '@/lib/store';
import { useCollaboration } from '@/lib/useCollaboration';
import LayerControls from './LayerControls';
import PageNavigation from './PageNavigation';

pdfjsLib.GlobalWorkerOptions.workerSrc = `//cdnjs.cloudflare.com/ajax/libs/pdf.js/3.11.174/pdf.worker.min.js`;

interface LayerState {
  text: boolean;
  image: boolean;
  vector: boolean;
  layout: boolean;
}

export default function DocumentEditor() {
  const canvasRef = useRef<HTMLDivElement>(null);
  const fabricCanvasRef = useRef<fabric.Canvas | null>(null);
  const [currentPage, setCurrentPage] = useState(1);
  const [totalPages, setTotalPages] = useState(0);
  const [scale, setScale] = useState(1.5);
  const [layers, setLayers] = useState<LayerState>({
    text: true,
    image: true,
    vector: true,
    layout: true,
  });
  const { document, layoutAnalysis, updateLayoutBlock } = useDocumentStore();
  const { remoteCursors, sendCursorPosition } = useCollaboration();

  const renderPage = useCallback(async (pageNum: number) => {
    if (!document || !canvasRef.current) return;

    const pdf = await pdfjsLib.getDocument(document.url).promise;
    const page = await pdf.getPage(pageNum);
    const viewport = page.getViewport({ scale });

    const canvas = fabricCanvasRef.current;
    if (!canvas) return;

    canvas.setDimensions({
      width: viewport.width,
      height: viewport.height,
    });

    canvas.clear();

    const bgGroup = new fabric.Group([], { selectable: false, evented: false });
    canvas.add(bgGroup);

    const textGroup = new fabric.Group([], { selectable: false, evented: false });
    const imageGroup = new fabric.Group([], { selectable: false, evented: false });
    const vectorGroup = new fabric.Group([], { selectable: false, evented: false });

    if (layers.image || layers.vector) {
      const renderContext = {
        canvasContext: document.createElement('canvas').getContext('2d')!,
        viewport: viewport,
      };
      const tempCanvas = renderContext.canvasContext.canvas;
      tempCanvas.width = viewport.width;
      tempCanvas.height = viewport.height;

      await page.render({
        canvasContext: tempCanvas.getContext('2d')!,
        viewport: viewport,
      }).promise;

      fabric.Image.fromURL(tempCanvas.toDataURL(), (img) => {
        img.set({ selectable: false, evented: false });
        if (layers.image) {
          imageGroup.addWithUpdate(img);
        }
      });
    }

    if (layers.text) {
      const textContent = await page.getTextContent();
      textContent.items.forEach((item: any) => {
        const text = new fabric.Text(item.str, {
          left: item.transform[4] * scale,
          top: (viewport.height - item.transform[5] - item.height) * scale,
          fontSize: item.height * scale,
          fontFamily: 'sans-serif',
          fill: '#000000',
          selectable: false,
          evented: false,
        });
        textGroup.addWithUpdate(text);
      });
    }

    canvas.add(bgGroup, imageGroup, vectorGroup, textGroup);

    if (layers.layout && layoutAnalysis) {
      const pageLayout = layoutAnalysis.pages[pageNum - 1];
      if (pageLayout) {
        pageLayout.blocks.forEach((block: any, index: number) => {
          const rect = new fabric.Rect({
            left: block.bbox[0] * scale,
            top: block.bbox[1] * scale,
            width: (block.bbox[2] - block.bbox[0]) * scale,
            height: (block.bbox[3] - block.bbox[1]) * scale,
            fill: getBlockColor(block.type),
            stroke: getBlockStroke(block.type),
            strokeWidth: 2,
            opacity: 0.3,
            hasControls: true,
            hasBorders: true,
            lockRotation: true,
            data: { blockId: block.id, blockType: block.type, pageNum },
          });

          const label = new fabric.Text(block.type, {
            left: block.bbox[0] * scale + 5,
            top: block.bbox[1] * scale + 2,
            fontSize: 12,
            fill: getBlockStroke(block.type),
            backgroundColor: 'rgba(255,255,255,0.8)',
            selectable: false,
          });

          const group = new fabric.Group([rect, label], {
            data: { blockId: block.id, blockType: block.type, pageNum },
          });

          group.on('modified', () => {
            const newLeft = group.left! / scale;
            const newTop = group.top! / scale;
            const newWidth = group.width! * (group.scaleX || 1) / scale;
            const newHeight = group.height! * (group.scaleY || 1) / scale;

            updateLayoutBlock(block.id, {
              bbox: [newLeft, newTop, newLeft + newWidth, newTop + newHeight],
            });
          });

          canvas.add(group);
        });
      }
    }

    canvas.renderAll();
    setTotalPages(pdf.numPages);
  }, [document, scale, layers, layoutAnalysis, updateLayoutBlock]);

  const getBlockColor = (type: string): string => {
    const colors: Record<string, string> = {
      title: 'rgba(59, 130, 246, 0.3)',
      paragraph: 'rgba(34, 197, 94, 0.2)',
      equation: 'rgba(168, 85, 247, 0.3)',
      figure: 'rgba(249, 115, 22, 0.3)',
      table: 'rgba(236, 72, 153, 0.3)',
      reference: 'rgba(107, 114, 128, 0.3)',
    };
    return colors[type] || 'rgba(156, 163, 175, 0.3)';
  };

  const getBlockStroke = (type: string): string => {
    const colors: Record<string, string> = {
      title: '#3b82f6',
      paragraph: '#22c55e',
      equation: '#a855f7',
      figure: '#f97316',
      table: '#ec4899',
      reference: '#6b7280',
    };
    return colors[type] || '#9ca3af';
  };

  useEffect(() => {
    if (!canvasRef.current) return;

    const canvas = new fabric.Canvas(canvasRef.current, {
      selection: true,
      preserveObjectStacking: true,
    });
    fabricCanvasRef.current = canvas;

    return () => {
      canvas.dispose();
    };
  }, []);

  useEffect(() => {
    renderPage(currentPage);
  }, [currentPage, renderPage]);

  const handleMouseMove = (e: React.MouseEvent) => {
    const rect = canvasRef.current?.getBoundingClientRect();
    if (rect) {
      sendCursorPosition({
        x: e.clientX - rect.left,
        y: e.clientY - rect.top,
        page: currentPage,
      });
    }
  };

  return (
    <div className="h-full flex flex-col">
      <div className="bg-white border-b px-4 py-2 flex items-center justify-between">
        <PageNavigation
          currentPage={currentPage}
          totalPages={totalPages}
          onPageChange={setCurrentPage}
          scale={scale}
          onScaleChange={setScale}
        />
        <LayerControls layers={layers} onLayerChange={setLayers} />
      </div>

      <div
        className="flex-1 pdf-canvas-container relative"
        onMouseMove={handleMouseMove}
      >
        <div className="min-w-full min-h-full flex items-start justify-center p-8">
          <div className="shadow-2xl">
            <canvas ref={canvasRef} />
          </div>
        </div>

        {remoteCursors.map((cursor) => (
          cursor.page === currentPage && (
            <div
              key={cursor.userId}
              className="remote-cursor"
              style={{
                left: cursor.x,
                top: cursor.y,
                backgroundColor: cursor.color,
              }}
            >
              <span
                className="remote-cursor-label"
                style={{ backgroundColor: cursor.color }}
              >
                {cursor.userName}
              </span>
            </div>
          )
        ))}
      </div>
    </div>
  );
}
