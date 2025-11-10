Prediksi Kelulusan Mahasiswa — Dokumentasi Lengkap

Dokumentasi ini menjelaskan keseluruhan sistem aplikasi prediksi kelulusan mahasiswa yang ada di workspace.
Tujuan dokumen ini adalah memberikan gambaran arsitektur, alur data, penjelasan modul penting, cara menjalankan, pengujian, serta pedoman debugging dan deployment.

## Ringkasan proyek

Proyek ini adalah aplikasi web berbasis Flask yang menyediakan layanan prediksi kelulusan mahasiswa menggunakan model machine learning (SVM). Fitur utama:
- Autentikasi pengguna (role: DOSEN, MAHASISWA)
- Upload data akademik (Excel/CSV)
- Layanan API untuk prediksi single/batch (`/api/predict`, `/api/model_info`)
- Penyimpanan hasil prediksi ke database
- Pipeline pelatihan dan analisis (di `model/pipeline.py`) yang menghasilkan model dan artefak penelitian

Proyek dirancang untuk:
- Memisahkan logika web (routes, templates) dari layanan ML (`app/services/prediction.py`)
- Mudah diuji dan dijalankan secara lokal serta dapat dideploy menggunakan gunicorn

## Struktur repositori (ringkasan)

- `run.py` — entry-point aplikasi Flask untuk development
- `manage.py` — CLI helper (alembic migrations, create sample users)
- `requirements.txt` — daftar dependensi
- `app/` — paket aplikasi Flask
	- `__init__.py` — factory `create_app`, inisialisasi ekstensi
	- `config.py` — konfigurasi environment (development/testing/production)
	- `models.py` — definisi semua model database (User, Profile, Mahasiswa, Prediksi, NilaiAkademik, dsb.)
	- `routes/` — blueprint untuk `auth`, `core`, `dosen`, `mahasiswa`
	- `services/` — layanan terpisah untuk upload, email, dan prediction (ML)
- `model/pipeline.py` — notebook/skrip pelatihan, evaluasi, visualisasi, dan penyimpanan model
- `uploads/` — lokasi file hasil upload dan beberapa artefak model yang disimpan
- `instance/kelulusan.db` — contoh SQLite DB untuk local/instance
- `skripsi/` — artefak penelitian (model, metadata, analisis)

## Ringkasan alur kerja (high-level)

1. Peran pengguna:
	 - DOSEN: melihat dashboard mahasiswa, menjalankan prediksi batch, melihat statistik.
	 - MAHASISWA: melihat prediksi pribadi, mengisi kuisioner, melihat intervensi.
2. Input data akademik disimpan di tabel `NilaiAkademik`.
3. `PredictionService` di `app/services/prediction.py` membaca artefak model (joblib) dan metadata, melakukan feature engineering yang sesuai, memanggil model untuk prediksi probabilitas, menerapkan business rules, lalu menyimpan objek `Prediksi` di database.
4. `model/pipeline.py` digunakan untuk pelatihan model (SVM), analisis statistik, pemilihan fitur, optimasi threshold, dan menyimpan artefak di `skripsi/model`.

## Detil arsitektur komponen

### Aplikasi Flask (app/)

- `create_app` (di `app/__init__.py`)
	- Memuat variabel environment dari `.env` dan memilih konfigurasi berdasarkan `APP_ENV`.
	- Inisialisasi ekstensi: SQLAlchemy, Migrate, LoginManager, Mail, Limiter, CSRFProtect.
	- Mendaftarkan blueprint untuk route dan error handlers.

- `app/config.py`
	- `BaseConfig` berisi default (MySQL URI default `mysql+pymysql://root:@localhost/prediksi_kelulusan`) dan opsi upload.
	- `DevelopmentConfig`, `TestingConfig`, `ProductionConfig` mewarisi `BaseConfig`.

- `app/models.py`
	- Model penting: `User`, `Profile`, `Mahasiswa`, `NilaiAkademik`, `Prediksi`, `Kuisioner`, `Intervensi`, `ImportJob`, `AuditLog`.
	- `Prediksi` menyimpan probabilitas, label, threshold, versi model, input_features (JSON), dan apakah business rules diterapkan.
	- Terdapat pola keamanan: single-use reset tokens (`ResetToken`), password hash, backrefs dan cascade untuk penghapusan terkait.

- `routes/`
	- `core.py` berisi route utama dan API: `/api/predict` (POST, JSON payload) dan `/api/model_info`.
	- `api_predict` memanggil `prediction_service.predict` untuk setiap baris input, mengembalikan prediksi dan metadata model.

### Layanan Prediksi (app/services/prediction.py)

