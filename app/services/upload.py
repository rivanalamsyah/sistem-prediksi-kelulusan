import os
import json
from datetime import datetime
import uuid

import pandas as pd
import numpy as np
from flask import current_app
from werkzeug.utils import secure_filename
import logging

from app import db
from app.models import Mahasiswa, ImportJob, Profile, Prediksi, User, NilaiAkademik
from app.services.prediction import prediction_service

# Logger
logger = logging.getLogger(__name__)

ALLOWED_EXTENSIONS = {"xlsx", "csv"}

def allowed_file(filename: str) -> bool:
    if not filename or '.' not in filename:
        return False
    ext = filename.rsplit('.', 1)[1].lower()
    from flask import current_app
    allowed = getattr(current_app.config, 'UPLOAD_EXTENSIONS', None) or current_app.config.get('UPLOAD_EXTENSIONS') or ALLOWED_EXTENSIONS
    allowed_norm = set([a.lstrip('.').lower() for a in allowed])
    return ext in allowed_norm

def save_file(file):
    """Save uploaded file to UPLOAD_FOLDER with a unique name and return the filename."""
    if not file:
        return None
    if not allowed_file(file.filename):
        return None
    filename = secure_filename(file.filename)
    unique_filename = f"{uuid.uuid4()}_{filename}"
    filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], unique_filename)
    file.save(filepath)
    return unique_filename

def validate_csv_headers_against_template():
    """
    Load expected headers from data/fitur_prediksi.csv and return them.
    This provides the canonical header format for validation.
    """
    try:
        # Look for template file in data directory
        app_dir = os.path.dirname(os.path.dirname(__file__))
        project_root = os.path.dirname(app_dir)
        
        template_paths = [
            os.path.join(project_root, 'data', 'fitur_prediksi.csv'),
            os.path.join(app_dir, 'data', 'fitur_prediksi.csv'),
        ]
        
        for template_path in template_paths:
            if os.path.exists(template_path):
                template_df = pd.read_csv(template_path, nrows=0)  # Just headers
                return list(template_df.columns.str.strip())
        
        # Fallback to expected headers if template not found
        return [
            'NIM', 'SemesterAktif', 'TotalSKS', 'JumlahUlang', 
            'IPS1', 'IPS2', 'IPS3', 'IPS4', 'IPS5', 'IPS6', 'IPS7', 'IPS8',
            'IPK', 'IPK_x_TotalSKS', 'IPK_squared', 'TotalSKS_squared', 
            'SKS_Bin', 'Status_IPK_Cukup', 'Status_IPK_Baik'
        ]
    except Exception as e:
        print(f"Warning: Could not load template headers: {e}")
        return []

def process_excel_upload(file_path: str, upload_type: str):
    """
    Process uploaded Excel file with enhanced validation and prediction handling.
    Supports both per-mata-kuliah and batch prediction formats.
    """
    import_job = ImportJob(
        jenis=upload_type,
        file_path=file_path,
        status='PROCESSING'
    )
    db.session.add(import_job)
    db.session.commit()

    try:
        # Load file based on extension
        ext = file_path.rsplit('.', 1)[-1].lower()
        if ext == 'csv':
            df = pd.read_csv(file_path)
        else:
            df = pd.read_excel(file_path)
        
        df.columns = df.columns.str.strip()

        # Normalize column names
        df = df.rename(columns={col: canonical_column_name(col) for col in df.columns})

        if upload_type == 'nilai_akademik':
            result = process_nilai_akademik_upload(df, import_job)
        else:
            raise ValueError(f"Unsupported upload type: {upload_type}")

        import_job.status = 'SUCCESS'
        import_job.total = result['total']
        import_job.sukses = result['success']
        import_job.gagal = result['failed']
        import_job.log = json.dumps(result.get('errors', []))
        db.session.commit()
        return result

    except Exception as e:
        import_job.status = 'FAILED'
        import_job.log = str(e)
        db.session.commit()
        raise

