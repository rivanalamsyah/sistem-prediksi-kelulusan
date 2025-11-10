from flask import Blueprint, render_template, request, redirect, url_for, flash, jsonify, current_app, send_file
from werkzeug.utils import secure_filename
from flask_login import login_required, current_user
from app.auth import dosen_required
from app import db
from app.models import User, Profile, Mahasiswa, Prediksi, Kuisioner, Intervensi, KuisionerJawaban, AuditLog, ImportJob, NilaiAkademik
from app.services.prediction import prediction_service
from app.forms import MahasiswaForm, KuisionerForm, IntervensiForm, ProfileForm, ModelUploadForm
from app.services.upload import process_excel_upload, save_file, allowed_file
import pandas as pd
import io
import os
import json
from datetime import datetime, timedelta
import shutil
from types import SimpleNamespace
from sqlalchemy.orm import joinedload
import joblib
from collections import defaultdict

bp = Blueprint('dosen', __name__)

# --- Helper Functions ---
def get_file_size(file_path):
    """Get human-readable file size"""
    try:
        size_bytes = os.path.getsize(file_path)
        # Convert to human readable format
        for unit in ['B', 'KB', 'MB', 'GB']:
            if size_bytes < 1024.0:
                return f"{size_bytes:.1f} {unit}"
            size_bytes /= 1024.0
        return f"{size_bytes:.1f} TB"
    except (OSError, TypeError):
        return 'N/A'

# --- Endpoint AJAX untuk recent uploads (JSON) ---
@bp.route('/nilai_upload/recent_uploads')
@dosen_required
def nilai_upload_recent_uploads():
    recent_uploads = ImportJob.query.filter_by(jenis='nilai_akademik')\
                                   .order_by(ImportJob.created_at.desc())\
                                   .limit(5).all()
    formatted_uploads = []
    for upload in recent_uploads:
        file_size = 'N/A'
        if upload.file_path and os.path.exists(upload.file_path):
            file_size = get_file_size(upload.file_path)
            
        formatted_uploads.append({
            'filename': os.path.basename(upload.file_path) if upload.file_path else 'Unknown',
            'record_count': upload.total or 0,
            'file_size': file_size,
            'upload_time': upload.created_at.strftime('%d-%m-%Y %H:%M'),
            'status': upload.status
        })
    return jsonify({'uploads': formatted_uploads})

# --- Download Mahasiswa Excel/CSV ---
@bp.route('/download_mahasiswa_excel')
@dosen_required
def download_mahasiswa_excel():
    # Ambil data mahasiswa dan profil
    mahasiswa_list = Mahasiswa.query.options(joinedload(Mahasiswa.user).joinedload(User.profile)).all()
    data = []
    for m in mahasiswa_list:
        profile = m.user.profile if m.user else None
        data.append({
            'nim': profile.nim if profile else '',
            'nama': profile.nama if profile else '',
            'status_aktif': 'aktif' if m.status_aktif else 'tidak_aktif',
            'created_at': m.created_at.strftime('%Y-%m-%d %H:%M:%S') if m.created_at else '',
        })
    df = pd.DataFrame(data)
    output = io.BytesIO()
    df.to_excel(output, index=False, engine='openpyxl')
    output.seek(0)
    return send_file(
        output,
        mimetype='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        as_attachment=True,
        download_name='mahasiswa_data.xlsx'
    )

@bp.route('/download_mahasiswa_csv')
@dosen_required
def download_mahasiswa_csv():
    mahasiswa_list = Mahasiswa.query.options(joinedload(Mahasiswa.user).joinedload(User.profile)).all()
    data = []
    for m in mahasiswa_list:
        profile = m.user.profile if m.user else None
        data.append({
            'nim': profile.nim if profile else '',
            'nama': profile.nama if profile else '',
            'status_aktif': 'aktif' if m.status_aktif else 'tidak_aktif',
            'created_at': m.created_at.strftime('%Y-%m-%d %H:%M:%S') if m.created_at else '',
        })
    df = pd.DataFrame(data)
    output = io.BytesIO()
    df.to_csv(output, index=False, encoding='utf-8-sig')
    output.seek(0)
    return send_file(
        output,
        mimetype='text/csv',
        as_attachment=True,
        download_name='mahasiswa_data.csv'
    )

@bp.route('/api/dashboard/grade_stats')
@dosen_required
def get_grade_stats():
    max_semester = request.args.get('max_semester', 'all')

    # Get grade stats from NilaiAkademik table
    query = db.session.query(
        NilaiAkademik.semester_aktif.label('semester'),
        db.func.avg(NilaiAkademik.ipk).label('avg_ipk'),
        db.func.count(NilaiAkademik.mahasiswa_id.distinct()).label('total_students')
    ).group_by(NilaiAkademik.semester_aktif).order_by(NilaiAkademik.semester_aktif)

    if max_semester != 'all':
        try:
            max_sem = int(max_semester)
            query = query.filter(NilaiAkademik.semester_aktif <= max_sem)
        except ValueError:
            pass

    grade_stats = query.all()

    # Format the response
    stats_list = []
    for stat in grade_stats:
        stats_list.append({
            'semester': stat.semester,
            'avg_ips': round(float(stat.avg_ipk), 2) if stat.avg_ipk else 0.0,
            'total_students': stat.total_students
        })

    return jsonify(stats_list)

@bp.route('/dashboard')
@dosen_required
def dashboard():
    # Get dashboard KPIs
    total_mahasiswa = Mahasiswa.query.count()
    mahasiswa_aktif = Mahasiswa.query.filter_by(status_aktif=True).count()

    # Get latest predictions
    latest_predictions = db.session.query(
        Prediksi.mahasiswa_id,
        db.func.max(Prediksi.created_at).label('max_created_at')
    ).group_by(Prediksi.mahasiswa_id).subquery()

    predictions = db.session.query(
        Prediksi,
        Mahasiswa,
        Profile
    ).join(Mahasiswa, Prediksi.mahasiswa_id == Mahasiswa.id)\
     .join(Profile, Mahasiswa.user_id == Profile.user_id)\
     .join(latest_predictions,
           (Prediksi.mahasiswa_id == latest_predictions.c.mahasiswa_id) &
           (Prediksi.created_at == latest_predictions.c.max_created_at)).all()

    # Calculate KPIs
    at_risk_count = sum(1 for p in predictions if not p[0].label)
    at_risk_percentage = (at_risk_count / total_mahasiswa) * 100 if total_mahasiswa > 0 else 0

    # Count mahasiswa with "Tidak Tepat Waktu" status
    tidak_tepat_waktu_count = at_risk_count

    # Get top 10 at-risk students
    at_risk_students = sorted([p for p in predictions if not p[0].label],
                             key=lambda x: x[0].probabilitas, reverse=True)[:10]

    # Get intervention statistics
    interventions = Intervensi.query.all()
    intervention_stats = {
        'total': len(interventions),
        'open': sum(1 for i in interventions if i.status == 'OPEN'),
        'in_progress': sum(1 for i in interventions if i.status == 'IN_PROGRESS'),
        'done': sum(1 for i in interventions if i.status == 'DONE')
    }

    # Get questionnaire statistics
    published_questionnaires = Kuisioner.query.filter_by(status_publikasi=True).all()
    questionnaire_stats = {
        'total': len(published_questionnaires),
        'response_rate': 0  # Placeholder
    }

    # Get grade stats from NilaiAkademik table
    grade_stats_query = db.session.query(
        NilaiAkademik.semester_aktif.label('semester'),
        db.func.avg(NilaiAkademik.ipk).label('avg_ips'),
        db.func.count(NilaiAkademik.mahasiswa_id.distinct()).label('total_students')
    ).group_by(NilaiAkademik.semester_aktif).order_by(NilaiAkademik.semester_aktif).all()

    grade_stats = []
    for stat in grade_stats_query:
        grade_stats.append({
            'semester': stat.semester,
            'avg_ips': round(float(stat.avg_ips), 2) if stat.avg_ips else 0.0,
            'total_students': stat.total_students
        })

    # Recent activity (last 7 days)
    week_ago = datetime.now() - timedelta(days=7)
    recent_predictions = Prediksi.query.filter(Prediksi.created_at >= week_ago).count()
    recent_interventions = Intervensi.query.filter(Intervensi.created_at >= week_ago).count()

    # Top performing students - get students with highest IPK (actual academic performance)
    # Get all students with latest nilai akademik data
    mahasiswa_with_nilai = db.session.query(
        Mahasiswa,
        Profile,
        NilaiAkademik.ipk.label('latest_ipk'),
        NilaiAkademik.ips1, NilaiAkademik.ips2, NilaiAkademik.ips3, NilaiAkademik.ips4,
        NilaiAkademik.ips5, NilaiAkademik.ips6, NilaiAkademik.ips7, NilaiAkademik.ips8
    ).join(Profile, Mahasiswa.user_id == Profile.user_id)\
     .join(NilaiAkademik, Mahasiswa.id == NilaiAkademik.mahasiswa_id)\
     .filter(NilaiAkademik.ipk.isnot(None))\
     .order_by(NilaiAkademik.ipk.desc()).limit(5).all()

    # Get full student data for top students
    top_students = []
    for row in mahasiswa_with_nilai:
        mahasiswa = row[0]
        profile = row[1]
        ipk = row[2]
        ips_values = [row[i] for i in range(3, 11) if row[i] is not None]  # ips1 to ips8
        ips_rata_rata = sum(ips_values) / len(ips_values) if ips_values else 0

        # Get latest prediction for this student
        latest_pred = Prediksi.query.filter_by(mahasiswa_id=mahasiswa.id)\
                                   .order_by(Prediksi.created_at.desc()).first()

        # Add calculated field to profile object
        if profile:
            profile.ips_rata_rata = ips_rata_rata

        top_students.append({
            'mahasiswa': mahasiswa,
            'profile': profile,
            'prediction': latest_pred
        })

    # Provide model_info to templates that display model KPIs
    try:
        model_info = prediction_service.get_model_info()
    except Exception:
        model_info = None

    # Get dynamic threshold from model
    threshold = model_info.get('threshold', 0.5) if model_info else 0.5

    # Risk level distribution using dynamic threshold
    risk_levels = {
        'high_risk': sum(1 for p in predictions if not p[0].label and p[0].probabilitas < threshold),
        'medium_risk': sum(1 for p in predictions if not p[0].label and threshold <= p[0].probabilitas < 0.6),
        'low_risk': sum(1 for p in predictions if not p[0].label and p[0].probabilitas >= 0.6),
        'safe': sum(1 for p in predictions if p[0].label)
    }

    return render_template(
        'dosen/dashboard.html',
        title='Dashboard Dosen',
        total_mahasiswa=total_mahasiswa,
        mahasiswa_aktif=mahasiswa_aktif,
        at_risk_count=at_risk_count,
        tidak_tepat_waktu_count=tidak_tepat_waktu_count,
        at_risk_percentage=at_risk_percentage,
        at_risk_students=at_risk_students,
        intervention_stats=intervention_stats,
        questionnaire_stats=questionnaire_stats,
        grade_stats=grade_stats,
        risk_levels=risk_levels,
        recent_predictions=recent_predictions,
        recent_interventions=recent_interventions,
        top_students=top_students,
        model_info=model_info
    )

