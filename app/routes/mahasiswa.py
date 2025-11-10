from flask import Blueprint, render_template, request, redirect, url_for, flash, current_app
from flask_login import login_required, current_user
from app.auth import mahasiswa_required
from app import db
from app.models import User, Profile, Mahasiswa, NilaiAkademik, Prediksi, Kuisioner, Intervensi, KuisionerJawaban
from app.forms import ProfileForm, PredictionForm
import os
import json
from datetime import datetime

bp = Blueprint('mahasiswa', __name__)

@bp.route('/dashboard')
@mahasiswa_required
def dashboard():
    from app.models import NilaiAkademik

    # Get student profile
    profile = Profile.query.filter_by(user_id=current_user.id).first()
    mahasiswa = Mahasiswa.query.filter_by(user_id=current_user.id).first()

    if mahasiswa is None:
        flash("Anda belum memiliki data mahasiswa yang terkait.", "warning")
        return redirect(url_for('auth.logout'))

    # Get latest NilaiAkademik data
    latest_nilai = NilaiAkademik.query.filter_by(mahasiswa_id=mahasiswa.id)\
                                    .order_by(NilaiAkademik.created_at.desc()).first()

    # Get latest prediction
    prediction = Prediksi.query.filter_by(mahasiswa_id=mahasiswa.id)\
                              .order_by(Prediksi.created_at.desc()).first()

    # Calculate feature importance if prediction exists
    if prediction and prediction.input_features:
        try:
            from app.services.prediction import prediction_service
            result = prediction_service.predict(prediction.input_features)
            prediction.feature_importance = result.get('Feature_Importance', {})
        except Exception as e:
            current_app.logger.warning(f"Could not calculate feature importance: {e}")
            prediction.feature_importance = {}
    elif prediction:
        prediction.feature_importance = {}

    # Get all predictions for history table (limit to recent 10)
    predictions = Prediksi.query.filter_by(mahasiswa_id=mahasiswa.id)\
                               .order_by(Prediksi.created_at.desc()).all()

    # Note: grades variable was used for IPS trend calculation, but since it's not used in template, removed
    # grades = NilaiAkademik.query.filter_by(mahasiswa_id=mahasiswa.id).order_by(NilaiAkademik.created_at.desc()).all()
    # ips_trend = [grade.ips_semester for grade in grades]  # Not applicable for NilaiAkademik
    grades = None
    ips_trend = None

    # Get interventions
    interventions = Intervensi.query.filter_by(mahasiswa_id=mahasiswa.id)\
                                 .order_by(Intervensi.created_at.desc()).all()

    # Get questionnaires
    questionnaires = Kuisioner.query.filter_by(status_publikasi=True).all()

    # Check which questionnaires have been answered
    answered_questionnaires = db.session.query(KuisionerJawaban.kuisioner_id)\
                                       .filter_by(mahasiswa_id=mahasiswa.id)\
                                       .distinct()\
                                       .all()
    answered_ids = [q[0] for q in answered_questionnaires]

    # Calculate dashboard metrics
    # Mahasiswa Aktif count (total active mahasiswa)
    mahasiswa_aktif = Mahasiswa.query.filter_by(status_aktif=True).count()

    # Tidak Tepat Waktu count (mahasiswa with latest prediction label = 0)
    latest_predictions_subquery = db.session.query(
        Prediksi.mahasiswa_id,
        db.func.max(Prediksi.created_at).label('max_created')
    ).group_by(Prediksi.mahasiswa_id).subquery()

    tidak_tepat_waktu_count = db.session.query(db.func.count(Prediksi.id))\
        .join(latest_predictions_subquery,
              (Prediksi.mahasiswa_id == latest_predictions_subquery.c.mahasiswa_id) &
              (Prediksi.created_at == latest_predictions_subquery.c.max_created))\
        .filter(Prediksi.label == False).scalar() or 0

    # Get model info for template
    try:
        from app.services.prediction import prediction_service
        model_info = prediction_service.get_model_info()
    except Exception:
        model_info = {'performance': {'accuracy_optimal': 0}}

    # Get current date in Indonesian format
    now = datetime.now()
    days = ['Senin', 'Selasa', 'Rabu', 'Kamis', 'Jumat', 'Sabtu', 'Minggu']
    months = ['Januari', 'Februari', 'Maret', 'April', 'Mei', 'Juni', 'Juli', 'Agustus', 'September', 'Oktober', 'November', 'Desember']
    current_date = f"{days[now.weekday()]}, {now.day} {months[now.month - 1]} {now.year}"

    return render_template(
        'mahasiswa/dashboard.html',
        title='Dashboard Mahasiswa',
        profile=profile,
        latest_nilai=latest_nilai,
        prediction=prediction,
        predictions=predictions,
        grades=grades,
        ips_trend=ips_trend,
        interventions=interventions,
        questionnaires=questionnaires,
        answered_questionnaires=answered_ids,
        mahasiswa_aktif=mahasiswa_aktif,
        tidak_tepat_waktu_count=tidak_tepat_waktu_count,
        current_date=current_date,
        model_info=model_info
    )

