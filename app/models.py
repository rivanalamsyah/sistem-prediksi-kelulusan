from app import db
from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash
from flask import current_app
import hashlib
import secrets
from datetime import timedelta, datetime


class ResetToken(db.Model):
    __tablename__ = 'reset_tokens'
    """Single-use password reset tokens stored server-side to prevent reuse."""
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    token_hash = db.Column(db.String(255), nullable=False, unique=True)
    used = db.Column(db.Boolean, default=False, nullable=False)
    expires_at = db.Column(db.DateTime)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref='reset_tokens')

    def mark_used(self):
        self.used = True
        from app import db
        db.session.add(self)
        db.session.commit()


class User(UserMixin, db.Model):
    __tablename__ = 'users'
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.Enum('DOSEN', 'MAHASISWA'), nullable=False)
    is_active = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    profile = db.relationship('Profile', backref='user', uselist=False, cascade='all, delete-orphan')

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        if not self.password_hash:
            return False
        try:
            return check_password_hash(self.password_hash, password)
        except (ValueError, TypeError):
            # Handle invalid hash format gracefully
            return False

    def get_reset_password_token(self, expires_in=600):
        """Create a single-use reset token, store a hash server-side and return the raw token.

        The raw token is emailed to the user; its SHA256 hash is stored in ResetToken and
        marked used upon verification to prevent reuse.
        """
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        expires_at = datetime.utcnow() + timedelta(seconds=expires_in)
        reset = ResetToken(user_id=self.id, token_hash=token_hash, expires_at=expires_at)
        from app import db
        db.session.add(reset)
        db.session.commit()
        return token

    @staticmethod
    def verify_reset_password_token(token):
        try:
            token_hash = hashlib.sha256(token.encode()).hexdigest()
            rt = ResetToken.query.filter_by(token_hash=token_hash).first()
            if not rt:
                return None
            if rt.used:
                return None
            if rt.expires_at and rt.expires_at < datetime.utcnow():
                return None
            # mark used
            rt.mark_used()
            return User.query.get(rt.user_id)
        except Exception:
            return None

    def __repr__(self):
        return f'<User {self.email}>'

class Profile(db.Model):
    __tablename__ = 'profiles'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, unique=True)
    nama = db.Column(db.String(100), nullable=False)
    nim = db.Column(db.String(20), unique=True)
    prodi = db.Column(db.String(50), default='Sistem Informasi')
    angkatan = db.Column(db.Integer)
    kontak = db.Column(db.String(20))
    avatar_url = db.Column(db.String(255))
    # store serialized features for prediction (JSON field)
    features_json = db.Column(db.JSON)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<Profile {self.nama}>'

class Mahasiswa(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='CASCADE'), nullable=False, index=True)
    status_aktif = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    user = db.relationship('User', backref='mahasiswa_profile')
    prediksi = db.relationship('Prediksi', backref='mahasiswa', lazy='dynamic', cascade='all, delete-orphan')
    kuisioner_jawaban = db.relationship('KuisionerJawaban', backref='mahasiswa', lazy='dynamic', cascade='all, delete-orphan')
    intervensi = db.relationship('Intervensi', backref='mahasiswa', lazy='dynamic', cascade='all, delete-orphan')
    
    @property
    def profile(self):
        """Get profile through user relationship"""
        return self.user.profile if self.user else None
    
    def __repr__(self):
        return f'<Mahasiswa {self.id}>'

    def __init__(self, *args, **kwargs):
        if 'status_aktif' not in kwargs:
            kwargs['status_aktif'] = True
        super().__init__(*args, **kwargs)



