from pydantic import BaseModel


class SchoolSettingsUpdate(BaseModel):
    school_name: str | None = None
    tagline: str | None = None
    logo_url: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    address: str | None = None
    currency_symbol: str | None = None
    current_session: str | None = None
    bank_name: str | None = None
    bank_account_title: str | None = None
    bank_account_number: str | None = None
    bank_iban: str | None = None
    challan_instructions: str | None = None


class SchoolSettingsOut(BaseModel):
    id: int
    school_name: str
    tagline: str | None = None
    logo_url: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    address: str | None = None
    currency_symbol: str
    current_session: str
    bank_name: str
    bank_account_title: str
    bank_account_number: str
    bank_iban: str
    challan_instructions: str | None = None

    class Config:
        from_attributes = True


class AdminPasswordChange(BaseModel):
    current_password: str
    new_password: str