@bp.route('/kuisioner')
@mahasiswa_required
def kuisioner_list():
    profile = Profile.query.filter_by(user_id=current_user.id).first()
    mahasiswa = Mahasiswa.query.filter_by(user_id=current_user.id).first()
    
    # Get filter parameters
    status = request.args.get('status', '', type=str)
    type_filter = request.args.get('type', '', type=str)
    sort = request.args.get('sort', 'created_desc', type=str)
    
    # Get published questionnaires
    query = Kuisioner.query.filter_by(status_publikasi=True)
    
    # Apply filters
    if type_filter:
        # Kuisioner model in this project does not have a 'tipe' column.
        # Try to filter by Kuisioner.tipe if it exists, otherwise filter by the
        # types of its items (KuisionerItem.tipe) to avoid AttributeError.
        if hasattr(Kuisioner, 'tipe'):
            query = query.filter_by(tipe=type_filter)
        else:
            from app.models import KuisionerItem
            # join with items and filter by item type (safe for existing schema)
            query = query.join(KuisionerItem).filter(KuisionerItem.tipe == type_filter)
    
    # Apply sorting
    if sort == 'created_desc':
        query = query.order_by(Kuisioner.created_at.desc())
    elif sort == 'created_asc':
        query = query.order_by(Kuisioner.created_at.asc())
    elif sort == 'deadline_asc':
        # Some schema variants may not have a 'deadline' column on Kuisioner.
        # Protect against AttributeError by falling back to created_at when
        # deadline is not present.
        if hasattr(Kuisioner, 'deadline'):
            query = query.order_by(Kuisioner.deadline.asc())
        else:
            query = query.order_by(Kuisioner.created_at.asc())
    elif sort == 'title_asc':
        query = query.order_by(Kuisioner.judul.asc())
    
    questionnaires = query.all()
    
    # Check which questionnaires have been answered
    answered_questionnaires = db.session.query(KuisionerJawaban.kuisioner_id)\
                                       .filter_by(mahasiswa_id=mahasiswa.id)\
                                       .distinct()\
                                       .all()
    answered_ids = [q[0] for q in answered_questionnaires]
    
    # Mark questionnaire status
    kuisioner_list = []
    for q in questionnaires:
        # Safely determine a questionnaire "type". The Kuisioner model doesn't
        # include a type attribute in the current schema; infer from related
        # items when possible, or leave as None.
        inferred_type = None
        if hasattr(q, 'tipe'):
            inferred_type = getattr(q, 'tipe')
        else:
            try:
                items = q.items.all() if hasattr(q, 'items') else []
                if items:
                    first_item = items[0]
                    inferred_type = getattr(first_item, 'tipe', None)
            except Exception:
                inferred_type = None

        q_dict = {
            'id': q.id,
            'judul': q.judul,
            'deskripsi': q.deskripsi,
            'tipe': inferred_type,
            'created_at': q.created_at,
            'deadline': getattr(q, 'deadline', None),
            'status': 'completed' if q.id in answered_ids else 'pending'
        }
        kuisioner_list.append(q_dict)
    
    return render_template(
        'mahasiswa/kuisioner.html',
        title='Kuisioner',
        profile=profile,
        kuisioner_list=kuisioner_list,
        answered_questionnaires=answered_ids
    )

