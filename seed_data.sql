CREATE DATABASE IF NOT EXISTS prediksi_kelulusan
    DEFAULT CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;
USE prediksi_kelulusan;

-- Tables (IF NOT EXISTS to avoid errors on re-run)
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    email VARCHAR(120) NOT NULL UNIQUE,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('DOSEN','MAHASISWA') NOT NULL,
    is_active TINYINT(1) DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_users_email (email),
    INDEX idx_users_active (is_active)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS reset_tokens (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    token_hash VARCHAR(255) NOT NULL UNIQUE,
    used TINYINT(1) NOT NULL DEFAULT 0,
    expires_at DATETIME NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_reset_tokens_token (token_hash),
    INDEX idx_reset_tokens_user (user_id),
    INDEX idx_reset_tokens_expires (expires_at),
    INDEX idx_reset_tokens_used (used),
    CONSTRAINT fk_reset_tokens_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS profiles (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    nama VARCHAR(100) NOT NULL,
    nim VARCHAR(20) NULL,
    prodi VARCHAR(50) DEFAULT 'Sistem Informasi',
    angkatan INT NULL,
    kontak VARCHAR(20) NULL,
    avatar_url VARCHAR(255) NULL,
    features_json JSON NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_profiles_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_profiles_nim (nim),
    INDEX idx_profiles_user (user_id),
    INDEX idx_profiles_prodi (prodi),
    INDEX idx_profiles_angkatan (angkatan)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS mahasiswa (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    status_aktif TINYINT(1) DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_mahasiswa_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_mahasiswa_user (user_id),
    INDEX idx_mahasiswa_status (status_aktif)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS nilai_akademik (
    id INT AUTO_INCREMENT PRIMARY KEY,
    mahasiswa_id INT NOT NULL,
    semester_aktif INT NOT NULL,
    total_sks INT NOT NULL,
    sks_per_semester DECIMAL(5,2) DEFAULT 0.00,
    ipk DECIMAL(4,2) NOT NULL,
    jumlah_ulang INT NOT NULL DEFAULT 0,
    ips1 DECIMAL(4,2) NULL,
    ips2 DECIMAL(4,2) NULL,
    ips3 DECIMAL(4,2) NULL,
    ips4 DECIMAL(4,2) NULL,
    ips5 DECIMAL(4,2) NULL,
    ips6 DECIMAL(4,2) NULL,
    ips7 DECIMAL(4,2) NULL,
    ips8 DECIMAL(4,2) NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_nilai_akademik_mahasiswa FOREIGN KEY (mahasiswa_id) REFERENCES mahasiswa(id) ON DELETE CASCADE,
    UNIQUE KEY uk_nilai_mahasiswa (mahasiswa_id),
    INDEX idx_nilai_akademik_mhs (mahasiswa_id),
    INDEX idx_nilai_akademik_semester (semester_aktif),
    INDEX idx_nilai_akademik_ipk (ipk),
    INDEX idx_nilai_akademik_total_sks (total_sks)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS prediksi (
    id INT AUTO_INCREMENT PRIMARY KEY,
    mahasiswa_id INT NOT NULL,
    probabilitas DECIMAL(6,5) NOT NULL,
    label TINYINT(1) NOT NULL,
    threshold DECIMAL(6,5) NOT NULL,
    model_version VARCHAR(50) NOT NULL,
    input_features JSON NULL,
    business_rules_applied TINYINT(1) DEFAULT 0,
    original_prediction TINYINT(1) NULL,
    original_probability DECIMAL(6,5) NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_prediksi_mahasiswa FOREIGN KEY (mahasiswa_id) REFERENCES mahasiswa(id) ON DELETE CASCADE,
    INDEX idx_prediksi_mhs (mahasiswa_id),
    INDEX idx_prediksi_label (label),
    INDEX idx_prediksi_model (model_version),
    INDEX idx_prediksi_probabilitas (probabilitas),
    INDEX idx_prediksi_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS kuisioner (
    id INT AUTO_INCREMENT PRIMARY KEY,
    judul VARCHAR(100) NOT NULL,
    deskripsi TEXT NULL,
    status_publikasi TINYINT(1) DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_kuisioner_status (status_publikasi),
    INDEX idx_kuisioner_judul (judul)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS kuisioner_item (
    id INT AUTO_INCREMENT PRIMARY KEY,
    kuisioner_id INT NOT NULL,
    tipe ENUM('LIKERT','MULTIPLE_CHOICE','TEXT') NOT NULL DEFAULT 'LIKERT',
    pertanyaan TEXT NOT NULL,
    opsi_json TEXT NULL,
    urutan INT NOT NULL DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_item_kuisioner FOREIGN KEY (kuisioner_id) REFERENCES kuisioner(id) ON DELETE CASCADE,
    INDEX idx_item_kuisioner (kuisioner_id),
    INDEX idx_item_tipe (tipe),
    INDEX idx_item_urutan (urutan)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS kuisioner_jawaban (
    id INT AUTO_INCREMENT PRIMARY KEY,
    kuisioner_id INT NOT NULL,
    mahasiswa_id INT NOT NULL,
    item_id INT NOT NULL,
    jawaban TEXT NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    submitted_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_jwb_kuisioner FOREIGN KEY (kuisioner_id) REFERENCES kuisioner(id) ON DELETE CASCADE,
    CONSTRAINT fk_jwb_mahasiswa FOREIGN KEY (mahasiswa_id) REFERENCES mahasiswa(id) ON DELETE CASCADE,
    CONSTRAINT fk_jwb_item FOREIGN KEY (item_id) REFERENCES kuisioner_item(id) ON DELETE CASCADE,
    INDEX idx_jwb_kuisioner (kuisioner_id),
    INDEX idx_jwb_mhs (mahasiswa_id),
    INDEX idx_jwb_item (item_id),
    INDEX idx_jwb_submitted (submitted_at),
    UNIQUE KEY uk_jawaban_unique (mahasiswa_id, item_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS intervensi (
    id INT AUTO_INCREMENT PRIMARY KEY,
    mahasiswa_id INT NOT NULL,
    dosen_id INT NULL,
    judul VARCHAR(100) NOT NULL,
    deskripsi TEXT NULL,
    status ENUM('OPEN','IN_PROGRESS','DONE','CANCELLED') DEFAULT 'OPEN',
    prioritas ENUM('HIGH','MEDIUM','LOW') DEFAULT 'MEDIUM',
    due_date DATE NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_intv_mahasiswa FOREIGN KEY (mahasiswa_id) REFERENCES mahasiswa(id) ON DELETE CASCADE,
    CONSTRAINT fk_intv_dosen FOREIGN KEY (dosen_id) REFERENCES users(id) ON DELETE SET NULL,
    INDEX idx_intv_mhs (mahasiswa_id),
    INDEX idx_intv_dosen (dosen_id),
    INDEX idx_intv_status (status),
    INDEX idx_intv_prioritas (prioritas),
    INDEX idx_intv_due_date (due_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS audit_logs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NULL,
    aksi VARCHAR(50) NOT NULL,
    entitas VARCHAR(50) NOT NULL,
    entitas_id INT NULL,
    meta_json JSON NULL,
    ip VARCHAR(45) NULL,
    ua TEXT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT fk_audit_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE SET NULL,
    INDEX idx_audit_user (user_id),
    INDEX idx_audit_entitas (entitas),
    INDEX idx_audit_created (created_at),
    INDEX idx_audit_aksi (aksi)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE IF NOT EXISTS import_jobs (
    id INT AUTO_INCREMENT PRIMARY KEY,
    jenis VARCHAR(50) NOT NULL,
    file_path VARCHAR(255) NOT NULL,
    status VARCHAR(20) NOT NULL,
    total INT DEFAULT 0,
    sukses INT DEFAULT 0,
    gagal INT DEFAULT 0,
    log TEXT,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_import_jenis (jenis),
    INDEX idx_import_created (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Insert users with pre-generated werkzeug-compatible pbkdf2 hashes
INSERT INTO users (email, password_hash, role, is_active) VALUES
('dosen1@example.com', 'pbkdf2:sha256:260000$LiVqOje4zG8V8L25FZlDDQ==$iDgohqJVSmq9CoP9dU9nJx/FgsEEMYHB1ImMIOkWJ6g=', 'DOSEN', 1),
('dosen2@example.com', 'pbkdf2:sha256:260000$8IQdDn87+Oje9Sx7CcVAsg==$ZJ7IGKBfXLefShx9YAi6EoaAARMJiOS+If5wwYErxF0=', 'DOSEN', 1);

-- 10 mahasiswa accounts (email is <NIM>@example.com)
INSERT INTO users (email, password_hash, role, is_active) VALUES
('M2021101@example.com', 'pbkdf2:sha256:260000$SxNuaBluMpZVItM4nIfE6Q==$w+oeHDyCLWxLyGlaQzxdEDffkh54IDArWhsMJvk3MpA=', 'MAHASISWA', 1),
('M2021102@example.com', 'pbkdf2:sha256:260000$p9LFNvOrHcrW+P0H/ZjhZw==$B8/LZ675xS/HntEV0JxY4Yt8ZXQgrxOfryxIz7qeHfk=', 'MAHASISWA', 1),
('M2021103@example.com', 'pbkdf2:sha256:260000$vFWCu3TDyTnfdG8cWJc7tA==$f7P1ML/AbVCFMZJd6EuFIHCpy3MKPTJbE0x5m/AfMMA=', 'MAHASISWA', 1),
('M2021104@example.com', 'pbkdf2:sha256:260000$nANT2b2w2MQR53O2JdK1DA==$BMje4QmOc7IFtkQ5AMj/j6oHQyB67+ZyQPpYZ6ScceM=', 'MAHASISWA', 1),
('M2021105@example.com', 'pbkdf2:sha256:260000$XTNqKqYCrVyDU6HFUWF9yw==$xVE35OPZYlr8Zy7HpQQ/qjp2Mz7r5xbo6QM8NlK8Rro=', 'MAHASISWA', 1),
('M2021106@example.com', 'pbkdf2:sha256:260000$hw+HlIvSU0SgBNGCm9RbSA==$zedHCCgwa9B8s2Lr47P2ah332H1Pec6HC/waFOBPm4I=', 'MAHASISWA', 1),
('M2021107@example.com', 'pbkdf2:sha256:260000$suqIe6W2UHQqMcgNwF3hQw==$KMFIHVXKu950WT2+DzzaelP8bS97ypk46I6u3HtfiXU=', 'MAHASISWA', 1),
('M2021108@example.com', 'pbkdf2:sha256:260000$RffU20EvRfZ9QyAgenVcvA==$cYDrrWg3cAa8pt7QczqBuDJTR4OV+7YUXCg8895+HHI=', 'MAHASISWA', 1),
('M2021109@example.com', 'pbkdf2:sha256:260000$R1rf7Rm2I8NzE+y1ztL1XA==$bGDN0dwnfyNQnjASEb92Qo7oHYqzTN1vXsvsBIGZ/54=', 'MAHASISWA', 1),
('M2021110@example.com', 'pbkdf2:sha256:260000$7q2FEWHlzdQlPgBjmIwtIQ==$T+sdbKACZkAvzky2uRj5fynZm/kTQ19eUVQppOkoStM=', 'MAHASISWA', 1);

-- Profiles for dosen
INSERT INTO profiles (user_id, nama, nim, prodi, angkatan, kontak) VALUES
((SELECT id FROM users WHERE email='dosen1@example.com'), 'Dr. Ahmad Santoso', 'D001', 'Sistem Informasi', 2010, '081234567890'),
((SELECT id FROM users WHERE email='dosen2@example.com'), 'Prof. Siti Rahayu', 'D002', 'Sistem Informasi', 2008, '081298765432');

-- Profiles for mahasiswa (use NIM as identity)
INSERT INTO profiles (user_id, nama, nim, prodi, angkatan, kontak) VALUES
((SELECT id FROM users WHERE email='M2021101@example.com'), 'Mahasiswa 01', 'M2021101', 'Sistem Informasi', 2021, '081300000101'),
((SELECT id FROM users WHERE email='M2021102@example.com'), 'Mahasiswa 02', 'M2021102', 'Sistem Informasi', 2021, '081300000102'),
((SELECT id FROM users WHERE email='M2021103@example.com'), 'Mahasiswa 03', 'M2021103', 'Sistem Informasi', 2021, '081300000103'),
((SELECT id FROM users WHERE email='M2021104@example.com'), 'Mahasiswa 04', 'M2021104', 'Sistem Informasi', 2021, '081300000104'),
((SELECT id FROM users WHERE email='M2021105@example.com'), 'Mahasiswa 05', 'M2021105', 'Sistem Informasi', 2021, '081300000105'),
((SELECT id FROM users WHERE email='M2021106@example.com'), 'Mahasiswa 06', 'M2021106', 'Sistem Informasi', 2021, '081300000106'),
((SELECT id FROM users WHERE email='M2021107@example.com'), 'Mahasiswa 07', 'M2021107', 'Sistem Informasi', 2021, '081300000107'),
((SELECT id FROM users WHERE email='M2021108@example.com'), 'Mahasiswa 08', 'M2021108', 'Sistem Informasi', 2021, '081300000108'),
((SELECT id FROM users WHERE email='M2021109@example.com'), 'Mahasiswa 09', 'M2021109', 'Sistem Informasi', 2021, '081300000109'),
((SELECT id FROM users WHERE email='M2021110@example.com'), 'Mahasiswa 10', 'M2021110', 'Sistem Informasi', 2021, '081300000110');

-- Create mahasiswa rows (link to users)
INSERT INTO mahasiswa (user_id, status_aktif) VALUES
((SELECT id FROM users WHERE email='M2021101@example.com'), 1),
((SELECT id FROM users WHERE email='M2021102@example.com'), 1),
((SELECT id FROM users WHERE email='M2021103@example.com'), 1),
((SELECT id FROM users WHERE email='M2021104@example.com'), 1),
((SELECT id FROM users WHERE email='M2021105@example.com'), 1),
((SELECT id FROM users WHERE email='M2021106@example.com'), 1),
((SELECT id FROM users WHERE email='M2021107@example.com'), 1),
((SELECT id FROM users WHERE email='M2021108@example.com'), 1),
((SELECT id FROM users WHERE email='M2021109@example.com'), 1),
((SELECT id FROM users WHERE email='M2021110@example.com'), 1);

-- Insert nilai_akademik for each mahasiswa (sample realistic values)
INSERT INTO nilai_akademik (mahasiswa_id, semester_aktif, total_sks, sks_per_semester, ipk, jumlah_ulang, ips1, ips2, ips3, ips4, ips5, ips6, ips7, ips8) VALUES
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021101@example.com'), 6, 90, 15.0, 3.20, 1, 3.1,3.2,3.3,3.2,3.4,NULL,NULL,NULL),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021102@example.com'), 5, 75, 15.0, 2.85, 2, 2.8,2.9,3.0,2.7,NULL,NULL,NULL,NULL),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021103@example.com'), 7, 105, 15.0, 3.45, 0, 3.4,3.5,3.3,3.6,3.4,3.5,NULL,NULL),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021104@example.com'), 4, 60, 15.0, 2.95, 1, 3.0,2.9,3.0,2.8,NULL,NULL,NULL,NULL),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021105@example.com'), 8, 130, 16.25, 3.70, 0, 3.6,3.7,3.8,3.7,3.6,3.5,3.8,3.9),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021106@example.com'), 3, 45, 15.0, 2.50, 1, 2.4,2.6,2.7,NULL,NULL,NULL,NULL,NULL),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021107@example.com'), 5, 78, 15.6, 3.05, 1, 3.0,3.1,3.2,3.0,NULL,NULL,NULL,NULL),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021108@example.com'), 6, 92, 15.3, 3.25, 0, 3.2,3.3,3.0,3.1,3.4,NULL,NULL,NULL),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021109@example.com'), 7, 110, 15.7, 3.55, 0, 3.6,3.5,3.4,3.6,3.5,3.5,NULL,NULL),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021110@example.com'), 2, 30, 15.0, 2.80, 2, 2.9,2.8,NULL,NULL,NULL,NULL,NULL,NULL);

-- Insert prediksi sample
INSERT INTO prediksi (mahasiswa_id, probabilitas, label, threshold, model_version, input_features, business_rules_applied) VALUES
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021101@example.com'), 0.82, 1, 0.5, 'SVM_seed_v1', JSON_OBJECT('ipk', 3.2, 'TotalSKS', 90), 0),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021102@example.com'), 0.35, 0, 0.5, 'SVM_seed_v1', JSON_OBJECT('ipk', 2.85, 'TotalSKS', 75), 0),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021103@example.com'), 0.91, 1, 0.5, 'SVM_seed_v1', JSON_OBJECT('ipk', 3.45, 'TotalSKS', 105), 0),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021104@example.com'), 0.48, 0, 0.5, 'SVM_seed_v1', JSON_OBJECT('ipk', 2.95, 'TotalSKS', 60), 0),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021105@example.com'), 0.96, 1, 0.5, 'SVM_seed_v1', JSON_OBJECT('ipk', 3.70, 'TotalSKS', 130), 0),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021106@example.com'), 0.30, 0, 0.5, 'SVM_seed_v1', JSON_OBJECT('ipk', 2.50, 'TotalSKS', 45), 0),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021107@example.com'), 0.58, 1, 0.5, 'SVM_seed_v1', JSON_OBJECT('ipk', 3.05, 'TotalSKS', 78), 0),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021108@example.com'), 0.73, 1, 0.5, 'SVM_seed_v1', JSON_OBJECT('ipk', 3.25, 'TotalSKS', 92), 0),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021109@example.com'), 0.88, 1, 0.5, 'SVM_seed_v1', JSON_OBJECT('ipk', 3.55, 'TotalSKS', 110), 0),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021110@example.com'), 0.40, 0, 0.5, 'SVM_seed_v1', JSON_OBJECT('ipk', 2.80, 'TotalSKS', 30), 0);

