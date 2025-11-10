#!/usr/bin/env python3
"""Seed script for prediksi_kelulusan.

Creates:
- 2 dosen (accounts + profiles)
- 10 mahasiswa (accounts + profiles + mahasiswa record + nilai_akademik + prediksi + intervensi + kuisioner_jawaban)

Run with:
    python scripts/seed_db.py

This script uses the application models and set_password to ensure password hashes are created using the same algorithm as the app.
"""
from datetime import datetime, date, timedelta
from random import uniform, randint, choice
from app import create_app, db
from app.models import (
    User, Profile, Mahasiswa, NilaiAkademik, Prediksi,
    Kuisioner, KuisionerItem, KuisionerJawaban, Intervensi, AuditLog, ImportJob
)


def create_dosen(email, password, nama, nim_alias, prodi='Sistem Informasi', angkatan=2010, kontak=None):
    u = User.query.filter_by(email=email).first()
    if not u:
        u = User(email=email, role='DOSEN')
        u.set_password(password)
        db.session.add(u)
        db.session.commit()
    p = Profile.query.filter_by(user_id=u.id).first()
    if not p:
        p = Profile(user_id=u.id, nama=nama, nim=nim_alias, prodi=prodi, angkatan=angkatan, kontak=kontak)
        db.session.add(p)
        db.session.commit()
    return u


def create_mahasiswa(nim, password, nama, prodi='Sistem Informasi', angkatan=2021, kontak=None):
    email = f"{nim}@example.com"
    u = User.query.filter_by(email=email).first()
    if not u:
        u = User(email=email, role='MAHASISWA')
        u.set_password(password)
        db.session.add(u)
        db.session.commit()

    p = Profile.query.filter_by(user_id=u.id).first()
    if not p:
        p = Profile(user_id=u.id, nama=nama, nim=nim, prodi=prodi, angkatan=angkatan, kontak=kontak)
        db.session.add(p)
        db.session.commit()

    m = Mahasiswa.query.filter_by(user_id=u.id).first()
    if not m:
        m = Mahasiswa(user_id=u.id)
        db.session.add(m)
        db.session.commit()

    return u, m, p


def create_nilai_for_mahasiswa(mahasiswa, semester, total_sks, ipk, jumlah_ulang, ips_list):
    existing = NilaiAkademik.query.filter_by(mahasiswa_id=mahasiswa.id).first()
    if existing:
        return existing
    sks_per_sem = round(total_sks / max(1, semester), 2)
    vals = {
        'mahasiswa_id': mahasiswa.id,
        'semester_aktif': semester,
        'total_sks': total_sks,
        'sks_per_semester': sks_per_sem,
        'ipk': round(ipk, 2),
        'jumlah_ulang': jumlah_ulang,
    }
    for i in range(1, 9):
        vals[f'ips{i}'] = round(ips_list[i-1], 2) if i <= len(ips_list) else None

    na = NilaiAkademik(**vals)
    db.session.add(na)
    db.session.commit()
    return na


def create_prediksi_for_mahasiswa(mahasiswa, probabilitas, threshold=0.5, model_version='SVM_seed_v1', input_features=None, business_rules_applied=False):
    # create a prediksi record
    label = 1 if probabilitas >= threshold else 0
    p = Prediksi(
        mahasiswa_id=mahasiswa.id,
        probabilitas=round(probabilitas, 5),
        label=label,
        threshold=threshold,
        model_version=model_version,
        input_features=input_features or {},
        business_rules_applied=business_rules_applied,
        original_prediction=None,
        original_probability=None
    )
    db.session.add(p)
    db.session.commit()
    return p


def create_intervensi(mahasiswa, dosen_user, judul, deskripsi, status='OPEN', prioritas='MEDIUM', due_in_days=14):
    iv = Intervensi(
        mahasiswa_id=mahasiswa.id,
        dosen_id=dosen_user.id if dosen_user else None,
        judul=judul,
        deskripsi=deskripsi,
        status=status,
        prioritas=prioritas,
        due_date=date.today() + timedelta(days=due_in_days)
    )
    db.session.add(iv)
    db.session.commit()
    return iv


def ensure_kuisioner_and_items():
    # create a small set of kuisioner and items if not exist
    q = Kuisioner.query.filter_by(judul='Kepuasan Pembelajaran Daring').first()
    if q:
        return q

    k1 = Kuisioner(judul='Kepuasan Pembelajaran Daring', deskripsi='Survei evaluasi proses pembelajaran daring', status_publikasi=1)
    db.session.add(k1)
    db.session.commit()

    items = [
        KuisionerItem(kuisioner_id=k1.id, tipe='LIKERT', pertanyaan='Seberapa puas Anda dengan kualitas materi pembelajaran daring?', urutan=1),
        KuisionerItem(kuisioner_id=k1.id, tipe='LIKERT', pertanyaan='Seberapa baik interaksi dengan dosen selama pembelajaran daring?', urutan=2),
        KuisionerItem(kuisioner_id=k1.id, tipe='MULTIPLE_CHOICE', pertanyaan='Platform mana yang paling efektif untuk pembelajaran daring?', opsi_json='["Zoom", "Google Meet", "Microsoft Teams", "Lainnya"]', urutan=3)
    ]
    db.session.add_all(items)
    db.session.commit()
    return k1


