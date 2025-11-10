import subprocess
import sys
import os
import click

# Use same python executable to run flask commands so virtualenv is respected
PYTHON = sys.executable
FLASK_APP_ARG = "--app"
FLASK_APP = "run.py"

@click.group()
def cli():
    """Management CLI for prediksi_kelulusan (development helpers)."""


@cli.command('db-init')
def db_init():
    """Initialize Alembic migrations (runs `flask db init`)."""
    cmd = [PYTHON, '-m', 'flask', FLASK_APP_ARG, FLASK_APP, 'db', 'init']
    click.echo('Running: {}'.format(' '.join(cmd)))
    subprocess.run(cmd)


@cli.command('db-migrate')
@click.option('--message', '-m', default='auto migration', help='Migration message')
def db_migrate(message):
    """Create a new Alembic migration (runs `flask db migrate -m <msg>`)."""
    cmd = [PYTHON, '-m', 'flask', FLASK_APP_ARG, FLASK_APP, 'db', 'migrate', '-m', message]
    click.echo('Running: {}'.format(' '.join(cmd)))
    subprocess.run(cmd)


@cli.command('db-upgrade')
def db_upgrade():
    """Apply migrations (runs `flask db upgrade`)."""
    cmd = [PYTHON, '-m', 'flask', FLASK_APP_ARG, FLASK_APP, 'db', 'upgrade']
    click.echo('Running: {}'.format(' '.join(cmd)))
    subprocess.run(cmd)


@cli.command('create-sample-users')
@click.option('--dosen-email', default='dosen@example.com')
@click.option('--dosen-pass', default='dosenpass')
@click.option('--mhs-email', default='mhs@example.com')
@click.option('--mhs-pass', default='mahasiswapass')
def create_sample_users(dosen_email, dosen_pass, mhs_email, mhs_pass):
    """Create sample DOSEN and MAHASISWA accounts (idempotent).

    This runs in the application context and will create records only if missing.
    """
    click.echo('Creating sample users...')
    # import app and models
    from app import create_app, db
    app = create_app()
    with app.app_context():
        from app.models import User, Profile, Mahasiswa

        created = []
        u = User.query.filter_by(email=dosen_email).first()
        if not u:
            u = User(email=dosen_email, role='DOSEN')
            u.set_password(dosen_pass)
            db.session.add(u)
            db.session.commit()
            p = Profile(user_id=u.id, nama='Dosen Contoh')
            db.session.add(p)
            db.session.commit()
            created.append(('DOSEN', dosen_email, dosen_pass))

        u2 = User.query.filter_by(email=mhs_email).first()
        if not u2:
            u2 = User(email=mhs_email, role='MAHASISWA')
            u2.set_password(mhs_pass)
            db.session.add(u2)
            db.session.commit()
            p2 = Profile(user_id=u2.id, nama='Mahasiswa Contoh')
            db.session.add(p2)
            m = Mahasiswa(user_id=u2.id)
            db.session.add(m)
            db.session.commit()
            created.append(('MAHASISWA', mhs_email, mhs_pass))

        if created:
            click.echo('\nCreated sample accounts:')
            for role, email, pw in created:
                click.echo(f'  role: {role}')
                click.echo(f'    email: {email}')
                click.echo(f'    password: {pw}')
        else:
            click.echo('Sample accounts already exist; nothing created.')


if __name__ == '__main__':
    cli()