@bp.route('/mahasiswa')
@dosen_required
def mahasiswa_list():
    # Get query parameters
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 25, type=int)
    search = request.args.get('search', '').strip()
    status_filter = request.args.get('status', '')
    sort = request.args.get('sort', 'nama')
    order = request.args.get('order', 'asc')

    # Base query (eager load Profile via User to ensure mahasiswa.profile.nim is available)
    query = Mahasiswa.query.options(joinedload(Mahasiswa.user).joinedload(User.profile))\
                           .join(Profile, Mahasiswa.user_id == Profile.user_id)

    # Apply search filter
    if search:
        query = query.filter(
            db.or_(
                Profile.nama.ilike(f'%{search}%'),
                Profile.nim.ilike(f'%{search}%')
            )
        )

    # Apply status filter
    if status_filter == 'aktif':
        query = query.filter(Mahasiswa.status_aktif == True)
    elif status_filter == 'tidak_aktif':
        query = query.filter(Mahasiswa.status_aktif == False)

    # Apply sorting
    if sort == 'nama':
        query = query.order_by(Profile.nama.asc() if order == 'asc' else Profile.nama.desc())
    elif sort == 'nim':
        query = query.order_by(Profile.nim.asc() if order == 'asc' else Profile.nim.desc())
    elif sort == 'ipk':
        try:
            latest_nilai_subq = db.session.query(
                NilaiAkademik.mahasiswa_id,
                db.func.max(NilaiAkademik.created_at).label('max_created')
            ).group_by(NilaiAkademik.mahasiswa_id).subquery()

            query = query.join(latest_nilai_subq, Mahasiswa.id == latest_nilai_subq.c.mahasiswa_id)
            query = query.join(NilaiAkademik, (NilaiAkademik.mahasiswa_id == Mahasiswa.id) & (NilaiAkademik.created_at == latest_nilai_subq.c.max_created))
            null_marker = db.case([(NilaiAkademik.ipk == None, 1)], else_=0)
            if order == 'asc':
                query = query.order_by(null_marker.desc(), NilaiAkademik.ipk.asc())
            else:
                query = query.order_by(null_marker.asc(), NilaiAkademik.ipk.desc())
        except Exception:
            query = query.order_by(Profile.nama.asc())
    else:
        query = query.order_by(Profile.nama.asc())

    # Paginate
    mahasiswa_list = query.paginate(page=page, per_page=per_page, error_out=False)

    # Get latest nilai akademik for each mahasiswa
    latest_nilai_akademik = {}
    for mahasiswa in mahasiswa_list.items:
        latest_nilai = NilaiAkademik.query.filter_by(mahasiswa_id=mahasiswa.id)\
                                         .order_by(NilaiAkademik.created_at.desc()).first()
        if latest_nilai:
            latest_nilai_akademik[mahasiswa.id] = latest_nilai

    # Map latest prediction per mahasiswa for accurate display in table
    latest_prediksi = {}
    for mahasiswa in mahasiswa_list.items:
        try:
            latest_p = Prediksi.query.filter_by(mahasiswa_id=mahasiswa.id)\
                                     .order_by(Prediksi.created_at.desc()).first()
            if latest_p:
                latest_prediksi[mahasiswa.id] = latest_p
        except Exception:
            continue

    # Prepare args dict for pagination links
    args_dict = {
        'search': search,
        'status': status_filter,
        'per_page': per_page,
        'sort': sort,
        'order': order
    }

    return render_template(
        'dosen/mahasiswa.html',
        title='Manajemen Mahasiswa',
        mahasiswa_list=mahasiswa_list,
        latest_nilai_akademik=latest_nilai_akademik,
        latest_prediksi=latest_prediksi,
        args_dict=args_dict
    )

@bp.route('/nilai_upload', methods=['GET', 'POST'])
@dosen_required
def nilai_upload():
    form = ModelUploadForm()

    # Handle AJAX POST request
    if request.method == 'POST' and request.headers.get('X-Requested-With') == 'XMLHttpRequest':
        # Grab file directly from request to support custom HTML input name="file"
        file = request.files.get('file')
        if file and allowed_file(file.filename):
            filename = save_file(file)
            if not filename:
                return jsonify({'success': False, 'error': 'File tidak diizinkan'}), 400

            try:
                result = process_excel_upload(os.path.join(current_app.config['UPLOAD_FOLDER'], filename), 'nilai_akademik')

                # Run prediction if checkbox is checked
                run_predict = request.form.get('run_predict') == 'true'
                if run_predict and result.get('success', 0) > 0:
                    try:
                        prediction_service.predict_all_students()
                    except Exception as e:
                        current_app.logger.warning(f"Failed to run predictions after upload: {str(e)}")

                return jsonify({
                    'success': True,
                    'message': 'Data berhasil diupload dan disimpan ke sistem',
                    'total': result.get('total', 0),
                    'success_count': result.get('success', 0),
                    'failed_count': result.get('failed', 0),
                    'errors': result.get('errors', [])
                })

            except Exception as e:
                current_app.logger.error(f"Upload error: {str(e)}")
                return jsonify({'success': False, 'error': f'Gagal memproses file: {str(e)}'}), 500
        else:
            return jsonify({'success': False, 'error': 'File tidak valid atau tidak ada file yang dipilih'}), 400

    # Handle regular POST request (fallback)
    if request.method == 'POST':
        file = request.files.get('file')
        if file and allowed_file(file.filename):
            filename = save_file(file)
            if not filename:
                flash('File tidak diizinkan', 'danger')
                return redirect(url_for('dosen.nilai_upload'))
            try:
                result = process_excel_upload(os.path.join(current_app.config['UPLOAD_FOLDER'], filename), 'nilai_akademik')
                if result.get('success', 0) > 0:
                    flash('File berhasil diupload dan data disimpan.', 'success')
                    return redirect(url_for('dosen.mahasiswa_list'))
                else:
                    flash(f"Upload gagal: {result.get('error', 'Unknown error')}", 'danger')
            except Exception as e:
                flash(f'Gagal memproses file: {str(e)}', 'danger')
        else:
            flash('File tidak valid atau tidak ada file yang dipilih', 'danger')

    # Get recent uploads
    recent_uploads = ImportJob.query.filter_by(jenis='nilai_akademik')\
                                   .order_by(ImportJob.created_at.desc())\
                                   .limit(5).all()

    # Format recent uploads for template
    formatted_uploads = []
    for upload in recent_uploads:
        file_size = 'N/A'
        if upload.file_path and os.path.exists(upload.file_path):
            file_size = get_file_size(upload.file_path)
            
        formatted_uploads.append({
            'filename': os.path.basename(upload.file_path) if upload.file_path else 'Unknown',
            'record_count': upload.total or 0,
            'file_size': file_size,
            'upload_time': upload.created_at,
            'status': upload.status
        })

    return render_template('dosen/nilai_upload.html', title='Upload Nilai', form=form, recent_uploads=formatted_uploads)

