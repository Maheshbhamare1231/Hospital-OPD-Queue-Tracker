
from getpass import getpass

from sqlalchemy import select

from app.core.security import hash_password
from app.db.session import SessionLocal
from app.models.clinic import Clinic
from app.models.user import User, UserRole


def main():
    db = SessionLocal()

    try:
        print("\n=== Initial Clinic Administrator Setup ===\n")

        clinic_slug = input("Clinic slug [opd-demo-clinic]: ").strip()
        if not clinic_slug:
            clinic_slug = "opd-demo-clinic"

        clinic = db.scalar(
            select(Clinic).where(
                Clinic.slug == clinic_slug,
                Clinic.is_active.is_(True),
            )
        )

        if clinic is None:
            print("Error: Active clinic not found.")
            return

        print(f"\nClinic: {clinic.name}")

        full_name = input("Administrator full name: ").strip()
        email = input("Administrator email: ").strip().lower()
        phone = input("Phone (optional): ").strip() or None

        if not full_name or not email:
            print("Error: Name and email are required.")
            return

        existing_user = db.scalar(
            select(User).where(User.email == email)
        )

        if existing_user:
            print("Error: This email is already registered.")
            return

        password = getpass("Create password (minimum 6 characters): ")
        confirm_password = getpass("Confirm password: ")

        if len(password) < 6:
            print("Error: Password must contain at least 6 characters.")
            return

        if password != confirm_password:
            print("Error: Passwords do not match.")
            return

        admin = User(
            clinic_id=clinic.id,
            full_name=full_name,
            email=email,
            phone=phone,
            password_hash=hash_password(password),
            role=UserRole.CLINIC_ADMIN,
            is_active=True,
            is_verified=True,
        )

        db.add(admin)
        db.commit()
        db.refresh(admin)

        print("\nAdministrator created successfully!")
        print("Name:", admin.full_name)
        print("Email:", admin.email)
        print("Role:", admin.role.value)
        print("Clinic:", clinic.name)
        print("User ID:", admin.id)

    except Exception:
        db.rollback()
        print("\nAdministrator setup failed. No changes were committed.")
        raise

    finally:
        db.close()


if __name__ == "__main__":
    main()
