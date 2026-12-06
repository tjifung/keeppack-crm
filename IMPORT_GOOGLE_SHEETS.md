# Import prospek dari Google Sheets

1. Buka tab `Leads` dan unduh sebagai CSV.
2. Login ke Keeppack CRM dengan akun admin, lalu buka halaman **Prospek**.
3. Buka **Impor data dari Google Sheets**, pilih CSV, tinjau pratinjau, lalu klik **Impor prospek**.

CSV harus memiliki kolom `company_name` dan `contact_name`. Kolom lainnya dipetakan memakai nama header Leads, seperti `contact_email`, `contact_phone`, `status`, `source`, `notes`, `owner`, `inbound_date`, dan `next_follow_up`. Kolom sistem seperti `lead_id`, skor, status enrichment, dan cap waktu dibuat ulang oleh CRM.

Baris yang email atau nomor teleponnya cocok dengan prospek yang terlihat di CRM dilewati. Setiap baris lainnya dikirim melalui API CRM dengan autentikasi akun admin. Jika sebagian impor gagal, hasil impor menunjukkan jumlah yang berhasil dan gagal. Periksa hasil impor sebelum mengulang untuk menghindari baris ganda.
