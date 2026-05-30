'use client';

import { Eye, EyeOff } from 'lucide-react';

interface LayerState {
  text: boolean;
  image: boolean;
  vector: boolean;
  layout: boolean;
}

interface LayerControlsProps {
  layers: LayerState;
  onLayerChange: (layers: LayerState) => void;
}

export default function LayerControls({ layers, onLayerChange }: LayerControlsProps) {
  const toggleLayer = (layer: keyof LayerState) => {
    onLayerChange({ ...layers, [layer]: !layers[layer] });
  };

  const layerLabels: Record<keyof LayerState, string> = {
    text: 'Text Layer',
    image: 'Image Layer',
    vector: 'Vector Layer',
    layout: 'Layout Analysis',
  };

  return (
    <div className="layer-controls bg-white rounded-lg shadow-lg p-3">
      <h3 className="text-sm font-semibold text-gray-700 mb-2">Layers</h3>
      <div className="space-y-2">
        {(Object.keys(layers) as Array<keyof LayerState>).map((layer) => (
          <button
            key={layer}
            onClick={() => toggleLayer(layer)}
            className={`flex items-center w-full px-2 py-1.5 rounded text-sm transition-colors ${
              layers[layer]
                ? 'bg-primary-50 text-primary-700'
                : 'text-gray-500 hover:bg-gray-100'
            }`}
          >
            {layers[layer] ? (
              <Eye className="w-4 h-4 mr-2" />
            ) : (
              <EyeOff className="w-4 h-4 mr-2" />
            )}
            {layerLabels[layer]}
          </button>
        ))}
      </div>
    </div>
  );
}