def canonical_column_name(col: str) -> str:
    """Normalize column names to canonical format"""
    if not isinstance(col, str):
        return col
    
    import re
    c = col.strip()
    low = c.lower()
    s = re.sub(r"[^0-9a-z]+", '_', low)

    # IPS columns (e.g. ips_1, ips1, ips-1)
    m = re.match(r"^ips[_-]?(\d+)$", s)
    if m:
        return f"IPS{int(m.group(1))}"
    if s.startswith('ips') and s[3:].isdigit():
        return f"IPS{int(s[3:])}"

    # Common feature mappings
    mappings = {
        'ipk': 'IPK', 'ip_k': 'IPK',
        'total_sks': 'TotalSKS', 'totalsks': 'TotalSKS', 'total-sks': 'TotalSKS',
        'sks_semester': 'SKS_per_semester', 'sks_per_semester': 'SKS_per_semester',
        'jumlah_mk_ulang': 'JumlahUlang', 'jumlah_mkulang': 'JumlahUlang', 'jumlahulang': 'JumlahUlang',
        'semester_aktif': 'SemesterAktif', 'semesteraktif': 'SemesterAktif', 'semester': 'SemesterAktif',
        'mahasiswa_id': 'mahasiswa_id', 'id_mahasiswa': 'mahasiswa_id', 'nim': 'NIM',
        'kode_mk': 'kode_mk', 'kode_mata_kuliah': 'kode_mk',
        'nama_mk': 'nama_mk', 'nama_mata_kuliah': 'nama_mk',
        'sks': 'sks',
        'nilai_angka': 'nilai_angka', 'nilaiangka': 'nilai_angka', 'grade': 'nilai_angka', 'nilai': 'nilai_angka',
        'ips_semester': 'ips_semester', 'ipssemester': 'ips_semester'
    }
    
    return mappings.get(s, c)

def process_batch_prediction_upload(df: pd.DataFrame, import_job: ImportJob):
    """
    Process batch prediction upload with CSV header validation.
    Validates against fitur_prediksi.csv template and runs predictions.
    """
    # Validate headers against template
    expected_headers = validate_csv_headers_against_template()
    
    # Check for required columns
    required_base = ['NIM', 'SemesterAktif', 'TotalSKS']
    missing_base = [col for col in required_base if col not in df.columns]
    
    if missing_base:
        raise ValueError(f"Missing required columns: {', '.join(missing_base)}")
    
    # Validate against template if available
    if expected_headers:
        # Allow subset of template columns, but validate format
        available_template_cols = [col for col in expected_headers if col in df.columns]
        if len(available_template_cols) < 5:  # Minimum viable columns
            raise ValueError(
                f"File format doesn't match template. Expected columns from: {', '.join(expected_headers[:10])}..."
            )
    
    # Fill missing IPS columns with NaN
    for i in range(1, 9):
        col = f'IPS{i}'
        if col not in df.columns:
            df[col] = np.nan
    
    # Fill missing derived features with NaN (will be calculated)
    derived_features = ['IPK', 'IPK_x_TotalSKS', 'IPK_squared', 'TotalSKS_squared', 'SKS_Bin', 'Status_IPK_Cukup', 'Status_IPK_Baik']
    for feature in derived_features:
        if feature not in df.columns:
            df[feature] = np.nan
    
    # Fill missing JumlahUlang with 0
    if 'JumlahUlang' not in df.columns:
        df['JumlahUlang'] = 0
    
    success_count = 0
    failed_count = 0
    errors = []
    predictions_saved = []

    # Map NIM values (case-insensitive) to mahasiswa.id
    nim_col = None
    for candidate in ['NIM', 'nim', 'Nim']:
        if candidate in df.columns:
            nim_col = candidate
            break

    mahasiswa_ids = []
    rows_to_predict = []

    if nim_col:
        # Query all profiles in one go to reduce DB hits
        nim_values = df[nim_col].astype(str).str.strip().tolist()
        profiles = Profile.query.filter(Profile.nim.in_(nim_values)).all()
        nim_to_mahasiswa = {p.nim.strip(): (Mahasiswa.query.filter_by(user_id=p.user_id).first().id if Mahasiswa.query.filter_by(user_id=p.user_id).first() else None) for p in profiles}

        for idx, row in df.iterrows():
            nim_val = str(row[nim_col]).strip()
            m_id = nim_to_mahasiswa.get(nim_val)
            if m_id:
                mahasiswa_ids.append(int(m_id))
                rows_to_predict.append(row)
            else:
                failed_count += 1
                errors.append({'row': idx + 1, 'nim': nim_val, 'error': 'NIM not found or mahasiswa missing'})
    else:
        # No NIM column provided: attempt to use 'mahasiswa_id' or 'id' columns
        if 'mahasiswa_id' in df.columns:
            mahasiswa_ids = df['mahasiswa_id'].astype(int).tolist()
            rows_to_predict = [df.iloc[i] for i in range(len(df))]
        elif 'id' in df.columns:
            mahasiswa_ids = df['id'].astype(int).tolist()
            rows_to_predict = [df.iloc[i] for i in range(len(df))]
        else:
            # As a last resort, we cannot safely map; return error
            raise ValueError("Could not determine student identifier column (expected 'NIM', 'mahasiswa_id' or 'id')")

    # Build a DataFrame only for valid rows
    if not rows_to_predict:
        return {
            'total': len(df),
            'success': success_count,
            'failed': failed_count,
            'errors': errors,
            'output_path': None,
            'predictions_saved': 0
        }

    df_valid = pd.DataFrame(rows_to_predict).reset_index(drop=True)

    # Now call the fast batch prediction and bulk save
    try:
        total_saved = prediction_service.predict_batch_and_save_fast(mahasiswa_ids, df_valid)
        success_count = total_saved
    except Exception as e:
        current_app.logger.exception('Batch prediction upload failed')
        errors.append({'general': str(e)})
        total_saved = 0

    # Save results file (best-effort) - original rows keep order
    try:
        output_path = save_prediction_results(df, [], import_job.file_path)
    except Exception as e:
        errors.append({'general': f'Could not save results file: {str(e)}'})
        output_path = None

    return {
        'total': len(df),
        'success': success_count,
        'failed': failed_count,
        'errors': errors,
        'output_path': output_path,
        'predictions_saved': total_saved
    }