@bp.route('/prediksi')
@dosen_required
def prediksi_list():
    # Get predictions with pagination and only latest per mahasiswa
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 25, type=int)
    # Keep track of the filter mode for UI (template expects this), default 'all' (show all history)
    filter_mode = request.args.get('filter', 'all')
    # Optional status filter: expected values 'true'|'false' or empty
    status_filter = request.args.get('status', '')

    # Only latest prediction per mahasiswa (exclude mahasiswa without any prediction)
    latest_predictions_subquery = db.session.query(
        Prediksi.mahasiswa_id,
        db.func.max(Prediksi.created_at).label('max_created')
    ).group_by(Prediksi.mahasiswa_id).subquery()

    query = db.session.query(Prediksi, Mahasiswa, Profile)\
        .join(latest_predictions_subquery,
              (Prediksi.mahasiswa_id == latest_predictions_subquery.c.mahasiswa_id) &
              (Prediksi.created_at == latest_predictions_subquery.c.max_created))\
        .join(Mahasiswa, Prediksi.mahasiswa_id == Mahasiswa.id)\
        .join(Profile, Mahasiswa.user_id == Profile.user_id)\
        .order_by(Prediksi.created_at.desc())

    # Apply status filter if requested (only 'true' or 'false')
    if status_filter.lower() in ('true', 'false'):
        desired = True if status_filter.lower() == 'true' else False
        query = query.filter(Prediksi.label == desired)

    predictions = query.paginate(page=page, per_page=per_page, error_out=False)

    # Wrap pagination items into attribute-accessible rows for template compatibility
    items = []
    for row in predictions.items:
        try:
            pred_obj, mhs_obj, prof_obj = row
        except Exception:
            pred_obj = row[0] if len(row) > 0 else None
            mhs_obj = row[1] if len(row) > 1 else None
            prof_obj = row[2] if len(row) > 2 else None
        items.append(SimpleNamespace(Prediksi=pred_obj, Mahasiswa=mhs_obj, Profile=prof_obj))

    first_idx = (predictions.page - 1) * predictions.per_page + 1 if predictions.total > 0 else 0
    last_idx = min(predictions.page * predictions.per_page, predictions.total) if predictions.total > 0 else 0


    # Add iter_pages method for Jinja2 pagination compatibility
    def iter_pages(left_edge=2, left_current=2, right_current=2, right_edge=2):
        last = 0
        for num in range(1, predictions.pages + 1):
            if (
                num <= left_edge
                or (num > predictions.page - left_current - 1 and num < predictions.page + right_current)
                or num > predictions.pages - right_edge
            ):
                if last + 1 != num:
                    yield None
                yield num
                last = num

    wrapped_predictions = SimpleNamespace(
        items=items,
        pages=predictions.pages,
        total=predictions.total,
        page=predictions.page,
        per_page=predictions.per_page,
        has_prev=predictions.has_prev,
        has_next=predictions.has_next,
        prev_num=predictions.prev_num,
        next_num=predictions.next_num,
        first=first_idx,
        last=last_idx,
        iter_pages=iter_pages
    )

    return render_template('dosen/prediksi.html', title='Hasil Prediksi', predictions=wrapped_predictions, filter_mode=filter_mode, status_filter=status_filter, per_page=per_page)

@bp.route('/model_info')
@dosen_required
def model_info():
    try:
        model_info_data = prediction_service.get_model_info()
    except Exception as e:
        model_info_data = {'error': str(e)}

    # List available model files in skripsi/model/ directory (absolute path)
    model_dir = os.path.join(current_app.root_path, '..', 'skripsi', 'model')
    model_dir = os.path.abspath(model_dir)
    available_models = []
    if os.path.exists(model_dir):
        for fname in os.listdir(model_dir):
            if fname.endswith('.joblib'):
                fpath = os.path.join(model_dir, fname)
                uploaded = datetime.fromtimestamp(os.path.getmtime(fpath)).strftime('%Y-%m-%d %H:%M')
                available_models.append({'filename': fname, 'uploaded': uploaded})
    available_models = sorted(available_models, key=lambda x: x['uploaded'], reverse=True)

    return render_template('dosen/model_info.html', title='Model Information', model_info=model_info_data, available_models=available_models)

@bp.route('/kuisioner')
@dosen_required
def kuisioner_list():
    try:
        # Get filter params
        page = request.args.get('page', 1, type=int)
        per_page = request.args.get('per_page', 25, type=int)
        search = request.args.get('search', '', type=str).strip()
        status = request.args.get('status', '', type=str)
        sort = request.args.get('sort', 'created_desc', type=str)

        query = Kuisioner.query
        # Search by judul
        if search:
            query = query.filter(Kuisioner.judul.ilike(f"%{search}%"))
        # Filter by status
        if status == 'aktif':
            query = query.filter(Kuisioner.status_publikasi == True)
        elif status == 'draft':
            query = query.filter(Kuisioner.status_publikasi == False)
        # Sort
        if sort == 'created_asc':
            query = query.order_by(Kuisioner.created_at.asc())
        elif sort == 'title_asc':
            query = query.order_by(Kuisioner.judul.asc())
        elif sort == 'title_desc':
            query = query.order_by(Kuisioner.judul.desc())
        else:  # created_desc (default)
            query = query.order_by(Kuisioner.created_at.desc())

        kuisioner_list = query.paginate(page=page, per_page=per_page, error_out=False)

        # Calculate total respondents and response rate (global)
        total_responden = KuisionerJawaban.query.distinct(KuisionerJawaban.mahasiswa_id).count()
        total_mahasiswa = Mahasiswa.query.count()
        response_rate = min(100, (total_responden / total_mahasiswa * 100)) if total_mahasiswa > 0 else 0

        # Build per-kuisioner counts for Questions/Responses/ResponseRate
        ids = [k.id for k in kuisioner_list.items]
        questions_count_map = {}
        responses_count_map = {}
        response_rate_map = {}
        if ids:
            from app.models import KuisionerItem
            # Questions per kuisioner
            q_counts = db.session.query(
                KuisionerItem.kuisioner_id, db.func.count(KuisionerItem.id)
            ).filter(KuisionerItem.kuisioner_id.in_(ids)).group_by(KuisionerItem.kuisioner_id).all()
            for k_id, cnt in q_counts:
                questions_count_map[k_id] = int(cnt or 0)
            # Distinct respondents per kuisioner
            r_counts = db.session.query(
                KuisionerJawaban.kuisioner_id, db.func.count(db.func.distinct(KuisionerJawaban.mahasiswa_id))
            ).filter(KuisionerJawaban.kuisioner_id.in_(ids)).group_by(KuisionerJawaban.kuisioner_id).all()
            for k_id, cnt in r_counts:
                responses_count_map[k_id] = int(cnt or 0)
            # Response rate per kuisioner
            for k_id in ids:
                resp = responses_count_map.get(k_id, 0)
                response_rate_map[k_id] = min(100, (resp / total_mahasiswa * 100)) if total_mahasiswa > 0 else 0.0

        # Calculate average completion time
        completion_times = []
        grp = defaultdict(lambda: {'min': None, 'max': None})
        for r in KuisionerJawaban.query.all():
            g = grp[r.mahasiswa_id]
            if r.created_at and (g['min'] is None or r.created_at < g['min']):
                g['min'] = r.created_at
            if r.submitted_at and (g['max'] is None or r.submitted_at > g['max']):
                g['max'] = r.submitted_at
        for g in grp.values():
            if g['min'] and g['max'] and g['max'] >= g['min']:
                completion_times.append((g['max'] - g['min']).total_seconds() / 60.0)
        average_completion_time = sum(completion_times) / len(completion_times) if completion_times else 0

        # Set attributes on kuisioner objects for template
        for kuisioner in kuisioner_list.items:
            kuisioner.responses = responses_count_map.get(kuisioner.id, 0)
            kuisioner.questions = questions_count_map.get(kuisioner.id, 0)

        return render_template('dosen/kuisioner.html', title='Manajemen Kuisioner',
                              kuisioner_list=kuisioner_list, response_rate=response_rate,
                              total_responden=total_responden, total_mahasiswa=total_mahasiswa,
                              questions_count_map=questions_count_map,
                              responses_count_map=responses_count_map,
                              response_rate_map=response_rate_map,
                              average_completion_time=average_completion_time)
    except Exception as e:
        current_app.logger.error(f"Error in kuisioner_list: {str(e)}")
        flash('Terjadi kesalahan saat memuat daftar kuisioner.', 'danger')
        return redirect(url_for('dosen.dashboard'))

