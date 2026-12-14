import React, { useEffect, useMemo, useRef, useState } from "react";
import "./AdminDashboard.css";

const navigation = [
  { id: "overview", label: "Overview", icon: "overview" },
  { id: "documents", label: "Documents", icon: "documents" },
  { id: "users", label: "Users & Admins", icon: "users" },
  { id: "knowledge", label: "AI Knowledge Base", icon: "knowledge" },
  { id: "rag", label: "RAG Testing", icon: "testing" },
  { id: "audit", label: "Audit Log", icon: "audit" },
];

const pageTitles = Object.fromEntries(navigation.map(({ id, label }) => [id, label]));
const documentTypes = ["regulation", "circular", "notice", "examination", "course", "other"];

function AdminIcon({ name, size = 18 }) {
  const paths = {
    overview: <><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></>,
    documents: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h8"/></>,
    users: <><path d="M16 21v-2a4 4 0 0 0-4-4H8a4 4 0 0 0-4 4v2"/><circle cx="10" cy="7" r="4"/><path d="M20 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/></>,
    knowledge: <><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14a9 3 0 0 0 18 0V5M3 12a9 3 0 0 0 18 0"/></>,
    testing: <><path d="M9 3h6M10 3v6l-5.4 8.6A2.2 2.2 0 0 0 6.5 21h11a2.2 2.2 0 0 0 1.9-3.4L14 9V3"/><path d="M8 15h8"/></>,
    audit: <><path d="M8 6h13M8 12h13M8 18h13"/><path d="M3 6h.01M3 12h.01M3 18h.01"/></>,
    search: <><circle cx="10.8" cy="10.8" r="6.8"/><path d="m16 16 5 5"/></>,
    chevron: <path d="m9 18 6-6-6-6"/>,
    menu: <><path d="M4 6h16M4 12h16M4 18h16"/></>,
    close: <><path d="m18 6-12 12M6 6l12 12"/></>,
    refresh: <><path d="M20 7v5h-5M4 17v-5h5"/><path d="M5.6 9a7 7 0 0 1 11.6-2L20 12M4 12l2.8 5a7 7 0 0 0 11.6-2"/></>,
    upload: <><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m17 8-5-5-5 5M12 3v12"/></>,
    file: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/></>,
    check: <path d="m5 12 4 4L19 6"/>,
    warning: <><path d="m10.3 3.9-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.7-3.1l-8-14a2 2 0 0 0-3.4 0Z"/><path d="M12 9v4M12 17h.01"/></>,
    clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
    logout: <><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5M21 12H9"/></>,
    shield: <><path d="M12 22s8-4 8-11V5l-8-3-8 3v6c0 7 8 11 8 11"/><path d="m9 12 2 2 4-4"/></>,
    arrow: <><path d="M7 17 17 7M7 7h10v10"/></>,
    settings: <><circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.9l.1.1-1.8 1.8-.1-.1a1.7 1.7 0 0 0-1.9-.3 1.7 1.7 0 0 0-1 1.5V21h-3v-1.1a1.7 1.7 0 0 0-1-1.5 1.7 1.7 0 0 0-1.9.3l-.1.1-1.8-1.8.1-.1a1.7 1.7 0 0 0 .3-1.9 1.7 1.7 0 0 0-1.5-1H5v-3h1.1a1.7 1.7 0 0 0 1.5-1 1.7 1.7 0 0 0-.3-1.9l-.1-.1L9 6.2l.1.1a1.7 1.7 0 0 0 1.9.3 1.7 1.7 0 0 0 1-1.5V4h3v1.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.9-.3l.1-.1L19.8 8l-.1.1a1.7 1.7 0 0 0-.3 1.9 1.7 1.7 0 0 0 1.5 1H22v3h-1.1a1.7 1.7 0 0 0-1.5 1z"/></>,
  };
  return <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{paths[name] || paths.file}</svg>;
}

function formatDate(value, withTime = false) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString(undefined, withTime
    ? { dateStyle: "medium", timeStyle: "short" }
    : { dateStyle: "medium" });
}

function StatusBadge({ children, tone }) {
  const normalized = tone || String(children || "").toLowerCase().replaceAll(" ", "-");
  return <span className={`adm-badge adm-badge--${normalized}`}>{children}</span>;
}

function SearchField({ value, onChange, placeholder, label = "Search" }) {
  return <label className="adm-search">
    <AdminIcon name="search" size={17}/>
    <input aria-label={label} value={value} onChange={event => onChange(event.target.value)} placeholder={placeholder}/>
    {value && <button type="button" className="adm-search-clear" onClick={() => onChange("")} aria-label="Clear search"><AdminIcon name="close" size={15}/></button>}
  </label>;
}

function EmptyState({ icon = "documents", title, children }) {
  return <div className="adm-empty">
    <span className="adm-empty-icon"><AdminIcon name={icon} size={22}/></span>
    <b>{title}</b>
    {children && <p>{children}</p>}
  </div>;
}

function LoadingSkeleton({ rows = 4 }) {
  return <div className="adm-skeleton-list" aria-label="Loading data" aria-busy="true">
    {Array.from({ length: rows }, (_, index) => <div className="adm-skeleton-row" key={index}><i/><span><i/><i/></span></div>)}
  </div>;
}

function ErrorState({ message, onRetry }) {
  return <div className="adm-error-state" role="alert">
    <span><AdminIcon name="warning"/></span>
    <div><b>We couldn’t load this workspace</b><p>{message}</p></div>
    <button className="adm-button adm-button--secondary" onClick={onRetry}>Try again</button>
  </div>;
}

function StatCard({ icon, label, value, note, tone = "navy" }) {
  return <article className={`adm-stat adm-stat--${tone}`}>
    <div className="adm-stat-top"><span className="adm-stat-icon"><AdminIcon name={icon} size={19}/></span><span className="adm-stat-note">{note}</span></div>
    <strong>{value ?? "—"}</strong>
    <span className="adm-stat-label">{label}</span>
  </article>;
}

