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
