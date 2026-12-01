from sqlalchemy import Column, Integer, String, Text

from app.core.database import Base


class SchoolProfile(Base):
    """Institutional branding, official header, currency, and bank deposit configurations."""
    __tablename__ = "school_profile"

    id = Column(Integer, primary_key=True, index=True)
    school_name = Column(String(150), nullable=False, default="AlShams School System")
    tagline = Column(String(200), default="Excellence in Modern & Islamic Education")
    logo_url = Column(String(255), default="/icon.png")
    contact_phone = Column(String(50), default="+92 21 34567890")
    contact_email = Column(String(100), default="info@alshams.edu.pk")
    address = Column(String(255), default="Karachi, Pakistan")
    currency_symbol = Column(String(10), default="Rs.")
    current_session = Column(String(30), default="2025-2026")
    bank_name = Column(String(100), default="Meezan Bank Ltd.")
    bank_account_title = Column(String(100), default="AlShams Education Foundation")
    bank_account_number = Column(String(50), default="0101-0102030405")
    bank_iban = Column(String(50), default="PK12MEZN0001010102030405")
    challan_instructions = Column(
        Text,
        default="1. Please pay fee by 10th of every month.\n2. Late fee surcharge of Rs. 100/- applies after due date.\n3. Keep bank stamped receipt for school records.",
    )