@bp.route('/intervensi')
@dosen_required
def intervensi_list():
    # Get interventions with pagination
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 25, type=int)

    interventions = Intervensi.query.order_by(Intervensi.created_at.desc())\
                                  .paginate(page=page, per_page=per_page, error_out=False)

    return render_template('dosen/intervensi.html', title='Manajemen Intervensi', interventions=interventions)

@bp.route('/profile', methods=['GET', 'POST'])
@dosen_required
def profile():
    form = ProfileForm()
    if form.validate_on_submit():
        # Handle profile update logic here
        pass
    return render_template('dosen/profile.html', title='Profil', form=form)

@bp.route('/mahasiswa/add', methods=['GET', 'POST'])
@dosen_required
def add_mahasiswa():
    form = MahasiswaForm()
    if form.validate_on_submit():
        try:
            # Create User account for the mahasiswa
            user = User(email=f"{form.nim.data}@student.university.ac.id", role='MAHASISWA')
            # Set default password for new mahasiswa user
            default_password = 'defaultpassword123'
            user.set_password(default_password)
            db.session.add(user)
            db.session.flush()  # Get user.id

            # Create Profile
            profile = Profile(
                user_id=user.id,
                nama=form.nama.data,
                nim=form.nim.data,
                angkatan=form.angkatan.data,
                kontak=form.kontak.data,
                prodi=form.prodi.data
            )
            db.session.add(profile)

            # Create Mahasiswa
            mahasiswa = Mahasiswa(
                user_id=user.id,
                status_aktif=form.status_aktif.data
            )
            db.session.add(mahasiswa)
            db.session.flush()  # Get mahasiswa.id

            # Create NilaiAkademik record with the provided data
            # Recompute IPK server-side from IPS values if IPS are provided (prefer server computation)
            ips_values = [v for v in [form.IPS1.data, form.IPS2.data, form.IPS3.data, form.IPS4.data, form.IPS5.data, form.IPS6.data, form.IPS7.data, form.IPS8.data] if v is not None and v > 0]
            computed_ipk = (sum(ips_values) / len(ips_values)) if ips_values else (form.IPK.data or 0.0)

            # Compute sks_per_semester if not explicitly provided
            if getattr(form, 'SKS_per_semester', None) and form.SKS_per_semester.data:
                sks_per_sem = form.SKS_per_semester.data
            else:
                sem = form.SemesterAktif.data or 1
                total = form.TotalSKS.data or 0
                sks_per_sem = (total / sem) if sem and sem > 0 else 0

            nilai_akademik = NilaiAkademik(
                mahasiswa_id=mahasiswa.id,
                semester_aktif=form.SemesterAktif.data or 1,
                ipk=computed_ipk,
                total_sks=form.TotalSKS.data or 0,
                sks_per_semester=sks_per_sem,
                ips1=form.IPS1.data,
                ips2=form.IPS2.data,
                ips3=form.IPS3.data,
                ips4=form.IPS4.data,
                ips5=form.IPS5.data,
                ips6=form.IPS6.data,
                ips7=form.IPS7.data,
                ips8=form.IPS8.data,
                jumlah_ulang=form.JumlahUlang.data or 0
            )
            db.session.add(nilai_akademik)

            db.session.commit()

            # Run prediction if requested
            if form.run_predict.data:
                try:
                    prediction_service.update_prediction(mahasiswa.id)
                except Exception as e:
                    current_app.logger.warning(f"Failed to run prediction for new mahasiswa {mahasiswa.id}: {str(e)}")

            flash('Mahasiswa berhasil ditambahkan', 'success')
            return redirect(url_for('dosen.mahasiswa_list'))

        except Exception as e:
            db.session.rollback()
            flash(f'Gagal menambahkan mahasiswa: {str(e)}', 'danger')

    return render_template('dosen/mahasiswa_form.html', title='Tambah Mahasiswa', form=form)

@bp.route('/mahasiswa/<int:id>')
@dosen_required
def mahasiswa_detail(id):
    mahasiswa = Mahasiswa.query.get_or_404(id)
    profile = Profile.query.filter_by(user_id=mahasiswa.user_id).first()
    latest_nilai = NilaiAkademik.query.filter_by(mahasiswa_id=id)\
                                     .order_by(NilaiAkademik.created_at.desc()).first()
    predictions = Prediksi.query.filter_by(mahasiswa_id=id)\
                                .order_by(Prediksi.created_at.desc()).limit(5).all()
    form = MahasiswaForm(obj=mahasiswa)
    return render_template('dosen/mahasiswa_detail.html', title='Detail Mahasiswa',
                          mahasiswa=mahasiswa, profile=profile,
                          latest_nilai=latest_nilai, predictions=predictions, form=form)

@bp.route('/mahasiswa/<int:id>/edit', methods=['GET', 'POST'])
@dosen_required
def edit_mahasiswa(id):
    mahasiswa = Mahasiswa.query.get_or_404(id)
    profile = Profile.query.filter_by(user_id=mahasiswa.user_id).first_or_404()

    # Get existing nilai akademik or create form with empty data
    existing_nilai = NilaiAkademik.query.filter_by(mahasiswa_id=id).order_by(NilaiAkademik.created_at.desc()).first()

    # Pre-populate form with existing data
    form_data = {
        'nama': profile.nama,
        'nim': profile.nim,
        'angkatan': profile.angkatan,
        'kontak': profile.kontak,
        'prodi': profile.prodi,
        'status_aktif': mahasiswa.status_aktif,
        'IPK': existing_nilai.ipk if existing_nilai else None,
        'TotalSKS': existing_nilai.total_sks if existing_nilai else None,
        'IPS1': existing_nilai.ips1 if existing_nilai else None,
        'IPS2': existing_nilai.ips2 if existing_nilai else None,
        'IPS3': existing_nilai.ips3 if existing_nilai else None,
        'IPS4': existing_nilai.ips4 if existing_nilai else None,
        'IPS5': existing_nilai.ips5 if existing_nilai else None,
        'IPS6': existing_nilai.ips6 if existing_nilai else None,
        'IPS7': existing_nilai.ips7 if existing_nilai else None,
        'IPS8': existing_nilai.ips8 if existing_nilai else None,
        'JumlahUlang': existing_nilai.jumlah_ulang if existing_nilai else None,
        'SemesterAktif': existing_nilai.semester_aktif if existing_nilai else None,
    }

    form = MahasiswaForm(data=form_data)
    # Set profile_id agar validasi NIM tidak error saat update
    form.profile_id = profile.id

    if form.validate_on_submit():
        try:
            # Update Profile data
            profile.nama = form.nama.data
            profile.nim = form.nim.data
            profile.angkatan = form.angkatan.data
            profile.kontak = form.kontak.data
            profile.prodi = form.prodi.data

            # Update Mahasiswa data
            mahasiswa.status_aktif = form.status_aktif.data

            # Update or create NilaiAkademik record
            if existing_nilai:
                # Update existing record
                existing_nilai.semester_aktif = form.SemesterAktif.data or existing_nilai.semester_aktif
                existing_nilai.ipk = form.IPK.data or existing_nilai.ipk
                existing_nilai.total_sks = form.TotalSKS.data or existing_nilai.total_sks
                existing_nilai.ips1 = form.IPS1.data
                existing_nilai.ips2 = form.IPS2.data
                existing_nilai.ips3 = form.IPS3.data
                existing_nilai.ips4 = form.IPS4.data
                existing_nilai.ips5 = form.IPS5.data
                existing_nilai.ips6 = form.IPS6.data
                existing_nilai.ips7 = form.IPS7.data
                existing_nilai.ips8 = form.IPS8.data
                existing_nilai.jumlah_ulang = form.JumlahUlang.data or existing_nilai.jumlah_ulang
            else:
                # Create new NilaiAkademik record if none exists
                if any([form.IPK.data, form.TotalSKS.data, form.SemesterAktif.data]):
                    new_nilai = NilaiAkademik(
                        mahasiswa_id=mahasiswa.id,
                        semester_aktif=form.SemesterAktif.data or 1,
                        ipk=form.IPK.data or 0.0,
                        total_sks=form.TotalSKS.data or 0,
                        sks_per_semester=form.SKS_per_semester.data or 0,
                        ips1=form.IPS1.data,
                        ips2=form.IPS2.data,
                        ips3=form.IPS3.data,
                        ips4=form.IPS4.data,
                        ips5=form.IPS5.data,
                        ips6=form.IPS6.data,
                        ips7=form.IPS7.data,
                        ips8=form.IPS8.data,
                        jumlah_ulang=form.JumlahUlang.data or 0
                    )
                    db.session.add(new_nilai)

            db.session.commit()

            # Run prediction if requested and we have sufficient data
            if form.run_predict.data and existing_nilai:
                try:
                    prediction_service.update_prediction(mahasiswa.id)
                except Exception as e:
                    current_app.logger.warning(f"Failed to run prediction for updated mahasiswa {mahasiswa.id}: {str(e)}")

            flash('Data mahasiswa berhasil diperbarui', 'success')
            return redirect(url_for('dosen.mahasiswa_list'))

        except Exception as e:
            db.session.rollback()
            current_app.logger.error(f"Error updating mahasiswa {id}: {str(e)}")
            flash(f'Gagal memperbarui data mahasiswa: {str(e)}', 'danger')

    return render_template('dosen/mahasiswa_form.html', title='Edit Mahasiswa', form=form, mahasiswa=mahasiswa)

