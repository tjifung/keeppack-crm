"use client";
import { useEffect, useState } from "react";
import Link from "next/link";
import { getFollowUps, FollowUps, FollowUpGroup } from "@/lib/api";
const labels: Record<FollowUpGroup, string> = { overdue: "Terlambat", today: "Hari ini", upcoming: "7 hari berikutnya", onboarding: "Rencana onboarding 30 hari" };
const date = (s?: string | null) => s ? s.slice(0, 10).split("-").reverse().join("/") : "—";
export default function FollowUpPanel() {
  const [data, setData] = useState<FollowUps | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [group, setGroup] = useState<FollowUpGroup>("today");
  const [owner, setOwner] = useState("");
  async function load() {
    setLoading(true); setError(""); setData(null);
    try { setData(await getFollowUps()); }
    catch (err) { setError(err instanceof Error ? err.message : "Gagal memuat follow-up."); }
    finally { setLoading(false); }
  }
  useEffect(() => { if (process.env.NEXT_PUBLIC_KEEPPACK_TEAM_MODE === "true") void load(); }, []);
  if (process.env.NEXT_PUBLIC_KEEPPACK_TEAM_MODE !== "true") return null;
  const filter = (key: FollowUpGroup) => data?.groups[key].filter(row => !owner || (row.owner || "Belum ditetapkan") === owner) || [];
  const rows = filter(group);
  const owners = Array.from(new Set(Object.values(data?.groups || {}).flat().map(row => row.owner || "Belum ditetapkan"))).sort();
  return <section aria-labelledby="followup-heading" className="border-2 bg-white p-5 space-y-4">
    <div className="flex flex-wrap justify-between gap-3 items-center"><div><h2 id="followup-heading" className="text-2xl font-bold">Agenda follow-up</h2><p className="text-sm">{data ? `Per ${date(data.as_of)} • WIB` : "Jadwal mengikuti WIB"}</p></div><button disabled={loading} className="border px-3 py-2" onClick={load}>Perbarui agenda</button></div>
    {loading && <p role="status">Memuat agenda…</p>}{error && <p role="alert" className="text-red-700">{error}</p>}
    {data && <>
      {data.role === "admin" && <label>Filter PIC <select className="border p-2" value={owner} onChange={e => setOwner(e.target.value)}><option value="">Semua PIC</option>{owners.map(o => <option key={o}>{o}</option>)}</select></label>}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">{(Object.keys(labels) as FollowUpGroup[]).map(key => <button key={key} aria-pressed={key === group} onClick={() => setGroup(key)} className={`border-2 p-3 text-left ${key === group ? "border-blue-700 bg-blue-50" : "border-gray-300"}`}><span className="block text-sm">{labels[key]}</span><strong className={`text-3xl ${key === "overdue" ? "text-red-700" : ""}`}>{filter(key).length}</strong></button>)}</div>
      <p className="text-sm">Prospek Gagal / Lost dan Tidak sesuai dikecualikan. Onboarding adalah jadwal rencana, bukan tanda selesai.</p>
      {!rows.length ? <p>Belum ada agenda pada kategori ini.</p> : <div className="overflow-x-auto"><table className="w-full text-left min-w-[600px]"><thead><tr>{["Prospek", "PIC", "Tindakan berikutnya", "Tanggal", "Aksi"].map(h => <th key={h} className="p-2 border-b">{h}</th>)}</tr></thead><tbody>{rows.map(row => <tr key={row.lead_id} className="border-b"><td className="p-2"><strong>{row.company_name}</strong><p>{row.contact_name}</p></td><td className="p-2">{row.owner || "Belum ditetapkan"}</td><td className="p-2">{row.next_action || "—"}</td><td className="p-2">{date(group === "onboarding" ? row.onboarding_date : row.next_follow_up)}</td><td className="p-2"><Link className="underline" href={`/leads?highlight=${encodeURIComponent(row.lead_id)}`}>Buka prospek</Link></td></tr>)}</tbody></table></div>}
    </>}
  </section>;
}