PredictionService adalah inti ML di runtime:

- Pencarian artefak model: `ModelLoader.get_model_paths()` mencari model di `skripsi/model`, `model`, `uploads`, dll.
- Load model dan metadata (joblib + JSON metadata) dengan mekanisme retry dan caching (cachetools TTLCache).
- Feature engineering: `normalize_and_build_improved_features` membangun kolom turunan (IPK, polinomial, kategori SKS, indikator risiko, dsb.) sehingga sesuai pipeline pelatihan.
- Prediksi:
	- Menyiapkan fitur yang dipilih (`selected_features`) dari metadata/model.
	- Menangani scaling: model bisa berupa pipeline yang sudah menyertakan scaler internal atau memerlukan scaler eksternal.
	- Mengambil probabilitas (predict_proba) bila tersedia.
	- Menerapkan business rules untuk mengubah probabilitas/label berdasarkan logika domain (semester, SKS, IPK, jumlah ulang).
	- Menghitung feature importance: coba SHAP, fallback korelasi jika SHAP gagal.
	- Menyimpan prediksi ke database (`Prediksi`) melalui `predict_and_save` atau `predict_batch_and_save_fast`.

Fitur tambahan:
- Atomic model swap via `set_model_from_package` dan locking untuk thread-safety.
- Fallback metadata hardcoded jika file metadata tidak ditemukan.
- Endpoint API dan service dapat mengembalikan `model_info` yang diambil dari ringkasan skripsi atau file metadata.

### Pipeline pelatihan (`model/pipeline.py`)

Script ini bertanggung jawab untuk:
- Membaca dataset training (`data/dataset_training.xlsx`).
- Validasi dataset (target `Status_Kelulusan` harus binary).
- Eksplorasi data: statistik deskriptif, uji normalitas, korelasi, deteksi outlier, visualisasi, tabel.
- Feature engineering (polinomial, interaksi, binned categories).
- Menangani class imbalance (SMOTE/SMOTETomek) dan eksperimen berbagai model ensemble.
- Optimasi hyperparameter (GridSearchCV) dan optimasi threshold yang meningkatkan akurasi.
- Menyimpan artefak model (`.joblib`) dan ringkasan hasil (txt/json) di `skripsi/model`.

Pipeline ditulis untuk reproducibility dan menghasilkan artefak penelitian (grafik, tabel, model) yang digunakan oleh `PredictionService`.

## Skema database (ringkasan tabel penting)

- users (id, email, password_hash, role, is_active, ...)
- profiles (id, user_id, nama, nim, prodi, angkatan, features_json, ...)
- mahasiswa (id, user_id, status_aktif)
- nilai_akademik (id, mahasiswa_id, semester_aktif, total_sks, ipk, jumlah_ulang, ips1..ips8)
- prediksi (id, mahasiswa_id, probabilitas, label, threshold, model_version, input_features JSON, business_rules_applied, ...)
- kuisioner, kuisioner_item, kuisioner_jawaban
- intervensi (id, mahasiswa_id, dosen_id, judul, status, prioritas, due_date, ...)
- audit_logs, import_jobs

Catatan: Model `NilaiAkademik` memiliki constraint unik pada `mahasiswa_id` — artinya skema ini menganggap satu baris nilai akademik utama per mahasiswa; tapi `update_prediction` mengambil baris terbaru berdasarkan `created_at`.

## Alur data detail (request -> response)

1. Client (web atau API client) mengirim POST ke `/api/predict` dengan JSON payload (objek tunggal atau array objek). Contoh minimal objek:

	 {
		 "IPS1": 3.2,
		 "IPS2": 3.1,
		 "IPS3": 3.3,
		 "IPS4": 3.4,
		 "IPS5": 3.2,
		 "IPS6": 3.1,
		 "IPS7": 3.0,
		 "IPS8": 3.3,
		 "TotalSKS": 130,
		 "SemesterAktif": 8,
		 "JumlahUlang": 1
	 }

2. Route `/api/predict` mengambil payload dan memanggil `prediction_service.predict(row)` per baris.
3. `PredictionService.predict` melakukan validasi, feature engineering, memastikan fitur terpilih tersedia, scaling, memanggil model untuk probabilitas, menerapkan business rules, menghitung feature importance, dan mengembalikan struktur hasil.
4. Response API menyertakan label prediksi, probabilitas, threshold, dan feature importance; juga metadata model via `/api/model_info`.
5. Jika perlu menyimpan ke DB, gunakan `prediction_service.predict_and_save(mahasiswa_id, data)` atau batch function.

## Cara menjalankan aplikasi (development, Windows PowerShell)