@bp.route('/mahasiswa/<int:id>/delete', methods=['POST'])
@dosen_required
def delete_mahasiswa(id):
    mahasiswa = Mahasiswa.query.get_or_404(id)
    profile = Profile.query.filter_by(user_id=mahasiswa.user_id).first()

    # Store info for audit log and flash message
    mahasiswa_name = profile.nama if profile else f"ID {id}"
    mahasiswa_nim = profile.nim if profile else "N/A"

    try:
        # Log the deletion attempt
        audit_log = AuditLog(
            user_id=current_user.id,
            aksi='DELETE',
            entitas='Mahasiswa',
            entitas_id=id,
            meta_json={
                'mahasiswa_name': mahasiswa_name,
                'mahasiswa_nim': mahasiswa_nim,
                'deleted_by': current_user.email
            },
            ip=request.remote_addr,
            ua=request.headers.get('User-Agent')
        )
        db.session.add(audit_log)

        # Manually delete related records to avoid foreign key constraint issues
        # Delete nilai_akademik records first
        NilaiAkademik.query.filter_by(mahasiswa_id=id).delete()

        # Delete related predictions, intervensi, and kuisioner_jawaban
        # (These should be handled by cascade, but doing manually for safety)
        Prediksi.query.filter_by(mahasiswa_id=id).delete()
        Intervensi.query.filter_by(mahasiswa_id=id).delete()
        KuisionerJawaban.query.filter_by(mahasiswa_id=id).delete()

        # Delete the mahasiswa record
        db.session.delete(mahasiswa)
        db.session.commit()

        flash(f'Mahasiswa {mahasiswa_name} ({mahasiswa_nim}) berhasil dihapus', 'success')
        current_app.logger.info(f"Mahasiswa {id} ({mahasiswa_name}) deleted by user {current_user.id}")

    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Error deleting mahasiswa {id}: {str(e)}")
        flash(f'Gagal menghapus mahasiswa: {str(e)}', 'danger')

    return redirect(url_for('dosen.mahasiswa_list'))

@bp.route('/mahasiswa/upload_excel', methods=['POST'])
@dosen_required
def upload_mahasiswa_excel():
    # Accept both Excel (.xlsx/.xls) and CSV (.csv)
    file = request.files.get('file')
    if not file or not file.filename:
        flash('File tidak ditemukan', 'danger')
        return redirect(url_for('dosen.mahasiswa_list'))

    filename = secure_filename(file.filename)
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ['.xlsx', '.xls', '.csv']:
        flash('File tidak valid. Hanya .xlsx, .xls, atau .csv', 'danger')
        return redirect(url_for('dosen.mahasiswa_list'))

    # Save file to UPLOAD_FOLDER
    path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
    os.makedirs(current_app.config['UPLOAD_FOLDER'], exist_ok=True)
    file.save(path)

    try:
        if ext == '.csv':
            df = pd.read_csv(path)
        else:
            df = pd.read_excel(path)

        # Normalize columns (case-insensitive)
        df.columns = [str(c).strip() for c in df.columns]


        for _, row in df.iterrows():
            try:
                nim = str(row.get('NIM') or row.get('nim') or '').strip()
                nama = str(row.get('Nama') or row.get('nama') or '').strip()

                # Skip baris jika NIM/nama kosong/null
                if not nim or nim.lower() == 'none' or not nama or nama.lower() == 'none':
                    continue

                # Upsert Profile and Mahasiswa
                profile = Profile.query.filter_by(nim=nim).first()
                if not profile:
                    # Cegah insert user/email jika NIM kosong
                    if not nim:
                        continue
                    user = User(email=f"{nim}@student.univ.local", role='MAHASISWA')
                    user.set_password('changeme123')
                    db.session.add(user)
                    db.session.flush()

                    profile = Profile(user_id=user.id, nama=nama, nim=nim)
                    db.session.add(profile)
                    mahasiswa = Mahasiswa(user_id=user.id, status_aktif=True)
                    db.session.add(mahasiswa)
                    db.session.flush()
                else:
                    mahasiswa = Mahasiswa.query.filter_by(user_id=profile.user_id).first()
                    if not mahasiswa:
                        mahasiswa = Mahasiswa(user_id=profile.user_id, status_aktif=True)
                        db.session.add(mahasiswa)
                        db.session.flush()

                # Upsert NilaiAkademik (create if none)
                nilai = NilaiAkademik.query.filter_by(mahasiswa_id=mahasiswa.id).first()
                if not nilai:
                    def _to_float(v, default=None):
                        try:
                            return float(v) if pd.notna(v) else default
                        except Exception:
                            return default
                    def _to_int(v, default=None):
                        try:
                            return int(float(v)) if pd.notna(v) else default
                        except Exception:
                            return default

                    # compute sks_per_semester if provided else fallback to TotalSKS/SemesterAktif
                    sem = _to_int(row.get('SemesterAktif'), 1)
                    total_sks = _to_int(row.get('TotalSKS'), 0)
                    sks_per_sem = None
                    if 'SKS_per_semester' in df.columns and pd.notna(row.get('SKS_per_semester')):
                        sks_per_sem = _to_float(row.get('SKS_per_semester'))
                    else:
                        sks_per_sem = (total_sks / sem) if sem and sem > 0 else None

                    nilai = NilaiAkademik(
                        mahasiswa_id=mahasiswa.id,
                        semester_aktif=_to_int(row.get('SemesterAktif'), 1),
                        total_sks=_to_int(row.get('TotalSKS'), 0),
                        ipk=_to_float(row.get('IPK'), 0.0),
                        jumlah_ulang=_to_int(row.get('JumlahUlang'), 0),
                        ips1=_to_float(row.get('IPS1')),
                        ips2=_to_float(row.get('IPS2')),
                        ips3=_to_float(row.get('IPS3')),
                        ips4=_to_float(row.get('IPS4')),
                        ips5=_to_float(row.get('IPS5')),
                        ips6=_to_float(row.get('IPS6')),
                        ips7=_to_float(row.get('IPS7')),
                        ips8=_to_float(row.get('IPS8')),
                        sks_per_semester=sks_per_sem
                    )
                    db.session.add(nilai)
            except Exception as row_err:
                current_app.logger.warning(f"Row skipped due to error: {row_err}")
                continue

        db.session.commit()
        flash('Data mahasiswa berhasil diupload.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Gagal memproses file: {e}', 'danger')

    return redirect(url_for('dosen.mahasiswa_list'))

# Alias for requested route name
@bp.route('/upload_mahasiswa', methods=['POST'])
@dosen_required
def upload_mahasiswa():
    return upload_mahasiswa_excel()

@bp.route('/download_template/<format>')
@dosen_required
def download_template(format):
    if format not in ['xlsx', 'csv']:
        flash('Format tidak didukung', 'danger')
        return redirect(url_for('dosen.nilai_upload'))

    # Create template data with required columns
    template_data = {
        'nim': ['202110001', '202110002', '202110003'],
        'nama': ['Budi Santoso', 'Ani Wijaya', 'Candra Kusuma'],
        'IPK': [3.75, 3.20, 2.85],
        'TotalSKS': [120, 96, 84],
        'SemesterAktif': [6, 5, 4],
        'IPS1': [3.8, 3.0, 2.5],
        'IPS2': [3.7, 3.2, 2.8],
        'IPS3': [3.9, 3.1, 3.0],
        'IPS4': [3.6, 3.3, 2.9],
        'IPS5': [3.8, 3.2, None],
        'IPS6': [3.7, None, None],
        'IPS7': [None, None, None],
        'IPS8': [None, None, None],
        'status_aktif': ['aktif', 'aktif', 'tidak_aktif']
    }

    df = pd.DataFrame(template_data)

    output = io.BytesIO()
    if format == 'xlsx':
        df.to_excel(output, index=False, engine='openpyxl')
        mimetype = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        extension = 'xlsx'
    else:
        df.to_csv(output, index=False, encoding='utf-8-sig')
        mimetype = 'text/csv'
        extension = 'csv'

    output.seek(0)
    filename = f'template_upload_nilai.{extension}'

    return send_file(
        output,
        mimetype=mimetype,
        as_attachment=True,
        download_name=filename
    )

