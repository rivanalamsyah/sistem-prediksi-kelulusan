CREATE DATABASE IF NOT EXISTS prediksi_kelulusan
    DEFAULT CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;
USE prediksi_kelulusan;

CREATE TABLE users (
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

CREATE TABLE reset_tokens (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    token_hash VARCHAR(255) NOT NULL UNIQUE,
    used TINYINT(1) NOT NULL DEFAULT 0,
    expires_at DATETIME NOT NULL,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    INDEX idx_reset_tokens_token (token_hash),
    INDEX idx_reset_tokens_user (user_id),
    INDEX idx_reset_tokens_expires (expires_at),
    INDEX idx_reset_tokens_used (used)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

-- Add foreign key for reset_tokens -> users (missing previously)
ALTER TABLE reset_tokens
    ADD CONSTRAINT fk_reset_tokens_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE;
CREATE TABLE profiles (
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

CREATE TABLE mahasiswa (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL UNIQUE,
    status_aktif TINYINT(1) DEFAULT 1,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_mahasiswa_user FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_mahasiswa_user (user_id),
    INDEX idx_mahasiswa_status (status_aktif)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE nilai_akademik (
    id INT AUTO_INCREMENT PRIMARY KEY,
    mahasiswa_id INT NOT NULL,
    semester_aktif INT NOT NULL CHECK (semester_aktif BETWEEN 1 AND 14),
    total_sks INT NOT NULL CHECK (total_sks >= 0),
    sks_per_semester DECIMAL(5,2) DEFAULT 0.00,
    ipk DECIMAL(4,2) NOT NULL CHECK (ipk BETWEEN 0.00 AND 4.00),
    jumlah_ulang INT NOT NULL DEFAULT 0 CHECK (jumlah_ulang >= 0),
    ips1 DECIMAL(4,2) NULL CHECK (ips1 BETWEEN 0.00 AND 4.00),
    ips2 DECIMAL(4,2) NULL CHECK (ips2 BETWEEN 0.00 AND 4.00),
    ips3 DECIMAL(4,2) NULL CHECK (ips3 BETWEEN 0.00 AND 4.00),
    ips4 DECIMAL(4,2) NULL CHECK (ips4 BETWEEN 0.00 AND 4.00),
    ips5 DECIMAL(4,2) NULL CHECK (ips5 BETWEEN 0.00 AND 4.00),
    ips6 DECIMAL(4,2) NULL CHECK (ips6 BETWEEN 0.00 AND 4.00),
    ips7 DECIMAL(4,2) NULL CHECK (ips7 BETWEEN 0.00 AND 4.00),
    ips8 DECIMAL(4,2) NULL CHECK (ips8 BETWEEN 0.00 AND 4.00),
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT fk_nilai_akademik_mahasiswa FOREIGN KEY (mahasiswa_id) REFERENCES mahasiswa(id) ON DELETE CASCADE,
    -- Ensure one NilaiAkademik per mahasiswa to match application model (one-to-one)
    UNIQUE KEY uk_nilai_mahasiswa (mahasiswa_id),
    INDEX idx_nilai_akademik_mhs (mahasiswa_id),
    INDEX idx_nilai_akademik_semester (semester_aktif),
    INDEX idx_nilai_akademik_ipk (ipk),
    INDEX idx_nilai_akademik_total_sks (total_sks)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE prediksi (
    id INT AUTO_INCREMENT PRIMARY KEY,
    mahasiswa_id INT NOT NULL,
    probabilitas DECIMAL(6,5) NOT NULL CHECK (probabilitas BETWEEN 0.00000 AND 1.00000),
    label TINYINT(1) NOT NULL CHECK (label IN (0, 1)),
    threshold DECIMAL(6,5) NOT NULL CHECK (threshold BETWEEN 0.00000 AND 1.00000),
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

CREATE TABLE kuisioner (
    id INT AUTO_INCREMENT PRIMARY KEY,
    judul VARCHAR(100) NOT NULL,
    deskripsi TEXT NULL,
    status_publikasi TINYINT(1) DEFAULT 0,
    created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    INDEX idx_kuisioner_status (status_publikasi),
    INDEX idx_kuisioner_judul (judul)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE kuisioner_item (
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

CREATE TABLE kuisioner_jawaban (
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

CREATE TABLE intervensi (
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

CREATE TABLE audit_logs (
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


CREATE TABLE import_jobs (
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



-- Sample dosen users - dibuat secara manual untuk testing
-- Password default: 'password123' (hashed)
INSERT INTO users (email, password_hash, role, is_active) VALUES
('dosen1@example.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LeK8gHnO8tQ8Q8Q8Q', 'DOSEN', 1),
('dosen2@example.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LeK8gHnO8tQ8Q8Q8Q', 'DOSEN', 1);



-- Tambahkan sample akun mahasiswa (agar ada akun untuk autentikasi dan relasi)
-- Password default sama seperti contoh dosen (harus diubah oleh mahasiswa pada first-login)
INSERT INTO users (email, password_hash, role, is_active) VALUES
('mahasiswa1@example.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LeK8gHnO8tQ8Q8Q8Q', 'MAHASISWA', 1),
('mahasiswa2@example.com', '$2b$12$LQv3c1yqBWVHxkd0LHAkCOYz6TtxMQJqhN8/LeK8gHnO8tQ8Q8Q8Q', 'MAHASISWA', 1);

-- Profiles for dosen (dibuat manual)
-- Profiles untuk dosen (dibuat manual)
INSERT INTO profiles (user_id, nama, nim, prodi, angkatan, kontak) VALUES
(1, 'Dr. Ahmad Santoso', 'D001', 'Sistem Informasi', 2010, '081234567890'),
(2, 'Prof. Siti Rahayu', 'D002', 'Sistem Informasi', 2008, '081298765432');

-- Profiles for mahasiswa sample (linked to user emails inserted above)
INSERT INTO profiles (user_id, nama, nim, prodi, angkatan, kontak) VALUES
((SELECT id FROM users WHERE email = 'mahasiswa1@example.com'), 'Andi Mahasiswa', 'M2021001', 'Sistem Informasi', 2021, '081300000001'),
((SELECT id FROM users WHERE email = 'mahasiswa2@example.com'), 'Siti Mahasiswa', 'M2021002', 'Sistem Informasi', 2021, '081300000002');

-- Buat record mahasiswa yang berelasi dengan users/profiles
INSERT INTO mahasiswa (user_id, status_aktif) VALUES
((SELECT id FROM users WHERE email = 'mahasiswa1@example.com'), 1),
((SELECT id FROM users WHERE email = 'mahasiswa2@example.com'), 1);

-- Masukkan contoh nilai_akademik untuk mahasiswa sample (menggunakan subquery untuk mengambil mahasiswa_id)
INSERT INTO nilai_akademik (mahasiswa_id, semester_aktif, total_sks, sks_per_semester, ipk, jumlah_ulang, ips1, ips2, ips3, ips4, ips5, ips6, ips7, ips8) VALUES
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id = u.id WHERE u.email = 'mahasiswa1@example.com'), 6, 96, 16.0, 3.25, 1, 3.2, 3.3, 3.4, 3.1, 3.5, NULL, NULL, NULL),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id = u.id WHERE u.email = 'mahasiswa2@example.com'), 5, 80, 16.0, 2.85, 2, 2.8, 2.9, 3.0, 2.7, NULL, NULL, NULL, NULL);

-- Tambahkan contoh prediksi yang berelasi dengan mahasiswa sample
INSERT INTO prediksi (mahasiswa_id, probabilitas, label, threshold, model_version, input_features, business_rules_applied, original_prediction, original_probability) VALUES
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id = u.id WHERE u.email = 'mahasiswa1@example.com'), 0.82, 1, 0.5, 'SVM_v1', NULL, 0, NULL, NULL),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id = u.id WHERE u.email = 'mahasiswa2@example.com'), 0.35, 0, 0.5, 'SVM_v1', NULL, 0, NULL, NULL);


INSERT INTO kuisioner (judul, deskripsi, status_publikasi) VALUES
('Kepuasan Pembelajaran Daring', 'Survei evaluasi proses pembelajaran daring selama pandemi', 1),
('Evaluasi Dosen Pengampu', 'Penilaian kinerja dosen dalam proses belajar mengajar', 1),
('Fasilitas Kampus', 'Survei kepuasan terhadap fasilitas yang disediakan kampus', 0);

INSERT INTO kuisioner_item (kuisioner_id, tipe, pertanyaan, opsi_json, urutan) VALUES
(1, 'LIKERT', 'Seberapa puas Anda dengan kualitas materi pembelajaran daring?', NULL, 1),
(1, 'LIKERT', 'Seberapa baik interaksi dengan dosen selama pembelajaran daring?', NULL, 2),
(1, 'MULTIPLE_CHOICE', 'Platform mana yang paling efektif untuk pembelajaran daring?', '["Zoom", "Google Meet", "Microsoft Teams", "Lainnya"]', 3),
(2, 'LIKERT', 'Seberapa jelas penyampaian materi oleh dosen?', NULL, 1),
(2, 'LIKERT', 'Seberapa responsif dosen dalam menjawab pertanyaan?', NULL, 2),
(2, 'TEXT', 'Saran perbaikan untuk dosen pengampu:', NULL, 3),
(3, 'LIKERT', 'Seberapa memadai fasilitas laboratorium komputer?', NULL, 1),
(3, 'LIKERT', 'Seberapa baik koneksi internet di kampus?', NULL, 2);

-- Sample answers: associate with sample mahasiswa created above
INSERT INTO kuisioner_jawaban (kuisioner_id, mahasiswa_id, item_id, jawaban) VALUES
(1, (SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id = u.id WHERE u.email = 'mahasiswa1@example.com'), 1, '4'),
(1, (SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id = u.id WHERE u.email = 'mahasiswa1@example.com'), 2, '5'),
(1, (SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id = u.id WHERE u.email = 'mahasiswa1@example.com'), 3, 'Google Meet'),
(1, (SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id = u.id WHERE u.email = 'mahasiswa2@example.com'), 1, '3'),
(1, (SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id = u.id WHERE u.email = 'mahasiswa2@example.com'), 2, '4'),
(1, (SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id = u.id WHERE u.email = 'mahasiswa2@example.com'), 3, 'Zoom'),
(2, (SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id = u.id WHERE u.email = 'mahasiswa1@example.com'), 4, '5'),
(2, (SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id = u.id WHERE u.email = 'mahasiswa1@example.com'), 5, '4'),
(2, (SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id = u.id WHERE u.email = 'mahasiswa1@example.com'), 6, 'Tingkatkan interaksi dengan mahasiswa');

-- Sample interventions linked to created mahasiswa and dosen
INSERT INTO intervensi (mahasiswa_id, dosen_id, judul, deskripsi, status, prioritas, due_date) VALUES
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id = u.id WHERE u.email = 'mahasiswa1@example.com'), 1, 'Bimbingan Akademik', 'Sesi konsultasi untuk meningkatkan IPK', 'IN_PROGRESS', 'HIGH', DATE_ADD(CURDATE(), INTERVAL 14 DAY)),
((SELECT m.id FROM mahasiswa m JOIN users u ON m.user_id = u.id WHERE u.email = 'mahasiswa2@example.com'), 2, 'Remedial Matematika Diskrit', 'Program perbaikan nilai mata kuliah Matematika Diskrit', 'OPEN', 'HIGH', DATE_ADD(CURDATE(), INTERVAL 30 DAY));

INSERT INTO audit_logs (user_id, aksi, entitas, entitas_id, meta_json, ip, ua) VALUES
(1, 'CREATE', 'INTERVENSI', 1, '{"mahasiswa_id": 3, "judul": "Bimbingan Akademik"}', '192.168.1.100', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'),
(2, 'CREATE', 'INTERVENSI', 2, '{"mahasiswa_id": 6, "judul": "Remedial Matematika Diskrit"}', '192.168.1.101', 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36'),
(1, 'UPDATE', 'PREDIKSI', 3, '{"old_prob": 0.32, "new_prob": 0.35}', '192.168.1.100', 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36');

INSERT INTO import_jobs (jenis, file_path, status, total, sukses, gagal, log) VALUES
('nilai', '/uploads/nilai_genap_2023.xlsx', 'SUCCESS', 150, 148, 2, '2 data gagal: NIM tidak ditemukan'),
('mahasiswa', '/uploads/mahasiswa_baru_2023.xlsx', 'PROCESSING', 50, 0, 0, 'Sedang diproses');