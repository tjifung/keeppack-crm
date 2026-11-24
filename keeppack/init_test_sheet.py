"""Explicitly initialize Sheety tabs in an EMPTY test spreadsheet. Never the live CRM."""
import os,json,sys
sys.path.insert(0,os.path.dirname(os.path.dirname(__file__)))
import gspread
from google.oauth2.service_account import Credentials
from src.crm.models import Lead,Opportunity,Activity
sid=os.environ.get('KEEPPACK_TEST_SHEET_ID','')
if not sid or sid=='1_5zTBJtzSNfjcrknzMr6w1qX7hFFfHjJNBy2nkqTaF0':raise SystemExit('ID harus Sheet uji terpisah.')
if '--initialize-empty' not in sys.argv:raise SystemExit('Tambahkan --initialize-empty setelah memilih spreadsheet uji kosong.')
c=Credentials.from_service_account_info(json.loads(os.environ['GOOGLE_SERVICE_ACCOUNT_JSON']),scopes=['https://www.googleapis.com/auth/spreadsheets'])
sh=gspread.authorize(c).open_by_key(sid)
if any(
    cell != ''
    for w in sh.worksheets()
    for row in w.get_all_values(value_render_option='FORMULA')
    for cell in row
):
    raise SystemExit('Sheet tidak kosong; dihentikan tanpa mengubah data.')
for name,model in [('Leads',Lead),('Opportunities',Opportunity),('Activities',Activity)]:
 w=next((x for x in sh.worksheets() if x.title==name),None) or sh.add_worksheet(title=name,rows=1000,cols=26)
 w.update([model.headers()], 'A1',value_input_option='RAW')
print('Tiga tab Sheety siap di Sheet uji. Tidak ada data CRM aktif yang diimpor.')
