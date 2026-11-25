from copy import deepcopy
from datetime import date, datetime, timezone
import pytest
import gspread
from fastapi import HTTPException
from fastapi.testclient import TestClient
from api.users import UserDirectory, HEADERS, MARKER
from api.team import Principal, ScopedCRMManager, identify
from api.server import app
from api.deps import get_crm_session
from api.followups import build_followups
from src.crm.models import Lead, LeadStatus

ADMIN = Principal('admin@example.test', 'admin', 'Admin')
DIAN = Principal('dian@example.test', 'sales', 'Dian')

class FakeWorksheet:
    def __init__(self, rows): self.rows = deepcopy(rows); self.writes = []
    def get_all_values(self): return deepcopy(self.rows)
    def append_row(self, row, value_input_option):
        self.writes.append(value_input_option); self.rows.append(row)
    def update(self, range_name, values, value_input_option):
        self.writes.append(value_input_option)
        n = int(range_name.split(':')[0][1:]); self.rows[n-1] = values[0]

class FakeSpreadsheet:
    def __init__(self): self.ws = None; self.marker = False; self.fail = False
    def worksheet(self, title):
        if self.fail: raise RuntimeError('quota')
        if self.ws is None: raise gspread.exceptions.WorksheetNotFound(title)
        return self.ws
    def fetch_sheet_metadata(self):
        return {'developerMetadata': [{'metadataKey': MARKER}]} if self.marker else {}
    def batch_update(self, body):
        requests = body['requests']
        assert len(requests) == 3
        rows = requests[1]['updateCells']['rows']
        self.ws = FakeWorksheet([[v['userEnteredValue']['stringValue'] for v in row['values']] for row in rows])
        self.marker = True

@pytest.fixture
def directory():
    return UserDirectory(FakeSpreadsheet(), lambda: {p.email: p for p in (ADMIN, DIAN)})

def denied(call, code):
    with pytest.raises(HTTPException) as e: call()
    assert e.value.status_code == code

def test_bootstrap_copies_members_once(directory):
    assert directory.load()[1] is False
    users, initialized = directory.initialize(ADMIN)
    assert initialized and {u.email for u in users} == {ADMIN.email, DIAN.email}
    directory.seed = lambda: (_ for _ in ()).throw(AssertionError('must not use env after init'))
    assert len(directory.active_members()) == 2

def test_sales_cannot_initialize(directory): denied(lambda: directory.initialize(DIAN), 403)
def test_deleted_tab_never_revives_env(directory):
    directory.initialize(ADMIN); directory.sheet.ws = None
    denied(directory.load, 503)
def test_unreadable_tab_never_falls_back(directory):
    directory.sheet.fail = True; denied(directory.load, 503)
def test_invalid_rows_fail_closed(directory):
    directory.initialize(ADMIN); directory.sheet.ws.rows[1][3] = 'yes'
    denied(directory.active_members, 503)
def test_missing_header_fails_closed(directory):
    directory.initialize(ADMIN); directory.sheet.ws.rows[0] = ['bad']
    denied(directory.load, 503)
def test_add_user_raw_and_duplicate_case_blocked(directory):
    m = directory.create('NEW@example.test', '=Nama PIC', 'sales', ADMIN)
    assert m['email'] == 'new@example.test'
    assert directory.sheet.ws.writes == ['RAW']
    denied(lambda: directory.create('new@example.test', 'Other', 'sales', ADMIN), 409)
    denied(lambda: directory.create('other@example.test', '=nama pic', 'sales', ADMIN), 409)
def test_deactivate_and_reactivate_without_recreating(directory):
    directory.initialize(ADMIN)
    directory.update(DIAN.email, 'sales', False, 0, ADMIN)
    assert DIAN.email not in directory.active_members()
    denied(lambda: directory.create(DIAN.email, 'Dian Baru', 'sales', ADMIN), 409)
    denied(lambda: directory.create('other@example.test', 'Dian', 'sales', ADMIN), 409)
    directory.update(DIAN.email, 'sales', True, 1, ADMIN)
    assert DIAN.email in directory.active_members()
def test_stale_save_and_self_lockout_blocked(directory):
    directory.initialize(ADMIN)
    denied(lambda: directory.update(ADMIN.email, 'sales', True, 0, ADMIN), 400)
    denied(lambda: directory.update(ADMIN.email, 'admin', False, 0, ADMIN), 400)
    directory.update(DIAN.email, 'admin', True, 0, ADMIN)
    denied(lambda: directory.update(DIAN.email, 'sales', True, 0, ADMIN), 409)
def test_blank_rows_do_not_overwrite_another_user(directory):
    directory.initialize(ADMIN); directory.sheet.ws.rows.insert(2, [])
    directory.update(DIAN.email, 'sales', False, 0, ADMIN)
    assert directory.sheet.ws.rows[1][0] == ADMIN.email
    assert directory.sheet.ws.rows[3][3] == 'false'
