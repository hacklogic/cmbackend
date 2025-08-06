# app.py - Main Flask Application using config.py
from flask import Flask, request, jsonify
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_cors import CORS
from flask_jwt_extended import JWTManager, create_access_token, jwt_required, get_jwt_identity
from werkzeug.security import generate_password_hash, check_password_hash
from datetime import datetime, timedelta
import pyotp
import qrcode
import io
import base64
from PIL import Image
from pyzbar.pyzbar import decode
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import secrets
import string
from config import get_config

# Initialize Flask app
app = Flask(__name__)

# Load configuration from config.py
config_name = None  # Set to 'production' for production deployment
app.config.from_object(get_config(config_name))

# Initialize extensions
db = SQLAlchemy(app)
migrate = Migrate(app, db)
jwt = JWTManager(app)

# Configure CORS with origins from config
CORS(app, origins=app.config.get('CORS_ORIGINS', '*'))


# Database Models
class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(256), nullable=False)
    otp_secret = db.Column(db.String(32), nullable=True)
    is_admin = db.Column(db.Boolean, default=False)
    is_active = db.Column(db.Boolean, default=True)
    is_verified = db.Column(db.Boolean, default=False)
    verification_token = db.Column(db.String(64), nullable=True)
    reset_token = db.Column(db.String(64), nullable=True)
    reset_token_expires = db.Column(db.DateTime, nullable=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    credentials = db.relationship('Credential', backref='owner', lazy='dynamic', cascade='all, delete-orphan')
    owned_groups = db.relationship('Group', backref='owner', lazy='dynamic', cascade='all, delete-orphan')


class Credential(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    username = db.Column(db.String(100), nullable=True)
    password = db.Column(db.Text, nullable=True)
    otp_seed = db.Column(db.String(100), nullable=True)
    notes = db.Column(db.Text, nullable=True)
    credential_type = db.Column(db.String(20), nullable=False)  # 'password' or 'totp'
    owner_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class Group(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    description = db.Column(db.Text, nullable=True)
    owner_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)


# Association tables
group_members = db.Table('group_members',
                         db.Column('user_id', db.Integer, db.ForeignKey('user.id'), primary_key=True),
                         db.Column('group_id', db.Integer, db.ForeignKey('group.id'), primary_key=True)
                         )

credential_shares = db.Table('credential_shares',
                             db.Column('credential_id', db.Integer, db.ForeignKey('credential.id'), primary_key=True),
                             db.Column('user_id', db.Integer, db.ForeignKey('user.id'), nullable=True),
                             db.Column('group_id', db.Integer, db.ForeignKey('group.id'), nullable=True)
                             )


# Helper Functions
def is_smtp_configured():
    """Check if SMTP is configured in config.py"""
    return bool(app.config.get('SMTP_SERVER') and app.config.get('SMTP_USERNAME'))


def send_email(to_email, subject, body):
    """Send email using SMTP settings from config.py"""
    if not is_smtp_configured():
        return False

    try:
        msg = MIMEMultipart()
        msg['From'] = app.config['SMTP_FROM_EMAIL']
        msg['To'] = to_email
        msg['Subject'] = subject

        msg.attach(MIMEText(body, 'plain'))

        server = smtplib.SMTP(app.config['SMTP_SERVER'], app.config['SMTP_PORT'])
        if app.config['SMTP_USE_TLS']:
            server.starttls()
        server.login(app.config['SMTP_USERNAME'], app.config['SMTP_PASSWORD'])
        server.send_message(msg)
        server.quit()
        return True
    except Exception as e:
        if app.config['DEBUG']:
            print(f"Email error: {e}")
        return False


def generate_token():
    """Generate a random token"""
    return ''.join(secrets.choice(string.ascii_letters + string.digits) for _ in range(32))


# Initialize database and create default admin
@app.before_request
def create_tables():
    """Create database tables and default admin user"""
    db.create_all()

    # Create default admin from config
    default_email = app.config.get('DEFAULT_ADMIN_EMAIL', 'admin@local.com')
    default_password = app.config.get('DEFAULT_ADMIN_PASSWORD', '123456')

    admin = User.query.filter_by(email=default_email).first()
    if not admin:
        admin = User(
            email=default_email,
            password_hash=generate_password_hash(default_password),
            is_admin=True,
            is_active=True,
            is_verified=True,
            otp_secret=pyotp.random_base32()
        )
        db.session.add(admin)
        db.session.commit()
        if app.config['DEBUG']:
            print(f"Created default admin: {default_email} / {default_password}")


# Authentication Routes
@app.route('/api/auth/register', methods=['POST'])
def register():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')

    if not email or not password:
        return jsonify({'error': 'Email and password required'}), 400

    if User.query.filter_by(email=email).first():
        return jsonify({'error': 'User already exists'}), 409

    user = User(
        email=email,
        password_hash=generate_password_hash(password),
        is_verified=not is_smtp_configured()  # Auto-verify if no SMTP
    )

    if is_smtp_configured():
        user.verification_token = generate_token()
        verification_link = f"{request.host_url}verify/{user.verification_token}"
        send_email(
            email,
            'Verify your account',
            f'Click the following link to verify your account: {verification_link}'
        )

    # Generate OTP secret
    user.otp_secret = pyotp.random_base32()

    db.session.add(user)
    db.session.commit()

    return jsonify({
        'message': 'Registration successful',
        'needs_verification': is_smtp_configured(),
        'otp_uri': pyotp.totp.TOTP(user.otp_secret).provisioning_uri(
            name=email,
            issuer_name='Credential Manager'
        )
    }), 201


@app.route('/api/auth/verify/<token>', methods=['GET'])
def verify_email(token):
    user = User.query.filter_by(verification_token=token).first()
    if not user:
        return jsonify({'error': 'Invalid token'}), 400

    user.is_verified = True
    user.verification_token = None
    db.session.commit()

    return jsonify({'message': 'Email verified successfully'}), 200


@app.route('/api/auth/login', methods=['POST'])
def login():
    data = request.get_json()
    email = data.get('email')
    password = data.get('password')
    otp_code = data.get('otp_code')

    user = User.query.filter_by(email=email).first()

    if not user or not check_password_hash(user.password_hash, password):
        return jsonify({'error': 'Invalid credentials'}), 401

    if not user.is_verified:
        return jsonify({'error': 'Email not verified'}), 401

    if not user.is_active:
        return jsonify({'error': 'Account deactivated'}), 401

    # Verify OTP if user has OTP secret
    if user.otp_secret and otp_code:
        totp = pyotp.TOTP(user.otp_secret)
        if not totp.verify(otp_code, valid_window=1):
            return jsonify({'error': 'Invalid OTP code'}), 401

    access_token = create_access_token(identity=str(user.id))
    return jsonify({
        'access_token': access_token,
        'is_admin': user.is_admin
    }), 200


@app.route('/api/auth/forgot-password', methods=['POST'])
def forgot_password():
    if not is_smtp_configured():
        return jsonify({'error': 'Password reset not available. Contact administrator.'}), 400

    data = request.get_json()
    email = data.get('email')

    user = User.query.filter_by(email=email).first()
    if user:
        user.reset_token = generate_token()
        user.reset_token_expires = datetime.utcnow() + timedelta(hours=1)
        db.session.commit()

        reset_link = f"{request.host_url}reset-password/{user.reset_token}"
        send_email(
            email,
            'Password Reset Request',
            f'Click the following link to reset your password: {reset_link}\n\nThis link will expire in 1 hour.'
        )

    return jsonify({'message': 'If the email exists, a reset link has been sent'}), 200


@app.route('/api/auth/reset-password', methods=['POST'])
def reset_password():
    data = request.get_json()
    token = data.get('token')
    new_password = data.get('password')

    user = User.query.filter_by(reset_token=token).first()

    if not user or user.reset_token_expires < datetime.utcnow():
        return jsonify({'error': 'Invalid or expired token'}), 400

    user.password_hash = generate_password_hash(new_password)
    user.reset_token = None
    user.reset_token_expires = None
    db.session.commit()

    return jsonify({'message': 'Password reset successful'}), 200


# Credential Routes
@app.route('/api/credentials', methods=['GET'])
@jwt_required()
def get_credentials():
    user_id = int(get_jwt_identity())
    search = request.args.get('search', '')

    # Get owned credentials
    query = Credential.query.filter_by(owner_id=user_id)

    if search:
        query = query.filter(Credential.name.contains(search))

    credentials = query.all()

    # Get shared credentials
    shared_query = db.session.query(Credential).join(
        credential_shares,
        Credential.id == credential_shares.c.credential_id
    ).filter(
        db.or_(
            credential_shares.c.user_id == user_id,
            credential_shares.c.group_id.in_(
                db.session.query(group_members.c.group_id).filter(
                    group_members.c.user_id == user_id
                )
            )
        )
    )

    if search:
        shared_query = shared_query.filter(Credential.name.contains(search))

    shared_credentials = shared_query.all()

    all_credentials = list(set(credentials + shared_credentials))

    return jsonify([{
        'id': c.id,
        'name': c.name,
        'username': c.username,
        'credential_type': c.credential_type,
        'is_owner': c.owner_id == user_id,
        'created_at': c.created_at.isoformat(),
        'updated_at': c.updated_at.isoformat()
    } for c in all_credentials]), 200


@app.route('/api/credentials/<int:id>', methods=['GET'])
@jwt_required()
def get_credential(id):
    user_id = int(get_jwt_identity())
    credential = Credential.query.get_or_404(id)

    # Check access
    has_access = (
            credential.owner_id == user_id or
            db.session.query(credential_shares).filter(
                credential_shares.c.credential_id == id,
                db.or_(
                    credential_shares.c.user_id == user_id,
                    credential_shares.c.group_id.in_(
                        db.session.query(group_members.c.group_id).filter(
                            group_members.c.user_id == user_id
                        )
                    )
                )
            ).first() is not None
    )

    if not has_access:
        return jsonify({'error': 'Access denied'}), 403

    result = {
        'id': credential.id,
        'name': credential.name,
        'username': credential.username,
        'password': credential.password,
        'notes': credential.notes,
        'credential_type': credential.credential_type,
        'is_owner': credential.owner_id == user_id
    }

    if credential.credential_type == 'totp' and credential.otp_seed:
        totp = pyotp.TOTP(credential.otp_seed)
        result['otp_code'] = totp.now()
        result['otp_remaining'] = 30 - (datetime.utcnow().timestamp() % 30)

    return jsonify(result), 200


@app.route('/api/credentials', methods=['POST'])
@jwt_required()
def create_credential():
    user_id = int(get_jwt_identity())
    data = request.get_json()

    credential = Credential(
        name=data.get('name'),
        username=data.get('username'),
        password=data.get('password'),
        otp_seed=data.get('otp_seed'),
        notes=data.get('notes'),
        credential_type=data.get('credential_type', 'password'),
        owner_id=user_id
    )

    db.session.add(credential)
    db.session.commit()

    return jsonify({'id': credential.id, 'message': 'Credential created'}), 201


@app.route('/api/credentials/<int:id>', methods=['PUT'])
@jwt_required()
def update_credential(id):
    user_id = int(get_jwt_identity())
    credential = Credential.query.get_or_404(id)

    if credential.owner_id != user_id:
        return jsonify({'error': 'Only owner can edit'}), 403

    data = request.get_json()
    credential.name = data.get('name', credential.name)
    credential.username = data.get('username', credential.username)
    credential.password = data.get('password', credential.password)
    credential.otp_seed = data.get('otp_seed', credential.otp_seed)
    credential.notes = data.get('notes', credential.notes)
    credential.updated_at = datetime.utcnow()

    db.session.commit()

    return jsonify({'message': 'Credential updated'}), 200


@app.route('/api/credentials/<int:id>', methods=['DELETE'])
@jwt_required()
def delete_credential(id):
    user_id = int(get_jwt_identity())
    credential = Credential.query.get_or_404(id)

    if credential.owner_id != user_id:
        return jsonify({'error': 'Only owner can delete'}), 403

    db.session.delete(credential)
    db.session.commit()

    return jsonify({'message': 'Credential deleted'}), 200


@app.route('/api/credentials/<int:id>/share', methods=['POST'])
@jwt_required()
def share_credential(id):
    user_id = int(get_jwt_identity())
    credential = Credential.query.get_or_404(id)

    if credential.owner_id != user_id:
        return jsonify({'error': 'Only owner can share'}), 403

    data = request.get_json()
    user_emails = data.get('user_emails', [])
    group_ids = data.get('group_ids', [])

    # Clear existing shares
    db.session.execute(credential_shares.delete().where(
        credential_shares.c.credential_id == id
    ))

    # Add new shares
    for email in user_emails:
        user = User.query.filter_by(email=email).first()
        if user:
            db.session.execute(credential_shares.insert().values(
                credential_id=id,
                user_id=user.id
            ))

    for group_id in group_ids:
        if Group.query.get(group_id):
            db.session.execute(credential_shares.insert().values(
                credential_id=id,
                group_id=group_id
            ))

    db.session.commit()

    return jsonify({'message': 'Credential shared'}), 200


# Group Routes
@app.route('/api/groups', methods=['GET'])
@jwt_required()
def get_groups():
    user_id = int(get_jwt_identity())

    # Get owned groups
    owned_groups = Group.query.filter_by(owner_id=user_id).all()

    # Get member groups
    member_groups = db.session.query(Group).join(
        group_members,
        Group.id == group_members.c.group_id
    ).filter(group_members.c.user_id == user_id).all()

    all_groups = list(set(owned_groups + member_groups))

    return jsonify([{
        'id': g.id,
        'name': g.name,
        'description': g.description,
        'is_owner': g.owner_id == user_id,
        'created_at': g.created_at.isoformat()
    } for g in all_groups]), 200


@app.route('/api/groups', methods=['POST'])
@jwt_required()
def create_group():
    user_id = int(get_jwt_identity())
    data = request.get_json()

    group = Group(
        name=data.get('name'),
        description=data.get('description'),
        owner_id=user_id
    )

    db.session.add(group)
    db.session.commit()

    return jsonify({'id': group.id, 'message': 'Group created'}), 201


@app.route('/api/groups/<int:id>', methods=['PUT'])
@jwt_required()
def update_group(id):
    user_id = int(get_jwt_identity())
    group = Group.query.get_or_404(id)

    if group.owner_id != user_id:
        return jsonify({'error': 'Only owner can edit'}), 403

    data = request.get_json()
    group.name = data.get('name', group.name)
    group.description = data.get('description', group.description)

    db.session.commit()

    return jsonify({'message': 'Group updated'}), 200


@app.route('/api/groups/<int:id>', methods=['DELETE'])
@jwt_required()
def delete_group(id):
    user_id = int(get_jwt_identity())
    group = Group.query.get_or_404(id)

    if group.owner_id != user_id:
        return jsonify({'error': 'Only owner can delete'}), 403

    db.session.delete(group)
    db.session.commit()

    return jsonify({'message': 'Group deleted'}), 200


@app.route('/api/groups/<int:id>/members', methods=['POST'])
@jwt_required()
def add_group_members(id):
    user_id = int(get_jwt_identity())
    group = Group.query.get_or_404(id)

    if group.owner_id != user_id:
        return jsonify({'error': 'Only owner can add members'}), 403

    data = request.get_json()
    user_emails = data.get('user_emails', [])

    for email in user_emails:
        user = User.query.filter_by(email=email).first()
        if user:
            db.session.execute(group_members.insert().values(
                user_id=user.id,
                group_id=id
            ))

    db.session.commit()

    return jsonify({'message': 'Members added'}), 200


# Admin Routes
@app.route('/api/admin/users', methods=['GET'])
@jwt_required()
def admin_get_users():
    user_id = int(get_jwt_identity())
    user = User.query.get(user_id)

    if not user.is_admin:
        return jsonify({'error': 'Admin access required'}), 403

    users = User.query.all()
    return jsonify([{
        'id': u.id,
        'email': u.email,
        'is_admin': u.is_admin,
        'is_active': u.is_active,
        'is_verified': u.is_verified,
        'created_at': u.created_at.isoformat()
    } for u in users]), 200


@app.route('/api/admin/users', methods=['POST'])
@jwt_required()
def admin_create_user():
    user_id = int(get_jwt_identity())
    user = User.query.get(user_id)

    if not user.is_admin:
        return jsonify({'error': 'Admin access required'}), 403

    data = request.get_json()

    new_user = User(
        email=data.get('email'),
        password_hash=generate_password_hash(data.get('password')),
        is_admin=data.get('is_admin', False),
        is_verified=True,
        otp_secret=pyotp.random_base32()
    )

    db.session.add(new_user)
    db.session.commit()

    return jsonify({'id': new_user.id, 'message': 'User created'}), 201


@app.route('/api/admin/users/<int:id>', methods=['DELETE'])
@jwt_required()
def admin_delete_user(id):
    user_id = int(get_jwt_identity())
    user = User.query.get(user_id)

    if not user.is_admin:
        return jsonify({'error': 'Admin access required'}), 403

    user_to_delete = User.query.get_or_404(id)
    db.session.delete(user_to_delete)
    db.session.commit()

    return jsonify({'message': 'User deleted'}), 200


@app.route('/api/admin/users/<int:id>/reset-password', methods=['POST'])
@jwt_required()
def admin_reset_password(id):
    user_id = int(get_jwt_identity())
    user = User.query.get(user_id)

    if not user.is_admin:
        return jsonify({'error': 'Admin access required'}), 403

    data = request.get_json()
    user_to_reset = User.query.get_or_404(id)
    user_to_reset.password_hash = generate_password_hash(data.get('password'))

    db.session.commit()

    return jsonify({'message': 'Password reset'}), 200


@app.route('/api/admin/backup', methods=['GET'])
@jwt_required()
def admin_backup():
    user_id = int(get_jwt_identity())
    user = User.query.get(user_id)

    if not user.is_admin:
        return jsonify({'error': 'Admin access required'}), 403

    # Simple backup - return all credentials in JSON format
    # In production, you'd want to encrypt this data
    credentials = Credential.query.all()
    backup_data = {
        'timestamp': datetime.utcnow().isoformat(),
        'version': '1.0',
        'credentials': [{
            'id': c.id,
            'name': c.name,
            'username': c.username,
            'password': c.password,
            'otp_seed': c.otp_seed,
            'notes': c.notes,
            'credential_type': c.credential_type,
            'owner_email': c.owner.email
        } for c in credentials]
    }

    return jsonify(backup_data), 200


# OTP QR Code Routes
@app.route('/api/otp/generate-qr', methods=['POST'])
@jwt_required()
def generate_otp_qr():
    data = request.get_json()
    otp_seed = data.get('otp_seed')
    name = data.get('name', 'Credential')

    if not otp_seed:
        return jsonify({'error': 'OTP seed required'}), 400

    totp = pyotp.TOTP(otp_seed)
    provisioning_uri = totp.provisioning_uri(
        name=name,
        issuer_name='Credential Manager'
    )

    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(provisioning_uri)
    qr.make(fit=True)

    img = qr.make_image(fill_color="black", back_color="white")
    buf = io.BytesIO()
    img.save(buf, format='PNG')

    return jsonify({
        'qr_code': base64.b64encode(buf.getvalue()).decode(),
        'uri': provisioning_uri
    }), 200


@app.route('/api/otp/scan-qr', methods=['POST'])
@jwt_required()
def scan_otp_qr():
    data = request.get_json()
    image_data = data.get('image_data')

    if not image_data:
        return jsonify({'error': 'Image data required'}), 400

    try:
        # Decode base64 image
        image_bytes = base64.b64decode(image_data.split(',')[1])
        image = Image.open(io.BytesIO(image_bytes))

        # Decode QR code directly with pyzbar (no numpy needed!)
        decoded_objects = decode(image)

        if decoded_objects:
            uri = decoded_objects[0].data.decode('utf-8')
            # Extract OTP seed from URI
            if 'secret=' in uri:
                seed = uri.split('secret=')[1].split('&')[0]
                return jsonify({'otp_seed': seed, 'uri': uri}), 200

        return jsonify({'error': 'No QR code found'}), 400

    except Exception as e:
        return jsonify({'error': str(e)}), 400


# Health check endpoint
@app.route('/api/health', methods=['GET'])
def health_check():
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.utcnow().isoformat(),
        'smtp_configured': is_smtp_configured()
    }), 200


# Run the application
if __name__ == '__main__':
    # Get run configuration from config
    host = '0.0.0.0'
    port = 5000
    debug = app.config.get('DEBUG', False)

    print(f"Starting Credential Manager...")
    print(f"Configuration: {config_name or 'default'}")
    print(f"Debug mode: {debug}")
    print(f"SMTP configured: {is_smtp_configured()}")
    print(f"Default admin: {app.config.get('DEFAULT_ADMIN_EMAIL')}")

    app.run(host=host, port=port, debug=debug)