@bp.route('/export_mahasiswa')
@dosen_required
def export_mahasiswa():
    # Get selected mahasiswa IDs from query parameter (for bulk export of selected)
    selected_ids = request.args.get('ids')
    # Get filtered parameters from query string (for export of filtered results)
    search = request.args.get('search', '').strip()
    status_filter = request.args.get('status', '')
    sort = request.args.get('sort', 'nama')
    order = request.args.get('order', 'asc')

    # Build query with same filters as mahasiswa_list
    query = Mahasiswa.query.join(Profile, Mahasiswa.user_id == Profile.user_id)

    # Apply search filter
    if search:
        query = query.filter(
            db.or_(
                Profile.nama.ilike(f'%{search}%'),
                Profile.nim.ilike(f'%{search}%')
            )
        )

    # Apply status filter
    if status_filter == 'aktif':
        query = query.filter(Mahasiswa.status_aktif == True)
    elif status_filter == 'tidak_aktif':
        query = query.filter(Mahasiswa.status_aktif == False)

    # Apply sorting
    if sort == 'nama':
        query = query.order_by(Profile.nama.asc() if order == 'asc' else Profile.nama.desc())
    elif sort == 'nim':
        query = query.order_by(Profile.nim.asc() if order == 'asc' else Profile.nim.desc())
    else:
        query = query.order_by(Profile.nama.asc())

    # Filter by selected IDs if provided (bulk export of selected)
    if selected_ids:
        try:
            mahasiswa_ids = [int(id.strip()) for id in selected_ids.split(',') if id.strip()]
            query = query.filter(Mahasiswa.id.in_(mahasiswa_ids))
        except ValueError:
            flash('ID mahasiswa tidak valid', 'danger')
            return redirect(url_for('dosen.mahasiswa_list'))

    # Get mahasiswa data
    mahasiswa_list = query.all()

    # Get latest nilai akademik for each mahasiswa
    mahasiswa_data = []
    for mahasiswa in mahasiswa_list:
        profile = Profile.query.filter_by(user_id=mahasiswa.user_id).first()
        latest_nilai = NilaiAkademik.query.filter_by(mahasiswa_id=mahasiswa.id)\
                                         .order_by(NilaiAkademik.created_at.desc()).first()
        mahasiswa_data.append((mahasiswa, profile, latest_nilai))

    # Prepare data for export
    export_data = []
    for mahasiswa, profile, nilai in mahasiswa_data:
        row = {
            'NIM': profile.nim if profile else '',
            'Nama': profile.nama if profile else '',
            'Prodi': profile.prodi if profile else '',
            'Angkatan': profile.angkatan if profile else '',
            'Kontak': profile.kontak if profile else '',
            'Status Aktif': 'Ya' if mahasiswa.status_aktif else 'Tidak',
            'Semester Aktif': nilai.semester_aktif if nilai else '',
            'IPK': nilai.ipk if nilai else '',
            'Total SKS': nilai.total_sks if nilai else '',
            'Jumlah Ulang': nilai.jumlah_ulang if nilai else '',
            'IPS1': nilai.ips1 if nilai else '',
            'IPS2': nilai.ips2 if nilai else '',
            'IPS3': nilai.ips3 if nilai else '',
            'IPS4': nilai.ips4 if nilai else '',
            'IPS5': nilai.ips5 if nilai else '',
            'IPS6': nilai.ips6 if nilai else '',
            'IPS7': nilai.ips7 if nilai else '',
            'IPS8': nilai.ips8 if nilai else '',
        }
        export_data.append(row)

    # Create DataFrame and export to CSV
    df = pd.DataFrame(export_data)
    output = io.BytesIO()
    df.to_csv(output, index=False, encoding='utf-8-sig')
    output.seek(0)

    # Generate filename with timestamp
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f'mahasiswa_export_{timestamp}.csv'

    return send_file(
        output,
        mimetype='text/csv',
        as_attachment=True,
        download_name=filename
    )

@bp.route('/intervensi/form', methods=['GET', 'POST'])
@bp.route('/intervensi/form/<int:id>', methods=['GET', 'POST'])
@dosen_required
def intervensi_form(id=None):
    if id:
        intervensi = Intervensi.query.get_or_404(id)
        form = IntervensiForm(obj=intervensi)
    else:
        intervensi = None
        form = IntervensiForm()

    # Support preselect mahasiswa via query parameter when creating new intervensi
    if not id:
        try:
            m_id = request.args.get('mahasiswa_id') or request.args.get('mahasiswa_ids')
            if m_id:
                # if comma-separated list, take first id
                if isinstance(m_id, str) and ',' in m_id:
                    m_id = m_id.split(',')[0]
                m_id_int = int(m_id)
                # ensure the mahasiswa choice exists in the select choices; if not, append it
                existing_ids = [c[0] for c in (form.mahasiswa_id.choices or [])]
                if m_id_int not in existing_ids:
                    m = Mahasiswa.query.get(m_id_int)
                    if m:
                        p = Profile.query.filter_by(user_id=m.user_id).first()
                        label = f"{p.nama} ({p.nim})" if p else f"Mahasiswa {m.id}"
                        form.mahasiswa_id.choices = (form.mahasiswa_id.choices or []) + [(m.id, label)]
                form.mahasiswa_id.data = m_id_int
        except Exception:
            # ignore invalid query param
            pass

    if form.validate_on_submit():
        try:
            if intervensi:
                # Update existing intervensi
                form.populate_obj(intervensi)
            else:
                # Create new intervensi
                intervensi = Intervensi()
                form.populate_obj(intervensi)
                db.session.add(intervensi)

            db.session.commit()

            flash('Data intervensi berhasil disimpan.', 'success')

            # Redirect to intervensi list after confirmation modal (handled in frontend)
            return redirect(url_for('dosen.intervensi_list'))

        except Exception as e:
            db.session.rollback()
            current_app.logger.error(f"Error saving intervensi: {str(e)}")
            flash('Terjadi kesalahan saat menyimpan data intervensi.', 'danger')

    return render_template('dosen/intervensi_form.html', title='Form Intervensi', form=form, intervensi=intervensi)

@bp.route('/intervensi/<int:id>')
@dosen_required
def intervensi_detail(id):
    intervensi = Intervensi.query.get_or_404(id)
    return render_template('dosen/intervensi_detail.html', title='Detail Intervensi', intervensi=intervensi)

@bp.route('/intervensi/<int:id>/edit', methods=['GET', 'POST'])
@dosen_required
def edit_intervensi(id):
    intervensi = Intervensi.query.get_or_404(id)
    form = IntervensiForm(obj=intervensi)
    if form.validate_on_submit():
        form.populate_obj(intervensi)
        db.session.commit()
        flash('Data intervensi berhasil diperbarui.', 'success')
        return redirect(url_for('dosen.intervensi_list'))
    return render_template('dosen/intervensi_form.html', title='Edit Intervensi', form=form, intervensi=intervensi)

