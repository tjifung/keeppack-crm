#!/usr/bin/env python3
"""Local-only configuration wizard; no network calls and no secret logging."""
import getpass,json,os,re,secrets,shlex,subprocess,sys
from pathlib import Path
SHEET_ID='1ZomLlypN0kRZaaIV71JE6yTcgqhmmkZgrAn2hBwx3oc'
SERVICE_EMAIL='keeppack-crm@keeppack-crm.iam.gserviceaccount.com'
def quoted(v):
    if any(c in v for c in ["'",'\n','\r','\x00']):raise ValueError('Nilai konfigurasi mengandung karakter yang tidak didukung.')
    return "'"+v+"'"
def build_configs(info,client_id,client_secret,admin_email):
    if not isinstance(info,dict) or info.get('type')!='service_account' or info.get('client_email')!=SERVICE_EMAIL:raise ValueError('Pilih JSON akun layanan Keeppack, bukan JSON OAuth client.')
    if not str(info.get('private_key','')).startswith('-----BEGIN PRIVATE KEY-----'):raise ValueError('JSON akun layanan tidak memuat private key.')
    if not re.fullmatch(r'[A-Za-z0-9_-]+\.apps\.googleusercontent\.com',client_id):raise ValueError('Client ID harus berakhiran .apps.googleusercontent.com.')
    if not re.fullmatch(r'[A-Za-z0-9_-]{10,300}',client_secret):raise ValueError('Format Client Secret tidak sesuai; salin kembali dari Google Cloud.')
    if not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',admin_email):raise ValueError('Email admin tidak valid.')
    packed=json.dumps(info,separators=(',',':'),ensure_ascii=True)
    members=json.dumps({admin_email.lower():{'role':'admin','owner':'Tji Fung'}},separators=(',',':'))
    server='\n'.join(['# Pribadi: jangan commit atau kirim file ini.','GOOGLE_CLIENT_ID='+client_id,'KEEPPACK_TEST_SHEET_ID='+SHEET_ID,'GOOGLE_SERVICE_ACCOUNT_JSON='+quoted(packed),'KEEPPACK_USERS_JSON='+quoted(members),'CRM_ALLOWED_ORIGINS=http://localhost:3026',''])
    web='\n'.join(['# Pribadi: jangan commit atau kirim file ini.','GOOGLE_CLIENT_ID='+client_id,'GOOGLE_CLIENT_SECRET='+quoted(client_secret),'AUTH_SECRET='+secrets.token_urlsafe(48),'NEXTAUTH_URL=http://localhost:3026','AUTH_TRUST_HOST=true',''])
    return server,web

def choose_json():
    if sys.platform=='darwin':
        r=subprocess.run(['osascript','-e','POSIX path of (choose file with prompt "Pilih JSON akun layanan Keeppack yang diunduh dari Google Cloud")'],capture_output=True,text=True)
        if r.returncode==0 and r.stdout.strip():return Path(r.stdout.strip())
        raise ValueError('Pemilihan file dibatalkan; konfigurasi belum ditulis.')
    values=shlex.split(input('Path JSON akun layanan (boleh seret file ke terminal): ').strip())
    if len(values)!=1:raise ValueError('Masukkan satu path file JSON.')
    return Path(values[0]).expanduser()

def install_configs(root,server,web):
    paths=[root/'keeppack/server.env',root/'keeppack/web.env']
    if any(p.exists() for p in paths):raise ValueError('File .env sudah ada; tidak ditimpa. Beri tahu status ini tanpa mengirim isi file.')
    ignore=root/'.gitignore';old=ignore.read_text() if ignore.exists() else ''
    extra=[s for s in ['**/*.env','**/service-account*.json','**/credentials*.json','**/token*.json'] if s not in old.splitlines()]
    if extra:
        with ignore.open('a') as f:f.write('\n# Local credentials: never commit\n'+'\n'.join(extra)+'\n')
    written=[]
    try:
        for path,contents in zip(paths,[server,web]):
            fd=os.open(str(path),os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600);written.append(path)
            with os.fdopen(fd,'w') as f:f.write(contents)
    except Exception:
        for path in written:path.unlink(missing_ok=True)
        raise ValueError('Konfigurasi gagal ditulis. Periksa izin folder lalu coba lagi.')

def main():
    if not sys.stdin.isatty():raise ValueError("Jalankan dari Terminal VS Code yang interaktif.")
    root=Path.cwd()
    if not (root/'compose.yaml').is_file() or not (root/'keeppack').is_dir():raise ValueError('Buka terminal di folder sheety-keeppack yang memuat compose.yaml.')
    if any((root/'keeppack'/n).exists() for n in ['server.env','web.env']):raise ValueError('File konfigurasi sudah ada; tidak ditimpa. Beri tahu status ini tanpa mengirim isinya.')
    print('Konfigurasi KEEPPACK secara lokal; script tidak mengirim data ke jaringan.')
    path=choose_json()
    try:info=json.loads(path.read_text())
    except (OSError,UnicodeError,json.JSONDecodeError):raise ValueError('File JSON tidak bisa dibaca. Pilih JSON akun layanan dari Google Cloud.')
    cid=input('Google OAuth Client ID: ').strip()
    secret=getpass.getpass('Google OAuth Client Secret (tidak ditampilkan): ').strip()
    admin=input('Email Google admin [tjifung@gmail.com]: ').strip() or 'tjifung@gmail.com'
    server,web=build_configs(info,cid,secret,admin);install_configs(root,server,web)
    print('\nKONFIGURASI SELESAI: keeppack/server.env dan keeppack/web.env dibuat secara lokal.')
    print('Admin: '+admin+'. Sheet uji sudah ditetapkan. Secret tidak ditampilkan.')
    print('Selanjutnya jalankan: docker compose build')
    print('Jangan kirim isi .env, JSON key, atau Client Secret ke chat.')
if __name__=='__main__':
    try:main()
    except (ValueError,EOFError,KeyboardInterrupt) as e:
        print('\n'+(str(e) if isinstance(e,ValueError) else 'Dibatalkan.'));sys.exit(1)
