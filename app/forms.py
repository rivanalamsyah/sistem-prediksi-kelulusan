from flask_wtf import FlaskForm
from wtforms import (
    StringField,
    PasswordField,
    BooleanField,
    SubmitField,
    TextAreaField,
    IntegerField,
    FloatField,
    SelectField,
    DateField,
    FileField,
)
from wtforms.validators import DataRequired as _DataRequired
from wtforms.validators import (
    DataRequired,
    Email,
    EqualTo,
    Length,
    Optional,
    NumberRange,
    ValidationError,
)

from app.models import User, Mahasiswa, Profile, Prediksi, Intervensi
from app import db
from flask_login import current_user


class LoginForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    password = PasswordField('Password', validators=[DataRequired()])
    remember_me = BooleanField('Remember Me')
    submit = SubmitField('Sign In')


class NIMLoginForm(FlaskForm):
    """Form for student login using NIM and password"""
    nim = StringField('NIM', validators=[DataRequired(), Length(min=8, max=20)])
    password = PasswordField('Password', validators=[DataRequired()])
    remember_me = BooleanField('Remember Me')
    submit = SubmitField('Login sebagai Mahasiswa')

    def validate_nim(self, nim):
        # Check if NIM exists in Profile table
        profile = Profile.query.filter_by(nim=nim.data).first()
        if not profile:
            raise ValidationError('NIM tidak ditemukan.')
        
        # Check if the profile belongs to a mahasiswa
        mahasiswa = Mahasiswa.query.filter_by(user_id=profile.user_id).first()
        if not mahasiswa:
            raise ValidationError('NIM tidak terdaftar sebagai mahasiswa.')


class RegistrationForm(FlaskForm):
    nama = StringField('Nama Lengkap', validators=[DataRequired(), Length(min=2, max=100)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    nim = StringField('NIM', validators=[DataRequired(), Length(min=8, max=20)])
    angkatan = IntegerField('Angkatan', validators=[DataRequired(), NumberRange(min=2000, max=2100)])
    kontak = StringField('No. HP', validators=[DataRequired(), Length(min=10, max=15)])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=8)])
    password2 = PasswordField('Repeat Password', validators=[DataRequired(), EqualTo('password')])
    submit = SubmitField('Register')

    def validate_email(self, email):
        user = User.query.filter_by(email=email.data).first()
        if user is not None:
            raise ValidationError('Please use a different email address.')

    def validate_nim(self, nim):
        # Ensure NIM is unique among profiles
        existing = Profile.query.filter_by(nim=nim.data).first()
        if existing is not None:
            raise ValidationError('Please use a different NIM.')


class DosenRegistrationForm(FlaskForm):
    nama = StringField('Nama Lengkap', validators=[DataRequired(), Length(min=2, max=100)])
    email = StringField('Email', validators=[DataRequired(), Email()])
    kontak = StringField('No. HP', validators=[Optional(), Length(min=10, max=15)])
    password = PasswordField('Password', validators=[DataRequired(), Length(min=8)])
    password2 = PasswordField('Repeat Password', validators=[DataRequired(), EqualTo('password')])
    submit = SubmitField('Register Dosen')

    def validate_email(self, email):
        user = User.query.filter_by(email=email.data).first()
        if user is not None:
            raise ValidationError('Please use a different email address.')


class ForgotPasswordForm(FlaskForm):
    email = StringField('Email', validators=[DataRequired(), Email()])
    submit = SubmitField('Request Password Reset')


class ResetPasswordForm(FlaskForm):
    password = PasswordField('New Password', validators=[DataRequired(), Length(min=8)])
    password2 = PasswordField('Repeat Password', validators=[DataRequired(), EqualTo('password')])
    submit = SubmitField('Reset Password')


