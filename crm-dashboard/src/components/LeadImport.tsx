"use client";

import { ChangeEvent, useMemo, useState } from "react";
import { createLead, Lead } from "@/lib/api";

const fields = [
  "lead_id", "company_name", "contact_name", "contact_email", "contact_phone",
  "status", "source", "industry", "company_size", "notes", "website",
  "linkedin_url", "logo_url", "owner", "inbound_date", "onboarding_date",
  "next_action", "next_follow_up", "location", "channel", "loss_reason",
] as const;

type ImportRow = Partial<Lead> & { company_name: string; contact_name: string };

function parseCsv(text: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let value = "";
  let quoted = false;
  for (let i = 0; i < text.length; i += 1) {
    const character = text[i];
    if (quoted && character === '"' && text[i + 1] === '"') {
      value += '"';
      i += 1;
    } else if (character === '"') {
      quoted = !quoted;
    } else if (!quoted && character === ",") {
      row.push(value); value = "";
    } else if (!quoted && (character === "\n" || character === "\r")) {
      if (character === "\r" && text[i + 1] === "\n") i += 1;
      row.push(value); rows.push(row); row = []; value = "";
    } else {
      value += character;
    }
  }
  if (value || row.length) { row.push(value); rows.push(row); }
  return rows;
}

function readCsv(text: string): ImportRow[] {
  const rows = parseCsv(text.replace(/^\uFEFF/, ""));
  const headers = (rows.shift() || []).map((value) => value.trim().toLowerCase().replace(/\s+/g, "_"));
  if (!headers.includes("company_name") || !headers.includes("contact_name")) {
    throw new Error("CSV harus memiliki kolom company_name dan contact_name.");
  }
  return rows.filter((row) => row.some((cell) => cell.trim())).map((row) => {
    const item: Record<string, string> = {};
    headers.forEach((header, index) => {
      if ((fields as readonly string[]).includes(header)) item[header] = row[index]?.trim() || "";
    });
    return item as unknown as ImportRow;
  });
}

export default function LeadImport({ leads, onImported }: { leads: Lead[]; onImported: () => void }) {
  const [rows, setRows] = useState<ImportRow[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState("");
  const duplicates = useMemo(() => {
    const existing = new Set(leads.flatMap((lead) => [
      lead.contact_email?.toLowerCase(), lead.contact_phone?.replace(/\D/g, ""),
    ].filter(Boolean)));
    return rows.map((row) => Boolean(
      (row.contact_email && existing.has(row.contact_email.toLowerCase())) ||
      (row.contact_phone && existing.has(row.contact_phone.replace(/\D/g, "")))
    ));
  }, [leads, rows]);

  async function selectFile(event: ChangeEvent<HTMLInputElement>) {
    setError(""); setResult(""); setRows([]);
    const file = event.target.files?.[0];
    if (!file) return;
    if (!file.name.toLowerCase().endsWith(".csv") || file.size > 5_000_000) {
      setError("Pilih file CSV maksimal 5 MB. Ekspor Google Sheets sebagai CSV.");
      return;
    }
    try { setRows(readCsv(await file.text())); }
    catch (reason) { setError(reason instanceof Error ? reason.message : "CSV tidak dapat dibaca."); }
  }

  async function importRows() {
    setBusy(true); setError("");
    let imported = 0;
    let failed = 0;
    for (const [index, row] of rows.entries()) {
      if (duplicates[index]) continue;
      try {
        const data = { ...row };
        delete data.lead_id;
        delete data.score;
        delete data.heat_level;
        delete data.created_at;
        delete data.updated_at;
        delete data.enrichment_status;
        await createLead({ ...data, source: row.source || "Other", status: row.status || "New" });
        imported += 1;
      } catch { failed += 1; }
    }
    setBusy(false);
    setResult(`${imported} prospek diimpor. ${duplicates.filter(Boolean).length} duplikat dilewati. ${failed} gagal.`);
    if (imported) onImported();
  }

  return (
    <details className="border-2 bg-white p-4 mb-5">
      <summary className="cursor-pointer font-semibold">Impor data dari Google Sheets</summary>
      <p className="text-sm mt-2">Unduh tab Leads sebagai CSV. Kolom wajib: company_name dan contact_name. Kolom lead_id dan data sistem dibuat ulang oleh CRM.</p>
      <label className="block text-sm mt-3">File CSV
        <input className="block mt-1" type="file" accept=".csv,text/csv" onChange={selectFile} />
      </label>
      {error && <p role="alert" className="text-red-700 mt-3">{error}</p>}
      {rows.length > 0 && <>
        <p className="text-sm mt-3">{rows.length} baris ditemukan. {duplicates.filter(Boolean).length} terdeteksi sebagai duplikat berdasarkan email atau nomor telepon.</p>
        <div className="overflow-x-auto max-h-72 mt-3 border">
          <table className="w-full text-left text-sm"><thead><tr>{["Perusahaan", "Kontak", "Email", "Telepon"].map((label) => <th className="p-2 border-b" key={label}>{label}</th>)}</tr></thead>
            <tbody>{rows.slice(0, 10).map((row, index) => <tr key={index} className="border-b">
              <td className="p-2">{row.company_name}</td><td className="p-2">{row.contact_name}</td><td className="p-2">{row.contact_email || "—"}</td><td className="p-2">{row.contact_phone || "—"}</td>
            </tr>)}</tbody>
          </table>
        </div>
        <button className="btn-primary mt-3" disabled={busy || rows.every((_, index) => duplicates[index])} onClick={importRows}>{busy ? "Mengimpor…" : "Impor prospek"}</button>
      </>}
      {result && <p role="status" className="mt-3">{result}</p>}
    </details>
  );
}
