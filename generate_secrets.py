#!/usr/bin/env python3
# generate_secrets.py - Generate secure keys for production config

import secrets
import string

def generate_secure_key(length=32):
    """Generate a secure random key"""
    return secrets.token_urlsafe(length)

def generate_password(length=16):
    """Generate a secure password"""
    alphabet = string.ascii_letters + string.digits + string.punctuation
    return ''.join(secrets.choice(alphabet) for _ in range(length))

def main():
    print("=" * 60)
    print("Credential Manager - Secure Key Generator")
    print("=" * 60)
    print()
    print("Generated secure keys for config.py:")
    print()
    print(f"JWT_SECRET_KEY = '{generate_secure_key()}'")
    print(f"SECRET_KEY = '{generate_secure_key()}'")
    print()
    print("Generated admin password:")
    print(f"DEFAULT_ADMIN_PASSWORD = '{generate_password()}'")
    print()
    print("=" * 60)
    print("IMPORTANT: Copy these to your config_prod.py file")
    print("Never commit these keys to version control!")
    print("=" * 60)

if __name__ == "__main__":
    main()