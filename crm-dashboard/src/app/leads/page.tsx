"use client";

import { useEffect, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { getLeads, createLead, updateLead, getConfig, getTeamContext, Lead, Config, TeamContext } from "@/lib/api";
import ConvertLeadModal from "@/components/modals/ConvertLeadModal";
import LeadImport from "@/components/LeadImport";

const statusLabels: Record<string, string> = {
  New: "Baru", Contacted: "Sudah dihubungi", Qualified: "Terkualifikasi",
  Unqualified: "Tidak sesuai", Lost: "Gagal / Lost", Unknown: "Perlu verifikasi",
};
const sourceLabels: Record<string, string> = {
  Website: "Website", Referral: "Referensi", "Cold Outreach": "Outbound",
  Event: "Acara", LinkedIn: "LinkedIn", Other: "Lainnya",
};
function displayDate(value?: string | null) {
  if (!value) return "—";
  const parts = value.slice(0, 10).split("-");
  return parts.length === 3 ? `${parts[2]}/${parts[1]}/${parts[0]}` : value;
}

export default function LeadsPage() {
  const [leads, setLeads] = useState<Lead[]>([]);
  const [config, setConfig] = useState<Config | null>(null);
  const [team, setTeam] = useState<TeamContext | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<Lead | "new" | null>(null);
  const [converting, setConverting] = useState<Lead | null>(null);
  const [status, setStatus] = useState("");
  const [owner, setOwner] = useState("");
  const [search, setSearch] = useState("");
  const [followUpOnly, setFollowUpOnly] = useState(false);
  const params = useSearchParams();
  const router = useRouter();
  const today = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Jakarta" });

  async function load() {
    setError("");
    try {
      const [data, options, context] = await Promise.all([getLeads(), getConfig(), getTeamContext()]);
      setLeads(data.leads); setConfig(options); setTeam(context);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Gagal memuat prospek.");
    } finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, []);
  useEffect(() => {
    if (params.get("action") === "new") {
      setEditing("new"); router.replace("/leads");
    }
  }, [params, router]);

  useEffect(() => {
    const id = params.get("highlight");
    if (!loading && id) {
      const lead = leads.find(item => item.lead_id === id);
      if (lead) { setEditing(lead); router.replace("/leads"); }
    }
  }, [params, leads, loading, router]);

  const visible = leads.filter(lead =>
    (!status || lead.status === status) && (!owner || lead.owner === owner) &&
    (!followUpOnly || (!!lead.next_follow_up && lead.next_follow_up <= today && !["Lost", "Unqualified"].includes(lead.status))) &&
    `${lead.company_name} ${lead.contact_name} ${lead.contact_phone || ""} ${lead.contact_email || ""}`.toLowerCase().includes(search.toLowerCase())
  );

  if (loading) return <div className="p-8" role="status">Memuat prospek…</div>;
  if (error) return <div className="p-8" role="alert"><p>{error}</p><button className="btn-primary mt-4" onClick={load}>Coba lagi</button></div>;
  return (
    <main className="p-4 md:p-8 max-w-7xl mx-auto">
      <div className="flex flex-wrap gap-4 justify-between items-center mb-6 border-b-2 pb-4">
        <div><h1 className="text-3xl font-bold">Prospek Keeppack</h1><p className="text-sm mt-2">{leads.length} prospek • {team?.role === "admin" ? "Akses admin" : `PIC: ${team?.owner}`}</p></div>
        <button className="btn-primary" onClick={() => setEditing("new")}>+ Tambah prospek</button>
      </div>
      <div className="flex flex-wrap gap-3 mb-5 items-center">
        <input aria-label="Cari prospek" placeholder="Cari perusahaan, kontak, telepon…" className="border p-2 bg-white min-w-64" value={search} onChange={e => setSearch(e.target.value)} />
        <select aria-label="Filter status" className="border p-2 bg-white" value={status} onChange={e => setStatus(e.target.value)}>
          <option value="">Semua status</option>{config?.lead_statuses.map(s => <option key={s} value={s}>{statusLabels[s] || s}</option>)}
        </select>
        {team?.role === "admin" && <select aria-label="Filter PIC" className="border p-2 bg-white" value={owner} onChange={e => setOwner(e.target.value)}>
          <option value="">Semua PIC</option>{Array.from(new Set([...team.owners, ...leads.map(l => l.owner).filter((v): v is string => !!v)])).map(o => <option key={o}>{o}</option>)}
        </select>}
        <label className="flex gap-2 items-center"><input type="checkbox" checked={followUpOnly} onChange={e => setFollowUpOnly(e.target.checked)} />Follow-up jatuh tempo</label>
      </div>
      {team?.role === "admin" && <LeadImport leads={leads} onImported={() => { void load(); }} />}
      <p className="text-sm mb-3">Menampilkan {visible.length} prospek. Tanggal mengikuti WIB.</p>
      <div className="overflow-x-auto border-2 bg-white">
        <table className="w-full text-left min-w-[1000px]">
          <thead className="border-b-2 bg-[var(--bg-paper)]"><tr>{["Perusahaan / Kontak", "Kontak", "PIC", "Status", "Inbound / Onboarding", "Follow-up berikutnya", "Aksi"].map(h => <th className="p-3" key={h}>{h}</th>)}</tr></thead>
          <tbody>{visible.map(lead => <tr key={lead.lead_id} className="border-b align-top">
            <td className="p-3"><strong>{lead.company_name}</strong><p>{lead.contact_name}</p><small>{sourceLabels[lead.source] || lead.source}{lead.location ? ` • ${lead.location}` : ""}</small></td>
            <td className="p-3"><p>{lead.contact_phone || "—"}</p><p>{lead.contact_email || ""}</p></td>
            <td className="p-3">{lead.owner || "Belum ditetapkan"}</td>
            <td className="p-3">{statusLabels[lead.status] || lead.status}</td>
            <td className="p-3"><p>Inbound: {displayDate(lead.inbound_date)}</p><p>Onboard: {displayDate(lead.onboarding_date)}</p></td>
            <td className="p-3"><p>{lead.next_action || "—"}</p><p className={lead.next_follow_up && lead.next_follow_up < today && !["Lost", "Unqualified"].includes(lead.status) ? "text-red-700 font-bold" : ""}>{displayDate(lead.next_follow_up)}</p></td>
            <td className="p-3 space-y-2"><button className="border px-3 py-1 block" onClick={() => setEditing(lead)}>Edit</button>
              {!["Qualified", "Lost", "Unqualified"].includes(lead.status) && <button className="border px-3 py-1 block" onClick={() => setConverting(lead)}>Buat peluang</button>}
            </td>
          </tr>)}{!visible.length && <tr><td className="p-8 text-center" colSpan={7}>Tidak ada prospek sesuai filter.</td></tr>}</tbody>
        </table>
      </div>
      {editing && config && team && <ProspectForm lead={editing === "new" ? null : editing} config={config} team={team} onClose={() => setEditing(null)} onSaved={lead => {
        setLeads(previous => previous.some(l => l.lead_id === lead.lead_id) ? previous.map(l => l.lead_id === lead.lead_id ? lead : l) : [...previous, lead]);
        setEditing(null);
      }} />}
      {converting && <ConvertLeadModal lead={converting} onClose={() => setConverting(null)} onSuccess={() => { setConverting(null); void load(); }} />}
    </main>
  );
}

function ProspectForm({ lead, config, team, onClose, onSaved }: { lead: Lead | null; config: Config; team: TeamContext; onClose: () => void; onSaved: (lead: Lead) => void }) {
  const [form, setForm] = useState({
    company_name: lead?.company_name || "", contact_name: lead?.contact_name || "",
    contact_phone: lead?.contact_phone || "", contact_email: lead?.contact_email || "",
    source: lead?.source || "Other", status: lead?.status || "New",
    owner: lead?.owner || team.owner, inbound_date: lead?.inbound_date || "",
    onboarding_date: lead?.onboarding_date || "", next_action: lead?.next_action || "",
    next_follow_up: lead?.next_follow_up || "", location: lead?.location || "",
    channel: lead?.channel || "", loss_reason: lead?.loss_reason || "", notes: lead?.notes || "",
  });
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  type Key = keyof typeof form;
  function change(key: Key, value: string) { setForm(old => ({ ...old, [key]: value })); }
  function field(key: Key, label: string, type = "text", required = false) {
    return <label className="block text-sm">{label}{required ? " *" : " (opsional)"}<input type={type} required={required} value={form[key]} onChange={e => change(key, e.target.value)} className="block border p-2 w-full mt-1 bg-white" /></label>;
  }
  async function submit(e: React.FormEvent) {
    e.preventDefault(); setError("");
    if (!form.company_name.trim() || !form.contact_name.trim()) { setError("Nama perusahaan dan kontak wajib diisi."); return; }
    if (!!form.next_action.trim() !== !!form.next_follow_up) { setError("Isi tindakan dan tanggal follow-up bersamaan, atau kosongkan keduanya."); return; }
    if (form.status === "Lost" && !form.loss_reason.trim()) { setError("Isi alasan kehilangan prospek."); return; }
    setSaving(true);
    try {
      const payload = { ...form, company_name: form.company_name.trim(), contact_name: form.contact_name.trim(), inbound_date: form.inbound_date || null, onboarding_date: form.onboarding_date || null, next_follow_up: form.next_follow_up || null };
      const result = lead ? await updateLead(lead.lead_id, payload) : await createLead(payload);
      onSaved(result);
    } catch (err) { setError(err instanceof Error ? err.message : "Gagal menyimpan prospek."); }
    finally { setSaving(false); }
  }
  return <div className="fixed inset-0 z-50 bg-black/50 flex justify-center items-center p-3" onClick={() => { if (!saving) onClose(); }}>
    <section role="dialog" aria-modal="true" aria-labelledby="prospect-title" className="bg-[var(--bg-paper)] w-full max-w-2xl max-h-[90vh] overflow-y-auto border-2 shadow-xl p-5" onClick={e => e.stopPropagation()}>
      <div className="flex justify-between items-center"><h2 id="prospect-title" className="text-2xl font-bold">{lead ? "Edit prospek" : "Tambah prospek"}</h2><button aria-label="Tutup form" disabled={saving} onClick={onClose}>✕</button></div>
      <p className="text-sm mt-2 mb-5">* Wajib diisi. Tanggal inbound dan onboarding boleh masa depan.</p>
      <form onSubmit={submit} className="space-y-4">
        <div className="grid sm:grid-cols-2 gap-4">{field("company_name", "Perusahaan / Brand", "text", true)}{field("contact_name", "Nama kontak", "text", true)}{field("contact_phone", "Telepon / WhatsApp", "tel")}{field("contact_email", "Email", "email")}</div>
        <div className="grid sm:grid-cols-2 gap-4">
          <label className="text-sm">Sumber prospek *<select className="block border p-2 w-full mt-1 bg-white" value={form.source} onChange={e => change("source", e.target.value)} required>{config.lead_sources.map(s => <option value={s} key={s}>{sourceLabels[s] || s}</option>)}</select></label>
          <label className="text-sm">Status *<select className="block border p-2 w-full mt-1 bg-white" value={form.status} onChange={e => change("status", e.target.value)} required>{config.lead_statuses.map(s => <option value={s} key={s}>{statusLabels[s] || s}</option>)}</select></label>
          <label className="text-sm">PIC sales *<select className="block border p-2 w-full mt-1 bg-white disabled:opacity-70" required value={form.owner} disabled={team.role !== "admin"} onChange={e => change("owner", e.target.value)}>{Array.from(new Set([...team.owners, ...(form.owner ? [form.owner] : [])])).map(o => <option key={o}>{o}</option>)}</select><small>{team.role === "admin" ? "Admin dapat memindahkan prospek ke PIC terdaftar." : "PIC mengikuti akun login Anda."}</small></label>
          {field("location", "Lokasi / Gudang")}{field("channel", "Kanal penjualan")}
          {field("inbound_date", "Tanggal inbound", "date")}{field("onboarding_date", "Tanggal onboarding", "date")}
        </div>
        <fieldset className="border p-3 space-y-3"><legend>Follow-up berikutnya</legend><p className="text-sm">Opsional. Jika dijadwalkan, isi tindakan dan tanggal.</p>{field("next_action", "Tindakan")}{field("next_follow_up", "Tanggal follow-up", "date")}</fieldset>
        {field("loss_reason", "Alasan kehilangan prospek", "text", form.status === "Lost")}
        <label className="block text-sm">Catatan (opsional)<textarea className="block border p-2 w-full mt-1 bg-white" rows={3} value={form.notes} onChange={e => change("notes", e.target.value)} /></label>
        {error && <p role="alert" className="text-red-700 bg-red-50 p-3">{error}</p>}
        <div className="flex justify-end gap-4 pt-3"><button type="button" disabled={saving} onClick={onClose}>Batal</button><button className="btn-primary" disabled={saving}>{saving ? "Menyimpan…" : "Simpan prospek"}</button></div>
      </form>
    </section>
  </div>;
}