Persyaratan:
- Python 3.11+ direkomendasikan (project berisi artefak Python 3.11 pyc)
- Virtual environment (venv/venvwrapper/conda)

1) Buat virtual environment dan install dependensi:

```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1; python -m pip install -r requirements.txt
```

2) Konfigurasi environment (opsional). Buat file `.env` di root proyek jika ingin menimpa konfigurasi default:

```
APP_ENV=development
SECRET_KEY=dev-secret
SQLALCHEMY_DATABASE_URI=mysql+pymysql://user:pass@localhost/prediksi_kelulusan
UPLOAD_FOLDER=uploads
```

3) Inisialisasi database (opsional: gunakan SQLite instance untuk testing cepat):

```powershell
# Membuat tabel sesuai models (development)
python run.py
# Atau gunakan flask db migrate/upgrade via manage.py
python manage.py db-init; python manage.py db-migrate -m "init"; python manage.py db-upgrade
```

4) Menjalankan server development:

```powershell
python run.py
# Akses: http://127.0.0.1:5000
```

5) Untuk production gunakan gunicorn (contoh linux). Pada Windows, gunakan WSGI server produksi yang sesuai atau deploy ke Linux container.

## Cara menggunakan model & artefak

- Artefak model yang dicari `PredictionService`:
	- `skripsi/model/svm_model.joblib` (atau `model/svm_model.joblib`, `uploads/svm_model.joblib`)
	- `skripsi/model/model_metadata.json` (atau file metadata serupa)
- Jika artefak tidak ditemukan, `PredictionService` akan log error dan service prediksi akan gagal dengan pesan yang jelas. `get_model_info()` memiliki fallback hardcoded.

Untuk melatih ulang model, jalankan `model/pipeline.py` pada environment yang sesuai (memerlukan dataset di `data/`). Script ini menghasilkan artefak pada `skripsi/model`.

## Testing dan QA

- Unit tests: proyek saat ini tidak menyertakan test suite terpisah; direkomendasikan menambahkan pytest untuk:
	- Validasi feature engineering (`normalize_and_build_improved_features`) dengan berbagai kombinasi input (kholong, nilai ekstrem, tipe salah)
	- Prediction: mock model sederhana untuk memastikan business rules bekerja
	- Routes: test client Flask untuk `/api/predict` dan `/api/model_info`

- Smoke test cepat setelah setup:

```powershell
# Pastikan server berjalan
Invoke-WebRequest -Uri http://127.0.0.1:5000/healthz -UseBasicParsing
# Mengirim contoh prediksi
$body = @{
	IPS1 = 3.2; IPS2 = 3.1; IPS3 = 3.0; IPS4 = 3.3; IPS5 = 3.2; IPS6 = 3.1; IPS7 = 3.0; IPS8 = 3.3; TotalSKS = 130; SemesterAktif = 8; JumlahUlang = 1
} | ConvertTo-Json
Invoke-RestMethod -Uri http://127.0.0.1:5000/api/predict -Method Post -Body $body -ContentType 'application/json'
```

Catatan: jika model tidak tersedia, API akan mengembalikan error atau metadata fallback.

## Debugging dan troubleshooting

- Common issues:
	- Database connection errors: periksa `SQLALCHEMY_DATABASE_URI` di `.env` atau `app/config.py`.
	- Model file not found: periksa `skripsi/model/svm_model.joblib` atau `model/` dan `uploads/`.
	- SHAP import error: SHAP optional; jika tidak terpasang, `PredictionService` fallback ke metode korelasi.

- Tips debugging:
	- Periksa logs pada proses Flask (konsol) — `PredictionService` menulis log informative.
	- Untuk memaksa reload model, restart aplikasi atau panggil internal method (tidak direkomendasikan di production tanpa sinkronisasi).
	- Gunakan `python manage.py create-sample-users` untuk membuat akun demo (DOSEN/MAHASISWA) di development.

## Security & Kebijakan Data

- Password disimpan menggunakan hashing (Werkzeug generate_password_hash).
- Reset token disimpan hashed server-side (`ResetToken`) untuk single-use.
- Uploads dibatasi ekstensi (`.xlsx`, `.csv`) dan ukuran melalui `MAX_CONTENT_LENGTH`.
- Production harus mengatur `SECRET_KEY` dan menggunakan database produksi yang aman (MySQL/Postgres) serta mengonfigurasi TLS untuk web.

## Rencana perbaikan / rekomendasi

