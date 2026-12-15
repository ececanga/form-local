from .base import SemanticAdapter, safe_url
from urllib.parse import urlparse


ALIASES = {
    "personal.first_name": ["First name", "First names", "Fornavn"],
    "personal.last_name": ["Last name", "Surname", "Etternavn"],
    "personal.email": ["Email", "E-mail", "Email address", "E-post", "E-postadresse"],
    "personal.phone": [
        "Mobile",
        "Mobile phone",
        "Mobile number",
        "Telephone",
        "Phone",
        "Mobil",
        "Mobiltelefon",
        "Telefon",
    ],
    "personal.city": ["City", "Town", "Poststed"],
    "personal.country": ["Country", "Land"],
    "personal.address": ["Address", "Street address", "Adresse", "Gateadresse"],
    "personal.postcode": ["Postal code", "Postcode", "Zip code", "Postnummer"],
    "personal.birth_date": ["Date of birth", "Birth date", "Fødselsdato"],
    "application.text": ["Application text", "Cover letter", "Motivation letter", "Søknadstekst"],
}

ROW_ALIASES = {
    "education": {
        "institution": [
            "Institution",
            "University",
            "Educational institution",
            "Lærested",
            "Skole",
        ],
        "degree": ["Degree", "Qualification", "Grad"],
        "subject": ["Subject", "Field of study", "Fag", "Studieretning"],
        "start_date": ["From", "Start date", "Fra", "Fra dato"],
        "end_date": ["To", "End date", "Til", "Til dato"],
        "description": ["Description", "Beskrivelse"],
    },
    "employment": {
        "employer": ["Employer", "Company", "Arbeidsgiver"],
        "title": ["Position", "Job title", "Title", "Stilling", "Stillingstittel"],
        "start_date": ["From", "Start date", "Fra", "Fra dato"],
        "end_date": ["To", "End date", "Til", "Til dato"],
        "description": ["Description", "Responsibilities", "Beskrivelse", "Arbeidsoppgaver"],
    },
    "languages": {
        "language": ["Language", "Språk"],
        "level": ["Level", "Proficiency", "Nivå", "Ferdighetsnivå"],
    },
    "certifications": {
        "name": ["Certification", "Certificate", "Name", "Sertifikat", "Navn"],
        "issuer": ["Issuer", "Issued by", "Utsteder"],
        "date": ["Date", "Issue date", "Dato"],
    },
    "references": {
        "name": ["Name", "Full name", "Navn"],
        "relationship": ["Relationship", "Position", "Relasjon", "Stilling"],
        "email": ["Email", "E-mail", "E-post"],
        "phone": ["Phone", "Telephone", "Telefon"],
    },
}


class JobbnorgeAdapter(SemanticAdapter):
    name = "jobbnorge"
    aliases = {**SemanticAdapter.aliases, **ALIASES}

    def accepts(self, url):
        host = urlparse(url).hostname or ""
        return safe_url(url) and (host == "jobbnorge.no" or host.endswith(".jobbnorge.no"))