function DataTable({ columns, rows, empty, rowKey = "id" }) {
  if (!rows.length) return <EmptyState title={empty || "No records found"}>{empty ? null : "Try changing the search or filter."}</EmptyState>;
  return <div className="adm-table-wrap"><table className="adm-table">
    <thead><tr>{columns.map(column => <th key={column.key} className={column.className}>{column.label}</th>)}</tr></thead>
    <tbody>{rows.map((row, index) => <tr key={row[rowKey] ?? index}>{columns.map(column => <td key={column.key} className={column.className}>{column.render ? column.render(row) : row[column.key]}</td>)}</tr>)}</tbody>
  </table></div>;
}

function AdminSidebar({ section, onNavigate, collapsed, onToggle, mobileOpen, onClose, user, onLogout }) {
  return <>
    {mobileOpen && <button className="adm-mobile-scrim" aria-label="Close navigation" onClick={onClose}/>}
    <aside className={`adm-sidebar ${collapsed ? "is-collapsed" : ""} ${mobileOpen ? "is-mobile-open" : ""}`}>
      <div className="adm-brand">
        <img src="/mgu-seal.png" alt="Mahatma Gandhi University seal"/>
        <div className="adm-brand-copy"><b>Mahatma Gandhi University</b><span>Knowledge Assistant</span><small>ADMINISTRATION</small></div>
        <button className="adm-icon-button adm-mobile-close" onClick={onClose} aria-label="Close navigation"><AdminIcon name="close"/></button>
      </div>
      <div className="adm-nav-caption">Workspace</div>
      <nav className="adm-nav" aria-label="Administration">
        {navigation.map(item => <button key={item.id} className={`adm-nav-item ${section === item.id ? "is-active" : ""}`}
          onClick={() => onNavigate(item.id)} title={collapsed ? item.label : undefined} aria-label={item.label} aria-current={section === item.id ? "page" : undefined}>
          <AdminIcon name={item.icon}/><span>{item.label}</span>{section === item.id && <i/>}
        </button>)}
      </nav>
      <div className="adm-sidebar-spacer"/>
      <div className="adm-sidebar-footer">
        <div className="adm-user-avatar" aria-hidden="true">{(user?.name || "A").trim().slice(0, 1).toUpperCase()}</div>
        <div className="adm-account-copy"><b>{user?.name || "Administrator"}</b><span>Administrator</span></div>
        <button className="adm-icon-button adm-logout" onClick={onLogout} aria-label="Sign out" title="Sign out"><AdminIcon name="logout"/></button>
      </div>
      <button className="adm-collapse-button" onClick={onToggle} aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"} title={collapsed ? "Expand sidebar" : "Collapse sidebar"}>
        <AdminIcon name="menu" size={17}/><span>{collapsed ? "Expand menu" : "Collapse menu"}</span>
      </button>
    </aside>
  </>;
}

function AdminTopbar({ section, user, onRefresh, refreshing, onMenu, onLogout }) {
  const [profileOpen, setProfileOpen] = useState(false);
  const profileRef = useRef(null);

  useEffect(() => {
    const closeOnOutsideClick = event => {
      if (profileRef.current && !profileRef.current.contains(event.target)) setProfileOpen(false);
    };
    const closeOnEscape = event => {
      if (event.key === "Escape") setProfileOpen(false);
    };
    document.addEventListener("mousedown", closeOnOutsideClick);
    window.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("mousedown", closeOnOutsideClick);
      window.removeEventListener("keydown", closeOnEscape);
    };
  }, []);

  return <header className="adm-topbar">
    <div className="adm-topbar-title">
      <button className="adm-icon-button adm-mobile-menu" onClick={onMenu} aria-label="Open navigation"><AdminIcon name="menu"/></button>
      <div className="adm-breadcrumb"><span>Administration</span><AdminIcon name="chevron" size={14}/><b>{pageTitles[section]}</b></div>
      <h1>{pageTitles[section]}</h1>
    </div>
    <div className="adm-topbar-actions">
      <button className="adm-button adm-button--refresh" onClick={onRefresh} disabled={refreshing} aria-label="Refresh dashboard data">
        <AdminIcon name="refresh" size={16}/><span>{refreshing ? "Refreshing" : "Refresh"}</span>
      </button>
      <div className="adm-profile-menu" ref={profileRef}>
        <button className="adm-profile-trigger" aria-haspopup="menu" aria-expanded={profileOpen} onClick={() => setProfileOpen(value => !value)}>
          <span className="adm-user-avatar">{(user?.name || "A").trim().slice(0, 1).toUpperCase()}</span>
          <span className="adm-profile-copy"><b>{user?.name || "Administrator"}</b><small>Administrator</small></span>
          <span className="adm-profile-chevron"><AdminIcon name="chevron" size={15}/></span>
        </button>
        {profileOpen && <div className="adm-profile-dropdown" role="menu">
          <div className="adm-profile-identity"><b>{user?.name || "Administrator"}</b><span>{user?.email}</span><StatusBadge tone="navy">ADMIN</StatusBadge></div>
          <button role="menuitem" onClick={() => { setProfileOpen(false); onLogout(); }}><AdminIcon name="logout" size={16}/>Sign out</button>
        </div>}
      </div>
    </div>
  </header>;
}

function PageHeading({ eyebrow, title, description, action }) {
  return <div className="adm-page-heading">
    <div><span className="adm-eyebrow">{eyebrow}</span><h2>{title}</h2><p>{description}</p></div>
    {action && <div className="adm-heading-action">{action}</div>}
  </div>;
}

function SectionCard({ title, description, action, children, className = "" }) {
  return <section className={`adm-card ${className}`}>
    {(title || action) && <div className="adm-card-heading"><div>{title && <h3>{title}</h3>}{description && <p>{description}</p>}</div>{action}</div>}
    {children}
  </section>;
}