-- Kuisioner and items
INSERT INTO kuisioner (judul, deskripsi, status_publikasi) VALUES
('Kepuasan Pembelajaran Daring', 'Survei evaluasi proses pembelajaran daring selama pandemi', 1),
('Evaluasi Dosen Pengampu', 'Penilaian kinerja dosen dalam proses belajar mengajar', 1),
('Fasilitas Kampus', 'Survei kepuasan terhadap fasilitas yang disediakan kampus', 0);

INSERT INTO kuisioner_item (kuisioner_id, tipe, pertanyaan, opsi_json, urutan) VALUES
((SELECT id FROM kuisioner WHERE judul='Kepuasan Pembelajaran Daring'), 'LIKERT', 'Seberapa puas Anda dengan kualitas materi pembelajaran daring?', NULL, 1),
((SELECT id FROM kuisioner WHERE judul='Kepuasan Pembelajaran Daring'), 'LIKERT', 'Seberapa baik interaksi dengan dosen selama pembelajaran daring?', NULL, 2),
((SELECT id FROM kuisioner WHERE judul='Kepuasan Pembelajaran Daring'), 'MULTIPLE_CHOICE', 'Platform mana yang paling efektif untuk pembelajaran daring?', '["Zoom", "Google Meet", "Microsoft Teams", "Lainnya"]', 3),
((SELECT id FROM kuisioner WHERE judul='Evaluasi Dosen Pengampu'), 'LIKERT', 'Seberapa jelas penyampaian materi oleh dosen?', NULL, 1),
((SELECT id FROM kuisioner WHERE judul='Evaluasi Dosen Pengampu'), 'LIKERT', 'Seberapa responsif dosen dalam menjawab pertanyaan?', NULL, 2),
((SELECT id FROM kuisioner WHERE judul='Evaluasi Dosen Pengampu'), 'TEXT', 'Saran perbaikan untuk dosen pengampu:', NULL, 3),
((SELECT id FROM kuisioner WHERE judul='Fasilitas Kampus'), 'LIKERT', 'Seberapa memadai fasilitas laboratorium komputer?', NULL, 1),
((SELECT id FROM kuisioner WHERE judul='Fasilitas Kampus'), 'LIKERT', 'Seberapa baik koneksi internet di kampus?', NULL, 2);