def calculate_derived_features(data):
    """Calculate derived features needed for prediction"""
    # Calculate IPK from IPS values if not provided
    if pd.isna(data.get('IPK')):
        ips_values = []
        for i in range(1, 9):
            ips = data.get(f'IPS{i}')
            if pd.notna(ips) and ips > 0:
                ips_values.append(float(ips))
        
        if ips_values:
            data['IPK'] = sum(ips_values) / len(ips_values)
        else:
            data['IPK'] = 0.0
    
    # Calculate interaction features
    ipk = data.get('IPK', 0)
    total_sks = data.get('TotalSKS', 0)
    
    data['IPK_x_TotalSKS'] = ipk * total_sks
    data['IPK_squared'] = ipk ** 2
    data['TotalSKS_squared'] = total_sks ** 2
    
    # Calculate SKS_Bin (discretize TotalSKS into 5 bins)
    try:
        if total_sks > 0:
            # Simple binning based on typical SKS ranges
            if total_sks <= 20:
                data['SKS_Bin'] = 0
            elif total_sks <= 40:
                data['SKS_Bin'] = 1
            elif total_sks <= 60:
                data['SKS_Bin'] = 2
            elif total_sks <= 80:
                data['SKS_Bin'] = 3
            else:
                data['SKS_Bin'] = 4
        else:
            data['SKS_Bin'] = 0
    except:
        data['SKS_Bin'] = 0
    
    # Calculate Status_IPK indicators
    if ipk >= 2.0 and ipk < 2.75:
        data['Status_IPK_Cukup'] = 1
        data['Status_IPK_Baik'] = 0
    elif ipk >= 2.75 and ipk < 3.5:
        data['Status_IPK_Cukup'] = 0
        data['Status_IPK_Baik'] = 1
    else:
        data['Status_IPK_Cukup'] = 0
        data['Status_IPK_Baik'] = 0
    
    return data