function UploadDropzone({ file, onFile, disabled }) {
  const inputRef = useRef(null);
  const [dragging, setDragging] = useState(false);
  const acceptFile = candidate => {
    if (candidate) onFile(candidate);
  };
  return <div className={`adm-dropzone ${dragging ? "is-dragging" : ""} ${file ? "has-file" : ""}`}
    onDragEnter={event => { event.preventDefault(); setDragging(true); }}
    onDragOver={event => event.preventDefault()}
    onDragLeave={event => { if (!event.currentTarget.contains(event.relatedTarget)) setDragging(false); }}
    onDrop={event => { event.preventDefault(); setDragging(false); acceptFile(event.dataTransfer.files?.[0]); }}>
    <input ref={inputRef} type="file" accept=".pdf,.docx,.txt,.md" className="adm-visually-hidden" onChange={event => acceptFile(event.target.files?.[0])} disabled={disabled}/>
    <span className="adm-dropzone-icon"><AdminIcon name={file ? "file" : "upload"} size={21}/></span>
    <div className="adm-dropzone-copy">
      {file ? <><b>{file.name}</b><span>{(file.size / (1024 * 1024)).toFixed(2)} MB · Ready to upload</span></> : <><b>Drop a document here, or <button type="button" onClick={() => inputRef.current?.click()} disabled={disabled}>browse files</button></b><span>PDF, DOCX, TXT or Markdown · up to 40 MB</span></>}
    </div>
    {file && <button type="button" className="adm-icon-button" onClick={() => { onFile(null); if (inputRef.current) inputRef.current.value = ""; }} aria-label="Remove selected file" disabled={disabled}><AdminIcon name="close" size={17}/></button>}
  </div>;
}

function ConfirmModal({ title, message, confirmLabel, busy, onCancel, onConfirm, danger = false }) {
  useEffect(() => {
    const onKeyDown = event => { if (event.key === "Escape" && !busy) onCancel(); };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [busy, onCancel]);
  return <div className="adm-modal-backdrop" onMouseDown={event => { if (event.target === event.currentTarget && !busy) onCancel(); }}>
    <section className="adm-modal" role="alertdialog" aria-modal="true" aria-labelledby="adm-modal-title" aria-describedby="adm-modal-description">
      <span className={`adm-modal-icon ${danger ? "is-danger" : ""}`}><AdminIcon name={danger ? "warning" : "file"} size={21}/></span>
      <h2 id="adm-modal-title">{title}</h2><p id="adm-modal-description">{message}</p>
      <div className="adm-modal-actions"><button className="adm-button adm-button--secondary" onClick={onCancel} disabled={busy}>Cancel</button><button className={`adm-button ${danger ? "adm-button--danger" : "adm-button--primary"}`} onClick={onConfirm} disabled={busy}>{busy ? "Working…" : confirmLabel}</button></div>
    </section>
  </div>;
}

function DocumentDetails({ details, onClose }) {
  if (!details) return null;
  const rows = [
    ["Original file", details.name],
    ["Document key", details.document_key],
    ["Type", details.document_type],
    ["Classification", details.classification || "Not classified"],
    ["Version", details.version],
    ["Processing", details.status],
    ["Pages", details.page_count],
    ["Embedding model", details.embedding_model || "—"],
    ["Uploaded", formatDate(details.created_at, true)],
    ["Indexed", formatDate(details.indexed_at, true)],
    ["Published", details.published ? "Yes" : "No"],
    ["Active version", details.active ? "Yes" : "No"],
  ];
  return <div className="adm-modal-backdrop" onMouseDown={event => { if (event.target === event.currentTarget) onClose(); }}>
    <section className="adm-modal adm-details-modal" role="dialog" aria-modal="true" aria-labelledby="adm-details-title">
      <div className="adm-details-title"><span className="adm-stat-icon"><AdminIcon name="documents"/></span><div><span className="adm-eyebrow">Document details</span><h2 id="adm-details-title">{details.name}</h2></div><button className="adm-icon-button" aria-label="Close details" onClick={onClose}><AdminIcon name="close"/></button></div>
      <dl className="adm-detail-grid">{rows.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value ?? "—"}</dd></div>)}</dl>
      {details.error && <div className="adm-inline-error"><AdminIcon name="warning" size={16}/><span>{details.error}</span></div>}
      <div className="adm-modal-actions"><button className="adm-button adm-button--secondary" onClick={onClose}>Close</button></div>
    </section>
  </div>;
}

function OverviewPage({ knowledgeBase, users, documents, audit, health, onNavigate }) {
  const processingCounts = useMemo(() => documents.reduce((counts, document) => {
    const state = document.status || "pending";
    counts[state] = (counts[state] || 0) + 1;
    return counts;
  }, {}), [documents]);
  const configured = health || {};
  const statusItems = [
    { label: "Embedding model", value: knowledgeBase?.embedding_model || configured.embedding_model || "Not reported", icon: "knowledge" },
    { label: "Reranker model", value: knowledgeBase?.reranker_model || "Not reported", icon: "testing" },
    { label: "Language model", value: knowledgeBase?.llm_model || configured.ollama_model || "Not reported", icon: "file" },
  ];
  const recent = audit.slice(0, 5);
  const auditColumns = [
    { key: "action", label: "Action", render: row => <><b className="adm-table-primary">{row.action}</b><small className="adm-table-secondary">{row.details || "—"}</small></> },
    { key: "actor", label: "Administrator", render: row => row.actor || "System" },
    { key: "created_at", label: "Date & time", render: row => formatDate(row.created_at, true) },
  ];
  return <div className="adm-page">
    <div className="adm-welcome">
      <div><span className="adm-eyebrow">MGU KNOWLEDGE ASSISTANT</span><h2>Welcome to MGU Administration</h2><p>Manage university knowledge, documents, users and AI services.</p></div>
      <span className="adm-welcome-seal"><img src="/mgu-seal.png" alt=""/></span>
    </div>
    <div className="adm-stat-grid">
      <StatCard icon="documents" label="Total documents" value={knowledgeBase?.documents} note="All versions" tone="navy"/>
      <StatCard icon="check" label="Published documents" value={knowledgeBase?.published_documents} note="Published" tone="green"/>
      <StatCard icon="knowledge" label="Active versions" value={knowledgeBase?.active_documents} note="Current & searchable" tone="blue"/>
      <StatCard icon="file" label="Evidence units" value={knowledgeBase?.active_evidence_units} note="Active index" tone="gold"/>
      <StatCard icon="users" label="Registered accounts" value={users.length} note="All account roles" tone="slate"/>
    </div>
    <div className="adm-overview-grid">
      <SectionCard title="Knowledge base status" description="Configuration and indexing state reported by the application.">
        <div className="adm-model-list">{statusItems.map(item => <div className="adm-model-row" key={item.label}><span className="adm-model-icon"><AdminIcon name={item.icon} size={17}/></span><span><small>{item.label}</small><b>{item.value}</b></span></div>)}</div>
        <div className="adm-health-strip">
          <div><span className={`adm-health-dot ${configured.status === "ok" ? "is-ok" : ""}`}/><span>API health</span><b>{configured.status === "ok" ? "Available" : "Not reported"}</b></div>
          <div><AdminIcon name="documents" size={16}/><span>Indexing</span><b>{processingCounts.processed || 0} processed</b></div>
        </div>
        <p className="adm-footnote">The health endpoint reports configuration only; live model availability is not exposed.</p>
      </SectionCard>
      <SectionCard title="Document processing" description="Current processing states from the document library." action={<button className="adm-text-link" onClick={() => onNavigate("documents")}>View documents <AdminIcon name="arrow" size={14}/></button>}>
        <div className="adm-processing-summary">
          <div><span className="adm-processing-number">{processingCounts.processed || 0}</span><span>Processed</span></div>
          <div><span className="adm-processing-number">{processingCounts.processing || 0}</span><span>Processing</span></div>
          <div><span className="adm-processing-number adm-text-danger">{processingCounts.failed || 0}</span><span>Failed</span></div>
        </div>
        <div className="adm-policy-note"><AdminIcon name="shield" size={17}/><span>{knowledgeBase?.retrieval_policy || "Retrieval policy is not reported by the API."}</span></div>
      </SectionCard>
    </div>
    <SectionCard title="Recent administration activity" description="Latest entries returned by the audit log.">
      <DataTable columns={auditColumns} rows={recent} empty="No administration activity is available."/>
    </SectionCard>
  </div>;
}