@bp.route('/kuisioner/<int:id>', methods=['GET'])
@mahasiswa_required
def kuisioner_detail(id):
    profile = Profile.query.filter_by(user_id=current_user.id).first()
    mahasiswa = Mahasiswa.query.filter_by(user_id=current_user.id).first()

    questionnaire = Kuisioner.query.get_or_404(id)

    # Build questions list as expected by template (kuisioner.questions)
    try:
        from app.models import KuisionerItem
        items = KuisionerItem.query.filter_by(kuisioner_id=questionnaire.id).order_by(KuisionerItem.urutan.asc()).all()
        questions = []
        for it in items:
            # Map tipe from DB to template expected values
            tipe_map = {
                'TEXT': 'text',
                'MULTIPLE_CHOICE': 'multiple_choice',
                'LIKERT': 'scale'
            }
            q_type = tipe_map.get(getattr(it, 'tipe', None), 'text')
            # Build options string if any
            options = ''
            try:
                if getattr(it, 'opsi_json', None):
                    import json as _json
                    opts = _json.loads(getattr(it, 'opsi_json'))
                    options = ','.join(opts)
            except Exception:
                options = ''
            # Adapter object with attributes accessed by template
            from types import SimpleNamespace as _NS
            questions.append(_NS(id=it.id, pertanyaan=getattr(it, 'pertanyaan', ''), tipe=q_type, options=options, deskripsi=''))
        # Attach to kuisioner object for template compatibility
        setattr(questionnaire, 'questions', questions)
    except Exception:
        setattr(questionnaire, 'questions', [])

    # Aggregate existing answers for this mahasiswa on this kuisioner into a dict
    all_answers = KuisionerJawaban.query.filter_by(kuisioner_id=id, mahasiswa_id=mahasiswa.id).all()
    answers_map = {}
    for ans in all_answers:
        # If multiple_choice, allow comma-joined values
        answers_map[str(ans.item_id)] = ans.jawaban

    # Create a lightweight response object with .answers for template
    from types import SimpleNamespace
    response = SimpleNamespace(answers=answers_map) if answers_map else None

    return render_template(
        'mahasiswa/kuisioner_detail.html',
        title='Isi Kuisioner',
        profile=profile,
        kuisioner=questionnaire,
        questions=getattr(questionnaire, 'questions', []),
        response=response
    )

@bp.route('/kuisioner/jawab/<int:id>', methods=['POST'])
@mahasiswa_required
def kuisioner_submit(id):
    profile = Profile.query.filter_by(user_id=current_user.id).first()
    mahasiswa = Mahasiswa.query.filter_by(user_id=current_user.id).first()
    questionnaire = Kuisioner.query.get_or_404(id)

    # Proses jawaban per item, support penamaan name="jawaban[<item_id>]" dan fallback ke question_<id>
    try:
        # Normalisasi source form
        payload = {}
        for k in request.form.keys():
            if k.startswith('jawaban[') and k.endswith(']'):
                item_id = int(k[len('jawaban['):-1])
                payload[item_id] = request.form.getlist(k) or [request.form.get(k)]
            elif k.startswith('question_'):
                item_id = int(k.replace('question_', ''))
                payload[item_id] = request.form.getlist(k) or [request.form.get(k)]
        # Jalankan upsert per item (UNIQUE (mahasiswa_id, item_id))
        for item_id, vals in payload.items():
            vals = [v for v in vals if v is not None]
            if not vals:
                continue
            jawaban = ','.join([str(v).strip() for v in vals if str(v).strip()])
            if not jawaban:
                continue
            existing = KuisionerJawaban.query.filter_by(kuisioner_id=id, mahasiswa_id=mahasiswa.id, item_id=item_id).first()
            if existing:
                existing.jawaban = jawaban
                existing.submitted_at = datetime.utcnow()
            else:
                db.session.add(KuisionerJawaban(
                    kuisioner_id=id,
                    mahasiswa_id=mahasiswa.id,
                    item_id=item_id,
                    jawaban=jawaban,
                    created_at=datetime.utcnow(),
                    submitted_at=datetime.utcnow()
                ))
        db.session.commit()
        flash('Jawaban kuisioner berhasil disimpan', 'success')
    except Exception as e:
        db.session.rollback()
        current_app.logger.error(f"Gagal menyimpan jawaban kuisioner: {e}")
        flash('Terjadi kesalahan saat menyimpan jawaban', 'danger')

    return redirect(url_for('mahasiswa.kuisioner_list'))

