"""Keeppack's single-workspace authorization. No Sheet access is granted to sales."""
import json
import os
from dataclasses import dataclass
from fastapi import HTTPException
from google.oauth2 import id_token, service_account
from google.auth.transport.requests import Request
from src.crm.manager import CRMManager
from src.sheets import SheetManager
import gspread

@dataclass(frozen=True)
class Principal:
    email: str
    role: str
    owner: str

def members():
    try:
        raw = json.loads(os.environ['KEEPPACK_USERS_JSON'])
        if not isinstance(raw, dict) or not raw:
            raise ValueError()
        result = {}
        for email, entry in raw.items():
            role, owner = entry['role'], entry['owner'].strip()
            if role not in ('admin', 'sales') or not owner:
                raise ValueError()
            result[email.strip().lower()] = Principal(email.strip().lower(), role, owner)
        names = [p.owner.casefold() for p in result.values()]
        if len(names) != len(set(names)):
            raise ValueError()
        return result
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(503, 'Konfigurasi anggota CRM belum lengkap.')

def identify(token, directory=None):
    client_id = os.getenv('GOOGLE_CLIENT_ID', '')
    if not client_id:
        raise HTTPException(503, 'Google login belum dikonfigurasi.')
    try:
        claims = id_token.verify_oauth2_token(token, Request(), client_id)
    except Exception:
        raise HTTPException(401, 'Login Google tidak valid atau sudah berakhir.')
    if claims.get('email_verified') is not True:
        raise HTTPException(401, 'Email Google belum terverifikasi.')
    user = (directory.active_members() if directory else members()).get(str(claims.get('email', '')).lower())
    if not user:
        raise HTTPException(403, 'Akun ini belum diberi akses CRM Keeppack.')
    return user

class ScopedCRMManager(CRMManager):
    def __init__(self, sm, sheet_name, principal, directory=None):
        super().__init__(sm, sheet_name)
        self.principal = principal
        self.directory = directory

    def team_members(self):
        return self.directory.active_members() if self.directory else members()

    def permitted(self, lead):
        return self.principal.role == 'admin' or (lead.owner or '').strip().casefold() == self.principal.owner.casefold()

    def require_lead(self, lead_id):
        lead = self.get_lead(lead_id)
        if lead is None:
            raise HTTPException(404, 'Prospek tidak ditemukan atau tidak diizinkan.')
        return lead

    def check_owner(self, owner):
        if self.principal.role != 'admin':
            if owner and owner.strip().casefold() != self.principal.owner.casefold():
                raise HTTPException(403, 'Hanya admin boleh memindahkan PIC.')
            return self.principal.owner
        if owner and owner.casefold() not in {p.owner.casefold() for p in self.team_members().values()}:
            raise HTTPException(400, 'PIC belum terdaftar sebagai anggota CRM.')
        return owner

    def get_leads(self):
        return [lead for lead in super().get_leads() if self.permitted(lead)]

    def add_lead(self, lead):
        lead.owner = self.check_owner(lead.owner or self.principal.owner)
        self.validate_prospect(lead)
        return super().add_lead(lead)

    @staticmethod
    def validate_prospect(lead):
        if not lead.company_name.strip() or not lead.contact_name.strip():
            raise HTTPException(400, 'Nama perusahaan dan kontak wajib diisi.')
        if bool((lead.next_action or '').strip()) != bool(lead.next_follow_up):
            raise HTTPException(400, 'Isi tindakan dan tanggal follow-up bersamaan, atau kosongkan keduanya.')
        if lead.status.value == 'Lost' and not (lead.loss_reason or '').strip():
            raise HTTPException(400, 'Alasan kehilangan prospek wajib diisi untuk status Lost.')

    def update_lead(self, lead):
        previous = self.require_lead(lead.lead_id)
        if self.principal.role != "admin" or lead.owner != previous.owner:
            lead.owner = self.check_owner(lead.owner)
        self.validate_prospect(lead)
        return super().update_lead(lead)

    def delete_lead(self, lead_id):
        raise HTTPException(403, 'Penghapusan prospek dinonaktifkan pada uji coba Keeppack.')

    def get_opportunities(self):
        allowed = {lead.lead_id for lead in self.get_leads()}
        return [opp for opp in super().get_opportunities() if opp.lead_id in allowed]

    def add_opportunity(self, opp):
        lead = self.require_lead(opp.lead_id)
        opp.owner = lead.owner
        return super().add_opportunity(opp)

    def update_opportunity(self, opp):
        previous = self.get_opportunity(opp.opp_id)
        if previous is None:
            raise HTTPException(404, 'Peluang tidak diizinkan.')
        # Sales cannot relink a deal to a different lead, even if both are owned.
        if self.principal.role != 'admin' and previous.lead_id != opp.lead_id:
            raise HTTPException(403, 'Hanya admin boleh memindahkan peluang.')
        lead = self.require_lead(opp.lead_id)
        opp.owner = lead.owner
        return super().update_opportunity(opp)

    def delete_opportunity(self, opp_id):
        raise HTTPException(403, 'Penghapusan peluang dinonaktifkan pada uji coba Keeppack.')

    def get_activities(self, lead_id=None, opp_id=None):
        allowed_leads = {lead.lead_id for lead in self.get_leads()}
        allowed_opps = {opp.opp_id for opp in self.get_opportunities()}
        return [a for a in super().get_activities(lead_id, opp_id)
                if a.lead_id in allowed_leads and (not a.opp_id or a.opp_id in allowed_opps)]

    def log_activity(self, activity):
        self.require_lead(activity.lead_id)
        if activity.opp_id:
            opp = self.get_opportunity(activity.opp_id)
            if opp is None or opp.lead_id != activity.lead_id:
                raise HTTPException(404, 'Peluang tidak sesuai prospek.')
        activity.created_by = self.principal.email
        return super().log_activity(activity)

    def enrich_lead(self, lead_id):
        # No automated external data/AI transmissions in this adaptation.
        self.require_lead(lead_id)
        return None

    def analyze_deal(self, opp_id):
        raise HTTPException(501, 'Analisis AI tidak diaktifkan pada versi uji coba.')

def team_session(authorization, requested_sheet):
    if not authorization or not authorization.startswith('Bearer '):
        raise HTTPException(401, 'Login diperlukan.')
    sheet_id = os.getenv('KEEPPACK_TEST_SHEET_ID', '')
    original_id = '1_5zTBJtzSNfjcrknzMr6w1qX7hFFfHjJNBy2nkqTaF0'
    if not sheet_id or sheet_id == original_id:
        raise HTTPException(503, 'Gunakan Sheet uji terpisah, bukan CRM aktif Keeppack.')
    if requested_sheet and requested_sheet != sheet_id:
        raise HTTPException(403, 'Akses spreadsheet lain tidak diizinkan.')
    try:
        info = json.loads(os.environ['GOOGLE_SERVICE_ACCOUNT_JSON'])
        creds = service_account.Credentials.from_service_account_info(info, scopes=['https://www.googleapis.com/auth/spreadsheets'])
    except (KeyError, ValueError, TypeError):
        raise HTTPException(503, 'Koneksi Google Sheets server belum dikonfigurasi.')
    from api.users import UserDirectory
    try:
        gc = gspread.authorize(creds)
        directory = UserDirectory(gc.open_by_key(sheet_id), members)
    except Exception:
        raise HTTPException(503, 'Sheet uji tidak dapat dibuka. Periksa akses service account.')
    principal = identify(authorization[7:].strip(), directory)
    return ScopedCRMManager(SheetManager(gc), "https://docs.google.com/spreadsheets/d/" + sheet_id + "/edit", principal, directory)