function DocumentsPage({ documents, query, setQuery, onUpload, uploading, file, setFile, documentType, setDocumentType, version, setVersion, onDetails, onPreview, onProcess, onPublish, onToggle, onDelete, actionBusy }) {
  const [statusFilter, setStatusFilter] = useState("all");
  const [publicationFilter, setPublicationFilter] = useState("all");
  const visible = useMemo(() => documents.filter(document => {
    const searchText = `${document.name || ""} ${document.document_key || ""} ${document.document_type || ""} ${document.version || ""}`.toLowerCase();
    const matchesSearch = searchText.includes(query.toLowerCase());
    const matchesStatus = statusFilter === "all" || document.status === statusFilter;
    const matchesPublication = publicationFilter === "all"
      || (publicationFilter === "published" && document.published)
      || (publicationFilter === "unpublished" && !document.published)
      || (publicationFilter === "active" && document.active)
      || (publicationFilter === "inactive" && !document.active);
    return matchesSearch && matchesStatus && matchesPublication;
  }), [documents, query, statusFilter, publicationFilter]);

  const columns = [
    { key: "name", label: "Document", render: document => <div className="adm-document-cell"><span className="adm-file-icon"><AdminIcon name="file" size={17}/></span><span><b className="adm-table-primary">{document.name}</b><small className="adm-table-secondary">{document.document_key} · v{document.version}{document.is_current ? " · Current" : ""}</small>{document.error && <small className="adm-table-error">{document.error}</small>}</span></div> },
    { key: "type", label: "File / type", render: document => <><StatusBadge tone="slate">{(document.name?.split(".").pop() || "file").toUpperCase()}</StatusBadge><small className="adm-table-secondary">{document.classification || document.document_type || "Unclassified"}</small></> },
    { key: "created_at", label: "Uploaded", render: document => formatDate(document.created_at) },
    { key: "status", label: "Processing", render: document => <StatusBadge tone={document.status}>{document.status || "unknown"}</StatusBadge> },
    { key: "publication", label: "Publication", render: document => <div className="adm-status-stack"><StatusBadge tone={document.published ? "published" : "unpublished"}>{document.published ? "Published" : "Unpublished"}</StatusBadge><small>{document.active ? "Active" : "Inactive"}</small></div> },
    { key: "actions", label: "Actions", className: "adm-actions-col", render: document => <div className="adm-row-actions">
      <button onClick={() => onDetails(document.id)} disabled={actionBusy === `details-${document.id}`} title="View details">Details</button>
      <button onClick={() => onPreview(document)} disabled={actionBusy === `preview-${document.id}`} title="Preview original file">Preview</button>
      <button onClick={() => onProcess(document)} disabled={actionBusy === `process-${document.id}`}>{document.status === "processed" ? "Reprocess" : "Process"}</button>
      {document.published
        ? <button onClick={() => onToggle(document)} disabled={actionBusy === `toggle-${document.id}`}>{document.active ? "Deactivate" : "Activate"}</button>
        : <button onClick={() => onPublish(document)} disabled={document.status !== "processed" || actionBusy === `publish-${document.id}`}>Publish</button>}
      <button className="is-danger" onClick={() => onDelete(document)} title="Delete document version">Delete</button>
    </div> },
  ];
  return <div className="adm-page">
    <PageHeading eyebrow="Knowledge management" title="Documents" description="Upload, review and manage official university documents and their versions."/>
    <SectionCard title="Add an official document" description="New versions stay unpublished and inactive until an administrator explicitly approves them.">
      <div className="adm-upload-layout">
        <div className="adm-upload-form">
          <UploadDropzone file={file} onFile={setFile} disabled={uploading}/>
          <div className="adm-upload-fields">
            <label>Document type<select value={documentType} onChange={event => setDocumentType(event.target.value)}>{documentTypes.map(type => <option value={type} key={type}>{type[0].toUpperCase() + type.slice(1)}</option>)}</select></label>
            <label>Version<input value={version} onChange={event => setVersion(event.target.value)} maxLength={40} required/></label>
            <button className="adm-button adm-button--primary" onClick={onUpload} disabled={uploading || !file || !version.trim()}><AdminIcon name="upload" size={16}/>{uploading ? "Indexing document…" : "Upload & index"}</button>
          </div>
        </div>
        <div className="adm-upload-guidance"><span><AdminIcon name="shield" size={17}/></span><b>Publication stays in your control</b><p>Uploading indexes the file only. It will not be published or activated automatically.</p><small>Accepted: PDF, DOCX, TXT, Markdown · 40 MB maximum</small></div>
      </div>
    </SectionCard>
    <SectionCard title="Document library" description={`${documents.length} document version${documents.length === 1 ? "" : "s"} in the knowledge base.`}>
      <div className="adm-filter-bar">
        <SearchField value={query} onChange={setQuery} placeholder="Search title, key or type…" label="Search documents"/>
        <label className="adm-filter"><span>Processing</span><select value={statusFilter} onChange={event => setStatusFilter(event.target.value)}><option value="all">All states</option>{["processed", "processing", "failed", "pending"].map(value => <option key={value} value={value}>{value[0].toUpperCase() + value.slice(1)}</option>)}</select></label>
        <label className="adm-filter"><span>Publication</span><select value={publicationFilter} onChange={event => setPublicationFilter(event.target.value)}><option value="all">All</option><option value="published">Published</option><option value="unpublished">Unpublished</option><option value="active">Active</option><option value="inactive">Inactive</option></select></label>
      </div>
      <DataTable columns={columns} rows={visible} empty={documents.length ? "No documents match these filters." : "No documents have been uploaded."}/>
    </SectionCard>
  </div>;
}