@bp.route('/intervensi/<int:id>/delete', methods=['POST'])
@dosen_required
def delete_intervensi(id):
    intervensi = Intervensi.query.get_or_404(id)
    try:
        db.session.delete(intervensi)
        db.session.commit()
        flash('Intervensi berhasil dihapus', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Gagal menghapus intervensi: {str(e)}', 'danger')
    return redirect(url_for('dosen.intervensi_list'))

@bp.route('/kuisioner/form', methods=['GET', 'POST'])
@bp.route('/kuisioner/form/<int:id>', methods=['GET', 'POST'])
@dosen_required
def kuisioner_form(id=None):
    from app.models import KuisionerItem
    import json
    if id:
        kuisioner = Kuisioner.query.get_or_404(id)
        form = KuisionerForm(obj=kuisioner)
        items = kuisioner.items.order_by(KuisionerItem.urutan).all()
        pertanyaan_data = [
            {
                'tipe': item.tipe,
                'pertanyaan': item.pertanyaan,
                'opsi': (json.loads(item.opsi_json) if item.opsi_json else []) if item.tipe == 'MULTIPLE_CHOICE' else ''
            } for item in items
        ]
    else:
        kuisioner = None
        form = KuisionerForm()
        pertanyaan_data = []
    if form.validate_on_submit():
        try:
            # Use explicit commit/rollback instead of nested transaction context managers
            if id:
                kuisioner.judul = form.judul.data
                kuisioner.deskripsi = form.deskripsi.data
                kuisioner.status_publikasi = form.status_publikasi.data
                # Bersihkan item lama untuk re-create sesuai input
                db.session.query(KuisionerItem).filter_by(kuisioner_id=kuisioner.id).delete()
            else:
                kuisioner = Kuisioner(
                    judul=form.judul.data,
                    deskripsi=form.deskripsi.data,
                    status_publikasi=form.status_publikasi.data
                )
                db.session.add(kuisioner)
                # ensure kuisioner.id is available for items
                db.session.flush()

            # Tambah pertanyaan baru dari input hidden
            pertanyaan_json = request.form.get('pertanyaan_data', '[]')
            pertanyaan_list = json.loads(pertanyaan_json)
            for idx, q in enumerate(pertanyaan_list, 1):
                tipe = q.get('tipe')
                pertanyaan = q.get('pertanyaan')
                opsi = q.get('opsi') if tipe == 'MULTIPLE_CHOICE' else ''
                # For modern format, store opsi as JSON array directly if list, else parse comma separated string
                if tipe == 'MULTIPLE_CHOICE' and opsi:
                    if isinstance(opsi, list):
                        opsi_json = json.dumps([o.strip() for o in opsi])
                    else:
                        opsi_json = json.dumps([o.strip() for o in opsi.split(',')])
                else:
                    opsi_json = None
                item = KuisionerItem(
                    kuisioner_id=kuisioner.id,
                    tipe=tipe,
                    pertanyaan=pertanyaan,
                    opsi_json=opsi_json,
                    urutan=idx
                )
                db.session.add(item)

            # Commit all changes
            db.session.commit()
            flash('Kuisioner berhasil disimpan', 'success')
            return redirect(url_for('dosen.kuisioner_list'))
        except Exception as e:
            db.session.rollback()
            current_app.logger.error(f"Error saving kuisioner: {e}")
            flash(f'Gagal menyimpan kuisioner: {e}', 'danger')
    return render_template('dosen/kuisioner_form.html', title='Form Kuisioner', form=form, kuisioner=kuisioner if id else None, initialPertanyaanList=json.dumps(pertanyaan_data))

from app.forms import KuisionerItemForm

@bp.route('/kuisioner/<int:id>', methods=['GET', 'POST'])
@dosen_required
def kuisioner_detail(id):
    """Detail kuisioner untuk dosen: tampilkan pertanyaan dan jawaban mahasiswa."""
    from app.models import KuisionerItem
    from app.forms import KuisionerItemForm
    from sqlalchemy.orm import joinedload
    kuisioner = Kuisioner.query.get_or_404(id)

    items_src = KuisionerItem.query.filter_by(kuisioner_id=id).order_by(KuisionerItem.urutan.asc()).all()
    items = []
    for it in items_src:
        tipe_map = {'MULTIPLE_CHOICE': 'pilihan_ganda', 'LIKERT': 'skala', 'TEXT': 'teks'}
        pilihan = []
        try:
            if it.opsi_json:
                pilihan = json.loads(it.opsi_json)
        except Exception:
            pilihan = []
        items.append(SimpleNamespace(id=it.id, teks=it.pertanyaan, tipe=tipe_map.get(it.tipe, it.tipe), pilihan=pilihan, urutan=it.urutan))

    # Eager load mahasiswa -> user -> profile to avoid N+1
    responses = KuisionerJawaban.query.options(
        joinedload(KuisionerJawaban.mahasiswa).joinedload(Mahasiswa.user).joinedload(User.profile)
    ).filter_by(kuisioner_id=id).order_by(KuisionerJawaban.submitted_at.desc()).all()
    setattr(kuisioner, 'responses', responses)

    total_mahasiswa = Mahasiswa.query.count()

    # Calculate average completion time (per item records -> group by mahasiswa submission)
    completion_times = []
    # Group by mahasiswa_id minimal created_at and max submitted_at
    from collections import defaultdict
    grp = defaultdict(lambda: {'min': None, 'max': None})
    for r in responses:
        g = grp[r.mahasiswa_id]
        if r.created_at and (g['min'] is None or r.created_at < g['min']):
            g['min'] = r.created_at
        if r.submitted_at and (g['max'] is None or r.submitted_at > g['max']):
            g['max'] = r.submitted_at
    for g in grp.values():
        if g['min'] and g['max'] and g['max'] >= g['min']:
            completion_times.append((g['max'] - g['min']).total_seconds() / 60.0)
    average_completion_time = sum(completion_times) / len(completion_times) if completion_times else 0

    # Question analytics: count options for MULTIPLE_CHOICE, average for LIKERT
    question_analytics = {}
    for it in items_src:
        if it.tipe == 'MULTIPLE_CHOICE':
            counts = {}
            opts = []
            try:
                if it.opsi_json:
                    opts = json.loads(it.opsi_json)
            except Exception:
                opts = []
            for opt in opts:
                counts[opt] = 0
            for r in responses:
                if r.item_id == it.id and r.jawaban:
                    # multiple answers separated by comma
                    vals = [v.strip() for v in str(r.jawaban).split(',') if v.strip()]
                    for v in vals:
                        counts[v] = counts.get(v, 0) + 1
            question_analytics[it.id] = counts
        elif it.tipe == 'LIKERT':
            vals = []
            for r in responses:
                if r.item_id == it.id and r.jawaban:
                    try:
                        vals.append(float(r.jawaban))
                    except Exception:
                        continue
            avg = sum(vals) / len(vals) if vals else 0
            question_analytics[it.id] = {'average': avg}
        else:
            question_analytics[it.id] = {}

    form = KuisionerItemForm()

    return render_template(
        'dosen/kuisioner_detail.html',
        title='Detail Kuisioner',
        kuisioner=kuisioner,
        items=items,
        responses=responses,
        total_mahasiswa=total_mahasiswa,
        average_completion_time=average_completion_time,
        question_analytics=question_analytics,
        form=form
    )

@bp.route('/kuisioner/<int:id>/delete', methods=['POST'])
@dosen_required
def delete_questionnaire(id):
    kuisioner = Kuisioner.query.get_or_404(id)
    try:
        db.session.delete(kuisioner)
        db.session.commit()
        flash('Kuisioner dan seluruh data terkait berhasil dihapus.', 'success')
    except Exception as e:
        db.session.rollback()
        flash(f'Gagal menghapus kuisioner: {str(e)}', 'danger')
    return redirect(url_for('dosen.kuisioner_list'))

@bp.route('/kuisioner/<int:id>/responses/<int:response_id>')
@dosen_required
def response_detail(id, response_id):
    kuisioner = Kuisioner.query.get_or_404(id)
    response = KuisionerJawaban.query.get_or_404(response_id)
    # Ambil profile mahasiswa
    mahasiswa = Mahasiswa.query.get(response.mahasiswa_id)
    profile = mahasiswa.profile if mahasiswa else None
    # Ambil semua jawaban untuk response ini (berdasarkan mahasiswa_id dan kuisioner_id)
    from app.models import KuisionerItem
    items = KuisionerItem.query.filter_by(kuisioner_id=id).order_by(KuisionerItem.urutan.asc()).all()
    answers = {}
    for item in items:
        jawaban = KuisionerJawaban.query.filter_by(kuisioner_id=id, mahasiswa_id=response.mahasiswa_id, item_id=item.id).first()
        answers[item] = jawaban.jawaban if jawaban else ''
    return render_template('dosen/response_detail.html', title='Detail Response',
                          kuisioner=kuisioner, response=response, profile=profile, answers=answers)

@bp.route('/kuisioner/<int:id>/export_responses')
@dosen_required
def export_kuisioner_responses(id):
    kuisioner = Kuisioner.query.get_or_404(id)
    from app.models import KuisionerItem

    # Build header: NIM, Nama, then each question text
    items = KuisionerItem.query.filter_by(kuisioner_id=id).order_by(KuisionerItem.urutan.asc()).all()
    headers = ['NIM', 'Nama'] + [it.pertanyaan for it in items]

    # Build rows by mahasiswa_id
    from collections import defaultdict
    answers_map = defaultdict(dict)
    for r in KuisionerJawaban.query.filter_by(kuisioner_id=id).all():
        answers_map[r.mahasiswa_id][r.item_id] = r.jawaban

    rows = []
    for m_id, ans in answers_map.items():
        mhs = Mahasiswa.query.get(m_id)
        profile = mhs.profile if mhs else None
        row = {
            'NIM': profile.nim if profile else '',
            'Nama': profile.nama if profile else ''
        }
        for it in items:
            row[it.pertanyaan] = ans.get(it.id, '')
        rows.append(row)

    df = pd.DataFrame(rows, columns=headers)
    output = io.StringIO()
    df.to_csv(output, index=False, encoding='utf-8-sig')
    output.seek(0)
    return send_file(
        io.BytesIO(output.getvalue().encode('utf-8-sig')),
        as_attachment=True,
        download_name=f"kuisioner_{id}_responses.csv",
        mimetype='text/csv'
    )

@bp.route('/model_upload', methods=['GET', 'POST'])
@dosen_required
def model_upload():
    form = ModelUploadForm()
    if request.method == 'POST':
        # Support both WTForms field and raw input name
        file = getattr(form, 'model_file', None).data if hasattr(form, 'model_file') else None
        if not file:
            file = request.files.get('model_file')
        if file and file.filename.lower().endswith('.joblib'):
            filename = secure_filename(file.filename)
            os.makedirs(current_app.config.get('UPLOAD_FOLDER', 'uploads'), exist_ok=True)
            path = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
            file.save(path)
            try:
                loaded = joblib.load(path)
                # Prefer atomic model swap via service API
                metadata = None
                if isinstance(loaded, dict):
                    metadata = loaded.get('metadata') if 'metadata' in loaded else None
                try:
                    prediction_service.set_model_from_package(loaded, metadata=metadata)
                except Exception:
                    # Fallback: assign under lock to avoid races
                    with prediction_service._model_lock:
                        prediction_service.model_package = loaded
                        prediction_service.metadata = metadata or (loaded.get('metadata') if isinstance(loaded, dict) else {})
                        prediction_service.model_loaded = True

                # Optionally set as active by copying into model directory so future reloads use it
                set_active = request.form.get('set_active') == 'true'
                if set_active:
                    try:
                        model_dir = os.path.join(os.path.dirname(os.path.dirname(current_app.root_path)), 'model')
                        os.makedirs(model_dir, exist_ok=True)
                        active_path = os.path.join(model_dir, 'hybrid_kelulusan_model.joblib')
                        shutil.copy2(path, active_path)
                    except Exception as e:
                        current_app.logger.warning(f"Gagal set active model: {e}")

                flash('Model berhasil diupload dan diload.', 'success')
                return redirect(url_for('dosen.model_info'))
            except Exception as e:
                flash(f'Gagal load model: {e}', 'danger')
                return redirect(url_for('dosen.model_upload'))
        else:
            flash('File harus berekstensi .joblib', 'danger')
            return redirect(url_for('dosen.model_upload'))
    return render_template('dosen/model_upload.html', title='Upload Model', form=form)

@bp.route('/model_batch_predict', methods=['POST'])
@dosen_required
def model_batch_predict():
    data = request.get_json()
    mahasiswa_ids = data.get('mahasiswa_ids', [])
    if not mahasiswa_ids:
        return jsonify({'success': False, 'error': 'No mahasiswa IDs provided'}), 400

    processed_count = 0
    errors = []
    for m_id in mahasiswa_ids:
        try:
            # Validate mahasiswa_id type
            if not isinstance(m_id, int):
                raise ValueError(f"Invalid mahasiswa_id: {m_id}")

            # Update prediction with validation and error handling
            prediction_service.update_prediction(m_id)
            processed_count += 1
        except Exception as e:
            current_app.logger.error(f"Batch prediction failed for mahasiswa {m_id}: {str(e)}")
            errors.append({'mahasiswa_id': m_id, 'error': str(e)})

    if errors:
        # Return partial success with detailed errors
        return jsonify({
            'success': False,
            'processed': processed_count,
            'error': 'Some predictions failed',
            'details': errors
        }), 500

    return jsonify({'success': True, 'processed': processed_count, 'message': 'Batch prediction completed'})

@bp.route('/api/predict', methods=['POST'])
@dosen_required
def api_predict():
    data = request.get_json()
    # Accept both mahasiswa_id (for DB) and raw features (for form/AJAX)
    mahasiswa_id = data.get('mahasiswa_id')
    try:
        if mahasiswa_id:
            # Predict using mahasiswa_id (from DB)
            pred = prediction_service.update_prediction(mahasiswa_id)
            # Compose response using hybrid pipeline output
            return jsonify({
                'success': True,
                'probabilitas': pred.probabilitas,
                'label': pred.label,
                'threshold': getattr(pred, 'threshold', 0.5),
                'feature_importance': getattr(pred, 'feature_importance', {}),
                'model_used': getattr(pred, 'model_used', None)
            })
        else:
            # Predict using raw features (AJAX form)
            result = prediction_service.predict(data)
            return jsonify({
                'success': True,
                'probabilitas': result['Probabilitas_Kelulusan'],
                'label': bool(result['Prediksi_Kelulusan']),
                'threshold': result['Threshold'],
                'feature_importance': result.get('Feature_Importance', {}),
                'model_used': result.get('model_used', None)
            })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

@bp.route('/model_predict_csv', methods=['POST'])
@dosen_required
def model_predict_csv():
    # Handle CSV prediction logic here
    return jsonify({'success': True, 'message': 'CSV prediction completed'})

@bp.route('/model_set_active', methods=['POST'])
@dosen_required
def model_set_active():
    # Handle set active model logic here
    return redirect(url_for('dosen.model_info'))

@bp.route('/export_predictions')
@dosen_required
def export_predictions():
    filter_mode = request.args.get('filter', 'all')

    if filter_mode == 'latest':
        # Get latest prediction per mahasiswa
        latest_predictions_subquery = db.session.query(
            Prediksi.mahasiswa_id,
            db.func.max(Prediksi.created_at).label('max_created')
        ).group_by(Prediksi.mahasiswa_id).subquery()

        predictions = db.session.query(Prediksi, Mahasiswa, Profile)\
            .join(Mahasiswa, Prediksi.mahasiswa_id == Mahasiswa.id)\
            .join(Profile, Mahasiswa.user_id == Profile.user_id)\
            .join(latest_predictions_subquery,
                  (Prediksi.mahasiswa_id == latest_predictions_subquery.c.mahasiswa_id) &
                  (Prediksi.created_at == latest_predictions_subquery.c.max_created)).all()
    else:
        # Get all predictions
        predictions = db.session.query(Prediksi, Mahasiswa, Profile)\
            .join(Mahasiswa, Prediksi.mahasiswa_id == Mahasiswa.id)\
            .join(Profile, Mahasiswa.user_id == Profile.user_id)\
            .order_by(Prediksi.created_at.desc()).all()

    data = []
    for row in predictions:
        if filter_mode == 'latest':
            pred, mhs, profile = row
        else:
            pred, mhs, profile = row

        data.append({
            'NIM': profile.nim if profile else '',
            'Nama': profile.nama if profile else '',
            'Probabilitas': float(pred.probabilitas),
            'Prediksi': 'Tepat Waktu' if pred.label else 'Tidak Tepat Waktu',
            'Tanggal': pred.created_at.strftime('%Y-%m-%d %H:%M:%S')
        })

    import pandas as pd
    from io import BytesIO
    df = pd.DataFrame(data)
    output = BytesIO()
    df.to_excel(output, index=False, engine='openpyxl')
    output.seek(0)
    filename = f"predictions_{filter_mode}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
    return send_file(output, download_name=filename, as_attachment=True)

@bp.route('/predict_nilai_akademik', methods=['POST'])
@dosen_required
def predict_nilai_akademik():
    # Handle prediction logic here
    return jsonify({'success': True, 'probabilitas': 0.75, 'label': True})

@bp.route('/bulk_predict', methods=['POST'])
@dosen_required
def bulk_predict():
    # Handle bulk predict logic here
    return jsonify({'success': True, 'message': 'Bulk prediction completed'})

@bp.route('/predict_all_students', methods=['POST'])
@dosen_required
def predict_all_students():
    # Only predict for mahasiswa who have valid nilai akademik data
    mahasiswa_list = db.session.query(Mahasiswa)\
        .join(NilaiAkademik, Mahasiswa.id == NilaiAkademik.mahasiswa_id)\
        .filter(NilaiAkademik.ipk.isnot(None))\
        .all()

    processed_count = 0
    errors = []
    for mahasiswa in mahasiswa_list:
        try:
            # Validate mahasiswa data before prediction
            if not mahasiswa.id:
                raise ValueError(f"Invalid mahasiswa ID: {mahasiswa.id}")

            # Update prediction with validation and error handling
            prediction_service.update_prediction(mahasiswa.id)
            processed_count += 1
        except Exception as e:
            current_app.logger.error(f"Predict all students failed for mahasiswa {mahasiswa.id}: {str(e)}")
            errors.append({'mahasiswa_id': mahasiswa.id, 'error': str(e)})

    if errors:
        # Return partial success with detailed errors
        return jsonify({
            'success': False,
            'processed': processed_count,
            'error': 'Some predictions failed',
            'details': errors
        }), 500

    return jsonify({'success': True, 'processed': processed_count, 'message': f'Prediksi berhasil untuk {processed_count} mahasiswa'})

# Aliases for requested route names
# Aliases sesuai skenario kebutuhan endpoint
@bp.route('/kuisioner/buat', methods=['GET', 'POST'])
@dosen_required
def kuisioner_buat():
    return kuisioner_form()

@bp.route('/kuisioner/detail/<int:id>')
@dosen_required
def kuisioner_detail_alias(id):
    return kuisioner_detail(id)