def test_demoted_actor_cannot_write_using_old_principal(directory):
    directory.initialize(ADMIN)
    directory.update(DIAN.email, 'admin', True, 0, ADMIN)
    directory.update(ADMIN.email, 'sales', True, 0, Principal(DIAN.email, 'admin', 'Dian'))
    denied(lambda: directory.create('x@example.test', 'X', 'sales', ADMIN), 403)
def test_existing_google_token_rechecked_against_directory(directory, monkeypatch):
    monkeypatch.setenv('GOOGLE_CLIENT_ID', 'client')
    monkeypatch.setattr('api.team.id_token.verify_oauth2_token', lambda *a: {'email': DIAN.email, 'email_verified': True})
    assert identify('old-token', directory).owner == 'Dian'
    directory.update(DIAN.email, 'sales', False, 0, ADMIN)
    denied(lambda: identify('old-token', directory), 403)

@pytest.fixture
def client(directory):
    class CRM:
        principal = ADMIN
        def get_leads(self): return []
    crm = CRM(); crm.directory = directory
    app.dependency_overrides[get_crm_session] = lambda: crm
    with TestClient(app) as c: yield c, crm
    app.dependency_overrides.clear()

def test_api_sales_cannot_read_or_write_users(client):
    c, crm = client; crm.principal = DIAN
    assert c.get('/api/team/users').status_code == 403
    assert c.post('/api/team/users/initialize').status_code == 403
    assert c.post('/api/team/users', json={'email':'a@example.com','owner':'A','role':'admin'}).status_code == 403
    assert c.put('/api/team/users/admin@example.test', json={'role':'sales','active':False,'version':0}).status_code == 403

def test_api_rejects_extra_fields_and_bad_email(client):
    c, _ = client
    assert c.post('/api/team/users', json={'email':'not-email','owner':'X'}).status_code == 422
    assert c.post('/api/team/users', json={'email':'x@example.com','owner':'  '}).status_code == 422
    assert c.put('/api/team/users/admin@example.test', json={'role':'admin','active':True,'version':0,'owner':'Hijack'}).status_code == 422

def test_api_membership_roundtrip(client):
    c, _ = client
    assert c.get('/api/team/users').json()['initialized'] is False
    assert c.post('/api/team/users/initialize').json()['initialized'] is True
    created = c.post('/api/team/users', json={'email':'new@example.com','owner':'Baru'}).json()
    assert created['role'] == 'sales'
    assert c.put('/api/team/users/new@example.com', json={'role':'sales','active':False,'version':1}).status_code == 200
    assert len(c.get('/api/team/users').json()['users']) == 3

def test_followup_wib_boundary_and_windows():
    # 17:01 UTC is already Nov 26 in Jakarta.
    leads = [Lead(company_name=str(n), contact_name='C', next_follow_up=date(2026,11,26), next_action='Call') for n in range(2)]
    leads += [Lead(company_name='Overdue',contact_name='C',next_follow_up=date(2026,11,25)),
              Lead(company_name='7 days',contact_name='C',next_follow_up=date(2026,12,3)),
              Lead(company_name='Too late',contact_name='C',next_follow_up=date(2026,12,4)),
              Lead(company_name='Onboard',contact_name='C',onboarding_date=date(2026,12,26)),
              Lead(company_name='Past onboard',contact_name='C',onboarding_date=date(2026,11,25)),
              Lead(company_name='Lost',contact_name='C',status=LeadStatus.LOST,next_follow_up=date(2026,11,26))]
    result = build_followups(leads, datetime(2026,11,25,17,1,tzinfo=timezone.utc))
    assert result['as_of'] == '2026-11-26'
    assert {k:len(v) for k,v in result['groups'].items()} == {'overdue':1,'today':2,'upcoming':1,'onboarding':1}

def test_followup_endpoint_uses_manager_scope(client):
    c, crm = client
    crm.principal = DIAN
    crm.get_leads = lambda: [Lead(lead_id='own',company_name='Own',contact_name='C',owner='Dian',next_follow_up=date(2000,1,1))]
    result = c.get('/api/follow-ups').json()
    assert result['role'] == 'sales'
    assert [r['lead_id'] for r in result['groups']['overdue']] == ['own']

def test_inactive_owner_data_preserved_and_reassignment_blocked(directory):
    class Store:
        gc = None
        def __init__(self): self.rows = [Lead.headers(), Lead(lead_id='d',company_name='Original',contact_name='C',owner='Dian').to_row()]
        def read_data(self, sheet, tab): return self.rows
        def update_row(self, sheet, n, row, tab): self.rows[n-1] = row
    directory.update(DIAN.email, 'sales', False, 0, ADMIN)
    crm = ScopedCRMManager(Store(), 'test', ADMIN, directory)
    lead = crm.get_lead('d'); lead.contact_name = 'Updated'
    assert crm.update_lead(lead)
    assert crm.get_lead('d').owner == 'Dian'
    denied(lambda: crm.check_owner('Dian'), 400)
    lead = crm.get_lead('d'); lead.owner = 'Admin'
    assert crm.update_lead(lead)
    assert crm.get_lead('d').owner == 'Admin'
