from app import create_app, db
from app.models import User, Profile, Mahasiswa
app = create_app()


@app.route('/theme-test')
def theme_test():
    """Simple test page that renders the main layout (including header) so the theme toggle
    can be tested without authentication."""
    from flask import render_template
    return render_template('debug_theme.html')


@app.shell_context_processor
def make_shell_context():
    return {'db': db, 'User': User, 'Profile': Profile, 'Mahasiswa': Mahasiswa}


if __name__ == '__main__':

    with app.app_context():
        try:
            db.create_all()
        except Exception:
            pass
    app.run(host='0.0.0.0', port=5000, debug=True)