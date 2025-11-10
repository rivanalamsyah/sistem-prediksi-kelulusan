from flask import Blueprint, render_template, redirect, url_for, request, jsonify
from flask_login import login_required, current_user
from app.auth import dosen_required, mahasiswa_required
from datetime import datetime

bp = Blueprint('core', __name__)

@bp.route('/')
def index():
    if current_user.is_authenticated:
        if current_user.role == 'DOSEN':
            return redirect(url_for('dosen.dashboard'))
        else:
            return redirect(url_for('mahasiswa.dashboard'))
    return redirect(url_for('auth.login'))

@bp.route('/healthz')
def healthz():
    return {'status': 'ok'}

@bp.route('/about')
def about():
    return render_template('about.html', title='Tentang Sistem')

@bp.route('/help')
def help():
    return render_template('help.html', title='Bantuan')

@bp.route('/contact')
def contact():
    return render_template('contact.html', title='Kontak')

@bp.route('/api/notifications')
@login_required
def get_notifications():
    """Get user notifications"""
    # This would typically fetch from a notifications table
    notifications = [
        {
            'id': 1,
            'title': 'Prediksi Baru Tersedia',
            'message': 'Prediksi kelulusan Anda telah diperbarui',
            'type': 'info',
            'created_at': datetime.now().isoformat(),
            'read': False
        }
    ]
    return jsonify(notifications)


@bp.route('/api/predict', methods=['POST'])
@login_required
def api_predict():
    """Accept JSON payload (single object or list) with the 9 features (or derivable columns).
    Returns prediction label (0/1), probability, used threshold, and model metadata.
    """
    payload = request.get_json(force=True, silent=True)
    if payload is None:
        return jsonify({'error': 'Invalid or missing JSON payload'}), 400

    # support single object or list
    if isinstance(payload, dict):
        rows = [payload]
    elif isinstance(payload, list):
        rows = payload
    else:
        return jsonify({'error': 'Payload must be an object or array of objects'}), 400

    try:
        # run prediction per-row to align with service returning scalar dict for single input
        resp_rows = []
        from app.services.prediction import prediction_service
        for row in rows:
            result = prediction_service.predict(row)
            resp_rows.append({
                'prediksi': int(result['Prediksi_Kelulusan']),
                'probabilitas': float(result['Probabilitas_Kelulusan']),
                'threshold': float(result['Threshold']),
                'feature_importance': result.get('Feature_Importance', {})
            })

        # include model metadata
        try:
            from app.services.prediction import prediction_service
            model_info = prediction_service.get_model_info()
            meta = {
                'model_type': model_info.get('model_type') if isinstance(model_info, dict) else None,
                'training_date': model_info.get('training_date') if isinstance(model_info, dict) else None,
                'performance': model_info.get('performance') if isinstance(model_info, dict) else None,
                'selected_features': model_info.get('selected_features') if isinstance(model_info, dict) else None,
                'threshold': model_info.get('threshold') if isinstance(model_info, dict) else None
            }
        except Exception:
            meta = {}

        return jsonify({'predictions': resp_rows, 'metadata': meta})
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@bp.route('/api/model_info')
@login_required
def api_model_info():
    try:
        from app.services.prediction import prediction_service
        info = prediction_service.get_model_info()
        return jsonify(info)
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# /api/model_info already defined above; remove duplicate implementation

@bp.route('/api/search')
@login_required
def search():
    """Global search functionality"""
    query = request.args.get('q', '')
    if not query:
        return jsonify([])
    
    results = []
    
    if current_user.role == 'DOSEN':
        # Search students
        from app.models import Mahasiswa, Profile
        students = Profile.query.filter(
            Profile.nama.contains(query) | Profile.nim.contains(query)
        ).limit(5).all()
        
        for student in students:
            results.append({
                'type': 'student',
                'title': student.nama,
                'subtitle': f"NIM: {student.nim}",
                'url': url_for('dosen.mahasiswa_detail', id=student.user.mahasiswa.id)
            })
    
    return jsonify(results)

@bp.route('/api/stats')
@login_required
def get_stats():
    """Get dashboard statistics"""
    if current_user.role == 'DOSEN':
        from app.models import Mahasiswa, Prediksi, Intervensi, Kuisioner
        
        stats = {
            'total_mahasiswa': Mahasiswa.query.count(),
            'total_predictions': Prediksi.query.count(),
            'total_interventions': Intervensi.query.count(),
            'total_questionnaires': Kuisioner.query.count()
        }
    else:
        from app.models import Prediksi, Intervensi, KuisionerJawaban
        
        mahasiswa = current_user.mahasiswa
        stats = {
            'total_predictions': Prediksi.query.filter_by(mahasiswa_id=mahasiswa.id).count(),
            'total_interventions': Intervensi.query.filter_by(mahasiswa_id=mahasiswa.id).count(),
            'total_questionnaires': KuisionerJawaban.query.filter_by(mahasiswa_id=mahasiswa.id).count()
        }
    
    return jsonify(stats)