def answer_kuisioner_for_student(kuisioner, mahasiswa, answers):
    # answers: list of tuples (item_index_starting_0, answer_string)
    for item_idx, ans in answers:
        item = KuisionerItem.query.filter_by(kuisioner_id=kuisioner.id).offset(item_idx).first()
        if not item:
            continue
        existing = KuisionerJawaban.query.filter_by(kuisioner_id=kuisioner.id, mahasiswa_id=mahasiswa.id, item_id=item.id).first()
        if existing:
            continue
        j = KuisionerJawaban(kuisioner_id=kuisioner.id, mahasiswa_id=mahasiswa.id, item_id=item.id, jawaban=str(ans))
        db.session.add(j)
    db.session.commit()


def main():
    app = create_app()
    with app.app_context():
        print('Ensuring DB tables exist...')
        db.create_all()

        print('Creating 2 dosen accounts...')
        dosen1 = create_dosen('dosen1@example.com', 'dosenpass1', 'Dr. Ahmad Santoso', 'D001', kontak='081234567890')
        dosen2 = create_dosen('dosen2@example.com', 'dosenpass2', 'Prof. Siti Rahayu', 'D002', angkatan=2008, kontak='081298765432')

        print('Creating 10 mahasiswa accounts and related data...')
        mahasiswa_list = []
        for i in range(1, 11):
            nim = f'M2021{100 + i}'
            nama = f'Mahasiswa {i:02d}'
            pwd = f'mhs{i}pass'
            user, m, profile = create_mahasiswa(nim, pwd, nama, angkatan=2021, kontak=f'081300000{100 + i}')
            mahasiswa_list.append((user, m, profile, pwd))

        print('Adding nilai akademik, prediksi and intervensi for each mahasiswa...')
        for idx, (user, m, profile, pwd) in enumerate(mahasiswa_list, start=1):
            semester = choice([3,4,5,6,7,8])
            total_sks = semester * 15 + randint(-3, 6)
            # create ips values with slight variation
            ips_vals = [round(uniform(2.2, 3.9), 2) for _ in range(8)]
            ipk = sum(ips_vals[:semester if semester <= 8 else 8]) / (semester if semester <= 8 else 8)
            jumlah_ulang = choice([0, 0, 1, 1, 2])
            na = create_nilai_for_mahasiswa(m, semester, total_sks, ipk, jumlah_ulang, ips_vals)

            # simple heuristic for probability: scale ipk into [0.2,0.95]
            prob = min(max((ipk - 1.5) / 2.5, 0.2), 0.95)
            pred = create_prediksi_for_mahasiswa(m, prob, threshold=0.5, input_features={'ipk': float(round(ipk,2)), 'TotalSKS': total_sks})

            # For some students create an intervention assigned to dosen
            if idx % 3 == 0:
                iv = create_intervensi(m, dosen1 if idx % 2 == 0 else dosen2, 'Bimbingan Akademik', 'Sesi konsultasi untuk meningkatkan performa akademik', status='IN_PROGRESS', prioritas='HIGH', due_in_days=14)

        print('Creating kuisioner and answers...')
        kuis = ensure_kuisioner_and_items()
        # answer first kuisioner for first 5 students
        for (user, m, p, pwd) in mahasiswa_list[:5]:
            answer_kuisioner_for_student(kuis, m, [(0, '4'), (1, '4'), (2, 'Google Meet')])

        print('Adding a few audit logs and import job samples...')
        al1 = AuditLog(user_id=dosen1.id, aksi='CREATE', entitas='INTERVENSI', entitas_id=1, meta_json={'note': 'Seed data created'}, ip='127.0.0.1', ua='seed-script')
        db.session.add(al1)
        db.session.commit()

        ij = ImportJob(jenis='nilai', file_path='/uploads/seed_nilai.xlsx', status='SUCCESS', total=10, sukses=10, gagal=0, log='Seed import completed')
        db.session.add(ij)
        db.session.commit()

        print('\nSeed data created successfully. Credentials:')
        print('DOSEN:')
        print(f"  - {dosen1.email} / password: dosenpass1")
        print(f"  - {dosen2.email} / password: dosenpass2")
        print('MAHASISWA (email used for login is <NIM>@example.com):')
        for user, m, p, pwd in mahasiswa_list:
            print(f"  - {p.nim} -> login: {user.email} / password: {pwd}")


if __name__ == '__main__':
    main()