# Alias route name requested
@bp.route('/jawab_kuisioner/<int:id>', methods=['POST'])
@mahasiswa_required
def jawab_kuisioner(id):
    return kuisioner_submit(id)

@bp.route('/intervensi')
@mahasiswa_required
def intervensi_list():
    profile = Profile.query.filter_by(user_id=current_user.id).first()
    mahasiswa = Mahasiswa.query.filter_by(user_id=current_user.id).first()
    
    # Get filter parameters
    status = request.args.get('status', '', type=str)
    priority = request.args.get('priority', '', type=str)
    sort = request.args.get('sort', 'created_desc', type=str)
    
    # Build query
    query = Intervensi.query.filter_by(mahasiswa_id=mahasiswa.id)
    
    # Apply filters
    if status:
        query = query.filter_by(status=status)
    
    if priority:
        query = query.filter_by(prioritas=priority)
    
    # Apply sorting
    if sort == 'created_desc':
        query = query.order_by(Intervensi.created_at.desc())
    elif sort == 'created_asc':
        query = query.order_by(Intervensi.created_at.asc())
    elif sort == 'priority_desc':
        query = query.order_by(Intervensi.prioritas.desc())
    elif sort == 'deadline_asc':
        query = query.order_by(Intervensi.due_date.asc())
    
    interventions = query.all()
    
    return render_template(
        'mahasiswa/intervensi.html',
        title='Intervensi',
        profile=profile,
        interventions=interventions
    )
    
# Add these routes to app/routes/mahasiswa.py
@bp.route('/profile', methods=['GET', 'POST'])
@mahasiswa_required
def profile():
    profile = Profile.query.filter_by(user_id=current_user.id).first()

    form = ProfileForm(obj=profile)

    if form.validate_on_submit():
        profile.nama = form.nama.data
        profile.kontak = form.kontak.data
        profile.nim = form.nim.data
        profile.angkatan = form.angkatan.data
        profile.prodi = form.prodi.data
        profile.status_aktif = form.status_aktif.data

        # Handle avatar upload
        if 'avatar' in request.files:
            avatar = request.files['avatar']
            if avatar.filename != '':
                filename = f"avatar_{current_user.id}_{avatar.filename}"
                filepath = os.path.join(current_app.config['UPLOAD_FOLDER'], filename)
                avatar.save(filepath)
                profile.avatar_url = filename

        # Handle password change
        if form.password.data:
            current_user.set_password(form.password.data)

        db.session.commit()
        flash('Profil berhasil diperbarui', 'success')
        return redirect(url_for('mahasiswa.profile'))

    return render_template(
        'mahasiswa/profile.html',
        title='Profil',
        form=form,
        profile=profile
    )


