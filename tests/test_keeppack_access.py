import asyncio
import json
import pytest
from fastapi import HTTPException
from api.deps import get_crm_session
from api.team import ScopedCRMManager, Principal, members, identify, team_session
from src.crm.models import Lead, Opportunity, Activity

class Store:
    gc = None
    def __init__(self):
        self.data={'Leads':[Lead.headers()]+[Lead(lead_id='d',company_name='Contoh Dian',contact_name='Kontak Uji A',owner='Dian').to_row(),Lead(lead_id='r',company_name='Contoh Rizky',contact_name='Kontak Uji B',owner='Rizky').to_row()], 'Opportunities':[Opportunity.headers()], 'Activities':[Activity.headers()]}
    def read_data(self, sheet, tab):return self.data[tab]
    def append_row(self, sheet, row, tab):self.data[tab].append(row)
    def update_row(self, sheet, index, row, tab):self.data[tab][index-1]=row

@pytest.fixture
def crm(monkeypatch):
    monkeypatch.setenv('KEEPPACK_USERS_JSON',json.dumps({'dian@example.test':{'role':'sales','owner':'Dian'},'rizky@example.test':{'role':'sales','owner':'Rizky'},'admin@example.test':{'role':'admin','owner':'Admin'}}))
    return ScopedCRMManager(Store(), 'test', Principal('dian@example.test','sales','Dian'))

def denied(fn,status):
    with pytest.raises(HTTPException) as e:fn()
    assert e.value.status_code==status

def test_missing_auth_never_loads_server_credentials(monkeypatch):
    monkeypatch.delenv('KEEPPACK_TEAM_MODE', raising=False)
    denied(lambda:asyncio.run(get_crm_session(None,None)),401)
def test_sales_reads_only_own(crm):assert [l.lead_id for l in crm.get_leads()]==['d']
def test_sales_id_guess_hidden(crm):assert crm.get_lead('r') is None
def test_sales_cannot_change_other_lead(crm):denied(lambda:crm.update_lead(Lead(lead_id='r',company_name='attack',contact_name='test',owner='Dian')),404)
def test_sales_cannot_reassign(crm):denied(lambda:crm.update_lead(Lead(lead_id='d',company_name='test',contact_name='test',owner='Rizky')),403)
def test_create_assigns_signed_in_pic(crm):assert crm.add_lead(Lead(company_name='Nieuw',contact_name='X')).owner=='Dian'
def test_create_for_other_pic_blocked(crm):denied(lambda:crm.add_lead(Lead(company_name='Attack',contact_name='X',owner='Rizky')),403)
def test_admin_can_read_and_transfer(crm):
    crm.principal=Principal('admin@example.test','admin','Admin')
    assert len(crm.get_leads())==2
    lead=crm.get_lead('d');lead.owner='Rizky';assert crm.update_lead(lead)
    crm.principal=Principal('dian@example.test','sales','Dian');assert crm.get_leads()==[]
def test_admin_cannot_assign_unregistered_pic(crm):
    crm.principal=Principal('admin@example.test','admin','Admin');denied(lambda:crm.add_lead(Lead(company_name='Test',contact_name='X',owner='Unknown')),400)
def test_delete_disabled(crm):denied(lambda:crm.delete_lead('d'),403)
def test_related_opportunity_blocks_foreign_lead(crm):denied(lambda:crm.add_opportunity(Opportunity(lead_id='r',title='Forbidden')),404)
def test_related_activity_blocks_foreign_lead(crm):denied(lambda:crm.log_activity(Activity(lead_id='r',subject='Forbidden')),404)
def test_activity_actor_cannot_be_spoofed(crm):assert crm.log_activity(Activity(lead_id='d',subject='Test',created_by='fake')).created_by=='dian@example.test'
def test_dashboard_filtered(crm):assert crm.get_pipeline_summary()['total_leads']==1
def test_duplicate_pic_members_rejected(monkeypatch):
    monkeypatch.setenv('KEEPPACK_USERS_JSON',json.dumps({'a@example.test':{'role':'sales','owner':'Dian'},'b@example.test':{'role':'sales','owner':'dian'}}));denied(members,503)
def test_invalid_google_token_rejected(monkeypatch):
    monkeypatch.setenv('GOOGLE_CLIENT_ID','expected-client');monkeypatch.setattr('api.team.id_token.verify_oauth2_token',lambda *args: (_ for _ in ()).throw(ValueError()));denied(lambda:identify('forged'),401)
def test_verified_identity_not_in_allowlist_rejected(crm,monkeypatch):
    monkeypatch.setenv('GOOGLE_CLIENT_ID','expected-client');monkeypatch.setattr('api.team.id_token.verify_oauth2_token',lambda *args:{'email':'outsider@example.test','email_verified':True});denied(lambda:identify('verified'),403)
def test_sheet_selector_cannot_escape_fixed_sheet(crm,monkeypatch):
    monkeypatch.setattr('api.team.identify',lambda token:crm.principal);monkeypatch.setenv('KEEPPACK_TEST_SHEET_ID','test-sheet');denied(lambda:team_session('Bearer test','another-sheet'),403)