-- Sample answers for first 5 mahasiswa
INSERT INTO kuisioner_jawaban (kuisioner_id, mahasiswa_id, item_id, jawaban) VALUES
((SELECT id FROM kuisioner WHERE judul='Kepuasan Pembelajaran Daring'), (SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021101@example.com'), (SELECT id FROM kuisioner_item WHERE kuisioner_id=(SELECT id FROM kuisioner WHERE judul='Kepuasan Pembelajaran Daring') AND urutan=1 LIMIT 1), '4'),
((SELECT id FROM kuisioner WHERE judul='Kepuasan Pembelajaran Daring'), (SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021101@example.com'), (SELECT id FROM kuisioner_item WHERE kuisioner_id=(SELECT id FROM kuisioner WHERE judul='Kepuasan Pembelajaran Daring') AND urutan=2 LIMIT 1), '5'),
((SELECT id FROM kuisioner WHERE judul='Kepuasan Pembelajaran Daring'), (SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021101@example.com'), (SELECT id FROM kuisioner_item WHERE kuisioner_id=(SELECT id FROM kuisioner WHERE judul='Kepuasan Pembelajaran Daring') AND urutan=3 LIMIT 1), 'Google Meet'),
((SELECT id FROM kuisioner WHERE judul='Kepuasan Pembelajaran Daring'), (SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021102@example.com'), (SELECT id FROM kuisioner_item WHERE kuisioner_id=(SELECT id FROM kuisioner WHERE judul='Kepuasan Pembelajaran Daring') AND urutan=1 LIMIT 1), '3'),
((SELECT id FROM kuisioner WHERE judul='Kepuasan Pembelajaran Daring'), (SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021102@example.com'), (SELECT id FROM kuisioner_item WHERE kuisioner_id=(SELECT id FROM kuisioner WHERE judul='Kepuasan Pembelajaran Daring') AND urutan=2 LIMIT 1), '4');

-- Sample interventions
INSERT INTO intervensi (mahasiswa_id, dosen_id, judul, deskripsi, status, prioritas, due_date) VALUES
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021103@example.com'), (SELECT id FROM users WHERE email='dosen1@example.com'), 'Bimbingan Akademik', 'Sesi konsultasi untuk meningkatkan IPK', 'IN_PROGRESS', 'HIGH', DATE_ADD(CURDATE(), INTERVAL 14 DAY)),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id=u.id WHERE u.email='M2021104@example.com'), (SELECT id FROM users WHERE email='dosen2@example.com'), 'Remedial Matematika Diskrit', 'Program perbaikan nilai mata kuliah Matematika Diskrit', 'OPEN', 'HIGH', DATE_ADD(CURDATE(), INTERVAL 30 DAY));

-- Audit logs and import jobs samples
INSERT INTO audit_logs (user_id, aksi, entitas, entitas_id, meta_json, ip, ua) VALUES
((SELECT id FROM users WHERE email='dosen1@example.com'), 'CREATE', 'INTERVENSI', NULL, JSON_OBJECT('note','seed data created'), '127.0.0.1', 'seed-script'),
((SELECT id FROM users WHERE email='dosen2@example.com'), 'CREATE', 'INTERVENSI', NULL, JSON_OBJECT('note','seed data created'), '127.0.0.1', 'seed-script');

INSERT INTO import_jobs (jenis, file_path, status, total, sukses, gagal, log) VALUES
('nilai', '/uploads/seed_nilai.xlsx', 'SUCCESS', 10, 10, 0, 'Seed import completed'),
('mahasiswa', '/uploads/seed_mahasiswa.xlsx', 'SUCCESS', 10, 10, 0, 'Seed import completed');

-- End of seed file