@bp.route('/predict', methods=['GET', 'POST'])
@mahasiswa_required
def predict():
    from app.services.prediction import prediction_service
    from app.models import NilaiAkademik

    profile = Profile.query.filter_by(user_id=current_user.id).first()
    mahasiswa = Mahasiswa.query.filter_by(user_id=current_user.id).first()

    form = PredictionForm()

    # Get model info for template
    try:
        model_info = prediction_service.get_model_info()
    except Exception:
        model_info = {'performance': {'accuracy_optimal': 0}}

    prediction_result = None

    if form.validate_on_submit():
        action = request.form.get('action', 'predict')

        # Collect form data
        payload = {
            'SemesterAktif': form.SemesterAktif.data,
            'TotalSKS': form.TotalSKS.data,
            'IPK': form.IPK.data,
            'JumlahUlang': form.JumlahUlang.data,
        }
        for i in range(1, 9):
            payload[f'IPS{i}'] = getattr(form, f'IPS{i}').data

        sks_per_semester = request.form.get('sks_per_semester')
        if sks_per_semester:
            payload['SKS_per_semester'] = float(sks_per_semester)

        if action == 'save':
            try:
                # Save to NilaiAkademik table
                nilai_akademik = NilaiAkademik(
                    mahasiswa_id=mahasiswa.id,
                    semester_aktif=payload.get('SemesterAktif'),
                    total_sks=payload.get('TotalSKS'),
                    ipk=sum(payload.get(f'IPS{i}', 0) for i in range(1, 9)) / sum(1 for i in range(1, 9) if payload.get(f'IPS{i}', 0) > 0) if any(payload.get(f'IPS{i}', 0) > 0 for i in range(1, 9)) else 0,
                    jumlah_ulang=payload.get('JumlahUlang', 0),
                    ips1=payload.get('IPS1'),
                    ips2=payload.get('IPS2'),
                    ips3=payload.get('IPS3'),
                    ips4=payload.get('IPS4'),
                    ips5=payload.get('IPS5'),
                    ips6=payload.get('IPS6'),
                    ips7=payload.get('IPS7'),
                    ips8=payload.get('IPS8'),
                )
                db.session.add(nilai_akademik)
                db.session.commit()

                flash('Data akademik berhasil disimpan', 'success')
                return redirect(url_for('mahasiswa.dashboard'))
            except Exception as e:
                current_app.logger.exception('Save error')
                flash('Terjadi kesalahan saat menyimpan data: ' + str(e), 'danger')
        else:
            try:
                result = prediction_service.predict(payload)
                prob = float(result['Probabilitas_Kelulusan'])
                label = int(result['Prediksi_Kelulusan'])
                feature_importance = result.get('Feature_Importance', {})
                model_used = result.get('model_used', None)

                # Save prediction to DB
                pred = prediction_service.predict_and_save(mahasiswa.id, payload)

                prediction_result = {
                    'probabilitas': prob,
                    'label': bool(label),
                    'threshold': pred.threshold if hasattr(pred, 'threshold') else 0.5,
                    'feature_importance': feature_importance,
                    'model_used': model_used
                }

                flash(f'Prediksi selesai — Probabilitas: {prob:.3f}, Label: {label}', 'success')
            except Exception as e:
                current_app.logger.exception('Prediction error')
                flash('Terjadi kesalahan saat melakukan prediksi: ' + str(e), 'danger')

    return render_template('mahasiswa/predict.html', title='Prediksi Kelulusan', form=form, profile=profile, prediction_result=prediction_result, model_info=model_info)

@bp.route('/predictions')
@mahasiswa_required
def predictions():
    """View and manage saved predictions"""
    profile = Profile.query.filter_by(user_id=current_user.id).first()
    mahasiswa = Mahasiswa.query.filter_by(user_id=current_user.id).first()

    # Get the latest prediction(s) for this student (most recent created_at)
    max_created_at = db.session.query(db.func.max(Prediksi.created_at))\
                              .filter_by(mahasiswa_id=mahasiswa.id).scalar()
    if max_created_at:
        predictions_list = Prediksi.query.filter_by(mahasiswa_id=mahasiswa.id, created_at=max_created_at).all()
    else:
        predictions_list = []

    # Get latest NilaiAkademik for IPK display
    latest_nilai = NilaiAkademik.query.filter_by(mahasiswa_id=mahasiswa.id)\
                                    .order_by(NilaiAkademik.created_at.desc()).first()

    return render_template(
        'mahasiswa/predictions.html',
        title='Riwayat Prediksi',
        profile=profile,
        predictions=predictions_list,
        latest_nilai=latest_nilai
    )

@bp.route('/predictions/<int:id>/delete', methods=['POST'])
@mahasiswa_required
def delete_prediction(id):
    """Delete a prediction"""
    prediction = Prediksi.query.get_or_404(id)

    # Check if prediction belongs to current user
    if prediction.mahasiswa.user_id != current_user.id:
        flash('Anda tidak memiliki akses ke prediksi ini', 'danger')
        return redirect(url_for('mahasiswa.predictions'))

    try:
        db.session.delete(prediction)
        db.session.commit()
        flash('Prediksi berhasil dihapus', 'success')
    except Exception as e:
        current_app.logger.exception('Delete prediction error')
        flash('Terjadi kesalahan saat menghapus prediksi', 'danger')

    return redirect(url_for('mahasiswa.predictions'))

