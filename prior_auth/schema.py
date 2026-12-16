"""The shape of the data the LLM must return.

The same classes are sent to Gemini as the required output format
and then used to validate what Gemini actually returned.
"""

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    """One extracted value together with the proof of where it came from."""

    value: str | None = Field(description="The value exactly as written in the document, or null if not found.")
    document: str | None = Field(description="File name of the source document.")
    page: int | None = Field(description="Page number in that document, starting at 1.")
    quote: str | None = Field(description="Exact sentence copied from the document that contains the value.")


class Patient(BaseModel):
    name: Evidence
    date_of_birth: Evidence
    member_id: Evidence = Field(description="Insurance member ID, e.g. Medicare MBI.")
    gender: Evidence
    mrn: Evidence = Field(description="Medical record number used by the hospital.")


class RequestingProvider(BaseModel):
    name: Evidence
    specialty: Evidence
    npi: Evidence = Field(description="National Provider Identifier of the physician (not of the facility).")


class Facility(BaseModel):
    name: Evidence
    npi: Evidence = Field(description="National Provider Identifier of the facility (not of the physician).")
    place_of_service: Evidence


class RequestDetails(BaseModel):
    """Who asks for what, for whom, when and where."""

    case_id: Evidence = Field(description="Tracking or case number of the request.")
    patient: Patient
    requesting_provider: RequestingProvider
    procedure: Evidence = Field(description="The procedure or service requested.")
    cpt_codes: list[Evidence] = Field(description="One item per CPT code, value is the 5-digit code with its description.")
    diagnoses: list[Evidence] = Field(description="One item per diagnosis, value is the ICD-10 code with its description.")
    requested_date_of_service: Evidence
    facility: Facility