def test_active_keeppack_sheet_is_blocked(crm,monkeypatch):
    monkeypatch.setattr('api.team.identify',lambda token:crm.principal);monkeypatch.setenv('KEEPPACK_TEST_SHEET_ID','1_5zTBJtzSNfjcrknzMr6w1qX7hFFfHjJNBy2nkqTaF0');denied(lambda:team_session('Bearer test',None),503)

def test_api_list_search_dashboard_are_scoped(crm):
    from fastapi.testclient import TestClient
    from api.server import app
    app.dependency_overrides[get_crm_session]=lambda:crm
    try:
        with TestClient(app) as client:
            leads=client.get('/api/leads').json()
            assert leads['count']==1 and leads['leads'][0]['lead_id']=='d'
            assert client.get('/api/leads/r').status_code==404
            assert client.get('/api/search?q=Rizky').json()['total']==0
            assert client.get('/api/dashboard').json()['total_leads']==1
    finally:app.dependency_overrides.clear()

def test_api_sales_cannot_reassign(crm):
    from fastapi.testclient import TestClient
    from api.server import app
    app.dependency_overrides[get_crm_session]=lambda:crm
    try:
        with TestClient(app) as client:
            assert client.put('/api/leads/d',json={'owner':'Rizky'}).status_code==403
    finally:app.dependency_overrides.clear()

def test_api_anonymous_denied_even_with_service_credentials(monkeypatch):
    from fastapi.testclient import TestClient
    from api.server import app
    monkeypatch.setenv('KEEPPACK_TEAM_MODE','true')
    monkeypatch.setenv('GOOGLE_SERVICE_ACCOUNT_JSON','{}')
    with TestClient(app) as client:
        for path in ['/api/leads','/api/dashboard','/api/pipeline','/api/activities','/api/search?q=x']:
            assert client.get(path).status_code==401


def test_keeppack_columns_preserve_old_row_positions():
    from datetime import date
    lead = Lead(company_name='Roundtrip', contact_name='Contact', owner='Dian',
                inbound_date=date(2030, 1, 2), onboarding_date=date(2030, 2, 3),
                next_action='Kirim proposal', next_follow_up=date(2030, 1, 4),
                location='Kamal', channel='Google Ads', loss_reason='Harga')
    row = lead.to_row()
    assert len(row) == len(Lead.headers()) == 26
    assert row[18] == 'Dian' and row[19] == '2030-01-02'
    assert Lead.from_row(row).model_dump() == lead.model_dump()
    old = Lead.from_row(row[:19])
    assert old.owner == 'Dian' and old.company_name == 'Roundtrip'
    assert old.inbound_date is None and old.next_action is None


def test_future_dates_save_and_clear_through_api(crm):
    from fastapi.testclient import TestClient
    from api.server import app
    app.dependency_overrides[get_crm_session] = lambda: crm
    try:
        with TestClient(app) as client:
            result = client.post('/api/leads', json={
                'company_name':'Tanggal Masa Depan', 'contact_name':'Kontak',
                'inbound_date':'2030-01-02', 'onboarding_date':'2030-02-03',
                'next_action':'Hubungi', 'next_follow_up':'2030-01-04',
                'location':'Kamal', 'channel':'Google Ads',
            })
            assert result.status_code == 201
            lead_id = result.json()['lead_id']
            assert client.get(f'/api/leads/{lead_id}').json()['onboarding_date'] == '2030-02-03'
            result = client.put(f'/api/leads/{lead_id}',json={
                'inbound_date':None, 'onboarding_date':None,
                'next_action':'', 'next_follow_up':None,
            })
            assert result.status_code == 200
            saved = client.get(f'/api/leads/{lead_id}').json()
            assert saved['inbound_date'] is None and saved['next_follow_up'] is None
            assert saved['channel'] == 'Google Ads' and saved['owner'] == 'Dian'
    finally:
        app.dependency_overrides.clear()


def test_follow_up_and_lost_validation(crm):
    from fastapi.testclient import TestClient
    from api.server import app
    app.dependency_overrides[get_crm_session] = lambda: crm
    try:
        with TestClient(app) as client:
            for data in [{'next_action':'Hubungi'}, {'next_follow_up':'2030-01-01'}, {'status':'Lost'}]:
                assert client.put('/api/leads/d',json=data).status_code == 400
            assert client.put('/api/leads/d',json={'status':'Lost','loss_reason':'Tidak cocok layanan'}).status_code == 200
            assert client.put('/api/leads/d',json={'onboarding_date':'2030-02-31'}).status_code == 422
    finally:
        app.dependency_overrides.clear()


def test_pic_options_follow_authenticated_role(crm):
    from fastapi.testclient import TestClient
    from api.server import app
    app.dependency_overrides[get_crm_session] = lambda: crm
    try:
        with TestClient(app) as client:
            assert client.get('/api/team/context').json() == {'role':'sales','owner':'Dian','owners':['Dian']}
            crm.principal = Principal('admin@example.test','admin','Admin')
            context = client.get('/api/team/context').json()
            assert context['owners'] == ['Admin','Dian','Rizky']
            assert 'email' not in context
            new = client.post('/api/leads',json={'company_name':'Admin entry','contact_name':'X'}).json()
            assert new['owner'] == 'Admin'
    finally:
        app.dependency_overrides.clear()
