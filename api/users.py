"""Admin-managed membership in the fixed CRM spreadsheet.

Read membership afresh on every request. Never fall back to env on a read error
or after a directory has been initialized and subsequently removed.
The write lock covers one API process (the supplied uvicorn deployment).
"""
from dataclasses import dataclass, asdict, replace
from datetime import datetime, timezone
from threading import RLock
import secrets
import gspread
from fastapi import HTTPException

HEADERS = ['email', 'owner', 'role', 'active', 'version', 'updated_at', 'updated_by']
TAB = 'Users'
MARKER = 'keeppack_users_initialized_v1'
_lock = RLock()

@dataclass(frozen=True)
class Member:
    email: str
    owner: str
    role: str
    active: bool = True
    version: int = 0
    updated_at: str = ''
    updated_by: str = ''

    def row(self):
        return [self.email, self.owner, self.role, str(self.active).lower(),
                str(self.version), self.updated_at, self.updated_by]


def validate_records(records):
    names = set()
    emails = set()
    for m in records:
        if (not m.email or m.email != m.email.strip().lower() or m.email in emails
                or not m.owner.strip() or m.owner != m.owner.strip()
                or m.owner.casefold() in names or m.role not in ('admin', 'sales')
                or m.version < 0):
            raise HTTPException(503, 'Data pengguna tidak valid. Hubungi admin.')
        names.add(m.owner.casefold())
        emails.add(m.email)
    if not any(m.role == 'admin' and m.active for m in records):
        raise HTTPException(503, 'Daftar pengguna harus mempunyai admin aktif.')


class UserDirectory:
    def __init__(self, spreadsheet, seed):
        self.sheet = spreadsheet
        self.seed = seed

    def load(self):
        try:
            try:
                ws = self.sheet.worksheet(TAB)
            except gspread.exceptions.WorksheetNotFound:
                meta = self.sheet.fetch_sheet_metadata()
                if any(item.get('metadataKey') == MARKER for item in meta.get('developerMetadata', [])):
                    raise HTTPException(503, 'Tab Users hilang. Pulihkan tab tersebut; akses tidak dibuka kembali dari konfigurasi lama.')
                records = [Member(p.email, p.owner, p.role) for p in self.seed().values()]
                validate_records(records)
                return records, False
            rows = ws.get_all_values()
            if not rows or rows[0] != HEADERS:
                raise HTTPException(503, 'Struktur tab Users tidak sesuai. Hubungi admin.')
            records = []
            for row in rows[1:]:
                if not any(row):
                    continue
                row = row + [''] * max(0, 7 - len(row))
                if row[3] not in ('true', 'false'):
                    raise ValueError('Invalid active flag')
                records.append(Member(row[0], row[1], row[2], row[3] == 'true', int(row[4]), row[5], row[6]))
            validate_records(records)
            return records, True
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(503, 'Daftar pengguna tidak dapat dibaca. Coba lagi; akses tidak menggunakan konfigurasi cadangan.')

    def active_members(self):
        records, _ = self.load()
        return {m.email: m for m in records if m.active}

    @staticmethod
    def require_admin(records, actor):
        if not any(m.email == actor.email and m.active and m.role == 'admin' for m in records):
            raise HTTPException(403, 'Hanya admin aktif dapat mengelola pengguna.')

    def initialize(self, actor):
        with _lock:
            records, initialized = self.load()
            self.require_admin(records, actor)
            if not initialized:
                sheet_id = secrets.randbelow(2_000_000_000) + 1
                # Add tab + seed rows + persistent marker together, atomically.
                rows = [HEADERS] + [m.row() for m in records]
                try:
                    self.sheet.batch_update({'requests': [
                        {'addSheet': {'properties': {'sheetId': sheet_id, 'title': TAB,
                            'gridProperties': {'rowCount': 1000, 'columnCount': 7, 'frozenRowCount': 1}}}},
                        {'updateCells': {'start': {'sheetId': sheet_id, 'rowIndex': 0, 'columnIndex': 0},
                            'rows': [{'values': [{'userEnteredValue': {'stringValue': str(v)}} for v in row]} for row in rows],
                            'fields': 'userEnteredValue'}},
                        {'createDeveloperMetadata': {'developerMetadata': {'metadataKey': MARKER,
                            'metadataValue': 'true', 'location': {'spreadsheet': True}, 'visibility': 'DOCUMENT'}}},
                    ]})
                except Exception:
                    raise HTTPException(503, 'Aktivasi pengguna belum terkonfirmasi. Muat ulang daftar sebelum mencoba lagi.')
            return self.load()

    def create(self, email, owner, role, actor):
        with _lock:
            records, _ = self.initialize(actor)
            email, owner = email.strip().lower(), owner.strip()
            if any(m.email == email for m in records):
                raise HTTPException(409, 'Email sudah terdaftar. Aktifkan kembali melalui baris pengguna tersebut.')
            if any(m.owner.casefold() == owner.casefold() for m in records):
                raise HTTPException(409, 'Nama PIC sudah digunakan, termasuk oleh akun nonaktif. Gunakan nama unik.')
            m = Member(email, owner, role, True, 1, datetime.now(timezone.utc).isoformat(), actor.email)
            validate_records(records + [m])
            try:
                self.sheet.worksheet(TAB).append_row(m.row(), value_input_option='RAW')
            except Exception:
                raise HTTPException(503, 'Penyimpanan belum terkonfirmasi. Muat ulang daftar; jangan langsung menambahkan ulang.')
            return asdict(m)

    def update(self, email, role, active, version, actor):
        with _lock:
            records, _ = self.initialize(actor)
            email = email.strip().lower()
            index = next((i for i, m in enumerate(records) if m.email == email), None)
            if index is None:
                raise HTTPException(404, 'Pengguna tidak ditemukan.')
            previous = records[index]
            if previous.version != version:
                raise HTTPException(409, 'Pengguna sudah diubah. Muat ulang daftar lalu coba lagi.')
            if email == actor.email and (not active or role != 'admin'):
                raise HTTPException(400, 'Anda tidak dapat menonaktifkan atau menurunkan peran akun sendiri.')
            m = replace(previous, role=role, active=active, version=version + 1,
                        updated_at=datetime.now(timezone.utc).isoformat(), updated_by=actor.email)
            proposed = records.copy(); proposed[index] = m
            if not any(u.active and u.role == 'admin' for u in proposed):
                raise HTTPException(400, 'Admin aktif terakhir tidak boleh dinonaktifkan.')
            validate_records(proposed)
            try:
                # Locate by email again, not by compacted record index (blank rows are allowed).
                ws = self.sheet.worksheet(TAB)
                rows = ws.get_all_values()
                row_num = next(i + 1 for i, row in enumerate(rows[1:], start=1) if row and row[0] == email)
                ws.update(range_name=f'A{row_num}:G{row_num}', values=[m.row()], value_input_option='RAW')
            except Exception:
                raise HTTPException(503, 'Perubahan belum terkonfirmasi. Muat ulang daftar sebelum mencoba lagi.')
            return asdict(m)