class MahasiswaForm(FlaskForm):
    # Form untuk dosen menambahkan mahasiswa baru - TIDAK membuat akun login
    nama = StringField('Nama Lengkap', validators=[DataRequired(), Length(min=2, max=100)])
    nim = StringField('NIM', validators=[Optional(), Length(min=8, max=20)])
    angkatan = IntegerField('Angkatan', validators=[Optional(), NumberRange(min=2000, max=2100)])
    kontak = StringField('No. HP', validators=[Optional(), Length(min=10, max=15)])
    prodi = StringField('Program Studi', validators=[Optional(), Length(min=2, max=100)])
    
    # Academic data - 9 features used by the model
    IPK = FloatField('IPK', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    TotalSKS = IntegerField('Total SKS', validators=[Optional(), NumberRange(min=0)])
    IPS1 = FloatField('IPS1', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    IPS2 = FloatField('IPS2', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    IPS3 = FloatField('IPS3', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    IPS4 = FloatField('IPS4', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    IPS5 = FloatField('IPS5', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    IPS6 = FloatField('IPS6', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    IPS7 = FloatField('IPS7', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    IPS8 = FloatField('IPS8', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    JumlahUlang = IntegerField('Jumlah Ulang', validators=[Optional(), NumberRange(min=0)])
    SemesterAktif = IntegerField('Semester Aktif', validators=[Optional(), NumberRange(min=1, max=14)])
    SKS_per_semester = FloatField('SKS per Semester', validators=[Optional(), NumberRange(min=0)])

    run_predict = BooleanField('Jalankan prediksi setelah menyimpan', default=False)
    status_aktif = BooleanField('Status Aktif', default=True)
    submit = SubmitField('Simpan')

    def validate_nim(self, nim):
        # Validasi unik hanya saat INSERT (bukan edit)
        if nim.data and not getattr(self, 'profile_id', None):
            existing = Profile.query.filter_by(nim=nim.data).first()
            if existing is not None:
                raise ValidationError('NIM sudah terdaftar.')


# NilaiForm removed since Nilai table removed


class KuisionerForm(FlaskForm):
    judul = StringField('Judul Kuisioner', validators=[DataRequired(), Length(min=3, max=100)])
    deskripsi = TextAreaField('Deskripsi', validators=[Optional()])
    # Default to published/active when creating a new kuisioner
    status_publikasi = BooleanField('Publikasikan', default=True)
    submit = SubmitField('Simpan')


class KuisionerItemForm(FlaskForm):
    tipe = SelectField(
        'Tipe Pertanyaan',
        choices=[('LIKERT', 'Skala Likert'), ('MULTIPLE_CHOICE', 'Pilihan Ganda'), ('TEXT', 'Teks')],
        validators=[DataRequired()],
    )
    pertanyaan = TextAreaField('Pertanyaan', validators=[DataRequired()])
    opsi_json = TextAreaField('Opsi (JSON format)', validators=[Optional()])
    submit = SubmitField('Tambah Pertanyaan')


class IntervensiForm(FlaskForm):
    mahasiswa_id = SelectField('Mahasiswa', coerce=int, validators=[DataRequired()])
    judul = StringField('Judul Intervensi', validators=[DataRequired(), Length(min=3, max=100)])
    deskripsi = TextAreaField('Deskripsi', validators=[Optional()])
    status = SelectField('Status', choices=[('OPEN', 'Open'), ('IN_PROGRESS', 'In Progress'), ('DONE', 'Done'), ('CANCELLED', 'Cancelled')], default='OPEN')
    due_date = DateField('Deadline', validators=[Optional()])
    # priority used by routes/templates
    prioritas = SelectField('Prioritas', choices=[('HIGH', 'Tinggi'), ('MEDIUM', 'Sedang'), ('LOW', 'Rendah')], default='MEDIUM')
    submit = SubmitField('Simpan')

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        # Populate mahasiswa choices (nama dan nim)
        try:
            # Build subquery for latest prediction per mahasiswa
            latest_subq = db.session.query(
                Prediksi.mahasiswa_id,
                db.func.max(Prediksi.created_at).label('max_created')
            ).group_by(Prediksi.mahasiswa_id).subquery()

            # Select mahasiswa ids whose latest prediction label == False (Tidak Tepat Waktu)
            at_risk_subq = db.session.query(Prediksi.mahasiswa_id).join(
                latest_subq,
                (Prediksi.mahasiswa_id == latest_subq.c.mahasiswa_id) & (Prediksi.created_at == latest_subq.c.max_created)
            ).filter(Prediksi.label == False).subquery()

            # Exclude mahasiswa who already have an active intervensi (OPEN or IN_PROGRESS)
            try:
                existing_intervensi_subq = db.session.query(Intervensi.mahasiswa_id).filter(
                    Intervensi.status.in_(['OPEN', 'IN_PROGRESS'])
                ).distinct().subquery()
            except Exception:
                # If Intervensi table doesn't exist or DB not available, fall back to empty set
                existing_intervensi_subq = db.session.query(Intervensi.mahasiswa_id).filter(db.text('0=1')).subquery()

            # Query Mahasiswa + Profile for those mahasiswa ids
            # Only include at-risk mahasiswa who do NOT already have an active intervensi
            choices_list = [
                (m.id, f"{p.nama} ({p.nim})")
                for m, p in Mahasiswa.query.join(Profile, Profile.user_id == Mahasiswa.user_id)
                    .filter(Mahasiswa.id.in_(db.session.query(at_risk_subq.c.mahasiswa_id)))
                    .filter(~Mahasiswa.id.in_(db.session.query(existing_intervensi_subq.c.mahasiswa_id)))
                    .with_entities(Mahasiswa, Profile).all()
            ]

            # If form is instantiated with an obj (editing existing intervensi), ensure that mahasiswa is included
            obj = kwargs.get('obj')
            if obj and getattr(obj, 'mahasiswa_id', None):
                current_id = getattr(obj, 'mahasiswa_id')
                if current_id and current_id not in [c[0] for c in choices_list]:
                    m = Mahasiswa.query.get(current_id)
                    if m:
                        p = Profile.query.filter_by(user_id=m.user_id).first()
                        if p:
                            choices_list.append((m.id, f"{p.nama} ({p.nim})"))
                        else:
                            choices_list.append((m.id, f"Mahasiswa {m.id}"))

            self.mahasiswa_id.choices = choices_list
        except Exception:
            # In testing or migration context without tables or DB available
            self.mahasiswa_id.choices = []


class ProfileForm(FlaskForm):
    nama = StringField(
        'Nama Lengkap',
        validators=[DataRequired(), Length(min=2, max=100)]
    )
    email = StringField('Email', validators=[Optional(), Email()])
    kontak = StringField(
        'No. HP',
        validators=[Optional(), Length(min=10, max=15)]
    )
    nim = StringField(
        'NIM',
        validators=[DataRequired(), Length(min=8, max=20)]
    )
    angkatan = IntegerField(
        'Angkatan',
        validators=[DataRequired(), NumberRange(min=2000, max=2100)]
    )
    prodi = StringField(
        'Program Studi',
        validators=[DataRequired(), Length(min=2, max=100)]
    )
    status_aktif = BooleanField('Status Aktif')
    avatar = FileField('Foto Profil', validators=[Optional()])
    password = PasswordField(
        'Password Baru',
        validators=[Optional(), Length(min=8)]
    )
    password2 = PasswordField(
        'Konfirmasi Password Baru',
        validators=[Optional(), EqualTo('password')]
    )
    submit = SubmitField('Simpan Perubahan')

    def validate_nim(self, nim):
        existing = Profile.query.filter_by(nim=nim.data).first()
        if existing and existing.id != getattr(self, "profile_id", None):
            raise ValidationError("NIM sudah digunakan.")

    def validate_email(self, email):
        # Allow empty email; if provided, ensure unique among users except current user
        if email.data:
            user = User.query.filter_by(email=email.data).first()
            if user and getattr(current_user, 'id', None) != user.id:
                raise ValidationError('Email sudah digunakan oleh akun lain.')


class PredictionForm(FlaskForm):
    """Form input untuk prediksi kelulusan mahasiswa.

    Semua IPS (IPS1..IPS8) disediakan sebagai field statis agar mudah dirender
    dan dikendalikan oleh JavaScript pada frontend. Field yang tidak relevan
    (mis. IPS untuk semester yang belum ditempuh) boleh dikosongkan.
    """
    SemesterAktif = IntegerField('Semester Aktif', validators=[DataRequired(), NumberRange(min=1, max=14)])
    TotalSKS = IntegerField('Total SKS', validators=[Optional(), NumberRange(min=0)])
    IPK = FloatField('IPK Terakhir', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    JumlahUlang = IntegerField('Jumlah Ulang (Matkul yang diulang)', validators=[Optional(), NumberRange(min=0)])

    IPS1 = FloatField('IPS1', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    IPS2 = FloatField('IPS2', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    IPS3 = FloatField('IPS3', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    IPS4 = FloatField('IPS4', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    IPS5 = FloatField('IPS5', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    IPS6 = FloatField('IPS6', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    IPS7 = FloatField('IPS7', validators=[Optional(), NumberRange(min=0.0, max=4.0)])
    IPS8 = FloatField('IPS8', validators=[Optional(), NumberRange(min=0.0, max=4.0)])

    submit = SubmitField('Prediksi')


class ChangePasswordForm(FlaskForm):
    current_password = PasswordField('Password Saat Ini', validators=[DataRequired()])
    new_password = PasswordField('Password Baru', validators=[DataRequired(), Length(min=8)])
    confirm_password = PasswordField('Konfirmasi Password Baru', validators=[DataRequired(), EqualTo('new_password')])
    submit = SubmitField('Ubah Password')


class ModelUploadForm(FlaskForm):
    model_file = FileField('Model File', validators=[_DataRequired()])
    submit = SubmitField('Upload')