function UsersPage({ users, user, query, setQuery, newUser, setNewUser, onCreate, onUpdate, busy }) {
  const [roleFilter, setRoleFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const visible = useMemo(() => users.filter(account => {
    const text = `${account.name || ""} ${account.email || ""}`.toLowerCase();
    return text.includes(query.toLowerCase())
      && (roleFilter === "all" || account.role === roleFilter)
      && (statusFilter === "all" || (statusFilter === "active" ? account.is_active : !account.is_active));
  }), [users, query, roleFilter, statusFilter]);
  const activeCount = users.filter(account => account.is_active).length;
  const adminCount = users.filter(account => account.role === "ADMIN").length;
  const columns = [
    { key: "name", label: "Account", render: account => <div className="adm-account-cell"><span className={`adm-user-avatar ${account.role === "ADMIN" ? "is-admin" : ""}`}>{(account.name || account.email || "?").trim().slice(0, 1).toUpperCase()}</span><span><b className="adm-table-primary">{account.name || "Unnamed account"}</b><small className="adm-table-secondary">{account.email}</small></span></div> },
    { key: "role", label: "Role", render: account => <StatusBadge tone={account.role === "ADMIN" ? "navy" : "slate"}>{account.role === "ADMIN" ? "Administrator" : "Normal user"}</StatusBadge> },
    { key: "status", label: "Account status", render: account => <StatusBadge tone={account.is_active ? "published" : "failed"}>{account.is_active ? "Active" : "Inactive"}</StatusBadge> },
    { key: "created_at", label: "Created", render: account => formatDate(account.created_at) },
    { key: "actions", label: "Actions", render: account => <div className="adm-row-actions">
      <button onClick={() => onUpdate(account, "role")} disabled={busy === `role-${account.id}` || account.id === user?.id} title={account.id === user?.id ? "You cannot change your own role" : undefined}>{account.role === "ADMIN" ? "Make user" : "Make admin"}</button>
      <button onClick={() => onUpdate(account, "status")} disabled={busy === `status-${account.id}` || account.id === user?.id} title={account.id === user?.id ? "You cannot change your own status" : undefined}>{account.is_active ? "Deactivate" : "Activate"}</button>
    </div> },
  ];
  return <div className="adm-page">
    <PageHeading eyebrow="Access management" title="Users & Admins" description="Manage account access and administrator permissions."/>
    <div className="adm-user-summary">
      <div><span className="adm-summary-icon"><AdminIcon name="users"/></span><span><small>Registered accounts</small><b>{users.length}</b></span></div>
      <div><span className="adm-summary-icon is-green"><AdminIcon name="check"/></span><span><small>Active accounts</small><b>{activeCount}</b></span></div>
      <div><span className="adm-summary-icon is-gold"><AdminIcon name="shield"/></span><span><small>Administrators</small><b>{adminCount}</b></span></div>
    </div>
    <SectionCard title="Create a managed account" description="Public registration remains limited to normal-user accounts.">
      <form className="adm-create-user-form" onSubmit={onCreate}>
        <label>Name<input required value={newUser.name} onChange={event => setNewUser(current => ({ ...current, name: event.target.value }))} autoComplete="name"/></label>
        <label>Email<input required type="email" value={newUser.email} onChange={event => setNewUser(current => ({ ...current, email: event.target.value }))} autoComplete="email"/></label>
        <label>Password<input required type="password" minLength={12} value={newUser.password} onChange={event => setNewUser(current => ({ ...current, password: event.target.value }))} autoComplete="new-password"/><small>At least 12 characters</small></label>
        <label>Role<select value={newUser.role} onChange={event => setNewUser(current => ({ ...current, role: event.target.value }))}><option value="NORMAL_USER">Normal user</option><option value="ADMIN">Administrator</option></select></label>
        <button className="adm-button adm-button--primary" disabled={busy === "create-user"}>{busy === "create-user" ? "Creating…" : "Create account"}</button>
      </form>
    </SectionCard>
    <SectionCard title="All accounts" description="Role and account changes are enforced by the backend.">
      <div className="adm-filter-bar">
        <SearchField value={query} onChange={setQuery} placeholder="Search name or email…" label="Search accounts"/>
        <label className="adm-filter"><span>Role</span><select value={roleFilter} onChange={event => setRoleFilter(event.target.value)}><option value="all">All roles</option><option value="NORMAL_USER">Normal user</option><option value="ADMIN">Administrator</option></select></label>
        <label className="adm-filter"><span>Status</span><select value={statusFilter} onChange={event => setStatusFilter(event.target.value)}><option value="all">All statuses</option><option value="active">Active</option><option value="inactive">Inactive</option></select></label>
      </div>
      <DataTable columns={columns} rows={visible} empty={users.length ? "No accounts match these filters." : "No user accounts are available."}/>
    </SectionCard>
  </div>;
}

function KnowledgePage({ knowledgeBase, health, documents }) {
  const processed = documents.filter(document => document.status === "processed").length;
  const failed = documents.filter(document => document.status === "failed").length;
  const active = documents.filter(document => document.published && document.active && document.is_current && document.status === "processed");
  const models = [
    ["Embedding model", knowledgeBase?.embedding_model || health?.embedding_model],
    ["Reranker model", knowledgeBase?.reranker_model],
    ["Language model", knowledgeBase?.llm_model || health?.ollama_model],
    ["Ollama endpoint", knowledgeBase?.llm_url || health?.ollama_url],
  ];
  return <div className="adm-page">
    <PageHeading eyebrow="AI services" title="AI Knowledge Base" description="Review the central published collection and configured retrieval models."/>
    <div className="adm-kb-banner"><span className="adm-kb-banner-icon"><AdminIcon name="knowledge" size={23}/></span><div><b>{knowledgeBase?.retrieval_policy || "Only published, active and successfully indexed documents are searchable."}</b><p>Model health beyond the API configuration is not available from the current health endpoint.</p></div><StatusBadge tone={health?.status === "ok" ? "published" : "slate"}>{health?.status === "ok" ? "API reachable" : "Health not reported"}</StatusBadge></div>
    <div className="adm-stat-grid adm-stat-grid--four">
      <StatCard icon="documents" label="All document versions" value={knowledgeBase?.documents} note="Library total" tone="navy"/>
      <StatCard icon="check" label="Published documents" value={knowledgeBase?.published_documents} note="Publication state" tone="green"/>
      <StatCard icon="knowledge" label="Active versions" value={knowledgeBase?.active_documents} note="Current retrieval set" tone="blue"/>
      <StatCard icon="file" label="Evidence units" value={knowledgeBase?.active_evidence_units} note="Active indexed evidence" tone="gold"/>
    </div>
    <div className="adm-overview-grid">
      <SectionCard title="Configured models" description="Values returned by the existing health and knowledge-base APIs.">
        <div className="adm-model-list adm-model-list--wide">{models.map(([label, value]) => <div className="adm-model-row" key={label}><span className="adm-model-icon"><AdminIcon name={label.includes("Embedding") ? "knowledge" : label.includes("Reranker") ? "testing" : "file"} size={17}/></span><span><small>{label}</small><b>{value || "Not reported"}</b></span></div>)}</div>
        <div className="adm-warning-note"><AdminIcon name="warning" size={17}/><span>Live Ollama inference availability is not checked by <code>/api/health</code>. This screen reports configured model names only.</span></div>
      </SectionCard>
      <SectionCard title="Indexing status" description="Calculated from actual document records returned by the API.">
        <div className="adm-index-counts"><div><b>{processed}</b><span>Processed</span></div><div><b>{active.length}</b><span>Active & current</span></div><div><b className={failed ? "adm-text-danger" : ""}>{failed}</b><span>Failed</span></div></div>
        <div className="adm-mini-list">{active.slice(0, 5).map(document => <div key={document.id}><span className="adm-health-dot is-ok"/><span>{document.name}</span><small>v{document.version}</small></div>)}</div>
        {!active.length && <EmptyState title="No active versions">Publish and activate indexed documents from Documents.</EmptyState>}
      </SectionCard>
    </div>
    <SectionCard title="Ranking and confidence methodology" description="Current documented scoring approach; values are relevance signals, not factual guarantees.">
      <div className="adm-method-grid"><div><b>Candidate relevance score</b><code>0.50 × cross-encoder sigmoid + 0.25 × semantic cosine + 0.15 × keyword overlap + 0.10 × section match</code></div><div><b>Evidence confidence</b><p>An uncalibrated traceability heuristic, separate from relevance and not a measure of factual correctness.</p></div><div><b>Source policy</b><p>Normal-user retrieval filters for processed, published, active, current versions indexed with the configured embedding model.</p></div></div>
    </SectionCard>
  </div>;
}

function RagTestingPage({ question, setQuestion, result, busy, onSubmit }) {
  return <div className="adm-page">
    <PageHeading eyebrow="Quality assurance" title="RAG Testing" description="Evaluate answers against the same published university knowledge base used by normal users."/>
    <SectionCard title="Ask a test question" description="The answer is generated by the configured model using retrieved evidence; it is not a preview or a mock response.">
      <form className="adm-rag-form" onSubmit={onSubmit}>
        <label htmlFor="adm-rag-question">University question</label>
        <textarea id="adm-rag-question" value={question} onChange={event => setQuestion(event.target.value)} placeholder="Enter a question grounded in published university documents…" rows={4} maxLength={8000} required/>
        <div className="adm-rag-form-footer"><small>{question.length} / 8000 characters</small><button className="adm-button adm-button--primary" disabled={busy || !question.trim()}>{busy ? "Retrieving & generating…" : "Run RAG test"}<AdminIcon name="arrow" size={15}/></button></div>
      </form>
    </SectionCard>
    {result && <div className="adm-rag-result">
      <SectionCard title="Generated response" description="Model output. Verify the claims against the source evidence below.">
        <div className={`adm-answer ${result.abstained ? "is-abstained" : ""}`}><div className="adm-answer-label"><span><AdminIcon name={result.abstained ? "warning" : "testing"} size={16}/>{result.abstained ? "Abstained" : "Model-generated answer"}</span>{result.workflow && <StatusBadge tone="slate">{result.workflow.replaceAll("_", " ")}</StatusBadge>}</div><p>{result.answer}</p></div>
        <div className="adm-score-row"><div><small>Relevance score</small><b>{Number.isFinite(Number(result.relevance_score)) ? Number(result.relevance_score).toFixed(3) : "Not returned"}</b></div><div><small>Evidence confidence</small><b>{Number.isFinite(Number(result.confidence_score)) ? Number(result.confidence_score).toFixed(3) : "Not returned"}</b></div><p>{result.confidence_note || "Scores are signals only and do not guarantee factual correctness."}</p></div>
        {result.conflicts?.length > 0 && <div className="adm-inline-warning"><AdminIcon name="warning" size={17}/><span>Potential source conflicts detected. Review the cited versions before relying on the answer.</span></div>}
      </SectionCard>
      <SectionCard title={`Retrieved source evidence (${result.citations?.length || 0})`} description="Cited MGU documents and fetched website evidence returned by the backend.">
        {result.citations?.length ? <div className="adm-evidence-list">{result.citations.map((citation, index) => {
          const isExternal = citation.source_type === "official_website" || citation.source_type === "external_reference";
          return <article className="adm-evidence-card" key={citation.evidence_id || citation.url || index}>
            <div className="adm-evidence-heading">
              <span className="adm-evidence-number">#{citation.evidence_id}</span>
              <StatusBadge tone="navy">{citation.source_label || (isExternal ? "External Reference" : "MGU Official Document")}</StatusBadge>
              <b>{citation.source_name || citation.document_name || "Source"}</b>
              {citation.version && <StatusBadge tone="navy">v{citation.version}</StatusBadge>}
              <span className="adm-evidence-score">{Number.isFinite(Number(citation.relevance_score)) ? `Relevance ${Number(citation.relevance_score).toFixed(3)}` : "Score not returned"}</span>
            </div>
            <div className="adm-evidence-meta">
              {citation.page_number && <span>Page {citation.page_number}</span>}
              {(citation.section || citation.heading || citation.subsection) && <span>{citation.section || citation.heading || citation.subsection}</span>}
              {citation.document_id && <span>Document ID {citation.document_id}</span>}
              {isExternal && citation.retrieved_at && <span>Retrieved {formatDate(citation.retrieved_at, true)}</span>}
              {citation.context_only && <StatusBadge tone="gold">Context only</StatusBadge>}
            </div>
            {isExternal && citation.url && <a className="adm-source-link" href={citation.url} target="_blank" rel="noreferrer">Open source</a>}
            <blockquote>{citation.text}</blockquote>
            {citation.score_components && <details className="adm-score-details"><summary>Scoring details</summary><pre>{JSON.stringify(citation.score_components, null, 2)}</pre></details>}
          </article>;
        })}</div> : <EmptyState icon="testing" title="No source evidence returned">The API returned no citations for this response.</EmptyState>}
      </SectionCard>
    </div>}
  </div>;
}

function AuditPage({ audit, query, setQuery }) {
  const visible = useMemo(() => audit.filter(entry => `${entry.actor || ""} ${entry.action || ""} ${entry.details || ""} ${entry.created_at || ""}`.toLowerCase().includes(query.toLowerCase())), [audit, query]);
  const columns = [
    { key: "created_at", label: "Date & time", render: entry => <span className="adm-audit-time">{formatDate(entry.created_at, true)}</span> },
    { key: "actor", label: "Administrator", render: entry => <div className="adm-audit-actor"><span className="adm-user-avatar">{(entry.actor || "S").trim().slice(0, 1).toUpperCase()}</span><b>{entry.actor || "System"}</b></div> },
    { key: "action", label: "Action", render: entry => <StatusBadge tone="slate">{entry.action}</StatusBadge> },
    { key: "details", label: "Event details", render: entry => <span className="adm-audit-details">{entry.details || "—"}</span> },
  ];
  return <div className="adm-page">
    <PageHeading eyebrow="Governance" title="Audit Log" description="Review recent administrative actions recorded by the application."/>
    <SectionCard title="Administration activity" description={`Showing ${visible.length} of ${audit.length} records returned by the API (up to 200 most recent).`}>
      <div className="adm-filter-bar"><SearchField value={query} onChange={setQuery} placeholder="Search actor, action or event details…" label="Search audit log"/></div>
      <DataTable columns={columns} rows={visible} empty={audit.length ? "No audit entries match this search." : "No audit entries are available."}/>
    </SectionCard>
  </div>;
}

export default function AdminDashboard({ user, onLogout, api, apiBlob }) {
  const [section, setSection] = useState("overview");
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [documents, setDocuments] = useState([]);
  const [users, setUsers] = useState([]);
  const [audit, setAudit] = useState([]);
  const [knowledgeBase, setKnowledgeBase] = useState(null);
  const [health, setHealth] = useState(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [loadError, setLoadError] = useState("");
  const [notice, setNotice] = useState(null);
  const [search, setSearch] = useState("");
  const [file, setFile] = useState(null);
  const [documentType, setDocumentType] = useState("regulation");
  const [version, setVersion] = useState("1");
  const [newUser, setNewUser] = useState({ name: "", email: "", password: "", role: "NORMAL_USER" });
  const [ragQuestion, setRagQuestion] = useState("");
  const [ragResult, setRagResult] = useState(null);
  const [ragBusy, setRagBusy] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [actionBusy, setActionBusy] = useState("");
  const [confirm, setConfirm] = useState(null);
  const [documentDetails, setDocumentDetails] = useState(null);

  const load = async (initial = false) => {
    if (initial) setLoading(true);
    else setRefreshing(true);
    setLoadError("");
    try {
      const [documentRows, userRows, auditRows, stats, healthData] = await Promise.all([
        api("/documents"),
        api("/admin/users"),
        api("/admin/audit"),
        api("/admin/knowledge-base"),
        api("/health"),
      ]);
      setDocuments(documentRows);
      setUsers(userRows);
      setAudit(auditRows);
      setKnowledgeBase(stats);
      setHealth(healthData);
    } catch (error) {
      setLoadError(error.message || "Unable to load administration data.");
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  };

  useEffect(() => { load(true); }, []);
  useEffect(() => { setMobileOpen(false); }, [section]);
  useEffect(() => {
    if (!notice) return undefined;
    const timeout = window.setTimeout(() => setNotice(null), 6500);
    return () => window.clearTimeout(timeout);
  }, [notice]);

  const notify = (message, type = "success") => setNotice({ message, type, id: Date.now() });
  const runDocumentAction = async (id, action, endpoint, successMessage) => {
    setActionBusy(`${action}-${id}`);
    try {
      await api(endpoint, { method: "POST" });
      notify(successMessage);
      await load();
    } catch (error) {
      notify(error.message || "The document action failed.", "error");
    } finally {
      setActionBusy("");
    }
  };

  const upload = async () => {
    if (!file) return notify("Choose a PDF, DOCX, TXT or Markdown file first.", "error");
    if (!version.trim()) return notify("Enter a version before uploading.", "error");
    const form = new FormData();
    form.append("file", file);
    form.append("document_type", documentType);
    form.append("version", version.trim());
    setUploading(true);
    try {
      const result = await api("/admin/documents", { method: "POST", body: form });
      if (result.status === "processed") {
        notify("Document indexed. Review it, then publish and activate it when approved.");
      } else {
        notify(`Processing status: ${result.status}${result.error ? ` — ${result.error}` : ""}`, "error");
      }
      setFile(null);
      await load();
    } catch (error) {
      notify(error.message || "Document upload failed.", "error");
    } finally {
      setUploading(false);
    }
  };

  const showDetails = async id => {
    setActionBusy(`details-${id}`);
    try {
      setDocumentDetails(await api(`/admin/documents/${id}`));
    } catch (error) {
      notify(error.message || "Could not load document details.", "error");
    } finally {
      setActionBusy("");
    }
  };

  const preview = async document => {
    setActionBusy(`preview-${document.id}`);
    try {
      const blob = await apiBlob(`/admin/documents/${document.id}/preview`);
      const url = URL.createObjectURL(blob);
      window.open(url, "_blank", "noopener,noreferrer");
      window.setTimeout(() => URL.revokeObjectURL(url), 60000);
    } catch (error) {
      notify(error.message || "Could not preview this document.", "error");
    } finally {
      setActionBusy("");
    }
  };

  const confirmDelete = async () => {
    if (!confirm?.document) return;
    const target = confirm.document;
    setActionBusy(`delete-${target.id}`);
    try {
      await api(`/admin/documents/${target.id}`, { method: "DELETE" });
      setConfirm(null);
      notify(`Deleted ${target.name} · version ${target.version}.`);
      await load();
    } catch (error) {
      notify(error.message || "Could not delete the document.", "error");
    } finally {
      setActionBusy("");
    }
  };

  const createUser = async event => {
    event.preventDefault();
    setActionBusy("create-user");
    try {
      await api("/admin/users", { method: "POST", body: JSON.stringify(newUser) });
      setNewUser({ name: "", email: "", password: "", role: "NORMAL_USER" });
      notify("Managed account created.");
      await load();
    } catch (error) {
      notify(error.message || "Could not create the account.", "error");
    } finally {
      setActionBusy("");
    }
  };

  const updateUser = async (account, operation) => {
    const roleChange = operation === "role";
    const endpoint = roleChange ? "role" : "status";
    const body = roleChange
      ? { role: account.role === "ADMIN" ? "NORMAL_USER" : "ADMIN" }
      : { is_active: !account.is_active };
    setActionBusy(`${endpoint}-${account.id}`);
    try {
      await api(`/admin/users/${account.id}/${endpoint}`, { method: "PATCH", body: JSON.stringify(body) });
      notify(roleChange ? "Account role updated." : "Account status updated.");
      await load();
    } catch (error) {
      notify(error.message || "Could not update the account.", "error");
    } finally {
      setActionBusy("");
    }
  };

  const testRag = async event => {
    event.preventDefault();
    if (!ragQuestion.trim()) return;
    setRagBusy(true);
    setRagResult(null);
    try {
      setRagResult(await api("/admin/rag-test", { method: "POST", body: JSON.stringify({ question: ragQuestion.trim() }) }));
    } catch (error) {
      notify(error.message || "RAG testing failed.", "error");
    } finally {
      setRagBusy(false);
    }
  };

  const navigate = id => {
    setSection(id);
    setSearch("");
  };

  const page = {
    overview: <OverviewPage knowledgeBase={knowledgeBase} users={users} documents={documents} audit={audit} health={health} onNavigate={navigate}/>,
    documents: <DocumentsPage documents={documents} query={search} setQuery={setSearch} onUpload={upload} uploading={uploading} file={file} setFile={setFile} documentType={documentType} setDocumentType={setDocumentType} version={version} setVersion={setVersion}
      onDetails={showDetails} onPreview={preview} onProcess={document => runDocumentAction(document.id, "process", `/admin/documents/${document.id}/reprocess`, "Document processing completed.")}
      onPublish={document => runDocumentAction(document.id, "publish", `/admin/documents/${document.id}/publish`, "Document published. It is not active until separately activated.")}
      onToggle={document => runDocumentAction(document.id, "toggle", `/admin/documents/${document.id}/toggle`, document.active ? "Document deactivated." : "Document activated.")}
      onDelete={document => setConfirm({ document })} actionBusy={actionBusy}/>,
    users: <UsersPage users={users} user={user} query={search} setQuery={setSearch} newUser={newUser} setNewUser={setNewUser} onCreate={createUser} onUpdate={updateUser} busy={actionBusy}/>,
    knowledge: <KnowledgePage knowledgeBase={knowledgeBase} health={health} documents={documents}/>,
    rag: <RagTestingPage question={ragQuestion} setQuestion={setRagQuestion} result={ragResult} busy={ragBusy} onSubmit={testRag}/>,
    audit: <AuditPage audit={audit} query={search} setQuery={setSearch}/>,
  }[section];

  return <div className={`adm-shell ${collapsed ? "is-collapsed" : ""}`}>
    <AdminSidebar section={section} onNavigate={navigate} collapsed={collapsed} onToggle={() => setCollapsed(value => !value)} mobileOpen={mobileOpen} onClose={() => setMobileOpen(false)} user={user} onLogout={onLogout}/>
    <main className="adm-main">
      <AdminTopbar section={section} user={user} onRefresh={() => load()} refreshing={refreshing} onMenu={() => setMobileOpen(value => !value)} onLogout={onLogout}/>
      <div className="adm-content">
        {notice && <div className={`adm-toast ${notice.type === "error" ? "is-error" : "is-success"}`} role={notice.type === "error" ? "alert" : "status"}><span><AdminIcon name={notice.type === "error" ? "warning" : "check"} size={17}/></span><p>{notice.message}</p><button className="adm-icon-button" onClick={() => setNotice(null)} aria-label="Dismiss notification"><AdminIcon name="close" size={15}/></button></div>}
        {loadError ? <ErrorState message={loadError} onRetry={() => load()}/> : loading ? <LoadingSkeleton rows={6}/> : page}
      </div>
    </main>
    {confirm && <ConfirmModal title="Delete document version?" message={`This permanently removes ${confirm.document.name} version ${confirm.document.version}, its evidence and its stored file. This action cannot be undone.`} confirmLabel="Delete version" danger busy={actionBusy === `delete-${confirm.document.id}`} onCancel={() => setConfirm(null)} onConfirm={confirmDelete}/>}
    <DocumentDetails details={documentDetails} onClose={() => setDocumentDetails(null)}/>
  </div>;
}
