import { useEffect, useRef, useState, type DragEvent, type FormEvent } from "react";
import { useSearchParams } from "react-router";
import { FolderPlus, Folder as FolderIcon, Search, Sparkles, Upload } from "lucide-react";
import { api, ApiError, uploadFile, type AssetPage, type Folder, type MediaKind, type TagCount } from "../api";
import { AssetDetail } from "../components/AssetDetail";
import { AssetThumb } from "../components/AssetThumb";
import { ImageGenerator } from "../components/ImageGenerator";
import { Modal } from "../components/Modal";
import { KIND_LABELS } from "../format";
import { useApi } from "../hooks";

type UploadItem = { key: string; name: string; progress: number; error?: string; done?: boolean; duplicate?: boolean };

const KINDS: (MediaKind | "")[] = ["", "video", "image", "audio"];

export function LibraryPage() {
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState("");
  const [kind, setKind] = useState<MediaKind | "">("");
  const [folder, setFolder] = useState<string>(""); // "" = all, "root" = no folder, else id
  const [tag, setTag] = useState("");
  const [uploads, setUploads] = useState<UploadItem[]>([]);
  const [dragging, setDragging] = useState(false);
  const [newFolder, setNewFolder] = useState(false);
  const [drawing, setDrawing] = useState(false);
  const fileInput = useRef<HTMLInputElement>(null);
  const selected = params.get("arquivo");

  const query = new URLSearchParams({ limit: "200" });
  if (q) query.set("q", q);
  if (kind) query.set("kind", kind);
  if (tag) query.set("tag", tag);
  if (folder === "root") query.set("root", "true");
  else if (folder) query.set("folder_id", folder);

  const media = useApi(
    (signal) => api<AssetPage>(`/media?${query}`, { signal }),
    [query.toString()],
    (page) => page.items.some((a) => a.status === "processing"),
  );
  const folders = useApi((signal) => api<Folder[]>("/media-folders", { signal }), []);
  const tags = useApi((signal) => api<TagCount[]>("/media-tags", { signal }), []);

  useEffect(() => {
    if (params.get("enviar") === "1") {
      fileInput.current?.click();
      params.delete("enviar");
      setParams(params, { replace: true });
    }
  }, [params, setParams]);

  function refreshAll() {
    media.reload();
    folders.reload();
    tags.reload();
  }

  async function sendFiles(files: FileList | File[]) {
    const list = Array.from(files);
    const targetFolder = folder && folder !== "root" ? folder : null;
    const items = list.map((f, i) => ({ key: `${Date.now()}-${i}-${f.name}`, name: f.name, progress: 0 }));
    setUploads((u) => [...items, ...u]);
    // One at a time: large videos would otherwise compete for the same bandwidth.
    for (const [i, file] of list.entries()) {
      const key = items[i].key;
      const update = (patch: Partial<UploadItem>) =>
        setUploads((u) => u.map((it) => (it.key === key ? { ...it, ...patch } : it)));
      try {
        const result = await uploadFile(file, targetFolder, (progress) => update({ progress }));
        update({ progress: 1, done: true, duplicate: result.duplicate });
      } catch (err) {
        update({ error: err instanceof ApiError ? err.message : "Falha no envio." });
      }
      media.reload();
    }
    folders.reload();
  }

  function onDrop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    if (event.dataTransfer.files.length) void sendFiles(event.dataTransfer.files);
  }

  function select(id: string | null) {
    if (id) params.set("arquivo", id);
    else params.delete("arquivo");
    setParams(params);
  }

  const folderList = folders.data ?? [];

  return (
    <div
      className={dragging ? "page library library--dragging" : "page library"}
      onDragOver={(e) => {
        e.preventDefault();
        setDragging(true);
      }}
      onDragLeave={(e) => e.currentTarget === e.target && setDragging(false)}
      onDrop={onDrop}
    >
      <header className="page__header">
        <h1>Biblioteca</h1>
        <div className="row">
          <button type="button" className="button" onClick={() => setNewFolder(true)}>
            <FolderPlus size={16} aria-hidden="true" /> Nova pasta
          </button>
          <button type="button" className="button" onClick={() => setDrawing(true)}>
            <Sparkles size={16} aria-hidden="true" /> Gerar imagem
          </button>
          <button type="button" className="button button--primary" onClick={() => fileInput.current?.click()}>
            <Upload size={16} aria-hidden="true" /> Enviar
          </button>
          <input
            ref={fileInput}
            type="file"
            multiple
            hidden
            data-testid="file-input"
            accept="video/*,image/*,audio/*"
            onChange={(e) => {
              if (e.target.files?.length) void sendFiles(e.target.files);
              e.target.value = "";
            }}
          />
        </div>
      </header>

      {uploads.length > 0 && (
        <section className="panel uploads" aria-label="Envios">
          <div className="section__header">
            <h2>Envios</h2>
            <button type="button" className="link-button" onClick={() => setUploads((u) => u.filter((i) => !i.done && !i.error))}>
              Limpar concluídos
            </button>
          </div>
          <ul>
            {uploads.map((u) => (
              <li key={u.key}>
                <span className="truncate">{u.name}</span>
                {u.error ? (
                  <span className="bad small">{u.error}</span>
                ) : u.done ? (
                  <span className="ok small">{u.duplicate ? "Já estava na biblioteca" : "Enviado"}</span>
                ) : (
                  <progress max={1} value={u.progress} aria-label={`Enviando ${u.name}`} />
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      <div className="library__layout">
        <nav className="folders" aria-label="Pastas">
          <button type="button" className={folder === "" ? "folder folder--active" : "folder"} onClick={() => setFolder("")}>
            Todos os arquivos
          </button>
          <button type="button" className={folder === "root" ? "folder folder--active" : "folder"} onClick={() => setFolder("root")}>
            Sem pasta
          </button>
          {folderList.map((f) => (
            <button
              key={f.id}
              type="button"
              className={folder === f.id ? "folder folder--active" : "folder"}
              onClick={() => setFolder(f.id)}
              style={{ paddingLeft: 12 + depth(f, folderList) * 14 }}
            >
              <FolderIcon size={16} aria-hidden="true" />
              <span className="truncate">{f.name}</span>
              <span className="muted small">{f.asset_count}</span>
            </button>
          ))}
        </nav>

        <div className="library__main">
          <div className="toolbar">
            <label className="search">
              <Search size={16} aria-hidden="true" />
              <input type="search" placeholder="Buscar por nome" aria-label="Buscar arquivos" value={q} onChange={(e) => setQ(e.target.value)} />
            </label>
            <div className="chips" role="group" aria-label="Tipo">
              {KINDS.map((k) => (
                <button key={k || "all"} type="button" className={k === kind ? "chip chip--active" : "chip"} aria-pressed={k === kind} onClick={() => setKind(k)}>
                  {k ? `${KIND_LABELS[k]}s` : "Todos"}
                </button>
              ))}
            </div>
            {(tags.data?.length ?? 0) > 0 && (
              <select aria-label="Filtrar por tag" value={tag} onChange={(e) => setTag(e.target.value)}>
                <option value="">Todas as tags</option>
                {tags.data!.map((t) => (
                  <option key={t.name} value={t.name}>
                    #{t.name} ({t.asset_count})
                  </option>
                ))}
              </select>
            )}
          </div>

          {media.error && <p role="alert" className="form-error">{media.error}</p>}
          {media.data && media.data.items.length === 0 && (
            <div className="empty dropzone">
              <Upload size={28} aria-hidden="true" />
              <p>{q || kind || tag || folder ? "Nenhum arquivo com esses filtros." : "Arraste vídeos, imagens ou áudios para cá, ou use o botão Enviar."}</p>
            </div>
          )}
          {media.data && media.data.items.length > 0 && (
            <>
              <p className="muted small">{media.data.total} {media.data.total === 1 ? "arquivo" : "arquivos"}</p>
              <ul className="media-grid">
                {media.data.items.map((a) => (
                  <li key={a.id}>
                    <button type="button" className="media-card" onClick={() => select(a.id)}>
                      <AssetThumb asset={a} />
                      <span className="media-card__title">{a.title}</span>
                      {a.tags.length > 0 && <span className="muted small truncate">{a.tags.map((t) => `#${t}`).join(" ")}</span>}
                    </button>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </div>

      {dragging && <div className="drop-overlay" aria-hidden="true">Solte para enviar</div>}
      {selected && (
        <AssetDetail
          id={selected}
          folders={folderList}
          onClose={() => select(null)}
          onChanged={refreshAll}
        />
      )}
      {drawing && (
        <ImageGenerator
          onClose={() => setDrawing(false)}
          onCreated={(asset) => {
            setDrawing(false);
            refreshAll();
            select(asset.id);
          }}
        />
      )}
      {newFolder && (
        <NewFolderDialog
          folders={folderList}
          parent={folder && folder !== "root" ? folder : ""}
          onClose={() => setNewFolder(false)}
          onCreated={(f) => {
            setNewFolder(false);
            folders.reload();
            setFolder(f.id);
          }}
        />
      )}
    </div>
  );
}

function depth(folder: Folder, all: Folder[]): number {
  let d = 0;
  let parent = folder.parent_id;
  while (parent && d < 10) {
    d += 1;
    parent = all.find((f) => f.id === parent)?.parent_id ?? null;
  }
  return d;
}

function NewFolderDialog(props: { folders: Folder[]; parent: string; onClose: () => void; onCreated: (f: Folder) => void }) {
  const [name, setName] = useState("");
  const [parent, setParent] = useState(props.parent);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      props.onCreated(await api<Folder>("/media-folders", { method: "POST", json: { name, parent_id: parent || null } }));
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Falha ao criar a pasta.");
    }
  }

  return (
    <Modal title="Nova pasta" onClose={props.onClose}>
      <form onSubmit={submit} className="stack">
        <label className="field">
          <span>Nome</span>
          <input required maxLength={255} value={name} onChange={(e) => setName(e.target.value)} />
        </label>
        <label className="field">
          <span>Dentro de</span>
          <select value={parent} onChange={(e) => setParent(e.target.value)}>
            <option value="">Raiz da biblioteca</option>
            {props.folders.map((f) => (
              <option key={f.id} value={f.id}>{f.name}</option>
            ))}
          </select>
        </label>
        {error && <p role="alert" className="form-error">{error}</p>}
        <div className="row row--end">
          <button type="button" className="button" onClick={props.onClose}>Cancelar</button>
          <button type="submit" className="button button--primary" disabled={!name.trim()}>Criar</button>
        </div>
      </form>
    </Modal>
  );
}