class Prediksi(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    mahasiswa_id = db.Column(db.Integer, db.ForeignKey('mahasiswa.id', ondelete='CASCADE'), nullable=False, index=True)
    probabilitas = db.Column(db.Numeric(6, 5), nullable=False)
    label = db.Column(db.Boolean, nullable=False)
    threshold = db.Column(db.Numeric(6, 5), nullable=False)
    model_version = db.Column(db.String(50), nullable=False)
    # Store input features as JSON
    input_features = db.Column(db.JSON)
    business_rules_applied = db.Column(db.Boolean, default=False)
    original_prediction = db.Column(db.Boolean)
    original_probability = db.Column(db.Numeric(6, 5))
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    def __repr__(self):
        return f'<Prediksi {self.id}>'

class Kuisioner(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    judul = db.Column(db.String(100), nullable=False)
    deskripsi = db.Column(db.Text)
    # Default kuisioner to published/active
    status_publikasi = db.Column(db.Boolean, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    items = db.relationship('KuisionerItem', backref='kuisioner', lazy='dynamic', cascade='all, delete-orphan')
    jawaban = db.relationship('KuisionerJawaban', backref='kuisioner', lazy='dynamic', cascade='all, delete-orphan')

    def __repr__(self):
        return f'<Kuisioner {self.judul}>'

class KuisionerItem(db.Model):
    __tablename__ = 'kuisioner_item'
    id = db.Column(db.Integer, primary_key=True)
    kuisioner_id = db.Column(db.Integer, db.ForeignKey('kuisioner.id'), nullable=False)
    tipe = db.Column(db.Enum('LIKERT', 'MULTIPLE_CHOICE', 'TEXT'), nullable=False)
    pertanyaan = db.Column(db.Text, nullable=False)
    opsi_json = db.Column(db.Text)
    urutan = db.Column(db.Integer, nullable=False, default=0)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    jawaban = db.relationship('KuisionerJawaban', backref='item', lazy='dynamic', cascade='all, delete-orphan')

    def __repr__(self):
        return f'<KuisionerItem {self.id}>'

class KuisionerJawaban(db.Model):
    __tablename__ = 'kuisioner_jawaban'
    id = db.Column(db.Integer, primary_key=True)
    kuisioner_id = db.Column(db.Integer, db.ForeignKey('kuisioner.id'), nullable=False)
    mahasiswa_id = db.Column(db.Integer, db.ForeignKey('mahasiswa.id', ondelete='CASCADE'), nullable=False)
    item_id = db.Column(db.Integer, db.ForeignKey('kuisioner_item.id'), nullable=False)
    jawaban = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    submitted_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<KuisionerJawaban {self.id}>'

class Intervensi(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    mahasiswa_id = db.Column(db.Integer, db.ForeignKey('mahasiswa.id', ondelete='CASCADE'), nullable=False)
    dosen_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'), nullable=True)
    judul = db.Column(db.String(100), nullable=False)
    deskripsi = db.Column(db.Text)
    status = db.Column(db.Enum('OPEN', 'IN_PROGRESS', 'DONE', 'CANCELLED'), default='OPEN')
    # add missing 'prioritas' to match forms/routes/templates
    prioritas = db.Column(db.Enum('HIGH', 'MEDIUM', 'LOW'), default='MEDIUM')
    due_date = db.Column(db.Date)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    dosen = db.relationship('User', backref='intervensi_dibuat')
    
    def __repr__(self):
        return f'<Intervensi {self.judul}>'

    # Backwards-compatible alias: some templates use `deadline` while model field is `due_date`
    @property
    def deadline(self):
        return self.due_date

    @deadline.setter
    def deadline(self, value):
        self.due_date = value

class NilaiAkademik(db.Model):
    __tablename__ = 'nilai_akademik'
    id = db.Column(db.Integer, primary_key=True)
    mahasiswa_id = db.Column(db.Integer, db.ForeignKey('mahasiswa.id', ondelete='CASCADE'), nullable=False, index=True, unique=True)
    semester_aktif = db.Column(db.Integer, nullable=False)
    total_sks = db.Column(db.Integer, nullable=False)
    sks_per_semester = db.Column(db.Float, nullable=True)
    ipk = db.Column(db.Float, nullable=False)
    jumlah_ulang = db.Column(db.Integer, nullable=False)
    ips1 = db.Column(db.Float)
    ips2 = db.Column(db.Float)
    ips3 = db.Column(db.Float)
    ips4 = db.Column(db.Float)
    ips5 = db.Column(db.Float)
    ips6 = db.Column(db.Float)
    ips7 = db.Column(db.Float)
    ips8 = db.Column(db.Float)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    mahasiswa = db.relationship('Mahasiswa', backref='nilai_akademik')

    def __repr__(self):
        return f'<NilaiAkademik {self.id}>'

class AuditLog(db.Model):
    __tablename__ = 'audit_logs'
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('users.id', ondelete='SET NULL'))
    aksi = db.Column(db.String(50), nullable=False)
    entitas = db.Column(db.String(50), nullable=False)
    entitas_id = db.Column(db.Integer)
    meta_json = db.Column(db.JSON)
    ip = db.Column(db.String(45))
    ua = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    user = db.relationship('User', backref='audit_logs')

    def __repr__(self):
        return f'<AuditLog {self.id}>'
class ImportJob(db.Model):
    __tablename__ = 'import_jobs'
    id = db.Column(db.Integer, primary_key=True)
    jenis = db.Column(db.String(50), nullable=False)
    file_path = db.Column(db.String(255), nullable=False)
    status = db.Column(db.Enum('PENDING', 'PROCESSING', 'SUCCESS', 'FAILED'), default='PENDING')
    total = db.Column(db.Integer)
    sukses = db.Column(db.Integer)
    gagal = db.Column(db.Integer)
    log = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def __repr__(self):
        return f'<ImportJob {self.id}>'
