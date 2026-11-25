"use client";
import { useEffect, useState } from "react";
import { getTeamContext, getTeamUsers, initializeTeamUsers, createTeamUser, updateTeamUser, TeamMember, UserDirectoryResult } from "@/lib/api";

export default function UserManagement() {
  const [data, setData] = useState<UserDirectoryResult | null>(null);
  const [admin, setAdmin] = useState(false);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [email, setEmail] = useState("");
  const [owner, setOwner] = useState("");
  const [role, setRole] = useState("sales");
  async function load() {
    setLoading(true); setError("");
    try {
      const context = await getTeamContext();
      setAdmin(context.role === "admin");
      if (context.role === "admin") setData(await getTeamUsers());
      else setData(null);
    } catch (err) { setData(null); setError(err instanceof Error ? err.message : "Gagal memuat pengguna."); }
    finally { setLoading(false); }
  }
  useEffect(() => { if (process.env.NEXT_PUBLIC_KEEPPACK_TEAM_MODE === "true") void load(); else setLoading(false); }, []);
  async function act(action: () => Promise<unknown>, success: string) {
    setBusy(true); setError(""); setMessage("");
    try { await action(); setMessage(success); setData(await getTeamUsers()); }
    catch (err) { setError(err instanceof Error ? err.message : "Gagal menyimpan. Muat ulang sebelum mencoba lagi."); }
    finally { setBusy(false); }
  }
  function edit(email: string, changes: Partial<TeamMember>) {
    setData(old => old && ({ ...old, users: old.users.map(m => m.email === email ? { ...m, ...changes } : m) }));
  }
  if (process.env.NEXT_PUBLIC_KEEPPACK_TEAM_MODE !== "true") return null;
  if (loading) return <p role="status">Memuat pengaturan pengguna…</p>;
  if (!admin && !error) return null;
  return <section className="border-2 bg-white p-5 space-y-4 mb-10" aria-labelledby="users-heading">
    <h2 id="users-heading" className="text-2xl font-bold">Kelola pengguna</h2>
    <p>Admin mengelola akses tim. Sales hanya melihat prospek miliknya. Menonaktifkan akun mempertahankan data prospek.</p>
    {error && <p role="alert" className="text-red-700">{error}</p>}
    {message && <p role="status" className="text-green-800">{message}</p>}
    <button disabled={busy} className="border px-3 py-2" onClick={load}>Muat ulang daftar</button>
    {data && !data.initialized && <div className="border bg-amber-50 p-4 space-y-3">
      <p>Aktifkan sekali untuk menyalin pengguna lama ke tab Users pada Sheet uji. Setelah itu, kelola pengguna dari halaman ini.</p>
      <button disabled={busy} className="btn-primary" onClick={() => act(initializeTeamUsers, "Pengaturan pengguna aktif.")}>Aktifkan Kelola Pengguna</button>
    </div>}
    {data?.initialized && <form className="grid gap-3 border p-4" onSubmit={e => { e.preventDefault(); void act(async () => { await createTeamUser({ email, owner, role }); setEmail(""); setOwner(""); setRole("sales"); }, "Pengguna ditambahkan. Ia dapat masuk dengan akun Google tersebut."); }}>
      <h3 className="font-bold">Tambah pengguna</h3>
      <label>Nama PIC unik<input required maxLength={80} className="border p-2 w-full" value={owner} onChange={e => setOwner(e.target.value)} /></label>
      <label>Email akun Google<input required type="email" className="border p-2 w-full" value={email} onChange={e => setEmail(e.target.value)} /></label>
      <label>Peran<select className="border p-2 w-full" value={role} onChange={e => setRole(e.target.value)}><option value="sales">Sales — prospek sendiri</option><option value="admin">Admin — semua prospek dan pengguna</option></select></label>
      <button className="btn-primary" disabled={busy}>Tambah pengguna</button>
    </form>}
    {data && <div className="overflow-x-auto"><table className="w-full text-left min-w-[650px]"><thead><tr>{["PIC / Email", "Peran", "Akses", "Aksi"].map(h => <th className="p-2 border-b" key={h}>{h}</th>)}</tr></thead>
      <tbody>{data.users.map(m => <tr key={m.email} className="border-b"><td className="p-2"><strong>{m.owner}</strong><p className="text-sm">{m.email}{m.email === data.actor ? " (Anda)" : ""}</p></td>
        <td className="p-2"><select aria-label={`Peran ${m.owner}`} disabled={busy || !data.initialized || m.email === data.actor} value={m.role} onChange={e => edit(m.email, { role: e.target.value as TeamMember["role"] })}><option value="sales">Sales</option><option value="admin">Admin</option></select></td>
        <td className="p-2"><label><input type="checkbox" disabled={busy || !data.initialized || m.email === data.actor} checked={m.active} onChange={e => edit(m.email, { active: e.target.checked })} /> Aktif</label></td>
        <td className="p-2"><button disabled={busy || !data.initialized || m.email === data.actor} className="border px-3 py-1" onClick={() => act(() => updateTeamUser(m), "Akses pengguna diperbarui.")}>Simpan</button></td></tr>)}</tbody></table></div>}
    <p className="text-sm">Nama PIC dan email tetap agar kepemilikan prospek tidak tertukar. Untuk akun nonaktif, aktifkan kembali baris yang sama. Pemindahan prospek dilakukan lewat Edit prospek oleh admin.</p>
    <p className="text-sm">Login tim memakai identitas Google saja. Pengguna tetap harus terdaftar dan aktif di CRM. Jika Google memblokir login, admin perlu memeriksa pengaturan OAuth atau kebijakan akun.</p>
  </section>;
}
