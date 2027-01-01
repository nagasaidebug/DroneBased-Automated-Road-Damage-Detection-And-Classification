export default function EmailPreviewModal({ html, onClose }) {
  if (!html) return null;
  return (
    <div
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
      className="fixed inset-0 z-50 bg-slate-900/60 backdrop-blur-sm flex items-center justify-center p-3 sm:p-6"
    >
      <div className="bg-white rounded-2xl shadow-2xl w-full max-w-3xl max-h-[90vh] flex flex-col overflow-hidden border border-slate-200">
        <div className="flex items-center justify-between gap-3 px-4 sm:px-5 py-3.5 border-b border-slate-200">
          <h3 className="text-sm sm:text-base font-bold text-navy-dark">
            Official Email Preview (HTML + Inline Image)
          </h3>
          <button type="button" className="btn btn-sm btn-outline" onClick={onClose}>
            Close
          </button>
        </div>
        <iframe
          title="Email Preview"
          srcDoc={html}
          sandbox=""
          className="w-full h-[70vh] border-0 bg-slate-100"
        />
      </div>
    </div>
  );
}
