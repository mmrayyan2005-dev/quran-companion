from pydantic import BaseModel


class SourceOut(BaseModel):
    id: str
    kind: str  # "verse" | "hadith"
    ref: str
    text_english: str
    text_arabic: str | None = None
    grade: str | None = None
    link: str = ""


class SourcesOut(BaseModel):
    query: str  # what the person typed
    searched_as: str | None = None  # the corrected wording, only when a typo was fixed
    note: str | None = None  # shown when nothing matched well
    sources: list[SourceOut]
