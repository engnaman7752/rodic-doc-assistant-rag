import React, { useEffect, useRef, useState } from 'react';
import * as pdfjsLib from 'pdfjs-dist';
import pdfWorkerUrl from 'pdfjs-dist/build/pdf.worker.mjs?url';
import { ChevronLeft, ChevronRight, X, ZoomIn, ZoomOut, FileText } from 'lucide-react';
import { apiUrl } from '../api.js';

pdfjsLib.GlobalWorkerOptions.workerSrc = pdfWorkerUrl;

export default function PdfViewerModal({ citation, token, onClose }) {
  const canvasRef = useRef(null);
  const [pdfDoc, setPdfDoc] = useState(null);
  const [pageNum, setPageNum] = useState(citation?.pageNumber || 1);
  const [numPages, setNumPages] = useState(1);
  const [scale, setScale] = useState(1.25);
  const [pageSize, setPageSize] = useState({ width: 600, height: 840 });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    if (!citation) return;
    setPageNum(citation.pageNumber || 1);
    setLoading(true);
    setError('');
    let cancelled = false;

    const url = apiUrl(`/api/documents/${citation.documentId}/pdf?token=${encodeURIComponent(token)}`);
    const task = pdfjsLib.getDocument({ url });
    task.promise
      .then((doc) => {
        if (cancelled) return;
        setPdfDoc(doc);
        setNumPages(doc.numPages);
        setLoading(false);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err.message || 'Failed to load PDF');
        setLoading(false);
      });

    return () => {
      cancelled = true;
      task.destroy?.();
    };
  }, [citation?.documentId, token]);

  useEffect(() => {
    if (citation?.pageNumber) {
      setPageNum(citation.pageNumber);
    }
  }, [citation?.pageNumber, citation?.chunkId]);

  useEffect(() => {
    if (!pdfDoc || !canvasRef.current) return;
    let renderTask = null;
    let cancelled = false;

    pdfDoc.getPage(pageNum).then((page) => {
      if (cancelled) return;
      const viewport = page.getViewport({ scale });
      const canvas = canvasRef.current;
      const ctx = canvas.getContext('2d');
      canvas.width = viewport.width;
      canvas.height = viewport.height;
      setPageSize({ width: viewport.width, height: viewport.height });

      renderTask = page.render({ canvasContext: ctx, viewport });
      return renderTask.promise;
    }).catch(() => {});

    return () => {
      cancelled = true;
      renderTask?.cancel?.();
    };
  }, [pdfDoc, pageNum, scale]);

  if (!citation) return null;

  // Show bounding-box highlights only on the cited page
  const showHighlights = pageNum === citation.pageNumber && Array.isArray(citation.bboxes) && citation.bboxes.length > 0;

  // Merge/cluster bounding boxes slightly so OCR word boxes look clean
  const boxes = showHighlights ? citation.bboxes.slice(0, 120) : [];

  return (
    <div className="pdf-drawer" data-testid="pdf-viewer-drawer">
      <div className="pdf-drawer-header">
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, minWidth: 0 }}>
          <FileText size={16} />
          <div style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap', fontWeight: 600, fontSize: 13 }}>
            {citation.documentTitle}
          </div>
          {citation.isOcr && <span className="cite-badge-ocr">OCR</span>}
        </div>
        <button className="btn-secondary" style={{ padding: '4px 8px' }} onClick={onClose} title="Close PDF viewer">
          <X size={15} />
        </button>
      </div>

      <div className="pdf-drawer-controls">
        <button
          className="btn-secondary"
          disabled={pageNum <= 1}
          onClick={() => setPageNum((p) => Math.max(1, p - 1))}
        >
          <ChevronLeft size={14} /> Prev
        </button>
        <span style={{ padding: '0 6px' }}>
          Page <strong>{pageNum}</strong> / {numPages}
        </span>
        <button
          className="btn-secondary"
          disabled={pageNum >= numPages}
          onClick={() => setPageNum((p) => Math.min(numPages, p + 1))}
        >
          Next <ChevronRight size={14} />
        </button>
        <div style={{ flex: 1 }} />
        <button className="btn-secondary" onClick={() => setScale((s) => Math.max(0.7, Number((s - 0.15).toFixed(2))))}>
          <ZoomOut size={14} />
        </button>
        <span>{Math.round(scale * 100)}%</span>
        <button className="btn-secondary" onClick={() => setScale((s) => Math.min(2.2, Number((s + 0.15).toFixed(2))))}>
          <ZoomIn size={14} />
        </button>
      </div>

      {citation.snippet && (
        <div style={{ padding: '8px 14px', background: '#0f172a', borderBottom: '1px solid #334155', fontSize: 12, color: '#fde68a' }}>
          <strong>Highlighted passage (p. {citation.pageNumber}):</strong> {citation.snippet}
        </div>
      )}

      <div className="pdf-canvas-wrap">
        {loading && <div style={{ color: '#cbd5e1', padding: 20 }}>Loading PDF page...</div>}
        {error && <div style={{ color: '#fca5a5', padding: 20 }}>{error}</div>}
        {!loading && !error && (
          <div className="pdf-page-stage" style={{ width: pageSize.width, height: pageSize.height }}>
            <canvas ref={canvasRef} />
            {boxes.map((b, idx) => (
              <div
                key={idx}
                className="pdf-highlight-box"
                style={{
                  left: `${(b.xPct || 0) * 100}%`,
                  top: `${(b.yPct || 0) * 100}%`,
                  width: `${Math.max(0.01, b.wPct || 0.1) * 100}%`,
                  height: `${Math.max(0.012, b.hPct || 0.02) * 100}%`
                }}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
