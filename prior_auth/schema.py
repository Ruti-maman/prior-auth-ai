"""The shape of the data the LLM must return.

The same classes are sent to the LLM as the required output format
and then used to validate what the LLM actually returned.
"""

from typing import Literal

from pydantic import BaseModel, Field


class Evidence(BaseModel):
    """One extracted value together with the proof of where it came from.

    Empty text and page 0 mean "not found" (simpler for the LLM than null values).
    """

    value: str = Field(description="The value exactly as written in the document, or empty if not found.")
    document: str = Field(description="File name of the source document, or empty.")
    page: int = Field(description="Page number in that document, starting at 1, or 0 if not found.")
    quote: str = Field(description="Exact sentence copied from the document that contains the value, or empty.")


class Patient(BaseModel):
    name: Evidence
    date_of_birth: Evidence
    mrn: Evidence = Field(description="Medical record number used by the hospital.")


class RequestDetails(BaseModel):
    """What is requested, for whom and when: the request details the output reports."""

    case_id: Evidence = Field(description="Tracking or case number of the request.")
    patient: Patient
    procedure: Evidence = Field(description="The procedure or service requested.")
    cpt_codes: list[Evidence] = Field(description="One item per CPT code, value is the 5-digit code with its description.")
    requested_date_of_service: Evidence


class ClinicalSummary(BaseModel):
    """The clinical values the final output reports, each copied as written."""

    finding: Evidence = Field(description="The main finding as described by the physician, with its location.")
    nodule_size: Evidence = Field(description="The size of the target finding as written in the imaging report, with all its dimensions.")
    lung_rads: Evidence = Field(description="The Lung-RADS category as written.")
    suv_max: Evidence = Field(description="The SUVmax value from the PET-CT result.")
    fev1_percent: Evidence = Field(description="FEV1 as percent of predicted.")
    dlco_percent: Evidence = Field(description="DLCO as percent of predicted.")
    coagulation_status: Evidence = Field(description="The laboratory's conclusion about coagulation.")


class DocumentPatient(BaseModel):
    """The patient as written in one document, to check that all documents are about the same patient."""

    document: str = Field(description="File name of the document.")
    name: Evidence
    date_of_birth: Evidence


class TargetFinding(BaseModel):
    """The finding the requested procedure is for, as described in the request and in the imaging report.

    The code compares the two sizes; the LLM judges whether the two locations name the same place.
    """

    location_in_request: Evidence
    location_in_imaging: Evidence
    size_in_request: Evidence
    size_in_imaging: Evidence
    same_location: Literal["yes", "unclear", "no"] = Field(
        description="Whether the two locations name the same place, also when written differently (for example an abbreviation)."
    )
    target_is_certain: Literal["yes", "unclear", "no"] = Field(
        description="Whether the documents make it certain which finding the request is for (by location, size or description)."
    )
    target_reason: str = Field(description="How the target finding was told apart from the other findings.")


class Measurement(BaseModel):
    """A measured value together with the range or threshold the documents compare it to.

    The LLM only copies both. The code does the comparison.
    """

    name: str = Field(description="What was measured, as written, for example a lab test name.")
    value: Evidence = Field(description="The measured value with its unit, exactly as written.")
    reference: Evidence = Field(
        description="The reference range or threshold for this value, exactly as written, or empty values if none is stated."
    )


class ConditionResult(BaseModel):
    """The answer for one of the four approval conditions."""

    answer: Literal["yes", "unclear", "no"]
    explanation: str = Field(description="Why the quoted evidence proves the condition, or why it does not.")
    evidence: list[Evidence] = Field(description="Exact quotes that support the answer.")
    measurements: list[Measurement] = Field(
        description="Measured values with their stated range or threshold. Empty if the condition has no numeric evidence."
    )


class Conditions(BaseModel):
    """The four conditions of the decision logic, all required for APPROVE."""

    suspicious_finding: ConditionResult = Field(
        description="Condition 1: a suspicious finding that requires further investigation."
    )
    tissue_sampling_recommended: ConditionResult = Field(
        description="Condition 2: a medical recommendation for tissue sampling."
    )
    procedure_matches: ConditionResult = Field(
        description="Condition 3: the requested procedure matches the findings and the patient's condition."
    )
    no_contraindication: ConditionResult = Field(
        description="Condition 4: pre-procedure tests do not show a clear contraindication."
    )


class OutputWording(BaseModel):
    """The two texts of the final output that are written from the evidence, not copied. Everything else is copied or decided by code."""

    finding: str = Field(description="A short phrase naming the target finding and its location, for example 'Suspicious left lower lobe lung mass'.")
    reason: str = Field(description="At most two short sentences: what the documentation supports, and why the requested procedure is justified.")


class ReviewerNote(BaseModel):
    """A short text with its quotes: a note for the reviewer, or a labelled request detail."""

    note: str = Field(description="One short sentence, or the name of the detail.")
    evidence: list[Evidence] = Field(description="The quotes the note is based on.")


class CaseExtraction(BaseModel):
    """Everything the LLM returns for one case."""

    request: RequestDetails
    patient_in_each_document: list[DocumentPatient] = Field(
        description="One item per document, with the patient name and date of birth as written in that document."
    )
    target_finding: TargetFinding
    other_findings: list[Evidence] = Field(
        description="Every other finding the documents describe, which the request is not for. Empty if there are none."
    )
    clinical_summary: ClinicalSummary
    conditions: Conditions
    output_wording: OutputWording
    additional_details: list[ReviewerNote] = Field(
        description="Request details for the reviewer, one item per detail: 'Requesting physician', 'Facility', "
        "'Diagnosis' (one item per ICD-10 code) and 'Risk of malignancy' (one item per stated estimate)."
    )
    notes_for_reviewer: list[ReviewerNote] = Field(
        description="Points for the human reviewer that do not change the decision. Empty if there are none."
    )