def save_prediction_results(original_df, predictions, input_file_path):
    """Save prediction results alongside original data"""
    try:
        # Create results DataFrame
        results_data = []
        for i, pred in enumerate(predictions):
            results_data.append({
                'NIM': pred['nim'],
                'Probabilitas_Kelulusan': pred['probability'],
                'Prediksi_Kelulusan': 'Lulus Tepat Waktu' if pred['label'] else 'Tidak Lulus Tepat Waktu',
                'Threshold': pred['threshold'],
                'Tanggal_Prediksi': datetime.now().strftime('%Y-%m-%d %H:%M:%S')
            })
        
        results_df = pd.DataFrame(results_data)
        
        # Combine with original data
        combined_df = pd.concat([original_df.reset_index(drop=True), results_df.reset_index(drop=True)], axis=1)
        
        # Save to Excel file
        upload_folder = current_app.config.get('UPLOAD_FOLDER', '.')
        input_path = input_file_path if os.path.isabs(input_file_path) else os.path.join(upload_folder, input_file_path)
        output_path = os.path.splitext(input_path)[0] + '_hasil_prediksi.xlsx'
        
        combined_df.to_excel(output_path, index=False)
        return output_path
        
    except Exception as e:
        print(f"Error saving prediction results: {e}")
        return None

# process_nilai_upload removed since Nilai table removed

# trigger_prediction commented out since Nilai table removed
# def trigger_prediction(mahasiswa_id: int):
#     """Trigger prediction for a specific student based on current Nilai records."""
#     grades = Nilai.query.filter_by(mahasiswa_id=mahasiswa_id).all()
#     if not grades:
#         raise ValueError("No grades found for this student")
#
#     data = {}
#     for grade in grades:
#         data[f'IPS{grade.semester}'] = grade.ips_semester
#
#     ips_values = [grade.ips_semester for grade in grades]
#     data['IPK'] = sum(ips_values) / len(ips_values) if ips_values else 0
#     data['TotalSKS'] = sum(grade.sks for grade in grades)
#     data['SemesterAktif'] = max(grade.semester for grade in grades) if grades else 0
#     data['JumlahUlang'] = sum(1 for grade in grades if grade.nilai_angka < 2.0)
#
#     # Derive SKS per semester if possible
#     if data['SemesterAktif'] > 0:
#         data['SKS_per_semester'] = data['TotalSKS'] / data['SemesterAktif']
#
#     df = pd.DataFrame([data])
#     prediction_service.predict_and_save(mahasiswa_id, df)