@bp.route('/predictions/<int:id>/edit', methods=['GET', 'POST'])
@mahasiswa_required
def edit_prediction(id):
    """Edit prediction input data and re-run prediction"""
    from app.services.prediction import prediction_service

    profile = Profile.query.filter_by(user_id=current_user.id).first()
    mahasiswa = Mahasiswa.query.filter_by(user_id=current_user.id).first()
    prediction = Prediksi.query.get_or_404(id)

    # Check if prediction belongs to current user
    if prediction.mahasiswa.user_id != current_user.id:
        flash('Anda tidak memiliki akses ke prediksi ini', 'danger')
        return redirect(url_for('mahasiswa.predictions'))

    form = PredictionForm()

    # Pre-populate form with existing data
    if prediction.input_features:
        for key, value in prediction.input_features.items():
            if hasattr(form, key):
                getattr(form, key).data = value

    # Get model info for template
    try:
        model_info = prediction_service.get_model_info()
    except Exception:
        model_info = {'performance': {'accuracy_optimal': 0}}

    if form.validate_on_submit():
        # Build input dict expected by the prediction service
        payload = {
            'SemesterAktif': form.SemesterAktif.data,
            'TotalSKS': form.TotalSKS.data,
            'IPK': form.IPK.data,
            'JumlahUlang': form.JumlahUlang.data,
        }
        for i in range(1, 9):
            payload[f'IPS{i}'] = getattr(form, f'IPS{i}').data

        try:
            # Re-run prediction with updated data
            result = prediction_service.predict(payload)
            prob = float(result['Probabilitas_Kelulusan'])
            label = int(result['Prediksi_Kelulusan'])
            
            # Update prediction in DB
            prediction.probabilitas = prob
            prediction.label = bool(label)
            prediction.input_features = payload
            prediction.created_at = datetime.utcnow()  # Update timestamp

            db.session.commit()

            flash(f'Prediksi berhasil diperbarui — Probabilitas: {prob:.3f}, Label: {label}', 'success')
            return redirect(url_for('mahasiswa.predictions'))
        except Exception as e:
            current_app.logger.exception('Update prediction error')
            flash('Terjadi kesalahan saat memperbarui prediksi: ' + str(e), 'danger')

    return render_template(
        'mahasiswa/edit_prediction.html',
        title='Edit Prediksi',
        form=form,
        profile=profile,
        prediction=prediction,
        model_info=model_info
    )

@bp.route('/intervensi/<int:id>/progress', methods=['POST'])
@mahasiswa_required
def update_intervensi_progress(id):
    intervention = Intervensi.query.get_or_404(id)
    
    # Check if the intervention belongs to the current user
    if intervention.mahasiswa.user_id != current_user.id:
        flash('Anda tidak memiliki akses ke intervensi ini', 'danger')
        return redirect(url_for('mahasiswa.intervensi_list'))
    
    progress = request.form.get('progress', type=int)
    notes = request.form.get('notes', '')
    
    # Update intervention status based on progress
    if progress >= 100:
        intervention.status = 'DONE'
    elif progress > 0:
        intervention.status = 'IN_PROGRESS'
    
    # Save notes (you might want to create a separate table for progress notes)
    # For now, we'll just update the description
    if notes:
        intervention.deskripsi = f"{intervention.deskripsi}\n\nUpdate: {notes}"
    
    db.session.commit()
    
    flash('Progress intervensi berhasil diperbarui', 'success')
    return redirect(url_for('mahasiswa.intervensi_list'))

@bp.route('/intervensi/<int:id>/start', methods=['POST'])
@mahasiswa_required
def start_intervention(id):
    intervention = Intervensi.query.get_or_404(id)
    
    # Check if the intervention belongs to the current user
    if intervention.mahasiswa.user_id != current_user.id:
        flash('Anda tidak memiliki akses ke intervensi ini', 'danger')
        return redirect(url_for('mahasiswa.intervensi_list'))
    
    if intervention.status != 'OPEN':
        flash('Intervensi ini tidak dapat dimulai', 'danger')
        return redirect(url_for('mahasiswa.intervensi_list'))
    
    intervention.status = 'IN_PROGRESS'
    # Note: progress field doesn't exist in current model, skip this
    # intervention.progress = 0
    db.session.commit()
    
    flash('Intervensi telah dimulai', 'success')
    return redirect(url_for('mahasiswa.intervensi_list'))

