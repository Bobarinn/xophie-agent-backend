#!/usr/bin/env python3
"""Quick setup verification script."""
import sys
import os

def check_imports():
    """Check if all required modules can be imported."""
    print("Checking imports...")
    try:
        from app.config import settings
        print("✓ Config imported")
        
        from app.auth.jwt import verify_jwt, get_jwks_cache
        print("✓ Auth modules imported")
        
        from app.rbac.permissions import Permission
        from app.rbac.roles import get_permissions_for_role
        print("✓ RBAC modules imported")
        
        from app.supabase.client import get_user_scoped_client, get_admin_scoped_client
        print("✓ Supabase client imported")
        
        from app.routers import health, organization, users, agents
        print("✓ Routers imported")
        
        from app.schemas import organization, user, agent
        print("✓ Schemas imported")
        
        print("\n✅ All imports successful!")
        return True
    except ImportError as e:
        print(f"\n❌ Import error: {e}")
        print("Make sure you've installed dependencies: pip install -r requirements.txt")
        return False

def check_env_file():
    """Check if .env file exists."""
    if os.path.exists(".env"):
        print("✓ .env file exists")
        return True
    else:
        print("⚠ .env file not found. Copy .env.example to .env and fill in values.")
        return False

def main():
    print("=" * 50)
    print("FastAPI Backend Setup Verification")
    print("=" * 50)
    print()
    
    env_ok = check_env_file()
    print()
    imports_ok = check_imports()
    
    print()
    print("=" * 50)
    if env_ok and imports_ok:
        print("✅ Setup looks good! You can run: uvicorn app.main:app --reload")
    else:
        print("⚠️  Please fix the issues above before running the server.")
    print("=" * 50)

if __name__ == "__main__":
    main()

