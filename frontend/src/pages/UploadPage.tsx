import { useState, type DragEvent, type FormEvent } from "react";
import { FileUp, Loader2, Upload } from "lucide-react";
import { useNavigate, useParams } from "react-router-dom";
import { ApiClientError, uploadPaperWithProgress } from "../api/client";
import { AppShell } from "../components/layout/AppShell";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";

export function UploadPage() {
  const { workspaceId = "" } = useParams<{ workspaceId: string }>();
  const { token } = useAuth();
  const { showToast } = useToast();
  const navigate = useNavigate();

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [dragging, setDragging] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [progress, setProgress] = useState(0);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const pickFile = (file: File | null) => {
    setErrorMessage(null);
    if (!file) {
      setSelectedFile(null);
      return;
    }
    if (!file.name.toLowerCase().endsWith(".pdf")) {
      setErrorMessage("Only PDF files (.pdf) are supported.");
      return;
    }
    setSelectedFile(file);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragging(false);
    const file = e.dataTransfer.files?.[0] ?? null;
    pickFile(file);
  };

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!token || !selectedFile) return;
    setUploading(true);
    setProgress(0);
    setErrorMessage(null);

    try {
      const uploaded = await uploadPaperWithProgress(token, workspaceId, {
        file: selectedFile,
        title: title.trim() || undefined,
        onProgress: setProgress,
      });
      showToast(
        `Uploaded "${uploaded.title}". Tracking ingestion status...`,
        "success",
      );
      navigate(`/workspaces/${workspaceId}/papers/${uploaded.id}`);
    } catch (err) {
      const msg =
        err instanceof ApiClientError || err instanceof Error
          ? err.message
          : "Upload failed.";
      setErrorMessage(msg);
      showToast(msg, "error");
    } finally {
      setUploading(false);
    }
  };

  return (
    <AppShell
      title="Upload Research Paper"
      subtitle="Upload a readable PDF to extract page-indexed text, generate embeddings, and index in Qdrant."
    >
      <div className="mx-auto max-w-2xl rounded-2xl border border-slate-200 bg-white p-6 shadow-2xs sm:p-8">
        <form onSubmit={handleSubmit} className="space-y-6">
          <div
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={handleDrop}
            className={`rounded-2xl border-2 border-dashed p-8 text-center transition ${
              dragging
                ? "border-indigo-500 bg-indigo-50/50"
                : "border-slate-300 bg-slate-50/60"
            }`}
          >
            <FileUp className="mx-auto h-10 w-10 text-indigo-500" />
            <p className="mt-3 text-sm font-semibold text-slate-900">
              {selectedFile
                ? selectedFile.name
                : "Drag & drop a PDF file here, or browse"}
            </p>
            <p className="mt-1 text-xs text-slate-500">
              {selectedFile
                ? `${(selectedFile.size / (1024 * 1024)).toFixed(2)} MB`
                : "Supports readable, non-encrypted academic PDFs."}
            </p>

            <label
              htmlFor="pdf-file-input"
              className="mt-4 inline-flex cursor-pointer items-center gap-2 rounded-xl border border-slate-300 bg-white px-4 py-2 text-xs font-semibold text-slate-700 shadow-2xs hover:bg-slate-50"
            >
              <Upload className="h-3.5 w-3.5" />
              Choose PDF File
            </label>
            <input
              id="pdf-file-input"
              type="file"
              accept=".pdf,application/pdf"
              className="sr-only"
              onChange={(e) => pickFile(e.target.files?.[0] ?? null)}
            />
          </div>

          <div>
            <label
              htmlFor="paper-title-override"
              className="block text-xs font-semibold uppercase tracking-wider text-slate-600"
            >
              Paper Title (Optional)
            </label>
            <input
              id="paper-title-override"
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="Leave blank to extract title from PDF metadata"
              className="mt-1.5 w-full rounded-xl border border-slate-300 px-3.5 py-2.5 text-sm outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-500/20"
            />
          </div>

          {uploading && (
            <div aria-live="polite" className="space-y-1.5">
              <div className="flex justify-between text-xs font-medium text-slate-600">
                <span>Uploading PDF…</span>
                <span>{progress}%</span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
                <div
                  className="h-full bg-indigo-600 transition-all duration-200"
                  style={{ width: `${progress}%` }}
                />
              </div>
            </div>
          )}

          {errorMessage && (
            <div
              role="alert"
              className="rounded-xl border border-rose-200 bg-rose-50 px-4 py-3 text-xs font-medium text-rose-800"
            >
              {errorMessage}
            </div>
          )}

          <button
            type="submit"
            disabled={uploading || !selectedFile}
            className="inline-flex w-full items-center justify-center gap-2 rounded-xl bg-indigo-600 px-4 py-3 text-sm font-semibold text-white transition hover:bg-indigo-700 disabled:cursor-not-allowed disabled:opacity-60"
          >
            {uploading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Upload className="h-4 w-4" />
            )}
            {uploading ? "Uploading…" : "Upload & Start Ingestion"}
          </button>
        </form>
      </div>
    </AppShell>
  );
}