@bp.route('/intervensi/<int:id>/complete', methods=['POST'])
@mahasiswa_required
def complete_intervention(id):
    intervention = Intervensi.query.get_or_404(id)
    
    # Check if the intervention belongs to the current user
    if intervention.mahasiswa.user_id != current_user.id:
        flash('Anda tidak memiliki akses ke intervensi ini', 'danger')
        return redirect(url_for('mahasiswa.intervensi_list'))
    
    if intervention.status not in ['OPEN', 'IN_PROGRESS']:
        flash('Intervensi ini tidak dapat diselesaikan', 'danger')
        return redirect(url_for('mahasiswa.intervensi_list'))
    
    intervention.status = 'DONE'
    # Note: progress field doesn't exist in current model, skip this
    # intervention.progress = 100
    db.session.commit()
    
    flash('Intervensi telah diselesaikan', 'success')
    return redirect(url_for('mahasiswa.intervensi_list'))

@bp.route('/intervensi/<int:id>/detail')
@mahasiswa_required
def intervention_detail(id):
    intervention = Intervensi.query.get_or_404(id)

    # Check if the intervention belongs to the current user
    if intervention.mahasiswa.user_id != current_user.id:
        flash('Anda tidak memiliki akses ke intervensi ini', 'danger')
        return redirect(url_for('mahasiswa.intervensi_list'))

    return render_template(
        'mahasiswa/intervention_detail.html',
        title='Detail Intervensi',
        intervention=intervention
    )