def process_nilai_akademik_upload(df: pd.DataFrame, import_job: ImportJob):
    """
    Process uploaded dataframe for nilai akademik data.
    Expected columns: NIM, Nama, IPK, TotalSKS, SemesterAktif, IPS1-IPS8, JumlahUlang, StatusAktif
    """
    try:
        # DataFrame is already loaded and processed
        df.columns = df.columns.str.strip()

        # Required columns
        required_columns = ['NIM', 'Nama', 'IPK', 'TotalSKS', 'SemesterAktif', 'IPS1', 'IPS2', 'IPS3', 'IPS4', 'IPS5', 'IPS6', 'IPS7', 'IPS8', 'StatusAktif']
        missing_columns = [col for col in required_columns if col not in df.columns]

        if missing_columns:
            raise ValueError(f"Missing required columns: {', '.join(missing_columns)}")

        success_count = 0
        failed_count = 0
        errors = []

        for index, row in df.iterrows():
            try:
                nim = str(row['NIM']).strip()
                nama = str(row['Nama']).strip()

                # Check if NIM already exists
                existing_profile = Profile.query.filter_by(nim=nim).first()
                if existing_profile:
                    # Update existing profile
                    existing_profile.nama = nama
                    existing_profile.angkatan = int(row.get('Angkatan', 2021))
                    existing_profile.prodi = str(row.get('Prodi', 'Sistem Informasi')).strip()
                    existing_profile.kontak = str(row.get('Kontak', '')).strip() if pd.notna(row.get('Kontak')) else None

                    mahasiswa = Mahasiswa.query.filter_by(user_id=existing_profile.user_id).first()
                    if mahasiswa:
                        mahasiswa.status_aktif = bool(row.get('StatusAktif', True))
                else:
                    # Create new user and profile berdasarkan data lengkap dari upload
                    auto_email = f"student_{nim}@local.invalid"
                    user = User(email=auto_email, role='MAHASISWA')
                    user.set_password('changeme123')  # Password default, harus diubah oleh mahasiswa
                    db.session.add(user)
                    db.session.flush()

                    # Pastikan semua data profil lengkap sebelum insert
                    angkatan = int(row.get('Angkatan', 2021))
                    prodi = str(row.get('Prodi', 'Sistem Informasi')).strip()
                    kontak = str(row.get('Kontak', '')).strip() if pd.notna(row.get('Kontak')) else None

                    profile = Profile(
                        user_id=user.id,
                        nama=nama,
                        nim=nim,
                        angkatan=angkatan,
                        prodi=prodi,
                        kontak=kontak
                    )
                    db.session.add(profile)

                    # Create mahasiswa record dengan status aktif berdasarkan data
                    status_aktif = bool(row.get('StatusAktif', True))
                    mahasiswa = Mahasiswa(user_id=user.id, status_aktif=status_aktif)
                    db.session.add(mahasiswa)

                # Create or update NilaiAkademik record
                nilai_akademik_data = {
                    'semester_aktif': int(row['SemesterAktif']),
                    'total_sks': int(row['TotalSKS']),
                    'ipk': float(row['IPK']),
                    # compute sks_per_semester if not provided
                    'sks_per_semester': float(row['SKS_per_semester']) if 'SKS_per_semester' in df.columns and pd.notna(row.get('SKS_per_semester')) else (float(row['TotalSKS']) / int(row['SemesterAktif']) if int(row['SemesterAktif']) > 0 else 0.0),
                    'jumlah_ulang': int(row.get('JumlahUlang', 0))
                }

                # Add IPS values
                for i in range(1, 9):
                    ips_col = f'IPS{i}'
                    if ips_col in df.columns and pd.notna(row.get(ips_col)):
                        nilai_akademik_data[f'ips{i}'] = float(row[ips_col])

                # Check if NilaiAkademik already exists
                existing_nilai = NilaiAkademik.query.filter_by(mahasiswa_id=mahasiswa.id).first()
                if existing_nilai:
                    # Update existing record
                    for key, value in nilai_akademik_data.items():
                        setattr(existing_nilai, key, value)
                else:
                    # Create new record
                    nilai_akademik = NilaiAkademik(
                        mahasiswa_id=mahasiswa.id,
                        **nilai_akademik_data
                    )
                    db.session.add(nilai_akademik)

                # Store IPS values in profile features_json for prediction
                # Pastikan semua data akademik tersimpan untuk kebutuhan autentikasi dan prediksi
                features = {
                    'IPK': float(row['IPK']),
                    'TotalSKS': int(row['TotalSKS']),
                    'SemesterAktif': int(row['SemesterAktif']),
                    'JumlahUlang': int(row.get('JumlahUlang', 0)),
                    'SKS_per_semester': float(row['SKS_per_semester']) if 'SKS_per_semester' in df.columns and pd.notna(row.get('SKS_per_semester')) else (float(row['TotalSKS']) / int(row['SemesterAktif']) if int(row['SemesterAktif']) > 0 else 0.0)
                }

                # Add IPS values to features untuk data lengkap
                for i in range(1, 9):
                    ips_col = f'IPS{i}'
                    if ips_col in df.columns and pd.notna(row.get(ips_col)):
                        features[ips_col] = float(row[ips_col])

                # Simpan features ke profile yang sesuai
                if existing_profile:
                    existing_profile.features_json = json.dumps(features)
                else:
                    profile.features_json = json.dumps(features)

                db.session.commit()
                success_count += 1

            except Exception as e:
                db.session.rollback()
                failed_count += 1
                errors.append({'row': index + 1, 'error': str(e)})
                continue

        import_job.status = 'SUCCESS'
        import_job.total = len(df)
        import_job.sukses = success_count
        import_job.gagal = failed_count
        import_job.log = json.dumps(errors)
        db.session.commit()

        return {
            'total': len(df),
            'success': success_count,
            'failed': failed_count,
            'errors': errors
        }

    except Exception as e:
        import_job.status = 'FAILED'
        import_job.log = str(e)
        db.session.commit()
        raise