1. Tambahkan test suite (pytest) dengan coverage untuk fitur penting.
2. Tambahkan CI (GitHub Actions) untuk linting, testing, dan build artefak.
3. Ekspor `requirements.txt` ke `requirements.lock` (pin versi) dan gunakan dependabot/renovate untuk maintenance.
4. Sederhanakan lokasi model: buat konfigurasi `MODEL_DIR` di `.env` agar tidak perlu mencari di banyak lokasi.
5. Tambahkan endpoint manajemen model (secure, untuk admin) untuk swap model runtime secara aman.
6. Dokumentasikan contract input JSON (schema) dan contoh payload lebih lengkap (OpenAPI/Swagger).

## FAQ singkat

- Q: Kenapa prediksi bisa berbeda di environment lain?
	- A: Perbedaan muncul karena versi paket (scikit-learn), hilangnya artefak scaler, atau model yang di-load berbeda. Pastikan artefak (`.joblib`) dan `model_metadata.json` sama.

- Q: Bagaimana menambahkan fitur baru ke model?
	- A: Tambahkan transformasi di `model/pipeline.py` dan sinkronkan perubahan yang sama di `normalize_and_build_improved_features` di `app/services/prediction.py`, retrain model, dan simpan artefak.

## Kontak dan referensi

Untuk pertanyaan teknis lebih lanjut, lihat file `system_diagrams.md` untuk diagram arsitektur (jika ada) dan `skripsi/` untuk detail analisis dan hasil eksperimen.

---

Dokumentasi ini dihasilkan otomatis berdasarkan analisis kode di repository. Jika Anda ingin penjelasan lebih rinci pada bagian tertentu (diagram ERD, sequence diagram, atau tambahan contoh API), beri tahu bagian mana yang ingin diperluas.

## Tech Stack

Berikut ringkasan teknologi, pustaka, dan tools utama yang digunakan di proyek ini:

- Bahasa & runtime: Python 3.11+
- Framework web: Flask 2.x
- Database: SQLAlchemy (ORM) — default konfig MySQL (pymysql), tetapi instance SQLite juga disertakan untuk testing cepat
- Migrations: Flask-Migrate (Alembic)
- Authentication: Flask-Login
- Form & CSRF: Flask-WTF, CSRFProtect
- Mail: Flask-Mail
- Rate limiting: Flask-Limiter
- Queue & caching (opsional): redis, rq, cachetools
- Data & ML: pandas, numpy, scikit-learn, joblib, imbalanced-learn (SMOTE), xgboost (opsional)
- Explainability: shap (opsional, fallback korelasi)
- Visualisasi & reporting: matplotlib, seaborn, XlsxWriter, openpyxl
- Dev/prod server: gunicorn (production)

Dependensi persis dapat dilihat di `requirements.txt`.

## Keamanan (detail lebih teknis)

Beberapa mekanisme keamanan yang sudah diterapkan, serta rekomendasi tambahan:

Implemented:
- Password hashing: menggunakan Werkzeug `generate_password_hash` / `check_password_hash`.
- Single-use reset token: `ResetToken` menyimpan hash token dan `used` flag, serta `expires_at`.
- CSRF protection: `Flask-WTF` / `CSRFProtect` diaktifkan di `create_app`.
- Rate limiting: `Flask-Limiter` digunakan untuk membatasi abuse endpoint.
- File upload restrictions: `UPLOAD_EXTENSIONS` terbatas pada `.xlsx` dan `.csv`; `MAX_CONTENT_LENGTH` membatasi ukuran unggahan.
- Database safety: model menggunakan foreign keys dengan `ondelete` behavior disesuaikan (CASCADE / SET NULL) untuk menjaga konsistensi.

Rekomendasi (penting untuk produksi):
- Set `SECRET_KEY` yang kuat dan simpan di secret manager (don't commit to repo).
- Gunakan koneksi database yang terenkripsi (TLS) dan akun DB khusus aplikasi dengan least-privilege.
- Aktifkan HTTPS (TLS) di level reverse-proxy / load balancer.
- Batasi akses ke endpoint sensitif (manajemen model, admin) menggunakan role-based access control dan audit logging.
- Pastikan folder `uploads/` tidak dapat dieksekusi dan dipindahkan di luar root yang dapat diakses publik; validasi ekstensi dan isi file (scan content) sebelum memproses.
- Jalankan scanning dependency (safety, Snyk) secara berkala untuk mendeteksi vulnerability di requirements.
- Rate limit khusus pada endpoint prediksi jika model resource-intensif atau biaya tinggi.
- Jangan memaparkan detail error stacktrace di production - gunakan konfigurasi logging dan monitoring.

## Developer

- Nama: Rivan Alamsyah
- GitHub: https://github.com/rivanalamsyah
- Email: alamsyahrivan14@gmail.com