@bp.route('/api/predict', methods=['POST'])
@mahasiswa_required
def api_predict():
    """API endpoint for AJAX prediction requests with enhanced error handling"""
    try:
        from app.services.prediction import prediction_service
        from flask import jsonify
        import json
        from datetime import datetime, timedelta

        # Get mahasiswa
        mahasiswa = Mahasiswa.query.filter_by(user_id=current_user.id).first()
        if not mahasiswa:
            current_app.logger.warning(f'Mahasiswa not found for user {current_user.id}')
            return jsonify({'success': False, 'message': 'Data mahasiswa tidak ditemukan'}), 404

        # Get JSON data from request
        try:
            data = request.get_json()
            if not data:
                return jsonify({'success': False, 'message': 'Data tidak diberikan'}), 400
        except Exception as e:
            current_app.logger.warning(f'Invalid JSON in prediction request: {e}')
            return jsonify({'success': False, 'message': 'Format data tidak valid'}), 400

        # Validate required fields with detailed messages
        required_fields = ['SemesterAktif', 'TotalSKS', 'JumlahUlang']
        missing_fields = [field for field in required_fields if field not in data or data[field] is None]
        if missing_fields:
            return jsonify({'success': False, 'message': f'Field wajib tidak ada: {", ".join(missing_fields)}'}), 400

        # Additional validation for numeric fields
        validation_errors = []
        try:
            semester_aktif = int(data.get('SemesterAktif', 0))
            if semester_aktif < 1 or semester_aktif > 14:
                validation_errors.append('SemesterAktif harus antara 1-14')
        except (ValueError, TypeError):
            validation_errors.append('SemesterAktif harus berupa angka')

        try:
            total_sks = float(data.get('TotalSKS', 0))
            if total_sks < 0 or total_sks > 200:
                validation_errors.append('TotalSKS harus antara 0-200')
        except (ValueError, TypeError):
            validation_errors.append('TotalSKS harus berupa angka')

        try:
            jumlah_ulang = int(data.get('JumlahUlang', 0))
            if jumlah_ulang < 0 or jumlah_ulang > 50:
                validation_errors.append('JumlahUlang harus antara 0-50')
        except (ValueError, TypeError):
            validation_errors.append('JumlahUlang harus berupa angka')

        # Validate IPS fields if provided
        for i in range(1, 9):
            ips_key = f'IPS{i}'
            if ips_key in data and data[ips_key] is not None:
                try:
                    ips_val = float(data[ips_key])
                    if ips_val < 0 or ips_val > 4.0:
                        validation_errors.append(f'{ips_key} harus antara 0-4.0')
                except (ValueError, TypeError):
                    validation_errors.append(f'{ips_key} harus berupa angka')

        if validation_errors:
            return jsonify({'success': False, 'message': 'Kesalahan validasi: ' + '; '.join(validation_errors)}), 400

        # Run prediction with timeout protection
        try:
            result = prediction_service.predict(data)
        except Exception as pred_error:
            current_app.logger.error(f'Prediction service error: {pred_error}')
            return jsonify({'success': False, 'message': 'Gagal melakukan prediksi. Silakan coba lagi.'}), 500

        # Validate prediction result
        if not isinstance(result, dict) or 'Probabilitas_Kelulusan' not in result:
            current_app.logger.error(f'Invalid prediction result: {result}')
            return jsonify({'success': False, 'message': 'Hasil prediksi tidak valid'}), 500

        # Handle database operations with transaction safety
        try:
            # Check for existing recent prediction with same input data to avoid duplicates
            input_json = json.dumps(data, sort_keys=True, default=str)

            # Look for predictions in the last 24 hours with same input
            recent_cutoff = datetime.utcnow() - timedelta(hours=24)
            existing_prediction = Prediksi.query.filter_by(mahasiswa_id=mahasiswa.id)\
                                              .filter(Prediksi.created_at >= recent_cutoff)\
                                              .order_by(Prediksi.created_at.desc()).first()

            # If there's a recent prediction with the same input data, update it instead of creating new
            if existing_prediction and existing_prediction.input_features:
                try:
                    existing_input_json = json.dumps(existing_prediction.input_features, sort_keys=True, default=str)
                    if existing_input_json == input_json:
                        # Update existing prediction
                        existing_prediction.probabilitas = float(result['Probabilitas_Kelulusan'])
                        existing_prediction.label = bool(int(result['Prediksi_Kelulusan']))
                        existing_prediction.threshold = float(result.get('Threshold', 0.5))
                        existing_prediction.created_at = datetime.utcnow()  # Update timestamp
                        db.session.commit()
                        pred = existing_prediction
                        current_app.logger.info(f'Updated existing prediction for mahasiswa {mahasiswa.id}')
                    else:
                        # Create new prediction if input data is different
                        pred = prediction_service.predict_and_save(mahasiswa.id, data)
                        current_app.logger.info(f'Created new prediction for mahasiswa {mahasiswa.id}')
                except (json.JSONDecodeError, TypeError, ValueError) as json_error:
                    current_app.logger.warning(f'JSON comparison error, creating new prediction: {json_error}')
                    # If there's an issue with JSON comparison, create new prediction
                    pred = prediction_service.predict_and_save(mahasiswa.id, data)
            else:
                # No recent prediction or no input_features, create new prediction
                pred = prediction_service.predict_and_save(mahasiswa.id, data)
                current_app.logger.info(f'Created new prediction for mahasiswa {mahasiswa.id}')

        except Exception as db_error:
            current_app.logger.error(f'Database error in prediction API: {db_error}')
            db.session.rollback()
            return jsonify({'success': False, 'message': 'Gagal menyimpan hasil prediksi'}), 500

        # Format response for frontend with safe type conversion
        try:
            response = {
                'success': True,
                'label': int(result['Prediksi_Kelulusan']),
                'probabilitas': float(result['Probabilitas_Kelulusan']),
                'threshold': float(result.get('Threshold', 0.5)),
                'feature_importance': result.get('Feature_Importance', {}),
                'model_used': result.get('model_used', 'SVM'),
                'business_rules_applied': result.get('business_rules_applied', False)
            }
        except (ValueError, TypeError) as conv_error:
            current_app.logger.error(f'Response formatting error: {conv_error}')
            return jsonify({'success': False, 'message': 'Gagal memformat hasil prediksi'}), 500

        current_app.logger.info(f'Successful prediction API call for mahasiswa {mahasiswa.id}')
        return jsonify(response)

    except Exception as e:
        current_app.logger.exception('Unexpected error in prediction API')
        return jsonify({'success': False, 'message': 'Terjadi kesalahan server. Silakan coba lagi.'}), 500

