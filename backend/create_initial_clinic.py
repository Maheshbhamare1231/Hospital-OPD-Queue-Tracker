
from app.db.session import SessionLocal
from app.models.clinic import Clinic


CLINIC_NAME = "OPD Demo Clinic"
CLINIC_SLUG = "opd-demo-clinic"


def create_initial_clinic():
    db = SessionLocal()

    try:
        existing_clinic = (
            db.query(Clinic)
            .filter(Clinic.slug == CLINIC_SLUG)
            .first()
        )

        if existing_clinic:
            print("Clinic already exists!")
            print("ID:", existing_clinic.id)
            print("Name:", existing_clinic.name)
            print("Slug:", existing_clinic.slug)
            return

        clinic = Clinic(
            name=CLINIC_NAME,
            slug=CLINIC_SLUG,
            timezone="Asia/Kolkata",
            is_active=True,
        )

        db.add(clinic)
        db.commit()
        db.refresh(clinic)

        print("INITIAL CLINIC CREATED SUCCESSFULLY!")
        print("ID:", clinic.id)
        print("Name:", clinic.name)
        print("Slug:", clinic.slug)
        print("Timezone:", clinic.timezone)
        print("Active:", clinic.is_active)

    except Exception:
        db.rollback()
        raise

    finally:
        db.close()


if __name__ == "__main__":
    create_initial_clinic()
